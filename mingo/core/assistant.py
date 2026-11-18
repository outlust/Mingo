import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from mingo.understanding import classifier, problems, router
from mingo.engines import machine
from mingo import packages
from mingo.desktop import winsys
from mingo.audio.dictation import Dictation
from mingo.core.actions import ActionLog
from mingo.core.answer import HELP_EXAMPLES, btn, checks, reply, settings_btn, together, undo_block
from mingo.engines.background import News
from mingo.cloud.bridge import Bridge
from mingo.cloud.google import Drive, GoogleAccount, GoogleError, NotConnected
from mingo.core.config import IS_WINDOWS, LLM_MODELS, VOICE_MODELS, Settings, data_dir, user_folders
from mingo.engines.engine import EngineUnavailable
from mingo.engines.llm import LocalLLM, unavailable_message
from mingo.core.memory import Memory
from mingo.tools import browser, files, fixit, howto, pcdo, system
from mingo.audio import speech
from mingo.audio.speech import Speaker
from mingo.audio.voice import Recorder, Whisper, voice_message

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



# The island's microphone listens until you press it again: a pause to think never cuts what you say (measured in
# packaging/voice_scenarios.py: any automatic end cut long requests). Only safety nets: nobody talks for 15 s,
# a minute of silence after you spoke (you forgot it on), 3 minutes in all.
ISLAND_LISTEN = {"max_seconds": 180, "silence_after_speech": 60, "wait_for_speech": 15}


