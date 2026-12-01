#!/usr/bin/env python3
"""3DS interaction/layout pass. Applied after the working memory-render fix."""
import sys
from pathlib import Path
from runtime import edit

def app(root):
    edit(root / "app/src/main.c", [
        ('    lagrange_3ds_debug("SDL_INIT_OK", 0, 0, 0);',
         '    lagrange_3ds_debug("SDL_INIT_OK", 0, 0, 0);\n    extern void lagrange_3ds_click_init(void);\n    lagrange_3ds_click_init();'),
        ('    lagrange_3ds_debug("APP_RETURN_SDL_QUIT_BEGIN", 0, 0, 0);',
         '    lagrange_3ds_debug("APP_RETURN_SDL_QUIT_BEGIN", 0, 0, 0);\n    extern void lagrange_3ds_click_exit(void);\n    lagrange_3ds_click_exit();'),
        ("static bool debugEnabled_3ds_;",
         "static bool debugEnabled_3ds_;\nstatic FILE *debugFile_3ds_;"),
        ('        FILE *file = fopen(DEBUG_PATH_3DS, "a");',
         '        FILE *file = debugFile_3ds_;'),
        ("            fclose(file);\n        }\n    }\n    LightLock_Unlock(&debugLock_3ds_);",
         "            fflush(file);\n        }\n    }\n    LightLock_Unlock(&debugLock_3ds_);"),
        ('    FILE *file = fopen(DEBUG_PATH_3DS, "w");\n    if (!file) return;\n    fclose(file);',
         '    FILE *file = fopen(DEBUG_PATH_3DS, "w");\n    if (!file) return;\n    debugFile_3ds_ = file;'),
        ('    lagrange_3ds_debug("MAIN_RETURN", 0, 0, 0);',
         '''    lagrange_3ds_debug("MAIN_RETURN", 0, 0, 0);
    LightLock_Lock(&debugLock_3ds_);
    debugEnabled_3ds_ = false;
    if (debugFile_3ds_) fclose(debugFile_3ds_);
    debugFile_3ds_ = NULL;
    LightLock_Unlock(&debugLock_3ds_);'''),
    ])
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
        ("                setVisualOffset_Widget(w, bottom_Rect(rect_Root(w->root)) - w->rect.pos.y, 0, 0);\n                setVisualOffset_Widget(w, 0, 300, animFlags);",
         "                setVisualOffset_Widget(w, 0, 0, 0);"),
        ("                w->rect.pos.y  = d->midSheetTop;\n                w->rect.size.y = bottom_Rect(panelRect_3ds_(w->root)) - w->rect.pos.y;",
         """                const iRect area = panelRect_3ds_(w->root);
                setFlags_Widget(w, resizeToParentWidth_WidgetFlag, iFalse);
                setFixedSize_Widget(w, init_I2(area.size.x, area.size.y));
                setPos_Widget(w, area.pos);"""),
        ("        w->rect.size.x = d->widthAsGaps * gap_UI;\n        updateMetrics_SidebarWidget_(d);",
         "        w->rect.size.x = 320;\n        updateMetrics_SidebarWidget_(d);"),
        ("    iRect r = safeRect_Root(root);", "    iRect r = panelRect_3ds_Root(root);"),
        ("    const iWidget *nav = findChild_Widget(root->widget, \"navbar\");\n    const iWidget *bar = findChild_Widget(root->widget, \"bottombar\");\n    const int top = 240 + (nav ? height_Widget(nav) : 0);",
         """    const iWidget *bar = findChild_Widget(root->widget, "bottombar");
    /* Collection owns the touchscreen above the permanent toolbar. */
    const int top = 240;"""),
        ("            setFlags_Widget(w, horizontalOffset_WidgetFlag | keepOnTop_WidgetFlag, iFalse);",
         """            setFlags_Widget(w, horizontalOffset_WidgetFlag, iFalse);
            setFlags_Widget(w, keepOnTop_WidgetFlag, !isHiding);"""),
        ("                setVisualOffset_Widget(\n                    w, bottom_Rect(rect_Root(w->root)) - w->rect.pos.y, 300, animFlags);",
         "                setVisualOffset_Widget(w, 0, 0, 0);"),
        ("    setBackgroundColor_Widget(w, none_ColorId);",
         "    setBackgroundColor_Widget(w, uiBackgroundSidebar_ColorId);"),
        ("        setFlags_Widget(d->actions, drawBackgroundToBottom_WidgetFlag, iTrue);",
         "        setFlags_Widget(d->actions, drawBackgroundToBottom_WidgetFlag, iFalse);"),
        ("            setFlags_Widget(w, drawBackgroundToBottom_WidgetFlag, isPortrait_App());",
         "            setFlags_Widget(w, drawBackgroundToBottom_WidgetFlag, iFalse);"),
        ("        setFont_LabelWidget(sheetTitle, uiLabelBig_FontId);\n        setFont_LabelWidget(closeButton, uiLabelBigBold_FontId);",
         """        setFont_LabelWidget(sheetTitle, uiLabel_FontId);
        setFont_LabelWidget(closeButton, uiLabelBold_FontId);"""),
        ("    setButtonFont_SidebarWidget(d, isPhone ? uiLabelBig_FontId : uiLabel_FontId);",
         "    setButtonFont_SidebarWidget(d, uiLabel_FontId);"),
        ("        setFlags2_Widget(sheetTitle, slidingSheetDraggable_WidgetFlag2, iTrue);  /* phone */",
         "        setFlags2_Widget(sheetTitle, slidingSheetDraggable_WidgetFlag2, iFalse);"),
        ("        setFlags2_Widget(closeButton, slidingSheetDraggable_WidgetFlag2, iTrue); /* phone */",
         "        setFlags2_Widget(closeButton, slidingSheetDraggable_WidgetFlag2, iFalse);"),
        ("        setFlags2_Widget(d->modeButtons[i], slidingSheetDraggable_WidgetFlag2, iTrue); /* phone */",
         "        setFlags2_Widget(d->modeButtons[i], slidingSheetDraggable_WidgetFlag2, iFalse);"),
        ("    else if (isSlidingSheet_SidebarWidget_(d)) {\n        if (ev->type == SDL_EVENT_MOUSE_WHEEL) {",
         """    else if (isSlidingSheet_SidebarWidget_(d)) {
        /* Fixed handheld collection panel, not a draggable phone sheet. */
        if (ev->type == SDL_EVENT_MOUSE_WHEEL) return iFalse;
        if (ev->type == SDL_EVENT_USER && ev->user.code == widgetTouchEnds_UserEventCode)
            return iFalse;
        if (ev->type == SDL_EVENT_MOUSE_WHEEL) {"""),
        ("    setFixedSize_Widget(w, init_I2(-1, bottom_Rect(panelRect_3ds_(w->root)) - d->midSheetTop));\n    setPos_Widget(w, init_I2(0, d->midSheetTop));",
         """    const iRect area = panelRect_3ds_(w->root);
    setFlags_Widget(w, resizeToParentWidth_WidgetFlag, iFalse);
    setFixedSize_Widget(w, init_I2(area.size.x, bottom_Rect(area) - d->midSheetTop));
    setPos_Widget(w, init_I2(area.pos.x, d->midSheetTop));"""),
    ])
    edit(root / "app/src/ui/prefsdialog.c", [
        ('#include "prefsdialog.h"', '#include "prefsdialog.h"\nextern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);'),
        ("    iWidget *dlg = makePreferences_Widget();",
         """    iWidget *dlg = makePreferences_Widget();
    lagrange_3ds_debug("UI_SETTINGS_SHOWN", (unsigned)left_Rect(bounds_Widget(dlg)),
                       (unsigned)top_Rect(bounds_Widget(dlg)), (unsigned)height_Widget(dlg));"""),
        ("    if (isPointerHidden_Gamepad(gamepad_App())) {\n        setFocus_Widget(findFocusable_Widget(dlg, forward_WidgetFocusDir));\n    }\n}",
         """    if (isPointerHidden_Gamepad(gamepad_App())) {
        setFocus_Widget(findFocusable_Widget(dlg, forward_WidgetFocusDir));
    }
    lagrange_3ds_debug("UI_SETTINGS_READY", 0, 0, 0);
}"""),
        ('        setupSheetTransition_Mobile(d, dialogTransitionDir_Widget(d));',
         '''        lagrange_3ds_debug("UI_SETTINGS_CLOSED", 0, 0, 0);
        setupSheetTransition_Mobile(d, dialogTransitionDir_Widget(d));'''),
    ])
    edit(root / "app/src/ui/menu.c", [
        ('#include "menu.h"', '#include "menu.h"\nextern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);'),
        ("        notify_Widget(d, \"menu.closed\");",
         """        /* A closed menu should not retain a large hidden texture. */
        setDrawBufferEnabled_Widget(d, iFalse);
        lagrange_3ds_debug("UI_MENU_CLOSED", 0, 0, 0);
        notify_Widget(d, "menu.closed");"""),
        ("    const iRect rootRect        = rect_Root(d->root);",
         "    const iRect rootRect        = panelRect_3ds_Root(d->root);"),
        ("            setFixedSize_Widget(d, init_I2(iMin(rootSize.x, rootSize.y), -1));",
         "            setFixedSize_Widget(d, init_I2(rootSize.x, -1));"),
        ("    refresh_Widget(d);\n    if (postCommands) {\n        postCommand_Widget(d, \"menu.opened\");",
         """    /* Long menus start at the touch viewport's top and use the existing
       overflow scroller. Short menus are anchored to the bottom edge. */
    d->overflowTopMargin = 0;
    /* Cache moderate menus (at most 1 MiB). Scrolling translates the
       existing cache instead of rasterizing its text again. Bigger menus
       retain the visible-row fallback. */
    setDrawBufferEnabled_Widget(d, (uint64_t)width_Widget(d) * height_Widget(d) * 4u <= 1024u * 1024u);
    setFlags_Widget(d, focusRoot_WidgetFlag | overflowScrollable_WidgetFlag, iTrue);
    d->rect.pos = windowToLocal_Widget(d, init_I2(rootRect.pos.x,
        iMax(top_Rect(rootRect), bottom_Rect(rootRect) - height_Widget(d))));
    lagrange_3ds_debug("UI_MENU_OPEN x/y/height", rootRect.pos.x,
                       top_Rect(bounds_Widget(d)), height_Widget(d));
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
        ('#include "mobile.h"', '#include "mobile.h"\nextern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);'),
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
        lagrange_3ds_debug(!cmp_String(id_Widget(sheet), "prefs") ? "UI_SETTINGS_OPEN" : "UI_SHEET_OPEN",
                           (unsigned)left_Rect(bounds_Widget(sheet)),
                           (unsigned)top_Rect(bounds_Widget(sheet)), (unsigned)height_Widget(sheet));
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
        ("            incrementDrawCount_(child);\n            class_Widget(child)->draw(child);",
         """            incrementDrawCount_(child);
            const iBool topScreen = !cmp_String(id_Widget(child), "stack");
            const iBool bottomScreen = !cmp_String(id_Widget(child), "navbar") ||
                !cmp_String(id_Widget(child), "search") || !cmp_String(id_Widget(child), "lookup");
            if (topScreen || bottomScreen) {
                iPaint screenClip;
                init_Paint(&screenClip);
                setClip_Paint(&screenClip, topScreen ? init_Rect(0, 0, 400, 240)
                                                    : panelRect_3ds_Root(d->root));
                class_Widget(child)->draw(child);
                unsetClip_Paint(&screenClip);
            }
            else class_Widget(child)->draw(child);"""),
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
             (vis->widget->flags2 & sheet_WidgetFlag2) ||
             !cmp_String(id_Widget(vis->widget), "sidebar") ||
             !cmp_String(id_Widget(vis->widget), "sidebar2") ||
             !cmp_String(id_Widget(vis->widget), "bottombar") ||
             !cmp_String(id_Widget(vis->widget), "keyboard"))) {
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
    edit(root / "app/src/ui/documentwidget.h", [
        ("void    openSelectedLink_3ds_DocumentWidget      (iDocumentWidget *);",
         """void    openSelectedLink_3ds_DocumentWidget      (iDocumentWidget *);
void    scrollBy_3ds_DocumentWidget              (iDocumentWidget *, int pixels);"""),
    ])
    edit(root / "app/src/doc/documentview.c", [
        ("    unhover_DocumentView_(d);\n    hostRepositionInlinePrompts_DocumentView_(d);",
         """    /* Rescanning the same document must not clear controller selection.
       Never retain a run that is no longer in the newly scanned visible list.
       Document run invalidation/rebase already clears/rebases hoverKeyLink. */
    const iGmRun *keyLink = d->hoverKeyLink;
    unhover_DocumentView_(d);
    iConstForEach(PtrArray, i, &d->visibleLinks) {
        if (i.ptr == keyLink) {
            d->hoverKeyLink = i.ptr;
            break;
        }
    }
    hostRepositionInlinePrompts_DocumentView_(d);"""),
        ("    if (d->hoverLink != oldHoverLink) {",
         """    /* A real selected link is independent of the virtual mouse.
       Use it only if it is still visible, never dereference a stale run. */
    if (d->hoverKeyLink) {
        iBool visible = iFalse;
        iConstForEach(PtrArray, i, &d->visibleLinks) {
            if (i.ptr == d->hoverKeyLink) { visible = iTrue; break; }
        }
        if (visible) d->hoverLink = d->hoverKeyLink;
        else d->hoverKeyLink = NULL;
    }
    if (d->hoverLink != oldHoverLink) {"""),
    ])
    edit(root / "app/src/ui/documentwidget.c", [
        ('#include "doc/impl.h"', '#include "doc/impl.h"\n#include "gamepad.h"\nextern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);'),
        ("void selectLink_3ds_DocumentWidget(iDocumentWidget *d, int direction) {",
         """void scrollBy_3ds_DocumentWidget(iDocumentWidget *d, int pixels) {
    if (!d || !d->view || !pixels) return;
    if (d->view->hoverKeyLink) {
        invalidateLink_DocumentView(d->view, d->view->hoverKeyLink->linkId);
        d->view->hoverKeyLink = NULL;
        d->view->hoverLink = NULL;
        updateHoverLinkInfo_DocumentView(d->view);
    }
    if (isPaged_DocumentView(d->view)) {
        wheelPage_DocumentView(d->view, iClamp(-pixels / 160.0f, -0.95f, 0.95f));
    }
    else {
        stop_Anim(&d->view->scrollY.pos);
        immediateScroll_DocumentView(d->view, pixels);
        refresh_Widget(d);
    }
}

void selectLink_3ds_DocumentWidget(iDocumentWidget *d, int direction) {"""),
        ("        if (!(run->flags & decoration_GmRunFlag) || !run->linkId) continue;",
         """        if (!run->linkId) continue;
        /* A link may have several decoration/text runs. Select it once. */
        if (last && last->linkId == run->linkId) continue;"""),
        ("        if (run == d->view->hoverKeyLink) found = iTrue;",
         "        if (d->view->hoverKeyLink && run->linkId == d->view->hoverKeyLink->linkId) found = iTrue;"),
        ("    if (!d || !d->view || !d->view->hoverKeyLink) return;\n    iConstForEach(PtrArray, i, &d->view->visibleLinks) {",
         """    if (!d || !d->view || !d->view->hoverKeyLink) {
        lagrange_3ds_debug("PAD_LINK_OPEN_NO_SELECTION", 0, 0, 0);
        return;
    }
    iConstForEach(PtrArray, i, &d->view->visibleLinks) {"""),
        ("            postOpenLinkCommand_DocumentWidget_(d, run->linkId, 0);\n            return;\n        }\n    }\n}\n\nstatic void swipeVertically",
         """            lagrange_3ds_debug("PAD_LINK_OPEN", 1, 0, 0);
            postOpenLinkCommand_DocumentWidget_(d, run->linkId, 0);
            return;
        }
    }
    lagrange_3ds_debug("PAD_LINK_OPEN_NO_SELECTION", 1, 0, 0);
}

static void swipeVertically"""),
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
    if (d->view->hoverKeyLink) {
        invalidateLink_DocumentView(d->view, d->view->hoverKeyLink->linkId);
    }
    d->view->hoverLink = d->view->hoverKeyLink = selected;
    if (selected) invalidateLink_DocumentView(d->view, selected->linkId);
    lagrange_3ds_debug("PAD_LINK_SELECT", selected != NULL,
                       (unsigned)size_PtrArray(&d->view->visibleLinks), direction > 0);
    lagrange_3ds_debug("PAD_LINK_INDEX", selected ? selected->linkId : 0, 0, 0);"""),
    ])
    edit(root / "app/src/ui/documentwidget.c", [
        ("    updateHoverLinkInfo_DocumentView(d->view);\n    invalidateVisibleLinks_DocumentView(d->view);\n    refresh_Widget(d);",
         "    updateHoverLinkInfo_DocumentView(d->view);\n    refresh_Widget(d);"),
    ])
    edit(root / "app/src/ui/inputwidget.c", [
        ("        if (size_String(initial) >= 1024) return iTrue;",
         """        if (size_String(initial) >= 1024) {
            keyboardTrace_3ds_("LAGRANGE_3DS_SWKBD_INPUT_TOO_LONG");
            end_InputWidget(d, iFalse);
            if (isFocused_Widget(w)) setFocus_Widget(NULL);
            return iTrue;
        }"""),
        ("        swkbdInit(&keyboard, SWKBD_TYPE_NORMAL, 2, maxChars);",
         """        swkbdInit(&keyboard, SWKBD_TYPE_NORMAL, 2, maxChars);
        if (d->inFlags & isSensitive_InputWidgetFlag) {
            swkbdSetPasswordMode(&keyboard, SWKBD_PASSWORD_HIDE);
        }
        else if (isAllowedToInsertNewline_InputWidget_(d)) {
            swkbdSetFeatures(&keyboard, SWKBD_MULTILINE);
        }"""),
        ("                !isAllowedToInsertNewline_InputWidget_(d) &&\n                !(d->inFlags & isSensitive_InputWidgetFlag) &&\n                size_String(text_InputWidget(d)) < 1024;",
         "                iTrue;"),
        ("        /* An applet error leaves the themed editor usable. Never treat\n           an invalid return code as confirmation or as new input. */\n        if (button == SWKBD_BUTTON_CONFIRM || button == SWKBD_BUTTON_LEFT) {\n            if (isFocused_Widget(w)) setFocus_Widget(NULL);\n        }",
         """        /* No competing on-screen keyboard. Preserve text on applet errors. */
        if (button != SWKBD_BUTTON_CONFIRM && button != SWKBD_BUTTON_LEFT) {
            end_InputWidget(d, iFalse);
            keyboardTrace_3ds_("LAGRANGE_3DS_SWKBD_ERROR");
        }
        if (isFocused_Widget(w)) setFocus_Widget(NULL);"""),
        ("    iRect visible = visibleRect_Root(w->root);",
         "    iRect visible = panelRect_3ds_Root(w->root);"),
    ])
    edit(root / "app/src/ui/labelwidget.c", [
        ('#include "labelwidget.h"', '#include "labelwidget.h"\nextern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);'),
        ("        refresh_Widget(d);\n        return iFalse;\n    }\n    else if (isCommand_Widget(w, ev, \"trigger\")) {",
         """        if (isFocused_Widget(w) && !cmp_String(command_LabelWidget(d), "preferences"))
            lagrange_3ds_debug("UI_SETTINGS_FOCUS", 1, 0, 0);
        refresh_Widget(d);
        return iFalse;
    }
    else if (isCommand_Widget(w, ev, "trigger")) {"""),
        ("            const iRect root   = visibleRect_Root(w->root);",
         "            const iRect root   = panelRect_3ds_Root(w->root);"),
    ])
    edit(root / "app/src/ui/gamepad.c", [
        ('#include "labelwidget.h"', """#include "labelwidget.h"
#include "root.h"
#include "sidebarwidget.h"
#include "listwidget.h"
extern void lagrange_3ds_debug(const char *, unsigned, unsigned, unsigned);"""),
        ("    SDL_Gamepad *ctl;",
         """    SDL_Gamepad *ctl;
    SDL_GamepadButton physicalFace[4]; /* indexed by SDL face position */"""),
        ("    d->ctl      = SDL_OpenGamepad(instanceId);",
         """    d->ctl      = SDL_OpenGamepad(instanceId);
    for (int n = 0; n < 4; ++n) d->physicalFace[n] = SDL_GAMEPAD_BUTTON_INVALID;
    if (d->ctl) {
        int count = 0;
        SDL_GamepadBinding **bindings = SDL_GetGamepadBindings(d->ctl, &count);
        for (int n = 0; bindings && n < count; ++n) {
            const SDL_GamepadBinding *b = bindings[n];
            if (b->input_type == SDL_GAMEPAD_BINDTYPE_BUTTON &&
                b->output_type == SDL_GAMEPAD_BINDTYPE_BUTTON &&
                (b->input.button == 0 || b->input.button == 1 ||
                 b->input.button == 10 || b->input.button == 11)) {
                lagrange_3ds_debug("PAD_FACE_MAPPING raw/SDL", b->input.button, b->output.button, 0);
                if (b->output.button >= SDL_GAMEPAD_BUTTON_SOUTH &&
                    b->output.button <= SDL_GAMEPAD_BUTTON_NORTH) {
                    d->physicalFace[b->output.button] = b->input.button == 0 ? SDL_GAMEPAD_BUTTON_EAST :
                        b->input.button == 1 ? SDL_GAMEPAD_BUTTON_SOUTH :
                        b->input.button == 10 ? SDL_GAMEPAD_BUTTON_NORTH : SDL_GAMEPAD_BUTTON_WEST;
                }
            }
        }
        SDL_free(bindings);
    }"""),
        ("static void ticker_Gamepad_(void *context) {",
         """/* The root's generic focusRoot includes unrelated document controls.
   Determine the active lower-screen overlay from its actual visible widgets. */
static iWidget *overlay_3ds_(iRoot *root) {
    if (!root || !root->widget) return NULL;
    iReverseConstForEach(PtrArray, i, onTop_Root(root)) {
        iWidget *w = (iWidget *) i.ptr;
        if (isVisible_Widget(w) && !isDisabled_Widget(w) &&
            !(w->flags & destroyPending_WidgetFlag) &&
            (w->flags & focusRoot_WidgetFlag || w->flags2 & sheet_WidgetFlag2) &&
            !isEmpty_Rect(intersect_Rect(bounds_Widget(w), panelRect_3ds_Root(root)))) return w;
    }
    iReverseForEach(ObjectList, child, children_Widget(root->widget)) {
        iWidget *w = child.object;
        if (isVisible_Widget(w) && !isDisabled_Widget(w) &&
            !(w->flags & destroyPending_WidgetFlag) &&
            ((w->flags2 & sheet_WidgetFlag2) || !cmp_String(id_Widget(w), "sidebar") ||
             !cmp_String(id_Widget(w), "sidebar2"))) return w;
    }
    return NULL;
}

static iBool within_3ds_(const iWidget *w, const iWidget *scope) {
    return w && scope && isVisible_Widget(w) && !isDisabled_Widget(w) &&
           !(w->flags & destroyPending_WidgetFlag) &&
           (w == scope || hasParent_Widget(w, scope));
}

static iWidget *firstFocus_3ds_(iWidget *w) {
    if (!w || !isVisible_Widget(w) || isDisabled_Widget(w) ||
        (w->flags & destroyPending_WidgetFlag)) return NULL;
    if (w->flags & focusable_WidgetFlag) return w;
    iForEach(ObjectList, child, children_Widget(w)) {
        iWidget *f = firstFocus_3ds_(child.object);
        if (f) return f;
    }
    return NULL;
}

static iWidget *controlScope_3ds_(iRoot *root) {
    iWidget *overlay = overlay_3ds_(root);
    if (overlay) return overlay;
    return findChild_Widget(root->widget, "toolbar");
}

static void scrollDelta_3ds_(iGamepad *d, int delta) {
    if (!d->window || !delta) return;
    iRoot *root = root_Gamepad_(d);
    if (!root || !root->widget) return;
    iWidget *scope = overlay_3ds_(root);
    if (scope) {
        if (!cmp_String(id_Widget(scope), "sidebar") ||
            !cmp_String(id_Widget(scope), "sidebar2")) {
            scrollOffset_ListWidget(list_SidebarWidget((iSidebarWidget *)scope), delta);
        }
        else {
            iWidget *scrollable = focus_Widget();
            if (!within_3ds_(scrollable, scope)) scrollable = firstFocus_3ds_(scope);
            if (scrollable) scrollable = findOverflowScrollable_Widget(scrollable);
            if (!within_3ds_(scrollable, scope) && (scope->flags & overflowScrollable_WidgetFlag))
                scrollable = scope;
            if (within_3ds_(scrollable, scope)) scrollOverflowWithIndicator_Widget(scrollable, -delta);
        }
    }
    else {
        scrollBy_3ds_DocumentWidget(document_Root(root), delta);
    }
}

static void ticker_Gamepad_(void *context) {"""),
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
         """    const float elapsed = iClamp(elapsedSinceLastTicker_App() / 1000.0f, 0.016f, 0.10f);
    if (!d->window || !root_Gamepad_(d)) return;
    if (d->isScrollCancelled) d->scrollSpeed = 0;
    if (!d->scrollSpeed) { d->scrollAccum = 0; return; }
    d->scrollAccum += d->scrollSpeed * 180.0f * gap_UI * elapsed;
    const int delta = (int)d->scrollAccum;
    if (delta) {
        scrollDelta_3ds_(d, delta);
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
       EAST=A, SOUTH=B, NORTH=X, WEST=Y. SDL3 uses positions, not labels.
       Never synthesize mouse clicks. */
    if (event->type == SDL_EVENT_GAMEPAD_AXIS_MOTION) {
        if (event->gaxis.axis == SDL_GAMEPAD_AXIS_LEFTY) {
            const float n = event->gaxis.value / (float)SDL_JOYSTICK_AXIS_MAX;
            const float previous = d->scrollSpeed;
            /* Hysteresis avoids repeatedly stopping at the deadzone;
               a linear/quadratic blend makes shallow deflections useful. */
            const float magnitude = fabsf(n);
            const float deadzone = previous == 0 ? 0.19f : 0.13f;
            const float normalized = iClamp((magnitude - deadzone) / (1.0f - deadzone), 0.0f, 1.0f);
            d->scrollSpeed = magnitude <= deadzone ? 0 :
                (n < 0 ? -1.0f : 1.0f) * (0.22f + 0.78f * normalized * normalized);
            const iBool began = d->scrollSpeed != 0 &&
                                (previous == 0 || (previous > 0) != (d->scrollSpeed > 0));
            if ((previous == 0) != (d->scrollSpeed == 0) || began)
                lagrange_3ds_debug("PAD_AXIS", d->scrollSpeed != 0, n > 0, 0);
            d->isScrollCancelled = iFalse;
            if (began) {
                /* A queued deflect + release can be drained before the first ticker.
                   Apply one bounded proportional step now; repeat only while held. */
                const int first = iMax(8, (int)(fabsf(d->scrollSpeed) * 42.0f));
                scrollDelta_3ds_(d, d->scrollSpeed > 0 ? first : -first);
                lagrange_3ds_debug("PAD_SCROLL_FIRST", first, n > 0, 0);
                d->scrollAccum = 0;
            }
            if (d->scrollSpeed) addTicker_Gamepad_(d);
            else d->scrollAccum = 0;
        }
        return iTrue;
    }
    if (event->type == SDL_EVENT_GAMEPAD_BUTTON_UP) return iTrue;
    if (event->type == SDL_EVENT_GAMEPAD_BUTTON_DOWN) {
        iRoot *root = root_Gamepad_(d);
        const int rawButton = event->gbutton.button;
        int button = rawButton;
        if (rawButton >= SDL_GAMEPAD_BUTTON_SOUTH && rawButton <= SDL_GAMEPAD_BUTTON_NORTH) {
            button = d->physicalFace[rawButton];
            if (button == SDL_GAMEPAD_BUTTON_INVALID) {
                lagrange_3ds_debug("PAD_FACE_UNMAPPED", rawButton, 0, 0);
                return iTrue;
            }
        }
        iWidget *overlay = overlay_3ds_(root);
        iWidget *scope = controlScope_3ds_(root);
        iWidget *focused = focus_Widget();
        const iBool panel = overlay != NULL || d->panelFocus;
        lagrange_3ds_debug("PAD_BUTTON", (unsigned)button, panel, isInputFocused_());
        lagrange_3ds_debug("PAD_BUTTON_RAW", (unsigned)rawButton, (unsigned)button, 0);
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
        else if (button == SDL_GAMEPAD_BUTTON_SOUTH) {
            if (overlay && (!cmp_String(id_Widget(overlay), "sidebar") ||
                            !cmp_String(id_Widget(overlay), "sidebar2"))) {
                postCommand_Widget(overlay, "sidebar.toggle noanim:1");
            }
            else if (overlay && !cmp_String(id_Widget(overlay), "prefs")) {
                /* Match the visible Back control, including nested settings panels. */
                postCommand_Widget(overlay, "panel.close");
            }
            else if (overlay || isInputFocused_()) emulateKeyPress_Window(d->window, SDLK_ESCAPE, 0);
            else if (d->panelFocus) { d->panelFocus = iFalse; setFocus_Widget(NULL); }
            else postCommand_Root(root, "navigate.back");
        }
        else if (button == SDL_GAMEPAD_BUTTON_NORTH) {
            d->panelFocus = iFalse;
            postCommand_Root(root, "navigate.focus");
        }
        else if (button == SDL_GAMEPAD_BUTTON_START || button == SDL_GAMEPAD_BUTTON_WEST) {
            iWidget *menu = findChild_Widget(root->widget, "toolbar.navmenu");
            if (menu && isVisible_Widget(menu)) postCommand_Widget(menu, "trigger");
        }
        else if (button == SDL_GAMEPAD_BUTTON_LEFT_SHOULDER ||
                 button == SDL_GAMEPAD_BUTTON_RIGHT_SHOULDER) {
            postCommand_Root(root, button == SDL_GAMEPAD_BUTTON_LEFT_SHOULDER ?
                             "zoom.delta arg:-10" : "zoom.delta arg:10");
        }
        else if (dir && !panel && !isInputFocused_()) {
            if (button == SDL_GAMEPAD_BUTTON_DPAD_UP || button == SDL_GAMEPAD_BUTTON_DPAD_DOWN)
                selectLink_3ds_DocumentWidget(document_Root(root),
                    button == SDL_GAMEPAD_BUTTON_DPAD_UP ? -1 : 1);
        }
        else if (dir) {
            if (!within_3ds_(focused, scope)) {
                setFocusWithMethod_Widget(firstFocus_3ds_(scope), arrowKeys_FocusMethod);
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
                    if (within_3ds_(next, scope)) setFocusWithMethod_Widget(next, arrowKeys_FocusMethod);
                }
                else emulateKeyPress_Window(d->window, key, 0);
            }
        }
        else if (button == SDL_GAMEPAD_BUTTON_EAST) {
            if (!panel && !isInputFocused_()) openSelectedLink_3ds_DocumentWidget(document_Root(root));
            else if (within_3ds_(focused, scope)) {
                if (isInstance_Object(focused, &Class_LabelWidget)) postCommand_Widget(focused, "trigger");
                else if (isInstance_Object(focused, &Class_InputWidget))
                    postCommand_Widget(focused, "n3ds.keyboard.open");
                else emulateKeyPress_Window(d->window, SDLK_RETURN, 0);
            }
            else setFocusWithMethod_Widget(firstFocus_3ds_(scope), arrowKeys_FocusMethod);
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
    reference = root / "app/res/about/reference.gmi"
    text = reference.read_text()
    start = text.index("The location of user data files can be changed")
    end = text.index("Files with the .lst extension", start)
    text = text[:start] + ("On Nintendo 3DS, Lagrange stores its persistent data in /3ds/lagrange/ "
                          "on the SD card.\n\n") + text[end:]
    reference.write_text(text)
    for name in ("help.gmi", "mobile-help.gmi"):
        path = root / "app/res/about" / name
        text = path.read_text()
        heading = text.index("\n")
        text = text[:heading] + ("\n\n## Nintendo 3DS controls\n\n"
            "* L/R: smaller/larger document text.\n"
            "* Circle Pad: scroll. D-pad: select links or controls.\n"
            "* A: activate. B: back or dismiss. X: enter URL. Y/START: menu.\n"
            "* Open Tabs is available in the collection menu.\n"
            "* Text entry uses the Nintendo system keyboard.\n") + text[heading:]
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
