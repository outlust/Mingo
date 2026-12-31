"""The ear that stays open, only for who turns it on («Ascolta sempre»): every phrase said in the room becomes words and
`on_phrase` gets them (the everyday package looks for appointments in them). What is said to Mingo («Hey Mingo, che ore
sono?») goes to `on_call` instead, while it is still being said.

The sound lives a few seconds more than it takes to write it, and only in memory: never a file. The log says that
something happened, never what was said, not even when something breaks (`log_blind`). What it needs comes from outside
(the microphone, the recogniser, who else wants the microphone), so the tests run it on WAV files."""
import array
import functools
import logging
import math
import re
import subprocess
import sys
import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mingo.audio.voice import BLOCK, RATE, PhraseDetector, Speech, level, to_wav

log = logging.getLogger(__name__)

SILENCE = 0.8  # seconds of silence that end a phrase
# who presses Mingo's microphone waits for the recogniser to finish the phrase it has: so a long one ends at the first
# breath after 8 seconds (both in blocks), and at 15 seconds wherever it is
LONG, BREATH = 80, 3
MAX_SECONDS = 15
# blocks with sound in them that make a word, where only the loudness tells it from a knock. Not with Silero: it hears no
# voice in knocks, chairs and beeps, and one block of it (100 ms) in a «sì» said from the other side of the room
MIN_TALK = 3
# «alle sei», «sì»: phrases with less voice than this (blocks). The recogniser knows 25 languages and hears another one in
# so little sound («Але сей», 12 times of 12): it gets again, before them, the phrases just said, whole, for this many
# seconds of sound at least and if they are this recent (12 of 12 right)
SHORT, CONTEXT, RECENT = 12, 5, 20.0
# «Hey Mingo»: the beginning of a phrase is read while it is still being said, when it is this long and at its first pause
# (blocks). LIVE: blocks between two readings of a request, for its words as they come; STILL: the pause that may be its end
LOOKS, PAUSE = (8, 13), 2
LIVE, STILL = 5, 4
# the silence that ends a request (blocks): half a request is worse than a second more. Measured on 6 real conversations:
# voice.py's adaptive pauses cut 17-19% of the turns of 2-10 seconds in the middle, these 4-8%. A finished question («Che
# ore sono?») and «Hey Mingo» alone end as soon as any other phrase
THINKS, SAID = 16, 8
CALLED = 80  # blocks to begin the request, after «Hey Mingo» alone
REQUEST = 300  # blocks: the longest request
WAITING = 4  # phrases waiting for the recogniser: one more and the oldest goes
OLD = 120  # seconds: a phrase that waited longer (a lesson, a film) belongs to another conversation
RENEW = 600  # blocks: a minute with nobody talking and the noise of the room is measured again (a fan, the evening)
DEAD = 3.0  # seconds without any sound from an open microphone: unplugged, or the PC slept
STEADY = 100  # blocks in a row after which a microphone that had gone is really back
RETRY, RETRY_MAX = 2.0, 60.0  # seconds before trying again, doubled at each failure
LOOK = 0.05  # seconds between two looks at the microphone
# what Windows keeps of each microphone in the registry (DeviceDesc, DeviceInterface_FriendlyName, EnumeratorName, FormFactor)
NAME, MAKER, BUS, FORM = ("{a45c254e-df1c-4efd-8020-67d146a850e0},2", "{b3f8fa53-0004-438e-9003-51a46e139bfc},6",
                          "{a45c254e-df1c-4efd-8020-67d146a850e0},24", "{1da5d803-d492-4edd-8c23-e0c0ffee7f0e},0")

# «Hey Mingo» as the recogniser writes it, in many voices, near and far: «Ehi, Mingo», «Eimingo», «È mingo», «Ciao bingo»;
# in Cyrillic when nothing else is said («Эй, минго.»: those letters become ours, one for one). The name alone calls only
# before a pause or a question: «Mingo è un programma» talks about it. «Ok, bingo, hai vinto» is no call: «Ok Mingo» comes
# out right after the example (43 times of 44)
FLAT = str.maketrans("èéэеийыкмнгоачу", "eeeeiiikmngoacu")
HEY = r"(?:h?e(?:h[iy]?|[iyj])|h?ay|ai|ok(?:[eay]*[iyj])?|c[ih]?ao|tchau)"
CALL = re.compile(rf"\W*(?!ok\w*\W*b)(?:{HEY}[\s,.!?]*(?:[a-z]ing[oa]|meng[oa])|(?:(?:e i|e|a|i)[\s,.!?]*)ming(?:o|a(?=\W*$|\s*[^\w\s]))"
                  r"|m[ei]ngo(?=\W*$|\s*[^\w\s]|\s+(?:che|chi|come|cosa|dove|quale?|quando|quant[aeio]|perche)\b))\b\W*")
