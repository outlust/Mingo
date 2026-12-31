"""Reads Mingo's replies aloud, offline: with a natural Italian man's voice (Klein-TTS, a small neural voice downloaded
once, about 53 MB) when it is there, otherwise with a voice already installed in Windows (robotic, but no download)."""
import functools
import io
import json
import logging
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import unicodedata
import wave
from pathlib import Path

from mingo.audio.live import to_16k_mono
from mingo.audio.voice import wav_seconds
from mingo.core.answer import MONTHS
from mingo.core.config import IS_WINDOWS, IS_MACOS, data_dir
from mingo.engines.engine import NO_WINDOW, Download, find_binary
from mingo.engines.machine import engine_threads

# Mingo is a man (the user, 2026-12-25: «deve essere un maschio non una donna»): Klein-TTS X1.5 Pro, Apache 2.0. Chosen
# among 16 voices on 40 of Mingo's answers read back by Parakeet: 3.0% words wrong (Paola, the woman's voice of before,
# 7.3%), first word after 0.4 s. The quality predictors like Supertonic 3 a little more, but it takes 4 s.
KLEIN_REVISION = "25e0e73bebba71e5985bc369628ebdcb81bf7116"
KLEIN = {
    "size": "53 MB",
    "url": f"https://huggingface.co/klein-ml/Klein-TTS-X1.5-Pro/resolve/{KLEIN_REVISION}/onnx/",
    "files": {  # SHA-256
        "encoder.onnx": "0abf547af7f8663c12134900a845087f0d220d70b4744b3a383c7a909fc4c4a6",
        "decoder.onnx": "8bcaace5e03ed273b987e5e319014fcffb08597f229e0eb11487bd24ed593918",
        "model.json": "e549b783b7650781c418f2f3c73a68e45181cea9513d1c72bd5b05b0c383a354",
    },
}
# How Mingo can sound: (what it is like, whose timbre, whose melody), the first one if nobody chooses. Marco, the model's
# own Italian man, was «la voce di un uomo noioso» (the user, 2026-12-25: «più allegra ma sempre cordiale»). A mix of the
# model's speakers is a new voice at no cost: the livelier men of other languages raise and move the melody, the Italian
# ones (im_nicola, if_sara) keep the accent. On 24 answers, judged by what tells apart 247 recordings of real Italian men,
# cheerful or not: Leo speaks at 144 Hz and sounds cheerful for 0.72, Marco at 99 Hz for 0.12; words wrong 1.4% and 1.0%.
# Still «troppo robotica» (the user, 2026-12-31): Enea, Bruno and Pietro are Supertonic 3 (OpenRAIL-M), heavier and more like a
# person: 3.9 against 3.6 for the quality predictor UTMOS. With 4 threads and 5 steps a sentence of 5 seconds takes about 0.8.
SUPERTONIC_REVISION = "3cadd1ee6394adea1bd021217a0e650ede09a323"
SUPERTONIC = {
    "size": "400 MB",
    "url": f"https://huggingface.co/Supertone/supertonic-3/resolve/{SUPERTONIC_REVISION}/",
    "files": {  # SHA-256
        "onnx/duration_predictor.onnx": "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db",
        "onnx/text_encoder.onnx": "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff",
        "onnx/vector_estimator.onnx": "883ac868ea0275ef0e991524dc64f16b3c0376efd7c320af6b53f5b780d7c61c",
        "onnx/vocoder.onnx": "085de76dd8e8d5836d6ca66826601f615939218f90e519f70ee8a36ed2a4c4ba",
        "onnx/tts.json": "42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09",
        "onnx/unicode_indexer.json": "9bf7346e43883a81f8645c81224f786d43c5b57f3641f6e7671a7d6c493cb24f",
        "voice_styles/M1.json": "e35604687f5d23694b8e91593a93eec0e4eca6c0b02bb8ed69139ab2ea6b0a5b",
        "voice_styles/M2.json": "b76cbf62bac707c710cf0ae5aba5e31eea1a6339a9734bfae33ab98499534a50",
        "voice_styles/M5.json": "dd22b92740314321f8ae11c5e87f8dd60d060f15dd3a632b5adf77f471f77af2",
    },
}
STEPS = 5  # of the drawing of a sentence: more take longer, and sound the same from about here
VOICES = {
    "Vittorio": ("decisa", {"M2": .7, "M5": .3}),  # chosen by the user among three blends of Bruno and Pietro (2026-12-31)
    "Enea": ("naturale", {"M1": 1}),
    "Bruno": ("profonda", {"M2": 1}),
    "Pietro": ("pacata", {"M5": 1}),
    "Leo": ("allegra", {"am_fenrir": .6, "im_nicola": .4}, {"am_fenrir": .5, "im_nicola": .3, "if_sara": .2}),
    "Fabio": ("brillante", {"am_michael": .7, "im_nicola": .3}, {"am_fenrir": .3, "bm_fable": .3, "em_alex": .2, "if_sara": .2}),
    "Dario": ("cordiale", {"im_nicola": .6, "am_michael": .4}, {"bm_fable": .5, "if_sara": .3, "im_nicola": .2}),
    "Sandro": ("calda", {"im_nicola": .7, "bm_george": .3}, {"im_nicola": .6, "am_fenrir": .2, "if_sara": .2}),
    "Marco": ("calma", {"im_nicola": 1}, {"im_nicola": 1}),
}
# Pairs of sounds that the voice learnt as one letter.
JOINED = {"a^ɪ": "I", "a^ʊ": "W", "d^z": "ʣ", "d^ʒ": "ʤ", "e^ɪ": "A", "o^ʊ": "O", "ə^ʊ": "Q", "s^s": "S", "t^s": "ʦ",
          "t^ʃ": "ʧ", "ɔ^ɪ": "Y"}
