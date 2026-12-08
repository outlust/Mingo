"""Live transcription for lessons, meetings, conferences and oral exams.

Listens to the microphone, to the PC audio (an online call, a video lesson) or to both, transcribes phrase by
phrase and writes everything, with the time, into a Markdown file in Mingo's memory (Obsidian can open it), and,
if you chose one, into your own document too: at its end, after the date and time, in its format (the writers
are in mingo/packages/documents/writers.py). If that document closes, the copy in Mingo's memory goes on.
While it listens you can mark a phrase as «Importante» or «Non ho capito» (a button or Ctrl+Alt+I / Ctrl+Alt+N)
and add a picture of the slide on screen (Ctrl+Alt+F): both go into the transcription at the minute they belong to.
Afterwards the local AI can make a summary with key points and difficult words, explain a term using what
was said, and ask questions like an oral exam (see mingo/packages/study).
"""
import array
import logging
import queue
import re
import threading
import urllib.parse
from datetime import datetime
from pathlib import Path

from mingo.engines.engine import EngineUnavailable
from mingo.audio.voice import BLOCK, RATE, Speech, level, normalize, to_wav, wav_seconds

log = logging.getLogger(__name__)

SOURCES = {"mic": "microfono", "pc": "audio del PC", "both": "microfono e audio del PC"}
DAYS = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
          "novembre", "dicembre"]
START_PROMPT = "Trascrizione di una lezione in italiano, con punteggiatura e maiuscole corrette."


# ---- audio sources: 100 ms blocks of 16 kHz mono 16-bit, whatever the device gives -----------------