CALL_LATER = re.compile(r"(?<=[.,!?…;:]) *(?:h?e(?:h?[iy])|ok(?:ay)?|ciao)[\s,]*mingo\b\W*")  # after something else
CALL_LAST = re.compile(r", [ao]?mingo(\W*)$")  # «Che ore sono, Mingo?»


HANGING = re.compile(r"\b(?:di|a|da|in|con|su|per|tra|fra|il|lo|la|i|gli|le|un|un[ao]|(?:[dn]e|a|da|su)(?:l|ll[oae]|i|gli)|\w*l['’]|"
                     r"e|o|che|mi|ti|si|non)\W*$", re.I)


def finished(words: str) -> bool:
    """A question that is over: not «Come faccio a?», the recogniser's mark where who asks stops to think."""
    return words.endswith("?") and not HANGING.search(words)


def log_blind(what: str, exc: Exception) -> None:
    """An error in the log without its message, which may quote what was said."""
    at = traceback.extract_tb(exc.__traceback__)[-1]
    log.warning("%s: %s in %s, line %s", what, type(exc).__name__, Path(at.filename).name, at.lineno)


@functools.cache
def example() -> bytes:
    """A call to Mingo, in its own voice (made once with speech.NaturalVoice): «Ehi Mingo, che ore sono?»."""
    return Path(__file__).with_name("ehi_mingo.wav").read_bytes()[44:]


def request(words: str, over: bool = False) -> tuple[str, str] | None:
    """What was said before «Hey Mingo», and what is asked after it: "" when it is only called. None: not for Mingo.
    over: the phrase is finished, so it is looked for after its beginning as well."""
    flat = words.lower().translate(FLAT)
    if m := CALL.match(flat):
        return "", words[m.end():]
    if over and (m := CALL_LATER.search(flat)):
        return words[:m.start()], words[m.end():]
    if over and (m := CALL_LAST.search(flat)):
        return "", words[:m.start()] + words[m.start(1):]
    return None


def chime() -> None:
    """«Dimmi»: two soft notes, a fifth of a second, for who called Mingo and is waiting."""
    if sys.platform == "win32":
        import winsound

        notes = array.array("h", (round(3000 * math.sin(math.tau * hz * i / RATE) * min(1, i / 160) * math.exp(-i / 500))
                                  for hz in (660, 880) for i in range(1600)))
        winsound.PlaySound(to_wav(notes.tobytes()), winsound.SND_MEMORY)
    else:
        subprocess.run(["afplay", "/System/Library/Sounds/Tink.aiff"], check=False)


def _bluetooth(p: dict) -> bool:
    """A Bluetooth headset, from what Windows keeps of it. Windows' own driver for them is BTHHFENUM; Intel's says it only
    in its name («Tecnologia Intel® Smart Sound per audio Bluetooth®»)."""
    return str(p.get(BUS)).startswith("BTH") or "bluetooth" in str(p.get(MAKER)).lower()


def _windows_microphones() -> tuple[list[str], int, set[str], set[str]]:
    """The microphones Windows has now, in its order, by their name in 31 letters as winmm and PortAudio give it; the place
    of the one it prefers; which names are of Bluetooth headsets, and which of real microphones that are not. Nothing is
    opened."""
    import ctypes
    import winreg
    from ctypes import wintypes

    class Caps(ctypes.Structure):  # WAVEINCAPSW
        _fields_ = [("maker", wintypes.WORD), ("product", wintypes.WORD), ("version", wintypes.UINT), ("name", wintypes.WCHAR * 32),
                    ("formats", wintypes.DWORD), ("channels", wintypes.WORD), ("reserved", wintypes.WORD)]

    headsets, others = set(), set()
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Capture") as all_:
        for n in range(winreg.QueryInfoKey(all_)[0]):
            try:
                with winreg.OpenKey(all_, winreg.EnumKey(all_, n) + r"\Properties") as key:
                    p = dict(winreg.EnumValue(key, i)[:2] for i in range(winreg.QueryInfoKey(key)[1]))
            except OSError:  # one half removed
                continue
            name = f"{p.get(NAME)} ({p.get(MAKER)})"[:31]
            if _bluetooth(p):
                headsets.add(name)
            elif p.get(FORM) in (4, 5):  # a microphone, or one of a headset with a wire: not the PC's own sound
                others.add(name)
    winmm, caps, names, first = ctypes.windll.winmm, Caps(), [], wintypes.DWORD(0)
    for i in range(winmm.waveInGetNumDevs()):
        if winmm.waveInGetDevCapsW(ctypes.c_size_t(i), ctypes.byref(caps), ctypes.sizeof(caps)) == 0:
            names.append(caps.name)
    winmm.waveInMessage(ctypes.c_void_p(0xFFFFFFFF), 0x2015, ctypes.byref(first), ctypes.byref(wintypes.DWORD()))  # the preferred
    return names, first.value, headsets, others


