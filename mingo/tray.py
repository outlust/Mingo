"""The flamingo next to the clock: any click opens Mingo's own dark menu, the control centre.
The chat opens from the menu or with the hotkey.

Windows' grey native menu is kept only as a fallback, if the custom menu window is not available.
"""
import logging

from mingo.config import HOTKEY_LABEL, bundled_dir

log = logging.getLogger(__name__)

WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205


def _icon_image(recording: bool = False):
    from PIL import Image, ImageDraw

    canvas = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    path = bundled_dir() / "mingo" / "ui" / "mingo.png"
    if path.exists():
        sprite = Image.open(path).convert("RGBA")
        sprite = sprite.crop(sprite.getbbox())
        sprite.thumbnail((64, 64), Image.LANCZOS)
        canvas.alpha_composite(sprite, ((64 - sprite.width) // 2, (64 - sprite.height) // 2))
    if recording:  # a red dot, like a recorder: Mingo is listening and writing
        ImageDraw.Draw(canvas).ellipse((38, 38, 63, 63), fill=(239, 68, 68, 255), outline=(255, 255, 255, 255), width=3)
    return canvas


def _icon_class():
    import pystray

    class MingoIcon(pystray.Icon):
        """Routes clicks to Mingo's own windows (pystray 0.19 Windows backend)."""

        on_left = None
        on_right = None

        def _on_notify(self, wparam, lparam):
            if lparam == WM_LBUTTONUP and self.on_left:
                return self.on_left()
            if lparam == WM_RBUTTONUP and self.on_right:
                return self.on_right()
            return super()._on_notify(wparam, lparam)

    return MingoIcon


class Tray:
    def __init__(self, assistant, bar, on_quit, menu=None):
        import pystray

        self.assistant = assistant
        self.bar = bar
        self.on_quit = on_quit
        M, Item = pystray.Menu, pystray.MenuItem
        fallback = M(
            Item(f"Apri la chat   ({HOTKEY_LABEL})", lambda icon, item: bar.show(), default=True),
            Item("Parla con Mingo", lambda icon, item: bar.show(listen=True)),
            M.SEPARATOR,
            Item("Esci da Mingo", lambda icon, item: on_quit()),
        )
        self.title = f"Mingo · clic per il menu, {HOTKEY_LABEL} per la chat"
        self.icon = _icon_class()("Mingo", _icon_image(), self.title, menu=fallback)
        if menu is not None:
            self.icon.on_left = self.icon.on_right = menu.show
        else:
            self.icon.on_left = bar.toggle

    def start(self) -> None:
        self.icon.run_detached()

    def set_recording(self, on: bool) -> None:
        try:
            self.icon.icon = _icon_image(recording=on)
            self.icon.title = "Mingo · dettatura in corso: Ctrl+Alt+D per fermarla" if on else self.title
        except Exception:
            log.exception("cannot update the tray icon")

    def notify(self, title: str, text: str) -> None:
        try:
            self.icon.notify(text, title)
        except Exception:
            log.exception("notification failed")

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            pass