def to_16k_mono(data: bytes, channels: int, rate: int) -> bytes:
    """Any 16-bit PCM (stereo 48 kHz from the PC audio...) to what the recogniser wants, without numpy."""
    samples = array.array("h", data)
    if channels > 1:
        frames = len(samples) // channels
        samples = array.array("h", (sum(samples[i * channels:(i + 1) * channels]) // channels for i in range(frames)))
    if rate == RATE or not samples:
        return samples.tobytes()
    step = rate / RATE
    n = int(len(samples) / step)
    if step == int(step):  # 48 kHz: average each group of 3 samples (a simple low-pass)
        k = int(step)
        out = array.array("h", (sum(samples[i * k:i * k + k]) // k for i in range(n)))
    else:  # 44.1 kHz and others: linear interpolation
        last = len(samples) - 1
        out = array.array("h")
        for i in range(n):
            pos = i * step
            j = int(pos)
            frac = pos - j
            nxt = samples[j + 1] if j < last else samples[j]
            out.append(int(samples[j] * (1 - frac) + nxt * frac))
    return out.tobytes()


def mic_blocks(stop: threading.Event):
    try:
        import sounddevice as sd
        stream = sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK)
    except Exception as exc:
        raise EngineUnavailable("no_mic") from exc
    with stream:
        while not stop.is_set():
            chunk, _ = stream.read(BLOCK)
            yield bytes(chunk)


def pc_blocks(stop: threading.Event):
    """What the PC is playing (a Teams/Zoom call, a video lesson), via WASAPI loopback."""
    try:
        import pyaudiowpatch as pyaudio
    except ImportError as exc:
        raise EngineUnavailable("no_loopback") from exc
    pa = pyaudio.PyAudio()
    try:
        try:
            device = pa.get_default_wasapi_loopback()
        except (OSError, LookupError) as exc:
            raise EngineUnavailable("no_loopback") from exc
        channels, rate = int(device["maxInputChannels"]), int(device["defaultSampleRate"])
        frames = int(rate / 10)
        stream = pa.open(format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
                         input_device_index=device["index"], frames_per_buffer=frames)
        pending = b""
        try:
            while not stop.is_set():
                if stream.get_read_available() < frames:
                    # when the PC plays nothing, Windows sends nothing: a read would wait for ever and «basta
                    # ascoltare» would never stop it (seen on the real PC: still listening minutes after)
                    stop.wait(0.02)
                    continue
                pending += to_16k_mono(stream.read(frames, exception_on_overflow=False), channels, rate)
                while len(pending) >= BLOCK * 2:
                    yield pending[:BLOCK * 2]
                    pending = pending[BLOCK * 2:]
        finally:
            stream.stop_stream()
            stream.close()
    finally:
        pa.terminate()


def loopback_available() -> bool:
    """Can the PC audio be heard? (the component is installed and Windows has an output device to listen to)"""
    try:
        import pyaudiowpatch as pyaudio
    except ImportError:
        return False
    pa = pyaudio.PyAudio()
    try:
        pa.get_default_wasapi_loopback()
        return True
    except (OSError, LookupError):
        return False
    finally:
        pa.terminate()


def paired_blocks(stop: threading.Event, mic, pc):
    """Microphone and PC audio side by side, block by block: (yours, the call's). They are kept apart so each line
    can say who spoke; a source that stops (no PC audio) gives silence, and only both stopping ends it."""
    sources = (mic, pc)
    queues = [queue.Queue(maxsize=50) for _ in sources]
    errors: list[Exception] = []

    def pump(gen, q):
        try:
            for block in gen:
                q.put(block)
        except Exception as exc:
            errors.append(exc)
        q.put(None)

    for gen, q in zip(sources, queues):
        threading.Thread(target=pump, args=(gen, q), daemon=True).start()
    alive = [True, True]
    silence = bytes(BLOCK * 2)
    while not stop.is_set() and any(alive):
        pair = [silence, silence]
        for i, q in enumerate(queues):
            if not alive[i]:
                continue
            try:
                block = q.get(timeout=0.2)
            except queue.Empty:
                continue
            if block is None:
                alive[i] = False
                continue
            pair[i] = block
        if any(alive):
            yield tuple(pair)
    if errors and not any(alive):
        raise errors[0]


def same_words(mine: str, theirs: str) -> bool:
    """Is what the microphone heard the call coming out of the speakers? (most of its words are in what the PC
    audio said at the same moment). Without headphones every sentence of the call would come twice, once as yours."""
    words = re.findall(r"\w+", mine.lower())
    words = [w for w in words if len(w) >= 3] or words  # «sì», «ok»: the short words count only when alone
    if not words:
        return False
    heard = set(re.findall(r"\w+", theirs.lower()))
    return sum(w in heard for w in words) >= ECHO * len(words)


def without_repeats(text: str) -> str:
    """«Il citocromo c lavora. Il citocromo c lavora.»: the recogniser sometimes writes a sentence twice in a row
    (more often with a prompt): the second copy goes."""
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if not out or " ".join(re.findall(r"\w+", sentence.lower())) != " ".join(re.findall(r"\w+", out[-1].lower())):
            out.append(sentence)
    return " ".join(out)


ECHO = 0.6  # this part of the microphone's words in the call's: it is the call, heard again
SPEAKERS = {"me": "Io", "others": "Altri"}  # who speaks, when microphone and PC audio are both heard
# the marks you put on a phrase: (symbol in Markdown and Word, symbol in a plain text file, name)
MARKS = {"important": ("⭐", "(!)", "Importante"), "unclear": ("❓", "(?)", "Non ho capito")}
GRACE = 4.0  # a mark up to 4 s after a phrase ended is about that phrase: you react after hearing it
PICTURE_WAIT = 15.0  # a picture waits at most this long for the phrase said when it was taken (a piece is ≤ 12 s)


def marked(symbols: str, line: str) -> str:
    return f"{symbols} {line}" if symbols else line


def picture_name(when: float) -> str:
    return f"slide {stamp(when).replace(':', '.')}.png"


# ---- cutting the lesson into pieces for the recogniser ------------------------------------------------

class Chunker:
    """Cuts the audio into pieces of a few seconds without throwing anything away: a teacher far from the
    microphone, or the end of a phrase said quietly, is in the pieces too (only pure silence is skipped).
    A piece ends at a pause, or at the quietest moment after 8-12 s, so words are not cut in half.
    Each piece is (start, wav, (voice from, voice to)): where in it someone actually spoke, in seconds of the
    lesson, for the minute of the line and to know which phrase a mark was pressed on."""

    PAUSE = 6  # blocks of 100 ms: 0.6 s below the voice level ends a piece...
    MIN_PIECE = 40  # ...if it has at least 4 s
    MAX_PIECE = 120  # 12 s at most (longer pieces make the recogniser skip parts)
    SEARCH = 40  # the cut of a long piece goes in its quietest block of the last 4 s

    def __init__(self, speech: Speech | None = None):
        self.speech = speech if speech is not None else Speech()  # Silero VAD: a voice, not just a sound
        self.frames: list[bytes] = []
        self.levels: list[float] = []  # how much voice in each block: Silero's score, or the loudness
        self.floor: float | None = None  # the room noise (loudness only)
        self.consumed = 0  # blocks already given out: for the time of each piece
        self.quiet = 0

    def _threshold(self) -> float:
        """Voice: Silero sure enough, or (without it) clearly above the room noise."""
        if self.speech.available:
            return Speech.THRESHOLD
        return max(40.0, (self.floor or 24.0) * 2.5)

    def feed(self, block: bytes) -> list[tuple[float, bytes, tuple[float, float]]]:
        if self.speech.available:
            lvl = self.speech.score(block)
        else:
            lvl = level(block)
            # the noise follows the quietest moments at once, and rises only slowly: a long talk without pauses
            # is still a talk, not the new "silence"
            self.floor = min(lvl, 150.0) if self.floor is None else min(lvl, self.floor * 1.005 + 0.1)
        self.frames.append(block)
        self.levels.append(lvl)
        self.quiet = self.quiet + 1 if lvl < self._threshold() else 0
        n = len(self.frames)
        if n >= self.MIN_PIECE and self.quiet >= self.PAUSE:
            return self._cut(n)
        if n >= self.MAX_PIECE:
            window = self.levels[n - self.SEARCH:]
            return self._cut(n - self.SEARCH + window.index(min(window)) + 1)
        return []

    def flush(self) -> list[tuple[float, bytes, tuple[float, float]]]:
        return self._cut(len(self.frames)) if self.frames else []

    def _cut(self, at: int) -> list[tuple[float, bytes, tuple[float, float]]]:
        piece, levels = self.frames[:at], self.levels[:at]
        start = self.consumed * BLOCK / RATE
        self.frames, self.levels = self.frames[at:], self.levels[at:]
        self.consumed += at
        self.quiet = 0
        threshold = self._threshold()
        voiced = [i for i, lvl in enumerate(levels) if lvl >= threshold]
        if len(voiced) < 3:
            return []  # nobody spoke: silence makes the recogniser invent sentences
        spoke = (start + voiced[0] * BLOCK / RATE, start + (voiced[-1] + 1) * BLOCK / RATE)
        return [(start, to_wav(normalize(b"".join(piece))), spoke)]


# ---- the session ----------------------------------------------------------------------------------

def when_said(moment: datetime) -> str:
    """«martedì 2 dicembre 2026, ore 21:05»: in words, as a heading of notes is read."""
    return f"{DAYS[moment.weekday()]} {moment.day} {MONTHS[moment.month - 1]} {moment.year}, ore {moment:%H:%M}"


def stamp(seconds: float) -> str:
    seconds = int(seconds)
    h, m, s = seconds // 3600, seconds // 60 % 60, seconds % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class LiveSession:
    """One lesson or meeting: a capture thread, a transcribing thread, a Markdown file growing line by line."""

    def __init__(self, whisper, source: str, title: str, folder: Path, on_line, on_end, blocks=None, writer=None,
                 on_writer_lost=None):
        self.whisper = whisper  # a function: the voice engine can be replaced while Mingo runs
        self.source = source
        self.title = title
        self.on_line = on_line  # (seconds, text)
        self.on_end = on_end  # (session, reason)
        self.blocks = blocks or self._blocks
        self.lines: list[tuple[float, str]] = []
        self.started = datetime.now()
        self.stop_event = threading.Event()
        self.active = False
        self.behind = 0  # phrases waiting to be transcribed
        self.writer = writer  # your document, if you chose one (begin, line, end, close)
        self.target = writer.name if writer else ""  # its name, kept when the writer is gone
        self.on_writer_lost = on_writer_lost or (lambda writer, reason: None)
        self.written = 0  # phrases written into your document
        self.glossary: list[str] = []  # the course's words (mingo/tools/glossary.py): set while it already listens
        self.echoes = 0  # sentences of the call the microphone heard from the speakers, left out
        self.marks: list[tuple[str, float, str]] = []  # (kind, when, the phrase marked): «Importante», «Non ho capito»
        self.pictures: list[tuple[float, Path]] = []
        name = re.sub(r'[<>:"/\\|?*]', "", f"{self.started:%Y-%m-%d %H.%M} {title}").strip()
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / f"{name}.md"
        self._phrases: queue.Queue = queue.Queue()
        self._said: list[str] = []  # what was said, without who: the recogniser's context
        self._theirs: list[tuple[float, float, str]] = []  # the call's sentences (start, end, text): for the echo
        self._spans: list[tuple[float, float, str, str]] = []  # the phrases written: (start, end, stamp, text)
        self._pending: list[tuple[str, float, Path | None]] = []  # marks and pictures waiting for their phrase

    def _blocks(self, stop):
        if self.source == "mic":
            return mic_blocks(stop)
        if self.source == "pc":
            return pc_blocks(stop)
        return paired_blocks(stop, mic_blocks(stop), pc_blocks(stop))

    def start(self) -> None:
        self.active = True
        self.path.write_text(
            f"# {self.title}\n\n*{self.started:%d/%m/%Y, %H:%M} · trascrizione dal vivo di Mingo "
            f"({SOURCES[self.source]}). Può contenere errori di ascolto.*\n\n", encoding="utf-8")
        threading.Thread(target=self._capture, name="live-capture", daemon=True).start()
        threading.Thread(target=self._transcribe, name="live-transcribe", daemon=True).start()

    def stop(self) -> None:
        self.stop_event.set()

    def status(self) -> dict:
        # what the home, the island and the menu show while it listens
        return {"title": self.title, "source": SOURCES[self.source], "elapsed": stamp(self.elapsed), "behind": self.behind,
                "file": str(self.path), "lines": len(self.lines), "target": self.target}

    @property
    def elapsed(self) -> float:
        return (datetime.now() - self.started).total_seconds()

    def text(self) -> str:
        return " ".join(t for _, t in self.lines)

    # ---- marks and pictures, from any thread: they wait in the queue with the phrases, in order ----------

    def mark(self, kind: str, when: float | None = None) -> bool:
        """«Importante» or «Non ho capito» on what is being said now (or was just said)."""
        if kind not in MARKS or not self.active or self.stop_event.is_set():
            return False
        self._phrases.put(("event", (kind, self.elapsed if when is None else when, None), ""))
        return True

    def picture_folder(self) -> Path:
        return self.path.with_name(f"{self.path.stem} - immagini")

    def add_picture(self, path: Path, when: float | None = None) -> bool:
        """A picture (the slide on screen), saved by the caller: it goes after the phrase said at that moment."""
        if not self.active or self.stop_event.is_set():
            return False
        self._phrases.put(("event", ("picture", self.elapsed if when is None else when, path), ""))
        return True

    # Where a mark or a picture goes. It has the moment it was pressed (`when`, seconds of audio):
    # - the moment is inside a phrase: that phrase (a mark) or right after it (a picture);
    # - in the pause after a phrase: a mark goes on that phrase if within GRACE (you react after hearing it),
    #   otherwise on the next one; a picture goes before the next phrase;
    # - the phrase of that moment is not transcribed yet: it waits (self._pending) for it.

    def _event(self, kind: str, when: float, path: Path | None) -> None:
        if not self._spans or when > self._spans[-1][1]:
            self._pending.append((kind, when, path))  # its phrase is still to come
        elif kind == "picture":
            self._picture(when, path)
        else:
            self._mark_written(kind, next((sp for sp in reversed(self._spans) if sp[0] <= when), self._spans[0]))

    def _due(self, start: float, end: float) -> tuple[list[str], list, list]:
        """For the phrase about to be written (start, end): its marks, the pictures before it and after it. Marks
        pressed in the pause just after the phrase before go on that one now."""
        kinds, before, after, keep = [], [], [], []
        prev = self._spans[-1] if self._spans else None
        for kind, when, path in self._pending:
            if when > end:
                keep.append((kind, when, path))
            elif kind == "picture":
                (before if when < start else after).append((when, path))
            elif when < start and prev and when <= prev[1] + GRACE:
                self._mark_written(kind, prev)
            else:
                kinds.append(kind)
        self._pending = keep
        return list(dict.fromkeys(kinds)), before, after

    def _flush_pending(self, older_than: float | None = None) -> None:
        """Marks and pictures no phrase came for (the end, or a long silence): marks on the last phrase."""
        keep = []
        for kind, when, path in self._pending:
            if older_than is not None and when >= older_than:
                keep.append((kind, when, path))
            elif kind == "picture":
                self._picture(when, path)
            elif self._spans:
                self._mark_written(kind, self._spans[-1])
        self._pending = keep

    def _mark_written(self, kind: str, span: tuple[float, float, str, str]) -> None:
        start, _, at, text = span
        if any(k == kind and w == start for k, w, _ in self.marks):
            return
        self.marks.append((kind, start, text))
        try:  # Mingo's own copy: the symbol goes in front of that line
            body = self.path.read_text(encoding="utf-8")
            i = body.rfind(f"**[{at}]")
            if i >= 0:
                i = body.rfind("\n", 0, i) + 1
                self.path.write_text(body[:i] + MARKS[kind][0] + " " + body[i:], encoding="utf-8")
        except OSError:
            log.debug("cannot mark the line in Mingo's copy", exc_info=True)
        self._write("mark", at, kind)

    def _picture(self, when: float, path: Path) -> None:
        self.pictures.append((when, path))
        try:
            link = urllib.parse.quote(path.relative_to(self.path.parent).as_posix())
        except ValueError:
            link = path.as_uri()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(f"**[{stamp(when)}]** ![Slide delle {stamp(when)}]({link})\n\n")
        self._write("picture", stamp(when), path)

    def _capture(self) -> None:
        """Cuts the audio into pieces for the recogniser. Microphone and PC audio together (a pair of blocks) are
        cut apart: a piece of yours waits until the call's audio of the same moment is cut too, so the recogniser
        has the call's sentence first and can tell your piece is only the call heard from the speakers."""
        chunker, theirs = Chunker(), Chunker()
        waiting: list[tuple] = []  # your pieces, waiting for the call's audio of the same moment
        paired = False
        reason = ""

        def put(when, wav, spoke, who=""):
            self._phrases.put((spoke, wav, who))
            self.behind = self._phrases.qsize()

        def release(until: float | None = None):
            while waiting and (until is None or waiting[0][0] + wav_seconds(waiting[0][1]) <= until):
                put(*waiting.pop(0), "me")
        try:
            for block in self.blocks(self.stop_event):
                if isinstance(block, tuple):
                    paired = True
                    waiting.extend(chunker.feed(block[0]))
                    for piece in theirs.feed(block[1]):
                        put(*piece, "others")
                    release(theirs.consumed * BLOCK / RATE)
                else:
                    for piece in chunker.feed(block):
                        put(*piece)
                if self.stop_event.is_set():
                    break
            if paired:
                for piece in theirs.flush():
                    put(*piece, "others")
                waiting.extend(chunker.flush())
                release()
            else:
                for piece in chunker.flush():
                    put(*piece)
        except EngineUnavailable as exc:
            reason = str(exc)
        except Exception:
            log.exception("live capture failed")
            reason = "no_mic"
        self._phrases.put(("end", reason, ""))

    def heading(self) -> str:
        return f"{self.title} · {when_said(self.started)}"

    def prompt(self) -> str:
        """What the recogniser reads as «said before»: the course's words, then the last thing said (without who
        said it, or it would start writing «Io:» itself). Measured with Piper reading 8 lesson sentences (117
        words): 29 wrong words without the course's words, 17 with them as glossary.terms gives them (300
        characters, words not said among them too), 9 with only the words said."""
        context = " ".join(self._said)[-200:]
        words = f"Termini della lezione: {', '.join(self.glossary)}." if self.glossary else ""
        if len(context) <= 20:
            return f"{START_PROMPT} {words}".strip()
        return f"{words} {context}".strip()

    def _write(self, call: str, *args) -> None:
        """Into your document too; if it cannot take more (closed, Word gone), only into Mingo's copy from now on."""
        if not self.writer:
            return
        try:
            getattr(self.writer, call)(*args)
            self.written += call == "line"
        except Exception as exc:
            reason = str(exc) if isinstance(exc, EngineUnavailable) else "error"
            log.warning("live transcription: cannot write into the document any more (%s)", reason, exc_info=True)
            writer, self.writer = self.writer, None
            try:
                writer.close()
            except Exception:
                pass
            self.on_writer_lost(writer, reason)

    def _transcribe(self) -> None:
        reason = ""
        # the date and time first, before anything is heard: you see at once where the lesson will go
        self._write("begin", self.heading(), f"Trascrizione dal vivo di Mingo ({SOURCES[self.source]}): "
                                             "può contenere errori di ascolto.")
        while True:
            try:
                when, item, who = self._phrases.get(timeout=2)
            except queue.Empty:  # quiet for a while: what no phrase came for goes in now
                self._flush_pending(older_than=self.elapsed - PICTURE_WAIT)
                continue
            self.behind = self._phrases.qsize()
            if when == "end":
                reason = item
                break
            if when == "event":
                self._event(*item)
                continue
            when, end = when  # where the voice is in the piece: the minute of the line, the phrase of a mark
            try:
                heard = self.whisper().transcribe(item, prompt=self.prompt(), raw=True)
            except EngineUnavailable as exc:
                reason = str(exc)
                self.stop_event.set()
                continue
            except Exception:
                log.exception("live transcription failed")
                continue
            heard = without_repeats(heard.strip())
            if not heard or heard in ("...", "."):
                continue
            if who == "others":
                self._theirs = [t for t in self._theirs if t[1] > end - 60] + [(when, end, heard)]
            elif who == "me":
                at_once = " ".join(t for a, b, t in self._theirs if a < end + 3 and b > when - 3)
                if at_once and same_words(heard, at_once):
                    self.echoes += 1  # the call, from the speakers: already written as theirs
                    continue
            label = SPEAKERS.get(who, "")
            kinds, before, after = self._due(when, end)
            for at, path in before:
                self._picture(at, path)
            self._said.append(heard)
            self.lines.append((when, f"{label}: {heard}" if label else heard))
            self._spans.append((when, end, stamp(when), heard))
            self.marks += [(kind, when, heard) for kind in kinds]
            symbols = " ".join(MARKS[k][0] for k in kinds)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(marked(symbols, f"**[{stamp(when)}]{' ' + label + ':' if label else ''}** {heard}") + "\n\n")
            self._write("line", stamp(when), heard, label, kinds)
            self.on_line(when, marked(symbols, f"{label}: {heard}" if label else heard))
            for at, path in after:
                self._picture(at, path)
        self._flush_pending()
        minutes = max(1, round(self.elapsed / 60))
        self._write("end", f"Fine della trascrizione: ore {datetime.now():%H:%M}, "
                           f"{minutes} {'minuto' if minutes == 1 else 'minuti'}.")
        self.active = False
        self.on_end(self, reason)
