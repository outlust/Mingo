import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from mingo import machine, office, pacchetti, router, textdocs, winsys
from mingo.dictation import Dictation
from mingo.live import SOURCES, LiveSession, loopback_available, stamp
from mingo.actions import ActionLog
from mingo.background import News
from mingo.cloud.bridge import Bridge
from mingo.cloud.google import Drive, GoogleAccount, GoogleError, NotConnected
from mingo.config import IS_WINDOWS, LLM_MODELS, VOICE_MODELS, Settings, data_dir, user_folders
from mingo.engine import EngineUnavailable
from mingo.llm import LocalLLM, unavailable_message
from mingo.memory import Memory
from mingo.tools import (browser, clickfix, compose, docfix, everyday, files, fixit, howto, organize, pcdo, pcguide, review,
                         security, study, system, winsearch, writing)
from mingo import speech
from mingo.speech import Speaker
from mingo.voice import Recorder, Whisper, voice_message

log = logging.getLogger(__name__)

SETTING_LABELS = [
    ("download_guard", "Sorveglia i file che scarichi"),
    ("tidy_downloads", "Metti in ordine Download ogni giorno"),
    ("duplicate_scan", "Cerca file doppi ogni settimana"),
    ("health_watch", "Avvisami se il PC è in difficoltà"),
    ("clickfix_guard", "Blocca i comandi truffa copiati dai siti (ClickFix)"),
]

QUICK_TASKS = [
    {"icon": "search", "label": "Trova un file", "hint": "anche se ricordi solo una parola", "text": "trova "},
    {"icon": "tidy", "label": "Metti in ordine i file", "hint": "Download, Desktop e Documenti, per argomento", "text": "metti in ordine download, desktop e documenti"},
    {"icon": "gauge", "label": "Il PC è lento?", "hint": "cosa pesa e come velocizzarlo", "text": "il pc è lento"},
    {"icon": "disk", "label": "Libera spazio", "hint": "file grandi e vecchi installer", "text": "libera spazio"},
    {"icon": "copy", "label": "File doppi", "hint": "copie identiche da togliere", "text": "trova i file doppi"},
    {"icon": "pen", "label": "Correggi un testo o un file", "hint": "anche dentro un documento Word", "text": "correggi un testo"},
    {"icon": "shield", "label": "Controlla i download", "hint": "file sospetti e virus", "text": "controlla i download"},
]

HELP_EXAMPLES = [
    "Trovami il pdf del contratto",
    "Metti in ordine la cartella Download",
    "Trova i file doppi",
    "Libera spazio sul disco",
    "Il PC è lento",
    "Correggi il file relazione.docx",
    "Questo sito è sicuro? poste-ita1iane.com",
    "Cerca su internet orari farmacia di turno",
    "Ricorda che le fatture sono in C:\\Lavoro\\Fatture",
    "Controlla i download",
    "Che tempo fa domani?",
    "Ricordami tra 10 minuti di togliere la pasta",
    "Quanti giorni mancano a Natale?",
    "Quanto fa il 22% di 350?",
]

CHAT_LIVE = (
    "Oggi è {today}, sono le {now}.{city} Se ti chiedono notizie recenti, prezzi, risultati sportivi o altre cose "
    "che cambiano e non le sai, dillo e suggerisci di scrivere «cerca su internet» seguito dalla domanda."
)
CHAT_SYSTEM = (
    "Sei Mingo, un amico esperto di computer che aiuta persone non tecniche su Windows. "
    "Rispondi in un italiano corretto, semplice e naturale, con frasi complete, in massimo 5 frasi, senza termini "
    "tecnici. "
    "Non inventare informazioni: se non sai una cosa dillo. Non dire mai di aver fatto azioni sul PC. /no_think"
)


def btn(label: str, action: str, args: dict | None = None, style: str = "ghost", confirm: str | None = None) -> dict:
    return {"label": label, "action": action, "args": args or {}, "style": style, "confirm": confirm}


# The island's microphone listens until you press it again: a pause to think never cuts what you say (measured in
# packaging/voice_scenarios.py: any automatic end cut long requests). Only safety nets: nobody talks for 15 s,
# a minute of silence after you spoke (you forgot it on), 3 minutes in all.
ISLAND_LISTEN = {"max_seconds": 180, "silence_after_speech": 60, "wait_for_speech": 15}


def _short_folder(folder: str) -> str:
    """«C:\\Users\\Ada\\Documents\\Bollette» -> «Documenti, Bollette»: how a folder is said aloud."""
    home = str(Path.home())
    rest = folder[len(home):].strip("\\/") if folder.lower().startswith(home.lower()) else folder
    names = {"documents": "Documenti", "downloads": "Download", "desktop": "Desktop", "pictures": "Immagini",
             "music": "Musica", "videos": "Video"}
    parts = [names.get(p.lower(), p) for p in re.split(r"[\\/]", rest) if p]
    return ", ".join(parts[-3:]) or folder


def spoken(text: str) -> str:
    """The first sentences of an answer, without lists and symbols: what Mingo says aloud."""
    text = re.sub(r"[*_#`•→]", " ", text.split("\n")[0])
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(sentences[:2]).strip()


def reply(text: str, *blocks: dict, kind: str = "info") -> dict:
    return {"text": text, "blocks": [b for b in blocks if b], "kind": kind}


def _lesson_title(text: str) -> str:
    """'trascrivi la lezione di storia' -> 'Lezione di storia'."""
    m = re.search(r"\b(lezione|riunione|conferenza|call|videochiamata|webinar|interrogazione|seminario|incontro|corso)"
                  r"(\s+(?:di|del|della|dello|dei|delle|sul|sulla|sui|con|per)\s+[^.,;!?]{1,60})?", text, re.I)
    if not m:
        return "Trascrizione"
    title = (m.group(1) + (m.group(2) or "")).strip()
    return title[0].upper() + title[1:]


def _folder_names(paths: list[Path]) -> str:
    """«Download», «Desktop» e «Documenti»"""
    names = [f"«{organize.friendly_path(p)}»" for p in paths]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]


class EventBus:
    def __init__(self):
        self._events: list[dict] = []
        self._lock = threading.Lock()
        self._next = 1

    def push(self, event: dict) -> None:
        with self._lock:
            event["id"] = self._next
            self._next += 1
            self._events.append(event)
            self._events = self._events[-100:]

    def since(self, after: int) -> list[dict]:
        with self._lock:
            return [e for e in self._events if e["id"] > after]


