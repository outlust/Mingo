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

from mingo.core.config import VOICE_MODELS, data_dir
from mingo.engines.engine import Download, EngineUnavailable, ManagedServer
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


# What you say to Mingo, understood on the PC almost like the online dictation (the user, 2026-12-16: «una cosa
# moooolto simile ma in locale»): NVIDIA Parakeet TDT 0.6B v3 (25 European languages, it writes punctuation and
# capitals) run by onnx-asr inside Mingo, no server. Measured on 40 Italian FLEURS phrases (14 s each, never seen):
# 2.3% words wrong in 1.0 s a phrase; Canary 1B v2 2.2% in 1.7 s (and 1 GB); Whisper turbo 2.2% in 15.5 s with its
# whole window, 14.9% in 9.7 s as Mingo used it (sized on the clip it wrote whole sentences 3-4 times). Its mistakes
# are foreign names (Larson, Asunción) and spellings (pre-cristiano), not everyday Italian.
PARAKEET_REVISION = "743e48668fed59e6a048e6dfb00776385f4b9ee9"
PARAKEET = {
    "name": "Parakeet (NVIDIA)", "size": "670 MB", "type": "nemo-parakeet-tdt-0.6b-v3",
    "url": f"https://huggingface.co/istupakov/parakeet-tdt-0.6b-v3-onnx/resolve/{PARAKEET_REVISION}/",
    "files": {  # SHA-256; the two models' are the ones Hugging Face publishes
        "config.json": "7bca5613d27a6afbd685bc7fed04a216e75370c5e62db1d14dbd97bbdc8b29cd",
        "vocab.txt": "d58544679ea4bc6ac563d1f545eb7d474bd6cfa467f0a6e2c1dc1c7d37e3c35d",
        "encoder-model.int8.onnx": "e8d4ad9e39f32d3fa75d7b688bd125fb9e4e471f84ef633254d8407982c80642",
        "decoder_joint-model.int8.onnx": "f47653b884df8e3ff8fb8153140398c2e3cbc76ef90d1265e2051041e6822c2c",
    },
}


# seconds of silence that end what is put before a phrase, at least: the first word of the phrase may be timed in them
# (margin measured on 456 calls and short answers: 0.16 s lost a word, 0.3 and 0.45 none)
AIR = 0.3


