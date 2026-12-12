import array
import logging
import io
import json
import re
import threading
from collections import deque
import time
import urllib.request
import uuid
import wave
from pathlib import Path

from mingo.core.config import VOICE_MODELS
from mingo.engines.engine import EngineUnavailable, ManagedServer
from mingo.engines.machine import engine_threads

RATE = 16000
BLOCK = 1600  # 100 ms
AUDIO_CTX_MIN = 750  # never shorter than this: very short contexts make the recogniser invent text
SLOW_SECONDS = 8.0  # a short phrase that takes longer than this to understand makes the voice feel broken
# Context for the recogniser: Mingo's words and a punctuated Italian sentence, so it writes them right.
# It must not end with words people start with: the recogniser skips them, taking them as already said
# (with "... prendi un appunto." at the end, medium dropped "Prendi un appunto" from the dictation).
PROMPT = "Ciao Mingo, prendi un appunto e trova la bolletta della luce in PDF. Metti in ordine Download, Desktop e Documenti sul computer."
NOISE = re.compile(
    r"\[[^\]]*\]|\((?:musica|applausi|risate|silenzio)\)|sottotitoli (?:creati|a cura|e revisione)[^.]*(?:amara\.org|qtss)\.?"
    r"|grazie (?:a tutti )?per la visione\.?", re.I)

log = logging.getLogger(__name__)


class Whisper(ManagedServer):
    """whisper.cpp's whisper-server: offline Italian speech-to-text."""

    binary_name = "whisper-server"
    binary_subdir = "whisper"
    health_path = "/health"
    idle_shutdown = 300

    def __init__(self, model: dict):
        super().__init__(model)
        self.legacy_files = tuple(m["file"] for m in VOICE_MODELS.values() if m["file"] != model["file"])
        self.recent: deque[float] = deque(maxlen=3)  # seconds taken by the last short phrases

    def too_slow(self) -> bool:
        """Measured on this PC: the last three short phrases all took too long."""
        return len(self.recent) == self.recent.maxlen and min(self.recent) > SLOW_SECONDS

    def command(self, binary: Path) -> list[str]:
        threads = engine_threads(cap=10)  # measured on a 12-core laptop: 10 threads ~14% faster than 8
        return [
            str(binary), "-m", str(self.loaded_model), "--host", "127.0.0.1", "--port", str(self.port),
            "-l", "it", "-t", str(threads), "-nt",
        ]

    def transcribe(self, wav: bytes, prompt: str = PROMPT, raw: bool = False, fast: bool = False,
                   live: bool = False) -> str:
        """raw: keep punctuation as heard (dictation); otherwise a cleaned command. fast: a short command from the
        island, two guesses at a time instead of five (quicker answer, the prompt keeps Mingo's words right).
        live: the words shown while the person still speaks: not counted in the speed of the phrases."""
        self.ensure_running()
        self.last_used = started = time.time()
        boundary = uuid.uuid4().hex
        parts = []
        fields = {
            "language": "it", "response_format": "json", "temperature": "0.0",
            "beam_size": "2" if fast else "5",  # the server default is greedy: beam search makes fewer mistakes
            "audio_ctx": str(audio_ctx(wav)),
            "suppress_nst": "true",  # no "(musica)" or "[applausi]" invented on background noise
            "prompt": prompt,
        }
        for name, value in fields.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="voce.wav"\r\n'
            f"Content-Type: audio/wav\r\n\r\n".encode() + wav + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/inference", data=b"".join(parts),
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read())
        self.last_used = time.time()
        if wav_seconds(wav) <= 10 and not live:
            self.recent.append(self.last_used - started)
        text = data.get("text", "")
        return " ".join(NOISE.sub(" ", text).split()) if raw else clean_transcript(text)


def wav_seconds(wav: bytes) -> float:
    with wave.open(io.BytesIO(wav)) as w:
        return w.getnframes() / w.getframerate()


def audio_ctx(wav: bytes) -> int:
    """Whisper always listens to a 30 s window (1500 steps): sized on the clip it is several times faster."""
    return min(1500, max(AUDIO_CTX_MIN, int(50 * wav_seconds(wav)) + 128))


def clean_transcript(text: str) -> str:
    text = " ".join(NOISE.sub(" ", text).split())
    if text.rstrip(".").lower() == PROMPT.rstrip(".").lower():
        return ""  # on near-silence the recogniser may just repeat its prompt
    return text.strip(" .")


def level(chunk: bytes) -> float:
    samples = array.array("h", chunk)
    if not samples:
        return 0.0
    return sum(abs(s) for s in samples) / len(samples)


def normalize(pcm: bytes, target: float = 0.9, max_gain: float = 8.0) -> bytes:
    """Raises a quiet microphone (laptops often are) so the recogniser hears every word."""
    samples = array.array("h", pcm)
    peak = max(map(abs, samples), default=0)
    if not peak:
        return pcm
    gain = min(max_gain, target * 32767 / peak)
    if gain <= 1.05:
        return pcm
    return array.array("h", (max(-32768, min(32767, int(s * gain))) for s in samples)).tobytes()


