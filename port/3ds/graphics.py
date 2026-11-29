#!/usr/bin/env python3
"""3DS graphics corrections and opt-in native GPU presentation.
Applied after handheld-ui.py and runtime.py. All anchors are checked.
"""
import sys
from pathlib import Path
from runtime import edit

def sdl(root):
    # SW_ActivateRenderer previously chose a window surface whenever the
    # window was invalidated, even when the renderer had an active texture.
    # SW_WindowEvent also clears both cached pointers on pixel-size events.
    edit(root / "src/render/software/SDL_render_sw.c", [
        ("    SDL_Window *window = renderer->window;\n\n    if (!data->surface) {",
         """    SDL_Window *window = renderer->window;
    if (renderer->target) {
        /* The current native texture is authoritative. A resize of the
           window must not redirect offscreen commands into that window. */
        data->surface = (SDL_Surface *)renderer->target->internal;
        return data->surface;
    }

    if (!data->surface) {"""),
    ])
    # Propagate queue/presentation errors instead of unconditionally
    # reporting success. Limit this correction to the target build.
    edit(root / "src/render/SDL_render.c", [
        ("    FlushRenderCommands(renderer); // time to send everything to the GPU!\n\n#if DONT_DRAW_WHILE_HIDDEN",
         """    if (!FlushRenderCommands(renderer)) return false;

#if DONT_DRAW_WHILE_HIDDEN"""),
        ("        SDL_SimulateRenderVSync(renderer);\n    }\n    return true;\n}\n\nstatic void SDL_DestroyTextureInternal",
         """        SDL_SimulateRenderVSync(renderer);
    }
    return presented;
}

static void SDL_DestroyTextureInternal"""),
    ])
    # The browser (and standalone regression probe) supplies these weak
    # hooks; ordinary SDL clients do not acquire a new library dependency.
    edit(root / "src/video/n3ds/SDL_n3dsvideo.c", [
        ("    gfxExit();",
         """    extern void lagrange_3ds_gpu_shutdown(void) __attribute__((weak));
    if (lagrange_3ds_gpu_shutdown) lagrange_3ds_gpu_shutdown();
    gfxExit();"""),
    ])
    edit(root / "src/video/n3ds/SDL_n3dsframebuffer.c", [
        ("        static Uint64 lastSample;",
         """        extern int lagrange_3ds_gpu_present(const void *, int) __attribute__((weak));
        static Uint64 lastSample;"""),
        ("begin - lastSample >= 2000", "begin - lastSample >= 5000"),
        ("        const Uint64 copyStart = SDL_GetTicks();",
         """        const Uint64 copyStart = SDL_GetTicks();
        if (lagrange_3ds_gpu_present) {
            const int result = lagrange_3ds_gpu_present(surface->pixels, surface->pitch);
            if (result < 0) return SDL_SetError("Native GPU presentation failed");
            if (result > 0) {
                /* The GPU path owns transfer and swap for both screens. */
                static bool gpuReported;
                if (!gpuReported) {
                    FILE *proof = fopen("sdmc:/3ds/lagrange/cache/first-frame.ok", "w");
                    if (proof) {
                        fputs("LAGRANGE_3DS_FIRST_FRAME", proof);
                        fclose(proof);
                        gpuReported = true;
                    }
                }
                return true;
            }
        }"""),
        # Physical scanout is already confirmed. Remove the intrusive
        # per-frame diagnostic squares, retain periodic pixel statistics.
        ("""            /* Three 12x8 RGB blocks on each screen, written directly to
               the native framebuffer, independent of SDL/widget drawing.
               Diagnostic only; remove once physical scanout is validated. */
            if (lagrange_3ds_debug) {
                for (int x = 0; x < 36; ++x) {
                    for (int y = 0; y < 8; ++y) {
                        u8 *p = dst + 3 * GetDestOffset(x, y, fbw);
                        p[0] = x >= 24 ? 255 : 0;
                        p[1] = x >= 12 && x < 24 ? 255 : 0;
                        p[2] = x < 12 ? 255 : 0;
                    }
                }
            }
""", ""),
    ])

