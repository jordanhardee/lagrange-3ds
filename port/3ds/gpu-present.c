/* Optional PICA200 presentation bridge. SDL still rasterizes the widgets.
 * Uses devkitPro's supported Citro2D screen targets, one GPU-tiled texture
 * and a single frame submission. No simultaneous CPU framebuffer writes.
 * Opt in via sdmc:/3ds/lagrange/gpu-present.enable until hardware acceptance.
 */
#include <3ds.h>
#include <citro2d.h>
#include <citro3d.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

#define TEX_W 512u
#define TEX_H 512u
#define STAGING_BYTES (TEX_W * TEX_H * sizeof(u32))
static bool checked, enabled, c3d, c2d, textureReady, active;
static C3D_Tex texture;
static C3D_RenderTarget *topTarget, *bottomTarget;
static u32 *staging;
extern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned) __attribute__((weak));

static void trace(const char *label) {
    if (lagrange_3ds_debug) lagrange_3ds_debug(label, 0, 0, 0);
}

void lagrange_3ds_gpu_shutdown(void) {
    /* Target deletion waits for the submitted GPU queue before releasing
       resources sampled by that queue. Follow normal Citro2D shutdown. */
    if (topTarget) C3D_RenderTargetDelete(topTarget);
    if (bottomTarget) C3D_RenderTargetDelete(bottomTarget);
    topTarget = bottomTarget = NULL;
    if (textureReady) C3D_TexDelete(&texture);
    textureReady = false;
    if (c2d) C2D_Fini();
    if (c3d) C3D_Fini();
    c2d = c3d = active = false;
    if (staging) linearFree(staging);
    staging = NULL;
}

static bool initialize(void) {
    if (!(c3d = C3D_Init(C3D_DEFAULT_CMDBUF_SIZE))) return false;
    if (!(c2d = C2D_Init(32))) goto fail;
    topTarget = C2D_CreateScreenTarget(GFX_TOP, GFX_LEFT);
    bottomTarget = C2D_CreateScreenTarget(GFX_BOTTOM, GFX_LEFT);
    if (!topTarget || !bottomTarget) goto fail;
    staging = linearAlloc(STAGING_BYTES);
    if (!staging) goto fail;
    memset(staging, 0, STAGING_BYTES);
    /* RGB8 makes the final composited browser image opaque regardless
       of alpha values left in the software window surface. */
    if (!(textureReady = C3D_TexInit(&texture, TEX_W, TEX_H, GPU_RGB8))) goto fail;
    C3D_TexSetFilter(&texture, GPU_NEAREST, GPU_NEAREST);
    C3D_TexSetWrap(&texture, GPU_CLAMP_TO_EDGE, GPU_CLAMP_TO_EDGE);
    C2D_Prepare();
    active = true;
    trace("GPU_PRESENTER_READY");
    return true;
fail:
    lagrange_3ds_gpu_shutdown();
    return false;
}

bool lagrange_3ds_gpu_active(void) { return active; }

/* 0: CPU path; 1: GPU frame submitted; -1: error, do not mix backends. */
int lagrange_3ds_gpu_present(const void *pixels, int pitch) {
    if (!checked) {
        checked = true;
        FILE *flag = fopen("sdmc:/3ds/lagrange/gpu-present.enable", "rb");
        if (flag) { fclose(flag); enabled = true; }
    }
    if (!enabled) return 0;
    if (!pixels || pitch < 400 * (int)sizeof(u32) || !gspHasGpuRight()) return -1;
    if (!active && !initialize()) {
        trace("GPU_PRESENTER_INIT_FAILED");
        enabled = false;
        return 0; /* nothing submitted, safe to continue with CPU */
    }
    /* GPU converts linear RGBA8 to tiled RGB8. Texture dimensions and
       pitch satisfy power-of-two and transfer alignment requirements. */
    for (unsigned y = 0; y < 480; ++y)
        memcpy(staging + y * TEX_W, (const u8 *)pixels + y * (size_t)pitch, 400 * sizeof(u32));
    if (R_FAILED(GSPGPU_FlushDataCache(staging, STAGING_BYTES))) {
        trace("GPU_UPLOAD_FLUSH_FAILED");
        return -1;
    }
    const u32 flags = GX_TRANSFER_FLIP_VERT(0) | GX_TRANSFER_OUT_TILED(1) |
                      GX_TRANSFER_RAW_COPY(0) | GX_TRANSFER_IN_FORMAT(GX_TRANSFER_FMT_RGBA8) |
                      GX_TRANSFER_OUT_FORMAT(GX_TRANSFER_FMT_RGB8) |
                      GX_TRANSFER_SCALING(GX_TRANSFER_SCALE_NO);
    /* This call waits for earlier queued GPU work before uploading. */
    C3D_SyncDisplayTransfer(staging, GX_BUFFER_DIM(TEX_W, TEX_H),
                            (u32 *)texture.data, GX_BUFFER_DIM(TEX_W, TEX_H), flags);
    if (!C3D_FrameBegin(C3D_FRAME_SYNCDRAW)) return -1;
    static const Tex3DS_SubTexture top = {
        .width = 400, .height = 240, .left = 0, .top = 1,
        .right = 400.0f / TEX_W, .bottom = 1 - 240.0f / TEX_H
    };
    static const Tex3DS_SubTexture bottom = {
        .width = 320, .height = 240, .left = 40.0f / TEX_W, .top = 1 - 240.0f / TEX_H,
        .right = 360.0f / TEX_W, .bottom = 1 - 480.0f / TEX_H
    };
    C2D_TargetClear(topTarget, C2D_Color32(0,0,0,255));
    C2D_SceneBegin(topTarget);
    const bool topOK = C2D_DrawImageAt((C2D_Image){ &texture, &top }, 0, 0, 0.5f, NULL, 1, 1);
    C2D_TargetClear(bottomTarget, C2D_Color32(0,0,0,255));
    C2D_SceneBegin(bottomTarget);
    const bool bottomOK = C2D_DrawImageAt((C2D_Image){ &texture, &bottom }, 0, 0, 0.5f, NULL, 1, 1);
    C3D_FrameEnd(0);
    return topOK && bottomOK ? 1 : -1;
}
