"""Reads Mingo's replies aloud with the voices already installed in Windows (offline, no download)."""
import logging
import re
import threading

from mingo.config import IS_WINDOWS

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


class Speaker:
    def __init__(self):
        self._synth = None
        self._lock = threading.Lock()
        self.available = IS_WINDOWS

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
        with self._lock:
            if self._synth is not None:
                try:
                    self._synth.SpeakAsyncCancelAll()
                except Exception:
                    pass
