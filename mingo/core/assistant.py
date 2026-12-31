import inspect
import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from mingo.understanding import addons, catalog, classifier, context, learned, problems, router, windows_kb
from mingo.engines import machine
from mingo import packages
from mingo.desktop import appearance
from mingo.desktop import winsys
from mingo.audio.dictation import Dictation
from mingo.core.actions import ActionLog
from mingo.core.answer import HELP_EXAMPLES, btn, count, reply, settings_btn, titled, together, undo_block
from mingo.engines.background import News
from mingo.cloud.bridge import Bridge
from mingo.cloud.google import Drive, GoogleAccount
from mingo.core.config import IS_WINDOWS, IS_MACOS, LLM_MODELS, VOICE_MODELS, Settings, data_dir, user_folders
from mingo.engines.engine import STOP, EngineUnavailable, Stopped
from mingo.tools.browser import network_problem
from mingo.engines.llm import LocalLLM, unavailable_message
from mingo.core.memory import Memory
from mingo.tools import browser, files, fixit, howto, italian, pcdo, system
from mingo.audio import speech
from mingo.audio.ambient import SAID, THINKS, example, finished, request
from mingo.audio.speech import Speaker
from mingo.audio.voice import Parakeet, Recorder, Whisper, clean_transcript, voice_message, wav_seconds

log = logging.getLogger(__name__)

# the home's tiles, each with the package that answers it: a package switched off hides its tiles
QUICK_TASKS = [
    {"icon": "search", "label": "Trova un file", "hint": "anche se ricordi solo una parola", "text": "trova ", "package": "files"},
    {"icon": "tidy", "label": "Metti in ordine i file", "hint": "Download, Desktop e Documenti, per argomento", "text": "metti in ordine download, desktop e documenti", "package": "files"},
    {"icon": "gauge", "label": "Il PC è lento?", "hint": "cosa pesa e come velocizzarlo", "text": "il pc è lento", "package": "pc"},
    {"icon": "disk", "label": "Libera spazio", "hint": "file grandi e vecchi installer", "text": "libera spazio", "package": "files"},
    {"icon": "copy", "label": "File doppi", "hint": "copie identiche da togliere", "text": "trova i file doppi", "package": "files"},
    {"icon": "pen", "label": "Correggi un testo o un file", "hint": "anche dentro un documento Word", "text": "correggi un testo", "package": "documents"},
    {"icon": "shield", "label": "Controlla i download", "hint": "file sospetti e virus", "text": "controlla i download", "package": "security"},
    {"icon": "cloud", "label": "Carica su Drive", "hint": "nella cartella Mingo del tuo Drive", "text": "carica su drive ", "package": "phone"},
]

# «riprova», «l'ho chiuso, riprova», «prova di nuovo», «rifallo»: the last request again (Assistant._answer)
RETRY = re.compile(r"(?:(?:ok|okay|dai|ecco|ora|adesso|fatto|si|sì|mingo|(?:l'?\s?|lo |la )?ho chiuso(?: \w+){0,2})[ ,.!]+)*"
                   r"(?:ri ?prova(?:ci|re)?|prova (?:di nuovo|ancora)|ritenta|rifallo|rifai|fallo (?:di nuovo|ancora)|"
                   r"ancora una volta|di nuovo)(?:[ ,]+(?:ora|adesso|pure|dai|per favore|grazie|mingo))*")
# «no, fallo tu», «puoi farlo tu?», «fammelo da solo»: after an answer in words, the request before is to be done
# (the user, 2026-12-20: Mingo explained how to group the .md files by hand, then «non posso fare azioni sul PC»)
DO_IT = re.compile(r"\b(?:fallo|falla|falli|fammelo|fammela|fammeli|pensaci|farlo|farla|lo fai|la fai)\b.*"
                   r"\b(?:tu|da solo|da sola|al posto mio|per me)\b")
# «no, cancellalo», «ho cambiato idea, togli», «rimettili com'erano»: right after something Mingo did it is its «Annulla».
# Read on the request already made an order («me lo cancelli?» → «cancellamelo»). «Lascia stare», «non segnarlo» (`leave`)
# too, but after «La annullo?» they say no
_NO = r"(?:no|si|anzi|ma|aspetta|scusa|ok|ho sbagliato|mi sono sbagliat[oa]|ho cambiato idea|ci ho ripensato)"
UNDO_IT = re.compile(rf"(?:{_NO}[ ,.!]+)*(?:"
                     r"(?:annulla|cancella|elimina|togli|leva|disfa)(?:l[oaie]|mel[oaie])?(?: tutto)?|torna indietro|"
                     r"(?:annulla|cancella|elimina|togli|leva|disfa) (?:quello|cio|quel) che hai (?:appena )?\w+|"
                     r"(?:(?:rimetti|lascia|riporta|torna)(?:l[oaie]|mel[oaie])?(?: tutto)? )?(?:(?:a )?com'?era(?:no)?|come prima|dov'?era(?:no)?)(?: prima)?|"
                     r"rimetti(?:l[oaie]|mel[oaie])?(?: tutto)? (?:a posto|in agenda)|rimetti(?:l[oaie]|mel[oaie])|"
                     r"(?P<leave>non (?:l[oaie] )?(?:segnar|metter|salvar|scriver|far|spostar)(?:l[oaie]|e)|lascia (?:stare|perdere)|anzi no))"
                     rf"(?:[ ,.]+(?:{_NO}|non (?:mi )?serve(?: piu)?|grazie|pure))*")
ASKED_MINUTES = 10  # what Mingo asked («in quale cartella?»): the answer is expected soon after, not an hour later