def to_wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


class Speech:
    """Is someone talking in this 100 ms block? Silero VAD (a small neural network made for this, 2 MB, through
    silero-vad-lite: no PyTorch) tells a voice from noise, music or a fan; without it, the loudness is used.
    Gives a score from 0 to 1 for each block."""

    THRESHOLD = 0.5

    def __init__(self):
        self.vad = None
        self.rest = array.array("f")
        try:
            from silero_vad_lite import SileroVAD

            self.vad = SileroVAD(RATE)
        except Exception as exc:  # missing or not loadable: the loudness rules still work
            log.info("voice detector not available (%s): using loudness", exc)

    @property
    def available(self) -> bool:
        return self.vad is not None

    def score(self, block: bytes) -> float:
        """The highest voice probability in the block (Silero listens 32 ms at a time)."""
        samples = self.rest + array.array("f", (s / 32768.0 for s in array.array("h", block)))
        size = self.vad.window_size_samples
        best = 0.0
        while len(samples) >= size:
            window, samples = samples[:size], samples[size:]
            best = max(best, self.vad.process(window))
        self.rest = samples
        return best


class PhraseDetector:
    """Decides, 100 ms block by block, when a phrase starts and ends: speech is louder than the room noise,
    measured on the quietest of the first blocks (even if the user starts talking at once)."""

    CALIBRATION = 4  # blocks
    PRE_ROLL = 5  # blocks of air kept before the first word

    # how long a pause ends what you say, by how long you have been talking (seconds): a short command ends at
    # once, a long request waits while you think ("crea un file… e dentro scrivi…")
    ADAPTIVE = ((2.0, 0.7), (5.0, 1.2), (float("inf"), 1.8))

    def __init__(self, silence_after_speech: float, max_seconds: float, speech: "Speech | None" = None,
                 adaptive: bool = False):
        self.adaptive = adaptive
        self.silence_blocks = round(silence_after_speech * RATE / BLOCK)
        self.max_blocks = round(max_seconds * RATE / BLOCK)
        self.speech = speech if speech is not None else Speech()
        self.noise: float | None = None
        self.seen = 0
        self.reset()

    NOISE_CAP = 800.0  # a room is never louder than this: higher means the user was already talking

    def reset(self) -> None:
        self.frames: list[bytes] = []
        self.talking: list[bool] = []  # for each frame: was someone talking
        self.silent: list[bool] = []  # for each frame: clearly nobody (only these are cut from long pauses)
        self.first = self.last = None
        self.quiet = 0

    @property
    def spoke(self) -> bool:
        return self.first is not None

    def feed(self, chunk: bytes) -> bool:
        """Adds a block; True when the phrase is finished (enough silence after speech, or too long)."""
        lvl = level(chunk)
        voice = self.speech.score(chunk) if self.speech.available else 0.0  # every block: the network follows the sound
        self.seen += 1
        self.frames.append(chunk)
        self.talking.append(False)
        if self.seen <= self.CALIBRATION:
            # the room's noise: not from blocks with a voice in them (you may start talking at once)
            if not (self.speech.available and voice >= Speech.THRESHOLD):
                quiet = min(lvl, self.NOISE_CAP)
                self.noise = quiet if self.noise is None else min(self.noise, quiet)
            self.silent.append(False)
            return False
        if self.speech.available:
            talking = voice >= Speech.THRESHOLD and lvl > (self.noise or 0) * 1.5
        else:
            talking = lvl > max(300.0, (self.noise or 0) * 3)
        # clearly nobody: no voice for the detector and not louder than the room (a soft word is not silence)
        self.silent.append(not talking and (not self.speech.available or voice < 0.2)
                           and lvl <= max((self.noise or 0) * 2, 150.0))
        if talking:
            self.talking[-1] = True
            if self.first is None:
                self.first = len(self.frames) - 1
            self.last, self.quiet = len(self.frames) - 1, 0
        elif self.spoke:
            self.quiet += 1
        else:
            del self.frames[:-self.PRE_ROLL - 1]  # waiting: keep just a little air, not minutes of silence
            del self.talking[:-self.PRE_ROLL - 1]
            del self.silent[:-self.PRE_ROLL - 1]
        if self.spoke and (self.quiet >= self.needed_silence() or len(self.frames) >= self.max_blocks):
            return True
        return False

    def needed_silence(self) -> int:
        """Blocks of silence that end the phrase."""
        if not self.adaptive or not self.spoke:
            return self.silence_blocks
        talked = (self.last - self.first + 1) * BLOCK / RATE
        pause = next(p for limit, p in self.ADAPTIVE if talked < limit)
        return round(pause * RATE / BLOCK)

    KEEP_PAUSE = 8  # blocks: a pause to think is kept this long (0.8 s), the rest of it is dropped

    def wav(self) -> bytes:
        """The phrase: a little air around the words; a long pause to think in the middle shortened (silence makes
        the recogniser slower and makes it invent text)."""
        start, end = max(0, self.first - self.PRE_ROLL), self.last + 6
        kept, quiet = [], 0
        for frame, silent in zip(self.frames[start:end], self.silent[start:end]):
            quiet = quiet + 1 if silent else 0  # only real silence is shortened: soft words are kept
            if quiet <= self.KEEP_PAUSE:
                kept.append(frame)
        return to_wav(normalize(b"".join(kept)))


