import array
import io
import json
import threading
import time
import urllib.request
import uuid
import wave
from pathlib import Path

import psutil

from mingo.engine import EngineUnavailable, ManagedServer

RATE = 16000
BLOCK = 1600  # 100 ms


class Whisper(ManagedServer):
    """whisper.cpp's whisper-server: offline Italian speech-to-text."""

    binary_name = "whisper-server"
    binary_subdir = "whisper"
    health_path = "/health"
    idle_shutdown = 300

    def command(self, binary: Path) -> list[str]:
        threads = max(1, min(psutil.cpu_count(logical=False) or 2, 8))
        return [
            str(binary), "-m", str(self.model_path), "--host", "127.0.0.1", "--port", str(self.port),
            "-l", "it", "-t", str(threads), "-nt",
        ]

    def transcribe(self, wav: bytes) -> str:
        self.ensure_running()
        self.last_used = time.time()
        boundary = uuid.uuid4().hex
        parts = []
        for name, value in (("language", "it"), ("response_format", "json"), ("temperature", "0.0")):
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
        return clean_transcript(data.get("text", ""))


def clean_transcript(text: str) -> str:
    text = " ".join(text.replace("\n", " ").split())
    for noise in ("[BLANK_AUDIO]", "(musica)", "[Musica]", "Sottotitoli a cura di QTSS", "Grazie per la visione"):
        text = text.replace(noise, "")
    return text.strip(" .")


def level(chunk: bytes) -> float:
    samples = array.array("h", chunk)
    if not samples:
        return 0.0
    return sum(abs(s) for s in samples) / len(samples)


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

    def record(self, max_seconds: float = 15.0, silence_after_speech: float = 1.2, wait_for_speech: float = 6.0) -> bytes:
        try:
            import sounddevice as sd
        except (ImportError, OSError) as exc:
            raise EngineUnavailable("no_mic") from exc
        self.stop_event.clear()
        self.active = True
        frames: list[bytes] = []
        noise_floor, spoke, quiet_since = None, False, None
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
                        noise_floor = lvl if noise_floor is None else max(noise_floor, lvl)
                        continue
                    threshold = max(350.0, (noise_floor or 0) * 2.5)
                    if lvl > threshold:
                        spoke, quiet_since = True, None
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
        return to_wav(b"".join(frames))

    def stop(self) -> None:
        self.stop_event.set()


def voice_message(reason: str) -> str:
    return {
        "missing": "Per capire la voce mi serve un piccolo modello (circa 190 MB). Lo sto scaricando: una volta sola, poi funziona senza internet.",
        "no_engine": "Manca il motore della voce nell'installazione. Reinstalla Mingo.",
        "no_mic": "Non trovo il microfono. Controlla che sia collegato e che Windows permetta alle app di usarlo (Impostazioni → Privacy → Microfono).",
        "crashed": "Il motore della voce si è fermato. Riprova tra poco.",
        "timeout": "Il motore della voce ci mette troppo ad avviarsi. Riprova.",
    }.get(reason, "La voce non è disponibile in questo momento.")