# The island's microphone listens until you press it again: a pause to think never cuts what you say (measured in
# packaging/voice_scenarios.py: any automatic end cut long requests). Only safety nets: nobody talks for 15 s,
# a minute of silence after you spoke (you forgot it on), 3 minutes in all.
VOICE_LISTENING = "Ti ascolto…"
VOICE_WAIT = "Un attimo…"  # until the microphone really listens: what is said before is lost
VOICE_THINKING = "Ci penso…"
VOICE_ANSWER = 7  # seconds: Mingo has asked something aloud, and listens by itself for the answer to begin
ISLAND_REST = (2, 6)  # seconds the island stays after the last word: (nothing to press, a button or «Leggi tutto»)
VOICE_SHORT = 3  # seconds, with the air around it: an answer up to here is understood together with the question
VOICE_ANSWERS = 6  # … so many times in a row: with a television on, the talk would never end
VOICE_PATIENCE = 1.5  # seconds without an answer, and Mingo says one of these: who spoke knows it was heard
VOICE_MEANWHILE = ("Un momento.", "Vediamo.", "Ci penso.")  # always true, whatever it is doing
ISLAND_LISTEN = {"max_seconds": 180, "silence_after_speech": 60, "wait_for_speech": 15}


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[_•→]", " ", re.sub(r"[*#`]", "", text)).split())  # «**Dentista**, domani»: no space left behind


def spoken(text: str) -> str:
    """The first sentences of an answer, without lists and symbols, and the question it ends with: what Mingo says aloud."""
    lines = [re.split(r"(?<=[.!?])\s+", line) for line in map(_plain, text.split("\n")) if line] or [[""]]
    return " ".join(lines[0][:2] + (lines[-1][-1:] if len(lines) > 1 and lines[-1][-1].endswith("?") else []))


# «Spengo il PC?» › «sì vai», «no aspetta»: only an answer that says nothing else
YES = re.compile(r"(?:si|sì|vai|fallo|procedi|certo)(?:,? (?:vai|fallo|pure|grazie|procedi))*")
NO = re.compile(r"(?:no,? )*(?:aspetta|fermo|fermati|no)(?:,? (?:aspetta|fermo|no))*"
                r"(?:,? non (?:farlo|lo fare|spegnere|riavviare|svuotare|spegnerlo|riavviarlo))?")


def island_buttons(blocks: list) -> list[dict]:
    """The buttons of an answer that are pressed in the island: its main ones, or all of them when none is, if they are
    one or two. Not those that ask to be sure («confirm»): the chat does it."""
    every = [b for block in blocks for b in block.get("buttons", []) if not b.get("confirm")]
    main = [b for b in every if b.get("style") in ("primary", "danger")] or every
    return main if len(main) <= 2 else []


def _more(text: str, blocks: list, shown: str, buttons: list[dict]) -> bool:
    """Is there more in the answer than what the island shows of it («Leggi tutto»)?"""
    return shown != _plain(text) or any(b not in buttons for block in blocks for b in block.get("buttons", [block]))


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
        self.visual_activity = appearance.Activity()
        self.memory = memory or Memory()
        self.log = log or ActionLog()
        self.llm = self._new_llm()
        self.whisper = self._new_whisper()  # the dictation into other programs and the lessons
        self.ears = Parakeet()  # what you say to Mingo (its microphone)
        self._voice_upgrading = False
        self.recorder = Recorder()
        self.dictation = Dictation(self.recorder, lambda: self.whisper, winsys.type_text, winsys.backspace,
                                   self._on_dictation_change)
        self.foreground = winsys.ForegroundTracker()  # started by the desktop app
        self.voice_mode = False  # a request said aloud from the island: the answer is spoken and short
        self.from_voice = False  # a request said into the microphone (island or chat): written by the recogniser
        self.voice_state = ""  # "listening", "thinking" while a voice turn runs
        self.voice_words = ""  # the words understood until now, shown in the island also while it thinks about them
        self.by_ear = False  # listening through the ear that is always open (hear): it must not close now
        self._turn = threading.RLock()  # one voice turn at a time, also when «Hey Mingo» and a click come together
        self._ear_at = self._ear_skip = 0.0  # time.monotonic(): its last words, and until when they are of a dropped phrase
        self._answers = 0  # how many answers in a row Mingo has listened to by itself
        self._meanwhiles = 0  # how many times it said that the answer was coming
        self.island_message: tuple[str, str, float] | None = None  # (text, kind, until): shown in the island
        self.island_question: dict | None = None  # a question in the island with its buttons (island_ask)
        # server.py gives these: is the island (or only the dot of who listens) on the screen? Can it show a question,
        # or is the chat open over it?
        self.sign_shown = self.island_free = lambda: False
        self.last_answer: dict | None = None  # the whole answer to the last request said aloud: «Leggi tutto»
        self.last_files: list[str] = []  # the files of the last answer, for "aprilo", "il secondo"
        self.waiting: dict | None = None  # the one button the last answer asks to press: «sì vai», «no aspetta»
        # the detail the last answer asked for («in quale cartella sono?», «la città?»): the next message may be it
        self.asked: dict | None = None
        self.undo_button: dict | None = None  # the «Annulla» of what the last answer did: «no, cancellalo»
        self._to_undo: dict | None = None  # … the one before, while the next request is understood
        self._set: str | None = None  # the action on the PC just done: «ancora», «un filo di meno»
        self.shown: list = []  # the blocks of an answer that asked to choose («Quale sposto?»): «la seconda» is one of them
        self.request = ""  # the last request in the person's own words: an action may get it written whole by the AI
        self._learnt_now = ""  # the words of a request whose reading was just learnt from the AI: a «no» forgets it
        self._read_for = None  # the AI server that has read the list of actions ahead (_read_ahead)
        self.understood_as = ""  # a request written whole with the conversation («e domani?» → the weather tomorrow)
        # the conversation so far (last exchanges, files that came up): «correggilo», «quello di prima». Only in
        # memory; the chat's bin forgets it (act_clear_context)
        self.conversation = context.Conversation()
        self._did = ""  # what the last request was understood as
        self.recent: deque[str] = deque(maxlen=3)  # the last requests: the add-ons read them («e in Word?»)
        self.last_request = ""  # what «riprova» asks again
        self.on_dictation = lambda active: None  # the tray icon turns red while dictating
        self.speaker = Speaker()
        self.speaker.voice = appearance.normalize(self.settings.appearance)["voice"]
        self.google = GoogleAccount()
        self.drive = Drive(self.google)
        self.bridge = Bridge(self, self.drive)
        self.events = EventBus()
        self.news = News()
        self.index = files.FileIndex(self.roots)
        self.plans: dict[str, dict] = {}
        self.notify = lambda title, text: None
        self.throttled = lambda key, every: False  # app.py gives the background's: remembered across restarts
        self.state: dict = {}  # each package keeps its own things here, under its NAME

    def start_background(self) -> None:
        # the file index is rebuilt by the files package's index_refresh job, once Windows has finished starting
        threading.Thread(target=files.empty_old_quarantine, daemon=True).start()
        threading.Thread(target=self._watch_files, name="file-watch-start", daemon=True).start()
        # the Italian dictionary takes about half a second to load: done now, not at the first request
        threading.Thread(target=italian._hunspell, name="dictionary", daemon=True).start()
        for p in packages.on(self):
            if hasattr(p, "start"):
                p.start(self)

    def _watch_files(self) -> None:
        """From now on every file added, deleted, moved or changed is in the index at once. What changed while
        Mingo was off: a quick full scan first, if it is quick on this PC (here a fraction of a second)."""
        quick = self.index.build_seconds is not None and self.index.build_seconds < 5
        if self.index.watch() and quick and self.index.is_stale(max_age=60):
            self.index.build()

    def roots(self) -> list[Path]:
        extra = list(self.settings.extra_folders) + [str(p) for p in self.memory.places().values()]
        return files.allowed_roots(extra)

    def settings_view(self) -> dict:
        s = self.settings
        items = [{"key": k, "label": label, "value": s.job(k)} for p in packages.on(self) for k, label in p.SETTINGS.items()]
        if winsys.exe_command():
            items.append({"key": "autostart", "label": "Avvia Mingo quando accendi il PC", "value": winsys.autostart_enabled()})
        items.append({"key": "speak_replies", "label": "Leggi le risposte ad alta voce", "value": s.speak_replies,
                      "disabled": not self.speaker.available})
        items.append({"key": "voice_stop_at_pause", "value": s.voice_stop_at_pause,
                      "label": "Quando smetto di parlare, manda quello che ho detto (spento: premo io di nuovo il microfono)"})
        items.append({"key": "ai_correction", "label": "Correzione anche con l'IA (trova più errori, ma può sbagliare)",
                      "value": s.ai_correction})
        items.append({"key": "island_autohide", "label": "Nascondi l'isola: compare portando il mouse in alto",
                      "value": s.island_autohide})
        phone_on = any(p.NAME == "phone" for p in packages.on(self))  # «Collega» is the phone package's
        calendar = self.tool("calendar_status")  # the agenda's (everyday package): Google or Outlook
        return {"items": items, "memory": str(self.memory.root), "google": self.google_status() if phone_on else None,
                "calendar": calendar(self) if calendar else None,
                "performance": self.performance_view(), "packages": self.packages_view(),
                "voices": [{"name": name, "like": how[0]} for name, how in speech.VOICES.items()] if self.speaker.natural.usable() else [],
                "appearance": appearance.normalize(s.appearance)}

    def set_appearance(self, values: dict) -> dict:
        values = appearance.validate(values)
        self.settings.appearance = values
        self.settings.save()
        self.speaker.voice = values["voice"]
        self.start_natural_voice()
        return values

    def packages_view(self) -> list[dict]:
        """For Impostazioni → Pacchetti: each package, on or off, what it is for, its groups (switch: «package:<name>»)."""
        on = set(packages.on(self))
        return [{"key": f"package:{p.NAME}", "title": p.TITLE, "on": p in on, "examples": p.EXAMPLES[:3],
                 "groups": list(dict.fromkeys(e["group"] for e in getattr(p, "PROBLEMS", []) if e.get("group")))}
                for p in packages.ALL]

    # ---- how much of the PC Mingo uses (mingo/engines/machine.py) ---------------------------

    def _new_llm(self) -> LocalLLM:
        llm = LocalLLM(self.settings)
        llm.on_slow, llm.always = self._brain_too_slow, self._always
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
        if s.voice_choice:
            notes.append("La voce più precisa era lenta su questo PC: uso una più veloce.")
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
        busy = self.live_status() or self.dictation.active or self.recorder.active
        if old_voice.model["file"] != self.settings.voice_model["file"] and not busy:
            self.whisper = self._new_whisper()
            threading.Thread(target=old_voice.stop, daemon=True).start()
        self.start_brain_upgrade()
        self.start_voice_upgrade()

    def start_ears(self) -> None:
        """At the start: the recogniser on the PC is loaded now, ready for the first word; who already talks to Mingo
        without it gets it in the background (Whisper understands meanwhile)."""
        if self.ears.ready():
            def warm():
                try:
                    self.ears.warm()
                except EngineUnavailable:
                    pass  # the microphone says what is wrong when pressed
            threading.Thread(target=warm, name="parakeet-warm", daemon=True).start()
            return
        if self.whisper.usable_model() is None or shutil.disk_usage(data_dir()).free < 2 * 1024**3:
            return
        self.ears.start_download()

    def start_natural_voice(self) -> None:
        """Who has the answers read aloud, or talks to Mingo from afar (a spoken request always gets a spoken answer), gets
        the natural voice, downloaded once in the background."""
        shutil.rmtree(data_dir() / "models" / "piper", ignore_errors=True)  # Paola, the voice of before: 60 MB of no use
        speaks = self.settings.speak_replies or self.settings.job("always_listen")
        voice = self.speaker.voice
        if speaks and not self.speaker.natural.ready(voice) and self.speaker.natural.start_download(voice):
            self.news.add("mic", f"Ho una voce mia, più naturale: la scarico una volta sola (circa "
                                 f"{speech.SUPERTONIC['size'] if len(speech.VOICES[voice]) == 2 else speech.KLEIN['size']}) e "
                                 "finché non arriva leggo con un'altra.", key="natural_voice")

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
                    "l'italiano e corregge anche i concetti difficili. Intanto uso quella di prima, poi passo da solo alla nuova.")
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
        if key in s.jobs or any(key in p.SETTINGS for p in packages.ALL):
            s.jobs[key] = bool(value)
            for p in packages.on(self):  # the package whose guard this is starts or stops it
                if key in p.SETTINGS and hasattr(p, "start"):
                    p.start(self)
        elif key.startswith("package:") and any(p.NAME == key[8:] for p in packages.ALL):
            s.packages[key[8:]] = bool(value)  # takes effect at the next start of Mingo
        elif key == "autostart":
            winsys.set_autostart(bool(value))
        elif key == "ai_correction":
            s.ai_correction = bool(value)
        elif key == "island_autohide":
            s.island_autohide = bool(value)
        elif key == "voice_stop_at_pause":
            s.voice_stop_at_pause = bool(value)
        elif key == "speak_replies":
            s.speak_replies = bool(value)
            if not value:
                self.speaker.stop()
        else:
            raise ValueError("Impostazione sconosciuta.")
        s.save()
        self.start_natural_voice()  # what was just turned on may speak
        return self.settings_view()

    def act_hear_voice(self) -> dict:
        """«Ascolta»: the voice chosen for Mingo says a line, also with the answers read aloud switched off."""
        voice = self.speaker.voice
        if not self.speaker.natural.ready(voice):  # another would be read instead
            self.speaker.natural.start_download(voice)
            return reply(f"Scarico la mia voce, una volta sola (circa {speech.KLEIN['size']}): riprova tra qualche minuto.")
        self.speaker.say(self.sir(f"Buongiorno! Questa è la voce di {voice}. Come posso aiutarti oggi?"))
        return reply(f"Questa è la voce di **{voice}**, {speech.VOICES[voice][0]}.")

    # ---- quick bar home & voice ------------------------------------------------

    def home(self) -> dict:
        news = self.news.recent()
        in_news = {b["args"].get("id") for n in news for b in n.get("buttons", []) if b.get("action") == "undo"}
        on = {p.NAME for p in packages.on(self)}
        return {
            "tasks": [t for t in QUICK_TASKS if t["package"] in on and (t["package"] != "phone" or self.google.connected)],
            "news": news,
            "actions": [a for a in self.log.recent(4) if not a["undone"] and a["id"] not in in_news][:3],
            "llm": self.llm.status(),
            "voice": self.whisper.status(),
            "dictation": self.dictation.active,
            "live": self.live_status(),
            "live_fix": self.live_fix_status(),
            "listening": self.listening(),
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
        if self.settings.voice_choice:
            text = (f"Su questo PC la voce precisa era lenta: scarico una più veloce (circa {size}). "
                    "Intanto continuo con quella di prima.")
        else:
            text = (f"Sto scaricando una voce più precisa (circa {size}). "
                    "Intanto uso quella di prima: quando ha finito passo da solo alla nuova.")
        self.news.add("mic", text, key="voice_upgrade")

    def _check_voice_speed(self) -> None:
        """Measured, not guessed: if the voice is too slow on this PC, Mingo moves one step lighter
        (turbo › medium › small)."""
        now = next((k for k, m in VOICE_MODELS.items() if m["file"] == self.whisper.model["file"]), None)
        lighter = {"turbo": "medium", "medium": "small"}.get(now)
        if not lighter or not self.whisper.too_slow():
            return
        log.info("voice %s too slow here (%s s per phrase): switching to %s", now, list(self.whisper.recent), lighter)
        self.whisper.stop()
        self.settings.voice_model, self.settings.voice_choice = dict(VOICE_MODELS[lighter]), lighter
        self.settings.save()
        self.whisper = Whisper(self.settings.voice_model)
        self.start_voice_upgrade()

    def listen(self, quick: bool = False, wait: float | None = None) -> dict:
        """One phrase from the microphone, as text. It ends when you stop talking («Quando smetto di parlare…» in the
        settings; off: when you press the microphone again). quick: from the island, the recogniser answers faster.
        wait: seconds for the first word, then it closes."""
        if self.live_status():
            return {"error": "Il microfono sta trascrivendo la lezione: scrivimi pure la domanda, oppure ferma la trascrizione."}
        if self.dictation.active:
            return {"error": "Sto scrivendo sotto dettatura: premi Ctrl+Alt+D (o di' «fine dettatura») per fermarla."}
        ears = self.ears.ready()
        if not ears:  # the new recogniser comes once; Whisper understands meanwhile, if it is on the PC
            self.ears.start_download()
            if self.whisper.status()["state"] in ("missing", "download"):
                return {"error": voice_message("missing", self.ears.model["size"]), "downloading": True, "progress": "ears"}
            self.start_voice_upgrade()
        self.warm_ai()  # while the person speaks
        if self._voice_upgrading and not self.whisper.upgrade_pending():
            self._voice_upgrading = False
            self.news.add("mic", "Fatto: ora uso la voce veloce, ti rispondo prima." if self.settings.voice_choice
                          else "Fatto: ora uso la voce nuova, capisco meglio quello che dici.", key="voice_upgrade")

        # «sì» alone is too little sound to tell the language («Yeah»): the recogniser hears Mingo's question before it.
        # On 144 short answers in 8 voices 139 right, 113 without (2026-12-25)
        asked = self.speaker.just_said() if wait and ears else b""

        def understand(wav: bytes, live: bool = False) -> str:
            if not ears:
                return self.whisper.transcribe(wav, fast=quick or live, live=live)
            words = "" if asked and wav_seconds(wav) < VOICE_SHORT else self.ears.transcribe(wav)
            # one or two words may come in another language, «See» for «sì»: after a question of Mingo's, or an example in
            # Italian, 298 single words of 429 are right and not 133. A longer phrase is better alone (2026-12-26)
            if len(words.split()) <= 2:
                again = self.ears.transcribe(wav, asked or example())
                # half a word alone would show up in Cyrillic
                words = again or ("" if live else words or self.ears.transcribe(wav))
            called = "mingo" not in words.lower() and request(words)  # «Ehi Ringo, che ore sono?»: it knows its own name
            return clean_transcript(f"Ehi Mingo, {called[1]}" if called else words)

        self.voice_words, heard = "", threading.Event()
        threading.Thread(target=self._live_words, args=(heard, understand, self.ears.warm if ears else None),
                         name="live-words", daemon=True).start()
        try:
            try:
                how = {"max_seconds": 120} if self.settings.voice_stop_at_pause else ISLAND_LISTEN  # until it is pressed again
                wav = self.recorder.record(**(how | {"wait_for_speech": wait} if wait else how))
            finally:
                heard.set()
            if quick and self.recorder.cancelled:  # ■ pressed: nothing to understand, nothing to do
                return {"cancelled": True}
            if self.voice_state == "listening":
                self.voice_state = "thinking"  # the island says «Ci penso…» while the words are understood
            if not wav:
                return {"error": "Non ho sentito niente. Riprova parlando vicino al microfono."}
            text = understand(wav)
        except EngineUnavailable as exc:
            return {"error": voice_message(str(exc))}
        except OSError as exc:
            return {"error": f"Non sono riuscito a capire l'audio: {exc}"}
        if not ears:
            self._check_voice_speed()
        if not text:
            return {"error": "Non ho capito bene. Puoi ripetere?"}
        return {"text": text}

    LIVE_WORDS_MAX_SECONDS = 1.5  # a guess slower than this: no more for this phrase (it would delay the answer)

    def _live_words(self, heard: threading.Event, understand, warm=None) -> None:
        """While you speak, the words understood until now, written in the island and in the chat's box as they come
        (the user asked, 2026-12-03 and 2026-12-16). One guess at a time: when you stop, the recogniser is busy at
        most with one short guess; on a PC where a guess is slow, no more guesses for that phrase. heard: set when the
        recording ends. warm: loads Parakeet first, while you start talking (not counted as a slow guess); it is
        quick enough to read the whole phrase each time, Whisper only its last 10 seconds."""
        def listening() -> bool:
            return not heard.is_set() and not self.recorder.cancelled

        if warm:
            try:
                warm()
            except EngineUnavailable:
                return  # the final understanding says what is wrong
        while not heard.wait(0.5 if warm else 0.8) and listening():
            phrase = self.recorder.detector
            last = phrase and phrase.last
            wav = self.recorder.so_far(30 if warm else 10)
            if not wav:
                continue
            started = time.time()
            try:
                words = understand(wav, live=True)
            except (EngineUnavailable, OSError):
                return
            if listening() and words:
                self.voice_words = words
                if phrase and self.settings.voice_stop_at_pause:  # a finished question ends sooner, as for the ear (ambient.py)
                    phrase.silence_blocks = SAID if finished(words) and phrase.last == last else THINKS
            if time.time() - started > self.LIVE_WORDS_MAX_SECONDS:
                return

    def make_plan(self, kind: str, **data) -> str:
        now = time.time()
        self.plans = {k: v for k, v in self.plans.items() if now - v["ts"] < 3600}
        pid = uuid.uuid4().hex[:12]
        self.plans[pid] = {"kind": kind, "ts": now, **data}
        return pid

    def take_plan(self, pid: str, kind: str) -> dict:
        plan = self.plans.pop(pid, None)
        if not plan or plan["kind"] != kind:
            raise ValueError("Questa proposta è scaduta. Chiedimelo di nuovo e la rifaccio.")
        return plan

    def resolve_folder(self, label: str | None) -> Path:
        folders = user_folders()
        if label and label in folders:
            return folders[label]
        if label:
            p = Path(os.path.expandvars(os.path.expanduser(label)))
            if p.is_absolute():
                return p
        return folders["Download"]

    # ---- chat entry point -------------------------------------------------

    def handle(self, text: str, voice: bool = False) -> dict:
        with STOP.during():
            try:
                answer = self._handle(text, voice)
            except Stopped:
                answer = None
            if answer is None or STOP.asked() and answer.get("kind") != "ok":  # «ok»: already done when it was stopped, and it says so
                return reply("Va bene, mi sono fermato.") | {"stopped": True}
            return answer

    def _handle(self, text: str, voice: bool) -> dict:
        # «Spengo il PC?» › «sì vai» presses its button, «no aspetta» does not; only right after that answer
        self.request = text
        waiting, self.waiting = self.waiting, None
        if waiting and time.time() - waiting["at"] > ASKED_MINUTES * 60:  # «vai», hours after «Spengo il PC?»
            waiting = None
        done, self.undo_button = self.undo_button, None
        if done and time.time() - done["at"] > ASKED_MINUTES * 60:
            done = None
        self._to_undo = done
        shown, self.shown = self.shown, []
        said = router.normalize(text).strip(" !.,")
        undo = next(filter(None, (UNDO_IT.fullmatch(router.normalize(router.asking.as_order(router.clean(t))).strip(" !.,?"))
                                  for t in (self._without_reason(text) if waiting or done else (text,)))), None)
        # «Quale sposto?» › «la seconda», «il dentista»
        yes = waiting and ((context.AGREES if waiting["asks"] else YES).fullmatch(said) or context.says_again(said, waiting["text"]))
        pressed = waiting if yes else context.choice(text, shown)
        if undo and not pressed and done and not (done["asks"] and undo["leave"]):
            pressed = done  # «Segnato: dentista…» › «no, cancellalo»; «La annullo?» › «annulla», not «lascia stare»
        # «cancellalo» refuses only what was asked: not after «Ho creato nota.txt» [Apri]
        if waiting and not pressed and (NO.fullmatch(said) or waiting["asks"] and (undo or context.REFUSES.fullmatch(said))):
            return reply("Va bene, non lo faccio.", kind="ok")
        asked, self.asked = self.asked, None
        if asked and time.time() - asked.get("at", 0) > ASKED_MINUTES * 60:
            asked = None
        just_learnt, self._learnt_now = self._learnt_now, ""
        if just_learnt and re.match(r"no\b", said):  # «no, ti ho chiesto…» right after what the AI understood
            learned.unremember(just_learnt)
        self.from_voice = voice  # said into the microphone: the AI is told a word may be misheard
        self.understood_as = ""
        try:
            if pressed:
                log.info("the answer presses the button %s", pressed["action"])
                self._did, answer = pressed["action"], self.act(pressed["action"], pressed["args"])
            else:
                answer = asked and self._answer_to(asked, text)
                if not answer and voice and not self._was_asking() and context.noise(text) and router.route(text) is None:
                    self._did, answer = "", reply("Non ho capito bene. Puoi ripetere?")  # not a question for the AI
                answer = answer or self._answer(text)
        finally:
            self.from_voice = False
        ask = answer.pop("ask", None) if isinstance(answer, dict) else None
        back = answer.pop("back", None) if isinstance(answer, dict) else None  # what puts it back as it was, with no button to show
        self.asked = {**ask, "at": time.time()} if ask else None
        self.shown = answer.get("blocks", []) if context.asks(answer.get("text") or "") else []
        if self._did == "chat":
            self._read_ahead()
        every = [b for block in answer.get("blocks", []) for b in block.get("buttons", [])]
        buttons = [b for b in every if b.get("style") in ("primary", "danger") and not b.get("confirm")]  # a «confirm» needs its own yes
        undo = [back] if back else [b for b in every if b.get("label") in ("Annulla", "Rimettilo")]
        now = {"at": time.time(), "asks": context.wants_yes(answer.get("text") or ""), "text": answer.get("text") or ""}
        self.waiting = {**buttons[0], **now} if len(buttons) == 1 else None
        self.undo_button = {**undo[0], **now} if len(undo) == 1 else None
        self.conversation.add(self.understood_as or text, answer, self._did)  # whole: what the next one leans on
        return answer

    def _without_reason(self, text: str) -> list[str]:
        """What is asked without the reason said before or after it, then the whole: «lunedì non posso, spostala a martedì»,
        «toglimelo, fa troppo freddo»."""
        before = re.fullmatch(r"(.*\w.*)[,;:.!]\s+(\S[^,;:.!]*)[.!?\s]*", text, re.S)
        after = re.fullmatch(rf"\W*(?:(?:{context.AROUND}|no|s[iì]|ok|anzi)\W+)*({context.CHANGE_IT}[^,;:.!?]*)[,;:.!]\s+(.*\w.*)", text, re.S | re.I)
        said = [before[2]] if before and router.route(before[1]) is None else []
        return [*said, *([after[1]] if after and router.route(after[2]) is None else []), text]

    def _was_asking(self) -> bool:
        """Did the last answer ask for something?"""
        return not self.conversation.empty() and bool(self.conversation.turns) and self.conversation.turns[-1]["asks"]

    def _answer_to(self, asked: dict, text: str) -> dict | None:
        """The answer to what Mingo just asked («in quale cartella?» › «sul desktop», «la città?» › «Padova»): the
        action asked about goes on with it (its act_<action>, given `said`). None when the message is not that
        answer: it names nothing the action needs, or the rules read another request in it («riordina il desktop»).
        It is then understood as a new request."""
        if context.REFUSES.fullmatch(router.normalize(text)):  # also «annulla»: the question, not the last thing done
            return reply("Va bene, lascio stare.", kind="ok")
        said = router.route(text)
        if said is not None and said.name != asked.get("intent"):
            return None
        handler = getattr(self, f"act_{asked['action']}", None) or packages.find(self, f"act_{asked['action']}")
        if not handler:
            return None
        try:
            with self.visual_activity.show(asked["action"], asked.get("args", {})):
                answer = handler(**asked.get("args", {}), said=text)
        except (ValueError, PermissionError, FileNotFoundError) as exc:
            return reply(str(exc), kind="warn")
        except Exception:  # a broken answer must not stop the chat: the message is understood as usual
            log.exception("answer to %s failed", asked["action"])
            return None
        if answer is not None:
            log.info("the message answers what Mingo asked: %s", asked["action"])
            self._did = asked.get("intent") or asked["action"]
        return answer

    def _always(self) -> list[str]:
        """The AI's instructions that are the same at every request, the most used first (LocalLLM.always)."""
        return [catalog.CHOOSE + " /no_think", *(text for p in packages.on(self) for text in getattr(p, "INSTRUCTIONS", ())),
                catalog.THIS_PC + " /no_think", catalog.ARG + " /no_think", catalog.COMPLETE,
                catalog.system(catalog.available(self))]  # the very beginning of what _llm_route sends

    def _read_ahead(self) -> None:
        """While an answer is read, the AI reads the instructions it has never read on this PC and keeps them on the disk
        (LocalLLM.keep_read): about 45 s in all, once. Looked at once for each start of the AI server."""
        proc = getattr(self.llm, "proc", None)
        if proc is None or self._read_for is proc or self.llm.status()["state"] != "running":
            return
        self._read_for = proc

        def read():
            try:
                self.llm.keep_read()
            except Exception as exc:
                log.info("the AI did not read its instructions ahead: %s", type(exc).__name__)
        threading.Thread(target=read, name="ai-read-ahead", daemon=True).start()

    def _do_it(self, request: str, with_context: bool = False) -> dict:
        """«Fallo tu» after an answer in words: the request before is read again as something to do on the PC, this
        time never words; Mingo says it plainly when none of its actions does it."""
        intent = self._llm_route(request, with_context=with_context, act=True)
        if intent is None or intent.name == "chat":
            return reply("Questo non lo so ancora fare da solo: posso solo spiegarti come si fa.", kind="warn")
        checked = self._check_ai(request, intent)
        if isinstance(checked, dict):
            return checked  # the AI and the tiny model disagree: Mingo asks
        return self._run(checked, request)

    def _goes_on(self, text: str) -> bool:
        """A request that goes on from the conversation and alone says too little («e domani?», «ancora», «anche
        excel»), or puts right what was understood («no, intendevo il desktop»). Not one about a file of the
        conversation («correggilo»): the AI then says which file (_llm_route with the conversation). Only the big
        AI, as for choosing: the small one was never measured writing a request whole."""
        if self.conversation.empty() or not self.llm_if_ready() or not self.llm.status().get("chooses"):
            return False
        if context.corrects(text):
            return True
        if self.conversation.file_list() and context.refers(text):
            return False
        if context.FOLLOWS.search(text):  # «e anche il bluetooth»: alone too little, whatever the rules read in it
            return True
        if self._was_asking() and self.conversation.turns[-1]["did"] not in ("", "chat") and len(text.split()) < 9 \
                and router.route(text) is None:
            return True  # «dimmi i nomi» › «vacanze»
        return context.refers(text) and not context.stands_alone(text, router.route(text))

    def _complete(self, text: str) -> str:
        """The request written whole with the last exchanges (catalog.COMPLETE): «e domani?» after the weather in
        Rome → «che tempo fa a Roma domani?». "" when the AI did not answer or wrote it the same."""
        try:
            whole = self.llm.chat(catalog.COMPLETE, f"{self.conversation.describe()}\n\nNuova richiesta: «{text.strip()}»",
                                  max_tokens=60, temperature=0, start=catalog.COMPLETE_START, stop=['"'])
        except Exception:
            log.exception("AI could not complete %r", text[:80])
            return ""
        whole = whole.strip(" «»\n")
        return whole if whole and router.normalize(whole) != router.normalize(text) else ""

    def do_file_task(self, task: str, path: str, text: str = "") -> dict:
        """A request about a file of the conversation («correggilo», «convertilo in pdf», «leggimelo»): the AI said
        which file and what to do; here the package that does it is called with that exact file."""
        n = router.normalize(text)
        if task == "read":
            run = ("read_file", {"path": path, "summary": bool(re.search(r"riassum|in breve|di cosa parla", n)),
                                 "aloud": "alta voce" in n})
        elif task == "correct":
            run = ("correct_file", {"path": path})
        elif task == "outline":
            run = ("doc_ask", {"mode": "outline", "path": path})
        elif task == "convert":
            to = self.tool("target_format")
            target = to(text) if to else None
            if not target:
                return reply(f"In che formato converto «{Path(path).name}»? Per esempio: «in pdf» o «in Word».")
            run = ("convert_file", {"path": path, "to": target})
        elif task == "show":
            run = ("open_location", {"path": path})
        else:
            run = ("open_file", {"path": path})
        return self.act(*run)

    def act_clear_context(self) -> dict:
        """The chat's bin: the conversation is forgotten, «-lo» means nothing any more."""
        self.conversation.clear()
        self.last_files = []
        self.last_request = ""
        return reply("", kind="ok") | {"silent": True}

    def _answer(self, text: str) -> dict:
        try:
            quiz = packages.find(self, "do_quiz_answer")  # the study package's oral exam takes the answers first
            answer = quiz and quiz(text)  # inside the try: a stopped AI must not lock the chat
            if answer:
                return answer
            if self.last_request and RETRY.fullmatch(router.normalize(text).strip(" !.,?")):
                # «riprova» after an error (a file Word held, a page that did not answer): the last request again,
                # with its questions and confirmations, not the words «riprova» to understand
                again = self._answer(self.last_request)
                return {**again, "text": f"Riprovo: «{self.last_request}».\n\n{again.get('text', '')}".strip()}
            self.last_request = text
            self.recent.append(text)
            self._did = ""
            last = self.conversation.turns[-1] if not self.conversation.empty() and self.conversation.turns else None
            if last and len(text.split()) <= 10 and DO_IT.search(router.normalize(text)):
                if last.get("did") in ("chat", "howto") and self.llm_if_ready():  # Mingo explained: now it does it
                    return self._do_it(last["you"])
                if last.get("did") and last.get("did") != "dont_act":  # not «I cannot touch the PC» after doing it
                    return reply(f"L'ho già fatto qui sopra: {last['mingo'][:120]}\n\nSe intendevi un'altra cosa, "
                                 "dimmela con altre parole.")
            intent = router.route_followup(text, len(self.last_files)) if self.last_files else None
            again = last and last["did"] == "pc_do" and context.a_bit(text, self._set or "")  # «ancora», «un filo di meno»
            if again:
                return self._run(router.Intent("pc_do", {"action": again} | ({"bit": True} if again.startswith("bright") else {})), text)
            goes_on = intent is None and self.tool("goes_on")  # «cancella la piscina», «facciamo un'ora dopo»: a package knows of what
            for said in self._without_reason(text) if goes_on else ():
                intent = intent or goes_on(self, said, router.route(said))
            follows = goes_on and intent is None and self.tool("follows")  # the rules do not know: the AI
            meant = follows and follows(self, text, router.route(text))
            if meant:
                return self._run(meant, text)
            # «e domani?», «ancora», «no, intendevo il desktop»: written whole with the conversation, then understood
            # as if said so, by the rules first (the volume again is an order they know; the AI's list has no orders)
            if intent is None and self._goes_on(text):
                whole = self._complete(text)
                if whole:
                    log.info("request completed with the conversation")
                    read = self._to_undo and context.takes_back(text) and router.route(whole)
                    if read and read.name == last["did"]:  # «no, chiamala Ricette»: that folder instead of the one just made
                        self.act(self._to_undo["action"], self._to_undo["args"])
                    text = self.last_request = self.understood_as = whole
            # «spegni il bluetooth e poi accendi il wifi»: several requests, each understood on its own. Their «poi»,
            # «anche» join them and do not lean on the conversation; what is left may («apri word e anche l'altro»)
            many = router.route_many(text) if intent is None else []
            if many and not self.conversation.empty() and context.refers(router.asking.unjoined(text)):
                many = []
            # a request that leans on the conversation («correggilo», «quello di prima», «anche l'altro»): the AI
            # reads it with the conversation first; the rules alone would take the words and miss the «-lo»
            if intent is None and not many and not self.conversation.empty() and context.refers(text) \
                    and not context.stands_alone(text, router.route(text)) and self.llm_if_ready():
                intent = self._llm_route(text, with_context=True)
                if intent and intent.name == "chat":
                    intent = None  # the AI was not sure it is an action: the rules have their say
            # what the person taught with a button, or what the AI understood the last time: the same words
            learnt = intent is None and self._learnt(text)
            if learnt:
                self._learnt_now = text
                return self._run(learnt, text, {"type": "buttons", "buttons": [
                    btn("Non intendevo questo", "unlearn", {"text": text})]})
            if intent is None:
                if many:
                    return self._run_many(many, text)
                intent = router.route(text)
                # what is no longer as the person keeps it says what they mean («le app in basso si sono spostate»): surer
                # than any reading of the words. Not under an order the rules know, nor for a question to know
                look = self.tool("setting_said")
                theirs = look and (intent is None or intent.name in ("fix_pc", "put_back_settings")) and len(text.split()) <= 25 \
                    and look(self, text)
                if theirs:
                    log.info("request understood by a setting that changed")
                    return theirs
                # the keywords are a shortcut, not the understanding: unless what they found cannot be read another
                # way, the AI reads the whole request and chooses (what they found is one of its choices). Only the
                # big AI: with the small one (weak PCs) it gains little and makes wait, so the old way
                if not self._sure(text, intent) and self.llm_if_ready() and self.llm.status().get("chooses") and not (
                        intent is None and addons.registry().is_sure(addons.pick([text]))):
                    self._ai_picked = False
                    chosen = self._choose(text, intent)
                    if isinstance(chosen, dict):
                        return chosen  # a PC action only the AI saw: Mingo asks
                    if chosen is not None:
                        return self._other_thing(text, chosen) or self._learn(
                            text, chosen, self._run(chosen, text), self._ai_picked)
                doubt = intent and self._doubt(text, intent)  # no AI (or it did not answer): the old way
                if doubt:
                    return doubt
            if intent is None and self.llm_if_ready():
                if addons.registry().is_sure(addons.pick([text])):
                    # no script does it and it is surely a question for the AI («come blocco la prima riga in Excel»):
                    # straight to the answer with its add-ons, one AI call instead of two
                    intent = router.Intent("chat", confidence=0.6)
                else:
                    # the AI reads the whole request before the tiny model: «cosa c'è scritto in appunti» is the file,
                    # not the clipboard. The tiny model has its say only when the AI finds no action
                    ai = self._llm_route(text)
                    if ai and ai.name != "chat":
                        checked = self._check_ai(text, ai)
                        if isinstance(checked, dict):
                            return checked  # the AI and the tiny model disagree: Mingo asks
                        return self._other_thing(text, checked) or self._learn(
                            text, checked, self._run(checked, text), checked is ai)
                    else:
                        intent = self._guess(text) or ai
            if intent is None:
                intent = self._guess(text)  # no AI: the tiny model, then nothing
            if intent is None:
                log.info("request not understood")
                return self._not_understood(text)
            return self._other_thing(text, intent) or self._run(intent, text)
        except EngineUnavailable as exc:
            return self.llm_missing(str(exc))
        except PermissionError as exc:
            return reply(str(exc), kind="warn")
        except Exception as exc:
            if network_problem(exc):
                log.info("handling a request: no answer from the internet (%s)", type(exc).__name__)
                return reply(network_problem(exc), kind="warn")
            log.exception("handling %r failed", text[:80])
            return reply(f"Qualcosa è andato storto: {exc}", kind="error")

    # Not learnt from the AI: words written for this moment, an order for the PC (it never runs on the AI's word
    # alone), a file of the conversation
    NOT_LEARNT = {"chat", "pc_do", "dont_act", "file_task"}

    def _learn(self, text: str, intent: router.Intent, answer: dict, by_ai: bool) -> dict:
        """The AI understood the request and it went well: the same words next time run at once, without it.
        Not when it leant on the conversation («spostalo lì»: «-lo» is another file next time) nor when Mingo
        answered with a problem or a question back."""
        if by_ai and intent.name not in self.NOT_LEARNT and isinstance(answer, dict) \
                and answer.get("kind") not in ("error", "warn") and not context.refers(text) \
                and not any(isinstance(v, str) and Path(v).is_absolute() for v in intent.args.values()):
            try:
                learned.remember_intent(text, intent.name, intent.args)
                self._learnt_now = text
            except Exception:  # a broken file: Mingo did what was asked, it only does not learn
                log.exception("could not learn what the AI understood")
        return answer

    def _run(self, intent: router.Intent, text: str, *more: dict) -> dict:
        """Run what Mingo understood; `more` are blocks added under its answer."""
        log.info("request understood as %s", intent.name)  # the name only, never what was written
        STOP.check()
        self._did, self._set = intent.name, intent.args.get("action") if intent.name == "pc_do" else None
        handler = self.handler(intent.name)
        if not handler:
            off = packages.switched_off(self, f"do_{intent.name}")
            return reply(off, kind="warn") if off else self._not_understood(text)
        with self.visual_activity.show(intent.name, intent.args):
            answer = handler(**intent.args) if intent.name != "chat" else handler(text)
        if intent.name == "chat" and not router.to_know(text) and context.claims(answer.get("text") or "", text):
            log.info("the AI said in words that it did something: read again as an order")
            return self._do_it(text, with_context=True)
        if more and isinstance(answer, dict):
            answer["blocks"] = [*answer.get("blocks", []), *more]
        return answer

    def _run_many(self, intents: list[router.Intent], text: str) -> dict:
        """Several requests in one sentence (router.route_many): each in turn, their answers in one."""
        answers = [self._run(intent, text) for intent in intents]
        merged = together([{"text": a.get("text", ""), "blocks": a.get("blocks", []), "kind": a.get("kind", "info")}
                           for a in answers])
        for a in answers:  # what else an answer tells the window, the first one's when two say it
            merged = {**{k: v for k, v in a.items() if k not in ("text", "blocks", "kind", "back")}, **merged}
        return merged

    def handler(self, name: str):
        """do_<name> of the core or of a package that is on; None if there is none (or its package is off)."""
        return getattr(self, f"do_{name}", None) or packages.find(self, f"do_{name}")

    # the actions that can work on one file of the conversation, and how (do_file_task)
    FILE_TASKS = {"read_file": "read", "correct_file": "correct", "doc_correct": "correct", "doc_outline": "outline",
                  "convert_file": "convert", "open_file": "open", "find_file": "open", "where_is": "show"}

    def _llm_route(self, text: str, with_context: bool = False, act: bool = False) -> router.Intent | None:
        """What the AI reads in the request, among all the actions. `act`: the person asked Mingo to do it
        («fallo tu»): an action or «nessuna», never words."""
        if self.llm.status()["state"] not in ("ready", "running"):
            return None
        try:
            skills = catalog.available(self)  # only what can run now: a package switched off takes its actions away
            files = self.conversation.file_list() if with_context else []
            system = catalog.system(skills + [catalog.NONE] if act else skills,
                                    self.conversation.describe() if with_context else "")
            # «fallo tu»: the instructions as always (the AI server has them read already, 22 s → a few without),
            # «nessuna» last, and words are no answer
            schema = catalog.schema([s for s in skills if s.id != "chat"] + [catalog.NONE] if act else skills, len(files))
            raw = self.llm.chat((system + catalog.ACT if act else system) + (catalog.VOICE if self.from_voice else ""),
                                router.clean(text), max_tokens=120, temperature=0,
                                schema=schema)  # typos in the command words put right first
            data = json.loads(raw)
            if data.get("intent") == catalog.NONE.id:
                return None
            n = data.get("file") or 0
            task = self.FILE_TASKS.get(data.get("intent"))
            if task and isinstance(n, int) and 1 <= n <= len(files):  # «correggilo»: that file, no search by name
                return router.Intent("file_task", {"task": task, "path": files[n - 1], "text": text}, confidence=0.6)
            intent = router.intent_from_llm(data, skills)
            skill = next((s for s in skills if s.id == data.get("intent")), None)
            if intent and skill and skill.arg == "text" and "in arg tutta la richiesta" in skill.does:
                intent.args = {"text": router.clean(text)}  # as the action asks: the AI wrote only a piece («a lunedì»)
            if intent and intent.name == "organize":  # the folder from what was said: the AI's arg lost «sul desktop»
                intent.args = router.organize_args(router.clean(text) + " " + str(data.get("arg") or ""))
            if intent and intent.name in router.EVERYDAY_INTENTS:
                intent.args = {} if intent.name == "time" else {"text": text}  # dates, places and numbers: the whole sentence
            if intent and intent.name == "recall":  # the AI's «cosa ricordi di…»: a plain question if nothing was told
                intent.args["asked"] = text
            return intent
        except Exception:
            log.exception("AI could not classify %r", text[:80])
            return None

    # «non farmi più vedere la pubblicità»: what happens to the person must stop, and «Va bene, non tocco niente» would
    # promise it. «Non spostare più i miei file» is said of what Mingo does: an order to leave alone
    NO_MORE = re.compile(r"\bnon\s+(?:\w+(?:mi|ci)|(?:mi|ci)\s+\w+)\s+pi[uù]\b", re.I)

    def _sure(self, text: str, intent: router.Intent | None) -> bool:
        """What the rules found runs at once, without the AI, only when it cannot be read another way: a PC order
        said plainly («alza un po' la musica»), a request of a few words («che ore sono», «ciao mingo»), an order not
        to do something, a text to work on («correggi: …»), a question the AI answers anyway («è vero che…»); or
        when the tiny model, reading the whole request, finds the same: where the two agree the AI changed the right
        reading more often than a wrong one (2026-12-08, docs/piani/modelli-specifici.md), but for what Mingo looks up on
        the PC read in a question to know (catalog.LOOKS)."""
        if intent is None or self._not_asked(text, intent):
            return False
        # a search on the internet the person asked for («cerca su google…», «cerca chi ha inventato il telefono»):
        # only an answer, nothing done; doubting it asked a question for «telefono» (2026-12-24)
        if intent.name == "play_song" or intent.name == "open_site" and "." not in text.strip(" .") and re.search(r"[?/](?:\w+=|search/)", intent.args["url"]):
            return True  # «cerca … su youtube», «metti … su spotify»: the place is said
        if intent.name in ("chat", "dont_act", "write", "web_search"):
            # «non farmi più sentire la tua voce», «non farmi più vedere la pubblicità»: something to change
            return not (intent.name == "dont_act" and (catalog.own(text) or self.NO_MORE.search(text)))
        if intent.name in ("fix_pc", "close_program") and catalog.own(text) and router.asks(text):
            return False  # «spegni il microfono e non ascoltare nessuno» is said to Mingo's ear: no microphone is broken
        if intent.name == "reminder" and self.REMIND_ME.match(router.clean(text)):
            return True  # its day or its hour is read already, or it would not be one
        if intent.name == "pc_do":  # as the rules read it: «metti la musica più piano» is «abbassa il volume»
            meant = router.meant(text)  # not the tiny model: the verbs fool both («abbassa la serranda»)
            return any(pcdo.is_order(t) for t in (text, meant, router.asking.as_order(meant)))
        if len(router.clean(router.asking.as_order(text)).split()) <= classifier.DOUBT_WORDS:
            return True
        if self._right_before(text):
            return True
        if not classifier.knows_kind(classifier.label_of(intent) or intent.name):
            # the tiny model never learnt this action («metti i .md in una cartella»): it cannot agree, and the AI
            # then chose among its guesses, all wrong (riordina Download, 2026-12-20). «Is it this PC?» still asks
            return True
        if intent.name in catalog.LOOKS and router.to_know(text):
            return False
        try:
            return classifier.top(text, 1)[0][0] == (classifier.label_of(intent) or intent.name)
        except Exception:  # a missing or broken model file: the AI reads it
            log.exception("tiny model failed on %r", text[:80])
            return False

    # «ricordami lunedì mattina di pagare la luce», said plainly. Not «ricordami a che ora ho il dentista»
    REMIND_ME = re.compile(r"\W*(?:(?:mingo|ok|allora|senti|scusa|per favore|puoi|potresti)\W+)*(?:(?:mi|me l[oa]) ricordi|ricord(?:ami|armi|amelo)|avvis(?:ami|armi)|"
                           r"avvert(?:imi|irmi)|sveglia(?:mi|rmi)|(?:metti|imposta|fai|fammi)(?:mi)? (?:un |una |il |la )?(?:timer|sveglia|promemoria)|suona)\b"
                           r"(?!\W+(?:(?:a )?che (?:cosa|or[ae]|giorno)|cos\w*|quando|dove|chi|come|qual\w*|quant\w*|se|perch\w*)\b)", re.I)

    def _right_before(self, text: str) -> bool:
        """Did the person already pick what the rules read for these same words?"""
        try:
            return learned.recall(text) == learned.RULES
        except Exception:  # a broken file: as if nothing was learnt
            log.exception("could not read what Mingo learnt")
            return False

    def _not_asked(self, text: str, intent: router.Intent) -> bool:
        """An action that changes something, read in what does not ask to do it: to know («la modalità scura consuma
        meno batteria?») or told («mio marito ha messo i pdf in una cartella»). Whoever read it there, rules, tiny model
        or the AI at 1.00, fell on the words of the PC: files were moved (2026-12-25), and asking costs a «sì» for 3
        requests in a thousand."""
        label = classifier.label_of(intent) or intent.name
        if not catalog.changes(label) or self._right_before(text):
            return False
        return router.to_know(text) or intent.name != "pc_do" and label not in catalog.TOLD \
            and len(router.clean(router.asking.as_order(text)).split()) > classifier.DOUBT_WORDS and not router.asks(text)

    OTHER_THING = 0.8  # how sure the AI must be that the request is for another thing, to ask before a PC action
    # the request names this computer: no question to the AI, it is about it (a shortcut for speed, not understanding)
    NAMES_THE_PC = re.compile(r"\b(computer|pc|portatile|notebook|windows)\b")

    def _other_thing(self, text: str, intent: router.Intent | None) -> dict | None:
        """Before an action on this computer, when the request may be for something else: «il campanello non suona» is
        not the PC's audio, «chiudi il cancello» is no program to close. Rules, the tiny model and the AI that chooses
        fell on the same words (15 of 40 new traps, 2026-12-08). One question to the AI, «is it this computer?», one
        token (~0,5 s); if it is sure it is not, Mingo asks instead of doing it: a real request taken for another
        thing (6 of 327 measured) costs one click, not a wrong answer. Only with the big AI, only for the PC's actions,
        not when the request names the computer. All that is understood passes here before it runs, so an action nobody
        asked for stops here too, with or without the AI (_not_asked)."""
        if intent is None:
            return None
        label = classifier.label_of(intent) or intent.name
        yes_no = {"type": "buttons", "buttons": [
            btn(f"Sì: {catalog.describe(label)}", "meant", {"name": intent.name, "args": intent.args, "text": text}),
            btn("No: rispondimi e basta", "answer", {"text": text})]}
        if self._not_asked(text, intent):
            log.info("an action read in what does not ask for it: asked")
            return reply("Vuoi che lo faccia io?", yes_no)
        if self.NAMES_THE_PC.search(router.clean(text)):
            return None
        if not catalog.choice(label).startswith("PC: ") or not (self.llm_if_ready() and self.llm.status().get("chooses")):
            return None
        about = self._about_pc(text)
        if about is None or 1 - about < self.OTHER_THING:
            return None
        log.info("request maybe not for the PC: asked")
        return reply("Parli di questo computer?", yes_no)

    _asked_pc: tuple = ("", None)  # the last answer of _about_pc: _told_fault and _other_thing ask for the same request

    def _about_pc(self, text: str) -> float | None:
        """How sure the AI is that a request is about this computer: one token, ~0,5 s. None when it did not say."""
        if self._asked_pc[0] != text:
            self._asked_pc = (text, self._yes(catalog.THIS_PC, f"Richiesta: «{router.clean(text)}»", catalog.THIS_PC_START))
        return self._asked_pc[1]

    def _yes(self, asked: str, user: str, start: str) -> float | None:
        """How sure the AI is of 1 against 2 in its answer to a question of one token. None when it did not say."""
        try:
            said = self.llm.next_token(asked + " /no_think", user, start)
        except Exception:
            log.exception("the AI did not answer 1 or 2 about %r", user[:80])
            return None
        yes, no = said.get("1", 0.0), said.get("2", 0.0)
        return yes / (yes + no) if yes + no else None

    FAULT = 0.35  # how sure the tiny model must be of a problem of the PC; the same results from 0.2 up to here

    def _told_fault(self, text: str) -> router.Intent | None:
        """A problem of this computer told in everyday words («la stampante fa rumore ma il foglio esce bianco»): the AI
        that chooses takes it for talk, 100% «in words», and yet asked apart it says it is about the PC. The tiny model
        knows the problems: where the two agree it is that one. Not a question to know nor an order. Measured 2026-12-26
        on the 199 of 501 sentences the AI answered in words: 4 more right, none lost."""
        if router.to_know(text) or router.asks(text) or context.follows_on(text):  # «e in tedesco?» after a translation
            return None
        try:
            label, sure = classifier.top(text, 1)[0]
        except Exception:  # a missing or broken model file: in words, as the AI said
            log.exception("tiny model failed on %r", text[:80])
            return None
        if not label.startswith("fix_pc:") or sure < self.FAULT or (self._about_pc(text) or 0) < self.OTHER_THING:
            return None
        return classifier.to_intent(label)

    PASSED_OVER = 0.3  # how sure the tiny model must be of an action for the AI, that answers in words, to look at it again

    def _passed_over(self, text: str, keys: list[str]) -> router.Intent | dict | None:
        """The AI answers in words, but the first of the list is an action the tiny model believes in: asked about that one alone, the AI sees
        what it passed over («cosa hai appena fatto?», «ho i documenti tutti sparsi sul desktop, dagli un ordine»). What changes something is
        only asked, and only for an order. Not to write in the window in front: every «scrivimi due righe» looked like that. Measured 2026-12-26
        on 107 sentences the AI answered in words: 16 of the 17 the tiny model had right, and none of those that wanted words."""
        try:
            best, p = classifier.top(text, 1)[0]
        except Exception:  # a missing or broken model file: in words, as the AI said
            log.exception("tiny model failed on %r", text[:80])
            return None
        changes = catalog.changes(best)
        if best not in keys or p < self.PASSED_OVER or best == "type_here" or best.startswith("fix_pc:") or changes and not router.asks(text) \
                or (self._yes(catalog.WANTS_IT, f"Frase: «{router.clean(text)}»\nMingo sa: «{catalog.describe(best)}»", catalog.WANTS_START) or 0) < 0.9:
            return None
        return self._ask_between(text, None, None, keys, [keys.index(best) + 1]) if changes else self._from_choice(best, text)

    CHOICES = 3  # the tiny model's best guesses the AI chooses among, besides what the rules found and «chat»

    def _choose(self, text: str, said: router.Intent | None) -> router.Intent | dict | None:
        """The AI reads the whole request and says what the person wants (catalog.CHOOSE), among a short list so it
        does not get lost in 200 actions: what the rules found (`said`), the tiny model's best guesses and, last,
        answering in words. Its answer is one token, the number, read with how sure the AI is of each.
        A dict when Mingo asks; None when the AI could not answer, said «none of these» to what the rules read, or
        picked what cannot be run: the old way then."""
        said_id = (classifier.label_of(said) or said.name) if said is not None else None
        own = catalog.own(text) if self.handler("listen") else []
        options = ({said_id: said} if said_id else {}) | dict.fromkeys(own)
        for label in self._choices(text):
            if len(options) >= min(self.CHOICES + bool(said_id) + len(own), 8):  # the answer is one digit, 9 is «in words»
                break
            options.setdefault(label, None)
        only_know = router.to_know(text)

        def fits(label: str) -> bool:
            """Not an action for a question to know, nor what its package says it cannot do with these words (a tool
            `can_calc`: «quanto mi deve Paolo» is no sum)."""
            reader = self.tool(f"can_{label}")
            return not (only_know and catalog.changes(label)) and (reader is None or bool(reader(self, text)))
        # taken away, not replaced by worse guesses, which the AI then picked
        options = {k: v for k, v in options.items() if k == said_id or fits(k)}
        options.pop("niente", None)
        options.pop("chat", None)
        keys = list(options)
        try:  # the instructions always the same, first: the AI server keeps them read, only the list is new
            sure = self.llm.next_token(
                catalog.CHOOSE + " /no_think",
                catalog.choose_prompt(router.clean(text), [catalog.choice(k) + self._what(options[k]) for k in keys]),
                catalog.CHOOSE_START)
        except Exception:
            log.exception("AI could not choose for %r", text[:80])
            return None
        order = sorted((i for i in range(len(keys) + 2) if sure.get(str(i))), key=lambda i: -sure[str(i)])
        if not order:
            return None
        n = order[0]
        picked = keys[n - 1] if 0 < n <= len(keys) else ""
        # not an order of the PC the rules read too and that is taken back in a word: «me la fai ripartire la musica?»
        does = picked and catalog.changes(picked) and not (
            picked == said_id and picked.startswith("pc_do:") and picked not in classifier.RISKY)
        if sure[str(n)] < (self.SURE_TO_DO if does else self.UNSURE) * sum(sure[str(i)] for i in order):
            asked = self._ask_between(text, said, said_id, keys, order)
            if asked:
                return asked
        other = self._tiny_disagrees(text, keys, n, said_id)
        if other:
            asked = self._ask_between(text, said, said_id, keys, [n, other])
            if asked:
                return asked
        if n == 0 and said is not None:
            # none of these, though the rules read something: the old way (the tiny model's doubt, then it), but for
            # an action that changes something a question
            return self._ask_between(text, said, said_id, keys, [1]) if catalog.changes(said_id) else None
        self._ai_picked = 0 < n <= len(keys)  # an action the AI picked (learnt), not «words» nor the rules kept
        if n in (0, len(keys) + 1):
            # words: a question, an apparatus that is not the PC. «None of these» with nothing the rules read is no
            # action either: the AI with every action found the right one 2 times in 34, after up to 17 s. An answer
            # the rules read is not replaced by words: the AI cannot tell the weather (4 right of 4; 2026-12-08). An
            # action that changes something is: it runs only if nobody who read the whole request says it was not asked;
            # and so is what Mingo looks up on the PC, for a question to know: «dove si fa il passaporto?» is no file
            if classifier.told_not_to(text):
                return router.Intent("dont_act")
            if said is None:
                return self._told_fault(text) or self._passed_over(text, keys) or router.Intent("chat")
            words = catalog.changes(said_id) or said.name not in catalog.KNOWS and router.to_know(text)
            return router.Intent("chat") if words else said
        if keys[n - 1] == said_id:
            return said
        # «non abbassare il volume»: never an action on the AI's word. «Non stare a sentire» is to stop listening
        if classifier.told_not_to(text) and keys[n - 1] not in ("listen:off", "speak_answers:off") \
                and (catalog.changes(keys[n - 1]) or not self.NO_MORE.search(text)):
            return router.Intent("dont_act")
        # an order for the PC only the AI saw is asked: verbs fool both («abbassa la serranda» → the volume). Not one that does no
        # harm and is put back in a word («annulla»), when it is an order and surely for this computer
        if picked in self.HARMLESS and (not does or router.asks(text)) and (self._about_pc(text) or 0) >= (0.95 if does else 0.8):
            return router.Intent("pc_do", {"action": picked.partition(":")[2]})
        return self._from_choice(keys[n - 1], text)

    # Measured 2026-12-26 on 20 new ways to say them and 25 traps: 5 of the 8 orders understood and yet asked are now done, none of the 25 traps; no trap done
    HARMLESS = {f"pc_do:{a}" for a in ("volume_up", "volume_down", "mute", "unmute", "brightness_up", "brightness_down", "media_next", "media_prev",
                                       "media_play", "media_pause", "battery_level")}
    # Below this the AI is not sure between two readings: Mingo asks, with both and «rispondimi e basta». Measured
    # 2026-12-24: under 0.9 the new requests were all wrong (4 of 4) and of the 424 sentences only traps were right
    # («chiudi la finestra» is no shutdown), where a question does no harm: one click instead of a wrong action
    UNSURE = 0.9
    # An action that changes something (a file, the agenda, what Mingo remembers) needs the AI surer: of the 40 it
    # picked right on six sets none was under 0.98, the wrong ones were at 0.90, 0.92, 0.97 («vado a letto, a domani»
    # in the agenda; 2026-12-25)
    SURE_TO_DO = 0.98

    def _ask_between(self, text: str, said: router.Intent | None, said_id: str | None, keys: list[str],
                     order: list[int]) -> dict | None:
        """The AI's two best readings as buttons (the rules' one runs as they read it), then «rispondimi e basta».
        None when neither is an action: words, then, as the AI said."""
        buttons = []
        for i in order[:2]:
            if not 0 < i <= len(keys):  # «none of these», words: the last button says it
                continue
            key = keys[i - 1]
            if key == said_id:
                buttons.append(btn(f"Intendi: {self._meaning(said, key)}?", "as_said", {"text": text}))
                continue
            if classifier.to_intent(key):  # a guide, a problem of the PC, an order: the tiny model's own button
                buttons.append(btn(f"Intendi: {catalog.describe(key)}?", "guess", {"label": key, "text": text}))
                continue
            intent = self._from_choice(key, text)
            if isinstance(intent, router.Intent):
                buttons.append(btn(f"Intendi: {self._meaning(intent, key)}?", "meant",
                                   {"name": intent.name, "args": intent.args, "text": text}))
        if not buttons or classifier.told_not_to(text):
            return None
        log.info("the AI is not sure: asking")
        # and what the list of the 1002 Windows problems says of these words, answered in words with its procedure
        for p in windows_kb.close(text)[:3 - len(buttons)] if said is None else ():
            buttons.insert(0, btn(f"Intendi: «{p.said}»?", "answer", {"text": p.said}))
        buttons.append(btn("Nessuna: rispondimi e basta", "answer", {"text": text}))
        return reply("Non sono sicuro di aver capito bene. Intendi una di queste?", {"type": "buttons", "buttons": buttons})

    TINY_SURE = 0.9  # the tiny model this sure of another action than the AI's: Mingo asks between the two

    def _tiny_disagrees(self, text: str, keys: list[str], n: int, said_id: str | None) -> int:
        """The number of the tiny model's first choice when it is sure of it and the AI picked another action, else
        0. Two readers against each other: a question, not a wrong action. Not when the AI answers in words (at worst
        an answer to ask again: «dove era nato?» after Garibaldi is no file, though «dove» fools the tiny model), nor
        when it kept what the rules read (two against one), nor for an order of the PC (verbs fool the tiny model:
        «il computer si riavvia» → restart). Measured 2026-12-24: on the 424 sentences no question more."""
        if not 0 < n <= len(keys) or keys[n - 1] == said_id:
            return 0
        try:
            best, p = classifier.top(text, 1)[0]
        except Exception:  # a missing or broken model file: the AI's pick stands
            log.exception("tiny model failed on %r", text[:80])
            return 0
        if p < self.TINY_SURE or best not in keys or best.startswith("pc_do:") or keys.index(best) + 1 == n:
            return 0
        return keys.index(best) + 1

    def _arg(self, label: str, text: str) -> str:
        """The words an action picked by the AI needs («bolletta» for a search): asked apart, only then."""
        try:
            return self.llm.chat(catalog.ARG + " /no_think",
                                 f"Richiesta: «{router.clean(text)}»\nAzione: {catalog.describe(label)}",
                                 max_tokens=40, temperature=0, start=catalog.ARG_START, stop=['"']).strip(' "')
        except Exception:
            log.exception("AI could not take the words of %r", text[:80])
            return ""

    def _choices(self, text: str) -> list[str]:
        """The tiny model's best labels the AI may pick: not the risky ones nor those needing a detail it cannot give
        (the rules know those orders), not those of a package switched off."""
        try:
            ranked = classifier.top(text, 3 * self.CHOICES)
        except Exception:  # a missing or broken model file: only the rules' answer and «chat»
            log.exception("tiny model failed on %r", text[:80])
            return []
        return [label for label, _p in ranked if label not in classifier.RISKY and label not in classifier.NEEDS_DETAIL
                and not self._off(router.Intent(label.split(":")[0], {"problem": label.partition(":")[2]}))
                and (":" in label or self.handler(label))]

    @staticmethod
    def _what(intent: router.Intent | None) -> str:
        """What the rules took from the request, for the AI to see («cercare un file sul PC: «bolletta gas»»)."""
        what = next((v for k, v in (intent.args if intent else {}).items() if isinstance(v, str) and v.strip()
                     and k not in ("problem", "topic", "action", "mode", "text")), "")
        return f": «{what[:40]}»" if what else ""

    def _from_choice(self, label: str, text: str) -> router.Intent | dict | None:
        """The AI's pick among the tiny model's guesses, made into what Mingo runs."""
        if label.startswith("pc_do:"):
            # an order for the PC the rules did not read: verbs fool both («abbassa la serranda» → the volume)
            return reply("Non sono sicuro di aver capito bene. Intendi questo?", {"type": "buttons", "buttons": [
                btn(f"Intendi: {classifier.describe(label)}?", "guess", {"label": label, "text": text}),
                btn("Nessuna: rispondimi e basta", "answer", {"text": text})]})
        if label == "listen:on":  # the microphone always open: never on the AI's word alone
            return reply("Vuoi che ascolti sempre quello che si dice qui?", {"type": "buttons", "buttons": [
                btn("Sì, ascolta sempre", "guess", {"label": label, "text": text}),
                btn("No: rispondimi e basta", "answer", {"text": text})]})
        intent = classifier.to_intent(label)
        if intent is None and label in router.EVERYDAY_INTENTS:
            intent = router.Intent(label, {} if label == "time" else {"text": text})  # dates, numbers: the sentence
        if intent is None:
            skills = catalog.available(self)
            # the folder («sul desktop») or the whole request (a package's «in arg tutta la richiesta») is in what was
            # said: without it «riordina il desktop» picked by the AI tidied Download (2026-12-20)
            whole = label in ("organize", "duplicates") or any(s.id == label and s.arg == "text" for s in skills)
            arg = self._arg(label, text) if label in catalog.WITH_ARG else router.clean(text) if whole else ""
            intent = router.intent_from_llm({"intent": label, "arg": arg}, skills)
        if intent is None and self.handler(label) and not any(
                p.default is p.empty for p in inspect.signature(self.handler(label)).parameters.values()):
            intent = router.Intent(label)  # «annulla quello che hai fatto»: nothing to take from the request
        if intent is not None and intent.name == "recall":  # with nothing told about it, a plain question
            intent.args["asked"] = text
        return intent

    def _check_ai(self, text: str, ai: router.Intent) -> router.Intent | dict:
        """The AI picked an action for a request the rules did not understand. Measured on 273 sentences, alone it
        picks a wrong action one time in three («zittisci il computer» → close a program): it runs only if the tiny
        model has it among its first three choices too, or if the tiny model was never trained on that kind of
        action (the add-ons); never a PC action the rules did not recognise; otherwise Mingo asks, with both and «rispondimi e basta»
        (docs/piani/modelli-specifici.md, 2026-12-03). An order not to do something is never run."""
        if classifier.told_not_to(text):  # «non abbassare il volume»
            return router.Intent("dont_act")
        label = classifier.label_of(ai)
        try:
            if not classifier.knows_kind(label):  # an add-on's action, «write»: the tiny model cannot judge it
                return ai
            top = [lab for lab, p in classifier.top(text)[:3]]
        except Exception:  # a missing or broken model file: the AI alone, as before
            log.exception("tiny model failed on %r", text[:80])
            return ai
        # A PC action («abbassa il volume») runs at once only when the rules know the order: they know them all said
        # plainly. When only the AI and the tiny model see one, both can be fooled by the verb: «abbassa la
        # serranda», «alza la cornetta» → the volume. So Mingo asks.
        if label in top and ai.name != "pc_do":
            return ai
        if ai.name == "recall":  # it only reads: with nothing told about it, do_recall answers it as a question
            return ai
        log.info("AI not confirmed: asking")
        buttons = [btn(f"Intendi: {self._meaning(ai, label)}?", "meant", {"name": ai.name, "args": ai.args, "text": text})]
        other = next((lab for lab in top if lab != label and classifier.to_intent(lab)
                      and not self._off(classifier.to_intent(lab))), None)
        if other:
            buttons.append(btn(f"Intendi: {classifier.describe(other)}?", "guess", {"label": other, "text": text}))
        buttons.append(btn("Nessuna: rispondimi e basta", "answer", {"text": text}))
        return reply("Non sono sicuro di aver capito bene. Intendi una di queste?", {"type": "buttons", "buttons": buttons})

    def _meaning(self, intent: router.Intent, label: str | None) -> str:
        """An action in plain words, for its «Intendi…?» button: the tiny model's description, or the catalog's
        with what the AI took from the request («cercare un file sul PC: «bolletta»»)."""
        said = classifier.describe(label) if label else ""
        if said:
            return said
        skill = next((s for s in catalog.CORE + catalog.available(self) if intent.name in (s.id, s.runs) and s.does), None)
        return (skill.does.split(" (")[0].split(",")[0] if skill else catalog.describe(label or intent.name)) + self._what(intent)

    def act_meant(self, name: str, args: dict | None = None, text: str = "") -> dict:
        """The «Intendi…?» and «Sì» buttons with what was understood, by the AI or by the rules."""
        if not self.handler(name):
            off = packages.switched_off(self, f"do_{name}")
            return reply(off or "Questo da qui non lo so fare.", kind="warn")
        intent = router.Intent(name, dict(args or {}))
        label = classifier.label_of(intent)
        if text and label and classifier.to_intent(label):  # the next time it is said like this, no question
            learned.remember(text, label)
        elif text and (said := router.route(text)) and (said.name, said.args) == (name, intent.args):
            learned.remember(text, learned.RULES)
        return self._run(intent, text)

    def act_answer(self, text: str) -> dict:
        """«Nessuna: rispondimi e basta»: the AI answers, without doing anything on the PC."""
        return self._run(router.Intent("chat"), text)

    def _guesses(self, text: str) -> list[tuple[str, float]]:
        """The tiny model's best labels that Mingo may run on a guess (never the risky ones)."""
        try:
            return [(label, p) for label, p in classifier.top(text) if classifier.to_intent(label)]
        except Exception:  # a missing or broken model file must not stop the chat
            log.exception("tiny model failed on %r", text[:80])
            return []

    def _guess(self, text: str) -> router.Intent | None:
        """«mio nipote dice che la stampamte non va»: the rules did not understand, the tiny model is sure."""
        if classifier.told_not_to(text):  # «non abbassare il volume»: never run on a guess, whatever the model says
            return None
        best = self._guesses(text)[:1]
        intent = classifier.to_intent(best[0][0]) if best and best[0][1] >= classifier.SURE else None
        # a PC action only when the rules know the order (see _check_ai): «abbassa la serranda» is not the volume
        return None if intent is not None and intent.name == "pc_do" else intent

    def _learnt(self, text: str) -> router.Intent | None:
        """What the person picked with a button the last time they said these same words (mingo/understanding/
        learned.py); None for a choice that only says «the rules were right»."""
        try:
            label = learned.recall(text)
            known = learned.recall_intent(text)
        except Exception:  # a broken file must not stop the chat
            log.exception("could not read what Mingo learnt")
            return None
        # what the AI understood is a shortcut for what the rules do not read, never above them: a wrong reading
        # learnt once («i .md sul desktop» → riordina Download) came back every time (2026-12-20)
        if known and self.handler(known[0]) and router.route(text) is None:
            intent = router.Intent(known[0], known[1], confidence=0.6)
            return None if self._not_asked(text, intent) else intent
        return classifier.to_intent(label) if label and label != learned.RULES else None

    def _doubt(self, text: str, intent: router.Intent) -> dict | None:
        """The rules understood one thing and the tiny model is sure of another («non riesco a leggere, è tutto
        minuscolo»: the resolution for the rules, the small text for the model): Mingo asks, with both, instead of
        guessing."""
        if intent.name in ("chat", "web_search"):  # «è vero che si rovina la batteria?», «cerca su internet…»: answers
            return None
        if intent.name == "pc_do" and (pcdo.is_order(text) or pcdo.is_order(router.asking.as_order(text))):
            return None  # «diminuisci l'audio», «potresti abbassare il volume?» are orders, not a broken sound
        try:
            if learned.recall(text) == learned.RULES:  # the person already said the rules were right
                return None
            other = classifier.doubts(text, intent)
        except Exception:
            log.exception("tiny model failed on %r", text[:80])
            return None
        if not other or self._off(intent) or self._off(classifier.to_intent(other)):
            return None  # a choice in a package switched off is no choice: the rules' answer (or its message) stands
        if self._same_area(intent, classifier.to_intent(other)):
            return None
        log.info("rules and tiny model disagree: asking")
        return reply("Non sono sicuro di aver capito bene. Intendi una di queste?", {"type": "buttons", "buttons": [
            btn(f"Intendi: {classifier.describe(other)}?", "guess", {"label": other, "text": text}),
            btn(f"Intendi: {classifier.describe(classifier.label_of(intent))}?", "as_said", {"text": text})]})

    @staticmethod
    def _same_area(one: router.Intent, two: router.Intent | None) -> bool:
        """Two guides of the same package («ho vinto un iphone»: the scam warning, or the strange mail one): either
        answers, a question between them is only in the way (seen on the real PC, 4 of the 17 «Intendi…?»)."""
        if two is None or {one.name, two.name} - {"howto", "fix_pc"}:
            return False
        what = [i.args.get("problem") or i.args.get("topic") for i in (one, two)]
        if not all(isinstance(w, str) for w in what):
            return False
        # only words to read: a check of the PC («internet») against a guide («solo su chrome») is still asked
        if any(i.name == "fix_pc" and not (problems.entry(w) or {}).get("guide") for i, w in zip((one, two), what)):
            return False
        return packages.area(what[0]) is not None and packages.area(what[0]) == packages.area(what[1])

    def _off(self, intent: router.Intent) -> bool:
        """Is this request in a package switched off (its function, or its problem or guide)?"""
        what = intent.args.get("problem") or intent.args.get("topic")
        return bool(packages.switched_off(self, f"do_{intent.name}") or
                    (isinstance(what, str) and packages.switched_off(self, what)))

    def act_as_said(self, text: str) -> dict:
        """The button with what the rules understood: run it, and do not ask about these words again."""
        learned.remember(text, learned.RULES)
        intent = router.route(text)
        return self._run(intent, text) if intent else self._not_understood(text)

    def act_guess(self, label: str, text: str = "") -> dict:
        """The «Intendi…?» button: run what the person picked, and remember it for the next time they say it."""
        intent = classifier.to_intent(label)
        handler = intent and self.handler(intent.name)
        if not handler:
            off = intent and packages.switched_off(self, f"do_{intent.name}")
            return reply(off or "Questo da qui non lo so fare.", kind="warn")
        if text:
            learned.remember(text, label)
        return handler(**intent.args)

    def act_unlearn(self, text: str) -> dict:
        """«Non intendevo questo», under an answer Mingo gave from what it learnt: it forgets it and asks again."""
        learned.unremember(text)
        return self._not_understood(text)

    def _not_understood(self, text: str) -> dict:
        kind = packages.find(self, "do_smalltalk")  # «la lavatrice fa un rumore strano»: not a PC thing (conversation)
        answer = kind and kind(text)
        if answer:
            return answer
        state = self.llm.status()["state"]
        suggestions = {"type": "chips", "items": HELP_EXAMPLES[:6]}
        guesses = [label for label, p in self._guesses(text) if p >= 0.05]
        close = learned.close(text)  # what the person picked for a sentence much like this one comes first
        if close and classifier.to_intent(close):
            guesses = [close] + [g for g in guesses if g != close][:2]
        if guesses:  # «Intendi: la stampante non stampa?»: one click instead of saying it again
            suggestions = {"type": "buttons", "buttons": [
                btn(f"Intendi: {classifier.describe(label)}?", "guess", {"label": label, "text": text})
                for label in guesses]}
        if state in ("missing", "download"):
            return reply(
                "Non ho capito bene. Per ora capisco i comandi più comuni; scaricando il mio cervello IA "
                "(una volta sola, poi funziona offline) capisco anche frasi più libere.",
                suggestions, self.llm_download_block(),
            )
        return reply("Non ho capito bene. Intendi una di queste?" if guesses else
                     "Non ho capito bene. Prova con una di queste:", suggestions)

    def llm_download_block(self) -> dict:
        """A live progress bar while the AI model downloads, otherwise the button that starts it."""
        if self.llm.download.state["active"]:
            return {"type": "progress", "engine": "llm"}
        return {"type": "buttons", "buttons": [btn(f"Scarica il cervello IA (~{self.llm.model.get('size', '1 GB')})", "download_model", style="primary")]}

    def llm_missing(self, reason: str) -> dict:
        blocks = [self.llm_download_block()] if reason == "missing" else []
        return reply(unavailable_message(reason), *blocks, kind="warn")

    # ---- intents ------------------------------------------------------------

    def act_copy_text(self, text: str) -> dict:
        ok = False
        if IS_MACOS:
            from mingo.desktop.macos_system import copy_text
            ok = copy_text(text)
            return reply("Copiato: incollalo con Cmd+V." if ok else f"«{text}»", kind="ok" if ok else "info")
        if IS_WINDOWS:
            user32, kernel32 = winsys._dlls()
            ok = winsys.write_clipboard(user32, kernel32, text)
        return reply("Copiato: incollalo con Ctrl+V." if ok else f"«{text}»", kind="ok" if ok else "info")

    def do_undo_last(self) -> dict:
        # Only asks: the last change may be days old, and «annulla» alone may have meant something else.
        for item in self.log.recent(10):
            if item["undoable"]:
                when = time.strftime("%d/%m alle %H:%M", time.localtime(item["ts"]))
                return reply(f"L'ultima cosa che posso annullare è del {when}: «{item['summary']}». La annullo?",
                             {"type": "buttons", "buttons": [btn("Annulla", "undo", {"id": item["id"]}, style="primary")]})
        return reply("Non c'è niente da annullare.")

    def llm_if_ready(self):
        return self.llm if self.llm.status()["state"] in ("ready", "running") else None

    _warming = False  # a start ahead is under way

    def warm_ai(self) -> threading.Thread | None:
        """Someone is about to ask (writing in the chat, the microphone): the AI that reads the requests starts now
        and reads its instructions, so the request does not wait for it: 7 s cold, 1,5 s once ready, which takes
        6-7 s (2026-12-08, docs/piani/modelli-specifici.md).
        Running already: it must not stop for idleness right before the request. The thread, for the tests."""
        status = self.llm.status()
        if not status.get("chooses") or self._warming:
            return None  # the small AI (weak PCs) is used only when the rules do not understand: never started ahead
        if status["state"] == "running":
            self.llm.last_used = time.time()
            return None
        if status["state"] != "ready":
            return None
        self._warming = True

        def warm():
            try:
                self.llm.next_token(catalog.CHOOSE + " /no_think", catalog.choose_prompt("ciao", []),
                                    catalog.CHOOSE_START)
            except Exception:
                log.info("the AI did not start ahead")
            finally:
                self._warming = False

        thread = threading.Thread(target=warm, name="ai-warm", daemon=True)
        thread.start()
        return thread

    # ---- Mingo as an IT helper (mingo/tools/fixit.py) -----------------------------------------------------

    def do_fix_pc(self, problem: str) -> dict:
        """«Non mi va internet», «le cuffie non si sentono»: Mingo looks, fixes what is safe to fix, and says the
        rest in a few plain steps, with the right Windows page one click away."""
        entry = problems.entry(problem)
        entry = entry and problems.entry(entry.get("same_as", problem))  # cert_error is answered by the time check
        if entry is None:
            return reply("Non conosco ancora questo problema: dimmi meglio cosa succede.", kind="warn")
        off = packages.switched_off(self, problem) or packages.switched_off(self, entry["id"])
        if off:
            return reply(off, kind="warn")
        if entry.get("guide"):
            return self._from_guide(entry)
        if not fixit.IS_WINDOWS:
            return reply("Posso controllarlo solo su Windows.", kind="warn")
        behind = self.tool("setting_behind")  # «tutto è enorme»: the magnifier left on, before the resolution
        found = behind and behind(self, entry["id"])
        if found:
            return found
        # its own check, then its related ones in cascade, in one answer: «le cuffie non si collegano» may be the
        # Bluetooth, the sound, or both. Related guides are not run, only checks; a package off is skipped. A related
        # check that found nothing and only advises («Per collegare un dispositivo Bluetooth…» under «non riesco a
        # fare la chiocciola») is left out: it is about something the person did not ask
        related = [problems.entry(r) for r in entry.get("related", []) if r != entry["id"]]
        answers = []
        for e in [entry] + [r for r in related if r and r.get("fix") and not packages.switched_off(self, r["id"])]:
            try:
                answer = e["fix"](self)
                if e is entry or answer.get("kind", "info") != "info":
                    answers.append(answer)
            except Exception:
                log.exception("IT check %s", e["id"])
                if e is entry:
                    answers.append(reply("Non sono riuscito a controllare: ti apro le impostazioni giuste.", kind="warn"))
        return together(answers)

    def _from_guide(self, entry: dict) -> dict:
        """A problem with only a guide: the answer in plain steps, and the button that does it where Mingo can."""
        buttons = []
        if entry.get("button"):
            label, action, confirm, args = entry["button"]
            buttons.append(btn(label, action, args, style="primary", confirm=confirm))
        elif entry.get("settings"):
            buttons.append(settings_btn("Apri le impostazioni", entry["settings"]))
        return reply(entry["guide"], {"type": "buttons", "buttons": buttons} if buttons else None, kind="info")

    def act_restart_explorer(self) -> dict:
        if fixit.restart_explorer():
            return reply("Ho riavviato Esplora risorse: barra delle applicazioni, Start e desktop ripartono tra un attimo.",
                         kind="ok")
        return reply("Questo lo posso fare solo su Windows.", kind="warn")

    # ---- doing things on the PC (the engine mingo/tools/pcdo.py, the actions in the packages' ACTIONS) and the
    # how-to guide (the engine mingo/tools/howto.py, the guides in the packages' HOWTO) ---------

    def do_pc_do(self, action: str, **detail) -> dict:
        """«Alza il volume», «fammi uno screenshot», «blocca il PC»: done at once; what cannot be undone is asked."""
        if not pcdo.IS_WINDOWS and action not in ("battery_level", "ip_address", "pc_info") and not (IS_MACOS and action == "open_folder"):
            return reply("Questo lo posso fare solo su Windows.", kind="warn")
        handler = packages.find(self, f"act_{action}")  # act_<action> of the package with the action in its ACTIONS
        if handler is None:
            return reply(packages.switched_off(self, f"act_{action}") or "Non so ancora farlo.", kind="warn")
        try:
            answer = handler(**detail)
            if action in ("dark_mode", "light_mode"):  # the person asked for it: from now on theirs is this one
                keep = self.tool("keep_setting")
                if keep:
                    keep(["theme"])
            return answer
        except Exception:
            log.exception("PC action %s", action)
            return reply("Non ci sono riuscito questa volta.", kind="warn")

    def act_pc_do(self, action: str, **detail) -> dict:
        return self.do_pc_do(action, **detail)

    def do_howto(self, topic: str) -> dict:
        """«Come faccio uno screenshot?»: the steps from the guide, and, when Mingo can, the offer to do it."""
        off = packages.switched_off(self, topic)  # the guide is in a package: «come zippo» with files off
        if off:
            return reply(off, kind="warn")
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

    # ---- lessons, meetings, oral exams: the study package --------------------------------------

    def live_status(self) -> dict | None:
        live = self.state.get("study", {}).get("live")  # the microphone is one: listening and the island check it
        return live.status() if live else None

    # ---- writing with the voice (the Ctrl+Alt+D button is in the documents package) -------------

    def _on_dictation_change(self, active: bool, message: str) -> None:
        self.notify("Dettatura" if active else "Dettatura finita", message)
        self.events.push({"type": "dictation", "active": active, "text": message})
        self.on_dictation(active)

    # ---- the island ----------------------------------------------------------------

    ISLAND_MESSAGE_SECONDS = 9

    def island_say(self, text: str, kind: str = "info", seconds: float | None = None, more: bool = False,
                   voice: bool = False) -> None:
        """A short message in the island (an answer, a warning): it widens a moment, then goes back small.
        more: there is a longer answer, opened in the chat with «Leggi tutto». voice: it answers what was said aloud, in the
        same place and as big."""
        self.island_message = (text, kind, time.time() + (seconds or self.ISLAND_MESSAGE_SECONDS), more, voice)

    def island_ask(self, id: str, text: str, tail: str, buttons: list[dict], seconds: float = 30, more: bool = False,
                   voice: bool = False) -> None:
        """A question in the island with its buttons (answer.btn), for `seconds` from when it is seen. It never speaks
        and never opens the chat. `tail` is its second line, never cut (a day and an hour). more, voice: as island_say."""
        self.island_question = {"id": id, "text": text, "tail": tail, "buttons": buttons, "seconds": seconds,
                                "until": time.time() + seconds if voice else None, "more": more, "voice": voice}

    def _question_now(self) -> dict | None:
        ask = self.island_question
        return ask if ask and (not ask["until"] or ask["until"] > time.time()) else None

    def island_unask(self, id: str) -> None:
        """Answered elsewhere, or no longer true: the question goes away."""
        if self.island_question and self.island_question["id"] == id:
            self.island_question = None

    def island_press(self, id: str, n: int) -> None:
        """A button of the question in the island: Mingo does it and says it there, with the answer's first button."""
        question = self.island_question
        if not question or question["id"] != id or not 0 <= n < len(question["buttons"]):
            return
        self.quiet()  # it was reading the question, or listening for the answer
        self.island_question = None
        self.island_say(VOICE_WAIT, seconds=60, voice=question["voice"])  # a calendar on the internet may take some seconds
        answer = self.act(question["buttons"][n]["action"], question["buttons"][n]["args"])
        self.island_message = None
        if question["voice"] and answer.get("text"):
            return self.say_aloud(answer["text"], answer.get("kind", "info"), answer.get("blocks"))
        text, kind, blocks = answer.get("text", ""), answer.get("kind", "info"), answer.get("blocks") or []
        lines = [spoken(line) for line in text.split("\n\n") if line]
        if not lines:
            return
        self.last_answer = {"heard": "", "text": text, "blocks": blocks, "kind": kind}
        shown = " ".join(lines[:1] + lines[1:][-1:])  # what it did, and the last thing it says about it («Alla stessa ora hai già…»)
        buttons = [b for block in blocks for b in block.get("buttons", [])][:1]
        more = _more(text, blocks, shown, buttons)
        if buttons:
            self.island_ask(id + "+", self.sir(shown), "", buttons, seconds=12, more=more)
        else:
            self.island_say(self.sir(shown), kind, more=more)

    def listening(self) -> str:
        """Is the microphone open on what is said in the room («Ascolta sempre», in the everyday package)? "on",
        "lost" when the microphone does not answer, "" when it is closed."""
        tool = self.tool("listening")
        return tool(self) if tool else ""

    def act_last_answer(self) -> dict:
        """«Leggi tutto» in the island: the whole answer to what you asked aloud, in the chat (nothing done again)."""
        last = self.last_answer
        if not last:
            return reply("Non ho una risposta da mostrarti: chiedimi qualcosa.")
        asked = f"Mi hai chiesto: «{last['heard']}»\n\n" if last["heard"] else ""  # nothing: Mingo spoke first
        return {**{k: v for k, v in last.items() if k != "heard"}, "text": asked + last.get("text", "")}

    def sir(self, text: str) -> str:
        """What Mingo is about to say, with how the person wants to be called: «Fatto, signore.». With "": that alone."""
        title = appearance.normalize(self.settings.appearance)["call_me"]
        return titled(text, title) if text else title

    def say_aloud(self, text: str, kind: str = "info", blocks: list | None = None, asks: bool = False) -> None:
        """Written in the island and read aloud, the first sentences: an answer to what was said, or something Mingo says
        first. The whole of it is in the chat, with «Leggi tutto». Also with `speak_replies` off: that is for the answers
        written in the chat, who speaks to Mingo is answered aloud (■ makes it quiet). A question is then listened to for
        its answer; `asks`: it is one also without a «?» at the end."""
        said, blocks = spoken(text), blocks or []
        self.last_answer = {"heard": "", "text": text, "blocks": blocks, "kind": kind}
        buttons, asks = island_buttons(blocks), asks or said.endswith("?") or context.asks(text)
        more = _more(text, blocks, said, buttons)
        if said.endswith("?") and (names := context.read_out(blocks)):  # «Quale sposto? Dentista o cena da Paolo?»
            said = f"{said} {names}"
        elif said.endswith(":") and (rows := context.read_rows(blocks)):  # «Domani hai 2 impegni: dentista, domani alle 10:00; …»
            said = f"{said} {rows}"
        said = self.sir(said) if said else ""
        seconds = (30 if asks else 14 if more or buttons else self.ISLAND_MESSAGE_SECONDS) + len(said) / 10
        self.island_message = question = None
        self.island_unask("answer")
        if asks or buttons:
            question = re.split(r"(?<=[.!?])\s+", said)[-1]  # of a long answer that ends with one, what is there to answer
            self.island_ask("answer", question if question.endswith("?") and len(said) > 100 else said, "", buttons, seconds, more,
                            voice=True)
            question = self.island_question
        else:
            self.island_say(said or self.sir("Fatto."), kind, seconds, more, voice=True)
        if said and self.speaker.say(said):
            rest = VOICE_ANSWER + 2 if asks else ISLAND_REST[bool(more or buttons)]
            threading.Thread(target=self._close_soon, args=(question or self.island_message, rest), name="island-close", daemon=True).start()
        if asks:
            threading.Thread(target=self._listen_on, args=(question,), name="voice-answer", daemon=True).start()

    def _close_soon(self, shown: tuple | dict, rest: float) -> None:
        """What was read aloud does not stay in the island after the last word (the user, 2026-12-31): only `rest` seconds."""
        while self.speaker.speaking():
            time.sleep(0.05)
        until = time.time() + rest
        if self.island_message is shown:
            self.island_message = (*shown[:2], until, *shown[3:])
        elif self.island_question is shown:
            shown["until"] = until

    def _listen_on(self, question: dict) -> None:
        """Once its question has been read, Mingo listens for the answer by itself: no «Hey Mingo», no click. Not after ■,
        nor if the question is gone meanwhile (a button pressed, another request)."""
        while self.speaker.speaking() or self.voice_state:
            time.sleep(0.05)
        if self.island_question is not question or question.get("quiet") or self._answers >= VOICE_ANSWERS:
            return
        expect = self.tool("expect")  # the ear that is always open, when it is; or the island's microphone
        by_ear = bool(expect and expect(self, VOICE_ANSWER))
        if self._start_turn(by_ear):
            self._run_turn(by_ear, question)

    def quiet(self) -> None:
        """■: what is being said to Mingo is thrown away, or what it is thinking about, or what it reads stops. And it does
        not listen for an answer."""
        if self.island_question:
            self.island_question["quiet"] = True
        if self.voice_state == "listening":
            self.recorder.cancel()
        else:
            STOP.now()
            self.speaker.stop()

    def voice_turn(self) -> dict:
        """The island's microphone: you speak, Mingo does it and answers there and aloud, in a few words."""
        return self._run_turn(by_ear=False) if self._start_turn(by_ear=False) else {"cancelled": True}

    def hear(self, words: str, final: bool) -> None:
        """What is said to Mingo without touching the PC, from the ear that is always open (audio/ambient.py), on its
        thread: it returns at once. ("", False): «Hey Mingo» just heard, the island listens. (words, False): the words
        understood until now. (words, True): Mingo does it and answers, like voice_turn. ("", True): nobody said anything
        more, the island closes without a word. Not listened to while Mingo hears the island's microphone, or thinks."""
        words = clean_transcript(words)
        with self._turn:
            if time.monotonic() < self._ear_skip and (words or final):
                self._ear_skip = 0.0 if final else time.monotonic() + 5
                return
            if (words or not final) and self._start_turn(by_ear=True):
                threading.Thread(target=self._run_turn, args=(True,), name="voice-turn", daemon=True).start()
            if self.by_ear:
                self.voice_words, self._ear_at = words, time.monotonic()
                if final:
                    self._ear_done()

    def _start_turn(self, by_ear: bool) -> bool:
        """Mingo starts listening to a request; False if it is already busy with one, or its microphone is."""
        with self._turn:
            if self.voice_state or self.recorder.active:
                return False
            self.voice_state, self.voice_words, self.by_ear = "listening", "", by_ear
            self.recorder.cancelled, self.recorder.state, self.island_message = False, "", None
            if by_ear:  # its microphone is open already
                self.recorder.state, self._ear_at = "hearing", time.monotonic()
                self.recorder.stop_event.clear()
        self.speaker.stop()
        return True

    def _ear_done(self) -> None:
        self.by_ear, self.voice_state, self.recorder.state = False, "thinking", "done"
        self.recorder.stop_event.set()

    EAR_LOST = 20  # seconds without a word from the ear: it was closed in the middle of the phrase

    def _from_ear(self, wait: float | None) -> dict:
        """The request as the ear hears it (hear), in the way listen() gives the one of the microphone."""
        self.warm_ai()  # while the person speaks
        while not self.recorder.stop_event.wait(0.2):
            # a second more than the ear itself waits: the first words come after they are said
            if time.monotonic() - self._ear_at > (wait + 1 if wait and not self.voice_words else self.EAR_LOST):
                break
        with self._turn:
            if self.by_ear:
                if self.recorder.stop_event.is_set():  # ■ or send: the ear still hears the rest of the phrase, not for Mingo
                    self._ear_skip = time.monotonic() + 5
                else:
                    self.voice_words = ""  # half a phrase is never done
                self._ear_done()
        if self.recorder.cancelled:
            return {"cancelled": True}
        return {"text": self.voice_words}

    def _run_turn(self, by_ear: bool, question: dict | None = None) -> dict:
        """From listening to the answer, for both microphones: the island's and the ear's. question: what Mingo has just
        asked; when nobody answers it closes without a word, and only its buttons stay for a while."""
        try:
            self.speaker.prepare(*map(self.sir, VOICE_MEANWHILE))
            wait = VOICE_ANSWER if question else None
            heard = self._from_ear(wait) if by_ear else self.listen(quick=True, wait=wait)
            if question and not heard.get("text"):
                if self.island_question is question and (heard.get("cancelled") or not question["buttons"]):
                    self.island_question = None
                question["until"] = time.time() + ISLAND_REST[True]
                return heard
            if heard.get("cancelled"):
                self.island_say("Annullato.", "info", seconds=2)
                return heard
            if heard.get("error"):
                self.say_aloud(heard["error"], "warn")
                return heard
            if not heard["text"]:  # «Hey Mingo», and then nothing
                return heard
            words = self.voice_words = heard["text"]
            self.voice_state, self.voice_mode = "thinking", True
            self._answers = self._answers + 1 if question else 0
            ready = threading.Event()
            meanwhile = threading.Thread(target=self._meanwhile, args=(ready,), name="voice-meanwhile", daemon=True)
            meanwhile.start()
            try:
                pressed = self._answer_question(words, question)
                answer = pressed or self.handle(words, voice=True)
            finally:
                self.voice_mode = False
                ready.set()
            if answer.get("hush"):  # the next slide: seen, not said over who is presenting
                self.speaker.stop()
                self.last_answer = {"heard": words, **answer}
                return self.last_answer
            if answer.get("stopped"):
                self.speaker.stop()  # «Un momento.» was about to be said
                self.island_say("Mi sono fermato.", seconds=2, voice=True)
                return answer
            meanwhile.join(2)  # the answer does not cut «Un momento» in half; no longer: a file may be being read instead
            if question and not (pressed or self._did):  # not understood, twice: perhaps nobody is talking to Mingo
                self._answers = VOICE_ANSWERS
            text, kind, blocks = answer.get("text", ""), answer.get("kind", "info"), answer.get("blocks")
            if answer.get("silent") and self.speaker.speaking():  # «leggimi il file»: it is being read, not to be talked over
                self.island_say(self.sir(spoken(text)), kind, seconds=14, more=True, voice=True)
            else:
                # «Ecco come le metterei in ordine: …» waits for a yes; «Ascolto la lezione.» [Ferma] is done: it does not
                # listen, and does not answer aloud to the «buongiorno a tutti» of the class
                self.say_aloud(text, kind, blocks, asks=bool(self.asked or self.waiting and kind != "ok"))
            self.last_answer = {"heard": words, **answer}
            return self.last_answer
        finally:
            self.voice_state, self.by_ear = "", False
            self.recorder.cancelled = False

    def _meanwhile(self, ready: threading.Event) -> None:
        """The answer takes its time (the AI, the internet): a few words, never the same twice in a row, until they are said."""
        if ready.wait(VOICE_PATIENCE) or self.speaker.speaking():
            return
        self._meanwhiles += 1
        self.speaker.say(self.sir(VOICE_MEANWHILE[self._meanwhiles % len(VOICE_MEANWHILE)]))
        while self.speaker.speaking():
            time.sleep(0.05)

    def _answer_question(self, words: str, asked: dict | None = None) -> dict | None:
        """«Sì», «no» said to the question that is in the island: its button. None when it is something else. asked: the one
        Mingo was waiting for the answer to, whatever is in the island now."""
        ask, said = self._question_now(), router.normalize(words)
        ask = ask and (asked or ask)  # none any more: a button was pressed meanwhile
        if not ask or not ask["buttons"]:
            return None
        question = context.wants_yes(f"{ask['text']} {ask['tail']}")  # to a question «ok» is no thanks; to «Ho trovato 4 doppioni.» it is
        yes = (context.AGREES if question else YES).fullmatch(said.strip(" !.,")) or context.says_again(said.strip(" !.,"), ask["text"])
        no = context.REFUSES.fullmatch(said)
        if not (yes or no) or not (asked or question):
            return None
        button = next((b for b in ask["buttons"] if b["label"].startswith("Sì" if yes else "No")), None)
        if yes and not button:
            if len(ask["buttons"]) > 1:  # «Word o PDF?» › «sì»
                return None
            button = ask["buttons"][0]
        self.island_unask(ask["id"])
        self.waiting = self.asked = None
        answer = self.act(button["action"], button["args"]) if button else {}
        return answer if answer.get("text") else reply("Va bene.", kind="ok")

    def visual_view(self) -> dict:
        view = self.island_view()
        view["reading"] = self.speaker.speaking() and view["kind"] != "think"  # ■ makes it quiet; not «Un momento, signore.»
        view["appearance"] = appearance.normalize(self.settings.appearance)
        skin = self.visual_activity.current()
        if skin == "idle":
            skin = {"index": "search", "download": "transfer", "doc": "modify", "fix": "modify"}.get(view.get("kind"), "idle")
        view["skin"] = skin
        view["listening"] = self.listening()
        return view

    def island_view(self) -> dict:
        """What the island at the top of the screen says: what Mingo is doing now, the most important first."""
        def mb(n: int) -> str:
            return f"{n / 1024**2:,.0f} MB".replace(",", ".")

        words, ask = f"«{self.voice_words}»" if self.voice_words else "", self._question_now()
        # voice: what is said to Mingo and what it answers, in the same place, on two lines
        if self.voice_state == "listening" and self.recorder.cancelled and not (ask or self.island_message):  # ■: nothing is sent
            return {"text": "Annullato.", "kind": "say", "level": "", "busy": False, "voice": True}
        if self.voice_state == "thinking" or self.voice_state and self.recorder.state == "done":
            # with what it understood: who spoke sees at once if it is right
            return {"text": words or VOICE_THINKING, "tail": VOICE_THINKING if words else "", "kind": "think", "busy": True,
                    "voice": True}
        if self.voice_state:  # the island's microphone: send (paper plane) sends what you said, ■ throws it away
            now = words or (VOICE_LISTENING if self.recorder.state == "hearing" else VOICE_WAIT)
            view = {"text": now, "kind": "mic", "busy": True, "voice": True}
            return view | self._question_view(ask) | {"text": f"{ask['text']} {ask['tail']}".strip(), "tail": now} if ask else view
        if self.recorder.active and not self.dictation.active:
            if len(words) > 44:  # one line: the newest words
                words = "«…" + words[-43:].split(" ", 1)[-1]
            return {"text": words or "Ti ascolto… premi ■ quando hai finito", "kind": "mic", "busy": True}
        msg = self.island_message
        if msg and msg[2] > time.time():
            return {"text": msg[0], "kind": "say", "level": msg[1], "busy": False, "more": msg[3], "voice": msg[4]}
        if ask and not ask["until"] and self.island_free():
            ask["until"] = time.time() + ask["seconds"]
        if ask:
            return {"text": ask["text"], "tail": ask["tail"], "kind": "ask", "busy": False, "more": ask["more"],
                    "voice": ask["voice"]} | self._question_view(ask)
        if self.dictation.active:
            return {"text": "Dettatura: parla pure", "kind": "mic", "busy": True}
        st = self.live_status()
        if st:
            return {"text": f"Trascrivo «{st['title']}» · {st['elapsed']}", "kind": "mic", "busy": True}
        doc = self.state.get("documents", {})  # the documents package's state: a document being worked on
        if doc.get("busy"):
            last = next((e["text"] for e in reversed(self.events.since(0)) if e.get("type") == "doc_info"), "")
            return {"text": last or "Lavoro sul documento…", "kind": "doc", "busy": True}
        if doc.get("live_fix"):
            c = doc["live_fix"]
            return {"text": f"Correggo mentre scrivi «{c.name}» · {c.fixed} sistemate", "kind": "fix", "busy": True}
        for name, engine in (("l'IA", self.llm), ("la voce", self.whisper)):
            d = engine.download.state
            if d["active"]:
                pct = f" {d['done'] * 100 // d['total']}%" if d["total"] else ""
                # quiet: work in the background, said only to who looks (the mouse at the top). On the first run it
                # kept the island open for minutes over the person's windows (the user, 2026-12-03)
                return {"text": f"Scarico {name}{pct}" + (f" di {mb(d['total'])}" if d["total"] else ""),
                        "kind": "download", "busy": True, "quiet": True}
        if self.index.building:
            return {"text": "Imparo dove sono i tuoi file…", "kind": "index", "busy": True, "quiet": True}
        if self.speaker.speaking():
            return {"text": "Leggo ad alta voce…", "kind": "read", "busy": True}
        return {"text": "", "kind": "idle", "busy": False}

    @staticmethod
    def _question_view(ask: dict) -> dict:
        return {"id": ask["id"], "buttons": [b["label"] for b in ask["buttons"]]}

    def live_fix_status(self) -> dict | None:
        c = self.state.get("documents", {}).get("live_fix")  # the documents package's correction while you write
        return {"name": c.name, "fixed": c.fixed} if c else None

    # ---- button actions -----------------------------------------------------

    def act(self, name: str, args: dict) -> dict:
        self.asked, self.shown, self.undo_button = None, [], None  # a button pressed: what the answer asked is settled
        handler = getattr(self, f"act_{name}", None) or packages.find(self, f"act_{name}")
        log.info("action %s", name)  # which button ran (only its name): «who pressed Annulla?» is in the log
        if not handler:
            off = packages.switched_off(self, f"act_{name}")
            return reply(off, kind="warn") if off else reply("Azione sconosciuta.", kind="error")
        try:
            with STOP.during(), self.visual_activity.show(name, args):
                answer = handler(**args)
            if isinstance(answer, dict):
                self.conversation.note_files(answer)
            return answer
        except Stopped:
            return reply("Va bene, mi sono fermato.") | {"stopped": True}
        except EngineUnavailable as exc:
            return self.llm_missing(str(exc))
        except (ValueError, PermissionError, FileNotFoundError) as exc:
            return reply(str(exc), kind="warn")
        except Exception as exc:
            if network_problem(exc):
                log.info("action %s: no answer from the internet (%s)", name, type(exc).__name__)
                return reply(network_problem(exc), kind="warn")
            log.exception("action %s failed", name)
            return reply(f"Qualcosa è andato storto: {exc}", kind="error")

    def tool(self, name: str):
        """A tool of another package, or None when that package is off."""
        return packages.tool(self, name)

    def act_chat(self, text: str) -> dict:
        return self.handle(text)

    def act_dismiss_news(self, ts: float) -> dict:
        self.news.dismiss(float(ts))
        return {"text": "", "blocks": [], "silent": True}

    def act_open_tool(self, tool: str) -> dict:
        if system.open_windows_tool(tool):
            return reply("Fatto, l'ho aperto.", kind="ok") | {"silent": True}
        return reply("Questa funzione è disponibile solo su Windows.", kind="warn")

    def act_open_url(self, url: str, force: bool = False) -> dict:
        if force:
            browser.open_in_browser(browser.normalize_url(url))
            return reply("Ok, l'ho aperto. Non inserire password o dati della carta.", kind="warn")
        handler = packages.find(self, "do_open_site")  # lives in the everyday package
        return handler(url) if handler else reply(packages.switched_off(self, "do_open_site"), kind="warn")

    def quarantine(self, paths: list[Path], reason: str) -> dict:
        roots = self.roots()
        safe = [p for p in paths if p.exists() and files.is_allowed(p, roots)]
        if not safe:
            return reply("Non c'è più niente da spostare (i file sono già stati spostati o eliminati).", kind="warn")
        action_id, moved, freed = files.move_to_quarantine(self.log, safe, reason)
        self.reindex_moves(action_id)
        return reply(
            f"Fatto: {count(moved, 'file messo', 'file messi')} da parte, {files.human_size(freed)} liberati da dove erano. "
            "Restano in un'area sicura per 30 giorni, poi vanno nel Cestino.",
            undo_block(action_id), kind="ok")

    def reindex_moves(self, action_id: int | None) -> None:
        self.index.apply_moves(self.log.moves(action_id), keep_under=self.roots())

    def act_undo(self, id: int) -> dict:
        ignore = self.tool("ignore_restored")  # the Download watch, in the security package
        if ignore:
            ignore(self, self.log.paths_restored_by(int(id)))
        moves = self.log.moves(int(id))  # read first: a partial undo keeps only the failed moves
        restored, problems = self.log.undo(int(id))
        if not problems:
            self.news.drop_action(int(id))
        back = [(dst, src) for src, dst in moves if not Path(dst).exists()]
        self.index.apply_moves(back, keep_under=self.roots())
        text = f"Annullato: ho rimesso a posto {restored} file." if restored else "Annullato."
        if problems:  # never «Annullato» for what is still there
            text = (f"{text} Alcuni non li ho potuti ripristinare: " if restored else "Non ho annullato niente: ") + "; ".join(problems[:5])
        return reply(text, kind="ok" if not problems else "warn")

    def act_download_model(self) -> dict:
        self.llm.download.start()
        return reply("Sto scaricando il cervello IA. Puoi continuare a usarmi nel frattempo.",
                     {"type": "progress", "engine": "llm"}, kind="ok")

    def act_download_voice(self) -> dict:
        self.whisper.download.start()
        return reply("Riprovo a scaricare la voce.", {"type": "progress", "engine": "voice"})

    def act_download_ears(self) -> dict:
        self.ears.start_download()
        return reply("Riprovo a scaricare la voce.", {"type": "progress", "engine": "ears"})
