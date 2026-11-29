/* ARM/SDL regression fixture. Tests target preservation, clip isolation,
 * actual readback and physical presentation with both backend modes. */
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>
#include <3ds.h>
#include <stdio.h>
#include <stdbool.h>

extern bool lagrange_3ds_gpu_active(void);

static bool pixel(SDL_Renderer *r, int x, int y, Uint8 red, Uint8 green, Uint8 blue) {
    SDL_Rect rect = { x, y, 1, 1 };
    SDL_Surface *s = SDL_RenderReadPixels(r, &rect);
    Uint8 R=0,G=0,B=0,A=0;
    const bool ok = s && SDL_ReadSurfacePixel(s, 0, 0, &R, &G, &B, &A) &&
                    R == red && G == green && B == blue;
    if (s) SDL_DestroySurface(s);
    return ok;
}
static bool color(SDL_Renderer *r, Uint8 red, Uint8 green, Uint8 blue) {
    return SDL_SetRenderDrawColor(r, red, green, blue, 255);
}
#define REQUIRE(cond) do { if (!(cond)) { fprintf(stderr, "graphics probe line %d: %s\n", __LINE__, SDL_GetError()); goto done; } } while (0)
int main(int argc, char **argv) {
    (void)argc; (void)argv;
    SDL_Window *w = NULL;
    SDL_Renderer *r = NULL;
    SDL_Texture *t = NULL, *glyph = NULL, *atlas = NULL;
    SDL_Surface *indexed = NULL, *stage = NULL;
    SDL_Palette *palette = NULL;
    int result = 1;
    SDL_SetHint("LAGRANGE_3DS_DUALSCREEN", "1");
    REQUIRE(SDL_Init(SDL_INIT_VIDEO));
    w = SDL_CreateWindow("3DS graphics regression", 400, 480, SDL_WINDOW_FULLSCREEN);
    REQUIRE(w);
    r = SDL_CreateRenderer(w, "software");
    REQUIRE(r);
    SDL_SetRenderVSync(r, 0);
    REQUIRE(color(r, 10,20,30) && SDL_RenderClear(r));
    t = SDL_CreateTexture(r, SDL_PIXELFORMAT_RGBA8888, SDL_TEXTUREACCESS_TARGET, 32, 32);
    REQUIRE(t && SDL_SetRenderTarget(r, t));
    REQUIRE(color(r, 200,35,45) && SDL_RenderClear(r));
    SDL_Rect clip = { 8, 8, 8, 8 };
    REQUIRE(SDL_SetRenderClipRect(r, &clip));
    REQUIRE(color(r, 35,210,60) && SDL_RenderFillRect(r, NULL));
    REQUIRE(pixel(r, 10, 10, 35,210,60) && pixel(r, 1, 1, 200,35,45));
    /* Exercise the renderer event watcher while drawing into a texture. */
    SDL_Event ev = {0};
    ev.type = SDL_EVENT_WINDOW_PIXEL_SIZE_CHANGED;
    ev.window.windowID = SDL_GetWindowID(w);
    ev.window.data1 = 400; ev.window.data2 = 480;
    REQUIRE(SDL_PushEvent(&ev));
    REQUIRE(SDL_SetRenderClipRect(r, NULL));
    REQUIRE(color(r, 70,80,90) && SDL_RenderClear(r));
    REQUIRE(pixel(r, 4, 4, 70,80,90));
    REQUIRE(SDL_SetRenderTarget(r, NULL));
    REQUIRE(SDL_SetRenderViewport(r, NULL) && SDL_SetRenderClipRect(r, NULL));
    REQUIRE(pixel(r, 4, 4, 10,20,30));
    REQUIRE(SDL_SetTextureBlendMode(t, SDL_BLENDMODE_NONE));
    const SDL_FRect a = {0,0,400,240}, b = {40,240,320,240}, c = {20,20,32,32};
    REQUIRE(color(r, 200,35,45) && SDL_RenderFillRect(r, &a));
    REQUIRE(color(r, 35,55,210) && SDL_RenderFillRect(r, &b));
    REQUIRE(SDL_RenderTexture(r, t, NULL, &c));
    REQUIRE(pixel(r, 1,1,200,35,45) && pixel(r, 40,300,35,55,210) && pixel(r, 39,300,10,20,30) && pixel(r, 360,300,10,20,30) &&
            pixel(r, 25,25,70,80,90));
    /* Model Lagrange's glyph upload: indexed white+alpha raster, palette
       staging blit, ARGB target atlas, black tint, transparent compositing. */
    Uint8 coverage[4] = { 0, 255, 0, 255 };
    palette = SDL_CreatePalette(256);
    REQUIRE(palette);
    SDL_Color colors[256];
    for (int i = 0; i < 256; i++) colors[i] = (SDL_Color){255,255,255,(Uint8)i};
    REQUIRE(SDL_SetPaletteColors(palette, colors, 0, 256));
    indexed = SDL_CreateSurfaceFrom(4, 1, SDL_PIXELFORMAT_INDEX8, coverage, 4);
    stage = SDL_CreateSurface(4, 1, SDL_PIXELFORMAT_INDEX8);
    REQUIRE(indexed && stage);
    REQUIRE(SDL_SetSurfacePalette(indexed, palette) && SDL_SetSurfacePalette(stage, palette));
    REQUIRE(SDL_SetSurfaceBlendMode(indexed, SDL_BLENDMODE_NONE) &&
            SDL_SetSurfaceBlendMode(stage, SDL_BLENDMODE_NONE));
    REQUIRE(SDL_BlitSurface(indexed, NULL, stage, NULL));
    glyph = SDL_CreateTextureFromSurface(r, stage);
    atlas = SDL_CreateTexture(r, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_TARGET, 4, 1);
    REQUIRE(glyph && atlas);
    REQUIRE(SDL_SetTextureBlendMode(glyph, SDL_BLENDMODE_NONE) &&
            SDL_SetRenderTarget(r, atlas) && SDL_RenderTexture(r, glyph, NULL, NULL));
    REQUIRE(SDL_SetRenderTarget(r, NULL) &&
            SDL_SetTextureBlendMode(atlas, SDL_BLENDMODE_BLEND) &&
            SDL_SetTextureColorMod(atlas, 0, 0, 0));
    const SDL_FRect glyphDst = {100,20,4,1};
    REQUIRE(SDL_RenderTexture(r, atlas, NULL, &glyphDst));
    REQUIRE(pixel(r,100,20,200,35,45) && pixel(r,101,20,0,0,0) &&
            pixel(r,102,20,200,35,45) && pixel(r,103,20,0,0,0));
    /* Verify the replacement direct atlas update does not disturb another
       active target, and preserves exact opaque and transparent pixels. */
    REQUIRE(SDL_SetRenderTarget(r, t));
    const Uint32 direct[4] = {0x00ffffffu, 0xffffffffu, 0x00ffffffu, 0xffffffffu};
    REQUIRE(SDL_UpdateTexture(atlas, NULL, direct, sizeof(direct)));
    REQUIRE(SDL_GetRenderTarget(r) == t && pixel(r, 4,4,70,80,90));
    REQUIRE(SDL_SetRenderTarget(r, NULL));
    const SDL_FRect directDst = {110,20,4,1};
    REQUIRE(SDL_RenderTexture(r, atlas, NULL, &directDst));
    REQUIRE(pixel(r,110,20,200,35,45) && pixel(r,111,20,0,0,0) &&
            pixel(r,112,20,200,35,45) && pixel(r,113,20,0,0,0));
    REQUIRE(SDL_RenderPresent(r));
    FILE *flag = fopen("sdmc:/3ds/lagrange/gpu-present.enable","rb");
    const bool wantGPU = flag != NULL;
    if (flag) fclose(flag);
    REQUIRE(wantGPU == lagrange_3ds_gpu_active());
    FILE *proof = fopen("sdmc:/3ds/lagrange/graphics-probe.ok","w");
    REQUIRE(proof);
    fprintf(proof, "PASS %s\n", wantGPU ? "GPU" : "CPU");
    fclose(proof);
    result = 0;
    while (aptMainLoop()) {
        SDL_Event e;
        while (SDL_PollEvent(&e)) if (e.type == SDL_EVENT_QUIT) goto done;
        if (hidKeysDown() & KEY_START) break;
        gspWaitForVBlank();
    }
done:
    if (atlas) SDL_DestroyTexture(atlas);
    if (glyph) SDL_DestroyTexture(glyph);
    if (stage) SDL_DestroySurface(stage);
    if (indexed) SDL_DestroySurface(indexed);
    if (palette) SDL_DestroyPalette(palette);
    if (t) SDL_DestroyTexture(t);
    if (r) SDL_DestroyRenderer(r);
    if (w) SDL_DestroyWindow(w);
    SDL_Quit();
    return result;
}
