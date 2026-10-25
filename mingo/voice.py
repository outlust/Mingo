import array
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

import psutil

from mingo.config import VOICE_MODELS
from mingo.engine import EngineUnavailable, ManagedServer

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
        threads = max(1, min(psutil.cpu_count(logical=False) or 2, 8))
        return [
            str(binary), "-m", str(self.loaded_model), "--host", "127.0.0.1", "--port", str(self.port),
            "-l", "it", "-t", str(threads), "-nt",
        ]

    def transcribe(self, wav: bytes) -> str:
        self.ensure_running()
        self.last_used = started = time.time()
        boundary = uuid.uuid4().hex
        parts = []
        fields = {
            "language": "it", "response_format": "json", "temperature": "0.0",
            "beam_size": "5",  # the server default is greedy: beam search makes fewer mistakes
            "audio_ctx": str(audio_ctx(wav)),
            "suppress_nst": "true",  # no "(musica)" or "[applausi]" invented on background noise
            "prompt": PROMPT,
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
        if wav_seconds(wav) <= 10:
            self.recent.append(self.last_used - started)
        return clean_transcript(data.get("text", ""))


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


class Recorder:
    """Records until the user stops talking (or presses stop). Needs no numpy."""

    def __init__(self):
        self.stop_event = threading.Event()
        self.active = False

    def record(self, max_seconds: float = 30.0, silence_after_speech: float = 1.6, wait_for_speech: float = 6.0) -> bytes:
        try:
            import sounddevice as sd
        except (ImportError, OSError) as exc:
            raise EngineUnavailable("no_mic") from exc
        self.stop_event.clear()
        self.active = True
        frames: list[bytes] = []
        noise_floor, spoke, quiet_since = None, False, None
        first = last = None  # first and last block with speech
        start = time.time()
        try:
            with sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK) as stream:
                while not self.stop_event.is_set():
                    chunk, _ = stream.read(BLOCK)
                    chunk = bytes(chunk)
                    frames.append(chunk)
                    lvl = level(chunk)
                    elapsed = time.time() - start
                    if elapsed < 0.4:
                        # the quietest block is the room noise, even if the user already started talking
                        noise_floor = lvl if noise_floor is None else min(noise_floor, lvl)
                        continue
                    threshold = max(300.0, (noise_floor or 0) * 3)
                    if lvl > threshold:
                        spoke, quiet_since = True, None
                        first = len(frames) - 1 if first is None else first
                        last = len(frames) - 1
                    elif spoke:
                        quiet_since = quiet_since or time.time()
                        if time.time() - quiet_since > silence_after_speech:
                            break
                    if elapsed > max_seconds or (not spoke and elapsed > wait_for_speech):
                        break
        except Exception as exc:
            if isinstance(exc, EngineUnavailable):
                raise
            raise EngineUnavailable("no_mic") from exc
        finally:
            self.active = False
        if not spoke:
            return b""
        # keep a little air around the words, drop the long silences (they make the recogniser invent text)
        return to_wav(normalize(b"".join(frames[max(0, first - 5):last + 6])))

    def stop(self) -> None:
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
