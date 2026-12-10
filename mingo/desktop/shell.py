"""Mingo's small windows: the island (a pill always at the top centre, saying what Mingo is doing), the chat bar
(it opens from the island) and the tray menu (next to the clock).

Both are frameless tool windows (no taskbar button), hidden until needed. Every window call runs on
one worker thread per window, so the tray icon, the hotkey and the local server never wait on the GUI.
"""
import json
import logging
import queue
import threading
import time

from mingo.desktop import winsys

log = logging.getLogger(__name__)

WIDTH = 640
MIN_HEIGHT = 150
MAX_HEIGHT = 620
TOP_MARGIN = 24
MENU_WIDTH = 300


class Panel:
    def __init__(self, title: str, url: str, width: int, height: int, **window):
        import webview

        self.width = width
        self.height = height
        self.visible = False
        self.quitting = False
        self.shown_at = 0.0
        self._prepared = False
        self._jobs: queue.Queue = queue.Queue()
        self.on_visible = lambda visible: None  # the island hides while the bar is open
        self.window = webview.create_window(
            title, url, width=width, height=height, frameless=True, easy_drag=False,
            on_top=True, hidden=True, resizable=False, text_select=True,
            **{"background_color": "#16171B", **window},
        )
        self.window.events.closing += self._on_closing
        threading.Thread(target=self._worker, name=f"{title}-worker", daemon=True).start()

    def _worker(self) -> None:
        while True:
            name, func = self._jobs.get()
            started = time.time()
            try:
                func()
            except Exception:
                log.exception("%s %s failed", self.window.title, name)
            took = time.time() - started
            if took > 2:
                log.warning("%s %s took %.1fs", self.window.title, name, took)

    def _do(self, name: str, func) -> None:
        if not self.quitting:
            self._jobs.put((name, func))

    def _on_closing(self):
        # Runs on the GUI thread: never block here, just ask the worker to hide.
        if self.quitting:
            return True
        self._do("hide", self._hide)
        return False

    def _hwnd(self) -> int:
        # The native form exists only once pywebview has created the window (startup race).
        if not self.window.events.shown.wait(20) or self.window.native is None:
            raise RuntimeError("window not created yet")
        return int(self.window.native.Handle.ToInt64())

    def _prepare(self) -> None:
        if self._prepared:
            return
        try:
            winsys.prepare_bar_window(self._hwnd())
            self._prepared = True
        except Exception:
            log.exception("cannot prepare %s", self.window.title)

    def _place(self) -> None:
        raise NotImplementedError

    def _open(self) -> None:
        if not self.visible:
            self._prepare()
            try:
                self._place()
            except Exception:
                log.exception("cannot place %s", self.window.title)
            self.window.show()
            self.visible = True
            self.shown_at = time.time()
            self.on_visible(True)

    def _hide(self) -> None:
        if self.visible:
            self.window.hide()
            self.visible = False
            self.on_visible(False)

    def _js(self, payload: dict) -> None:
        self.window.run_js(f"window.mingo && window.mingo.onShow({json.dumps(payload)});")

    def hide(self) -> None:
        self._do("hide", self._hide)

    def blur_hide(self) -> None:
        if time.time() - self.shown_at > 0.8:
            self.hide()

    def resize(self, height: int) -> None:
        height = max(MIN_HEIGHT if isinstance(self, Bar) else 120, min(MAX_HEIGHT, int(height)))
        if abs(height - self.height) < 2:
            return
        self.height = height
        self._do("resize", lambda: self._resize(height))

    def _resize(self, height: int) -> None:
        self._size(self.width, height)

    def _size(self, width: int, height: int) -> None:
        """Resize without showing (pywebview's resize would bring a hidden window up)."""
        if winsys.IS_WINDOWS:
            winsys.resize_window(self._hwnd(), width, height)
        else:
            self.window.resize(width, height)

    def destroy(self) -> None:
        self.quitting = True
        try:
            self.window.destroy()
        except Exception:
            log.exception("cannot destroy %s", self.window.title)