MARKS = r"((?:\s*[;:,.!?…—\"“”()]+\s*)+)"

TAIL = 0.5  # seconds: Bluetooth speakers play a few tenths late, and the room gives the last word back
LOUD = 0.09  # the mean strength of a phrase

UNITS = {"€": "euro", "°C": "gradi", "GB": "giga", "MB": "mega", "km": "chilometri", "kg": "chili", "g": "grammi",
         "cm": "centimetri", "ml": "millilitri"}

log = logging.getLogger(__name__)


def numbers_aloud(text: str) -> str:
    """Dates, hours, prices and measures written as an Italian says them; plain numbers are read well as they are."""
    def day(m):
        month = int(m[2])
        return f"{int(m[1])} {MONTHS[month - 1]} {m[3] or ''}".strip() if 1 <= month <= 12 else m[0]

    def one(m):  # «1 file», «1 cartella», «1 gradi»: un file, una cartella, un grado
        if m[1] in UNITS.values():
            return "un " + re.sub("i$", "o", m[1])
        return ("una " if re.search("^[^aeiou].*[^m][aà]$", m[1]) else "un ") + m[1]

    text = re.sub(r"€ ?(\d+(?:[.,]\d+)*)", r"\1 €", text)
    text = re.sub(r"(-?\d[\d.,:]*) ?– ?(-?\d)", r"da \1 a \2", text)  # «3–12 °C» of the weather
    text = re.sub(r"\b(\d\d?)[/.-](\d\d?)[/.-](\d{4})\b", day, text)
    text = re.sub(r"\b(\d\d)/(\d\d)\b()", day, text)
    text = re.sub(rf"(?<!['’])\b1[°º]?(?= (?:{'|'.join(MONTHS)})\b)", "primo", text)
    text = re.sub(r"\b((?:d?alle|ore) \d\d?)\.(\d\d)\b", r"\1:\2", text)
    text = re.sub(r"\b(\d\d?):(\d\d)\b", lambda m: str(int(m[1])) + (f" e {int(m[2])}" if int(m[2]) else ""), text)
    # a telephone number or a code, digit by digit: «045 812 1111», «347-5550182», «0071», not «2025-2026»
    text = re.sub(r"(?<![\d.,])(?:(?=(?:\d[ /-]?){6})\d{2,}(?: \d{2,}|[-/]\d{5,})+|0\d+|\d{8,})(?![\d.,]?\d)",
                  lambda m: ", ".join(" ".join(group) for group in re.split("[ /-]", m[0])), text)
    text = re.sub(r"\b(?!\d{1,3}(?:\.\d{3})+(?!\.?\d))\d+(?:\.\d+){2,}", lambda m: m[0].replace(".", " punto "), text)  # 192.168.1.1
    text = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", text)  # 1.220 → 1220
    text = re.sub(r"(?<=\d)[.,]0+(?!\d)", "", text)  # 22,00 → 22
    text = re.sub(r"(\d+),(\d\d) ?(?:€|euro\b)", lambda m: f"{m[1]} euro e {int(m[2])}", text)
    text = re.sub(r"(?<=\d)[.,](?=\d)", " virgola ", text)
    for unit, word in UNITS.items():
        text = re.sub(rf"(?<=\d) ?{unit}(?!\w)", f" {word}", text)
    not_counted = "e|o|a|di|da|in|su|per|con|al|del|dal|alle|alla|della|dalla|virgola|punto"  # «capitolo 1 e 2»
    return re.sub(rf"(?<!virgola )(?<![-+'’])\b1 (?!(?:{not_counted})\b)([a-zà-ù]+)", one, text)


