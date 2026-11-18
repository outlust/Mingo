"""Live transcription for lessons, meetings, conferences and oral exams.

Listens to the microphone, to the PC audio (an online call, a video lesson) or to both, transcribes phrase by
phrase and writes everything, with the time, into a Markdown file in Mingo's memory (Obsidian can open it).
Afterwards the local AI can make a summary with key points and difficult words, explain a term using what
was said, and ask questions like an oral exam (see mingo/packages/study).
"""
import array
import logging
import queue
import re
import threading
from datetime import datetime
from pathlib import Path

from mingo.engines.engine import EngineUnavailable
from mingo.audio.voice import BLOCK, RATE, Speech, level, normalize, to_wav

log = logging.getLogger(__name__)

SOURCES = {"mic": "microfono", "pc": "audio del PC", "both": "microfono e audio del PC"}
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


def mixed_blocks(stop: threading.Event, *sources):
    """Microphone and PC audio together (you, and the people in the call): their blocks are added up."""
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
    alive = [True] * len(sources)
    while not stop.is_set() and any(alive):
        mixed = array.array("h", bytes(BLOCK * 2))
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
            for j, s in enumerate(array.array("h", block)):
                mixed[j] = max(-32768, min(32767, mixed[j] + s))
        yield mixed.tobytes()
    if errors and not any(alive):
        raise errors[0]


# ---- cutting the lesson into pieces for the recogniser ------------------------------------------------

class Chunker:
    """Cuts the audio into pieces of a few seconds without throwing anything away: a teacher far from the
    microphone, or the end of a phrase said quietly, is in the pieces too (only pure silence is skipped).
    A piece ends at a pause, or at the quietest moment after 8-12 s, so words are not cut in half."""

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

    def feed(self, block: bytes) -> list[tuple[float, bytes]]:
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

    def flush(self) -> list[tuple[float, bytes]]:
        return self._cut(len(self.frames)) if self.frames else []

    def _cut(self, at: int) -> list[tuple[float, bytes]]:
        piece, levels = self.frames[:at], self.levels[:at]
        start = self.consumed * BLOCK / RATE
        self.frames, self.levels = self.frames[at:], self.levels[at:]
        self.consumed += at
        self.quiet = 0
        threshold = self._threshold()
        if sum(lvl >= threshold for lvl in levels) < 3:
            return []  # nobody spoke: silence makes the recogniser invent sentences
        return [(start, to_wav(normalize(b"".join(piece))))]


# ---- the session ----------------------------------------------------------------------------------

def stamp(seconds: float) -> str:
    seconds = int(seconds)
    h, m, s = seconds // 3600, seconds // 60 % 60, seconds % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


class LiveSession:
    """One lesson or meeting: a capture thread, a transcribing thread, a Markdown file growing line by line."""

    def __init__(self, whisper, source: str, title: str, folder: Path, on_line, on_end, blocks=None):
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
        name = re.sub(r'[<>:"/\\|?*]', "", f"{self.started:%Y-%m-%d %H.%M} {title}").strip()
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / f"{name}.md"
        self._phrases: queue.Queue = queue.Queue()

    def _blocks(self, stop):
        if self.source == "mic":
            return mic_blocks(stop)
        if self.source == "pc":
            return pc_blocks(stop)
        return mixed_blocks(stop, mic_blocks(stop), pc_blocks(stop))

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
                "file": str(self.path), "lines": len(self.lines)}

    @property
    def elapsed(self) -> float:
        return (datetime.now() - self.started).total_seconds()

    def text(self) -> str:
        return " ".join(t for _, t in self.lines)

    def _capture(self) -> None:
        chunker = Chunker()
        reason = ""
        try:
            for block in self.blocks(self.stop_event):
                for when, wav in chunker.feed(block):
                    self._phrases.put((when, wav))
                    self.behind = self._phrases.qsize()
                if self.stop_event.is_set():
                    break
            for when, wav in chunker.flush():
                self._phrases.put((when, wav))
        except EngineUnavailable as exc:
            reason = str(exc)
        except Exception:
            log.exception("live capture failed")
            reason = "no_mic"
        self._phrases.put(("end", reason))

    def _transcribe(self) -> None:
        reason = ""
        while True:
            when, item = self._phrases.get()
            self.behind = self._phrases.qsize()
            if when == "end":
                reason = item
                break
            try:
                context = self.text()[-200:]
                heard = self.whisper().transcribe(item, prompt=context if len(context) > 20 else START_PROMPT, raw=True)
            except EngineUnavailable as exc:
                reason = str(exc)
                self.stop_event.set()
                continue
            except Exception:
                log.exception("live transcription failed")
                continue
            heard = heard.strip()
            if not heard or heard in ("...", "."):
                continue
            self.lines.append((when, heard))
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(f"**[{stamp(when)}]** {heard}\n\n")
            self.on_line(when, heard)
        self.active = False
        self.on_end(self, reason)