class Parakeet:
    """The microphone's recogniser: loaded when Mingo starts and kept (770 MB), so the words show up live from the
    first second you speak: loaded at the press, it took 5 s and the phrase was over before any word showed (measured
    2026-12-18). One phrase at a time: the words shown live and the final ones never run together."""

    def __init__(self):
        self.model = PARAKEET
        self.folder = data_dir() / "models" / "parakeet" / PARAKEET_REVISION
        self.downloads = [Download(PARAKEET["url"] + name, self.folder / name, sha)
                          for name, sha in PARAKEET["files"].items()]
        self._asr = None
        self._lock = threading.Lock()
        self.last_used = 0.0

    def ready(self) -> bool:
        return all(d.dest.exists() for d in self.downloads)

    def start_download(self) -> None:
        for d in self.downloads:
            d.start()

    def status(self) -> dict:
        """The same as the other engines': the chat's download bar reads it."""
        states = [d.state for d in self.downloads]
        download = {"active": any(s["active"] for s in states), "done": sum(s["done"] for s in states),
                    "total": sum(s["total"] for s in states), "error": next((s["error"] for s in states if s["error"]), None)}
        if self.ready():
            state = "running" if self._asr is not None else "ready"
        else:
            state = "download" if download["active"] else "missing"
        return {"state": state, "model": self.model["name"], "size": self.model["size"], "download": download,
                "upgrading": False}

    def warm(self) -> None:
        """Loads the model and runs it once on a second of silence, while you start talking: its first run is slower
        (measured: the first phrase in 1.6 s without this, 0.5-0.65 s with it; the run takes 1.2-1.4 s)."""
        with self._lock:
            if self._asr is None:
                self._load()
                import numpy as np  # onnx-asr's own dependency

                self._recognize(np.zeros(RATE, dtype=np.float32))

    def _load(self):
        if self._asr is None:
            started = time.time()
            try:
                import onnx_asr
                import onnxruntime
            except ImportError as exc:
                raise EngineUnavailable("no_engine") from exc
            options = onnxruntime.SessionOptions()
            # measured on a Core Ultra 7 (12 cores of three kinds): 6 threads read a 5 s phrase in 0.20 s, all of
            # them in 0.70 s (the slowest cores hold the others back)
            options.intra_op_num_threads = engine_threads(cap=6)
            # its threads went round in circles for a while after each phrase: 4.4 s of CPU for 1.6 s of sound, now 0.6
            # with the words just as quick (0.11 s; measured 2026-12-25)
            options.add_session_config_entry("session.force_spinning_stop", "1")
            try:
                self._asr = onnx_asr.load_model(self.model["type"], path=self.folder, quantization="int8",
                                                sess_options=options)
            except Exception as exc:  # a damaged file: the voice says so, Mingo goes on
                log.warning("parakeet: cannot load the model", exc_info=True)
                raise EngineUnavailable("crashed") from exc
            log.info("parakeet: loaded in %.1f s", time.time() - started)
        self.last_used = time.time()
        return self._asr

    def transcribe(self, wav: bytes, before: bytes = b"") -> str:
        """The words of a WAV as the Recorder makes it (16 kHz, mono, 16 bit), with punctuation and capitals. before: the
        sound to hear first (a question, for its «sì»): the rest is understood better, and its own words are left out."""
        import numpy as np

        with wave.open(io.BytesIO(wav)) as w:
            pcm = np.frombuffer(before + w.readframes(w.getnframes()), dtype=np.int16)
        with self._lock:
            text = self._recognize(pcm.astype(np.float32) / 32768, before and len(before) / 2 / RATE - AIR)
        return hours_as_said(" ".join(text.split()))

    def _recognize(self, samples, since: float = 0) -> str:
        """The words that begin from this second on."""
        asr = self._load()
        try:
            if since:
                heard = asr.with_timestamps().recognize(samples, sample_rate=RATE)
                text = words_since(since, heard.tokens, heard.timestamps)
            else:
                text = asr.recognize(samples, sample_rate=RATE)
        except Exception as exc:
            log.warning("parakeet: recognition failed", exc_info=True)
            raise EngineUnavailable("crashed") from exc
        self.last_used = time.time()
        return text