class Assistant:
    def __init__(self, settings: Settings | None = None, memory: Memory | None = None, log: ActionLog | None = None):
        self.settings = settings or Settings.load()
        self.memory = memory or Memory()
        self.log = log or ActionLog()
        self.llm = self._new_llm()
        self.whisper = self._new_whisper()
        self._voice_upgrading = False
        self.weather = everyday.Weather()
        self.reminders = everyday.Reminders(lambda text, late: self._on_reminder(text, late))
        self.recorder = Recorder()
        self.dictation = Dictation(self.recorder, lambda: self.whisper, winsys.type_text, winsys.backspace,
                                   self._on_dictation_change)
        self.foreground = winsys.ForegroundTracker()  # started by the desktop app
        self.live: LiveSession | None = None
        self.voice_mode = False  # a request said aloud from the island: the answer is spoken and short
        self.voice_state = ""  # "listening", "thinking" while a voice turn runs
        self.island_message: tuple[str, str, float] | None = None  # (text, kind, until): shown in the island
        self.last_answer: dict | None = None  # the whole answer to the last request said aloud: «Leggi tutto»
        self.last_files: list[str] = []  # the files of the last answer, for "aprilo", "il secondo"
        self.last_lesson: dict | None = None  # {"title", "path", "text", "summary"} after a transcription
        self.quiz: dict | None = None
        self.live_fix: office.LiveCorrector | textdocs.FileLiveCorrector | None = None  # correcting while you write
        self.doc_busy = False
        self.on_dictation = lambda active: None  # the tray icon turns red while dictating
        self.speaker = Speaker()
        self.google = GoogleAccount()
        self.drive = Drive(self.google)
        self.bridge = Bridge(self, self.drive)
        self.events = EventBus()
        self.news = News()
        self.index = files.FileIndex(self.roots)
        self.plans: dict[str, dict] = {}
        self.guard: security.DownloadGuard | None = None
        self.clipboard_guard: clickfix.ClipboardGuard | None = None
        self.command_sentinel: clickfix.CommandSentinel | None = None
        self.notify = lambda title, text: None
        self.state: dict = {}  # each package keeps its own things here, under its NAME

    def start_background(self) -> None:
        if self.index.is_stale():
            self.index.build_async()
        threading.Thread(target=files.empty_old_quarantine, daemon=True).start()
        self.set_download_guard(self.settings.job("download_guard"))
        self.set_clickfix_guard(self.settings.job("clickfix_guard"))
        self.reminders.start()

    def set_clickfix_guard(self, enabled: bool) -> None:
        if enabled and not self.clipboard_guard:
            self.clipboard_guard = clickfix.ClipboardGuard(self._on_clickfix_clipboard)
            self.command_sentinel = clickfix.CommandSentinel(self._on_clickfix_command,
                                                             allowed=self.settings.clickfix_allowed)
            if not (self.clipboard_guard.start() and self.command_sentinel.start()):
                self.clipboard_guard = self.command_sentinel = None
        elif not enabled and self.clipboard_guard:
            self.clipboard_guard.stop()
            self.command_sentinel.stop()
            self.clipboard_guard = self.command_sentinel = None

    def _on_clickfix_clipboard(self, text: str, source: str, reasons: list[str]) -> None:
        site = source.replace(".exe", "").capitalize()
        message = (f"Una pagina aperta in {site} ha copiato di nascosto un comando pericoloso: "
                   + ", ".join(reasons) + ". L'ho tolto dagli appunti: se ti chiede di premere Win+R e Ctrl+V, è una truffa.")
        self.news.add("shield", message, [btn("Era voluto, ripristina", "restore_clipboard", style="ghost",
                                              confirm="Rimetto il comando negli appunti? Fallo solo se l'hai copiato tu da un sito di cui ti fidi.")],
                      key="clickfix")
        self.events.push({"type": "security_alert", "text": message})
        self.notify("Truffa bloccata", "Una pagina web ha provato a farti eseguire un comando pericoloso. L'ho bloccato.")

    def _on_clickfix_command(self, command: str, reasons: list[str], parent: str = "", opener: str = "") -> None:
        started = {"explorer.exe": "da Esegui (Win+R) o da Esplora file", "cmd.exe": "da una finestra del Prompt dei comandi",
                   "windowsterminal.exe": "dal Terminale", "openconsole.exe": "dal Terminale",
                   "conhost.exe": "da una finestra di comandi"}.get(parent.lower(), f"da {parent}" if parent else "")
        if opener and opener.lower() not in ("explorer.exe", parent.lower()):
            started += f" (aperta da {opener})"  # the program that opened the command window
        message = (f"Ho fermato un comando pericoloso avviato {started}: " + ", ".join(reasons)
                   + f". Il comando era: «{clickfix.shorten(command)}». Se te l'ha chiesto una pagina web («verifica di "
                   "non essere un robot»), era una truffa. Se invece l'hai lanciato tu e sai cos'è, puoi permetterlo.")
        self.news.add("shield", message, [
            btn("Controlla i download", "chat", {"text": "controlla i download"}, style="primary"),
            btn("Era mio, permettilo", "clickfix_allow", {"command": command}, style="ghost",
                confirm="Non lo blocco più. Fallo solo se il comando l'hai scritto tu o viene da un programma di cui ti fidi."),
        ], key="clickfix_cmd")
        self.events.push({"type": "security_alert", "text": message})
        self.notify("Comando pericoloso fermato", "Ho bloccato un comando che stava per scaricare un programma sospetto.")

    def act_clickfix_allow(self, command: str) -> dict:
        """«Era mio»: this exact command is never stopped again (the others still are)."""
        if command not in self.settings.clickfix_allowed:
            self.settings.clickfix_allowed.append(command)
            self.settings.save()
        if self.command_sentinel:
            self.command_sentinel.allowed.add(clickfix.normalize(command))
        return reply("Va bene: questo comando non lo blocco più. Rilancialo pure.", kind="ok")

    def act_restore_clipboard(self) -> dict:
        if self.clipboard_guard and self.clipboard_guard.restore():
            return reply("Ho rimesso il comando negli appunti.", kind="warn")
        return reply("Non c'è niente da ripristinare.")

    def set_download_guard(self, enabled: bool) -> None:
        if enabled and not self.guard:
            self.guard = security.DownloadGuard(user_folders()["Download"], self._on_download_alert)
            if not self.guard.start():
                self.guard = None
        elif not enabled and self.guard:
            self.guard.stop()
            self.guard = None

    def roots(self) -> list[Path]:
        extra = list(self.settings.extra_folders) + [str(p) for p in self.memory.places().values()]
        return files.allowed_roots(extra)

    def _on_download_alert(self, result: dict) -> None:
        verdict = self._file_verdict(result, from_guard=True)
        self.events.push({"type": "download_alert", "message": verdict})
        self.news.add("shield", f"Hai scaricato «{result['name']}»: " + result["reasons"][0], verdict.get("buttons"))
        title = "File pericoloso!" if result["level"] == "pericolo" else "Attenzione a un download"
        self.notify(title, f"{result['name']}: {result['reasons'][0]}")

    # ---- settings ------------------------------------------------------------------

    def settings_view(self) -> dict:
        s = self.settings
        items = [{"key": k, "label": label, "value": s.job(k)} for k, label in SETTING_LABELS]
        if winsys.exe_command():
            items.append({"key": "autostart", "label": "Avvia Mingo quando accendi il PC", "value": winsys.autostart_enabled()})
        items.append({"key": "speak_replies", "label": "Leggi le risposte ad alta voce", "value": s.speak_replies,
                      "disabled": not self.speaker.available})
        items.append({"key": "ai_correction", "label": "Correzione anche con l'IA (trova più errori, ma può sbagliare)",
                      "value": s.ai_correction})
        items.append({"key": "island_autohide", "label": "Nascondi l'isola: compare portando il mouse in alto",
                      "value": s.island_autohide})
        return {"items": items, "memory": str(self.memory.root), "google": self.google_status(),
                "performance": self.performance_view()}

    # ---- how much of the PC Mingo uses (mingo/machine.py) ---------------------------

    def _new_llm(self) -> LocalLLM:
        llm = LocalLLM(self.settings)
        llm.on_slow = self._brain_too_slow
        return llm

    def _new_whisper(self) -> Whisper:
        whisper = Whisper(self.settings.voice_model)
        whisper.idle_shutdown = min(300, self.settings.plan().idle_seconds)
        return whisper

    def performance_view(self) -> dict:
        s, pc = self.settings, machine.Machine.now()
        tier = s.plan().tier
        notes = []
        if s.brain_choice == "small":
            notes.append("L'IA grande era lenta su questo PC: uso quella leggera.")
        if s.voice_choice == "small":
            notes.append("La voce precisa era lenta su questo PC: uso quella veloce.")
        return {"profile": s.profile, "tier": tier, "machine": pc.describe() + (", a batteria" if pc.on_battery else ""),
                "options": [{"key": k, "label": label} for k, label in machine.PROFILES.items()],
                "hint": (f"Scelto per il tuo PC: {machine.PROFILES[tier]}. " if s.profile == "auto" else "")
                + machine.PROFILE_HINTS[tier], "notes": notes,
                "brain": f"{s.model['name']} ({s.model.get('size', '')})", "voice": f"{s.voice_model['name']} ({s.voice_model.get('size', '')})"}

    def set_profile(self, profile: str) -> dict:
        if profile not in machine.PROFILES:
            raise ValueError("Profilo sconosciuto.")
        s = self.settings
        s.profile, s.brain_choice, s.voice_choice = profile, "", ""  # a choice of yours: measure again
        s.apply_profile()
        s.save()
        self._reload_engines()
        return self.settings_view()

    def _reload_engines(self) -> None:
        """New models for the new profile: the old ones keep working until the new ones are on disk."""
        old_llm, old_voice = self.llm, self.whisper
        if old_llm.model["file"] != self.settings.model["file"] or old_llm.idle_shutdown != self.settings.plan().idle_seconds:
            self.llm = self._new_llm()
            threading.Thread(target=old_llm.stop, daemon=True).start()
        busy = self.live or self.dictation.active or self.recorder.active
        if old_voice.model["file"] != self.settings.voice_model["file"] and not busy:
            self.whisper = self._new_whisper()
            threading.Thread(target=old_voice.stop, daemon=True).start()
        self.start_brain_upgrade()
        self.start_voice_upgrade()

    def start_natural_voice(self) -> None:
        """Who has «leggi le risposte» on gets the natural voice, downloaded once in the background."""
        if self.settings.speak_replies and not self.speaker.natural.ready():
            self.speaker.natural.start_download()

    def start_brain_upgrade(self) -> None:
        """On a capable PC the bigger AI downloads in the background; the small one answers meanwhile."""
        if not self.llm.upgrade_pending() or self.llm.download.state["active"]:
            return
        large = self.llm.model["file"] == LLM_MODELS["large"]["file"]
        if shutil.disk_usage(data_dir()).free < (5 if large else 2) * 1024**3:
            return
        self.llm.download.start()
        size = self.llm.model.get("size", "")
        if large:
            text = (f"Il tuo PC ha memoria per un'IA più intelligente: la scarico (circa {size}). Capisce e scrive meglio "
                    "l'italiano e corregge anche i concetti difficili. Intanto uso quella di prima, poi passo da sola alla nuova.")
        else:
            text = f"Passo all'IA leggera (circa {size}): risponde più in fretta su questo PC. Intanto uso quella di prima."
        self.news.add("memory", text, key="brain_upgrade")

    def _brain_too_slow(self) -> None:
        """Measured, not guessed: if the big AI answers too slowly here, Mingo moves to the small one."""
        if self.settings.brain_choice == "small":
            return
        log.info("big AI too slow here (%s tokens/s): switching to the small one", list(self.llm.speeds))
        self.settings.brain_choice = "small"
        self.settings.apply_profile()
        self.settings.save()
        old = self.llm
        self.llm = self._new_llm()
        threading.Thread(target=old.stop, daemon=True).start()
        self.start_brain_upgrade()
        self.news.add("memory", "L'IA grande era lenta su questo PC: da ora uso quella leggera, risponde prima.",
                      key="brain_upgrade")

    def google_status(self) -> dict:
        g = self.google
        status = {"configured": g.configured, "connected": g.connected, "connecting": g.flow["active"],
                  "error": g.flow["error"], "email": "", "device": self.bridge.device}
        if g.connected:
            status["email"] = self.drive.cached_email()
        return status

    def set_setting(self, key: str, value: bool) -> dict:
        s = self.settings
        if key in s.jobs or key in dict(SETTING_LABELS):
            s.jobs[key] = bool(value)
            if key == "download_guard":
                self.set_download_guard(bool(value))
            elif key == "clickfix_guard":
                self.set_clickfix_guard(bool(value))
        elif key == "autostart":
            winsys.set_autostart(bool(value))
        elif key == "ai_correction":
            s.ai_correction = bool(value)
        elif key == "island_autohide":
            s.island_autohide = bool(value)
        elif key == "speak_replies":
            s.speak_replies = bool(value)
            if not value:
                self.speaker.stop()
            elif not self.speaker.natural.ready() and self.speaker.natural.start_download():
                self.news.add("mic", f"Scarico una voce italiana più naturale (circa {speech.PIPER_VOICE['size']}): "
                                     "intanto leggo con la voce di Windows.", key="natural_voice")
        else:
            raise ValueError("Impostazione sconosciuta.")
        s.save()
        return self.settings_view()

    # ---- quick bar home & voice ------------------------------------------------

    def home(self) -> dict:
        news = self.news.recent()
        in_news = {b["args"].get("id") for n in news for b in n.get("buttons", []) if b.get("action") == "undo"}
        return {
            "tasks": QUICK_TASKS + ([{"icon": "cloud", "label": "Carica su Drive", "hint": "nella cartella Mingo del tuo Drive", "text": "carica su drive "}] if self.google.connected else []),
            "news": news,
            "actions": [a for a in self.log.recent(4) if not a["undone"] and a["id"] not in in_news][:3],
            "llm": self.llm.status(),
            "voice": self.whisper.status(),
            "dictation": self.dictation.active,
            "live": self.live_status(),
            "live_fix": self.live_fix_status(),
        }

    def start_voice_upgrade(self) -> None:
        """Downloads the voice model chosen for this PC in the background; the one on disk keeps working meanwhile."""
        if not self.whisper.upgrade_pending() or self.whisper.download.state["active"]:
            return
        if shutil.disk_usage(data_dir()).free < 2 * 1024**3:
            return
        self.whisper.download.start()
        self._voice_upgrading = True
        size = self.whisper.model.get("size", "")
        if self.settings.voice_choice == "small":
            text = (f"Su questo PC la voce precisa era lenta: scarico quella veloce (circa {size}). "
                    "Intanto continuo con quella di prima.")
        else:
            text = (f"Sto scaricando una voce più precisa (circa {size}). "
                    "Intanto uso quella di prima: quando ha finito passo da sola alla nuova.")
        self.news.add("mic", text, key="voice_upgrade")

    def _check_voice_speed(self) -> None:
        """Measured, not guessed: if the precise voice is too slow on this PC, Mingo moves to the light one."""
        small = VOICE_MODELS["small"]
        if self.whisper.model["file"] == small["file"] or not self.whisper.too_slow():
            return
        log.info("precise voice too slow here (%s s per phrase): switching to the light one", list(self.whisper.recent))
        self.whisper.stop()
        self.settings.voice_model, self.settings.voice_choice = dict(small), "small"
        self.settings.save()
        self.whisper = Whisper(self.settings.voice_model)
        self.start_voice_upgrade()

    def listen(self, quick: bool = False) -> dict:
        """One phrase from the microphone, as text. quick: from the island: it listens until you press the
        microphone again (pauses to think never cut you), and the recogniser answers faster."""
        if self.live:
            return {"error": "Il microfono sta trascrivendo la lezione: scrivimi pure la domanda, oppure ferma la trascrizione."}
        if self.dictation.active:
            return {"error": "Sto scrivendo sotto dettatura: premi Ctrl+Alt+D (o di' «fine dettatura») per fermarla."}
        status = self.whisper.status()
        if status["state"] in ("missing", "download"):
            self.whisper.download.start()
            return {"error": voice_message("missing", self.whisper.model.get("size", "")), "downloading": True, "progress": "voice"}
        self.start_voice_upgrade()
        if self._voice_upgrading and not self.whisper.upgrade_pending():
            self._voice_upgrading = False
            self.news.add("mic", "Fatto: ora uso la voce veloce, ti rispondo prima." if self.settings.voice_choice == "small"
                          else "Fatto: ora uso la voce nuova, capisco meglio quello che dici.", key="voice_upgrade")
        try:
            wav = self.recorder.record(**ISLAND_LISTEN) if quick else self.recorder.record()
            if self.voice_state == "listening":
                self.voice_state = "thinking"  # the island says «Ci penso…» while the words are understood
            if not wav:
                return {"error": "Non ho sentito niente. Riprova parlando vicino al microfono."}
            text = self.whisper.transcribe(wav, fast=quick)
        except EngineUnavailable as exc:
            return {"error": voice_message(str(exc))}
        except OSError as exc:
            return {"error": f"Non sono riuscito a capire l'audio: {exc}"}
        self._check_voice_speed()
        if not text:
            return {"error": "Non ho capito bene. Puoi ripetere?"}
        return {"text": text}

    def _plan(self, kind: str, **data) -> str:
        now = time.time()
        self.plans = {k: v for k, v in self.plans.items() if now - v["ts"] < 3600}
        pid = uuid.uuid4().hex[:12]
        self.plans[pid] = {"kind": kind, "ts": now, **data}
        return pid

    def _take_plan(self, pid: str, kind: str) -> dict:
        plan = self.plans.pop(pid, None)
        if not plan or plan["kind"] != kind:
            raise ValueError("Questa proposta è scaduta. Chiedimelo di nuovo e la rifaccio.")
        return plan

    def _resolve_folder(self, label: str | None) -> Path:
        folders = user_folders()
        if label and label in folders:
            return folders[label]
        if label:
            p = Path(os.path.expandvars(os.path.expanduser(label)))
            if p.is_absolute():
                return p
        return folders["Download"]

    # ---- chat entry point -------------------------------------------------

    def handle(self, text: str) -> dict:
        try:
            if self.quiz and not router.route_study(text, router.normalize(text)):
                return self._quiz_answer(text)  # inside the try: a stopped AI must not lock the chat
            intent = router.route_followup(text, len(self.last_files)) if self.last_files else None
            intent = intent or router.route(text)
            if intent is None:
                intent = self._llm_route(text)
            if intent is None:
                return self._not_understood(text)
            handler = getattr(self, f"do_{intent.name}", None) or pacchetti.find(self, f"do_{intent.name}")
            if not handler:
                off = pacchetti.switched_off(self, f"do_{intent.name}")
                return reply(off, kind="warn") if off else self._not_understood(text)
            return handler(**intent.args) if intent.name != "chat" else self.do_chat(text)
        except EngineUnavailable as exc:
            return self._llm_missing(str(exc))
        except PermissionError as exc:
            return reply(str(exc), kind="warn")
        except Exception as exc:
            log.exception("handling %r failed", text[:80])
            return reply(f"Qualcosa è andato storto: {exc}", kind="error")

    def _llm_route(self, text: str) -> router.Intent | None:
        if self.llm.status()["state"] not in ("ready", "running"):
            return None
        try:
            raw = self.llm.chat(router.LLM_SYSTEM, router.clean(text), max_tokens=120, temperature=0,
                                schema=router.LLM_SCHEMA)  # typos in the command words put right first (measured)
            intent = router.intent_from_llm(json.loads(raw))
            if intent and intent.name in router.EVERYDAY_INTENTS:
                intent.args = {} if intent.name == "time" else {"text": text}  # dates, places and numbers: the whole sentence
            return intent
        except Exception:
            log.exception("AI could not classify %r", text[:80])
            return None

    def _not_understood(self, text: str) -> dict:
        state = self.llm.status()["state"]
        suggestions = {"type": "chips", "items": HELP_EXAMPLES[:6]}
        if state in ("missing", "download"):
            return reply(
                "Non ho capito bene. Per ora capisco i comandi più comuni; scaricando il mio cervello IA "
                "(una volta sola, poi funziona offline) capisco anche frasi più libere.",
                suggestions, self._llm_download_block(),
            )
        return reply("Non ho capito bene. Prova con una di queste:", suggestions)

    def _llm_download_block(self) -> dict:
        """A live progress bar while the AI model downloads, otherwise the button that starts it."""
        if self.llm.download.state["active"]:
            return {"type": "progress", "engine": "llm"}
        return {"type": "buttons", "buttons": [btn(f"Scarica il cervello IA (~{self.llm.model.get('size', '1 GB')})", "download_model", style="primary")]}

    def _llm_missing(self, reason: str) -> dict:
        blocks = [self._llm_download_block()] if reason == "missing" else []
        return reply(unavailable_message(reason), *blocks, kind="warn")

    # ---- intents ------------------------------------------------------------

    def do_greeting(self) -> dict:
        return reply("Ciao! Sono qui. Dimmi cosa ti serve, a voce o scrivendo.",
                     {"type": "chips", "items": HELP_EXAMPLES[:6]})

    def do_open_shown(self, n: int = 1, where: bool = False) -> dict:
        """«Aprilo», «apri il secondo», «fammi vedere dov'è»: a file of the last answer."""
        if not 1 <= n <= len(self.last_files):
            return reply(f"Ti ho mostrato {len(self.last_files)} file: quale apro?", kind="warn")
        path = self.last_files[n - 1]
        return self.act_open_location(path) if where else self.act_open_file(path)

    def do_type_here(self, text: str) -> dict:
        """«Scrivimi Chanel»: the word goes where you were writing (Word, the browser, a chat), not into Mingo."""
        word = text.strip().strip(" .!?«»\"'")
        if not word:
            return reply("Cosa scrivo?", kind="warn")
        if not IS_WINDOWS or not self.foreground.last:
            return reply(f"Si scrive così: «{word}». Clicca dove vuoi scriverlo e chiedimelo di nuovo.",
                         {"type": "buttons", "buttons": [btn("Copia", "copy_text", {"text": word})]})
        self.foreground.focus_last()
        if not winsys.type_text(word):
            return reply(f"Non sono riuscito a scrivere lì. Si scrive così: «{word}».", kind="warn")
        return reply(f"Scritto: «{word}».", kind="ok")

    def act_type_here(self, text: str) -> dict:
        return self.do_type_here(text)

    def act_copy_text(self, text: str) -> dict:
        ok = False
        if IS_WINDOWS:
            user32, kernel32 = clickfix._dlls()
            ok = clickfix.write_clipboard(user32, kernel32, text)
        return reply("Copiato: incollalo con Ctrl+V." if ok else f"«{text}»", kind="ok" if ok else "info")

    def do_spell(self, text: str) -> dict:
        """«Come si scrive Chanel?»: the word, its letters one by one, and a button to write it where you were."""
        word = text.strip().strip(" .!?«»\"'")
        letters = " - ".join(ch.upper() if ch.isalpha() else ("spazio" if ch == " " else ch) for ch in word)
        return reply(f"Si scrive «{word}»: {letters}.",
                     {"type": "buttons", "buttons": [btn("Scrivilo dove stavo scrivendo", "type_here", {"text": word},
                                                         style="primary")]})

    def _fill_info(self, content: str):
        """What Mingo puts where you asked it to ("la temperatura scrivicela tu"): (end of your sentence, whole one)."""
        now = datetime.now()

        def info(topic: str, sentence: str):
            if topic == "weather":
                city = compose.city_in(content) or self.settings.city
                if not city:
                    return None
                try:
                    t = round(self.weather.forecast(city)["current"]["temperature_2m"])
                except (everyday.WeatherError, KeyError, TypeError, ValueError):
                    return None
                return f"di {t} °C", f"A {city} ci sono {t} °C"
            if topic == "time":
                return f"le {now.hour}:{now.minute:02d}", f"Sono le {now.hour}:{now.minute:02d}"
            if topic == "date":
                day = everyday.say_date(now.date(), now.date()).replace("oggi, ", "")
                return f"{day} {now.year}", f"Oggi è {day} {now.year}"
            if self.llm.status()["state"] in ("ready", "running"):  # anything else: a short answer of the AI
                answer = self.llm.chat("Rispondi in poche parole, solo l'informazione chiesta, senza commenti. /no_think",
                                       sentence, max_tokens=60, temperature=0.2).strip()
                return (answer, answer) if answer else None
            return None
        return info

    def do_create_file(self, name: str, ext: str = ".txt", folder: str = "Desktop", content: str = "") -> dict:
        """«Crea un file sul desktop chiamato test e dentro scrivi …»: your words as dictated, what you asked Mingo
        to add filled in."""
        folder = folder if folder in user_folders() else "Desktop"
        place = user_folders()[folder]
        place.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r'[<>:"/\\|?*]', "", name).strip(" .") or "Nota di Mingo"
        path, n = place / f"{safe}{ext}", 2
        while path.exists():  # never over a file you already have
            path, n = place / f"{safe} ({n}){ext}", n + 1
        text, filled = compose.fill(content, self._fill_info(content)) if content else ("", [])
        path.write_text(text + ("\n" if text else ""), encoding="utf-8")
        added = f" Ho aggiunto io: {'; '.join(filled)}." if filled else ""
        preview = {"type": "list", "items": [{"title": text[:300] or "(vuoto)", "subtitle": str(path)}]}
        return reply(f"Ho creato «{path.name}» in {folder}.{added}", preview,
                     {"type": "buttons", "buttons": [btn("Apri", "open_file", {"path": str(path)}, style="primary"),
                                                     btn("Mostra", "open_location", {"path": str(path)})]}, kind="ok")

    def do_thanks(self) -> dict:
        return reply("Di niente! Se ti serve altro, sono qui.")

    def do_how_are_you(self) -> dict:
        return reply("Tutto bene, grazie! Il tuo PC è tranquillo e io sono pronto. Cosa facciamo?",
                     {"type": "chips", "items": HELP_EXAMPLES[:4]})

    def do_help(self) -> dict:
        return reply(
            "Ecco cosa so fare. Tutto resta sul tuo PC: niente abbonamenti, niente dati mandati in giro.",
            {"type": "list", "items": [{"title": t, "chip": t} for t in HELP_EXAMPLES]},
        )

    def do_undo_last(self) -> dict:
        for item in self.log.recent(10):
            if item["undoable"]:
                return self.act_undo(item["id"])
        return reply("Non c'è niente da annullare.")

    def do_find_file(self, query: str) -> dict:
        place = self.memory.find_place(query)
        priority = [place[1]] if place else []
        priority += [p for p in self.memory.places().values() if p not in priority]
        results = self.index.search(query, priority=priority)
        if not results:  # no name matches: what is written inside, from the index Windows already keeps
            inside = winsearch.search(query, self.roots())
            if inside:
                return reply(f"Nessun nome corrisponde, ma {len(inside)} file parlano di «{query}» al loro interno:",
                             self._file_list([self._file_row(p) for p in inside]))
        if not results and self.index.building:
            return reply("Sto ancora imparando dove sono i tuoi file (succede solo la prima volta). Riprova tra un minuto.")
        if not results:
            return reply(
                f"Non ho trovato file che corrispondono a «{query}». Prova con un'altra parola del nome, "
                "oppure dimmi dove lo tieni di solito: «ricorda che i contratti sono in …».", kind="warn")
        if self.voice_mode:  # said aloud: open where the best one is, and say it in a few words
            top = results[0]
            self._file_list(results)  # «aprilo», «la seconda» keep working
            self.act_open_location(top["path"])
            others = f" Ne ho trovati altri {len(results) - 1}: li vedi nella chat." if len(results) > 1 else ""
            return reply(f"Trovato «{top['name']}» in {_short_folder(top['folder'])}: ti ho aperto la cartella.{others}",
                         self._file_list(results), kind="ok")
        return reply(f"Ho trovato {len(results)} file:", self._file_list(results))

    @staticmethod
    def _file_row(p: Path) -> dict:
        st = p.stat()
        return {"path": str(p), "name": p.name, "folder": str(p.parent), "size": files.human_size(st.st_size),
                "modified": time.strftime("%d/%m/%Y", time.localtime(st.st_mtime))}

    def _file_list(self, results: list[dict]) -> dict:
        self.last_files = [r["path"] for r in results]  # "aprilo", "apri il secondo": what was just shown
        items = []
        for r in results:
            buttons = [btn("Mostra", "open_location", {"path": r["path"]})]
            if Path(r["path"]).suffix.lower() not in security.RISKY_EXT:
                buttons.insert(0, btn("Apri", "open_file", {"path": r["path"]}, style="primary"))
            if Path(r["path"]).suffix.lower() in docfix.SUPPORTED:
                buttons.append(btn("Correggi", "correct_file", {"path": r["path"]}))
            if self.google.connected:
                buttons.append(btn("Drive", "drive_upload", {"path": r["path"]}))
            items.append({"title": r["name"], "subtitle": f"{r['folder']} · {r['size']} · {r['modified']}", "buttons": buttons})
        return {"type": "list", "items": items}

    def do_where_is(self, query: str) -> dict:
        place = self.memory.find_place(query)
        if place:
            name, path = place
            return reply(f"Mi avevi detto che «{name}» sono qui: {path}",
                         {"type": "buttons", "buttons": [btn("Apri la cartella", "open_location", {"path": str(path)}, style="primary")]})
        return self.do_find_file(query)

    def do_remember_place(self, name: str, path: str) -> dict:
        folder = self._resolve_folder(path) if path in user_folders() else Path(os.path.expandvars(os.path.expanduser(path)))
        self.memory.remember_place(name, folder)
        note = "" if folder.exists() else " (attenzione: questa cartella ora non esiste)"
        self.index.build_async()
        return reply(f"Fatto! Mi ricorderò che «{name}» sono in {folder}{note}. Cercherò lì per primo.", kind="ok")

    def do_remember_fact(self, fact: str) -> dict:
        self.memory.remember_fact(fact)
        return reply(f"Me lo segno: «{fact}».", {"type": "buttons", "buttons": [btn("Apri la memoria", "open_vault")]}, kind="ok")

    def do_remember_link(self, name: str, url: str) -> dict:
        verdict = security.check_url(url)
        if verdict["level"] == "pericolo":
            return reply("Non salvo questo link: sembra un sito truffa.", self._url_block(verdict), kind="error")
        self.memory.remember_link(name, browser.normalize_url(url))
        return reply(f"Salvato il link «{name}».", kind="ok")

    RECALL_SYSTEM = ("Ti do una domanda e le cose che l'utente ti ha chiesto di ricordare, numerate. Quali righe "
                     "rispondono alla domanda, anche con parole diverse (ragioniere = commercialista)? Rispondi solo con "
                     "i numeri. Una riga va bene solo se risponde davvero a quella domanda (le chiavi non dicono dove hai "
                     "parcheggiato): se nessuna risponde, lista vuota. /no_think")
    RECALL_SCHEMA = {"type": "object", "properties": {"righe": {"type": "array", "items": {"type": "integer"}}},
                     "required": ["righe"]}

    def _recall_by_meaning(self, query: str) -> list[tuple[str, str]]:
        """The AI picks the remembered lines that answer, by meaning; the lines are shown as you wrote them."""
        facts = self.memory.facts()
        if not facts or self.llm.status()["state"] not in ("ready", "running"):
            return []
        numbered = "\n".join(f"{i}. {line}" for i, (_, line) in enumerate(facts, 1))
        try:
            raw = self.llm.chat(self.RECALL_SYSTEM, f"Domanda: {query}\n\nCose da ricordare:\n{numbered}",
                                max_tokens=60, temperature=0, schema=self.RECALL_SCHEMA)
            picked = [n for n in json.loads(raw).get("righe", []) if isinstance(n, int) and 1 <= n <= len(facts)]
        except Exception:
            log.exception("recall by meaning failed")
            return []
        return [facts[n - 1] for n in dict.fromkeys(picked)][:5]

    def do_recall(self, query: str) -> dict:
        hits = self.memory.recall(query) or self.memory.recall_loose(query) or self._recall_by_meaning(query)
        place = self.memory.find_place(query)
        if place:
            hits.insert(0, ("Luoghi", f"{place[0]}: {place[1]}"))
        link = self.memory.links().get(router.normalize(query))
        if link:
            hits.insert(0, ("Link", f"{query}: {link}"))
        if not hits:
            return reply(f"Non ho niente in memoria su «{query}».")
        return reply("Ecco cosa ricordo:", {"type": "list", "items": [{"title": t, "subtitle": f"da {src}"} for src, t in hits]})

    def do_duplicates(self, folder: str | None = None) -> dict:
        roots = [self._resolve_folder(folder)] if folder else self.roots()
        groups = files.find_duplicates(roots)
        if not groups:
            where = folder or "nelle tue cartelle"
            return reply(f"Nessun file doppio trovato {('in ' + where) if folder else where}.", kind="ok")
        to_move = [f["path"] for g in groups for f in g if not f["keep"]]
        wasted = sum(g[0]["bytes"] * (len(g) - 1) for g in groups)
        pid = self._plan("duplicates", paths=to_move)
        items = []
        for g in groups[:25]:
            keep = next(f for f in g if f["keep"])
            others = [f for f in g if not f["keep"]]
            items.append({
                "title": f"{keep['name']} · {keep['size']}",
                "subtitle": f"Tengo: {keep['folder']}\nCopie da togliere: " + "; ".join(o["folder"] for o in others)
                if others else "File molto grande, confrontato solo in parte: decidi tu quale tenere.",
            })
        return reply(
            f"Ho trovato {len(groups)} file con copie identiche: liberando le copie recuperi {files.human_size(wasted)}. "
            "Tengo l'originale (quello più vecchio e fuori da Download) e metto le copie da parte: "
            "puoi annullare in qualsiasi momento.",
            {"type": "list", "items": items},
            {"type": "buttons", "buttons": [btn(f"Togli {len(to_move)} copie", "dup_apply", {"plan": pid}, style="primary")]},
        )

    def do_organize(self, folder: str = "Download", folders: list[str] | None = None) -> dict:
        paths = [self._resolve_folder(f) for f in (folders or [folder])]
        paths = list(dict.fromkeys(paths))
        roots = self.roots()
        if not all(files.is_allowed(p, roots) for p in paths):
            return reply("Questa cartella non la tocco: posso ordinare solo le tue cartelle personali.", kind="warn")
        desktop = user_folders()["Desktop"]
        llm = self._llm_if_ready()
        deadline, ai_left = time.time() + 90, 25  # shared by all the folders
        plan = {"items": [], "left": [], "installers": 0}
        per_folder = []
        for path in paths:
            part = organize.plan_by_topic(path, memory=self.memory, llm=llm, ai_budget=ai_left,
                                          time_budget=max(5.0, deadline - time.time()), group_in_place=path == desktop)
            ai_left = max(0, ai_left - part["ai_calls"])
            for key in ("items", "left"):
                plan[key] += part[key]
            plan["installers"] += part["installers"]
            per_folder.append((path, len(part["items"])))
        where = _folder_names(paths)
        notes = []
        left, inst = len(plan["left"]), plan["installers"]
        if left:
            notes.append("1 file lo lascio dov'è perché non sono sicuro di cosa sia." if left == 1 else
                         f"{left} file li lascio dove sono perché non sono sicuro di cosa siano.")
        if inst:
            notes.append(("C'è 1 programma di installazione" if inst == 1 else f"Ci sono {inst} programmi di installazione")
                         + ": se vuoi li metto da parte con «Libera spazio».")
        if not plan["items"]:
            return reply(f"In {where} non c'è niente che saprei sistemare meglio. " + " ".join(notes), kind="ok")
        pid = self._plan("organize", folders=[str(p) for p in paths], items=plan["items"])
        rows = organize.summarize(plan)
        if len(paths) > 1:
            counts = ", ".join(f"{organize.friendly_path(p)} {n}" for p, n in per_folder if n)
            how = f"divisi per argomento ({counts})"
            if desktop in paths:
                how += ". Quelli del desktop li raggruppo in cartelle sul desktop stesso"
        elif paths[0] == desktop:
            how = "li raggruppo in cartelle sul desktop stesso, divisi per argomento"
        else:
            how = "divisi per argomento"
        return reply(
            f"Ecco come metterei in ordine {where}: {len(plan['items'])} file, {how}. "
            "Collegamenti e programmi restano dove sono. Non cancello niente e puoi annullare. " + " ".join(notes),
            {"type": "list", "items": [{
                "icon": "folder",
                "title": f"{r['label']} · {r['count']} file",
                "subtitle": f"→ {r['dest']}\n" + ", ".join(r["examples"]) + (" …" if r["count"] > 3 else "")
                            + (f"\n(riconosciuti con l'IA: {r['ai']})" if r["ai"] else ""),
            } for r in rows]},
            {"type": "buttons", "buttons": [btn("Metti in ordine", "organize_apply", {"plan": pid}, style="primary")]},
        )

    def _llm_if_ready(self):
        return self.llm if self.llm.status()["state"] in ("ready", "running") else None

    def do_space(self) -> dict:
        report = files.folder_report(self.roots())
        perf = system.performance_report()
        blocks = [{"type": "stats", "items": [
            {"label": "Spazio libero", "value": f"{perf['disk_free']} su {perf['disk_total']}",
             "level": "alta" if perf["disk_free_percent"] < 10 else "media" if perf["disk_free_percent"] < 20 else "ok"},
            {"label": "File temporanei", "value": perf["temp"], "level": "ok"},
        ] + [{"label": f["name"], "value": f["size"], "level": "ok"} for f in report["folders"][:4]]}]
        if report["old_installers"]:
            total = sum(f["bytes"] for f in report["old_installers"])
            pid = self._plan("quarantine", paths=[f["path"] for f in report["old_installers"]], reason="Vecchi file di installazione")
            blocks.append({"type": "list", "title": f"Programmi di installazione vecchi ({files.human_size(total)})",
                           "items": [{"title": f["name"], "subtitle": f"{f['folder']} · {f['size']}"} for f in report["old_installers"][:8]]})
            blocks.append({"type": "buttons", "buttons": [btn("Metti da parte i vecchi installer", "quarantine_apply", {"plan": pid}, style="primary")]})
        if report["big_files"]:
            blocks.append({"type": "list", "title": "I file più grandi",
                           "items": [{"title": f["name"], "subtitle": f"{f['folder']} · {f['size']}",
                                      "buttons": [btn("Mostra", "open_location", {"path": f["path"]})]} for f in report["big_files"]]})
        blocks.append({"type": "buttons", "buttons": [
            btn("Trova i file doppi", "chat", {"text": "trova i file doppi"}),
            btn("Apri Pulizia disco di Windows", "open_tool", {"tool": "cleanup"}),
        ]})
        return reply("Ecco dove se ne va lo spazio:", *blocks)

    def do_performance(self) -> dict:
        perf = system.performance_report()
        procs = system.heavy_processes()
        level = lambda v, hi, mid: "alta" if v >= hi else "media" if v >= mid else "ok"
        blocks = [
            {"type": "stats", "items": [
                {"label": "Memoria (RAM)", "value": f"{perf['ram_percent']}% usata", "level": level(perf["ram_percent"], 85, 70)},
                {"label": "Processore", "value": f"{perf['cpu_percent']}%", "level": level(perf["cpu_percent"], 85, 60)},
                {"label": "Disco libero", "value": perf["disk_free"], "level": "alta" if perf["disk_free_percent"] < 10 else "ok"},
                {"label": "Acceso da", "value": f"{perf['uptime_days']:.0f} giorni", "level": "media" if perf["uptime_days"] > 7 else "ok"},
            ]},
            {"type": "tips", "items": perf["tips"]},
            {"type": "list", "title": "Programmi che pesano di più adesso", "items": [
                {"title": p["label"] + (f" ({p['count']} finestre/processi)" if p["count"] > 1 else ""),
                 "subtitle": f"Memoria {p['ram']} · Processore {p['cpu']}%",
                 "buttons": [btn("Chiudi", "close_program", {"name": p["name"]}, style="danger",
                                 confirm=f"Chiudo {p['label']}? Se hai lavoro non salvato, salvalo prima.")]}
                for p in procs]},
        ]
        tools = [btn("Programmi all'avvio", "open_tool", {"tool": "startup"}), btn("Gestione attività", "open_tool", {"tool": "taskmgr"})]
        blocks.append({"type": "buttons", "buttons": tools})
        return reply("Ho dato un'occhiata al PC:", *blocks)

    def do_close_program(self, name: str) -> dict:
        """«Chiudi Spotify»: closed at once, as its X would (the program itself asks to save what is not saved)."""
        match = system.find_program(name)
        if not match:
            return reply(f"Non trovo nessun programma aperto che si chiama «{name}».", kind="warn")
        try:
            how = system.close_gracefully(match["name"])
        except PermissionError as exc:
            return reply(str(exc), kind="warn")
        label = match["label"]
        force = {"type": "buttons", "buttons": [btn(f"Chiudi {label} di forza", "close_program", {"name": match["name"]},
                                                    style="danger", confirm="Quello che non è salvato va perso. Procedo?")]}
        if how == "closed":
            return reply(f"Ho chiuso {label}.", kind="ok")
        if how == "asking":
            return reply(f"{label} ti sta chiedendo qualcosa prima di chiudersi (forse di salvare): rispondi lì.", force)
        return reply(f"{label} non si chiude da solo: lavora senza finestre.", force, kind="warn")

    def do_write(self, mode: str = "correggi", text: str = "") -> dict:
        if not text:
            return reply("Incolla qui il testo e scegli cosa fare. Per un documento intero scrivimi "
                         "«correggi il file» e il nome: lo correggo direttamente dentro il file.",
                         {"type": "editor", "mode": mode})
        return self.act_write(text, mode)

    def do_web_search(self, query: str) -> dict:
        engine = browser.engine_for(self.settings.search_engine)
        browser.open_in_browser(browser.search_url(query, engine))
        return reply(f"Ho cercato «{query}» su {browser.ENGINES[engine][0]}, nel tuo browser.", kind="ok")

    def do_open_site(self, url: str) -> dict:
        verdict = security.check_url(url)
        if verdict["level"] == "pericolo":
            return reply("Mi sono fermato: questo sito sembra una truffa.", self._url_block(verdict),
                         {"type": "buttons", "buttons": [btn("Aprilo lo stesso", "open_url", {"url": url, "force": True}, style="danger",
                                                             confirm="Sei sicuro? Non inserire password o dati della carta.")]}, kind="error")
        browser.open_in_browser(browser.normalize_url(url))
        extra = self._url_block(verdict) if verdict["level"] == "attenzione" else None
        return reply(f"Ho aperto {verdict['host']}.", extra, kind="ok" if not extra else "warn")

    def do_check_url(self, url: str) -> dict:
        verdict = security.check_url(url)
        buttons = [btn("Apri il sito", "open_url", {"url": url}, style="primary")] if verdict["level"] == "sicuro" else []
        return reply("Ecco cosa ne penso di questo indirizzo:", self._url_block(verdict),
                     {"type": "buttons", "buttons": buttons} if buttons else None)

    def _url_block(self, verdict: dict) -> dict:
        titles = {"sicuro": "Sembra a posto", "attenzione": "Attenzione", "pericolo": "Pericolo: probabile truffa"}
        return {"type": "verdict", "level": verdict["level"], "title": f"{titles[verdict['level']]} · {verdict['host']}",
                "reasons": verdict["reasons"]}

    def do_read_page(self, url: str) -> dict:
        verdict = security.check_url(url)
        if verdict["level"] == "pericolo":
            return reply("Non apro questa pagina: sembra una truffa.", self._url_block(verdict), kind="error")
        title, text = browser.fetch_text(browser.normalize_url(url))
        if len(text) < 200:
            return reply("Non riesco a leggere il contenuto di questa pagina (forse richiede di accedere o usa troppi effetti).", kind="warn")
        summary = self.llm.chat(writing.PROMPTS["riassumi"] + " /no_think", text[:9000], max_tokens=500)
        return reply(f"**{title or verdict['host']}** in breve:\n\n{summary}",
                     {"type": "buttons", "buttons": [btn("Apri la pagina", "open_url", {"url": url}),
                                                     btn("Salva il riassunto", "save_note", {"title": title or verdict["host"], "text": summary + f"\n\nFonte: {url}"})]})

    def do_check_downloads(self) -> dict:
        folder = user_folders()["Download"]
        if not folder.exists():
            return reply("Non trovo la cartella Download.", kind="warn")
        recent = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)[:40]
        results = [security.check_file(p) for p in recent]
        flagged = [r for r in results if r["level"] != "sicuro"]
        if not flagged:
            return reply(f"Ho controllato gli ultimi {len(results)} file scaricati: nessun segnale di pericolo.", kind="ok")
        verb = "merita" if len(flagged) == 1 else "meritano"
        return reply(f"Su {len(results)} file scaricati, {len(flagged)} {verb} attenzione:",
                     *[self._file_verdict(r) for r in flagged[:10]], kind="warn")

    # ---- Mingo as an IT helper (mingo/tools/fixit.py) -----------------------------------------------------

    def _settings_btn(self, label: str, page: str) -> dict:
        return btn(label, "fix_settings", {"page": page})

    def do_fix_pc(self, problem: str) -> dict:
        """«Non mi va internet», «le cuffie non si sentono»: Mingo looks, fixes what is safe to fix, and says the
        rest in a few plain steps, with the right Windows page one click away."""
        handler = getattr(self, f"_fix_{problem}", None)
        if handler is None and problem in pcguide.IDS:
            return self._from_guide(problem)
        if handler is None:
            return reply("Non conosco ancora questo problema: dimmi meglio cosa succede.", kind="warn")
        if not fixit.IS_WINDOWS:
            return reply("Posso controllarlo solo su Windows.", kind="warn")
        try:
            return handler()
        except Exception:
            log.exception("IT check %s", problem)
            return reply("Non sono riuscito a controllare: ti apro le impostazioni giuste.", kind="warn")

    def _from_guide(self, problem: str) -> dict:
        """A problem of the team's list: the answer in plain steps, and the button that does it where Mingo can."""
        answer, extra = pcguide.guide(problem)
        buttons = []
        if extra and "do" in extra:
            label, action, confirm, args = extra["do"]
            buttons.append(btn(label, action, args, style="primary", confirm=confirm))
        elif extra and "settings" in extra:
            buttons.append(self._settings_btn("Apri le impostazioni", extra["settings"]))
        return reply(answer, {"type": "buttons", "buttons": buttons} if buttons else None, kind="info")

    def act_fix_offscreen(self) -> dict:
        moved = fixit.windows_off_screen()
        if moved:
            return reply(f"Fatto: ho riportato {'una finestra' if moved == 1 else f'{moved} finestre'} nello schermo.", kind="ok")
        return reply("Non trovo finestre fuori dallo schermo. Se una non si vede, cliccala nella barra in basso e premi "
                     "Alt+Spazio, poi M, e muovila con le frecce.", kind="info")

    def act_restart_explorer(self) -> dict:
        if fixit.restart_explorer():
            return reply("Ho riavviato Esplora risorse: barra delle applicazioni, Start e desktop ripartono tra un attimo.",
                         kind="ok")
        return reply("Questo lo posso fare solo su Windows.", kind="warn")

    def act_show_desktop_icons(self) -> dict:
        if fixit.show_desktop_icons():
            return reply("Fatto: le icone del desktop sono di nuovo visibili.", kind="ok")
        return reply("Non ci sono riuscito: tasto destro sul desktop › Visualizza › «Mostra icone del desktop».", kind="warn")

    def act_fix_balance(self) -> dict:
        done = fixit.center_balance()
        if done:
            return reply("Fatto: destra e sinistra sono di nuovo allo stesso volume.", kind="ok")
        if done is None:
            return reply("Non trovo l'uscita audio. Se sono cuffie con il filo, staccale e riattaccale bene.", kind="warn")
        return reply("Non sono riuscito a cambiarlo: Impostazioni › Audio › il tuo dispositivo › Bilanciamento.",
                     {"type": "buttons", "buttons": [self._settings_btn("Impostazioni audio", "sound")]}, kind="warn")

    @staticmethod
    def _checks(rows: list[tuple[bool | None, str]]) -> dict:
        mark = {True: "✓", False: "✗", None: "•"}
        return {"type": "list", "items": [{"title": f"{mark[ok]} {text}"} for ok, text in rows]}

    def _fix_internet(self) -> dict:
        """From the most basic to the least: is the Wi-Fi on, is the card on, is the PC on a network, is the cable
        in, does the router answer, and only then the line, the names of the sites (DNS) and the provider."""
        rows: list[tuple[bool | None, str]] = []
        wifi_btns = {"type": "buttons", "buttons": [self._settings_btn("Scegli la rete Wi-Fi", "wifi"),
                                                    self._settings_btn("Modalità aereo", "airplane")]}
        if not fixit.gateways():
            got = self._join_a_network(rows)
            if isinstance(got, dict):
                return got
        gw = fixit.gateways()
        if not gw:
            return reply("Il PC non riesce a collegarsi a nessuna rete. Scegli la tua rete Wi-Fi qui sotto; se usi il cavo, "
                         "staccalo e riattaccalo bene.", self._checks(rows), wifi_btns, kind="warn")
        wifi = fixit.wifi_details()
        if wifi.get("connected"):
            sig = wifi.get("signal")
            rows.append((sig is None or sig >= 40, f"Collegato al Wi-Fi «{wifi['ssid']}»" + (f", segnale {sig}%" if sig is not None else "")))
        else:
            rows.append((True, "Collegato alla rete"))
        weak = wifi.get("signal") is not None and wifi["signal"] < 40
        if fixit.internet_works():
            rows.append((True, "Internet risponde"))
            fixed = [t for ok, t in rows if ok and t.startswith(("Ho ", "Mi sono"))]
            head = ("Risolto: " + "; ".join(t[0].lower() + t[1:] for t in fixed) + ". Ora internet va."
                    if fixed else "Internet funziona.")
            tip = (" Il segnale è debole: avvicinati al router o metti il PC più in alto." if weak else
                   "" if fixed else " Se un sito non si apre, il problema è di quel sito o del programma: prova a riavviare il browser.")
            return reply(head + tip, self._checks(rows), kind="warn" if weak else "ok")
        router_ok = fixit.ping(gw[0])
        rows.append((router_ok, "Il router risponde" if router_ok else "Il router non risponde"))
        if not router_ok and weak:
            return reply("Il PC è collegato al Wi-Fi ma il segnale è troppo debole e il router non risponde. Avvicinati al "
                         "router; se sei vicino, spegnilo per 30 secondi e riaccendilo.", self._checks(rows), wifi_btns, kind="warn")
        if fixit.can_reach() and not fixit.names_work():
            fixit.flush_dns()
            rows.append((True, "Ho svuotato la memoria dei nomi dei siti (DNS)"))
            if fixit.internet_works():
                return reply("Risolto: il PC non trovava gli indirizzi dei siti. Ho svuotato la memoria dei nomi (DNS) "
                             "e ora internet va.", self._checks(rows), kind="ok")
            return reply("Il PC raggiunge internet ma non trova gli indirizzi dei siti (DNS). Riavvia il router; se non "
                         "basta, lo strumento di Windows qui sotto lo ripara.", self._checks(rows),
                         {"type": "buttons", "buttons": [self._settings_btn("Risoluzione problemi di rete", "network")]},
                         kind="warn")
        rows.append((False, "Internet non risponde"))
        return reply("Il PC è collegato al router, ma il router non va su internet. Spegni il modem/router, aspetta 30 "
                     "secondi e riaccendilo; se ancora niente, il problema è della linea: chiama il tuo gestore.",
                     self._checks(rows),
                     {"type": "buttons", "buttons": [self._settings_btn("Risoluzione problemi di rete", "network")]}, kind="warn")

    def _join_a_network(self, rows: list) -> dict | None:
        """The PC is on no network: switch on what is off and join a network it knows. A reply when it cannot."""
        wifi_btns = {"type": "buttons", "buttons": [self._settings_btn("Scegli la rete Wi-Fi", "wifi"),
                                                    self._settings_btn("Modalità aereo", "airplane")]}
        cards = fixit.adapters()
        for card in cards:
            if card["status"] == "Disabled" and (card["wifi"] or card["wired"]):
                what = "del Wi-Fi" if card["wifi"] else "di rete"
                if fixit.enable_adapter(card["name"]):
                    rows.append((True, f"Ho riattivato la scheda {what} (era disattivata)"))
                else:
                    rows.append((False, f"La scheda {what} è disattivata"))
                    return reply(f"La scheda {what} di questo PC è disattivata e non sono riuscito a riaccenderla (serve il "
                                 "permesso di amministratore). Aprila qui sotto e premi «Attiva».", self._checks(rows),
                                 {"type": "buttons", "buttons": [self._settings_btn("Schede di rete", "adapters")]}, kind="warn")
        wifi = fixit.wifi_details()
        airplane = fixit.airplane_mode()
        if airplane:
            rows.append((False, "La modalità aereo è attiva"))
        if wifi.get("present") and not wifi.get("radio_on"):
            if wifi.get("hardware_off"):
                rows.append((False, "Il Wi-Fi è spento dal tasto del PC"))
                return reply("Il Wi-Fi è spento dal tasto del portatile: premi il tasto con l'antenna (spesso Fn + F2, F5 o "
                             "F12) o l'interruttore sul lato, poi riprova.", self._checks(rows), wifi_btns, kind="warn")
            if fixit.turn_wifi_on():
                rows.append((True, "Ho riacceso il Wi-Fi (era spento)"))
                fixit.wait_for_network(15)
            else:
                rows.append((False, "Il Wi-Fi è spento"))
                return reply("Il Wi-Fi è spento e Windows non mi lascia riaccenderlo. Premi l'icona del Wi-Fi in basso a "
                             "destra (vicino all'orologio) e accendilo" + (", poi togli la modalità aereo." if airplane else "."),
                             self._checks(rows), wifi_btns, kind="warn")
        elif airplane and not wifi.get("present"):
            return reply("La modalità aereo è attiva: per questo il PC non va su internet. Toglila qui sotto.",
                         self._checks(rows), wifi_btns, kind="warn")
        if fixit.gateways():
            return None
        wifi = fixit.wifi_details()
        if wifi.get("present") and wifi.get("radio_on") and not wifi.get("connected"):
            known = fixit.known_networks_in_range()
            for name in known[:2]:
                if fixit.connect_wifi(name) and fixit.wait_for_network(15):
                    rows.append((True, f"Mi sono ricollegato al Wi-Fi «{name}»"))
                    return None
            rows.append((False, "Il Wi-Fi è acceso ma non è collegato a nessuna rete"))
            if known:
                return reply(f"Ho provato a collegarmi a «{known[0]}» ma non risponde. Spegni il router per 30 secondi e "
                             "riaccendilo, poi scegli la rete qui sotto.", self._checks(rows), wifi_btns, kind="warn")
            return reply("Il Wi-Fi è acceso ma non vedo nessuna rete che il PC conosce. Scegli la tua rete qui sotto e "
                         "scrivi la password (è sotto il router). Se la tua rete non c'è, il router è spento.",
                         self._checks(rows), wifi_btns, kind="warn")
        plugged = fixit.cable_plugged(cards or None)
        if plugged is False and not wifi.get("present"):
            rows.append((False, "Il cavo di rete è scollegato"))
            return reply("Il cavo di rete non è collegato: controlla che sia ben inserito nel PC e nel router (deve fare "
                         "«clic») e che le lucine vicino alla presa siano accese.", self._checks(rows), kind="warn")
        if fixit.network_state()["apipa"]:
            fixit.renew_address()
            if fixit.wait_for_network(8):
                rows.append((True, "Ho chiesto un nuovo indirizzo al router"))
                return None
            rows.append((False, "Il router non dà un indirizzo al PC"))
            return reply("Il PC è collegato, ma il router non gli dà un indirizzo. Spegni il router (o il modem) per "
                         "30 secondi e riaccendilo: quasi sempre basta.", self._checks(rows),
                         {"type": "buttons", "buttons": [self._settings_btn("Risoluzione problemi di rete", "network")]},
                         kind="warn")
        return None

    def _fix_audio(self) -> dict:
        audio = fixit.Audio()
        try:
            outs = audio.devices(fixit.RENDER)
            current = audio.default(fixit.RENDER)
            done, rows = [], []
            if not outs:
                return reply("Windows non vede nessuna uscita audio. Se le cuffie sono Bluetooth, accendile e accoppiale; "
                             "se hanno il filo, staccale e riattaccale bene (prova anche l'altra presa).",
                             {"type": "buttons", "buttons": [self._settings_btn("Bluetooth", "bluetooth"),
                                                             self._settings_btn("Impostazioni audio", "sound")]}, kind="warn")
            phones = [d for d in outs if fixit.HEADPHONE_WORDS.search(d["name"])]
            if phones and current and not any(p["id"] == current["id"] for p in phones):
                if audio.set_default(phones[0]["id"]):
                    done.append(f"il suono andava su «{current['name']}»: l'ho spostato su «{phones[0]['name']}»")
                    current = audio.default(fixit.RENDER)
            level = audio.level(fixit.RENDER)
            if level:
                muted, vol = level
                if muted:
                    audio.set_level(fixit.RENDER, muted=False)
                    done.append("l'audio era muto: l'ho riattivato")
                if vol < 0.15:
                    audio.set_level(fixit.RENDER, volume=0.5)
                    done.append(f"il volume era al {round(vol * 100)}%: l'ho portato al 50%")
            rows.append((True, f"Il suono esce da: {current['name'] if current else '?'}"))
            rows += [(None, f"Disponibile: {d['name']}") for d in outs if not current or d["id"] != current["id"]]
        finally:
            audio.close()
        buttons = {"type": "buttons", "buttons": [self._settings_btn("Scegli l'uscita audio", "sound")]}
        if done:
            return reply("Fatto: " + "; ".join(done) + ". Prova adesso.", self._checks(rows), buttons, kind="ok")
        if not phones:
            return reply("Le cuffie non risultano collegate: Windows vede solo " +
                         ", ".join(f"«{d['name']}»" for d in outs) + ". Se sono Bluetooth accoppiale; se hanno il filo, "
                         "staccale e riattaccale fino in fondo.", self._checks(rows),
                         {"type": "buttons", "buttons": [self._settings_btn("Bluetooth", "bluetooth"),
                                                         self._settings_btn("Impostazioni audio", "sound")]}, kind="warn")
        return reply("L'audio è acceso, non è muto e va sull'uscita giusta. Se ancora non senti, controlla il volume "
                     "del programma (YouTube, Spotify…) e prova a riavviarlo.", self._checks(rows), buttons)

    def _fix_mic(self) -> dict:
        rows, done = [], []
        if fixit.privacy_blocked("microphone"):
            return reply("Windows ha bloccato il microfono per le app (privacy). Attiva «Accesso al microfono» nella "
                         "pagina che ti apro.", {"type": "buttons", "buttons": [self._settings_btn("Permessi microfono", "mic_privacy")]},
                         kind="warn")
        audio = fixit.Audio()
        try:
            mics = audio.devices(fixit.CAPTURE)
            current = audio.default(fixit.CAPTURE)
            if not mics:
                return reply("Windows non vede nessun microfono: ricollega le cuffie (o il microfono) e riprova.",
                             {"type": "buttons", "buttons": [self._settings_btn("Impostazioni audio", "sound")]}, kind="warn")
            level = audio.level(fixit.CAPTURE)
            if level:
                muted, vol = level
                if muted:
                    audio.set_level(fixit.CAPTURE, muted=False)
                    done.append("il microfono era disattivato: l'ho riattivato")
                if vol < 0.3:
                    audio.set_level(fixit.CAPTURE, volume=0.8)
                    done.append(f"era al {round(vol * 100)}%: l'ho alzato all'80%")
            rows.append((True, f"Microfono in uso: {current['name'] if current else '?'}"))
        finally:
            audio.close()
        tip = " Nel programma della chiamata (Teams, Zoom, Meet…) controlla anche di non essere in muto e di aver scelto questo microfono."
        if done:
            return reply("Fatto: " + "; ".join(done) + "." + tip, self._checks(rows), kind="ok")
        return reply("Il microfono è acceso e permesso." + tip, self._checks(rows),
                     {"type": "buttons", "buttons": [self._settings_btn("Impostazioni audio", "sound")]})

    def _fix_webcam(self) -> dict:
        if fixit.privacy_blocked("webcam"):
            return reply("Windows ha bloccato la fotocamera per le app (privacy). Attiva «Accesso alla fotocamera» nella "
                         "pagina che ti apro.", {"type": "buttons", "buttons": [self._settings_btn("Permessi fotocamera", "cam_privacy")]},
                         kind="warn")
        return reply("La fotocamera è permessa. Controlla: 1) che nessun altro programma la stia usando (chiudilo); "
                     "2) se il portatile ha una tendina o un tasto con la fotocamera barrata; 3) nel programma della chiamata, "
                     "di aver scelto la fotocamera giusta.",
                     {"type": "buttons", "buttons": [self._settings_btn("Permessi fotocamera", "cam_privacy")]})

    def _fix_display_rotated(self) -> dict:
        turned = [s for s in fixit.screens() if s["angle"]]
        if not turned:
            return reply("Lo schermo risulta già dritto. Se lo vedi storto, prova Ctrl+Alt+Freccia su.",
                         {"type": "buttons", "buttons": [self._settings_btn("Impostazioni schermo", "display")]})
        fixed = [s for s in turned if fixit.straighten(s["device"])]
        if fixed:
            return reply("Fatto: ho raddrizzato lo schermo." + ("" if len(fixed) == len(turned) else
                         " Uno schermo non si è lasciato girare: usa Ctrl+Alt+Freccia su."), kind="ok")
        return reply("Non sono riuscito a girarlo: premi Ctrl+Alt+Freccia su, oppure scegli «Orizzontale» nella pagina "
                     "che ti apro.", {"type": "buttons", "buttons": [self._settings_btn("Impostazioni schermo", "display")]},
                     kind="warn")

    def _fix_display_resolution(self) -> dict:
        rows, buttons = [], []
        for s in fixit.screens():
            best = s["best"]
            ok = (s["width"], s["height"]) == best or (s["height"], s["width"]) == best
            rows.append((ok, f"{s['name']}: {s['width']}×{s['height']}" + ("" if ok else f" (consigliata {best[0]}×{best[1]})")))
            if not ok:
                buttons.append(btn(f"Rimetti {best[0]}×{best[1]}", "fix_resolution", {"device": s["device"]}, style="primary"))
        buttons.append(self._settings_btn("Ridimensiona testo e icone", "display"))
        if len(buttons) > 1:
            return reply("Lo schermo non è alla sua risoluzione: per questo è sgranato o sproporzionato. Rimetto quella "
                         "giusta?", self._checks(rows), {"type": "buttons", "buttons": buttons}, kind="warn")
        return reply("La risoluzione è già quella giusta. Se testo e icone sono troppo grandi o piccoli, cambia "
                     "«Ridimensionamento» (di solito 100%, 125% o 150%) nella pagina che ti apro.", self._checks(rows),
                     {"type": "buttons", "buttons": buttons})

    def _fix_second_monitor(self) -> dict:
        before = fixit.monitor_count()
        fixit.extend_screens()
        time.sleep(3)
        after = fixit.monitor_count()
        if after > 1:
            return reply(f"Fatto: ora uso {after} schermi, estesi uno accanto all'altro. Per duplicare l'immagine "
                         "premi Win+P e scegli «Duplica».", kind="ok")
        return reply("Windows non vede il secondo schermo. Controlla che sia acceso e sull'ingresso giusto (HDMI 1, "
                     "HDMI 2…), stacca e riattacca il cavo, poi premi Win+P e scegli «Estendi».",
                     {"type": "buttons", "buttons": [self._settings_btn("Impostazioni schermo", "display")]},
                     kind="warn" if before <= 1 else "info")

    def _fix_brightness(self) -> dict:
        return reply("Per la luminosità: sul portatile usa i tasti col sole (spesso con Fn), oppure il cursore nella "
                     "pagina che ti apro; un monitor esterno ha i suoi pulsanti. Se lo schermo è giallo la sera è la "
                     "«Luce notturna»: la puoi spegnere.",
                     {"type": "buttons", "buttons": [btn("Luminosità 80%", "fix_brightness", {"percent": 80}, style="primary"),
                                                     btn("Luminosità 40%", "fix_brightness", {"percent": 40}),
                                                     self._settings_btn("Luce notturna", "night_light")]})

    def _fix_bluetooth(self) -> dict:
        running = fixit.service_running("bthserv")
        if running is False:
            return reply("Il servizio Bluetooth di Windows è fermo: riavvia il PC (o accendilo da Servizi). Poi accendi il "
                         "Bluetooth nella pagina che ti apro.",
                         {"type": "buttons", "buttons": [self._settings_btn("Bluetooth", "bluetooth")]}, kind="warn")
        return reply("Per collegare un dispositivo Bluetooth: 1) mettilo in modalità accoppiamento (di solito tieni "
                     "premuto il tasto finché la luce lampeggia); 2) nella pagina che ti apro scegli «Aggiungi "
                     "dispositivo»; 3) se era già collegato e non va, «Rimuovi» e ricollegalo.",
                     {"type": "buttons", "buttons": [self._settings_btn("Apri Bluetooth", "bluetooth")]})

    def _fix_printer(self) -> dict:
        if fixit.service_running("spooler") is False:
            return reply("Il servizio di stampa di Windows è fermo: riavvia il PC e riprova.", kind="warn")
        found = fixit.printers()
        if not found:
            return reply("Il PC non ha nessuna stampante installata. Accendila, collegala (cavo o stessa rete Wi-Fi) "
                         "e aggiungila nella pagina che ti apro.",
                         {"type": "buttons", "buttons": [self._settings_btn("Stampanti", "printers")]}, kind="warn")
        rows, buttons = [], []
        for p in found:
            stuck = p.get("errors") or 0
            state = "offline" if p.get("offline") else (f"{p.get('jobs')} in coda" if p.get("jobs") else "pronta")
            rows.append((not p.get("offline") and not stuck, f"{p['name']}{' (predefinita)' if p.get('default') else ''}: {state}"))
            if p.get("jobs"):
                buttons.append(btn(f"Svuota la coda di {p['name']}", "fix_print_queue", {"name": p["name"]}, style="primary"))
        buttons.append(self._settings_btn("Stampanti", "printers"))
        if any(p.get("offline") for p in found):
            text = "La stampante risulta offline: accendila e controlla che sia sulla stessa rete Wi-Fi del PC (o il cavo)."
        elif buttons[:-1]:
            text = "Ci sono stampe bloccate in coda: svuotala e riprova a stampare."
        else:
            text = "La stampante risulta pronta. Controlla carta e inchiostro, e che nel programma sia scelta lei."
        return reply(text, self._checks(rows), {"type": "buttons", "buttons": buttons}, kind="warn" if rows and not all(r[0] for r in rows) else "info")

    def _fix_keyboard(self) -> dict:
        return reply("Se la tastiera scrive lettere o simboli sbagliati, quasi sempre è cambiata la lingua: premi "
                     "Win+Spazio (o Alt+Shift) e scegli «Italiano». Se escono numeri al posto delle lettere, premi "
                     "Bloc Num (o Fn+Bloc Num). La chiocciola sulla tastiera italiana è AltGr+ò.",
                     {"type": "buttons", "buttons": [self._settings_btn("Lingua e tastiera", "language")]})

    def _fix_mouse(self) -> dict:
        return reply("Se il touchpad non va, spesso è stato spento: premi il tasto con il touchpad (o Fn+F-qualcosa) "
                     "oppure accendilo nella pagina che ti apro. Per un mouse senza fili: cambia la pila e riattacca "
                     "la chiavetta USB.",
                     {"type": "buttons", "buttons": [self._settings_btn("Touchpad", "touchpad"),
                                                     self._settings_btn("Mouse", "mouse")]})

    def _fix_usb(self) -> dict:
        drives = fixit.removable_drives()
        if drives:
            return reply("Windows la vede: è " + ", ".join(drives) + ". La apro?",
                         {"type": "buttons", "buttons": [btn(f"Apri {d}", "open_location", {"path": d}, style="primary")
                                                         for d in drives[:3]]}, kind="ok")
        return reply("Windows non vede nessuna chiavetta o disco esterno. Prova un'altra porta USB (meglio dietro al PC "
                     "fisso), un altro cavo, e se è un disco grande che abbia la sua alimentazione accesa.", kind="warn")

    def _fix_updates(self) -> dict:
        return reply("Gli aggiornamenti bloccati di solito ripartono così: 1) riavvia il PC; 2) nella pagina che ti apro "
                     "premi «Verifica disponibilità aggiornamenti»; 3) lascia il PC acceso e collegato alla corrente. Se è "
                     "fermo da ore sulla stessa percentuale, spegnilo tenendo premuto il tasto e riaccendilo.",
                     {"type": "buttons", "buttons": [self._settings_btn("Windows Update", "update")]})

    def _fix_battery(self) -> dict:
        return reply("Per la batteria: controlla che il caricabatterie sia quello giusto e ben inserito (la spia si "
                     "accende?), poi attiva «Risparmio batteria» e abbassa la luminosità. Se resta ferma a una percentuale, "
                     "a volte è voluto: alcuni PC si fermano all'80% per proteggerla.",
                     {"type": "buttons", "buttons": [self._settings_btn("Batteria", "battery")]})

    def _fix_time(self) -> dict:
        return reply("Nella pagina che ti apro attiva «Imposta ora automaticamente» e «Fuso orario automaticamente», "
                     "poi premi «Sincronizza ora». Se i siti dicono «La connessione non è privata», è spesso proprio "
                     "l'ora sbagliata: i certificati dei siti dipendono dalla data del PC.",
                     {"type": "buttons", "buttons": [self._settings_btn("Data e ora", "time")]})

    def _fix_frozen_app(self) -> dict:
        stuck = fixit.frozen_programs()
        if not stuck:
            return reply("Al momento nessun programma risulta bloccato. Se uno non risponde, aspetta qualche secondo: "
                         "a volte sta lavorando. Altrimenti dimmi «chiudi» e il suo nome.")
        names = [system._friendly(n) for n in stuck]
        return reply("Questi programmi non rispondono: " + ", ".join(names) + ". Li chiudo? Quello che non era salvato "
                     "potrebbe andare perso.",
                     {"type": "buttons", "buttons": [btn(f"Chiudi {nm}", "close_program", {"name": exe}, style="danger")
                                                     for exe, nm in zip(stuck, names)]}, kind="warn")

    # ---- doing things on the PC (mingo/tools/pcdo.py) and the how-to guide (mingo/tools/howto.py) ---------

    def do_pc_do(self, action: str, **detail) -> dict:
        """«Alza il volume», «fammi uno screenshot», «blocca il PC»: done at once; what cannot be undone is asked."""
        if not pcdo.IS_WINDOWS and action not in ("battery_level", "ip_address", "pc_info"):
            return reply("Questo lo posso fare solo su Windows.", kind="warn")
        handler = getattr(self, f"_do_{action}", None)
        if handler is None:
            return reply("Non so ancora farlo.", kind="warn")
        try:
            return handler(**detail)
        except Exception:
            log.exception("PC action %s", action)
            return reply("Non ci sono riuscito questa volta.", kind="warn")

    def _volume(self, change=None, level=None, muted=None) -> dict:
        audio = fixit.Audio()
        try:
            now = audio.level(fixit.RENDER)
            if now is None:
                return reply("Non trovo nessuna uscita audio.", kind="warn")
            if muted is not None:
                audio.set_level(fixit.RENDER, muted=muted)
            else:
                vol = max(0, min(100, level)) / 100 if level is not None else max(0.0, min(1.0, now[1] + change))
                audio.set_level(fixit.RENDER, muted=False if vol > 0 else None, volume=vol)  # a volume asked is a volume heard
            final = audio.level(fixit.RENDER)
        finally:
            audio.close()
        if final and final[0]:
            return reply("Audio in muto.", kind="ok")
        return reply(f"Volume al {round((final or now)[1] * 100)}%.", kind="ok")

    def _brightness(self, level: int) -> dict:
        if fixit.set_brightness(level):
            return reply(f"Luminosità al {level}%.", kind="ok")
        return reply("Questo schermo non si regola da qui: usa i tasti col sole (o i pulsanti del monitor).",
                     {"type": "buttons", "buttons": [self._settings_btn("Impostazioni schermo", "display")]}, kind="warn")

    def _do_brightness_set(self, level: int) -> dict:
        return self._brightness(level)

    def _do_brightness_up(self) -> dict:
        return self._brightness(90)

    def _do_brightness_down(self) -> dict:
        return self._brightness(40)

    def _do_volume_up(self) -> dict:
        return self._volume(change=0.1)

    def _do_volume_down(self) -> dict:
        return self._volume(change=-0.1)

    def _do_volume_set(self, level: int) -> dict:
        return self._volume(level=level)

    def _do_mute(self) -> dict:
        return self._volume(muted=True)

    def _do_unmute(self) -> dict:
        return self._volume(muted=False)

    def _do_media_pause(self) -> dict:
        pcdo.media("play_pause")
        return reply("Pausa.", kind="ok")

    def _do_media_play(self) -> dict:
        pcdo.media("play_pause")
        return reply("Riparte.", kind="ok")

    def _do_media_next(self) -> dict:
        pcdo.media("next")
        return reply("Prossima.", kind="ok")

    def _do_media_prev(self) -> dict:
        pcdo.media("prev")
        return reply("Precedente.", kind="ok")

    def _do_screenshot(self) -> dict:
        path = pcdo.screenshot(user_folders()["Immagini"] / "Screenshot")
        return reply("Fatto: ho salvato lo screenshot in Immagini › Screenshot.",
                     {"type": "buttons", "buttons": [btn("Apri", "open_file", {"path": str(path)}, style="primary"),
                                                     btn("Mostra", "open_location", {"path": str(path)}),
                                                     btn("Solo una parte", "pc_do", {"action": "open_app", "app": "cattura"})]},
                     kind="ok")

    def _do_dark_mode(self) -> dict:
        pcdo.set_theme(dark=True)
        return reply("Modalità scura attivata.", kind="ok")

    def _do_light_mode(self) -> dict:
        pcdo.set_theme(dark=False)
        return reply("Modalità chiara attivata.", kind="ok")

    def _do_wifi_on(self) -> dict:
        wifi = fixit.wifi_details()
        if wifi.get("connected") and fixit.gateways():
            return reply(f"Il Wi-Fi è già acceso e collegato a «{wifi['ssid']}».", kind="ok")
        return self._fix_internet()  # switches it on, joins a known network, says how it went

    def _do_wifi_off(self) -> dict:
        done = fixit.set_radio("wifi", False)
        if done is None:
            return reply("Questo PC non ha il Wi-Fi.", kind="info")
        if done:
            return reply("Ho spento il Wi-Fi. Per riaccenderlo dimmi «accendi il Wi-Fi».", kind="ok")
        return reply("Windows non mi lascia spegnere il Wi-Fi: fallo dall'icona della rete in basso a destra.",
                     {"type": "buttons", "buttons": [self._settings_btn("Wi-Fi", "wifi")]}, kind="warn")

    def _bluetooth(self, on: bool) -> dict:
        done = fixit.set_radio("bluetooth", on)
        if done is None:
            return reply("Non trovo il Bluetooth su questo PC: forse non ce l'ha, o è spento il suo servizio.",
                         {"type": "buttons", "buttons": [self._settings_btn("Bluetooth", "bluetooth")]}, kind="warn")
        if done:
            return reply("Ho acceso il Bluetooth." if on else "Ho spento il Bluetooth.", kind="ok")
        return reply(f"Windows non mi lascia {'accendere' if on else 'spegnere'} il Bluetooth: fallo nella pagina qui sotto.",
                     {"type": "buttons", "buttons": [self._settings_btn("Bluetooth", "bluetooth")]}, kind="warn")

    def _do_bluetooth_on(self) -> dict:
        return self._bluetooth(True)

    def _do_bluetooth_off(self) -> dict:
        return self._bluetooth(False)

    def _do_lock(self) -> dict:
        threading.Timer(1.0, pcdo.lock).start()  # the answer first, then the lock screen
        return reply("Blocco il PC.", kind="ok")

    def _when(self, minutes) -> str:
        if not minutes:
            return "adesso"
        if minutes % 60 == 0:
            hours = minutes // 60
            return "tra un'ora" if hours == 1 else f"tra {hours} ore"
        return f"tra {minutes} minuti"

    def _do_shutdown(self, minutes=None) -> dict:
        when = self._when(minutes)
        return reply(f"Spengo il PC {when}? Salva prima il lavoro aperto.",
                     {"type": "buttons", "buttons": [btn(f"Spegni {when}", "power", {"what": "shutdown", "minutes": minutes or 0},
                                                         style="danger")]}, kind="warn")

    def _do_restart(self, minutes=None) -> dict:
        when = self._when(minutes)
        return reply(f"Riavvio il PC {when}? Salva prima il lavoro aperto.",
                     {"type": "buttons", "buttons": [btn(f"Riavvia {when}", "power", {"what": "restart", "minutes": minutes or 0},
                                                         style="danger")]}, kind="warn")

    def _do_shutdown_cancel(self) -> dict:
        if pcdo.power("cancel", None):
            return reply("Spegnimento annullato.", kind="ok")
        return reply("Non c'era nessuno spegnimento programmato.")

    def _do_sleep(self, minutes=None) -> dict:
        return reply("Metto il PC in sospensione?",
                     {"type": "buttons", "buttons": [btn("Sospendi", "power", {"what": "sleep"}, style="primary")]})

    def act_power(self, what: str, minutes: int = 0) -> dict:
        if what == "sleep":
            threading.Timer(1.0, pcdo.sleep_now).start()
            return reply("Vado in sospensione.", kind="ok")
        if pcdo.power(what, minutes):
            verb = "Spengo" if what == "shutdown" else "Riavvio"
            extra = " Se cambi idea dimmi «annulla lo spegnimento»." if minutes else ""
            return reply(f"{verb} il PC {self._when(minutes)}.{extra}", kind="ok")
        return reply("Windows non me lo ha lasciato fare.", kind="warn")

    def _do_empty_bin(self) -> dict:
        return reply("Svuoto il Cestino? I file dentro spariranno per sempre.",
                     {"type": "buttons", "buttons": [btn("Svuota il Cestino", "empty_bin", style="danger")]}, kind="warn")

    def act_empty_bin(self) -> dict:
        if pcdo.empty_bin():
            return reply("Cestino svuotato.", kind="ok")
        return reply("Non sono riuscito a svuotarlo.", kind="warn")

    def _do_show_desktop(self) -> dict:
        pcdo.show_desktop()
        return reply("Ecco il desktop.", kind="ok") | {"silent": True}

    def _do_open_app(self, app: str) -> dict:
        if pcdo.open_app(app):
            return reply(f"Apro {app}.", kind="ok") | {"silent": True}
        return reply(f"Non trovo «{app}» su questo PC.", kind="warn")

    def act_pc_do(self, action: str, **detail) -> dict:
        return self.do_pc_do(action, **detail)

    def _do_open_folder(self, folder: str) -> dict:
        path = user_folders().get(folder)
        if path and path.exists():
            os.startfile(str(path))
            return reply(f"Apro {folder}.", kind="ok") | {"silent": True}
        return reply(f"Non trovo la cartella {folder}.", kind="warn")

    def _do_battery_level(self) -> dict:
        b = pcdo.battery()
        if not b:
            return reply("Questo PC non ha una batteria (è collegato alla corrente).")
        text = f"Batteria al {b['percent']}%" + (", in carica." if b["plugged"] else ".")
        if b["minutes"] and not b["plugged"]:
            h, m = divmod(b["minutes"], 60)
            text += f" Dura ancora circa {f'{h} ore e ' if h else ''}{m} minuti."
        return reply(text, kind="warn" if b["percent"] < 20 and not b["plugged"] else "info")

    def _do_ip_address(self) -> dict:
        ip = pcdo.local_ip()
        return reply(f"L'indirizzo del PC nella tua rete è {ip}." if ip else "Il PC non è collegato a nessuna rete.")

    def _do_pc_info(self) -> dict:
        i = pcdo.pc_info()
        return reply(f"{i['windows']}, processore {i['cpu']} ({i['cores']} core), {i['ram_gb']} GB di RAM.")

    def do_howto(self, topic: str) -> dict:
        """«Come faccio uno screenshot?»: the steps from the guide, and, when Mingo can, the offer to do it."""
        text, extra = howto.answer(topic)
        buttons = []
        if extra and extra.get("do"):
            buttons.append(btn("Fallo tu", "chat", {"text": extra["do"]}, style="primary"))
        if extra and extra.get("settings"):
            page = extra["settings"]
            buttons.append(btn("Apri le impostazioni" if page.startswith("ms-settings") else "Apri", "fix_settings", {"page": page}))
        return reply(text, {"type": "buttons", "buttons": buttons} if buttons else None)

    def act_fix_settings(self, page: str) -> dict:
        if page == "ms-windows-store:" and pcdo.open_app("microsoft store"):
            return reply("Ti ho aperto il Microsoft Store.", kind="ok") | {"silent": True}
        if fixit.open_settings(page):
            return reply("Ti ho aperto la pagina giusta.", kind="ok") | {"silent": True}
        return reply("Questa pagina si apre solo su Windows.", kind="warn")

    def act_fix_resolution(self, device: str) -> dict:
        if fixit.best_resolution(device):
            return reply("Fatto: ho rimesso la risoluzione giusta.", kind="ok")
        return reply("Non sono riuscito a cambiarla: sceglila nella pagina dello schermo.", kind="warn")

    def act_fix_brightness(self, percent: int) -> dict:
        if fixit.set_brightness(int(percent)):
            return reply(f"Luminosità al {int(percent)}%.", kind="ok")
        return reply("Questo schermo non si regola da qui (un monitor esterno ha i suoi pulsanti).",
                     {"type": "buttons", "buttons": [self._settings_btn("Impostazioni schermo", "display")]}, kind="warn")

    def act_fix_print_queue(self, name: str) -> dict:
        if fixit.clear_print_queue(name):
            return reply(f"Coda di {name} svuotata: riprova a stampare.", kind="ok")
        return reply("Non sono riuscito a svuotarla: riavvia il PC e la stampante.", kind="warn")

    def do_pc_security(self) -> dict:
        """Is this PC protected? What Windows' own Security Center says, in plain words."""
        data = security.pc_status()
        if data is None:
            return reply("Questo controllo funziona su Windows: qui non posso chiedere a Sicurezza di Windows.", kind="warn")
        checks = security.judge_status(data)
        if not checks:
            return reply("Windows non mi ha risposto sulla sicurezza (forse un altro programma la gestisce).", kind="warn")
        worst = "pericolo" if any(c["level"] == "pericolo" for c in checks) else \
            "attenzione" if any(c["level"] == "attenzione" for c in checks) else "ok"
        title = {"ok": "Il tuo PC è protetto.", "attenzione": "Il PC è protetto, ma c'è una cosa da sistemare.",
                 "pericolo": "Attenzione: il PC non è del tutto protetto."}[worst]
        items = [{"title": ("✅ " if c["level"] == "ok" else "⚠️ ") + c["text"]} for c in checks]
        return reply(title, {"type": "list", "items": items},
                     {"type": "buttons", "buttons": [btn("Controlla anche i file scaricati", "chat", {"text": "controlla i file scaricati"})]},
                     kind="ok" if worst == "ok" else "warn")

    def _file_verdict(self, result: dict, from_guard: bool = False) -> dict:
        titles = {"sicuro": "File scaricato", "attenzione": "Attenzione a questo file", "pericolo": "File pericoloso"}
        buttons = [btn("Mettilo da parte", "quarantine_file", {"path": result["path"]}, style="danger" if result["level"] == "pericolo" else "ghost")]
        if IS_WINDOWS:
            buttons.insert(0, btn("Controlla con Windows Defender", "defender_scan", {"path": result["path"]}, style="primary"))
        prefix = "Hai appena scaricato " if from_guard else ""
        return {"type": "verdict", "level": result["level"], "title": f"{titles[result['level']]}: {prefix}{result['name']}",
                "reasons": result["reasons"], "buttons": buttons}

    def do_chat(self, text: str) -> dict:
        now = datetime.now()
        live = CHAT_LIVE.format(today=everyday.say_date(now.date(), now.date()) + f" {now.year}",
                                now=f"{now.hour}:{now.minute:02d}",
                                city=f" L'utente abita a {self.settings.city}." if self.settings.city else "")
        short = (" Ti ha chiesto a voce: rispondi in una o due frasi brevi, senza elenchi; se serve dire di più, "
                 "dillo nella seconda frase in poche parole.") if self.voice_mode else ""
        answer = self.llm.chat(CHAT_SYSTEM.replace(" /no_think", " ") + live + short + " /no_think", text,
                               max_tokens=160 if self.voice_mode else 400, temperature=0.4)
        return reply(answer)

    # ---- everyday life ------------------------------------------------------

    def do_time(self) -> dict:
        return reply(everyday.answer_time())

    def do_date(self, text: str) -> dict:
        return reply(everyday.answer_date(text))

    def do_countdown(self, text: str) -> dict:
        return reply(everyday.answer_countdown(text))

    def do_calc(self, text: str) -> dict:
        return reply(everyday.calculate(text) or "Non ho capito il calcolo: prova «quanto fa 12 per 7» o «il 20% di 350».")

    def do_convert(self, text: str) -> dict:
        return reply(everyday.convert(text) or "Non ho capito la conversione: prova «10 miglia in km» o «37 gradi in fahrenheit».")

    def do_set_city(self, city: str) -> dict:
        self.settings.city = city[:60]
        self.settings.save()
        return reply(f"Fatto, mi ricordo che abiti a {self.settings.city}: ora chiedimi pure il meteo.", kind="ok")

    def do_weather(self, text: str) -> dict:
        city = everyday.find_city(text) or self.settings.city
        if not city:
            return reply("Per il meteo mi serve la città. Dimmi dove abiti, per esempio «abito a Bologna», e me lo ricordo. "
                         "Oppure chiedi «che tempo fa a Milano».")
        try:
            data = self.weather.forecast(city)
        except everyday.WeatherError as exc:
            return reply(str(exc), kind="warn")
        return reply(everyday.describe_weather(data, text, datetime.now().date()))

    def do_reminder(self, text: str) -> dict:
        parsed = everyday.parse_reminder(text)
        if not parsed:
            return reply("Non ho capito quando: prova «ricordami tra 10 minuti di …», «timer di 5 minuti» o «alle 15 ricordami …».")
        due, what = parsed
        item = self.reminders.add(due, what)
        minutes = max(1, round((due - datetime.now()).total_seconds() / 60))
        when = f"alle {due.hour}:{due.minute:02d}"
        if due.date() != datetime.now().date():
            when = f"{everyday.say_date(due.date(), datetime.now().date())} {when}"
        left = f"tra {minutes} minuti" if minutes < 120 else f"tra circa {round(minutes / 60)} ore"
        text = (f"Ok, {when} ({left}) ti ricordo: {what}." if what
                else f"Timer partito: suono {when} ({left}).")
        return reply(text, {"type": "buttons", "buttons": [btn("Annulla", "reminder_cancel", {"id": item["id"]})]}, kind="ok")

    def do_reminders_list(self) -> dict:
        items = self.reminders.pending()
        if not items:
            return reply("Non hai promemoria né timer attivi.")
        today = datetime.now().date()
        rows = []
        for i in items:
            due = datetime.fromtimestamp(i["due"])
            day = "" if due.date() == today else everyday.say_date(due.date(), today) + " "
            rows.append({"title": i["text"] or "Timer", "subtitle": f"{day}alle {due.hour}:{due.minute:02d}",
                         "buttons": [btn("Annulla", "reminder_cancel", {"id": i["id"]})]})
        return reply(f"Hai {len(items)} promemoria attivi:", {"type": "list", "items": rows})

    def do_reminders_cancel(self) -> dict:
        n = self.reminders.cancel_all()
        return reply("Non c'era niente da annullare." if not n else f"Fatto: ho annullato {n} promemoria e timer.", kind="ok")

    # ---- lessons, meetings, oral exams -----------------------------------------------

    def live_status(self) -> dict | None:
        s = self.live
        if not s:
            return None
        return {"title": s.title, "source": SOURCES[s.source], "elapsed": stamp(s.elapsed), "behind": s.behind,
                "file": str(s.path), "lines": len(s.lines)}

    def do_live_start(self, text: str = "", source: str | None = None) -> dict:
        if self.live:
            return reply(f"Sto già trascrivendo «{self.live.title}».",
                         {"type": "buttons", "buttons": [btn("Ferma la trascrizione", "live_stop", style="primary")]})
        n = router.normalize(text)
        title = _lesson_title(text)
        if source is None:
            if re.search(r"\b(call|videochiamata|zoom|teams|meet|skype|riunione online|webinar)\b", n):
                source = "both"
            elif re.search(r"\b(video|youtube|audio del pc|videolezione|lezione online|diretta streaming)\b", n):
                source = "pc"
            elif re.search(r"\b(in aula|in classe|in presenza|microfono|interrogazione)\b", n):
                source = "mic"
        if source not in SOURCES:
            return reply(
                "Cosa devo ascoltare?",
                {"type": "buttons", "buttons": [
                    btn("Il microfono (lezione in aula)", "live_start", {"source": "mic", "title": title}, style="primary"),
                    btn("L'audio del PC (video, lezione online)", "live_start", {"source": "pc", "title": title}),
                    btn("Tutti e due (riunione online)", "live_start", {"source": "both", "title": title}),
                ]})
        return self.act_live_start(source, title)

    def act_live_start(self, source: str, title: str = "Lezione") -> dict:
        if source not in SOURCES:
            raise ValueError("Sorgente audio sconosciuta.")
        if self.live:
            return self.do_live_start()
        if self.whisper.status()["state"] in ("missing", "download"):
            self.whisper.download.start()
            return reply(voice_message("missing", self.whisper.model.get("size", "")), {"type": "progress", "engine": "voice"})
        note = ""
        if source != "mic" and not loopback_available():
            if source == "pc":
                return reply("Non riesco ad ascoltare l'audio del PC su questo computer. Posso usare il microfono:",
                             {"type": "buttons", "buttons": [btn("Usa il microfono", "live_start", {"source": "mic", "title": title}, style="primary")]},
                             kind="warn")
            source, note = "mic", " (l'audio del PC qui non riesco ad ascoltarlo, quindi uso solo il microfono)"
        if self.recorder.active or self.dictation.active:
            return reply("Il microfono è già in uso: finisci prima la domanda o la dettatura.", kind="warn")
        self.quiz = None
        session = LiveSession(lambda: self.whisper, source, title, self.memory.root / "Trascrizioni",
                              self._on_live_line, self._on_live_end)
        self.live = session
        session.start()
        self.events.push({"type": "live_state", "active": True, "title": title})
        self.on_dictation(True)
        return reply(
            f"Ascolto {'il ' if source == 'mic' else 'l' if source == 'pc' else ''}{SOURCES[source]}{note} e scrivo tutto qui sotto "
            f"e nel file «{session.path.name}», nella memoria di Mingo. Mentre ascolto puoi chiedermi «cosa vuol dire …».",
            {"type": "live", "title": title, "file": str(session.path)},
            {"type": "buttons", "buttons": [btn("Ferma", "live_stop", style="primary"),
                                            btn("Apri il file", "open_file", {"path": str(session.path)})]},
            kind="ok")

    def _on_live_line(self, seconds: float, text: str) -> None:
        self.events.push({"type": "live_line", "t": stamp(seconds), "text": text,
                          "behind": self.live.behind if self.live else 0})

    def _on_live_end(self, session: LiveSession, reason: str) -> None:
        self.live = None
        self.on_dictation(False)
        self.last_lesson = {"title": session.title, "path": str(session.path), "text": session.text(), "summary": None}
        self.events.push({"type": "live_state", "active": False, "title": session.title})
        if reason:
            problem = {"no_mic": "Non trovo il microfono.", "no_loopback": "Non riesco ad ascoltare l'audio del PC."}.get(
                reason, voice_message(reason))
            self.notify("Trascrizione interrotta", problem)
        words = len(session.text().split())
        open_file = btn("Apri il file", "open_file", {"path": str(session.path)})
        if words < 40:
            done = reply(f"Trascrizione finita: {words} parole, troppo poche per un riassunto.",
                         {"type": "buttons", "buttons": [open_file]})
        elif self.llm.status()["state"] not in ("ready", "running"):
            done = reply(f"Trascrizione finita: {words} parole, salvate nel file. Per il riassunto, le parole difficili e "
                         "l'interrogazione mi serve il cervello IA.", {"type": "buttons", "buttons": [open_file]},
                         self._llm_download_block())
        else:
            self.events.push({"type": "live_info", "text": f"Trascrizione finita ({words} parole): preparo il riassunto…"})
            try:
                done = self._lesson_summary_reply()
            except Exception:
                log.exception("lesson summary failed")
                done = reply("Trascrizione salvata, ma il riassunto non è riuscito. Riprova con «riassumi la lezione».",
                             {"type": "buttons", "buttons": [open_file]}, kind="warn")
        self.events.push({"type": "live_done", "reply": done})
        self.notify("Trascrizione salvata", f"«{session.title}»: {words} parole.")

    def do_live_stop(self) -> dict:
        if not self.live:
            return reply("Non sto trascrivendo niente.")
        self.live.stop()
        return reply("Fermo la trascrizione: finisco le ultime frasi e poi preparo il riassunto.", kind="ok") | {"silent": True}

    def act_live_stop(self) -> dict:
        return self.do_live_stop()

    def _lesson_material(self) -> tuple[str, str] | None:
        """(title, text) of the lesson being transcribed, or of the last one."""
        if self.live and self.live.lines:
            return self.live.title, self.live.text()
        if self.last_lesson and self.last_lesson["text"]:
            return self.last_lesson["title"], self.last_lesson["text"]
        return None

    def _lesson_summary_reply(self) -> dict:
        title, text = self._lesson_material()
        data = study.summarize(self.llm, text)
        md = study.summary_markdown(data)
        if self.last_lesson and not self.live:
            self.last_lesson["summary"] = data
            with open(self.last_lesson["path"], "a", encoding="utf-8") as f:
                f.write("\n---\n\n" + md)
        blocks = [{"type": "list", "title": "Punti chiave", "items": [{"title": p} for p in data.get("punti_chiave", [])]}]
        if data.get("parole"):
            blocks.append({"type": "list", "title": "Parole da sapere",
                           "items": [{"title": w["parola"], "subtitle": w["spiegazione"]} for w in data["parole"]]})
        buttons = [btn("Interrogami", "chat", {"text": "interrogami"}, style="primary")]
        if self.last_lesson and not self.live:
            buttons.append(btn("Apri il file", "open_file", {"path": self.last_lesson["path"]}))
        blocks.append({"type": "buttons", "buttons": buttons})
        return reply(f"**{title}**: {data.get('riassunto', '').strip()}", *blocks, kind="ok")

    def do_live_summary(self) -> dict:
        if not self._lesson_material():
            return reply("Non ho ancora trascritto niente: dimmi «trascrivi la lezione» quando inizia.")
        if self.llm.status()["state"] not in ("ready", "running"):
            return self._llm_missing("missing")
        return self._lesson_summary_reply()

    def do_quiz_start(self) -> dict:
        material = self._lesson_material()
        if not material:
            return reply("Prima mi serve una lezione: dimmi «trascrivi la lezione» e, alla fine, «interrogami».")
        if self.llm.status()["state"] not in ("ready", "running"):
            return self._llm_missing("missing")
        title, text = material
        summary = self.last_lesson.get("summary") if self.last_lesson and not self.live else None
        notes = "\n".join(summary["appunti"]) if summary and summary.get("appunti") else text
        asked = study.questions(self.llm, notes)
        if not asked:
            return reply("Non sono riuscito a preparare le domande: riprova tra poco.", kind="warn")
        self.quiz = {"title": title, "material": text, "questions": asked, "i": 0, "results": []}
        return reply(f"Ti interrogo su «{title}»: {len(asked)} domande. Rispondi scrivendo o col microfono; "
                     "«salta» per passare alla prossima, «basta» per finire.\n\n**Domanda 1:** " + asked[0])

    def _quiz_answer(self, text: str) -> dict:
        q = self.quiz
        n = router.normalize(text).strip(" .!")
        if n in ("basta", "fine", "stop", "smetti", "basta cosi", "finisci", "basta domande", "esci"):
            return self._quiz_end()
        question = q["questions"][q["i"]]
        if n in ("salta", "prossima", "passo", "non lo so", "non so", "boh"):
            q["results"].append("saltata")
            feedback = "Ok, la saltiamo."
            if n in ("non lo so", "non so", "boh"):
                feedback = "Nessun problema: ecco la risposta. " + study.explain(self.llm, question, q["material"])
        else:
            judged = study.grade(self.llm, question, text, q["material"])
            q["results"].append(judged.get("esito", "parziale"))
            label = {"giusta": "Giusto!", "parziale": "Quasi.", "sbagliata": "Non proprio."}.get(judged.get("esito"), "")
            feedback = f"{label} {judged.get('commento', '').strip()}"
        q["i"] += 1
        if q["i"] >= len(q["questions"]):
            return self._quiz_end(feedback)
        return reply(f"{feedback}\n\n**Domanda {q['i'] + 1}:** {q['questions'][q['i']]}")

    def _quiz_end(self, feedback: str = "") -> dict:
        q, self.quiz = self.quiz, None
        right = q["results"].count("giusta")
        partial = q["results"].count("parziale")
        done = len(q["results"])
        if not done:
            return reply("Interrogazione chiusa. Quando vuoi, dimmi «interrogami».")
        verdict = (f"Hai risposto bene a {right} domande su {done}" + (f", in parte a {partial}" if partial else "") + ".")
        tip = " Ripassa i punti chiave e riprova: le domande cambiano ogni volta." if right < done else " Ottimo lavoro!"
        return reply((feedback + "\n\n" if feedback else "") + verdict + tip,
                     {"type": "buttons", "buttons": [btn("Ancora domande", "chat", {"text": "interrogami"})]},
                     kind="ok" if right >= done / 2 else "info")

    def do_explain(self, term: str) -> dict:
        if self.llm.status()["state"] not in ("ready", "running"):
            return self._llm_missing("missing")
        material = self._lesson_material()
        return reply(f"**{term}**: " + study.explain(self.llm, term, material[1] if material else ""))

    # ---- writing with the voice, correcting in any program --------------------------

    def act_dictation_toggle(self, from_menu: bool = False) -> dict:
        """Ctrl+Alt+D: what you say is written into the program in front, phrase by phrase."""
        if self.dictation.active:
            self.dictation.stop()
            return {"text": "", "blocks": [], "silent": True}
        if not IS_WINDOWS:
            return reply("La dettatura nei documenti funziona su Windows.", kind="warn")
        if self.whisper.status()["state"] in ("missing", "download"):
            self.whisper.download.start()
            text = voice_message("missing", self.whisper.model.get("size", ""))
            self.notify("Prima scarico la voce", text)
            return reply(text, {"type": "progress", "engine": "voice"})
        if self.recorder.active:
            return reply("Il microfono è già in uso: finisci prima la domanda a Mingo.", kind="warn")
        if from_menu:
            self.foreground.focus_last()
        self.dictation.start()
        return {"text": "", "blocks": [], "silent": True}

    def _on_dictation_change(self, active: bool, message: str) -> None:
        self.notify("Dettatura" if active else "Dettatura finita", message)
        self.events.push({"type": "dictation", "active": active, "text": message})
        self.on_dictation(active)

    def act_correct_selection(self, from_menu: bool = False) -> dict:
        """Ctrl+Alt+C: the text selected in any program is replaced by its corrected version (Ctrl+Z undoes it)."""
        if not IS_WINDOWS:
            return reply("La correzione nei programmi funziona su Windows.", kind="warn")
        if self.llm.status()["state"] not in ("ready", "running"):
            self.notify("Mi serve il cervello IA", "Per correggere i testi scarica il cervello IA dalla chat di Mingo.")
            return self._llm_missing("missing")
        threading.Thread(target=self._correct_selection, args=(from_menu,), name="correct-selection", daemon=True).start()
        return {"text": "", "blocks": [], "silent": True}

    def _correct_selection(self, from_menu: bool) -> None:
        if from_menu:
            self.foreground.focus_last()
        user32, kernel32 = clickfix._dlls()
        saved = clickfix.read_clipboard(user32, kernel32)
        seq = user32.GetClipboardSequenceNumber()
        winsys.press_ctrl("c")
        try:  # whatever happens, the user gets back what they had copied
            self._correct_copied(user32, kernel32, seq)
        except Exception:
            log.exception("correcting the selection failed")
            self.notify("Non riesco a correggere", "Qualcosa è andato storto: riprova tra poco.")
        finally:
            if saved is not None and user32.GetClipboardSequenceNumber() != seq:
                clickfix.write_clipboard(user32, kernel32, saved)

    def _correct_copied(self, user32, kernel32, seq: int) -> None:
        for _ in range(40):  # the program needs a moment to copy
            if user32.GetClipboardSequenceNumber() != seq:
                break
            time.sleep(0.025)
        text = clickfix.read_clipboard(user32, kernel32) if user32.GetClipboardSequenceNumber() != seq else None
        if not text or not text.strip():
            self.notify("Niente da correggere", "Seleziona prima il testo (anche solo una frase), poi premi Ctrl+Alt+C.")
            return
        if len(text) > 12000:
            self.notify("Testo troppo lungo", "Seleziona un pezzo più corto, o usa «correggi il file …» nella chat.")
            return
        try:
            fixed = writing.rewrite(self.llm, text, "correggi")
        except EngineUnavailable as exc:
            self.notify("Non riesco a correggere", unavailable_message(str(exc)))
            return
        changed = writing.changed_words(text, fixed)
        if not changed:
            self.notify("Nessun errore", "Il testo selezionato mi sembra già corretto.")
        else:
            clickfix.write_clipboard(user32, kernel32, fixed)
            winsys.press_ctrl("v")
            time.sleep(0.5)  # let the program paste before giving the clipboard back
            self.notify("Testo corretto", f"Ho sistemato {changed} {'parola' if changed == 1 else 'parole'}. "
                                          "Se non ti piace, premi Ctrl+Z nel programma.")

    # ---- the document you are working on: correct it, turn it into study notes, correct while you write ------

    DOC_MODES = {
        "correct": "Correggo ortografia, grammatica, frasi poco chiare e concetti sbagliati. Cambio solo le parole che "
                   "servono; i concetti che correggo li evidenzio in giallo con un commento che dice cosa avevi scritto.",
        "outline": "Trasformo gli appunti in appunti ordinati da studiare: titoli, punti e dettagli, senza perdere niente "
                   "di quello che hai scritto. Dove avevi capito male un concetto lo correggo e lo segno, e in fondo "
                   "trovi «Da ricontrollare» con tutte le correzioni. Il testo di prima lo salvo a parte.",
        "live": "Mentre scrivi, ogni frase che finisci viene corretta appena ti fermi un attimo. Non tocco mai la frase "
                "che stai scrivendo; i concetti corretti li evidenzio in giallo con un commento.",
    }

    ISLAND_MESSAGE_SECONDS = 9

    def island_say(self, text: str, kind: str = "info", seconds: float | None = None, more: bool = False) -> None:
        """A short message in the island (an answer, a warning): it widens a moment, then goes back small.
        more: there is a longer answer, opened in the chat with «Leggi tutto»."""
        self.island_message = (text, kind, time.time() + (seconds or self.ISLAND_MESSAGE_SECONDS), more)

    def act_last_answer(self) -> dict:
        """«Leggi tutto» in the island: the whole answer to what you asked aloud, in the chat (nothing done again)."""
        last = self.last_answer
        if not last:
            return reply("Non ho una risposta da mostrarti: chiedimi qualcosa.")
        return {**{k: v for k, v in last.items() if k != "heard"},
                "text": f"Mi hai chiesto: «{last['heard']}»\n\n{last.get('text', '')}"}

    def voice_turn(self) -> dict:
        """The island's microphone: you speak, Mingo does it and answers aloud, in a few words."""
        self.voice_state = "listening"
        try:
            heard = self.listen(quick=True)
            if heard.get("error"):
                self.island_say(heard["error"], "warn")
                self.speaker.say(heard["error"])
                return heard
            self.voice_state = "thinking"
            self.voice_mode = True
            try:
                answer = self.handle(heard["text"])
            finally:
                self.voice_mode = False
            said = spoken(answer.get("text", ""))
            self.last_answer = {"heard": heard["text"], **answer}
            more = said != answer.get("text", "").strip() or bool(answer.get("blocks"))
            self.island_say(said or "Fatto.", answer.get("kind", "info"), seconds=14 if more else None, more=more)
            if said:
                self.speaker.say(said)
            return {"heard": heard["text"], **answer}
        finally:
            self.voice_state = ""

    def island_view(self) -> dict:
        """What the island at the top of the screen says: what Mingo is doing now, the most important first."""
        def mb(n: int) -> str:
            return f"{n / 1024**2:,.0f} MB".replace(",", ".")

        if self.voice_state == "listening" and not self.recorder.active:  # ■ pressed: now it is understanding
            return {"text": "Ci penso…", "kind": "think", "busy": True}
        if self.voice_state == "listening" or (self.recorder.active and not self.dictation.active):
            return {"text": "Ti ascolto… premi ■ quando hai finito", "kind": "mic", "busy": True}
        if self.voice_state == "thinking":
            return {"text": "Ci penso…", "kind": "think", "busy": True}
        msg = self.island_message
        if msg and msg[2] > time.time():
            return {"text": msg[0], "kind": "say", "level": msg[1], "busy": False, "more": msg[3]}
        if self.dictation.active:
            return {"text": "Dettatura: parla pure", "kind": "mic", "busy": True}
        if self.live:
            st = self.live_status()
            return {"text": f"Trascrivo «{st['title']}» · {st['elapsed']}", "kind": "mic", "busy": True}
        if self.doc_busy:
            last = next((e["text"] for e in reversed(self.events.since(0)) if e.get("type") == "doc_info"), "")
            return {"text": last or "Lavoro sul documento…", "kind": "doc", "busy": True}
        if self.live_fix:
            c = self.live_fix
            return {"text": f"Correggo mentre scrivi «{c.name}» · {c.fixed} sistemate", "kind": "fix", "busy": True}
        for name, engine in (("l'IA", self.llm), ("la voce", self.whisper)):
            d = engine.download.state
            if d["active"]:
                pct = f" {d['done'] * 100 // d['total']}%" if d["total"] else ""
                return {"text": f"Scarico {name}{pct}" + (f" di {mb(d['total'])}" if d["total"] else ""),
                        "kind": "download", "busy": True}
        if self.index.building:
            return {"text": "Imparo dove sono i tuoi file…", "kind": "index", "busy": True}
        return {"text": "", "kind": "idle", "busy": False}

    def live_fix_status(self) -> dict | None:
        c = self.live_fix
        return {"name": c.name, "fixed": c.fixed} if c else None

    def do_doc_work(self, mode: str = "correct") -> dict:
        return self.act_doc_pick(mode)

    def _editor_file(self, t: office.Target) -> tuple[Path | None, str]:
        """(the file, the program) of a window of a text editor (Obsidian, VS Code, Notepad++...)."""
        program = winsys.window_program(t.hwnd)
        if t.word or program not in textdocs.EDITORS:
            return None, program
        return textdocs.find_open_file(t.title, program, self.index.by_name), program

    def act_doc_pick(self, mode: str = "correct", from_menu: bool = False) -> dict:
        """Finds the document you were working on (the last window you used) and asks before touching it."""
        if not IS_WINDOWS:
            return reply("Questa funzione lavora sui programmi di Windows (Word, Obsidian, Blocco note…).", kind="warn")
        if self.llm.status()["state"] not in ("ready", "running"):
            return self._llm_missing("missing")
        if mode == "live" and self.live_fix:
            return reply(f"Sto già correggendo «{self.live_fix.name}» mentre scrivi.",
                         {"type": "buttons", "buttons": [btn("Ferma la correzione live", "doc_live_stop", style="primary")]})
        found = []
        for t in office.targets(self.foreground.history):
            path, program = self._editor_file(t)
            reloads = bool(path) and textdocs.EDITORS[program][1]
            if mode != "live" or t.word or reloads:
                found.append((t, path, program, reloads))
        if not found:
            if mode == "live":
                return reply("La correzione mentre scrivi funziona in Word e nei programmi che salvano e ricaricano il file da soli "
                             "(Obsidian, Typora, MarkText): apri il documento, scrivi qualcosa e "
                             "riprova. Negli altri programmi usa «Correggi il file aperto» quando hai finito.", kind="warn")
            return reply("Non vedo nessun documento aperto. Apri il file su cui stai lavorando (Word, Obsidian, Blocco "
                         "note…), fai clic dentro, poi riprova.", kind="warn")

        def run(item, label: str, style: str = "ghost") -> dict:
            t, path, program, reloads = item
            return btn(label, "doc_run", {"mode": mode, "hwnd": t.hwnd, "title": t.title, "word": t.word,
                                          "path": str(path) if reloads else "", "program": program}, style=style)
        first, others = found[0], found[1:4]
        name = lambda item: item[1].name if item[3] else item[0].name  # noqa: E731
        buttons = [run(first, "Sì, vai", "primary")] + [run(item, f"No, «{name(item)}»") for item in others]
        how = self.DOC_MODES[mode]
        t, path, program, reloads = first
        if reloads:
            how += (f" Lavoro direttamente sul file ({path.parent.name}\\{path.name}): "
                    f"{textdocs.EDITORS[program][0]} lo ricarica da solo.")
        elif not t.word:
            how += (" Qui non sono in Word: prendo tutto il testo, lo correggo e lo rimetto al suo posto "
                    "(senza formattazione speciale). Non scrivere nel frattempo.")
        return reply(f"Vuoi modificare «{name(first)}»?\n\n{how}", {"type": "buttons", "buttons": buttons})

    def act_doc_run(self, mode: str, hwnd: int, title: str, word: bool = False, path: str = "", program: str = "") -> dict:
        target = office.Target(int(hwnd), title, bool(word))
        file = Path(path) if path else None
        if file and not file.is_file():
            return reply(f"Non trovo più il file «{file.name}».", kind="warn")
        if not file and not winsys.window_info(target.hwnd):
            return reply(f"«{target.name}» non è più aperto.", kind="warn")
        if mode == "live":
            return self._live_fix_start(target, file)
        if self.doc_busy:
            return reply("Sto già lavorando su un documento: aspetta che finisca.", kind="warn")
        self.doc_busy = True
        threading.Thread(target=self._doc_job, args=(mode, target, file), name="doc-work", daemon=True).start()
        what = "Correggo" if mode == "correct" else "Sistemo gli appunti di"
        shown = file.name if file else target.name
        return reply(f"{what} «{shown}»… Con un testo lungo ci vuole qualche minuto: ti avviso quando ho finito. "
                     "Puoi continuare a usare il PC, ma non modificare il documento nel frattempo.", kind="ok")

    def _doc_progress(self, name: str):
        """Every few paragraphs, a line in the chat: a long document must not look stuck."""
        last = [0.0]

        def progress(done: int, total: int, words: int) -> None:
            if time.time() - last[0] > 20 or done == total:
                last[0] = time.time()
                self.events.push({"type": "doc_info", "text": f"Correggo «{name}»: paragrafo {done} di {total}, "
                                                              f"{words} parole sistemate finora…"})
        return progress

    def _fix(self, text: str):
        """Only the sure corrections, at once (measured on 10 000 sentences: no right sentence spoiled), unless
        you turned on the AI too in the settings."""
        if self.settings.ai_correction:
            return review.fix(self.llm, text)
        return review.sure_fix(text)

    def _doc_job(self, mode: str, target: office.Target, file: Path | None = None) -> None:
        try:
            done = self._doc_file(mode, file) if file else self._doc_word(mode, target) if target.word else None
            if done is None:  # not Word, or Word cannot be reached: through the clipboard
                done = self._doc_other(mode, target)
        except EngineUnavailable as exc:
            done = self._llm_missing(str(exc))
        except office.DocumentGone:
            done = reply(f"«{target.name}» non è più aperto: non ho cambiato niente.", kind="warn")
        except Exception as exc:
            log.exception("document work failed")
            done = reply(f"Non sono riuscito a modificare «{target.name}»: {exc}. Il documento è in sola lettura?", kind="error")
        finally:
            self.doc_busy = False
        self.events.push({"type": "doc_done", "reply": done})
        self.notify("Documento sistemato" if done.get("kind") == "ok" else "Documento", done["text"].split("\n")[0][:200])

    def _doc_word(self, mode: str, target: office.Target) -> dict | None:
        try:
            if mode == "correct":
                return self._correct_reply(office.in_word(
                    target, lambda doc: office.correct_word(doc, self._fix, self._doc_progress(target.name))))
            return office.in_word(target, lambda doc: self._outline_word(doc))
        except office.DocumentGone as exc:
            if str(exc) in ("no_word", "not_found"):
                return None
            raise

    def _doc_file(self, mode: str, path: Path) -> dict:
        """A Markdown or text file open in an editor that reloads it: changed on disk, with Annulla."""
        mtime = path.stat().st_mtime
        if mode == "correct":
            concepts: list[dict] = []
            new, changes = docfix.correct_file(path, self._fix, concepts=concepts)
            if not changes:
                return reply(f"«{path.name}» mi sembra già corretto.", kind="ok")
            words = sum(writing.changed_words(b, a) for b, a in changes)
            result = {"name": path.name, "paragraphs": len(changes), "words": words, "concepts": concepts, "skipped": 0}
        else:
            text = path.read_bytes().decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
            if not review.worth_checking(text):
                return reply(f"In «{path.name}» non c'è abbastanza testo da sistemare.")
            data = review.outline(self.llm, text, correct=self._fix)
            if not data["sezioni"]:
                return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
            lines = review.outline_lines(data)
            out = review.outline_markdown(lines) if path.suffix.lower() in (".md", ".markdown") else review.outline_text(lines)
            new = out.encode("utf-8")
        if path.stat().st_mtime != mtime:
            return reply(f"Hai modificato «{path.name}» mentre lavoravo: non ho cambiato niente. Riprova quando hai finito.",
                         kind="warn")
        batch = self.log.begin("docfix", f"Ho {'corretto' if mode == 'correct' else 'messo in ordine gli appunti di'} «{path.name}»")
        batch.replace_file(path, new)
        action_id = batch.commit()
        undo = {"type": "buttons", "buttons": [btn("Annulla", "undo", {"id": action_id})]}
        if mode == "correct":
            done = self._correct_reply(result, word=False)
            done["text"] = done["text"].replace("premi Ctrl+Z nel documento.", "premi «Annulla».")
        else:
            done = self._outline_reply(path.name, data, None, in_word=False)
        done["blocks"].append(undo)
        return done

    def _outline_word(self, doc: office.WordDoc) -> dict:
        text = doc.full_text()
        if not review.worth_checking(text):
            return reply(f"In «{doc.name}» non c'è abbastanza testo da sistemare.")
        data = review.outline(self.llm, text, correct=self._fix)
        if not data["sezioni"]:
            return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
        if doc.full_text() != text:
            return reply(f"Hai modificato «{doc.name}» mentre lavoravo: non ho cambiato niente. Riprova quando hai finito.",
                         kind="warn")
        backup = self._save_original(doc.name, text)
        with doc.one_undo("Appunti di Mingo"):
            doc.replace_all(review.outline_lines(data))
        return self._outline_reply(doc.name, data, backup, in_word=True)

    def _doc_other(self, mode: str, target: office.Target) -> dict:
        program = office.OtherProgram(target)
        text = program.read()
        if not text or not review.worth_checking(text):
            return reply(f"Non riesco a leggere il testo di «{target.name}». Fai clic dentro il testo e riprova.", kind="warn")
        if len(text) > 60000:
            return reply("Il testo è troppo lungo per farlo tutto insieme: selezionane un pezzo e premi Ctrl+Alt+C.", kind="warn")
        if mode == "correct":
            new, words, concepts = office.correct_text(text, self._fix)
            if not words:
                return reply(f"«{target.name}» mi sembra già corretto.", kind="ok")
            result = {"name": target.name, "paragraphs": 0, "words": words, "concepts": concepts, "skipped": 0}
        else:
            data = review.outline(self.llm, text, correct=self._fix)
            if not data["sezioni"]:
                return reply("Non sono riuscito a trasformare questi appunti: riprova, o dividili in pezzi più corti.", kind="warn")
            new, backup = review.outline_text(review.outline_lines(data)), self._save_original(target.name, text)
        if not program.write(text, new):
            return reply(f"Il testo di «{target.name}» è cambiato mentre lavoravo (o non riesco a tornarci): non l'ho toccato. "
                         "Riprova quando hai finito di scrivere.", kind="warn")
        if mode == "correct":
            return self._correct_reply(result, word=False)
        return self._outline_reply(target.name, data, backup, in_word=False)

    def _save_original(self, name: str, text: str) -> Path:
        folder = data_dir() / "originali"
        folder.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r'[<>:"/\\|?*]', "", name).strip() or "documento"
        path = folder / f"{datetime.now():%Y-%m-%d %H.%M} {safe}.txt"
        path.write_text(text, encoding="utf-8")
        return path

    @staticmethod
    def _concept_items(concepts: list[dict]) -> dict:
        return {"type": "list", "title": "Concetti corretti (controllali)", "items": [
            {"icon": "alert", "title": f"«{c['sbagliato']}» → «{c['giusto']}»", "subtitle": c["perche"]} for c in concepts[:12]]}

    def _correct_reply(self, result: dict, word: bool = True) -> dict:
        words, concepts = result["words"], result["concepts"]
        if not words:
            return reply(f"«{result['name']}» mi sembra già corretto.", kind="ok")
        text = f"Ho corretto «{result['name']}»: {words} {'parola cambiata' if words == 1 else 'parole cambiate'}."
        if concepts:
            text += (f" {len(concepts)} {'concetto era sbagliato' if len(concepts) == 1 else 'concetti erano sbagliati'}"
                     + (": li ho evidenziati in giallo con un commento." if word else ": eccoli qui sotto."))
        if result["skipped"]:
            text += f" {result['skipped']} paragrafi li hai cambiati mentre lavoravo, quindi li ho lasciati stare."
        text += " Se qualcosa non ti piace, premi Ctrl+Z nel documento" + (" (un paragrafo alla volta)." if word else ".")
        return reply(text, *([self._concept_items(concepts)] if concepts else []), kind="ok")

    def _outline_reply(self, name: str, data: dict, backup: Path, in_word: bool) -> dict:
        points = sum(len(s["punti"]) for s in data["sezioni"])
        text = f"Ecco gli appunti di «{name}» in ordine: {len(data['sezioni'])} parti e {points} punti."
        fixes = data["correzioni"]
        if fixes:
            text += (f" Ho corretto {len(fixes)} {'concetto' if len(fixes) == 1 else 'concetti'} capiti male: "
                     + ("sono evidenziati in giallo con un commento, " if in_word else "sono segnati con ⚠, ")
                     + "e li trovi tutti in fondo in «Da ricontrollare».")
        if backup:
            text += " Per tornare a com'era premi Ctrl+Z" + (" (una volta sola)" if in_word else "") + ", o apri il testo originale."
        else:
            text += " Per tornare a com'era premi «Annulla»."
        blocks = ([self._concept_items(fixes)] if fixes else []) + (
            [{"type": "buttons", "buttons": [btn("Apri il testo originale", "open_file", {"path": str(backup)})]}] if backup else [])
        return reply(text, *blocks, kind="ok")

    def _live_fix_start(self, target: office.Target, file: Path | None = None) -> dict:
        if self.live_fix:
            return reply(f"Sto già correggendo «{self.live_fix.name}» mentre scrivi.")
        if file:
            self.live_fix = textdocs.FileLiveCorrector(file, self._fix, self._on_live_fix, self._on_live_fix_end,
                                                       on_ready=self._on_live_fix_ready)
        elif target.word:
            self.live_fix = office.LiveCorrector(target, self._fix, self._on_live_fix, self._on_live_fix_end,
                                                 on_ready=self._on_live_fix_ready)
        else:
            return reply("La correzione mentre scrivi funziona in Word, Obsidian, Typora e MarkText.",
                         kind="warn")
        self.live_fix.start()
        self.events.push({"type": "doc_live", "active": True, "name": target.name})
        return reply(f"Mi collego a «{target.name}»… Scrivi pure: quando finisci una frase (con il punto) e ti fermi "
                     "un attimo, la sistemo; la frase che stai scrivendo non la tocco. Ctrl+Z annulla l'ultima correzione.",
                     {"type": "buttons", "buttons": [btn("Ferma la correzione live", "doc_live_stop", style="primary")]},
                     kind="ok")

    def _on_live_fix_ready(self, corrector: office.LiveCorrector) -> None:
        where = "in Word" if isinstance(corrector, office.LiveCorrector) else "(seguo il file)"
        text = f"Collegato a «{corrector.name}» {where}: ti seguo mentre scrivi."
        self.events.push({"type": "doc_info", "text": text})
        self.notify("Correzione live accesa", text)

    def _on_live_fix(self, before: str, after: str, concepts: list[dict]) -> None:
        self.events.push({"type": "doc_info", "text": f"Corretto: «{before.strip()}» → «{after.strip()}»"})
        for c in concepts:
            note = f"«{c['sbagliato']}» → «{c['giusto']}». {c['perche']}".strip()
            self.notify("Concetto corretto", note[:250])
            self.events.push({"type": "doc_info", "text": f"Concetto corretto: {note}"})

    def _on_live_fix_end(self, corrector: office.LiveCorrector, reason: str) -> None:
        if self.live_fix is corrector:
            self.live_fix = None
        problem = {"closed": f"Hai chiuso «{corrector.name}».", "no_word": "Non riesco a collegarmi a Word.",
                   "not_found": f"Non trovo più «{corrector.name}» in Word.", "error": "Qualcosa è andato storto."}.get(
            reason, unavailable_message(reason) if reason else "")
        fixed = corrector.fixed
        text = f"Correzione live finita su «{corrector.name}»: {fixed} {'frase corretta' if fixed == 1 else 'frasi corrette'}."
        if problem:
            text = f"{problem} {text}"
        self.events.push({"type": "doc_live", "active": False, "name": corrector.name})
        self.events.push({"type": "doc_info", "text": text})
        self.notify("Correzione live finita", text)

    def do_doc_live_stop(self) -> dict:
        if not self.live_fix:
            return reply("La correzione live è già spenta.")
        self.live_fix.stop()
        return {"text": "", "blocks": [], "silent": True}

    def act_doc_live_stop(self) -> dict:
        return self.do_doc_live_stop()

    def act_reminder_cancel(self, id: str) -> dict:
        ok = self.reminders.cancel(id)
        return reply("Annullato." if ok else "Questo promemoria non c'è più.", kind="ok" if ok else "info")

    def _on_reminder(self, text: str, late: bool) -> None:
        title = "Promemoria" if text else "Timer finito"
        body = (text[0].upper() + text[1:]) if text else "Il tempo è scaduto."
        if late:
            body += " (mentre Mingo era spento)"
        self.notify(title, body)
        self.events.push({"type": "reminder", "text": f"{title}: {body}"})
        if self.settings.speak_replies:
            self.speaker.say(f"{title}. {body}")

    # ---- button actions -----------------------------------------------------

    def act(self, name: str, args: dict) -> dict:
        handler = getattr(self, f"act_{name}", None) or pacchetti.find(self, f"act_{name}")
        if not handler:
            off = pacchetti.switched_off(self, f"act_{name}")
            return reply(off, kind="warn") if off else reply("Azione sconosciuta.", kind="error")
        try:
            return handler(**args)
        except EngineUnavailable as exc:
            return self._llm_missing(str(exc))
        except (ValueError, PermissionError, FileNotFoundError) as exc:
            return reply(str(exc), kind="warn")
        except Exception as exc:
            log.exception("action %s failed", name)
            return reply(f"Qualcosa è andato storto: {exc}", kind="error")

    def tool(self, name: str):
        """A tool of another package, or None when that package is off."""
        return pacchetti.tool(self, name)

    def act_chat(self, text: str) -> dict:
        return self.handle(text)

    def act_dismiss_news(self, ts: float) -> dict:
        self.news.dismiss(float(ts))
        return {"text": "", "blocks": [], "silent": True}

    def act_open_location(self, path: str, **_) -> dict:
        p = Path(path)
        if not p.exists():
            return reply("Questo file non esiste più.", kind="warn")
        if IS_WINDOWS:
            if p.is_dir():
                subprocess.Popen(["explorer.exe", str(p)])
            else:
                subprocess.Popen(["explorer.exe", "/select,", str(p)])
        return reply(f"Ho aperto la cartella di «{p.name}».", kind="ok") | {"silent": True}

    def act_open_file(self, path: str) -> dict:
        p = Path(path)
        if p.suffix.lower() in security.RISKY_EXT | security.MACRO_EXT:
            raise PermissionError("Questo è un programma: per sicurezza non lo avvio io. Usa «Mostra» per vederlo nella cartella.")
        if not p.exists():
            return reply("Questo file non esiste più.", kind="warn")
        if IS_WINDOWS:
            os.startfile(str(p))
        return reply(f"Ho aperto «{p.name}».", kind="ok") | {"silent": True}

    def act_open_vault(self) -> dict:
        return self.act_open_location(str(self.memory.root))

    def act_open_tool(self, tool: str) -> dict:
        if system.open_windows_tool(tool):
            return reply("Fatto, l'ho aperto.", kind="ok") | {"silent": True}
        return reply("Questa funzione è disponibile solo su Windows.", kind="warn")

    def act_open_url(self, url: str, force: bool = False) -> dict:
        if force:
            browser.open_in_browser(browser.normalize_url(url))
            return reply("Ok, l'ho aperto. Non inserire password o dati della carta.", kind="warn")
        return self.do_open_site(url)

    def act_organize_apply(self, plan: str) -> dict:
        data = self._take_plan(plan, "organize")
        folders = [Path(f) for f in data["folders"]]
        roots = self.roots()
        if not all(files.is_allowed(f, roots) for f in folders):
            raise PermissionError("Questa cartella non la tocco.")
        items = [i for i in data["items"] if files.is_allowed(Path(i["dest"]), roots)]
        where = _folder_names(folders)
        summary = f"Ho messo in ordine {where}: {len(items)} file divisi per argomento"
        action_id, moved = files.apply_plan(self.log, folders, items, summary)
        self.reindex_moves(action_id)
        return reply(f"Fatto! Ho sistemato {moved} file di {where} per argomento.", self._undo_block(action_id), kind="ok")

    def act_dup_apply(self, plan: str) -> dict:
        data = self._take_plan(plan, "duplicates")
        return self._quarantine([Path(p) for p in data["paths"]], "Ho tolto i file doppi")

    def act_quarantine_apply(self, plan: str) -> dict:
        data = self._take_plan(plan, "quarantine")
        return self._quarantine([Path(p) for p in data["paths"]], data["reason"])

    def act_quarantine_file(self, path: str) -> dict:
        return self._quarantine([Path(path)], "Ho messo da parte un file sospetto")

    def _quarantine(self, paths: list[Path], reason: str) -> dict:
        roots = self.roots()
        safe = [p for p in paths if p.exists() and files.is_allowed(p, roots)]
        if not safe:
            return reply("Non c'è più niente da spostare (i file sono già stati spostati o eliminati).", kind="warn")
        action_id, moved, freed = files.move_to_quarantine(self.log, safe, reason)
        self.reindex_moves(action_id)
        return reply(
            f"Fatto: {moved} file messi da parte, {files.human_size(freed)} liberati da dove erano. "
            "Restano in un'area sicura per 30 giorni, poi vanno nel Cestino.",
            self._undo_block(action_id), kind="ok")

    def reindex_moves(self, action_id: int | None) -> None:
        self.index.apply_moves(self.log.moves(action_id), keep_under=self.roots())

    def _undo_block(self, action_id: int | None) -> dict | None:
        if not action_id:
            return None
        return {"type": "buttons", "buttons": [btn("Annulla", "undo", {"id": action_id})]}

    def act_undo(self, id: int) -> dict:
        if self.guard:
            self.guard.ignore(self.log.paths_restored_by(int(id)))
        moves = self.log.moves(int(id))  # read first: a partial undo keeps only the failed moves
        restored, problems = self.log.undo(int(id))
        if not problems:
            self.news.drop_action(int(id))
        back = [(dst, src) for src, dst in moves if not Path(dst).exists()]
        self.index.apply_moves(back, keep_under=self.roots())
        text = f"Annullato: ho rimesso a posto {restored} file."
        if problems:
            text += " Alcuni non li ho potuti ripristinare: " + "; ".join(problems[:5])
        return reply(text, kind="ok" if not problems else "warn")

    def act_close_program(self, name: str) -> dict:
        closed, stubborn = system.close_program(name)
        if not closed:
            return reply("Il programma era già chiuso.")
        if stubborn:
            return reply("Il programma non voleva chiudersi, l'ho fermato con decisione.", kind="warn")
        return reply("Programma chiuso.", kind="ok")

    def act_defender_scan(self, path: str) -> dict:
        result = security.defender_scan(Path(path))
        return reply(result["text"], kind="error" if result.get("threat") else "ok" if result["ok"] else "warn")

    def act_write(self, text: str, mode: str = "correggi") -> dict:
        if mode not in writing.PROMPTS:
            raise ValueError("Modalità non valida.")
        text = text.strip()
        if not text:
            raise ValueError("Il testo è vuoto.")
        result = writing.rewrite(self.llm, text, mode)
        block = {"type": "compare", "label": writing.MODE_LABELS[mode], "result": result}
        if mode in ("correggi", "formale", "semplifica"):
            block["diff_html"] = writing.diff_html(text, result)
        return reply("Ecco qui:", block, {"type": "buttons", "buttons": [
            btn("Salva come nota", "save_note", {"title": text[:40], "text": result}),
        ]})

    def act_save_note(self, title: str, text: str) -> dict:
        path = self.memory.save_note(title, text)
        return reply(f"Salvato in «{path.name}».", {"type": "buttons", "buttons": [btn("Mostra", "open_location", {"path": str(path)})]}, kind="ok")

    # ---- correcting a document in place ---------------------------------------------------

    def do_correct_file(self, query: str) -> dict:
        results = [r for r in self.index.search(query) if Path(r["path"]).suffix.lower() in docfix.SUPPORTED]
        if not results:
            return reply(f"Non trovo documenti per «{query}» (Word, LibreOffice, PowerPoint, Markdown o testo). "
                         "Prova con un'altra parola del nome.", kind="warn")
        if len(results) == 1:
            return self.act_correct_file(results[0]["path"])
        items = [{"icon": "file", "title": r["name"], "subtitle": f"{r['folder']} · {r['modified']}",
                  "buttons": [btn("Correggi questo", "correct_file", {"path": r["path"]}, style="primary")]}
                 for r in results[:5]]
        return reply("Quale documento correggo?", {"type": "list", "items": items})

    def act_correct_file(self, path: str) -> dict:
        p = Path(path)
        if not p.is_file() or not files.is_allowed(p, self.roots()):
            raise PermissionError("Posso correggere solo documenti delle tue cartelle personali.")
        if p.stat().st_size > 10 * 1024 * 1024:
            raise PermissionError("Il documento è troppo grande per correggerlo qui (più di 10 MB).")
        self.llm.ensure_running()
        concepts: list[dict] = []
        new_bytes, changes = docfix.correct_file(p, self._fix, concepts=concepts)
        if not changes:
            return reply(f"Ho riletto «{p.name}»: non ho trovato errori da correggere.", kind="ok")
        pid = self._plan("docfix", path=str(p), data=new_bytes, mtime=p.stat().st_mtime)
        shown = changes[:8]
        block = {"type": "changes", "title": f"{len(changes)} paragrafi da correggere",
                 "items": [writing.diff_html(before, after) for before, after in shown]}
        more = f" (te ne mostro {len(shown)})" if len(changes) > len(shown) else ""
        return reply(
            f"Ecco le correzioni per «{p.name}»{more}. Se il file è aperto in un programma che non lo ricarica da solo "
            "(Word, LibreOffice, PowerPoint), chiudilo prima di applicarle: tengo una copia dell'originale, quindi "
            "puoi sempre annullare.",
            block, self._concept_items(concepts) if concepts else None,
            {"type": "buttons", "buttons": [btn("Applica le correzioni al file", "apply_file_fix", {"plan": pid}, style="primary"),
                                            btn("Apri il file", "open_file", {"path": str(p)})]},
        )

    def act_apply_file_fix(self, plan: str) -> dict:
        data = self._take_plan(plan, "docfix")
        p = Path(data["path"])
        if not p.exists() or abs(p.stat().st_mtime - data["mtime"]) > 1:
            return reply("Il file è cambiato da quando l'ho letto: chiedimi di nuovo di correggerlo.", kind="warn")
        batch = self.log.begin("docfix", f"Ho corretto gli errori in «{p.name}»")
        try:
            batch.replace_file(p, data["data"])
        except PermissionError:
            return reply(f"Non riesco a scrivere «{p.name}»: probabilmente è aperto in un programma. Chiudilo e riprova.",
                         {"type": "buttons", "buttons": [btn("Riprova", "correct_file", {"path": str(p)})]}, kind="warn")
        action_id = batch.commit()
        return reply(f"Fatto: ho corretto «{p.name}» direttamente nel file.",
                     {"type": "buttons", "buttons": [btn("Apri il file", "open_file", {"path": str(p)}, style="primary"),
                                                     btn("Annulla", "undo", {"id": action_id})]}, kind="ok")

    # ---- Google Drive & the bridge to the other AI ---------------------------------------

    def _drive_needed(self) -> dict:
        if not self.google.configured:
            return reply("Il collegamento a Google Drive non è ancora attivo in questa versione di Mingo.", kind="warn")
        return reply("Prima devo collegarmi al tuo Google Drive (una volta sola).",
                     {"type": "buttons", "buttons": [btn("Collega Google Drive", "google_connect", style="primary")]}, kind="warn")

    def do_drive_upload(self, query: str) -> dict:
        if not self.google.connected:
            return self._drive_needed()
        results = self.index.search(query)
        if not results:
            return reply(f"Non trovo file per «{query}». Prova con un'altra parola del nome.", kind="warn")
        items = [{"title": r["name"], "subtitle": f"{r['folder']} · {r['size']}",
                  "buttons": [btn("Carica su Drive", "drive_upload", {"path": r["path"]}, style="primary")]}
                 for r in results[:5]]
        return reply("Quale carico nella cartella «Mingo» del tuo Drive?", {"type": "list", "items": items})

    def upload_to_drive(self, path: Path) -> dict:
        if not path.is_file() or not files.is_allowed(path, self.roots()):
            raise PermissionError("Posso caricare solo file delle tue cartelle personali.")
        if path.stat().st_size > 2 * 1024**3:
            raise PermissionError("Il file è più grande di 2 GB: meglio caricarlo a mano.")
        info = self.drive.upload(path)
        log.info("uploaded %s to Drive", path.name)
        return info

    def act_drive_upload(self, path: str) -> dict:
        if not self.google.connected:
            return self._drive_needed()
        try:
            info = self.upload_to_drive(Path(path))
        except NotConnected:
            return self._drive_needed()
        except GoogleError as exc:
            return reply(f"Drive non ha accettato il file: {exc}", kind="error")
        buttons = [btn("Apri su Drive", "open_url", {"url": info["webViewLink"]})] if info.get("webViewLink") else []
        return reply(f"Fatto: «{info.get('name', Path(path).name)}» è nella cartella «Mingo» del tuo Drive.",
                     {"type": "buttons", "buttons": buttons}, kind="ok")

    def do_send_to_phone(self, text: str) -> dict:
        if not self.google.connected:
            return self._drive_needed()
        self.bridge.send("phone", "note", text)
        return reply(f"Mandato al telefono: «{text}». Lo vedrà appena si collega.", kind="ok")

    def act_google_connect(self, quiet: bool = False) -> dict:
        if not self.google.configured:
            return self._drive_needed()
        self.google.start_connect()
        if quiet:
            return {"text": "", "blocks": [], "silent": True}
        return reply("Ho aperto il browser: accedi con il tuo account Google e premi «Consenti». "
                     "Mingo vedrà solo i file che crea lui, non il resto del tuo Drive.", kind="ok")

    def act_google_disconnect(self, quiet: bool = False) -> dict:
        self.google.disconnect()
        self.drive.forget()
        if quiet:
            return {"text": "", "blocks": [], "silent": True}
        return reply("Ho scollegato Google Drive.", kind="ok")

    def act_download_model(self) -> dict:
        self.llm.download.start()
        return reply("Sto scaricando il cervello IA. Puoi continuare a usarmi nel frattempo.",
                     {"type": "progress", "engine": "llm"}, kind="ok")

    def act_download_voice(self) -> dict:
        self.whisper.download.start()
        return reply("Riprovo a scaricare la voce.", {"type": "progress", "engine": "voice"})