class Bar(Panel):
    def __init__(self, url: str):
        super().__init__("Mingo", url, WIDTH, 420)

    def _place(self) -> None:
        placed = winsys.place_top_center(self._hwnd(), TOP_MARGIN)
        if placed:
            log.info("bar placed at %s", placed)

    def _show(self, command: str | None, listen: bool, run: dict | None, tutorial: bool = False) -> None:
        self._hide_revision = getattr(self, "_hide_revision", 0) + 1
        self._closing = False
        timer = getattr(self, "_close_timer", None)
        if timer:
            timer.cancel()
        self._open()
        self._js({"command": command, "listen": listen, "run": run, "tutorial": tutorial})

    def _hide(self) -> None:
        """Let the visible avatar leave before hiding the native window.

        The timer only enqueues work; reopening invalidates an old completion.
        Chat operations and native UI threads never wait for the animation.
        """
        if not self.visible or getattr(self, "_closing", False):
            return
        self._hide_revision = getattr(self, "_hide_revision", 0) + 1
        revision = self._hide_revision
        try:
            delay = self.window.evaluate_js("window.mingo && window.mingo.onHide ? window.mingo.onHide() : 0")
            delay = min(.5, max(0., float(delay or 0) / 1000))
        except Exception:
            delay = 0
        if not delay:
            super()._hide()
            return
        self._closing = True
        def finish():
            if revision == self._hide_revision:
                self._closing = False
                super(Bar, self)._hide()
        self._close_timer = threading.Timer(delay, lambda: self._do("finish hide", finish))
        self._close_timer.daemon = True
        self._close_timer.start()

    def show(self, command: str | None = None, listen: bool = False, run: dict | None = None,
             tutorial: bool = False) -> None:
        """run: an action picked in the tray menu, answered in the chat ({action, args, confirm}); tutorial: the
        mini tutorial on how Mingo works."""
        self._do("show", lambda: self._show(command, listen, run, tutorial))

    def toggle(self) -> None:
        self._do("toggle", lambda: self._hide() if self.visible and not getattr(self, "_closing", False) else self._show(None, False, None))


class Menu(Panel):
    """The dark menu on the tray icon (left or right click): Mingo is managed from here."""

    def __init__(self, url: str):
        super().__init__("Mingo menu", url, MENU_WIDTH, 440)
        self._anchor: tuple[int, int] | None = None

    def _place(self) -> None:
        self._anchor = winsys.cursor_position()
        winsys.place_near_point(self._hwnd(), *self._anchor)

    def _show(self) -> None:
        self._hide()
        self._open()
        self._js({})

    def show(self) -> None:
        self._do("show", self._show)

    def _resize(self, height: int) -> None:
        self._size(self.width, height)
        if self.visible and self._anchor:
            winsys.place_near_point(self._hwnd(), *self._anchor)


ISLAND_WIDTH = 140  # the logo and three buttons: talk, chat, menu (smaller than a browser tab)
ISLAND_WIDE = 470  # while it says something: an answer, a download, a warning
ISLAND_HEIGHT = 30
ISLAND_TOP = 6