def speakable(text: str, limit: int = 400) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"https?://\S+", "un link", text)
    text = re.sub(r"[`*_#>«»]", "", text)
    text = " ".join(text.split())
    if len(text) > limit:
        cut = text[:limit]
        text = cut[: cut.rfind(".") + 1] or cut
    return numbers_aloud(re.sub(r"(?<=\w)\.(?=[a-z]{2,4}\b)", " punto ", text))  # bolletta.pdf, poste.it


def parts(text: str) -> list[str]:
    """The text cut after its full stops, so the first words are heard while the rest is still being made. Not before 40
    letters (a «Fatto.» would be over before what follows is ready), nor after an abbreviation («dott. Rossi»)."""
    return re.findall(r"\S.{40,}?(?:\w{4}[.;:]|[!?…])(?= )|\S.*", text)


class Supertonic:
    """The voices most like a person's: text in (no phonetics), samples out. Four small models run by onnxruntime."""

    RATE = 44100

    def __init__(self):
        folder = data_dir() / "models" / "supertonic" / SUPERTONIC_REVISION
        self.files = {name: Download(SUPERTONIC["url"] + name, folder / name, sha) for name, sha in SUPERTONIC["files"].items()}
        self._model: tuple | None = None

    def ready(self) -> bool:
        return all(d.dest.exists() for d in self.files.values())

    def _load(self) -> tuple:
        def read(name: str) -> dict:
            return json.loads(self.files[name].dest.read_text(encoding="utf-8"))

        runs = {name: _session(self.files[f"onnx/{name}.onnx"].dest)
                for name in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder")}
        return runs, read("onnx/tts.json"), read("onnx/unicode_indexer.json"), {
            Path(name).stem: read(name) for name in self.files if name.startswith("voice_styles/")}

    def samples(self, text: str, mix: dict[str, float]):
        import numpy as np

        self._model = self._model or self._load()
        runs, about, letters, voices = self._model
        text = re.sub(r"\s+([,.!?;:])", r"\1", " ".join(re.sub(r"[_|/#→←\[\]«»“”\"]", " ", text).split()))
        text = unicodedata.normalize("NFKD", re.sub("[–—]", "-", re.sub("[’‘`´]", "'", text)))
        ids = [letters[ord(c)] for c in f"<it>{text if text[-1:] in tuple('.!?;:,') else text + '.'}</it>" if ord(c) < len(letters)]
        ids = np.array([[i for i in ids if i >= 0]], np.int64)
        melody, rhythm = (sum(part * np.array(voices[v][k]["data"], np.float32).reshape(voices[v][k]["dims"]) for v, part in mix.items()) for k in ("style_ttl", "style_dp"))
        mask = np.ones((1, 1, ids.shape[1]), np.float32)
        said = {"text_ids": ids, "text_mask": mask}
        lasts = int(runs["duration_predictor"].run(None, said | {"style_dp": rhythm})[0][0] / 1.05 * self.RATE)
        words = runs["text_encoder"].run(None, said | {"style_ttl": melody})[0]
        squeeze = about["ttl"]["chunk_compress_factor"]
        long = math.ceil(lasts / (about["ae"]["base_chunk_size"] * squeeze))
        sound = np.random.default_rng(0).standard_normal((1, about["ttl"]["latent_dim"] * squeeze, long), dtype=np.float32)
        for step in range(STEPS):
            sound = runs["vector_estimator"].run(None, {
                "noisy_latent": sound, "text_emb": words, "style_ttl": melody, "text_mask": mask,
                "latent_mask": np.ones((1, 1, long), np.float32), "current_step": np.array([step], np.float32),
                "total_step": np.array([STEPS], np.float32)})[0]
        return runs["vocoder"].run(None, {"latent": sound})[0].reshape(-1)[:lasts]


def _session(file: Path):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = engine_threads(cap=4)
    options.enable_cpu_mem_arena = False  # 76 MB kept in memory instead of 364, for 5 hundredths more a sentence
    # its threads rest between a sentence and the next: 1.5 s of CPU each instead of 3.7, in the same time
    options.add_session_config_entry("session.force_spinning_stop", "1")
    return ort.InferenceSession(str(file), options, providers=["CPUExecutionProvider"])


class NaturalVoice:
    """Klein-TTS, run by onnxruntime inside Mingo like the microphone's recogniser: text in, WAV out. The sounds of the
    words come from espeak-ng (bin/espeak), which stays a program apart: its licence is the GPL."""

    def __init__(self):
        folder = data_dir() / "models" / "klein" / KLEIN_REVISION
        self.downloads = [Download(KLEIN["url"] + name, folder / name, sha) for name, sha in KLEIN["files"].items()]
        self.better = Supertonic()
        self._model: tuple | None = None
        self._lock = threading.Lock()

    def binary(self) -> Path | None:
        return find_binary("espeak-ng", "espeak")

    def usable(self) -> bool:
        return IS_WINDOWS and self.binary() is not None

    def ready(self, voice: str = "Leo") -> bool:
        """voice: also what that one needs, or another speaks for it meanwhile (wav)."""
        return self.usable() and all(d.dest.exists() for d in self.downloads) and (len(VOICES[voice]) == 3 or self.better.ready())

    def start_download(self, voice: str = "Leo") -> bool:
        """Downloads the voice once, in the background; False if this PC cannot use it (no espeak-ng)."""
        if not self.usable():
            return False
        for d in [*self.downloads, *(self.better.files.values() if len(VOICES[voice]) == 2 else ())]:
            d.start()
        return True

    def _load(self) -> tuple:
        import numpy as np

        encoder, decoder = (_session(d.dest) for d in self.downloads[:2])
        about = json.loads(self.downloads[2].dest.read_text(encoding="utf-8"))
        return encoder, decoder, about["vocab"], dict(zip(about["speakers"], np.array(about["styles"], np.float32)))

    def _sounds(self, text: str) -> str:
        """The text in the phonetic letters the voice learnt, with its punctuation where it was."""
        bits = re.split(MARKS, text)
        words = [i for i in range(0, len(bits), 2) if re.search(r"\w", bits[i])]
        exe = self.binary()
        done = subprocess.run([str(exe), f"--path={exe.parent}", "-v", "it", "-q", "--ipa", "--tie=^", "-b", "1", "--stdin"],
                              input="".join(bits[i] + "\n\n" for i in words).encode("utf-8"),  # each one a paragraph
                              capture_output=True, timeout=20, creationflags=NO_WINDOW)
        if done.returncode:
            raise RuntimeError(f"espeak-ng {done.returncode}: {done.stderr.decode('utf-8', errors='replace').strip()}")
        lines = [line for line in done.stdout.decode("utf-8").splitlines() if line.strip()]
        if len(lines) == len(words):
            for i, line in zip(words, lines):
                bits[i] = line.strip()
        else:  # it cut a piece in two: a pause out of place is better than a lost word
            bits = [", ".join(lines)]
        sounds = re.sub(r"\([a-z^-]+\)", "", "".join(bits))  # «(^e^n)»: from here the word is English
        for pair, letter in JOINED.items():
            sounds = sounds.replace(pair, letter)
        return sounds

    def wav(self, text: str, voice: str) -> bytes:
        return self._made(text, voice if self.ready(voice) else "Leo")

    @functools.lru_cache(maxsize=16)  # what Mingo says often («Un momento, signore.») is ready at once: about 6 MB
    def _made(self, text: str, voice: str) -> bytes:
        import numpy as np

        rate = 24000
        if len(VOICES[voice]) == 2:
            with self._lock:
                rate, samples = self.better.RATE, self.better.samples(text, VOICES[voice][1])
        else:
            samples = self._klein(text, voice)
        samples = samples * min(3, LOUD / np.std(samples), 0.95 / np.abs(samples).max())  # every voice as loud as the others
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes((samples * 32767).astype(np.int16).tobytes())
        return out.getvalue()

    def _klein(self, text: str, voice: str):
        import numpy as np

        with self._lock:
            self._model = self._model or self._load()
        encoder, decoder, letters, speakers = self._model
        tokens = [0, *(letters[c] for c in self._sounds(text) if c in letters), 0]
        timbre, melody = (sum(share * speakers[who] for who, share in mix.items()) for mix in VOICES[voice][1:])
        speaker = np.concatenate([timbre[:128], melody[128:]])[None]  # a speaker's line of numbers is made of these two
        lengths, frames = encoder.run(None, {"tokens": np.array([tokens], np.int64), "style": speaker,
                                             "speed": np.ones(1, np.float32)})
        frames = np.repeat(frames, np.maximum(np.round(lengths[0]), 1).astype(int) * 2, axis=1)
        noise = np.random.default_rng(0).standard_normal((1, 9, frames.shape[1] * 300), dtype=np.float32)
        return decoder.run(None, {"frames": frames, "style": speaker, "noise": noise})[0].reshape(-1)


class Speaker:
    def __init__(self):
        self._lock = threading.Lock()
        self._phrase: object | None = None  # the one being read: one it interrupted no longer counts
        self._until = 0.0  # time.monotonic() when the voice goes quiet; inf while that is not known yet
        self._heard = b""  # the sound of the last part of a phrase that was played
        self.available = IS_WINDOWS or IS_MACOS
        self.natural = NaturalVoice()
        self.voice = next(iter(VOICES))  # the one chosen in «Personalizza Mingo»: from the next phrase
        self._mac = None
        if IS_MACOS:
            from mingo.desktop.macos_system import MacSpeaker
            self._mac = MacSpeaker()

    def speaking(self) -> bool:
        """From when a phrase is being prepared until its last word has faded: the microphone stays shut, or Mingo
        would write down what it says itself. Asked every 100 ms by who listens, so it only reads a number."""
        return time.monotonic() < self._until

    def say(self, text: str) -> bool:
        text = speakable(text)
        if not text or not self.available:
            return False
        with self._lock:
            phrase = self._phrase = object()
            self._until = math.inf  # before the old phrase goes silent: from one to the other Mingo is still reading
            self._silence()
        threading.Thread(target=self._read, args=(text, phrase), name="reading-aloud", daemon=True).start()
        return True

    def just_said(self) -> bytes:
        """The end of what it read last (a question of Mingo), its sound as a microphone gives it: for who has to understand
        the answer. Only of its own voice: nothing with the one of Windows or of the Mac."""
        return to_16k_mono(self._heard[44:], 1, int.from_bytes(self._heard[24:28], "little") or 24000)

    def prepare(self, *phrases: str) -> None:
        """For who is about to make Mingo speak (the person has started talking to it): the voice is loaded meanwhile (up
        to 1 s) and these phrases, the ones it always says («Un momento, signore.»), will start at once."""
        def make():
            for phrase in phrases:
                for part in parts(speakable(phrase)):
                    self.natural.wav(part, self.voice)
        if self.natural.ready():
            threading.Thread(target=make, name="voice-ready", daemon=True).start()

    def stop(self) -> None:
        with self._lock:
            self._phrase = None  # one still being prepared will not start
            self._silence()
            self._until = 0.0

    def _silence(self) -> None:
        try:
            if self._mac:
                self._mac.stop()
            elif IS_WINDOWS:
                import winsound

                winsound.PlaySound(None, 0)
        except Exception:
            log.exception("silencing failed")

    def _read(self, text: str, phrase: object) -> None:
        """Runs in a thread of its own until the last word, or until the phrase is no longer the one being read."""
        try:
            if self._mac:
                self._read_mac(text, phrase)
            elif self.natural.ready():
                self._read_natural(text, phrase)
            else:
                self._read_windows(text, phrase)
        except Exception:
            log.exception("reading aloud failed")
        finally:  # whatever failed, the microphone does not stay shut
            with self._lock:
                if phrase is self._phrase:
                    self._until = time.monotonic() + TAIL

    def _read_natural(self, text: str, phrase: object) -> None:
        import winsound

        quiet, voice = 0.0, self.voice  # when the part being heard is over; a phrase never changes voice halfway
        try:
            for n, part in enumerate(parts(text)):
                wav = self.natural.wav(part, voice)
                time.sleep(max(0.0, quiet - time.monotonic()))
                with self._lock:
                    if phrase is not self._phrase:
                        return
                    self._forget_files()
                    file = Path(tempfile.gettempdir()) / f"mingo-voce-{os.getpid()}-{n}.wav"
                    file.write_bytes(wav)
                    winsound.PlaySound(str(file), winsound.SND_FILENAME | winsound.SND_ASYNC)
                    self._heard = wav
                    quiet = time.monotonic() + wav_seconds(wav)
            time.sleep(max(0.0, quiet - time.monotonic()))
        finally:
            with self._lock:
                self._forget_files()

    @staticmethod
    def _forget_files() -> None:
        """What was read aloud may be private («Segno in agenda: …»): its sound does not stay on the disk, nor that of a Mingo
        closed in the middle. A part is deleted when it is over: Windows holds it in memory while it plays."""
        for file in Path(tempfile.gettempdir()).glob("mingo-voce-*.wav"):
            try:
                if f"-{os.getpid()}-" in file.name or time.time() - file.stat().st_mtime > 600:
                    file.unlink()
            except OSError:
                pass

    def _read_windows(self, text: str, phrase: object) -> None:
        import pythoncom

        def read():  # apart: its objects must be gone before COM is closed
            from win32com.client import Dispatch

            voice = Dispatch("SAPI.SpVoice")
            for shelf in ("Speech_OneCore", "Speech"):  # Cosimo, the Italian man of Windows, is only in the first
                voices = Dispatch("SAPI.SpObjectTokenCategory")
                voices.SetId(rf"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\{shelf}\Voices", False)
                italian = voices.EnumerateTokens("Language=410", "Gender=Male")  # the men first
                if italian.Count:
                    voice.Voice = italian.Item(0)
                    break
            voice.Speak(text, 1 | 16)  # it goes on by itself; the text is not XML
            while not voice.WaitUntilDone(50):
                if phrase is not self._phrase:
                    voice.Speak("", 1 | 2)  # drops what was left to say
                    return

        pythoncom.CoInitialize()
        try:
            read()
        finally:
            pythoncom.CoUninitialize()

    def _read_mac(self, text: str, phrase: object) -> None:
        over = threading.Event()
        with self._lock:
            started = phrase is self._phrase and self._mac.say(text, over.set)
        if started:
            over.wait()