class Recorder:
    """The microphone: one phrase for a question, or phrase after phrase for a dictation. Needs no numpy."""

    def __init__(self):
        self.stop_event = threading.Event()
        self.active = False
        self.cancelled = False  # ■ in the island: what was said is thrown away (reset by whoever listens)
        # "" not yet, "opening" the microphone is being opened, "hearing" it listens now, "done" finished:
        # the island says «Un attimo…» until it really listens (words said before are lost)
        self.state = ""
        self.detector: PhraseDetector | None = None  # the phrase being recorded now

    def so_far(self, seconds: float = 10.0) -> bytes:
        """The last `seconds` of what is being said, while record() still listens: the words shown live."""
        d = self.detector
        if d is None or not d.spoke:
            return b""
        frames = d.frames[max(0, d.first - d.PRE_ROLL):]
        return to_wav(normalize(b"".join(frames[-round(seconds * RATE / BLOCK):])))

    @staticmethod
    def warm() -> None:
        """At start, in the background: loads the microphone library and the voice detector, so pressing the
        microphone the first time does not lose the first words while they load (~0.5 s measured)."""
        def load():
            try:
                import sounddevice  # noqa: F401
                Speech()
            except Exception:
                pass
        threading.Thread(target=load, name="voice-warm", daemon=True).start()

    def _stream(self):
        try:
            import sounddevice as sd
        except (ImportError, OSError) as exc:
            raise EngineUnavailable("no_mic") from exc
        try:
            return sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK)
        except Exception as exc:
            raise EngineUnavailable("no_mic") from exc

    def record(self, max_seconds: float = 30.0, silence_after_speech: float = 1.6, wait_for_speech: float = 6.0,
               adaptive: bool = False) -> bytes:
        """One phrase: returns when the user stops talking (or presses stop); empty if nobody spoke.
        adaptive: a short command ends at a short pause, a long request waits while you think."""
        detector = self.detector = PhraseDetector(silence_after_speech, max_seconds, adaptive=adaptive)
        wait_blocks = round(wait_for_speech * RATE / BLOCK)
        self.stop_event.clear()
        self.active, self.state = True, "opening"
        try:
            with self._stream() as stream:
                self.state = "hearing"
                while not self.stop_event.is_set() and not self.cancelled:
                    chunk, _ = stream.read(BLOCK)
                    if detector.feed(bytes(chunk)) or (not detector.spoke and detector.seen > wait_blocks):
                        break
        except EngineUnavailable:
            raise
        except Exception as exc:
            raise EngineUnavailable("no_mic") from exc
        finally:
            self.active, self.state = False, "done"
        return detector.wav() if detector.spoke and not self.cancelled else b""

    def phrases(self, silence_after_speech: float = 1.0, max_seconds: float = 25.0):
        """Dictation: yields each phrase as soon as the user pauses, until stop(). The microphone stays open,
        so nothing is lost while the previous phrase is being written (read this from its own thread)."""
        detector = PhraseDetector(silence_after_speech, max_seconds)
        self.stop_event.clear()
        self.active = True
        try:
            with self._stream() as stream:
                while not self.stop_event.is_set():
                    chunk, _ = stream.read(BLOCK)
                    if detector.feed(bytes(chunk)):
                        yield detector.wav()
                        detector.reset()
                if detector.spoke:
                    yield detector.wav()  # the last words, said right before "stop"
        except EngineUnavailable:
            raise
        except Exception as exc:
            raise EngineUnavailable("no_mic") from exc
        finally:
            self.active = False

    def stop(self) -> None:
        self.stop_event.set()

    def cancel(self) -> None:
        """Stop and throw away what was said: nothing is sent."""
        self.cancelled = True
        self.stop_event.set()


def voice_message(reason: str, size: str = "") -> str:
    return {
        "missing": f"Per capire bene la voce mi serve un modello{f' (circa {size})' if size else ''}. "
                   "Lo sto scaricando: una volta sola, poi funziona senza internet.",
        "no_engine": "Manca il motore della voce nell'installazione. Reinstalla Mingo.",
        "no_mic": "Non trovo il microfono. Controlla che sia collegato e che Windows permetta alle app di usarlo (Impostazioni → Privacy → Microfono).",
        "crashed": "Il motore della voce si è fermato. Riprova tra poco.",
        "timeout": "Il motore della voce ci mette troppo ad avviarsi. Riprova.",
    }.get(reason, "La voce non è disponibile in questo momento.")