class Island(Panel):
    """Mingo lives at the top of the screen, like the iPhone's Dynamic Island: a small pill with three buttons
    (talk, chat, menu) that widens to say what Mingo is doing or answering, then goes back small. Clicking it
    does not take the keyboard from the program you write in. It steps aside while the bar is open and while a
    game, a video or a presentation fills the screen."""

    CHECK = 2.0  # seconds between looks at a full-screen app

    def __init__(self, url: str, bar: "Bar", settings=None):
        self.settings = settings  # remembers where you dragged it
        # pywebview makes windows at least 200 x 100 unless told otherwise (measured: the island came out huge)
        # Two guards, so the corners go on every PC: the page is transparent around the oval it draws (on PCs whose
        # graphics card composes the page on its own, Windows' cut does not reach it: seen on a 150% Windows 11),
        # and the window is cut to the oval by Windows (else its grey background shows around the page).
        super().__init__("Mingo island", url, ISLAND_WIDTH, ISLAND_HEIGHT, min_size=(60, 20),
                         background_color="#0B0B0E", transparent=True)
        self._cut: tuple[int, int] | None = None  # the size the oval was cut for
        self.bar = bar
        self.wide = False
        self.wanted = True  # shown unless the bar is open or a full-screen app is in front
        bar.on_visible = lambda open_: self._do("follow bar", self._follow)
        threading.Thread(target=self._watch, name="island-watch", daemon=True).start()

    def _prepare(self) -> None:
        super()._prepare()
        try:
            winsys.no_activate(self._hwnd())
            winsys.plain_frame(self._hwnd())  # no Windows 11 border and corners around the pill
        except Exception:
            log.exception("cannot keep the island from taking the keyboard")
        try:  # the window under the transparent page: dark like the island while the page loads (not grey)
            from System import Action
            from System.Drawing import ColorTranslator

            form = self.window.native
            form.Invoke(Action(lambda: setattr(form, "BackColor", ColorTranslator.FromHtml("#0B0B0E"))))
        except Exception:
            log.exception("cannot darken the island's window")

    def _open(self) -> None:
        was = self.visible
        super()._open()
        if not was and self.visible:
            try:
                self._size(self.width, ISLAND_HEIGHT)  # the size pywebview may have changed when showing
                self._place()
            except Exception:
                log.exception("cannot shape the island")

    def _place(self) -> None:
        hwnd = self._hwnd()
        pos = getattr(self.settings, "island_pos", None)
        if pos:  # where you left it (the middle of the island stays there when it widens)
            winsys.move_window(hwnd, pos[0] - winsys.window_rect(hwnd)[2] // 2, pos[1])
        else:
            winsys.place_top_center(hwnd, ISLAND_TOP)
        self._shape()

    def _shape(self) -> None:
        """An oval, nothing around it: the window cut by Windows (SetWindowRgn) to the size it really has on screen,
        in physical pixels (any display scaling). Measured on a real Windows over a white page: the corners show
        what is behind. WinForms' own Region did not survive the resizes."""
        hwnd = self._hwnd()
        _, _, w, h = winsys.window_rect(hwnd)
        done = winsys.pill_shape(hwnd)
        self._cut = (w, h) if done.get("has") else None  # not cut: try again at the next look
        log.info("island oval %s", done)

    def _keep_shape(self) -> None:
        """Something resized the window (a display scaling change, pywebview): cut the oval again."""
        if self.visible:
            hwnd = self._hwnd()
            _, _, w, h = winsys.window_rect(hwnd)
            if (w, h) != self._cut or not winsys.has_region(hwnd):
                self._shape()

    def drag(self) -> None:
        """Pressed on the logo: the island follows the mouse until the button is let go, then stays there."""
        self._do("drag", self._drag)

    def _drag(self) -> None:
        hwnd = self._hwnd()
        x0, y0 = winsys.cursor_position()
        left, top, w, _ = winsys.window_rect(hwnd)
        moved = False
        while winsys.left_button_down():
            x, y = winsys.cursor_position()
            if moved or abs(x - x0) + abs(y - y0) > 4:
                moved = True
                winsys.move_window(hwnd, left + x - x0, max(0, top + y - y0))
            time.sleep(0.01)
        if moved and self.settings is not None:
            left, top, w, _ = winsys.window_rect(hwnd)
            self.settings.island_pos = [left + w // 2, top]
            self.settings.save()

    def home(self) -> None:
        """Double click on the logo: back to the top centre."""
        if self.settings is not None:
            self.settings.island_pos = None
            self.settings.save()
        self._do("place", self._place)

    def gaze(self) -> tuple[float, float]:
        """Where the mouse is, seen from Mingo's eyes (the logo on the left): -1..1 across and down."""
        try:
            left, top, w, h = winsys.window_rect(self._hwnd())
            x, y = winsys.cursor_position()
        except Exception:
            return 0.0, 0.0
        ex, ey = left + h // 2, top + h // 2
        dx, dy = x - ex, y - ey
        reach = 300.0  # pixels: farther than this, the eyes look all the way
        return max(-1.0, min(1.0, dx / reach)), max(-1.0, min(1.0, dy / reach))

    def set_wide(self, wide: bool) -> None:
        if wide != self.wide:
            self.wide = wide
            self._do("width", self._apply_width)

    def _apply_width(self) -> None:
        self.width = ISLAND_WIDE if self.wide else ISLAND_WIDTH
        self._size(self.width, ISLAND_HEIGHT)
        if self.visible:
            self._place()  # same middle, new oval

    def _follow(self) -> None:
        should = self.wanted and not self.bar.visible and not winsys.fullscreen_in_front()
        if should and not self.visible:
            self._open()
        elif not should and self.visible:
            self._hide()

    def _watch(self) -> None:
        while not self.quitting:
            time.sleep(self.CHECK)
            self._do("follow", self._follow)
            self._do("shape", self._keep_shape)

    def start(self) -> None:
        self._do("follow", self._follow)

    def expand(self) -> None:
        """The click: the bar opens where the island was."""
        self.bar.show()

    def _resize(self, height: int) -> None:
        pass  # always the same pill