def microphone():
    """The microphone as voice.Recorder opens it: a stream to read, not started yet. On Windows the one it prefers now, but
    never a Bluetooth headset's: with its microphone open Windows plays the music in it like a phone call (HFP instead of
    A2DP), and this one is open all day. The PC's own instead, or none."""
    import sounddevice as sd

    device = None  # on a Mac, the one chosen in the system
    if sys.platform == "win32":
        names, first, headsets, others = _windows_microphones()
        usable = [i for i, n in enumerate(names) if n not in headsets and (i == first or n in others)]
        if not usable:
            raise OSError("no microphone, or only a Bluetooth headset's")

        def known() -> list[tuple[str, int]]:  # PortAudio's, after «Microsoft Sound Mapper»
            return [(d["name"], i) for i, d in enumerate(sd.query_devices())
                    if d["max_input_channels"] and d["hostapi"] == sd.default.hostapi][1:]
        if [name for name, _ in known()] != names:
            # it opens them by their number, and knows the ones of when Mingo started: it looks again (0.04 s). Nobody else
            # is using it: busy() has just said so. shortcut: who presses Mingo's microphone in those few thousandths of a
            # second may be told there is none, a lock shared with voice.Recorder if it ever happens
            sd._terminate()
            sd._initialize()
        device = known()[first if first in usable else usable[0]][1]
    return sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=BLOCK, device=device)


class Phrase(PhraseDetector):
    """A phrase of the room, until it turns out to be for Mingo."""

    began = 0  # the ear's block with its first sound
    named = False  # it begins with «Hey Mingo»
    awaited = False  # Mingo was waiting for it: just called, or it has asked something
    # its words when they were read last: its last block with a voice in it (None: still talking), the sound, the words
    read: tuple[int | None, bytes, str] | None = None

    @property
    def mine(self) -> bool:
        return self.named or self.awaited

    def for_mingo(self) -> None:
        """A request may stop to think, and be long."""
        self.silence_blocks, self.max_blocks = THINKS, REQUEST


def detector(speech: Speech) -> Phrase:
    """The one place where the ear says how it finds a phrase."""
    return Phrase(SILENCE, MAX_SECONDS, speech)


