"""Reads Mingo's replies aloud, offline: with a natural Italian voice (Piper, a small neural voice downloaded once,
about 60 MB) when it is there, otherwise with the voices already installed in Windows (robotic, but no download)."""
import logging
import re
import subprocess
import tempfile
import threading
from pathlib import Path

from mingo.config import IS_WINDOWS, IS_MACOS, data_dir
from mingo.engine import LOW_PRIORITY, NO_WINDOW, Download, find_binary

PIPER_VOICE = {
    "name": "Paola (voce italiana naturale)", "size": "60 MB",
    "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/it/it_IT/paola/medium/it_IT-paola-medium.onnx",
    "file": "it_IT-paola-medium.onnx",
}

log = logging.getLogger(__name__)


def speakable(text: str, limit: int = 400) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"https?://\S+", "un link", text)
    text = re.sub(r"[`*_#>«»]", "", text)
    text = " ".join(text.split())
    if len(text) > limit:
        cut = text[:limit]
        text = cut[: cut.rfind(".") + 1] or cut
    return text


class NaturalVoice:
    """Piper (bin/piper/piper.exe) with an Italian voice: text in, WAV out, played by Windows."""

    def __init__(self):
        folder = data_dir() / "models" / "piper"
        self.model = folder / PIPER_VOICE["file"]
        self.config = folder / (PIPER_VOICE["file"] + ".json")
        self.download = Download(PIPER_VOICE["url"], self.model)
        self.config_download = Download(PIPER_VOICE["url"] + ".json", self.config)
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def binary(self) -> Path | None:
        return find_binary("piper", "piper")

    def ready(self) -> bool:
        return IS_WINDOWS and self.binary() is not None and self.model.exists() and self.config.exists()

    def start_download(self) -> bool:
        """Downloads the voice once, in the background; False if this PC cannot use it (no engine)."""
        if not IS_WINDOWS or self.binary() is None:
            return False
        self.config_download.start()
        self.download.start()
        return True

    def say(self, text: str) -> bool:
        binary = self.binary()
        if not binary:
            return False
        threading.Thread(target=self._speak, args=(binary, text), name="natural-voice", daemon=True).start()
        return True

    def _speak(self, binary: Path, text: str) -> None:
        import winsound

        wav = Path(tempfile.gettempdir()) / "mingo-voce.wav"
        with self._lock:
            self.stop()
            ok = self.synthesize(binary, text, wav)
        if ok:
            winsound.PlaySound(str(wav), winsound.SND_FILENAME | winsound.SND_ASYNC)

    def synthesize(self, binary: Path, text: str, wav: Path) -> bool:
        try:
            self._proc = subprocess.Popen(
                [str(binary), "-m", str(self.model), "-f", str(wav)], stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(binary.parent),
                creationflags=NO_WINDOW | LOW_PRIORITY)
            self._proc.communicate(text.encode("utf-8"), timeout=60)
            return self._proc.returncode == 0 and wav.exists() and wav.stat().st_size > 1000
        except Exception:
            log.exception("natural voice failed")
            return False
        finally:
            self._proc = None

    def stop(self) -> None:
        proc = self._proc
        if proc and proc.poll() is None:
            proc.kill()
        if IS_WINDOWS:
            import winsound

            winsound.PlaySound(None, 0)


class Speaker:
    def __init__(self):
        self._synth = None
        self._lock = threading.Lock()
        self.available = IS_WINDOWS or IS_MACOS
        self._mac_proc = None
        self.natural = NaturalVoice()

    def _ensure(self):
        if self._synth is not None or not self.available:
            return self._synth
        try:
            import clr

            clr.AddReference("System.Speech")
            from System.Speech.Synthesis import SpeechSynthesizer

            synth = SpeechSynthesizer()
            for voice in synth.GetInstalledVoices():
                info = voice.VoiceInfo
                if voice.Enabled and str(info.Culture.Name).lower().startswith("it"):
                    synth.SelectVoice(info.Name)
                    break
            synth.SetOutputToDefaultAudioDevice()
            self._synth = synth
        except Exception:
            log.exception("text-to-speech unavailable")
            self.available = False
        return self._synth

    def say(self, text: str) -> bool:
        text = speakable(text)
        if not text:
            return False
        if IS_MACOS:
            with self._lock:
                if self._mac_proc and self._mac_proc.poll() is None:
                    self._mac_proc.terminate()
                try:
                    self._mac_proc = subprocess.Popen(["/usr/bin/say"], stdin=subprocess.PIPE,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)
                    self._mac_proc.stdin.write(text)
                    self._mac_proc.stdin.close()
                    return True
                except OSError:
                    log.exception("macOS speech unavailable")
                    return False
        if self.natural.ready():
            return self.natural.say(text)
        with self._lock:
            synth = self._ensure()
            if not synth:
                return False
            try:
                synth.SpeakAsyncCancelAll()
                synth.SpeakAsync(text)
                return True
            except Exception:
                log.exception("speaking failed")
                return False

    def stop(self) -> None:
        self.natural.stop()
        with self._lock:
            if self._mac_proc and self._mac_proc.poll() is None:
                self._mac_proc.terminate()
                self._mac_proc = None
            if self._synth is not None:
                try:
                    self._synth.SpeakAsyncCancelAll()
                except Exception:
                    pass
