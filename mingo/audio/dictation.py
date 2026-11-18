"""Dictation: Mingo writes what you say into the program in front (Word, an e-mail, Notepad...), phrase by
phrase, while you keep talking. Spoken commands: "a capo", "nuovo paragrafo", "virgola", "punto",
"punto interrogativo", "cancella" (the last phrase), "fine dettatura"."""
import logging
import queue
import re
import threading

from mingo.engines.engine import EngineUnavailable
from mingo.core.memory import normalize

log = logging.getLogger(__name__)

START_PROMPT = "Testo dettato in italiano, con la punteggiatura e le maiuscole giuste."
STOP_WORDS = {"fine dettatura", "stop dettatura", "basta dettatura", "ferma dettatura", "termina dettatura",
              "smetti di scrivere", "fine"}
UNDO_WORDS = {"cancella", "cancella l ultima frase", "cancella ultima frase", "cancella quello che ho detto",
              "annulla", "togli l ultima frase"}
# said alone, or at the end of a phrase
WHOLE = {"a capo": "\n", "vai a capo": "\n", "nuova riga": "\n", "nuovo paragrafo": "\n\n", "paragrafo": "\n\n",
         "punto": ".", "virgola": ",", "punto e virgola": ";", "due punti": ":", "punto interrogativo": "?",
         "punto esclamativo": "!", "apri parentesi": " (", "chiudi parentesi": ")", "trattino": " -"}
# safe anywhere in a phrase: nobody writes these words in a text
INLINE = [(r"\s*\bpunto e virgola\b", ";"), (r"\s*\bpunto interrogativo\b", "?"), (r"\s*\bpunto esclamativo\b", "!"),
          (r"\s*\bvirgola\b", ","), (r"\s*\b(?:vai )?a capo\b\s*", "\n"), (r"\s*\bnuovo paragrafo\b\s*", "\n\n")]


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s']", " ", normalize(text)).replace("'", " ").split())


def format_phrase(heard: str, before: str) -> tuple[str, str | None]:
    """What to type for a heard phrase, given the text written so far.
    Returns (text, command) where command is None, "undo" or "stop"."""
    plain = _plain(heard)
    if not plain:
        return "", None
    if plain in STOP_WORDS:
        return "", "stop"
    if plain in UNDO_WORDS:
        return "", "undo"
    if plain in WHOLE:
        symbol = WHOLE[plain]
        if before.endswith((".", ",", ";", ":", "?", "!")) and symbol in ".,;:?!":
            return "\b" + symbol, None  # "Ciao." + "virgola" -> "Ciao,"
        return symbol, None
    text = heard.strip()
    for pattern, symbol in INLINE:
        text = re.sub(pattern, symbol, text, flags=re.I)
    m = re.search(r"\s*\b(punto|due punti)[.!]?$", text, re.I)  # "... e poi basta punto"
    if m:
        text = text[:m.start()].rstrip(" .,") + (":" if m.group(1).lower() == "due punti" else ".")
    text = re.sub(r"\s+([,.;:?!)])", r"\1", text)
    text = re.sub(r"([,.;:?!])(?=[^\s\n\d)])", r"\1 ", text).replace(" \n", "\n").replace("\n ", "\n")
    if not before or before.endswith(("\n", ".", "?", "!")):
        text = text[:1].upper() + text[1:]
    if before and not before.endswith((" ", "\n", "(")) and not text.startswith(("\n", ",", ".", ";", ":", "?", "!", ")")):
        text = " " + text
    return text, None


class Dictation:
    """Runs a dictation: one thread listens, another transcribes and types, so nothing said is lost."""

    def __init__(self, recorder, whisper, type_text, backspace, on_change):
        self.recorder = recorder
        self.whisper = whisper  # a function: the voice engine can be replaced while Mingo runs
        self.type_text = type_text
        self.backspace = backspace
        self.on_change = on_change  # (active: bool, message: str)
        self.active = False
        self.written: list[str] = []
        self._phrases: queue.Queue = queue.Queue()
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self.active:
                return
            self.active = True
            self.written = []
        # announced first: a very short dictation must not end before it is shown as started
        self.on_change(True, "Ti ascolto: parla pure, scrivo io. Per finire premi di nuovo Ctrl+Alt+D o di' «fine dettatura».")
        threading.Thread(target=self._listen, name="dictation-mic", daemon=True).start()
        threading.Thread(target=self._write, name="dictation-writer", daemon=True).start()

    def stop(self) -> None:
        if self.active:
            self.recorder.stop()

    def toggle(self) -> None:
        self.stop() if self.active else self.start()

    def _listen(self) -> None:
        try:
            for wav in self.recorder.phrases():
                self._phrases.put(wav)
        except EngineUnavailable as exc:
            self._phrases.put(exc)
        except Exception:
            log.exception("dictation microphone failed")
            self._phrases.put(EngineUnavailable("no_mic"))
        self._phrases.put(None)

    def _write(self) -> None:
        reason, said_stop = "", False
        while True:
            item = self._phrases.get()
            if item is None:
                break
            if said_stop:
                continue  # words caught after "fine dettatura" are not part of the text
            if isinstance(item, EngineUnavailable):
                reason = str(item)
                continue
            try:
                heard = self.whisper().transcribe(item, prompt=self._context(), raw=True)
            except EngineUnavailable as exc:
                reason = str(exc)
                self.recorder.stop()
                continue
            except Exception:
                log.exception("dictation transcription failed")
                continue
            text, command = format_phrase(heard, "".join(self.written))
            if command == "stop":
                said_stop = True
                self.recorder.stop()
            elif command == "undo" and self.written:
                last = self.written.pop()
                self.backspace(len(last))
            elif text.startswith("\b"):
                self.backspace(1)
                self.type_text(text[1:])
                self.written[-1:] = [self.written[-1][:-1] + text[1:]] if self.written else [text[1:]]
            elif text:
                self.type_text(text)
                self.written.append(text)
        with self._lock:
            self.active = False
        words = len("".join(self.written).split())
        self.on_change(False, {"no_mic": "Non trovo il microfono: controlla che sia collegato.",
                               "missing": "Prima devo scaricare la voce: riprova tra qualche minuto."}.get(
            reason, f"Dettatura finita: ho scritto {words} parole." if words else "Dettatura finita."))

    def _context(self) -> str:
        """The last words written: the recogniser continues them with the right punctuation and spelling."""
        text = "".join(self.written)[-200:]
        return text if len(text) > 20 else START_PROMPT
