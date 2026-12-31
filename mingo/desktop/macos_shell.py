"""Cocoa host for the existing chat/menu/island. No Windows HWNDs or alternate UI.

All AppKit calls run on the main thread. HTTP request workers only queue work.
Imports stay lazy so Linux tests and Windows builds do not need PyObjC.
"""
import json
import logging
import time

from mingo.desktop.shell import Bar, Menu, Panel

log = logging.getLogger(__name__)


def panel_rect(area, width, height, kind, anchor=None):
    """Cocoa points (bottom-left origin), inside the monitor's visible area."""
    x, y, w, h = area
    width, height = min(width, max(1, w-16)), min(height, max(1, h-16))
    left = x + (w-width)/2
    bottom = y+24 if kind == "chat" else y+h-height-6
    if kind == "menu" and anchor:
        left, bottom = anchor[0]-width, anchor[1]-height-6
    return (max(x+8, min(left, x+w-width-8)),
            max(y+8, min(bottom, y+h-height-8)), width, height) if kind != "island" else (
                left, bottom, width, height)


def _rect(rect):
    return rect.origin.x, rect.origin.y, rect.size.width, rect.size.height


def _screen_at_pointer():
    import AppKit as A
    p = A.NSEvent.mouseLocation()
    return next((s for s in A.NSScreen.screens() if A.NSPointInRect(p, s.frame())), A.NSScreen.mainScreen())


def _main(fn, *args):
    from PyObjCTools import AppHelper
    AppHelper.callAfter(fn, *args)


class MacPanel:
    """Mixin replacing the HWND-dependent placement methods of the shared shell."""
    kind = "chat"
    _screen = None

    def _prepare(self):
        if self._prepared:
            return
        self._prepared = True
        def configure():
            import AppKit as A
            native = self.window.native
            native.setLevel_(A.NSFloatingWindowLevel)
            native.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                          A.NSWindowCollectionBehaviorFullScreenAuxiliary)
            native.setHasShadow_(True)
        _main(configure)

    def _place_native(self, fresh=False):
        import AppKit as A
        if fresh or self._screen not in A.NSScreen.screens():
            self._screen = _screen_at_pointer()
        if self._screen is None:
            return
        anchor = A.NSEvent.mouseLocation() if self.kind == "menu" and fresh else getattr(self, "_anchor", None)
        self._anchor = anchor
        rect = panel_rect(_rect(self._screen.visibleFrame()), self.width, self.height, self.kind, anchor)
        self.window.native.setFrame_display_(A.NSMakeRect(*rect), True)

    def _place(self):
        _main(self._place_native, True)

    def _resize(self, height):
        # Resize a hidden panel without showing it, preserving the selected monitor.
        _main(self._place_native)


class MacBar(MacPanel, Bar):
    pass


class MacMenu(MacPanel, Menu):
    kind = "menu"


