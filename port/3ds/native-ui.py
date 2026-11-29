#!/usr/bin/env python3
"""3DS interaction/layout pass. Applied after the working memory-render fix."""
import sys
from pathlib import Path
from runtime import edit

def app(root):
    edit(root / "app/src/ui/root.h", [
        ("iRect       safeRect_Root                       (const iRoot *);",
         """iRect       safeRect_Root                       (const iRoot *);
iRect       panelRect_3ds_Root                  (const iRoot *);"""),
    ])
    edit(root / "app/src/ui/root.c", [
        ("iRect safeRect_Root(const iRoot *d) {",
         """/* Only overlay/control layout uses the touch display's safe area.
   The full root and document remain 400 pixels wide. */
iRect panelRect_3ds_Root(const iRoot *d) {
    return intersect_Rect(rect_Root(d), init_Rect(40, 240, 320, 240));
}
iRect safeRect_Root(const iRoot *d) {"""),
        ("        setPadding_Widget(navBar, hPad, topPad, hPad, botPad);",
         "        setPadding_Widget(navBar, 40 + hPad, topPad, 40 + hPad, botPad);"),
        ("        setId_Widget(toolBar, \"toolbar\");",
         """        setId_Widget(toolBar, "toolbar");
        setPadding_Widget(bottomBar, 40, 0, 40, 0);"""),
        ("    const iBool isNarrow = !isPhone && isNarrow_Root(navBar->root);",
         "    const iBool isNarrow = iTrue; /* the physical touch display is 320 pixels */"),
        ("    arrange_Widget(d->widget);\n    refresh_Widget(d->widget);\n    return;\n#endif",
         """    if (search) setPadding_Widget(search, 40, 0, 40, 0);
    if (bottomBar) setPadding_Widget(bottomBar, 40, 0, 40, 0);
    arrange_Widget(d->widget);
    refresh_Widget(d->widget);
    return;
#endif"""),
    ])
    # Keep the existing phone UI but use low-DPI physical pixel metrics.
    edit(root / "app/src/ui/metrics.c", [
        ("#   define defaultFontSize_Metrics     18", "#   define defaultFontSize_Metrics     13"),
        ("#   define defaultGap_Metrics          4", "#   define defaultGap_Metrics          3"),
        ("        frame_UI    = isMobile_Platform() ? 2 : 1;", "        frame_UI    = 1;"),
        ("    radius_UI = isMobile_Platform() ? 2 * gap_UI : prefs_App()->squareCorners ? 0 : gap_UI;",
         "    radius_UI = 0; /* flat opaque widgets avoid expensive software rounded corners */"),
    ])
    edit(root / "app/src/ui/window.c", [
        ("static float initialUiScale_ = 1.25f;", "static float initialUiScale_ = 1.0f;"),
        ("static float displayScale_Window_(const iWindow *d) {",
         """static float displayScale_Window_(const iWindow *d) {
    if (d) return 1.0f; /* use LCD pixel metrics, not mobile DPI scaling */"""),
        ("    if (hide) {\n        SDL_HideCursor();\n    }\n    else {\n        SDL_ShowCursor();\n    }",
         """    iUnused(hide);
    SDL_HideCursor();"""),
        ("void setCursor_Window(iWindow *d, int cursor) {",
         """void setCursor_Window(iWindow *d, int cursor) {
    iUnused(d); iUnused(cursor);
    return; /* no mouse cursor on a stylus device */"""),
    ])
    edit(root / "app/src/ui/sidebarwidget.c", [
        ("    iRect r = safeRect_Root(root);", "    iRect r = panelRect_3ds_Root(root);"),
        ("    setFixedSize_Widget(w, init_I2(-1, bottom_Rect(panelRect_3ds_(w->root)) - d->midSheetTop));\n    setPos_Widget(w, init_I2(0, d->midSheetTop));",
         """    const iRect area = panelRect_3ds_(w->root);
    setFlags_Widget(w, resizeToParentWidth_WidgetFlag, iFalse);
    setFixedSize_Widget(w, init_I2(area.size.x, bottom_Rect(area) - d->midSheetTop));
    setPos_Widget(w, init_I2(area.pos.x, d->midSheetTop));"""),
    ])
    edit(root / "app/src/ui/menu.c", [
        ("    const iRect rootRect        = rect_Root(d->root);",
         "    const iRect rootRect        = panelRect_3ds_Root(d->root);"),
        ("            setFixedSize_Widget(d, init_I2(iMin(rootSize.x, rootSize.y), -1));",
         "            setFixedSize_Widget(d, init_I2(rootSize.x, -1));"),
        ("    refresh_Widget(d);\n    if (postCommands) {\n        postCommand_Widget(d, \"menu.opened\");",
         """    /* Long menus start at the touch viewport's top and use the existing
       overflow scroller. Short menus are anchored to the bottom edge. */
    d->overflowTopMargin = 0;
    setFlags_Widget(d, focusRoot_WidgetFlag | overflowScrollable_WidgetFlag, iTrue);
    d->rect.pos = windowToLocal_Widget(d, init_I2(rootRect.pos.x,
        iMax(top_Rect(rootRect), bottom_Rect(rootRect) - height_Widget(d))));
    refresh_Widget(d);
    if (postCommands) {
        postCommand_Widget(d, "menu.opened");"""),
        ("                    init_I2(0, bottom_Rect(safeRect_Root(menu->root)) - menu->rect.size.y)).y;",
         """                    init_I2(0, iMax(240, bottom_Rect(panelRect_3ds_Root(menu->root)) -
                                                  menu->rect.size.y))).y;"""),
    ])
    edit(root / "app/src/ui/dialog.c", [
        ("    const iRect safeRoot = safeRect_Root(dlg->root);\n    const iInt2 rootSize = safeRoot.size;",
         "    const iRect safeRoot = panelRect_3ds_Root(dlg->root);\n    const iInt2 rootSize = safeRoot.size;"),
        ("        const iRect safeRoot = safeRect_Root(dlg->root);\n        const iInt2 rootSize = safeRoot.size;",
         "        const iRect safeRoot = panelRect_3ds_Root(dlg->root);\n        const iInt2 rootSize = safeRoot.size;"),
        ("height_Rect(visibleRect_Root(dlg->root))", "height_Rect(panelRect_3ds_Root(dlg->root))"),
        ("bottom_Rect(visibleRect_Root(widget->root))", "bottom_Rect(panelRect_3ds_Root(widget->root))"),
        ("top_Rect(visibleRect_Root(widget->root))", "top_Rect(panelRect_3ds_Root(widget->root))"),
    ])
    edit(root / "app/src/ui/mobile.c", [
        ("    const int safeWidth = safeRect_Root(get_Root()).size.x;",
         "    const int safeWidth = panelRect_3ds_Root(get_Root()).size.x;"),
        ("        const iRect   safeRoot     = safeRect_Root(mainDetailSplit->root);",
         "        const iRect   safeRoot     = panelRect_3ds_Root(mainDetailSplit->root);"),
        ("            setPos_Widget(mainDetailSplit,\n                          sub_I2(topLeft_Rect(safeRoot),\n                                 topLeft_Rect(rect_Root(mainDetailSplit->root))));",
         "            setPos_Widget(mainDetailSplit, zero_I2());"),
        ("    setFlags2_Widget(panels, fadeBackground_WidgetFlag2 | sheet_WidgetFlag2, iTrue);",
         """    setFlags_Widget(panels, resizeToParentWidth_WidgetFlag | resizeToParentHeight_WidgetFlag |
                            moveToParentBottomEdge_WidgetFlag | centerHorizontal_WidgetFlag, iFalse);
    setFlags_Widget(panels, fixedPosition_WidgetFlag, iTrue);
    setFixedSize_Widget(panels, init_I2(320, isFullHeight ? 240 : -1));
    setPos_Widget(panels, init_I2(40, 240));
    setFlags2_Widget(panels, sheet_WidgetFlag2, iTrue);"""),
        ("    if (isIncoming) {\n        switch (dir) {",
         """    if (isIncoming && sheet->root && parent_Widget(sheet) == sheet->root->widget) {
        const iRect area = panelRect_3ds_Root(sheet->root);
        setFlags_Widget(sheet, resizeToParentWidth_WidgetFlag | centerHorizontal_WidgetFlag |
                               moveToParentBottomEdge_WidgetFlag, iFalse);
        setFlags_Widget(sheet, fixedPosition_WidgetFlag, iTrue);
        setFixedSize_Widget(sheet, init_I2(area.size.x, isFullSizePanel_(sheet) ? area.size.y : -1));
        arrange_Widget(sheet);
        setPos_Widget(sheet, init_I2(area.pos.x,
            iMax(area.pos.y, bottom_Rect(area) - height_Widget(sheet))));
        setVisualOffset_Widget(sheet, 0, 0, 0);
        return;
    }
    if (isIncoming) {
        switch (dir) {"""),
        ("    if (isIncoming) {\n        setVisualOffset_Widget(sheet, maxOffset, 0, 0);\n        setVisualOffset_Widget(sheet, 0, 330, easeOut_AnimFlag | softer_AnimFlag);",
         """    if (isIncoming) {
        setVisualOffset_Widget(sheet, 0, 0, 0);"""),
    ])
    edit(root / "app/src/ui/widget.c", [
        ("    iRect rect = visibleRect_Root(d->root);\n    for (const iWidget *w = d;",
         """    iRect rect = panelRect_3ds_Root(d->root);
    for (const iWidget *w = d;"""),
        ("    const int   winTop  = iMax(top_Rect(safeRect_Root(d->root)), top_Rect(visRect)) +",
         "    const int   winTop  = iMax(top_Rect(panelRect_3ds_Root(d->root)), top_Rect(visRect)) +"),
        ("int roundCorners_Widget(const iWidget *d, int *radius) {",
         """int roundCorners_Widget(const iWidget *d, int *radius) {
    if (!radius_UI) { *radius = 0; return 0; }"""),
        ("int groupCorners_Widget(const iWidget *d, int *radius) {",
         """int groupCorners_Widget(const iWidget *d, int *radius) {
    if (!radius_UI) { *radius = 0; return 0; }"""),
        ("    const iBool isShadowStyle = (d->flags & keepOnTop_WidgetFlag) != 0;",
         "    const iBool isShadowStyle = iFalse; /* PICA presenter does not accelerate CPU shadows */"),
        ("    if (isFaded) {\n        drawBackgroundFade_Widget_(d);\n    }",
         """    /* Keep the upper document readable while the touchscreen is modal.
       No full-canvas translucent fade on the ARM11. */
    iUnused(isFaded);"""),
        ("        drawBackgroundFade_Widget_(d);\n    }\n}\n\nvoid drawLayerEffects_Widget",
         """        /* No full-canvas overlay fade on 3DS. */
    }
}

void drawLayerEffects_Widget"""),
        ("        class_Widget(vis->widget)->draw(vis->widget);",
         """        /* Keep on-top menus, sheets and sidebar on the touchscreen.
           Apply the clip to the window; nested offscreen targets have
           their own coordinates and are restored by the paint layer. */
        if (vis->widget != d &&
            ((vis->widget->flags & keepOnTop_WidgetFlag) ||
             (vis->widget->flags2 & sheet_WidgetFlag2))) {
            iPaint panelClip;
            init_Paint(&panelClip);
            setClip_Paint(&panelClip, panelRect_3ds_Root(d->root));
            class_Widget(vis->widget)->draw(vis->widget);
            unsetClip_Paint(&panelClip);
        }
        else {
            class_Widget(vis->widget)->draw(vis->widget);
        }"""),
    ])
    edit(root / "app/src/ui/documentwidget.c", [
        ('#include "documentwidget.h"', '#include "documentwidget.h"\n#include "gamepad.h"'),
        ("isScrollableWithWheel_DocumentWidget_(const iDocumentWidget *d) {",
         """isScrollableWithWheel_DocumentWidget_(const iDocumentWidget *d, const SDL_MouseWheelEvent *wheel) {
    if (wheel->which == mouseId_Gamepad) {
        return wheel->mouse_y < 240 && document_Root(constAs_Widget(d)->root) == d;
    }"""),
        ("             isScrollableWithWheel_DocumentWidget_(d)) {",
         "             isScrollableWithWheel_DocumentWidget_(d, &ev->wheel)) {"),
        ("else if (ev->type == SDL_EVENT_MOUSE_WHEEL && isScrollableWithWheel_DocumentWidget_(d)) {",
         "else if (ev->type == SDL_EVENT_MOUSE_WHEEL && isScrollableWithWheel_DocumentWidget_(d, &ev->wheel)) {"),
        ("    d->view->hoverLink = d->view->hoverKeyLink = selected;",
         """    d->flags &= ~noHoverWhileScrolling_DocumentWidgetFlag;
    d->view->hoverLink = d->view->hoverKeyLink = selected;"""),
    ])
    edit(root / "app/src/ui/inputwidget.c", [
        ("        if (!isFocused_Widget(w) || !isEditing_InputWidget_(d) ||\n            nativeKeyboardActive_3ds_) return iTrue;",
         """        if (!isFocused_Widget(w) || !isEditing_InputWidget_(d) ||
            nativeKeyboardActive_3ds_ || isAllowedToInsertNewline_InputWidget_(d) ||
            (d->inFlags & isSensitive_InputWidgetFlag)) return iTrue;"""),
        ("    iRect visible = visibleRect_Root(w->root);",
         "    iRect visible = panelRect_3ds_Root(w->root);"),
    ])
    edit(root / "app/src/ui/labelwidget.c", [
        ("            const iRect root   = visibleRect_Root(w->root);",
         "            const iRect root   = panelRect_3ds_Root(w->root);"),
    ])
    edit(root / "app/src/ui/gamepad.c", [
        ("    d->pointerTexture = makeTextureFromImageData_Window(d->window, &imagePointer_Resources);",
         "    d->pointerTexture = NULL; /* no virtual pointer texture */"),
        ("    if (!isConnected_Gamepad(d) || !d->window) return;\n    setValue_Anim(&d->pointerf[0], coord.x, span);",
         """    iUnused(d); iUnused(coord); iUnused(span);
    return; /* never synthesize pointer motion */
    setValue_Anim(&d->pointerf[0], coord.x, span);"""),
        ("static void pointerOntoFocus_Gamepad_(iGamepad *d) {",
         """static void pointerOntoFocus_Gamepad_(iGamepad *d) {
    iUnused(d);
    return; /* focus is drawn by the focused widget itself */"""),
        ("    return isConnected_Gamepad(d) && targetValue_Anim(&d->opacity) > 0.5f;",
         "    iUnused(d); return iFalse;"),
        ("    const float elapsed = elapsedSinceLastTicker_App() / 1000.0f;",
         """    const float elapsed = iMin(0.10f, elapsedSinceLastTicker_App() / 1000.0f);
    if (!d->window || !root_Gamepad_(d)) return;
    if (d->isScrollCancelled) d->scrollSpeed = 0;
    if (!d->scrollSpeed) { d->scrollAccum = 0; return; }
    d->scrollAccum += d->scrollSpeed * 180.0f * gap_UI * elapsed;
    const int delta = (int)d->scrollAccum;
    if (delta) {
        const iWidget *scope = focusRoot_Widget(NULL);
        const iWidget *sidebar = findChild_Widget(root_Gamepad_(d)->widget, "sidebar");
        const iBool panel = d->panelFocus || (scope && scope != root_Gamepad_(d)->widget) ||
                            (sidebar && isVisible_Widget(sidebar)) || !isEmpty_PtrSet(d->openMenus);
        /* A coordinate for wheel routing only; never a visible pointer
           or a synthetic mouse-motion event. */
        d->pointer = init_I2(200, panel ? 360 : 120);
        SDL_PushEvent((SDL_Event *) &(SDL_MouseWheelEvent) {
            .type = SDL_EVENT_MOUSE_WHEEL, .which = mouseId_Gamepad,
            .windowID = id_Window(d->window),
            .direction = (SDL_MouseWheelDirection) perPixel_MouseWheelFlag,
            .y = -delta, .mouse_x = 200, .mouse_y = panel ? 360 : 120,
        });
        d->scrollAccum -= delta;
    }
    addTicker_Gamepad_(d);
    return;
    /* Original desktop/gamepad pointer implementation is unreachable on 3DS. */"""),
        ("    if (isCommand_UserEvent(sdlEvent, \"focus.gained\")) {\n        pointerOntoFocus_Gamepad_(d);",
         """    if (isCommand_UserEvent(sdlEvent, "focus.gained")) {
        /* Focus changes must not move a mouse pointer. */"""),
        ("    switch (event->type) {\n        case SDL_EVENT_GAMEPAD_AXIS_MOTION: {",
         """    /* Native handheld interaction. SDL exposes the physical buttons as
       SOUTH=A, EAST=B, WEST=X, NORTH=Y. Never synthesize mouse clicks. */
    if (event->type == SDL_EVENT_GAMEPAD_AXIS_MOTION) {
        if (event->gaxis.axis == SDL_GAMEPAD_AXIS_LEFTY) {
            const float n = event->gaxis.value / (float)SDL_JOYSTICK_AXIS_MAX;
            d->scrollSpeed = fabsf(n) < 0.15f ? 0 : n * fabsf(n);
            d->isScrollCancelled = iFalse;
            if (d->scrollSpeed) addTicker_Gamepad_(d);
            else d->scrollAccum = 0;
        }
        return iTrue;
    }
    if (event->type == SDL_EVENT_GAMEPAD_BUTTON_UP) return iTrue;
    if (event->type == SDL_EVENT_GAMEPAD_BUTTON_DOWN) {
        iRoot *root = root_Gamepad_(d);
        const int button = event->gbutton.button;
        const iWidget *scope = focusRoot_Widget(NULL);
        iWidget *sidebar = findChild_Widget(root->widget, "sidebar");
        const iBool overlay = (scope && scope != root->widget) ||
                              (sidebar && isVisible_Widget(sidebar)) ||
                              !isEmpty_PtrSet(d->openMenus);
        iWidget *focused = focus_Widget();
        const iBool panel = overlay || d->panelFocus;
        const iBool dir = button == SDL_GAMEPAD_BUTTON_DPAD_UP ||
                          button == SDL_GAMEPAD_BUTTON_DPAD_DOWN ||
                          button == SDL_GAMEPAD_BUTTON_DPAD_LEFT ||
                          button == SDL_GAMEPAD_BUTTON_DPAD_RIGHT;
        if (button == SDL_GAMEPAD_BUTTON_BACK) {
            d->panelFocus = !d->panelFocus;
            if (d->panelFocus) {
                iWidget *toolbar = findChild_Widget(root->widget, "toolbar");
                iWidget *first = findChild_Widget(toolbar, "toolbar.action1");
                if (first && isVisible_Widget(first)) setFocus_Widget(first);
            }
            else setFocus_Widget(NULL);
        }
        else if (button == SDL_GAMEPAD_BUTTON_EAST) {
            if (overlay || isInputFocused_()) emulateKeyPress_Window(d->window, SDLK_ESCAPE, 0);
            else if (d->panelFocus) { d->panelFocus = iFalse; setFocus_Widget(NULL); }
            else postCommand_Root(root, "navigate.back");
        }
        else if (button == SDL_GAMEPAD_BUTTON_WEST) {
            d->panelFocus = iFalse;
            postCommand_Root(root, "navigate.focus");
        }
        else if (button == SDL_GAMEPAD_BUTTON_START || button == SDL_GAMEPAD_BUTTON_NORTH) {
            iWidget *menu = findChild_Widget(root->widget, "toolbar.menu");
            if (menu && isVisible_Widget(menu)) postCommand_Widget(menu, "trigger");
        }
        else if (button == SDL_GAMEPAD_BUTTON_LEFT_SHOULDER ||
                 button == SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER) {
            postCommand_Root(root, button == SDL_GAMEPAD_BUTTON_LEFT_SHOULDER ? "tabs.prev" : "tabs.next");
        }
        else if (dir && !panel && !isInputFocused_()) {
            if (button == SDL_GAMEPAD_BUTTON_DPAD_UP || button == SDL_GAMEPAD_BUTTON_DPAD_DOWN)
                selectLink_3ds_DocumentWidget(document_Root(root),
                    button == SDL_GAMEPAD_BUTTON_DPAD_UP ? -1 : 1);
        }
        else if (dir) {
            if (!focused || !isVisible_Widget(focused) || (scope && focusRoot_Widget(focused) != scope)) {
                setFocusWithMethod_Widget(findFocusable_Widget(NULL, forward_WidgetFocusDir), arrowKeys_FocusMethod);
            }
            else {
                const int key = button == SDL_GAMEPAD_BUTTON_DPAD_UP ? SDLK_UP :
                    button == SDL_GAMEPAD_BUTTON_DPAD_DOWN ? SDLK_DOWN :
                    button == SDL_GAMEPAD_BUTTON_DPAD_LEFT ? SDLK_LEFT : SDLK_RIGHT;
                if (isInstance_Object(focused, &Class_LabelWidget) || isInputFocused_()) {
                    const enum iDirection direction = button == SDL_GAMEPAD_BUTTON_DPAD_UP ? up_Direction :
                        button == SDL_GAMEPAD_BUTTON_DPAD_DOWN ? down_Direction :
                        button == SDL_GAMEPAD_BUTTON_DPAD_LEFT ? left_Direction : right_Direction;
                    iWidget *next = findAdjacentFocusable_Widget(focused, direction);
                    if (next && isVisible_Widget(next)) setFocusWithMethod_Widget(next, arrowKeys_FocusMethod);
                }
                else emulateKeyPress_Window(d->window, key, 0);
            }
        }
        else if (button == SDL_GAMEPAD_BUTTON_SOUTH) {
            if (!panel && !isInputFocused_()) openSelectedLink_3ds_DocumentWidget(document_Root(root));
            else if (focused && isVisible_Widget(focused) && !isDisabled_Widget(focused) &&
                     (!scope || focusRoot_Widget(focused) == scope)) {
                if (isInstance_Object(focused, &Class_LabelWidget)) postCommand_Widget(focused, "trigger");
                else if (isInstance_Object(focused, &Class_InputWidget))
                    postCommand_Widget(focused, "n3ds.keyboard.open");
                else emulateKeyPress_Window(d->window, SDLK_RETURN, 0);
            }
            else setFocusWithMethod_Widget(findFocusable_Widget(NULL, forward_WidgetFocusDir), arrowKeys_FocusMethod);
        }
        return iTrue;
    }
    switch (event->type) {
        case SDL_EVENT_GAMEPAD_AXIS_MOTION: {"""),
    ])


    gamepad = root / "app/src/ui/gamepad.c"
    source = gamepad.read_text()
    start = source.index("    /* Original desktop/gamepad pointer implementation is unreachable on 3DS. */")
    end = source.index("\n}\n\nstatic void animate_Gamepad_", start)
    source = source[:start] + source[end:]
    start = source.index("    return; /* never synthesize pointer motion */")
    end = source.index("\n}\n\nvoid movePointerOntoWidget_Gamepad", start)
    source = source[:start] + source[end:]
    # The preceding 3DS-specific handler consumes every axis/button event.
    # Remove the old switch completely, including fake mouse button events.
    start = source.index("    switch (event->type) {\n        case SDL_EVENT_GAMEPAD_AXIS_MOTION: {")
    end = source.index("\n    return iFalse;\n}\n\nvoid draw_Gamepad", start)
    source = source[:start] + source[end:]
    gamepad.write_text(source)
    for name in ("help.gmi", "mobile-help.gmi"):
        path = root / "app/res/about" / name
        text = path.read_text()
        text = "\n".join(line for line in text.split("\n")
                         if not line.startswith(("* Audio playback", "* There is an audio playback indicator",
                                                 "## 4.3 Audio", "Audio keeps playing")))
        text = text.replace("images and audio open inline", "images open inline")
        text = text.replace("When image or audio content", "When image content")
        path.write_text(text)

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: native-ui.py SOURCE_ROOT")
    app(Path(sys.argv[1]))
