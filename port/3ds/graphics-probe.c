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
    SDL_Texture *t = NULL;
    int result = 1;
    SDL_SetHint("LAGRANGE_3DS_DUALSCREEN", "1");
    REQUIRE(SDL_Init(SDL_INIT_VIDEO));
    w = SDL_CreateWindow("3DS graphics regression", 400, 540, SDL_WINDOW_FULLSCREEN);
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
    ev.window.data1 = 400; ev.window.data2 = 540;
    REQUIRE(SDL_PushEvent(&ev));
    REQUIRE(SDL_SetRenderClipRect(r, NULL));
    REQUIRE(color(r, 70,80,90) && SDL_RenderClear(r));
    REQUIRE(pixel(r, 4, 4, 70,80,90));
    REQUIRE(SDL_SetRenderTarget(r, NULL));
    REQUIRE(SDL_SetRenderViewport(r, NULL) && SDL_SetRenderClipRect(r, NULL));
    REQUIRE(pixel(r, 4, 4, 10,20,30));
    REQUIRE(SDL_SetTextureBlendMode(t, SDL_BLENDMODE_NONE));
    const SDL_FRect a = {0,0,400,240}, b = {0,240,400,300}, c = {20,20,32,32};
    REQUIRE(color(r, 200,35,45) && SDL_RenderFillRect(r, &a));
    REQUIRE(color(r, 35,55,210) && SDL_RenderFillRect(r, &b));
    REQUIRE(SDL_RenderTexture(r, t, NULL, &c));
    REQUIRE(pixel(r, 1,1,200,35,45) && pixel(r, 1,300,35,55,210) &&
            pixel(r, 25,25,70,80,90));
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
    if (t) SDL_DestroyTexture(t);
    if (r) SDL_DestroyRenderer(r);
    if (w) SDL_DestroyWindow(w);
    SDL_Quit();
    return result;
}