def spoken(text: str) -> str:
    """The first sentences of an answer, without lists and symbols: what Mingo says aloud."""
    text = re.sub(r"[*_#`•→]", " ", text.split("\n")[0])
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(sentences[:2]).strip()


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
        self.recorder = Recorder()
        self.dictation = Dictation(self.recorder, lambda: self.whisper, winsys.type_text, winsys.backspace,
                                   self._on_dictation_change)
        self.foreground = winsys.ForegroundTracker()  # started by the desktop app
        self.voice_mode = False  # a request said aloud from the island: the answer is spoken and short
        self.voice_state = ""  # "listening", "thinking" while a voice turn runs
        self.island_message: tuple[str, str, float] | None = None  # (text, kind, until): shown in the island
        self.last_answer: dict | None = None  # the whole answer to the last request said aloud: «Leggi tutto»
        self.last_files: list[str] = []  # the files of the last answer, for "aprilo", "il secondo"
        self.on_dictation = lambda active: None  # the tray icon turns red while dictating
        self.speaker = Speaker()
        self.google = GoogleAccount()
        self.drive = Drive(self.google)
        self.bridge = Bridge(self, self.drive)
        self.events = EventBus()
        self.news = News()
        self.index = files.FileIndex(self.roots)
        self.plans: dict[str, dict] = {}
        self.notify = lambda title, text: None
        self.state: dict = {}  # each package keeps its own things here, under its NAME

    def start_background(self) -> None:
        if self.index.is_stale():
            self.index.build_async()
        threading.Thread(target=files.empty_old_quarantine, daemon=True).start()
        for p in packages.on(self):
            if hasattr(p, "start"):
                p.start(self)

    def roots(self) -> list[Path]:
        extra = list(self.settings.extra_folders) + [str(p) for p in self.memory.places().values()]
        return files.allowed_roots(extra)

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

    # ---- how much of the PC Mingo uses (mingo/engines/machine.py) ---------------------------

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
        busy = self.live_status() or self.dictation.active or self.recorder.active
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
            for p in packages.on(self):  # the package whose guard this is starts or stops it
                if key in p.SETTINGS and hasattr(p, "start"):
                    p.start(self)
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
        if self.live_status():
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

    def handle(self, text: str) -> dict:
        try:
            quiz = packages.find(self, "do_quiz_answer")  # the study package's oral exam takes the answers first
            answer = quiz and quiz(text)  # inside the try: a stopped AI must not lock the chat
            if answer:
                return answer
            intent = router.route_followup(text, len(self.last_files)) if self.last_files else None
            intent = intent or router.route(text)
            if intent is None:
                intent = self._guess(text)
            if intent is None:
                intent = self._llm_route(text)
            if intent is None:
                return self._not_understood(text)
            handler = self.handler(intent.name)
            if not handler:
                off = packages.switched_off(self, f"do_{intent.name}")
                return reply(off, kind="warn") if off else self._not_understood(text)
            return handler(**intent.args) if intent.name != "chat" else handler(text)
        except EngineUnavailable as exc:
            return self.llm_missing(str(exc))
        except PermissionError as exc:
            return reply(str(exc), kind="warn")
        except Exception as exc:
            log.exception("handling %r failed", text[:80])
            return reply(f"Qualcosa è andato storto: {exc}", kind="error")

    def handler(self, name: str):
        """do_<name> of the core or of a package that is on; None if there is none (or its package is off)."""
        return getattr(self, f"do_{name}", None) or packages.find(self, f"do_{name}")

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

    def _guesses(self, text: str) -> list[tuple[str, float]]:
        """The tiny model's best labels that Mingo may run on a guess (never the risky ones)."""
        try:
            return [(label, p) for label, p in classifier.top(text) if classifier.to_intent(label)]
        except Exception:  # a missing or broken model file must not stop the chat
            log.exception("tiny model failed on %r", text[:80])
            return []

    def _guess(self, text: str) -> router.Intent | None:
        """«mio nipote dice che la stampamte non va»: the rules did not understand, the tiny model is sure."""
        best = self._guesses(text)[:1]
        return classifier.to_intent(best[0][0]) if best and best[0][1] >= classifier.SURE else None

    def act_guess(self, label: str) -> dict:
        """The «Intendi…?» button: run what the person picked."""
        intent = classifier.to_intent(label)
        handler = intent and self.handler(intent.name)
        if not handler:
            off = intent and packages.switched_off(self, f"do_{intent.name}")
            return reply(off or "Questo da qui non lo so fare.", kind="warn")
        return handler(**intent.args)

    def _not_understood(self, text: str) -> dict:
        state = self.llm.status()["state"]
        suggestions = {"type": "chips", "items": HELP_EXAMPLES[:6]}
        guesses = [g for g in self._guesses(text) if g[1] >= 0.05]
        if guesses:  # «Intendi: la stampante non stampa?»: one click instead of saying it again
            suggestions = {"type": "buttons", "buttons": [
                btn(f"Intendi: {classifier.describe(label)}?", "guess", {"label": label})
                for label, _ in guesses]}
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
        if IS_WINDOWS:
            user32, kernel32 = winsys._dlls()
            ok = winsys.write_clipboard(user32, kernel32, text)
        return reply("Copiato: incollalo con Ctrl+V." if ok else f"«{text}»", kind="ok" if ok else "info")

    def do_undo_last(self) -> dict:
        for item in self.log.recent(10):
            if item["undoable"]:
                return self.act_undo(item["id"])
        return reply("Non c'è niente da annullare.")

    def llm_if_ready(self):
        return self.llm if self.llm.status()["state"] in ("ready", "running") else None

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

    # ---- Mingo as an IT helper (mingo/tools/fixit.py) -----------------------------------------------------

    def do_fix_pc(self, problem: str) -> dict:
        """«Non mi va internet», «le cuffie non si sentono»: Mingo looks, fixes what is safe to fix, and says the
        rest in a few plain steps, with the right Windows page one click away."""
        entry = problems.entry(problem)
        entry = entry and problems.entry(entry.get("same_as", problem))  # cert_error is answered by the time check
        if entry is None:
            return reply("Non conosco ancora questo problema: dimmi meglio cosa succede.", kind="warn")
        off = packages.switched_off(self, entry["id"])
        if off:
            return reply(off, kind="warn")
        if entry.get("guide"):
            return self._from_guide(entry)
        if not fixit.IS_WINDOWS:
            return reply("Posso controllarlo solo su Windows.", kind="warn")
        # its own check, then its related ones in cascade, in one answer: «le cuffie non si collegano» may be the
        # Bluetooth, the sound, or both. Related guides are not run, only checks; a package off is skipped.
        related = [problems.entry(r) for r in entry.get("related", []) if r != entry["id"]]
        answers = []
        for e in [entry] + [r for r in related if r and r.get("fix") and not packages.switched_off(self, r["id"])]:
            try:
                answers.append(e["fix"](self))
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

    # ---- doing things on the PC (mingo/tools/pcdo.py) and the how-to guide (mingo/tools/howto.py) ---------

    def do_pc_do(self, action: str, **detail) -> dict:
        """«Alza il volume», «fammi uno screenshot», «blocca il PC»: done at once; what cannot be undone is asked."""
        if not pcdo.IS_WINDOWS and action not in ("battery_level", "ip_address", "pc_info"):
            return reply("Questo lo posso fare solo su Windows.", kind="warn")
        handler = getattr(self, f"_do_{action}", None) or packages.find(self, f"act_{action}")  # «accendi il Bluetooth»
        if handler is None:
            return reply(packages.switched_off(self, f"act_{action}") or "Non so ancora farlo.", kind="warn")
        try:
            return handler(**detail)
        except Exception:
            log.exception("PC action %s", action)
            return reply("Non ci sono riuscito questa volta.", kind="warn")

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
                return {"text": f"Scarico {name}{pct}" + (f" di {mb(d['total'])}" if d["total"] else ""),
                        "kind": "download", "busy": True}
        if self.index.building:
            return {"text": "Imparo dove sono i tuoi file…", "kind": "index", "busy": True}
        return {"text": "", "kind": "idle", "busy": False}

    def live_fix_status(self) -> dict | None:
        c = self.state.get("documents", {}).get("live_fix")  # the documents package's correction while you write
        return {"name": c.name, "fixed": c.fixed} if c else None

    # ---- button actions -----------------------------------------------------

    def act(self, name: str, args: dict) -> dict:
        handler = getattr(self, f"act_{name}", None) or packages.find(self, f"act_{name}")
        if not handler:
            off = packages.switched_off(self, f"act_{name}")
            return reply(off, kind="warn") if off else reply("Azione sconosciuta.", kind="error")
        try:
            return handler(**args)
        except EngineUnavailable as exc:
            return self.llm_missing(str(exc))
        except (ValueError, PermissionError, FileNotFoundError) as exc:
            return reply(str(exc), kind="warn")
        except Exception as exc:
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
            f"Fatto: {moved} file messi da parte, {files.human_size(freed)} liberati da dove erano. "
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
