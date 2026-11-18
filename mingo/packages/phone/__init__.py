"""Telefono: carica i file sul tuo Google Drive e manda note al telefono, che a sua volta può chiedere cose al PC. Leggi README.md."""
import logging
from pathlib import Path

from mingo.cloud.google import GoogleError, NotConnected
from mingo.core.answer import btn, reply
from mingo.tools import files

NAME = "phone"
TITLE = "Telefono"
EXAMPLES = ["carica su drive il contratto d'affitto", "salva la tesi su google drive", "manda al telefono: comprare il latte"]
SETTINGS = {}
JOBS = {"drive_bridge": {"every": 60, "heavy": False, "setting": None}}
USES = []

log = logging.getLogger(__name__)


def upload_to_drive(core, path: Path) -> dict:
    # also used by the bridge (core.tool) when the phone asks «mandami il contratto»
    if not path.is_file() or not files.is_allowed(path, core.roots()):
        raise PermissionError("Posso caricare solo file delle tue cartelle personali.")
    if path.stat().st_size > 2 * 1024**3:
        raise PermissionError("Il file è più grande di 2 GB: meglio caricarlo a mano.")
    info = core.drive.upload(path)
    log.info("uploaded %s to Drive", path.name)
    return info


TOOLS = {"upload_to_drive": upload_to_drive}


def drive_needed(core) -> dict:
    if not core.google.configured:
        return reply("Il collegamento a Google Drive non è ancora attivo in questa versione di Mingo.", kind="warn")
    return reply("Prima devo collegarmi al tuo Google Drive (una volta sola).",
                 {"type": "buttons", "buttons": [btn("Collega Google Drive", "google_connect", style="primary")]}, kind="warn")


def do_drive_upload(core, query: str) -> dict:
    if not core.google.connected:
        return drive_needed(core)
    results = core.index.search(query)
    if not results:
        return reply(f"Non trovo file per «{query}». Prova con un'altra parola del nome.", kind="warn")
    items = [{"title": r["name"], "subtitle": f"{r['folder']} · {r['size']}",
              "buttons": [btn("Carica su Drive", "drive_upload", {"path": r["path"]}, style="primary")]}
             for r in results[:5]]
    return reply("Quale carico nella cartella «Mingo» del tuo Drive?", {"type": "list", "items": items})


def act_drive_upload(core, path: str) -> dict:
    if not core.google.connected:
        return drive_needed(core)
    try:
        info = upload_to_drive(core, Path(path))
    except NotConnected:
        return drive_needed(core)
    except GoogleError as exc:
        return reply(f"Drive non ha accettato il file: {exc}", kind="error")
    buttons = [btn("Apri su Drive", "open_url", {"url": info["webViewLink"]})] if info.get("webViewLink") else []
    return reply(f"Fatto: «{info.get('name', Path(path).name)}» è nella cartella «Mingo» del tuo Drive.",
                 {"type": "buttons", "buttons": buttons}, kind="ok")


def do_send_to_phone(core, text: str) -> dict:
    if not core.google.connected:
        return drive_needed(core)
    core.bridge.send("phone", "note", text)
    return reply(f"Mandato al telefono: «{text}». Lo vedrà appena si collega.", kind="ok")


def act_google_connect(core, quiet: bool = False) -> dict:
    if not core.google.configured:
        return drive_needed(core)
    core.google.start_connect()
    if quiet:
        return {"text": "", "blocks": [], "silent": True}
    return reply("Ho aperto il browser: accedi con il tuo account Google e premi «Consenti». "
                 "Mingo vedrà solo i file che crea lui, non il resto del tuo Drive.", kind="ok")


def act_google_disconnect(core, quiet: bool = False) -> dict:
    core.google.disconnect()
    core.drive.forget()
    if quiet:
        return {"text": "", "blocks": [], "silent": True}
    return reply("Ho scollegato Google Drive.", kind="ok")


def job_drive_bridge(core) -> None:
    # every minute: reads what the phone sent (notes, questions) and answers
    if not core.google.connected:
        return
    try:
        core.bridge.poll()
    except NotConnected:
        core.news.add("cloud", "Il collegamento con Google Drive è scaduto: ricollegalo dalle impostazioni.",
                      [{"label": "Ricollega", "action": "google_connect", "args": {}, "style": "primary"}],
                      key="drive_expired")
