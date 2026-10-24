"""The flamingo next to the clock: left click opens the quick bar, right click shows the task menu."""
import logging

from mingo import winsys
from mingo.config import HOTKEY_LABEL, bundled_dir

log = logging.getLogger(__name__)

TASKS = [
    ("Il PC è lento?", "il pc è lento"),
    ("Metti in ordine Download", "metti in ordine la cartella download"),
    ("Trova i file doppi", "trova i file doppi"),
    ("Libera spazio", "libera spazio"),
    ("Controlla i download", "controlla i download"),
    ("Correggi un testo", "correggi un testo"),
]

JOB_LABELS = [
    ("download_guard", "Sorveglia i file scaricati"),
    ("tidy_downloads", "Metti in ordine Download ogni giorno"),
    ("duplicate_scan", "Cerca file doppi ogni settimana"),
    ("health_watch", "Avvisami se il PC è in difficoltà"),
]


def _icon_image():
    from PIL import Image

    candidates = [bundled_dir() / "mingo" / "ui" / "mingo.png"]
    sprite = None
    for path in candidates:
        if path.exists():
            sprite = Image.open(path).convert("RGBA")
            break
    canvas = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    if sprite:
        sprite.thumbnail((64, 64), Image.NEAREST)
        canvas.alpha_composite(sprite, ((64 - sprite.width) // 2, (64 - sprite.height) // 2))
    return canvas


class Tray:
    def __init__(self, assistant, bar, on_quit):
        import pystray

        self.pystray = pystray
        self.assistant = assistant
        self.bar = bar
        self.on_quit = on_quit
        self.icon = pystray.Icon("Mingo", _icon_image(), "Mingo · clicca per chiamarmi", menu=self._menu())

    def _menu(self):
        M, Item, sep = self.pystray.Menu, self.pystray.MenuItem, self.pystray.Menu.SEPARATOR
        settings = self.assistant.settings

        def run(command):
            return lambda icon, item: self.bar.show(command=command)

        def toggle_job(name):
            def action(icon, item):
                settings.jobs[name] = not settings.job(name)
                settings.save()
                if name == "download_guard":
                    self.assistant.set_download_guard(settings.job(name))
            return action

        def job_checked(name):
            return lambda item: settings.job(name)

        return M(
            Item(f"Chiedi a Mingo   ({HOTKEY_LABEL})", lambda icon, item: self.bar.show(), default=True),
            Item("Parla con Mingo 🎤", lambda icon, item: self.bar.show(listen=True)),
            sep,
            *[Item(label, run(command)) for label, command in TASKS],
            Item("Annulla l'ultima cosa fatta", run("annulla")),
            sep,
            Item("Lavori automatici", M(*[Item(label, toggle_job(name), checked=job_checked(name)) for name, label in JOB_LABELS])),
            Item("Avvia con Windows", self._toggle_autostart, checked=lambda item: winsys.autostart_enabled(),
                 visible=winsys.exe_command() is not None),
            Item("Apri la memoria di Mingo", lambda icon, item: self.assistant.act("open_vault", {})),
            sep,
            Item("Esci da Mingo", lambda icon, item: self.on_quit()),
        )

    def _toggle_autostart(self, icon, item):
        winsys.set_autostart(not winsys.autostart_enabled())

    def start(self) -> None:
        self.icon.run_detached()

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