class MacIsland(MacPanel, Panel):
    kind = "island"

    def __init__(self, url, bar, settings, view):
        super().__init__("Mingo island", url, 140, 30, min_size=(60, 20),
                         transparent=True, focus=False)
        self.bar, self.settings, self.view = bar, settings, view
        self._gaze = (0.0, 0.0)
        self._drag_origin = None
        self._position = None  # Cocoa coordinates, separate from Windows' saved coordinates.
        self._last_view = {}
        self._view_at = 0.0

    def start(self):
        self._prepare()
        _main(self._tick)

    def _tick(self):
        from PyObjCTools import AppHelper
        import AppKit as A
        if self.quitting:
            return
        try:
            if self.bar._screen is not None and self.bar.visible:
                self._screen = self.bar._screen
            self._place_native()
            native = self.window.native
            frame = native.frame()
            mouse = A.NSEvent.mouseLocation()
            self._gaze = (max(-1., min(1., (mouse.x-frame.origin.x-15)/300)),
                          max(-1., min(1., (frame.origin.y+15-mouse.y)/300)))
            if self._drag_origin is not None:
                if A.NSEvent.pressedMouseButtons() & 1:
                    start, point = self._drag_origin
                    self._position = (point[0]+mouse.x-start.x, point[1]+mouse.y-start.y)
                else:
                    self._drag_origin = None
            if self._position:
                area = self._screen.visibleFrame()
                x, y = self._position
                x = max(area.origin.x, min(x, area.origin.x+area.size.width-self.width))
                y = max(area.origin.y, min(y, area.origin.y+area.size.height-30))
                native.setFrameOrigin_(A.NSMakePoint(x, y))
                frame = native.frame()
            if time.monotonic()-self._view_at > .5:
                self._last_view, self._view_at = self.view(), time.monotonic()
            v = self._last_view  # quiet: a download in the background, there for who looks (island_native._decide)
            active = (v.get("busy") or v.get("text")) and not v.get("quiet") or v.get("skin", "idle") != "idle" \
                or v.get("listening")  # the sign that the microphone is open: without it Mingo does not listen
            hover = A.NSPointInRect(mouse, A.NSInsetRect(frame, -20, -12))
            show = not self.bar.visible and (not self.settings.island_autohide or active or hover or self._drag_origin)
            if show and not self.visible:
                native.orderFrontRegardless()  # The island must never activate the app or take typing focus.
                self.visible = True
            elif not show and self.visible:
                native.orderOut_(None)
                self.visible = False
        except Exception:
            log.exception("Mac island update")
        AppHelper.callLater(.12, self._tick)

    def expand(self):
        self.bar.show()

    def set_wide(self, wide):
        self.width = 470 if wide else 140

    def gaze(self):
        return self._gaze

    def drag(self):
        def begin():
            import AppKit as A
            frame = self.window.native.frame()
            self._drag_origin = (A.NSEvent.mouseLocation(), (frame.origin.x, frame.origin.y))
        _main(begin)

    def home(self):
        self._position = None
        self._screen = None


def run(assistant, server, show_at_start=True):
    import AppKit as A
    import webview
    from webview.menu import Menu as AppMenu, MenuAction, MenuSeparator
    from mingo.engines.background import Background
    from mingo.desktop.macos_glow import MacGlow
    from mingo.core.config import data_dir

    bar = MacBar(server.url)
    menu = MacMenu(server.menu_url)
    island = MacIsland(server.island_url, bar, assistant.settings, assistant.visual_view)
    server.shell, server.menu, server.island = bar, menu, island
    background = Background(assistant)
    assistant.throttled = background.throttled
    assistant.notify = lambda title, text: assistant.island_say(f"{title}: {text}", seconds=12)
    glow = MacGlow(bar, assistant.settings)
    quitting = False

    def quit_app():
        nonlocal quitting
        if quitting:
            return
        quitting = True
        background.stop()
        assistant.recorder.stop()
        assistant.speaker.stop()
        glow.destroy()
        for panel in (island, menu, bar):
            panel.destroy()

    server.on_quit = quit_app
    # Cocoa's Cmd+Q uses pywebview's closing event, so allow it to quit all panels.
    for panel in (bar, menu, island):
        panel.window.events.closing -= panel._on_closing

    def closing():
        if not quitting:
            quit_app()
        return True
    bar.window.events.closing += closing
    island.window.events.closing += closing
    menu.window.events.closing += closing

    def ready():
        if not all(p.window.events.loaded.wait(30) for p in (bar, menu, island)):
            log.error("macOS WebKit did not finish loading Mingo")
            quit_app()
            return
        def set_icon():
            icon = A.NSImage.alloc().initWithContentsOfFile_(str(server_ui_icon()))
            A.NSApplication.sharedApplication().setApplicationIconImage_(icon)
        _main(set_icon)
        island.start()
        glow.start()
        background.start()
        if show_at_start:
            bar.show()
        log.info("macOS desktop ready: chat, menu, island and monitor glow")

    items = [MenuAction("Apri la chat", bar.show), MenuAction("Menu e personalizzazione", menu.show),
             MenuAction("Riporta l’isola al centro", island.home), MenuSeparator(), MenuAction("Esci da Mingo", quit_app)]
    try:
        webview.start(ready, gui="cocoa", private_mode=False, storage_path=str(data_dir()/"webview"),
                      menu=[AppMenu("Mingo", items)])
    finally:
        quit_app()


def server_ui_icon():
    from mingo.desktop.server import UI_DIR
    return UI_DIR / "mingo.png"
