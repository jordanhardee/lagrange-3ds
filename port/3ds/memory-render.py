#!/usr/bin/env python3
"""Memory and glyph-cache corrections for the original Nintendo 3DS.
Run after runtime.py and graphics.py. No changes to TLS or system services.
"""
import sys
from pathlib import Path
from runtime import edit

def app(root):
    edit(root / "app/src/main.c", [
        ("#include <signal.h>\n",
         """#include <signal.h>
/* libctru normally reserves up to 32 MiB for linear memory. SDL's
   software renderer uses malloc, not linearAlloc. Leave 16 MiB for
   GPU staging, textures and system graphics; let libctru derive the
   ordinary heap size from the real process resource limit. */
unsigned int __ctru_linear_heap_size = 16u * 1024u * 1024u;
extern unsigned int __ctru_heap_size;
"""),
        ('    lagrange_3ds_debug("DEBUG_START schema/new3ds/mainPriority", 1, new3ds, (unsigned)priority);',
         """    lagrange_3ds_debug("DEBUG_START schema/new3ds/mainPriority", 1, new3ds, (unsigned)priority);
    lagrange_3ds_debug("HEAP_LAYOUT normal/linear", __ctru_heap_size, __ctru_linear_heap_size, 0);"""),
    ])
    edit(root / "app/src/render/text_backend.c", [
        ("#include <string.h>\n",
         """#include <string.h>
extern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);
"""),
        ("""    SDL_SetRenderTarget(current_Text()->render, d->texture);
    SDL_SetRenderDrawColor(current_Text()->render, 0, 0, 0, 0);
    SDL_RenderClear(current_Text()->render);
    SDL_SetRenderTarget(current_Text()->render, NULL);""",
         """    SDL_Renderer *render = current_Text()->render;
    SDL_Texture *previous = SDL_GetRenderTarget(render);
    if (SDL_SetRenderTarget(render, d->texture)) {
        SDL_SetRenderDrawColor(render, 0, 0, 0, 0);
        SDL_RenderClear(render);
    }
    else {
        lagrange_3ds_debug("GLYPH_RESET_FAILED", 0, 0, 0);
    }
    if (!SDL_SetRenderTarget(render, previous))
        lagrange_3ds_debug("GLYPH_RESTORE_FAILED", 0, 0, 0);"""),
        ("""    numOffsetSteps_Glyph_    = get_Window()->pixelRatio < 2.0f   ? 4
                               : get_Window()->pixelRatio < 2.5f ? 3
                                                                  : 2;""",
         """    /* The non-HarfBuzz renderer selects only offsets 0 and 1.
       Avoid allocating/rasterizing two unused subpixel variants. */
    numOffsetSteps_Glyph_ = 2;"""),
        ("    gc->size = mul_I2(cacheDims, init1_I2(iMax(textSize, fontSize_UI)));",
         """    gc->size = mul_I2(cacheDims, init1_I2(iMax(textSize, fontSize_UI)));
    gc->size.x = iMax(gc->size.x, 512);"""),
        ("    SDL_SetTextureScaleMode(gc->texture, SDL_SCALEMODE_NEAREST);",
         """    lagrange_3ds_debug(gc->texture ? "GLYPH_ATLAS_READY w/h/bytes" : "GLYPH_ATLAS_FAILED w/h/bytes",
                       gc->size.x, gc->size.y, (unsigned)gc->size.x * gc->size.y * 4u);
    if (!gc->texture) return;
    SDL_SetTextureScaleMode(gc->texture, SDL_SCALEMODE_NEAREST);"""),
        ("""static void flushGlyphsToCache_(iGlyphCache *cache, iArray *rasters,
                                  SDL_Surface *stagingBuf, SDL_Texture **oldTarget_inout,
                                  iBool *targetChanged_inout) {
    if (isEmpty_Array(rasters)) return;
    SDL_Renderer *render = current_Text()->render;
    SDL_Texture  *bufTex = SDL_CreateTextureFromSurface(render, stagingBuf);
    SDL_SetTextureBlendMode(bufTex, SDL_BLENDMODE_NONE);
    if (!*targetChanged_inout) {
        *targetChanged_inout = iTrue;
        *oldTarget_inout     = SDL_GetRenderTarget(render);
        SDL_SetRenderTarget(render, cache->texture);
    }
    iConstForEach(Array, i, rasters) {
        const iRasterGlyph *rg     = i.value;
        const iRect        *glRect = &rg->glyph->rect[rg->hoff];
        SDL_RenderTexture(render, bufTex,
                       &(SDL_FRect){ rg->rect.pos.x, rg->rect.pos.y,
                                     rg->rect.size.x, rg->rect.size.y },
                       &(SDL_FRect){ glRect->pos.x, glRect->pos.y,
                                     glRect->size.x, glRect->size.y });
        setRasterized_Glyph_(rg->glyph, rg->hoff);
    }
    SDL_DestroyTexture(bufTex);
    clear_Array(rasters);
}""",
         """static iBool flushGlyphsToCache_(iGlyphCache *cache, iArray *rasters,
                                   SDL_Surface *stagingBuf) {
    if (!rasters || isEmpty_Array(rasters)) return iTrue;
    /* SDL's software textures are surfaces. Upload ARGB pixels directly
       instead of changing the active target, allocating a second texture,
       and compositing indexed surfaces through it. White RGB preserves
       font tinting; the palette contains the exact coverage alpha. */
    SDL_Palette *palette = stagingBuf ? SDL_GetSurfacePalette(stagingBuf) : NULL;
    if (!cache->texture || !palette || palette->ncolors != 256 ||
        stagingBuf->format != SDL_PIXELFORMAT_INDEX8 ||
        stagingBuf->w <= 0 || stagingBuf->h <= 0) {
        lagrange_3ds_debug("GLYPH_UPLOAD_INPUT_FAILED", 0, 0, 0);
        return iFalse;
    }
    const int pitch = stagingBuf->w * (int)sizeof(uint32_t);
    uint32_t *argb = malloc((size_t)pitch * stagingBuf->h);
    if (!argb) {
        lagrange_3ds_debug("GLYPH_UPLOAD_OOM", pitch, stagingBuf->h, 0);
        return iFalse;
    }
    if (!SDL_LockSurface(stagingBuf)) {
        free(argb);
        return iFalse;
    }
    for (int y = 0; y < stagingBuf->h; ++y) {
        const uint8_t *src = (const uint8_t *)stagingBuf->pixels + y * stagingBuf->pitch;
        uint32_t *dst = argb + y * stagingBuf->w;
        for (int x = 0; x < stagingBuf->w; ++x)
            dst[x] = ((uint32_t)palette->colors[src[x]].a << 24) | 0x00ffffffu;
    }
    SDL_UnlockSurface(stagingBuf);
    iBool ok = iTrue;
    iConstForEach(Array, i, rasters) {
        const iRasterGlyph *rg = i.value;
        const iRect *gl = &rg->glyph->rect[rg->hoff];
        const iRect *sr = &rg->rect;
        if (sr->pos.x < 0 || sr->pos.y < 0 ||
            sr->size.x != gl->size.x || sr->size.y != gl->size.y ||
            sr->size.x <= 0 || sr->size.y <= 0 ||
            sr->pos.x + sr->size.x > stagingBuf->w ||
            sr->pos.y + sr->size.y > stagingBuf->h ||
            gl->pos.x < 0 || gl->pos.y < 0 ||
            gl->pos.x + gl->size.x > cache->size.x ||
            gl->pos.y + gl->size.y > cache->size.y ||
            !SDL_UpdateTexture(cache->texture,
                               &(SDL_Rect){gl->pos.x, gl->pos.y, gl->size.x, gl->size.y},
                               argb + sr->pos.y * stagingBuf->w + sr->pos.x, pitch)) {
            lagrange_3ds_debug("GLYPH_UPLOAD_FAILED w/h/offset",
                               gl->size.x, gl->size.y, rg->hoff);
            ok = iFalse;
            break;
        }
        setRasterized_Glyph_(rg->glyph, rg->hoff);
    }
    free(argb);
    clear_Array(rasters);
    return ok;
}"""),
        ("""    SDL_Texture *oldTarget       = NULL;
    iBool        isTargetChanged = iFalse;""",
         """    if (!cache->texture || !numGlyphIndices) return;"""),
        ("""                SDL_SetSurfaceBlendMode(buf, SDL_BLENDMODE_NONE);
                SDL_SetSurfacePalette(buf, palette);""",
         """                if (!buf || !SDL_SetSurfaceBlendMode(buf, SDL_BLENDMODE_NONE) ||
                    !SDL_SetSurfacePalette(buf, palette)) {
                    lagrange_3ds_debug("GLYPH_STAGING_FAILED", bufSize.x, bufSize.y, 0);
                    goto cleanupGlyphs;
                }
                memset(buf->pixels, 0, (size_t)buf->pitch * buf->h);"""),
        ("""                        SDL_BlitSurface(surfaces[i], NULL, buf,
                                        &(SDL_Rect){ bufX, 0, w, h });
                        pushBack_Array(rasters,""",
         """                        /* The rasterizer (FreeType in this build; STB otherwise)
                           supplies raw 8-bit coverage indices. Copy rows without
                           invoking SDL palette/blend conversion. */
                        if (surfaces[i]->format != SDL_PIXELFORMAT_INDEX8 ||
                            h <= 0 || h > buf->h || w <= 0 || w != surfaces[i]->w ||
                            !SDL_LockSurface(surfaces[i])) {
                            lagrange_3ds_debug("GLYPH_STAGING_BLIT_FAILED", w, h, 0);
                            /* Clean up all surfaces before leaving this iteration. */
                            for (size_t k = 0; k < 4; ++k) {
                                if (surfaces[k]) {
                                    if (surfaces[k]->flags & SDL_SURFACE_PREALLOCATED)
                                        free(surfaces[k]->pixels);
                                    SDL_DestroySurface(surfaces[k]);
                                }
                            }
                            goto cleanupGlyphs;
                        }
                        for (int y = 0; y < h; ++y) {
                            memcpy((uint8_t *)buf->pixels + y * buf->pitch + bufX,
                                   (const uint8_t *)surfaces[i]->pixels + y * surfaces[i]->pitch,
                                   (size_t)w);
                        }
                        SDL_UnlockSurface(surfaces[i]);
                        pushBack_Array(rasters,"""),
        ("""        flushGlyphsToCache_(cache, rasters, buf, &oldTarget, &isTargetChanged);
        if (buf && rasters && isEmpty_Array(rasters)) bufX = 0;
    }
    if (rasters) delete_Array(rasters);
    if (buf) SDL_DestroySurface(buf);
    if (isTargetChanged) SDL_SetRenderTarget(current_Text()->render, oldTarget);""",
         """        if (!flushGlyphsToCache_(cache, rasters, buf)) break;
        if (buf && rasters && isEmpty_Array(rasters)) bufX = 0;
    }
cleanupGlyphs:
    if (rasters) delete_Array(rasters);
    if (buf) SDL_DestroySurface(buf);"""),
    ])
    edit(root / "app/src/render/text_simple.c", [
        ("            SDL_RenderTexture(render,\n                              cache,",
         """            if (cache && isRasterized_Glyph_(glyph, hoff))
                SDL_RenderTexture(render,
                              cache,"""),
    ])
    edit(root / "app/src/ui/visbuf.c", [
        ('#include "util.h"\n', """#include "util.h"
extern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);
"""),
        ("    if (!d->buffers[0].texture || !isEqual_I2(texSize, d->texSize) ||",
         """    if (texSize.x <= 0 || texSize.y <= 0 || !numBuffers || numBuffers > maxPages_VisBuf)
        return iFalse;
    if (!d->buffers[0].texture || !isEqual_I2(texSize, d->texSize) ||"""),
        ("            SDL_SetTextureBlendMode(tex->texture, SDL_BLENDMODE_NONE);",
         """            if (!tex->texture || !SDL_SetTextureBlendMode(tex->texture, SDL_BLENDMODE_NONE)) {
                lagrange_3ds_debug("VISBUF_ALLOC_FAILED w/h/count", texSize.x, texSize.y, numBuffers);
                /* All-or-nothing allocation. Never treat a partially
                   allocated buffer set as valid on a later frame. */
                dealloc_VisBuf(d);
                return iFalse;
            }"""),
        ("    return allocTextures_VisBuf_(\n        d, init_I2(size.x, (size.y / 2 / granularity + 1) * granularity), maxBuffers_VisBuf);",
         """    if (size.x <= 0 || size.y <= 0 || granularity <= 0) return iFalse;
    return allocTextures_VisBuf_(
        d, init_I2(size.x, (size.y / 2 / granularity + 1) * granularity), maxBuffers_VisBuf);"""),
        ("    if (equal_Rangei(vis, d->vis)) {",
         """    if (!d->buffers[0].texture || d->texSize.y <= 0) return iFalse;
    if (equal_Rangei(vis, d->vis)) {"""),
        ("        SDL_FRect dst = { (float) topLeft.x,",
         """        if (!buf->texture) continue;
        SDL_FRect dst = { (float) topLeft.x,"""),
        ("    const iVisBufTexture *buf = d->buffers + index;\n    SDL_RenderTexture",
         """    if (index >= d->numBuffers) return;
    const iVisBufTexture *buf = d->buffers + index;
    if (!buf->texture) return;
    SDL_RenderTexture"""),
    ])
    edit(root / "app/src/ui/listwidget.c", [
        ("    alloc_VisBuf(d->visBuf, visBufSize, d->itemHeight);",
         """    alloc_VisBuf(d->visBuf, visBufSize, d->itemHeight);
    if (!d->visBuf->buffers[0].texture) return;"""),
    ])
    edit(root / "app/src/doc/draw.c", [
        ("    beginTarget_Paint(&p, dbuf->sideIconBuf);",
         """    if (!dbuf->sideIconBuf) return;
    beginTarget_Paint(&p, dbuf->sideIconBuf);"""),
        ("    makePaletteGlobal_GmDocument(ctx->view->doc);\n    beginTarget_Paint(p, buf);",
         """    if (!buf) return NULL;
    makePaletteGlobal_GmDocument(ctx->view->doc);
    beginTarget_Paint(p, buf);"""),
    ])

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: memory-render.py SOURCE_ROOT")
    app(Path(sys.argv[1]))