def app(root):
    edit(root / "app/src/render/paint.h", [
        ("void    init_Paint          (iPaint *);",
         """void    init_Paint          (iPaint *);
iBool   resetFrame_Paint    (SDL_Renderer *);
iBool   frameValid_Paint    (void);"""),
    ])
    edit(root / "app/src/render/paint.c", [
        ("static iArray clipStack_; /* ClipEntry[] */",
         """static iArray clipStack_; /* ClipEntry[] */
static iBool frameFailed_;
extern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);"""),
        ("static iBool activeClip_(",
         """/* Window and texture viewports are separate coordinate spaces.
   Reset only at a top-level frame boundary, never during nested draws. */
iBool resetFrame_Paint(SDL_Renderer *render) {
    initClipStack_();
    clear_Array(&clipStack_);
    origin_Paint = zero_I2();
    frameFailed_ = !SDL_SetRenderTarget(render, NULL) ||
                   !SDL_SetRenderViewport(render, NULL) ||
                   !SDL_SetRenderClipRect(render, NULL);
    if (frameFailed_) lagrange_3ds_debug("FRAME_RESET_FAILED", 0, 0, 0);
    return !frameFailed_;
}
iBool frameValid_Paint(void) { return !frameFailed_; }

static iBool activeClip_("""),
        ("    if (isEqual_I2(zero_I2(), origin_Paint)) {\n        rect = intersect_Rect(rect, rect_Root(get_Root()));",
         """    if (!target && current_Root()) {
        rect = intersect_Rect(rect, rect_Root(current_Root()));"""),
        ("    if (numRoots_Window(get_Window()) > 1 && isEqual_I2(zero_I2(), origin_Paint)) {",
         """    if (!SDL_GetRenderTarget(renderer_Paint_(d)) && current_Root() &&
        numRoots_Window(get_Window()) > 1) {"""),
        ("        origin_Paint = zero_I2();\n        SDL_SetRenderTarget(rend, target);\n        d->setTarget = target;",
         """        if (!target || !SDL_SetRenderTarget(rend, target)) {
            frameFailed_ = iTrue;
            lagrange_3ds_debug("PAINT_TARGET_FAILED", target != NULL, 0, 0);
            return;
        }
        origin_Paint = zero_I2();
        d->setTarget = target;"""),
        ("        SDL_SetRenderTarget(renderer_Paint_(d), d->oldTarget);\n        origin_Paint = d->oldOrigin;",
         """        if (!SDL_SetRenderTarget(renderer_Paint_(d), d->oldTarget)) {
            frameFailed_ = iTrue;
            lagrange_3ds_debug("PAINT_RESTORE_FAILED", 0, 0, 0);
        }
        origin_Paint = d->oldOrigin;"""),
    ])
    edit(root / "app/src/ui/window.c", [
        ("    d->isExposed     = (deviceType_App() != desktop_AppDeviceType);",
         """    /* Both native LCDs are visible whenever APT grants GPU access.
       No desktop window-manager expose event is required. */
    d->isExposed     = iTrue;"""),
        ("    iWindow *oldWin = get_Window();\n    setCurrent_Window(d);\n    iPaint p;",
         """    iWindow *oldWin = get_Window();
    setCurrent_Window(d);
    if (!resetFrame_Paint(d->render)) {
        setCurrent_Window(oldWin);
        isDrawing_ = iFalse;
        return;
    }
    iPaint p;"""),
        ("    iPaint p;\n    init_Paint(&p);\n    if (d->backBuf) {\n        SDL_SetRenderTarget(d->base.render, d->backBuf);",
         """    if (!resetFrame_Paint(w->render)) {
        isDrawing_ = iFalse;
        return;
    }
    iPaint p;
    init_Paint(&p);
    if (d->backBuf) {
        if (!SDL_SetRenderTarget(d->base.render, d->backBuf)) {
            lagrange_3ds_debug("WINDOW_BACKBUF_FAILED", 0, 0, 0);
            isDrawing_ = iFalse;
            return;
        }"""),
        ("    present_Window_(d->render);\n    setCurrent_Window(oldWin);",
         """    if (frameValid_Paint() && !SDL_GetRenderTarget(d->render))
        present_Window_(d->render);
    else
        lagrange_3ds_debug("WINDOW_FRAME_DISCARDED", 0, 0, 0);
    setCurrent_Window(oldWin);"""),
        ("    present_Window_(w->render);\n    isDrawing_ = iFalse;",
         """    if (frameValid_Paint() && !SDL_GetRenderTarget(w->render))
        present_Window_(w->render);
    else
        lagrange_3ds_debug("WINDOW_FRAME_DISCARDED", 0, 0, 0);
    isDrawing_ = iFalse;"""),
    ])
    edit(root / "app/src/ui/root.c", [
        ("    setBackgroundColor_Widget(panelSpace, uiBackground_ColorId);\n    addChildFlags_Widget(div, iClob(panelSpace), expand_WidgetFlag);",
         """    /* Layout spacer only: no opaque overlay and no input interception. */
    addChildFlags_Widget(div, iClob(panelSpace),
                         expand_WidgetFlag | unhittable_WidgetFlag);"""),
        ("    if (navBar) {\n        removeChild_Widget(parent_Widget(navBar), navBar);\n        insertChildAfter_Widget(div, navBar, indexOfChild_Widget(div, findChild_Widget(div, \"stack\")));\n        iRelease(navBar);\n        setVisualOffset_Widget(navBar, 0, 0, 0);\n    }",
         """    if (navBar) {
        iWidget *stack = findChild_Widget(div, "stack");
        if (stack && parent_Widget(navBar) &&
            (parent_Widget(navBar) != div ||
             indexOfChild_Widget(div, navBar) != indexOfChild_Widget(div, stack) + 1)) {
            removeChild_Widget(parent_Widget(navBar), navBar);
            insertChildAfter_Widget(div, navBar, indexOfChild_Widget(div, stack));
            iRelease(navBar);
        }
        setFlags_Widget(navBar, hidden_WidgetFlag | collapse_WidgetFlag, iFalse);
        setVisualOffset_Widget(navBar, 0, 0, 0);
    }"""),
        ("    if (bottomBar) {\n        setFlags_Widget(bottomBar, hidden_WidgetFlag, iFalse);\n        setVisualOffset_Widget(bottomBar, 0, 0, 0);",
         """    if (bottomBar) {
        setFlags_Widget(bottomBar, hidden_WidgetFlag | collapse_WidgetFlag, iFalse);
        setVisualOffset_Widget(bottomBar, 0, 0, 0);"""),
    ])
    # Invalidation can precede texture allocation. Do not clear the window
    # as though it were an unallocated list texture.
    edit(root / "app/src/ui/listwidget.c", [
        ("    iVisBufTexture *vbuf = &d->buffers[index];\n    const iListWidget *list = vbuf->user;",
         """    iVisBufTexture *vbuf = &d->buffers[index];
    if (!vbuf->texture) return;
    const iListWidget *list = vbuf->user;"""),
    ])
    edit(root / "app/src/ui/widget.c", [
        # Avoid speculative opaque-region culling for this unusual layout;
        # hidden/deferred widget semantics remain intact.
        ("        if (isFullyContainedByOther_Rect(bounds, *fullyMasked)) {",
         """        /* The dual-screen layout includes displaced widgets and
           overlays; do not infer opacity from a single bounding box. */
        *fullyMasked = zero_Rect();
        if (isFullyContainedByOther_Rect(bounds, *fullyMasked)) {"""),
        ("    if (!isEqual_I2(d->size, size)) {\n        d->size = size;",
         """    if (!d->texture || !isEqual_I2(d->size, size)) {
        d->size = size;"""),
        ("static void beginBufferDraw_Widget_(const iWidget *d) {",
         "static iBool beginBufferDraw_Widget_(const iWidget *d) {"),
        ("        SDL_SetRenderTarget(render, d->drawBuf->texture);\n//        SDL_SetRenderDrawColor",
         """        if (!d->drawBuf->texture || !SDL_SetRenderTarget(render, d->drawBuf->texture)) {
            SDL_SetRenderTarget(render, d->drawBuf->oldTarget);
            release_WidgetDrawBuffer(d->drawBuf);
            return iFalse;
        }
//        SDL_SetRenderDrawColor"""),
        ("//        fflush(stdout);\n    }\n}\n\nstatic void endBufferDraw_Widget_",
         """//        fflush(stdout);
    }
    return iTrue;
}

static void endBufferDraw_Widget_"""),
        ("    const iBool isBuffered = d->drawBuf && fitsDrawBuffer_Widget_(d);",
         "    iBool isBuffered = d->drawBuf && fitsDrawBuffer_Widget_(d);"),
        ("            beginBufferDraw_Widget_(d);", "            isBuffered = beginBufferDraw_Widget_(d);"),
    ])

if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("sdl", "app"):
        raise SystemExit("usage: graphics.py {sdl|app} SOURCE_ROOT")
    (sdl if sys.argv[1] == "sdl" else app)(Path(sys.argv[2]))