# Parakeet writes some hours as sums or as other words: «alle 6-10», «alle 4.5», «alle 2-1 quarto», «a luna», «alle due, è un
# quarto» (96 of the 312 said near it, 2026-12-26). Only the hour of something: «dalle 6-10» is from six to ten
_AT = r"(\b(?:alle|all'|(?:verso|per|entro|facciamo|sono) le)\s?(?:ore )?"
_HOURS = [(re.compile(said, re.I), meant) for said, meant in (
    (r"\b(a)(?: ?l(?:l'? ?| ?')una\b| luna\b(?! (?:park|piena|nuova|calante|crescente|rossa)))", r"\1ll'una"),
    (r"\balle(?=(?:otto|undici)\b)", "alle "),
    (r"\bnelle (?=\d{1,2}[.:]\d\d\b)", "alle "),
    (rf"{_AT}\w+)-1(?: quarto|,4)\b", r"\1 meno un quarto"),
    (rf"{_AT}\w+),? meno,? (?=(?:\d\d?|cinque|dieci|venti|venticinque|un quarto)\b)", r"\1 meno "),
    (rf"{_AT}\w+),? meno un (?!minut|or[ae]\b|quarto\b)\w+", r"\1 meno un quarto"),
    (rf"{_AT}\w+)-(?=(?:5|10|15|20|25)\b)", r"\1 meno "),
    (rf"{_AT}\w+) a (?=meno\b)", r"\1 "),
    (rf"{_AT}\w+)\.3 quarti\b", r"\1 e tre quarti"),
    (rf"{_AT}\w+)[.,](?=5\b)", r"\1 e "),
    (r"(\bd?alle \d\d?)(?:,| ore) (?=(?:10|15|20|25|30|35|40|45|50|55)(?:[,.]|$| (?:ho|abbiamo|hai|c'è|a(?! testa)|al|alla|da|dal|dalla|in(?! tutto| totale| media)|con|o il|o la)\b))", r"\1 e "),
    # not «alle quattro le cinque», «verso le nove le dieci»: about then
    (r"(\balle (?!(?:quattro|4|nove|9|diciannove|19) )\w+)(?: e)? le (?=(?:cinque|dieci|venti|venticinque|5|10|20|25)(?:[,.?!]|$| (?:ho|abbiamo|hai|c'è|a|al|alla|da|dal|dalla|in|con)\b))", r"\1 e "),
    (rf"{_AT}\w+),? (?:è|è a|e a|e in|da|ai) (?=(?:un quarto|(?:tre|3) quarti)\b(?! d')|mezz[ao]\b)", r"\1 e "),
    (rf"{_AT}\w+),? (?:è|(?:e )?(?:al)?le) (?=(?:30|45|trenta|quarantacinque)\b)", r"\1 e "),
    (rf"{_AT}\w+) è (?=(?:quaranta|venti|dieci|\d\d)\b)", r"\1 e "),
    (rf"{_AT}\w+ e mezz)'(?=al)", r"\1a "))]


def hours_as_said(text: str) -> str:
    for said, meant in _HOURS:
        text = said.sub(meant, text)
    return text


def words_since(second: float, tokens: list[str], times: list[float]) -> str:
    """By time and not by their words: of a long phrase the recogniser sometimes leaves out the ones before it. A piece
    that does not begin with a space goes on with the word it is in."""
    text, on = "", False
    for token, at in zip(tokens, times):
        on = at >= second if token.startswith(" ") else on
        text += token if on else ""
    return text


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
    Gives a score from 0 to 1 for each block.

    far: for the ear that listens to a room, not for a microphone someone presses. Silero does not hear a voice from
    the other side of the room (too quiet, under the rumble of the house): `_closer` brings it near. Measured on 6
    real Italian conversations as a laptop hears them from 2-3 m: 62 turns of 494 lost without it, 3 with it; no more
    phrases born from noise (rooms, keyboards, coughs, music). With the microphone pressed, near, it makes things
    worse: it hears the TV behind you too, and the phrase does not end when you do."""

    THRESHOLD = 0.5
    LOWS = 0.9245  # exp(-2π·200/16000): a one-pole filter that takes away what is under 200 Hz

    def __init__(self, far: bool = False):
        self.far = far
        self.edge = 0.0, 0.0  # the filter's last sample, before and after it
        self.peaks: deque[float] = deque(maxlen=11)  # of the last second: who is far answers right after who is near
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
        sound = array.array("h", block)
        if self.far:
            sound = self._closer(sound)
        samples = self.rest + array.array("f", (s / 32768.0 for s in sound))
        size = self.vad.window_size_samples
        best = 0.0
        while len(samples) >= size:
            window, samples = samples[:size], samples[size:]
            best = max(best, self.vad.process(window))
        self.rest = samples
        return best

    def _closer(self, sound: array.array) -> array.array:
        """The sound without its lows and up to 20 times louder, as much as the loudest moment of the last second
        allows. Only for Silero: the recogniser gets the sound as it was."""
        x, y = self.edge
        out = array.array("f")
        for s in sound:
            y = self.LOWS * (y + s - x)
            x = s
            out.append(y)
        self.edge = x, y
        self.peaks.append(max(map(abs, out), default=0.0))
        gain = min(20.0, max(1.0, 0.5 * 32768 / max(1.0, *self.peaks)))
        return array.array("f", (s * gain for s in out))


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
