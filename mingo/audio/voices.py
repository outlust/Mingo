"""Is who talks to Mingo alone in the room? Only then does it answer a question said to nobody.

Each phrase the ear hears gets a print of its voice: 256 numbers from a small network, alike for the same person. The one
to know is the voice that talks to Mingo; another one in the last minutes means there is somebody else. A call, a video or
music mean it too: Windows says who is using the microphones and the speakers now.

The prints live only here, in memory, as long as the ear is open. In doubt nobody is alone: a Mingo that keeps quiet is
better than one that meddles.

Measured on days made up with 406 real Italian phrases (18 people) as the ear cuts them: who is alone is told so 81 times of
100 near the PC, 65 and 51 from 1 and 3 metres, 48 with noise; when two people talk it is wrong once in 100, 5 times when
both are 3 metres away. Its weak side is somebody that far, a third of whose phrases the ear does not hear: after the first
one it is wrong 37 times of 100, after three 11."""
import functools
import logging
import os
import sys
import time
from concurrent.futures import Future
from pathlib import Path

from mingo.audio.voice import RATE
from mingo.core.config import data_dir
from mingo.engines.engine import Download

log = logging.getLogger(__name__)

# WeSpeaker's ResNet34-LM (26 MB), trained on VoxCeleb, licence CC BY 4.0. At the same number of mistakes the other three
# tried tell who is alone less often, above all with noise: 3D-Speaker's CAM++, WeSpeaker's CAM++ and ECAPA
REVISION = "f0c48c298fd835726c27956a5d617bad7115627e"
FILE = "voxceleb_resnet34_LM.onnx"
URL = f"https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/{REVISION}/{FILE}"
SHA256 = "7bb2f06e9df17cdf1ef14ee8a15ab08ed28e8d0ef5054ee135741560df2ec068"

SAME = 0.42  # how alike the prints of one voice are, at least
ENOUGH, MOST = 10, 50  # blocks (100 ms) with a voice in them: fewer do not tell whose it is, more do not tell it better
THERE = 180  # seconds: who was heard in this time is still there


@functools.cache
def model(folder: Path) -> Download:
    """One for every ear: turned off and on again while the model comes, it comes once."""
    return Download(URL, folder / REVISION / FILE, SHA256)


class Voices:
    def __init__(self, wanted):
        """wanted(): does the person want answers to what they say aloud? If not, nothing is downloaded nor worked out."""
        self.wanted = wanted
        self.model = model(data_dir() / "models" / "voices")
        self.net = None
        self.known = None  # the prints of who talks to Mingo, added up
        self.phrases = []  # the last ones: when each ended (time.monotonic), and its print or None

    def listen(self, sound: bytes, talked: int):
        """The print of the voice in a phrase with `talked` blocks of voice, weighed by them. None: it cannot be told (yet)."""
        if talked < ENOUGH or not self.wanted():
            return None
        if not self.model.dest.exists():
            self.model.start()
            return None
        import numpy as np

        if not self.net:
            import onnxruntime
            from onnx_asr.preprocessors.numpy_preprocessor import create_numpy_preprocessor

            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = 2
            options.enable_cpu_mem_arena = False  # as fast, and 32 MB less
            options.add_session_config_entry("session.force_spinning_stop", "1")  # as in voice.Parakeet
            self.filters = create_numpy_preprocessor("wespeaker")
            self.net = onnxruntime.InferenceSession(self.model.dest, options, providers=["CPUExecutionProvider"])
        samples = np.frombuffer(sound[:2 * RATE * MOST // 10], np.int16).astype(np.float32)
        x, _ = self.filters(samples[None], np.array([len(samples)], np.int64))
        it = self.net.run(None, {self.net.get_inputs()[0].name: x - x.mean(1, keepdims=True)})[0][0]
        return it / (it @ it) ** 0.5 * min(talked, MOST)

    def note(self, at: float, it: Future, to_mingo: bool) -> None:
        """A phrase that ended at `at`. it: what `listen` gives for it, maybe still being worked out."""
        try:
            it = it.result()
        except Exception as exc:  # a damaged model: the ear goes on, without this
            log.warning("voices: off, the model does not work (%s)", exc)
            self.wanted = lambda: False
        if not self.wanted():
            self.net, self.known, self.phrases = None, None, []
            return
        if it is not None and self.known is not None and alike(it, self.known):
            self.known = self.known + it
        elif it is not None and to_mingo:  # the first one, or somebody else: now theirs is the voice to know
            self.known = it
        self.phrases = [p for p in self.phrases if at - p[0] < THERE] + [(at, it)]

    def alone(self) -> bool | None:
        """None: not known. Nobody has talked to Mingo yet, or the last phrase was too short to tell whose it was."""
        known, last = self.known, [it for at, it in self.phrases if time.monotonic() - at < THERE]
        if known is None or not last or last[-1] is None:
            return None
        # compared now, not when they were said: the voice is known better at each phrase
        if not all(it is None or alike(it, known) for it in last):
            return False
        used = sound_in_use()
        return None if used is None else not used


def alike(a, b) -> bool:
    return bool(a @ b >= SAME * (a @ a * (b @ b)) ** 0.5)


def sound_in_use() -> bool | None:
    """Is another program using a microphone now (a call), or playing something (a video, music)? None: not known.
    shortcut: never known on a Mac, so there Mingo never speaks first: CoreAudio's running devices when somebody asks for it"""
    if sys.platform != "win32":
        return None
    import ctypes
    import uuid

    def guid(text: str):
        return (ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le)

    def call(thing, place: int, *args) -> int:
        """A method of a COM object, by its place in the object's table. Negative: it failed."""
        table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.c_long, *[ctypes.c_void_p] * (1 + len(args)))(table[place])(thing, *args)

    def give(thing, place: int, *args):
        out = ctypes.c_void_p()
        if call(thing, place, *args, ctypes.byref(out)) < 0:
            raise OSError(f"method {place}")
        things.append(out)
        return out

    def number(thing, place: int) -> int:
        out = ctypes.c_int()
        if call(thing, place, ctypes.byref(out)) < 0:
            raise OSError(f"method {place}")
        return out.value

    things, devices = [], ctypes.c_void_p()
    ole32 = ctypes.WinDLL("ole32")
    entered = ole32.CoInitializeEx(None, 2)  # negative: this thread is in COM already, in its own way. Fine
    try:
        if ole32.CoCreateInstance(guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 23,
                                  guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), ctypes.byref(devices)):  # IMMDeviceEnumerator
            raise OSError("no Core Audio")
        things.append(devices)
        for speakers_or_microphones in (0, 1):
            active = give(devices, 3, speakers_or_microphones, 1)  # EnumAudioEndpoints
            for i in range(number(active, 3)):
                manager = give(give(active, 4, i), 3, guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), 23, None)  # IAudioSessionManager2
                sessions = give(manager, 5)
                for j in range(number(sessions, 3)):
                    session = give(sessions, 4, j)
                    if number(session, 3) == 1:  # sound goes through it now
                        who = number(give(session, 0, guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D")), 14)  # IAudioSessionControl2
                        if who not in (0, os.getpid()):  # not Windows' own sounds, nor Mingo's
                            return True
        return False
    except Exception as exc:  # a sound card unplugged right now
        log.info("voices: who uses the sound is not known (%s)", exc)
        return None
    finally:
        for thing in reversed(things):
            call(thing, 2)  # Release
        if entered >= 0:
            ole32.CoUninitialize()