class Ambient:
    def __init__(self, transcribe, busy, on_phrase, stream=None, on_call=None, voices=None):
        """transcribe(wav) gives the words; busy() says that the microphone is for someone else now (asked at every
        block); on_phrase(words, at) gets each phrase, `at` being when it ended (time.monotonic).
        on_call(words, final) gets instead what is said to Mingo: ("", False) at «Hey Mingo», (words, False) as they are
        understood, (words, True) when the request is over, ("", True) when there was none.
        voices (voices.Voices): whose voice each phrase has, for alone()."""
        self.transcribe, self.busy, self.on_phrase, self.stream = transcribe, busy, on_phrase, stream or microphone
        self.on_call, self.voices = on_call, voices
        self.hearing = False  # the microphone is open now: what the sign on the screen says
        self.talking = False  # someone is in the middle of a phrase
        self.lost = False  # the microphone does not answer
        self._stop = threading.Event()
        self._wait = RETRY
        self._phrases: deque[tuple[float, Phrase | None]] = deque(maxlen=WAITING)  # None: nobody said anything more
        self._look: Phrase | None = None  # one still being said, to be read now
        self._heard = 0  # blocks
        self._awaited = 0, 0  # a phrase that begins after the first of these blocks, up to the second, is for Mingo
        self._called = False  # on_call was told that somebody is talking to Mingo, and not yet the end of it
        self._work = threading.Event()
        self._writing = False
        self._said: deque[tuple[float, bytes]] = deque(maxlen=WAITING)  # the last phrases: end, sound
        self._beside = ThreadPoolExecutor(1, "ambient-voices")

    def start(self) -> None:
        threading.Thread(target=self._listen, name="ambient-listen", daemon=True).start()
        threading.Thread(target=self._write, name="ambient-write", daemon=True).start()

    def stop(self) -> None:
        """For good: the phrases still waiting are never written (who turns it on again makes a new one)."""
        self._stop.set()
        self._work.set()

    @property
    def quiet(self) -> bool:
        """Nobody is talking and everything said is already written."""
        return not (self.talking or self._phrases or self._writing or self._called)

    def expect(self, seconds: float, sound: bytes = b"") -> None:
        """The next phrase is for Mingo without «Hey Mingo»: it has just asked something, with this sound (a short answer is
        read after it, like any other one). The seconds run only while the microphone is open: not while Mingo is still
        saying its question."""
        if sound:
            self._said.append((time.monotonic(), sound))
        self._awaited = self._heard, self._heard + round(seconds * RATE / BLOCK)

    def alone(self) -> bool | None:
        """Is there only who talks to Mingo in the room? None: not known. In on_phrase, that phrase included."""
        voices = self.voices  # gone when the ear closes
        return voices.alone() if voices else None

    def _listen(self) -> None:
        speech = Speech(far=True)
        while not self._stop.is_set():
            try:
                if self.busy():
                    self._stop.wait(LOOK * 2)
                else:
                    with self.stream() as stream:
                        self._hear(stream, speech)  # until the microphone is for someone else, or the ear is turned off
                continue
            except Exception as exc:  # no microphone, unplugged, held by another program, the PC slept
                if not self.lost:  # said once, not at every try
                    log.info("ambient: the microphone does not answer (%s), trying now and then", type(exc).__name__)
                self.lost = True
            finally:
                self._look = None
                if self.hearing and not self._stop.is_set():  # closed now: half a request is no request
                    self._pass(None)
                self.hearing = self.talking = False
            self._stop.wait(self._wait)
            self._wait = min(self._wait * 2, RETRY_MAX)

    def _pass(self, phrase: Phrase | None) -> None:
        self._phrases.append((time.monotonic(), phrase))
        self._work.set()

    def _hear(self, stream, speech: Speech) -> None:
        """Reads the microphone until someone else needs it. It never waits inside a read: on a microphone just
        unplugged that would be for ever."""
        phrase = detector(speech)
        blocks, last = 0, time.monotonic()
        while not self._stop.is_set() and not self.busy():
            now = time.monotonic()
            if now - last > DEAD:  # also when sound comes again after a sleep: half a phrase of before is no phrase
                raise TimeoutError
            if stream.read_available < BLOCK:
                self._stop.wait(LOOK)
                continue
            chunk, _ = stream.read(BLOCK)
            last, blocks, self._heard, self.hearing = now, blocks + 1, self._heard + 1, True
            if blocks == STEADY:
                self.lost, self._wait = False, RETRY
            if len(phrase.frames) >= LONG and not phrase.mine:
                phrase.silence_blocks = BREATH
            done = phrase.feed(bytes(chunk))
            self.talking = phrase.spoke and not done
            if self.on_call:
                self._watch(phrase, done)
            if done or (not phrase.spoke and phrase.seen >= RENEW):
                following = detector(speech)
                # its noise is the one of the pause just heard: measured again on its first blocks, as voice.py does,
                # it would miss a «sì» said right after
                if phrase.quiet or not done:
                    following.noise = min(following.NOISE_CAP, *map(level, phrase.frames[-phrase.PRE_ROLL:]))
                else:  # cut while someone was talking: no pause to measure
                    following.noise = phrase.noise
                following.seen = following.CALIBRATION
                if done and sum(phrase.talking) >= (1 if speech.available else MIN_TALK):
                    self._pass(phrase)
                phrase = following

    def _watch(self, phrase: Phrase, done: bool) -> None:
        """At each block: is Mingo waiting for this phrase? Is it time to read what has been said of it until now?"""
        said = len(phrase.frames) - phrase.first if phrase.spoke else 0  # blocks, from its first sound
        if said == 1:
            phrase.began = self._heard
        self._wait_for(phrase)
        if self._heard == self._awaited[1] and not phrase.mine:
            self._pass(None)
        if phrase.mine:
            due = said % LIVE == 0 and phrase.quiet < STILL or phrase.quiet == STILL
            if not phrase.quiet:
                phrase.silence_blocks = THINKS  # it was not over: more has been said
        else:
            due = said in LOOKS or phrase.quiet == PAUSE and said <= LOOKS[-1] + PAUSE
        if done:
            self._look = None  # now it is read whole
        elif due:
            self._look = phrase
            self._work.set()

    def _wait_for(self, phrase: Phrase) -> None:
        since, until = self._awaited
        if not phrase.mine and since < phrase.began <= until:
            phrase.awaited = True
            phrase.for_mingo()

    def _write(self) -> None:
        wait = RETRY
        while not self._stop.is_set():
            if not self._work.wait(RECENT):
                self._said.clear()
            self._work.clear()
            while (self._look or self._phrases) and not self._stop.is_set():
                try:
                    if self._phrases and time.monotonic() - self._phrases[0][0] > OLD:
                        self._phrases.popleft()
                        continue
                    if self.busy():  # the words shown live in the chat come first
                        self._stop.wait(LOOK * 2)
                        continue
                    look, self._look = self._look, None
                    if look:
                        self._live(look)
                    else:
                        self._writing = True
                        self._over(*self._phrases.popleft())
                    wait = RETRY
                except Exception as exc:
                    log_blind("ambient: phrase lost", exc)
                    self._stop.wait(wait)
                    wait = min(wait * 2, RETRY_MAX)
                finally:
                    self._writing = False
        self._phrases.clear()  # turned off: the sound goes now, not when Python tidies up
        self._said.clear()
        self.voices = None
        self._beside.shutdown(wait=False)
        if self._called:
            self._call("", True)

    def _call(self, words: str, final: bool) -> None:
        self._called = not final
        if final:
            self._awaited = 0, 0
        self.on_call(words[:1].upper() + words[1:], final)

    def _live(self, phrase: Phrase) -> None:
        """A phrase still being said. One for Mingo: its words until now. Another: does it begin with «Hey Mingo»?"""
        words = self._read(time.monotonic(), phrase, call=not phrase.awaited)
        found = request(words)
        if found and not phrase.mine:
            phrase.named = True
            phrase.for_mingo()
            self._awaited = phrase.began, self._heard + CALLED
            self._call(found[1], False)
        elif phrase.mine and (asked := found[1] if found else "" if phrase.named else words):
            self._call(asked, False)
        if phrase.mine and phrase.read[0] == phrase.last and (finished(words) or found and not found[1]):
            phrase.silence_blocks = SAID

    def _over(self, at: float, phrase: Phrase | None) -> None:
        """A finished phrase: to Mingo what is for it, to the room the rest. None: whoever called Mingo said nothing more."""
        if not phrase:
            if self._called:
                self._call("", True)
            return
        self._wait_for(phrase)  # «Hey Mingo» may have been understood only now, on a slow PC
        # beside its words, which take longer: nobody waits for it
        whose = self.voices and self._beside.submit(self.voices.listen, b"".join(phrase.frames[phrase.first:phrase.last + 1]),
                                                    sum(phrase.talking))
        # maybe a call also when, on a slow PC, it was over before its beginning was looked at
        words = room = self._read(at, phrase, call=phrase.named or self.on_call and not (phrase.read or phrase.awaited))
        if self._stop.is_set():
            return
        if words:
            self._said.append((at, phrase.read[1]))
        found = request(words, over=True) if self.on_call else None
        if phrase.awaited and words and not found:
            found = "", words
        if found:
            room, asked = found
            if asked:
                self._call(asked, True)
            else:
                self._awaited = phrase.began, self._heard + CALLED
                self._call("", False)
                if phrase.speech.available:  # it does not take the two notes for a voice
                    threading.Thread(target=chime, name="chime", daemon=True).start()
        elif phrase.named or self._called and self._heard >= self._awaited[1]:
            self._call("", True)  # it was not «Hey Mingo», or only a noise came after it
        if words and whose:
            self.voices.note(at, whose, to_mingo=bool(found))
        if room:
            self.on_phrase(room, at)

    def _read(self, at: float, phrase: Phrase, call: bool = False) -> str:
        """The words of a phrase until now, read after other ones that do not come back: a short one after those just said;
        what is a call to Mingo, or may be, after an example of one. With 22 synthetic voices, 3 metres away, 243 calls of
        260 are understood and not 149, and 12% of the words of a request are wrong and not 30% (2026-12-26)."""
        last = phrase.last if phrase.quiet >= STILL else None  # its last word may still be going on
        if phrase.mine and phrase.read and phrase.read[0] == phrase.last:
            return phrase.read[2]  # nothing more was said
        wav, before = phrase.wav(), example() if call else b""
        if sum(phrase.talking) < SHORT and not call:
            for ended, its_sound in reversed(self._said):
                if at - ended > RECENT or len(before) >= 2 * RATE * CONTEXT:
                    break
                before = its_sound + before
            before = before or example()  # alone it may come in another language: «See» for «sì»
        # a call keeps the words it had: now and then the same sound, a little longer, comes back empty
        words = self.transcribe(wav, before) or (phrase.read[2] if phrase.named else "")
        phrase.read = last, wav[44:], words
        return words
