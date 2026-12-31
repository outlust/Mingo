"""«Ascolta sempre»: the ear that stays open (mingo/audio/ambient.py), the question about an appointment heard in the room
(everyday package) and its place in the island. Fake microphones and a fake recogniser: no sound is recorded here."""
import array
import itertools
import logging
import math
import threading
import time
from datetime import datetime, timedelta

import pytest

from mingo.audio import ambient, voice
from mingo.core.assistant import Assistant
from mingo.core.config import data_dir
from mingo.desktop import island_native
from mingo.engines.engine import EngineUnavailable
from mingo.packages import everyday
from mingo.packages.everyday import agenda, overheard
from mingo.understanding import router

BLOCK_SECONDS = voice.BLOCK / voice.RATE


def tone(seconds: float) -> bytes:
    n = round(seconds * voice.RATE)
    return array.array("h", (int(9000 * math.sin(i / 5)) for i in range(n))).tobytes()


def silence(seconds: float) -> bytes:
    return bytes(2 * round(seconds * voice.RATE))


class Mic:
    """A microphone that plays some sound as fast as it is read, then stays mute (open, with no sound coming)."""

    def __init__(self, sound: bytes):
        self.sound, self.open, self.opened = sound, False, 0

    def __call__(self):
        return self

    def __enter__(self):
        self.open, self.opened = True, self.opened + 1
        return self

    def __exit__(self, *_):
        self.open = False

    @property
    def read_available(self) -> int:
        return len(self.sound) // 2

    def read(self, n: int):
        chunk, self.sound = self.sound[:2 * n], self.sound[2 * n:]
        return chunk, False


def until(true, seconds: float = 5.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.005)
    return bool(true())


def a_word_each(wav: bytes, before: bytes = b"") -> str:
    """Like a true recogniser: a word for each sound in the WAV."""
    loud = [voice.level(wav[i:i + 2 * voice.BLOCK]) > 3000 for i in range(44, len(wav), 2 * voice.BLOCK)]
    return " ".join("parola" for sound, _ in itertools.groupby(loud) if sound)


@pytest.fixture
def ears(monkeypatch):
    """Ears that are closed when the test ends, on a clock that does not make it wait."""
    made = []
    monkeypatch.setattr(ambient, "RETRY", 0.01)
    monkeypatch.setattr(ambient, "LOOK", 0.002)

    def make(stream, transcribe=lambda wav, before: f"{voice.wav_seconds(wav):.0f}", busy=lambda: False, on_phrase=None,
             on_call=None, voices=None):
        heard = []
        ear = ambient.Ambient(transcribe, busy, on_phrase or (lambda words, at: heard.append(words)), stream, on_call, voices)
        ear.heard = heard
        made.append(ear)
        ear.start()
        return ear
    yield make
    for ear in made:
        ear.stop()


# ---- the ear ---------------------------------------------------------------------------------------

def test_every_phrase_is_written_and_noises_are_not(ears):
    mic = Mic(silence(1) + tone(2) + silence(1) + tone(0.1) + silence(1.5) + tone(4) + silence(1))
    ear = ears(mic)
    assert until(lambda: len(ear.heard) == 2) and until(lambda: not mic.sound)
    assert ear.heard == ["3", "5"]  # with the air around the words; the knock in the middle is no phrase
    assert ear.hearing and ear.quiet


def test_a_yes_right_after_the_other_ones_words_is_heard(ears):
    ear = ears(Mic(silence(1) + tone(2) + silence(0.9) + tone(0.3) + silence(1)), a_word_each)
    assert until(lambda: len(ear.heard) == 2)


def test_a_yes_from_the_other_side_of_the_room_is_heard(ears, monkeypatch):
    """Silero finds one block of voice in it, and none in a knock: with Silero no phrase is too short."""
    monkeypatch.setattr(voice.Speech, "available", property(lambda self: True))
    monkeypatch.setattr(voice.Speech, "score", lambda self, block: 0.9 if voice.level(block) > 3000 else 0.0)
    ear = ears(Mic(silence(1) + tone(2) + silence(1) + tone(0.1) + silence(1.5)), a_word_each)
    assert until(lambda: ear.heard == ["parola", "parola"])


def test_a_short_answer_is_written_after_the_phrases_before_it(ears, monkeypatch):
    """«Alle sei» alone comes out in another language: the recogniser hears again, whole, what was just said."""
    heard = []

    def read(wav, before):
        heard.append((len(wav), before))
        return "Alle sei." if before else "Але сей."
    phrase, now, ear = ambient.detector(voice.Speech()), time.monotonic(), ears(Mic(b""), transcribe=read)
    for i in range(0, len(sound := silence(1) + tone(0.7) + silence(1)), 2 * voice.BLOCK):
        phrase.feed(sound[i:i + 2 * voice.BLOCK])
    assert ear._read(now, phrase) == "Alle sei." and heard[-1][1] == ambient.example()  # nothing said before: Italian all the same
    ear._said.extend([(now - 9, tone(3)), (now - 7, tone(4)), (now - 2, tone(2))])
    assert ear._read(now, phrase) == "Alle sei." and heard[-1][1] == tone(4) + tone(2)  # the last ones, five seconds at least
    ear._read(now + ambient.RECENT + 1, phrase)
    assert heard[-1][1] == ambient.example()  # another conversation
    ear.expect(4, tone(5))  # Mingo asks it
    assert ear._read(now, phrase) == "Alle sei." and heard[-1][1] == tone(5)
    phrase.talking = [True] * ambient.SHORT
    ear._read(now, phrase)
    assert heard[-1] == (heard[0][0], b"")  # long enough alone
    monkeypatch.setattr(ambient, "RECENT", 0.01)
    ear._work.set()
    assert until(lambda: not ear._said)  # and the sound is not kept when nobody talks


def test_a_long_phrase_ends_at_a_breath(ears):
    """The recogniser is never held for long: Mingo's own microphone needs it too."""
    ear = ears(Mic(silence(1) + tone(5) + silence(0.4) + tone(4) + silence(0.4) + tone(20) + silence(1)))
    assert until(lambda: len(ear.heard) == 3)
    assert ear.heard == ["10", "15", "6"]  # the first ends at its second breath; twenty seconds without one are cut


def test_the_microphone_is_left_at_once_and_taken_again(ears):
    """Mingo's microphone, a dictation, a lesson, Mingo talking: the ear closes, half a phrase is not written."""
    taken = threading.Event()
    mic = Mic(silence(1) + tone(1))
    ear = ears(mic, busy=taken.is_set)
    assert until(lambda: ear.talking)
    taken.set()
    assert until(lambda: not mic.open) and not ear.hearing and not ear.talking
    mic.sound = silence(1) + tone(3) + silence(1)
    time.sleep(0.05)
    assert mic.sound and not ear.heard  # nothing is read while it is someone else's
    taken.clear()
    assert until(lambda: ear.heard == ["4"]) and mic.opened == 2


def test_phrases_wait_while_the_chat_needs_the_recogniser(ears):
    taken = threading.Event()
    ear = ears(Mic(b""), busy=taken.is_set)
    taken.set()
    phrase = ambient.detector(voice.Speech())
    for i in range(0, len(sound := silence(1) + tone(1) + silence(1)), 2 * voice.BLOCK):
        phrase.feed(sound[i:i + 2 * voice.BLOCK])
    ear._phrases.append((time.monotonic(), phrase))
    ear._phrases.append((time.monotonic() - ambient.OLD - 1, phrase))  # of another conversation
    ear._work.set()
    time.sleep(0.05)
    assert not ear.heard and not ear.quiet
    taken.clear()
    assert until(lambda: ear.quiet and ear.heard) and len(ear.heard) == 1


def test_only_a_few_phrases_wait_the_newest(ears):
    go = threading.Event()
    many = b"".join(tone(2 + i % 5) + silence(1) for i in range(9))  # 2, 3, 4, 5, 6, 2, 3, 4, 5 seconds

    def slow(wav, before):
        go.wait(5)
        return f"{voice.wav_seconds(wav) - 1:.0f}"
    mic = Mic(silence(1) + many)
    ear = ears(mic, transcribe=slow)
    assert until(lambda: not mic.sound)
    go.set()
    assert until(lambda: len(ear.heard) == 1 + ambient.WAITING)
    assert ear.heard[1:] == ["2", "3", "4", "5"]


def test_a_microphone_that_goes_and_comes_back(ears, monkeypatch, caplog):
    """Unplugged, held by another program, the PC asleep: tried now and then, one line in the log, then it hears again."""
    monkeypatch.setattr(ambient, "RETRY_MAX", 0.04)
    monkeypatch.setattr(ambient, "DEAD", 0.05)
    monkeypatch.setattr(ambient, "STEADY", 5)
    there, tries, mic = threading.Event(), [], Mic(silence(1) + tone(1) + silence(1))

    def stream():
        tries.append(time.monotonic())
        if not there.is_set():
            raise OSError("no such device")
        return mic
    with caplog.at_level(logging.INFO):
        ear = ears(stream, a_word_each)
        assert until(lambda: len(tries) > 5) and ear.lost and not ear.hearing
        assert len([r for r in caplog.records if "microphone" in r.getMessage()]) == 1
    there.set()
    assert until(lambda: len(ear.heard) == 1)
    assert until(lambda: mic.opened > 1)  # open but mute: opened again
    mic.sound = silence(1) + tone(1) + silence(1)
    assert until(lambda: len(ear.heard) == 2) and not ear.lost


def test_which_microphones_are_bluetooth():
    """As the registry has them on a PC with Intel's Bluetooth sound and on one with Windows' own."""
    assert ambient._bluetooth({ambient.BUS: "INTELAUDIO", ambient.MAKER: "Tecnologia Intel® Smart Sound per audio Bluetooth®"})
    assert ambient._bluetooth({ambient.BUS: "BTHHFENUM", ambient.MAKER: "WH-1000XM4 Hands-Free AG Audio"})
    assert not ambient._bluetooth({ambient.BUS: "INTELAUDIO", ambient.MAKER: "Tecnologia Intel® Smart Sound per microfoni digitali"})
    assert not ambient._bluetooth({ambient.BUS: "USB", ambient.MAKER: "Cuffie USB"}) and not ambient._bluetooth({})


def test_never_the_microphone_of_bluetooth_headphones(monkeypatch):
    """With it open Windows plays the music like a phone call: the PC's own instead, or the ear stays closed. PortAudio
    opens by number, and the numbers move when something is plugged in or preferred."""
    import sys
    from types import SimpleNamespace

    pc, phones, stereo, usb = "Gruppo microfoni (Realtek(R) Aud", "Cuffie (WH-1000XM4)", "Missaggio stereo (Realtek(R) Au", "Microfono (Yeti)"
    now, known, opened, looked = [pc], [pc], [], []  # what Windows has, what PortAudio found when it looked

    def look():
        looked.append(1)
        known[:] = now

    def listen(names, first=0):
        now[:] = names
        monkeypatch.setattr(ambient, "_windows_microphones", lambda: (names, first, {phones}, {pc, usb}))
        ambient.microphone()
        return opened[-1], len(looked)
    monkeypatch.setitem(sys.modules, "sounddevice", SimpleNamespace(
        default=SimpleNamespace(hostapi=0), _terminate=lambda: None, _initialize=look,
        query_devices=lambda: [{"name": n, "hostapi": 0, "max_input_channels": 2} for n in ["Microsoft Sound Mapper", *known]],
        RawInputStream=lambda **how: opened.append(now[how["device"] - 1])))
    monkeypatch.setattr(sys, "platform", "win32")
    assert listen([pc]) == (pc, 0)
    assert listen([phones, stereo, pc]) == (pc, 1)  # turned on while Mingo runs
    assert listen([phones, stereo, pc]) == (pc, 1)
    assert listen([pc, stereo, phones], first=2) == (pc, 2)  # the same ones in another order
    assert listen([pc, usb, phones], first=1) == (usb, 3)  # the one you prefer, when it is not the headphones
    for none in ([phones], []):
        with pytest.raises(OSError):
            listen(none)
    assert listen([usb]) == (usb, 4)  # the first one ever plugged in


def test_hours_of_silence_keep_nothing(ears, monkeypatch):
    made = []
    real = ambient.detector
    monkeypatch.setattr(ambient, "detector", lambda speech: made.append(real(speech)) or made[-1])
    mic = Mic(silence(130))
    ears(mic)
    assert until(lambda: not mic.sound, 20)
    assert len(made) == 3 and all(len(d.frames) <= d.PRE_ROLL + 1 for d in made)  # the room's noise measured every minute


def test_after_stop_nothing_is_written(ears):
    go = threading.Event()
    mic = Mic(silence(1) + (tone(1) + silence(1)) * 3)
    ear = ears(mic, transcribe=lambda wav, before: go.wait(5) and "parole")
    assert until(lambda: not mic.sound)
    ear.stop()
    go.set()
    assert until(lambda: not mic.open) and not ear.heard
    assert until(lambda: not ear._said and not ear._phrases)  # nor kept


def test_an_error_never_brings_the_words_into_the_log(ears, caplog):
    def broken(words, at):
        raise ValueError(f"cannot read «{words}»")
    with caplog.at_level(logging.DEBUG):
        ears(Mic(silence(1) + tone(1) + silence(1)), lambda wav, before: "ci vediamo da Ermenegilda", on_phrase=broken)
        assert until(lambda: "phrase lost" in caplog.text)
    assert "ValueError" in caplog.text and "Ermenegilda" not in caplog.text


# ---- «Hey Mingo» ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("words,asked", [
    # as Parakeet writes them, from many voices near and far
    ("Ehi Mingo, che ore sono?", "che ore sono?"), ("Hey Mingo!", ""), ("Eimingo, apri le foto.", "apri le foto."),
    ("È mingo, segna che giovedì ho il dentista.", "segna che giovedì ho il dentista."), ("Эй, минго.", ""), ("Чаоминго.", ""),
    ("E i mingo quanto fa 12x7?", "quanto fa 12x7?"), ("Okay, Mingo.", ""), ("Ciao bingo, che tempo fa?", "che tempo fa?"),
    ("Ciao Mingo, domani che tempo fa?", "domani che tempo fa?"), ("Mingo.", ""), ("Mingo, apri la posta.", "apri la posta."),
    ("Mingo che ore sono?", "che ore sono?"),
    # not for it
    ("Mingo è un programma per il computer.", None), ("Mingo non funzionava.", None), ("Bingo!", None), ("Domingo canta.", None), ("E minga vero che lo pago io.", None),
    ("Ok, bingo, hai vinto.", None), ("E mi ingolfo sempre.", None), ("Ehi Mirko, che ore sono?", None), ("Ciao Marco.", None), ("Ok, va bene.", None), ("", None),
])
def test_what_is_for_mingo(words, asked):
    assert ambient.request(words) == (None if asked is None else ("", asked))


@pytest.mark.parametrize("words,found", [
    ("Che ore sono, Mingo?", ("", "Che ore sono?")), ("Grazie, Mingo.", ("", "Grazie.")),
    ("Allora andiamo. Hey Mingo, che tempo fa?", ("Allora andiamo.", "che tempo fa?")),
    ("Questo è Mingo.", None), ("Gli ho detto ehi Mingo e si è acceso.", None), ("Hai spento Mingo?", None),
])
def test_a_finished_phrase_is_looked_at_whole(words, found):
    assert ambient.request(words, over=True) == found
    assert ambient.request(words) is None  # while it is being said only its beginning counts


class Said(Mic):
    """A microphone with words in it: a tone for each one, that the recogniser knows by its pitch. A number is a silence, in
    seconds. The next block comes when the ear has read what it wanted of the ones before: as with a very quick PC."""

    def __init__(self, *said):
        self.words, self.told, self.blocks, self.ear, sound = [], [], 0, None, silence(1)
        for part in said:
            for word in part.split() if isinstance(part, str) else ():
                half = 4 + len(self.words)  # samples
                self.words.append(word)
                sound += array.array("h", (9000 if i // half % 2 else -9000 for i in range(4800))).tobytes() + silence(0.1)
            sound += silence(part) if not isinstance(part, str) else b""
        super().__init__(sound + silence(1.5))

    def transcribe(self, wav: bytes, before: bytes = b"") -> str:
        said, sound = [], False
        for i in range(44, len(wav), 2 * voice.BLOCK):
            block = array.array("h", wav[i:i + 2 * voice.BLOCK])
            loud = voice.level(block.tobytes()) > 3000
            if loud and not sound:
                turns = sum((x < 0) != (y < 0) for x, y in zip(block, block[1:]))
                said.append(self.words[round(len(block) / (turns + 1)) - 4])
            sound = loud
        return " ".join(said)

    def call(self, words: str, final: bool) -> None:
        self.told.append((words, final, self.blocks))

    @property
    def read_available(self) -> int:
        work = self.ear and self.ear._work
        return super().read_available if work and work.idle and not work.is_set() else 0

    def read(self, n: int):
        self.blocks += 1
        return super().read(n)


class Work(threading.Event):
    idle = False  # who reads is waiting for something to read

    def wait(self, timeout=None):
        self.idle = True
        done = super().wait(timeout)
        self.idle = False
        return done


@pytest.fixture
def said(ears, monkeypatch):
    """said("Ehi Mingo", 2, "che ore sono?"): the microphone, when everything in it has been heard, with its ear."""
    monkeypatch.setattr(ambient.threading, "Event", Work)

    def hear(*parts, hears=lambda words: words, meanwhile=lambda mic: None):
        mic = Said(*parts)
        mic.ear = ears(mic, lambda wav, before: hears(mic.transcribe(wav)), on_call=mic.call)
        meanwhile(mic)
        assert until(lambda: not mic.sound and mic.ear._work.idle and not mic.ear._work.is_set(), 20)
        return mic
    return hear


def test_hey_mingo_and_the_request_in_one_breath(said):
    mic = said("Ehi Mingo, che ore sono?", 2, "Ciao Marco.")
    assert mic.told[-1][:2] == ("Che ore sono?", True) and [final for _, final, _ in mic.told].count(True) == 1
    assert mic.told[0][2] <= 10 + 8 + 1  # after a second of silence, 0.8 seconds of voice: «Mingo» has just been said
    live = [words for words, final, _ in mic.told if not final]
    assert live == sorted(live, key=len) and "Che ore" in live  # its words as they come
    assert mic.ear.heard == ["Ciao Marco."] and mic.ear.quiet  # what is said to Mingo is not said to the room


def test_a_call_is_read_after_an_example_of_one(ears):
    """From the other side of the room «Ehi Mingo» alone comes out as «Amen go»."""
    told = []
    assert 2 < len(ambient.example()) / 2 / voice.RATE < 3
    ear = ears(Mic(silence(1) + tone(2) + silence(2) + tone(2) + silence(1)),
               lambda wav, before: "Ehi Mingo, spegni il PC." if before == ambient.example() else "Amen go.",
               on_call=lambda *call: told.append(call))
    assert until(lambda: ("Spegni il PC.", True) in told) and not ear.heard


def test_a_request_is_not_lost_when_its_last_reading_is_empty(said):
    mic = said("Ehi Mingo, spegni il PC.", hears=lambda words: "" if words.endswith("PC.") else words)
    assert mic.told[-1][:2] == ("Spegni il", True)


def test_a_request_that_stops_to_think_is_one(said):
    mic = said("Ehi Mingo, segna che giovedì", 1.2, "ho il dentista.", 2)
    assert mic.told[-1][:2] == ("Segna che giovedì ho il dentista.", True) and [t[1] for t in mic.told].count(True) == 1
    ends = lambda *parts: next(at for _, final, at in said(*parts).told if final) - 4 * sum(len(p.split()) for p in parts if isinstance(p, str))
    slow, quick = ends("Ehi Mingo, segna il dentista.", 2), ends("Ehi Mingo, che ore sono?", 2)
    assert slow - quick == ambient.THINKS - ambient.SAID  # a finished question is answered at once
    assert ambient.finished("Che ore sono?") and not ambient.finished("Come faccio a?") and not ambient.finished("Che cosa c'è nell'?")
    mic = said("Ehi Mingo, che ore sono?", 0.6, "a Tokyo", 1.2, "adesso", 2)  # it only looked finished
    assert mic.told[-1][:2] == ("Che ore sono? a Tokyo adesso", True)


def test_hey_mingo_alone_waits_for_the_request(said, monkeypatch):
    chimes = []
    monkeypatch.setattr(ambient, "chime", lambda: chimes.append(1))
    monkeypatch.setattr(voice.Speech, "available", property(lambda self: True))
    monkeypatch.setattr(voice.Speech, "score", lambda self, block: 0.9 if voice.level(block) > 3000 else 0.0)
    mic = said("Ehi Mingo", 3, "che ore sono?")
    assert mic.told[0][:2] == ("", False) and mic.told[-1][:2] == ("Che ore sono?", True)
    assert not mic.ear.heard and until(lambda: chimes == [1])


def test_hey_mingo_and_nothing_more(said):
    mic = said("Ehi Mingo", 9, "Ciao Marco.")
    assert [t[:2] for t in mic.told] == [("", False), ("", False), ("", True)]
    assert mic.ear.heard == ["Ciao Marco."] and mic.told[-1][2] - mic.told[0][2] <= ambient.CALLED + 10


def test_a_noise_after_hey_mingo_is_not_the_request(said):
    mic = said("Ehi Mingo", 2, "toc", 2, "che ore sono?", hears=lambda words: words.replace("toc", "").strip())
    assert mic.told[-1][:2] == ("Che ore sono?", True) and ("", True) not in [t[:2] for t in mic.told]


def test_something_that_only_began_like_hey_mingo(said):
    mic = said("E mingo lfo sempre", hears=lambda words: words.replace("mingo lfo", "mi ingolfo"))
    assert [t[:2] for t in mic.told] == [("", False), ("", True)] and mic.ear.heard == ["E mi ingolfo sempre"]


def test_a_question_of_mingo_needs_no_hey_mingo(said):
    asked = lambda mic: mic.ear.expect(4)
    mic = said(2, "sì, aprilo", 2, "Ciao Marco.", meanwhile=asked)
    assert mic.told[-1][:2] == ("Sì, aprilo", True) and mic.ear.heard == ["Ciao Marco."]
    mic = said(5, "Ciao Marco.", meanwhile=asked)  # too late: it is for somebody else
    assert not mic.told and mic.ear.heard == ["Ciao Marco."]


def test_on_a_slow_pc_the_request_is_not_lost(ears):
    """«Hey Mingo» is read when the request has already begun, in a phrase of its own."""
    go = threading.Event()
    mic = Said("Ehi Mingo", 1, "che ore sono?")

    def slow(wav, before):
        go.wait(5)
        return mic.transcribe(wav)
    ear = ears(lambda: Mic.__call__(mic), slow, on_call=mic.call)
    mic.ear = type("Quick", (), {"_work": type("", (), {"idle": True, "is_set": lambda self: False})()})()
    assert until(lambda: len(mic.sound) < 2 * voice.RATE)  # in the middle of its last words
    go.set()
    assert until(lambda: mic.told and mic.told[-1][:2] == ("Che ore sono?", True)) and not ear.heard


def test_a_request_cut_in_the_middle_is_no_request(ears):
    """The microphone goes to somebody else, or «Ascolta sempre» is turned off, while Mingo is being asked something."""
    for off in (lambda ear: taken.set(), lambda ear: ear.stop()):
        taken, told = threading.Event(), []
        mic = Mic(silence(1) + tone(2))  # and it goes on
        ear = ears(mic, lambda wav, before: "Ehi Mingo, apri", taken.is_set, on_call=lambda *call: told.append(call))
        assert until(lambda: ("Apri", False) in told) and not ear.quiet
        off(ear)
        taken.clear()
        assert until(lambda: told[-1] == ("", True)) and ("Apri", True) not in told and not ear.heard


def test_who_talks_to_somebody_else_costs_little(said):
    """The beginning of a phrase is read twice at most, then the phrase, whole."""
    read = []
    said("allora ci vediamo domani mattina davanti alla stazione", hears=lambda words: read.append(words) or words)
    assert len(read) == 3 and [len(words.split()) for words in read] == [2, 4, 8]


def test_from_hey_mingo_to_the_answer(monkeypatch, ears):
    """The whole way: the ear, the island that listens, the answer; the ear is closed while Mingo thinks and talks."""
    core = Assistant()
    mic = Said("Ehi Mingo", 1, "che ore sono?")
    monkeypatch.setattr(ambient, "microphone", mic)
    monkeypatch.setattr(ambient.threading, "Event", Work)
    monkeypatch.setattr(core.ears, "ready", lambda: True)
    monkeypatch.setattr(core.ears, "transcribe", mic.transcribe)
    monkeypatch.setattr(core, "llm_if_ready", lambda: None)
    asked, views = [], []

    def handle(text, **how):
        asked.append((text, until(lambda: not mic.open), everyday.listening(core)))
        return {"text": "Sono le tre.", "blocks": [], "kind": "info"}
    monkeypatch.setattr(core, "handle", handle)
    core.settings.jobs["always_listen"] = True
    core.sign_shown = core.island_free = lambda: True
    everyday.start(core)
    try:
        mic.ear = core.state["everyday"]["room"].ear
        assert until(lambda: views.append(core.island_view()["text"]) or asked)
        assert asked == [("Che ore sono?", True, "")]
        assert until(lambda: core.island_view()["text"] == "Sono le tre, signore.") and until(lambda: mic.open)  # and it listens again
        assert "«Che ore sono?»" in views or "«Che ore»" in views
    finally:
        everyday.stop(core)
        core.state["everyday"]["reminders"].stop()


@pytest.mark.silero
def test_the_real_detector_hears_nobody_in_noise(ears):
    if not voice.Speech().available:
        pytest.skip("silero-vad-lite not installed")
    import random

    rnd = random.Random(1)
    mic = Mic(array.array("h", (rnd.randint(-2500, 2500) for _ in range(voice.RATE * 6))).tobytes())
    ear = ears(mic)
    assert until(lambda: not mic.sound, 20) and not ear.heard


# ---- the question --------------------------------------------------------------------------------------

DAY = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=2)


def fake_appointment(phrases, now=None):
    """The last hour said («alle 17») in two days, or one day later with «dopo»; a «no» after it takes it away. «Anzi alle
    18» only changes one said before."""
    found = None
    for p in phrases:
        hour = next((int(w) for w in p.split() if w.isdigit()), None)
        if hour is not None and (found or p.split()[0] not in ("anzi", "ancora", "davvero", "facciamo", "no", "scusa")):
            start = DAY + timedelta(hours=hour, days="dopo" in p)
            title = next((t for t in ("Cena da Ermenegilda", "Dentista") if t.split()[0].lower() in p), "Incontro")
            found = {"title": title, "start": start, "end": start + timedelta(hours=1), "all_day": False, "remind": None, "heard": p}
        elif p == "no":
            found = None
    return found


class FakeEar:
    def __init__(self, transcribe, busy, on_phrase, stream=None, on_call=None, voices=None):
        self.busy, self.on_phrase, self.on_call, self.voices = busy, on_phrase, on_call, voices
        self.quiet, self.lost, self.state, self.waits = True, False, "made", 0

    def start(self): self.state = "started"
    def stop(self): self.state = "stopped"
    def alone(self): return None
    def expect(self, seconds, sound=b""): self.waits, self.asked = seconds, sound


@pytest.fixture
def room(monkeypatch):
    """Mingo with «Ascolta sempre» on. room.say(...) is what is said, room.calm() lets the wait before the question go by."""
    monkeypatch.setattr(ambient, "Ambient", FakeEar)
    monkeypatch.setattr(overheard, "appointment", fake_appointment)
    core = Assistant()
    monkeypatch.setattr(core.ears, "ready", lambda: True)
    monkeypatch.setattr(core, "llm_if_ready", lambda: None)
    said_aloud = []
    monkeypatch.setattr(core.speaker, "say", lambda text: said_aloud.append(text))
    core.settings.speak_replies = True
    core.island_free = core.sign_shown = lambda: True
    core.set_setting("always_listen", True)

    class Room:
        pass
    r = Room()
    r.core, r.aloud = core, said_aloud
    r.inside = lambda: core.state["everyday"]["room"]
    r.say = lambda *phrases, at=None: [r.inside().ear.on_phrase(p, at or time.monotonic()) for p in phrases]

    def calm():
        timer = r.inside().timer
        if timer:
            timer.cancel()
            r.inside().timer = None
            timer.function(*timer.args)
    r.calm = calm
    r.news = lambda: [n for n in core.news.recent() if n["icon"] == "ear"]
    r.asks = lambda: (lambda q: q and f"{q['text']} {q['tail']}")(core.island_question)
    r.press = lambda n: core.island_press(core.island_question["id"], n)
    r.events = lambda: [(e["title"], e["start"][11:]) for e in everyday._agenda(core).events]
    core.island_message = None
    yield r
    everyday.stop(core)


def test_it_is_off_until_someone_turns_it_on():
    core = Assistant()
    everyday.start(core)
    try:
        item = next(i for i in core.settings_view()["items"] if i["key"] == "always_listen")
        assert item["value"] is False and "anche chi è con te" in item["label"]
        assert core.state["everyday"]["room"] is None and core.listening() == "" and core.home()["listening"] == ""
    finally:
        core.state["everyday"]["reminders"].stop()


def test_an_answer_is_awaited_only_where_it_can_be_heard(room):
    core, ear = room.core, room.inside().ear
    expect = core.tool("expect")
    core.speaker.just_said = lambda: b"A che ora?"
    assert expect(core, 7) is True and ear.waits == 7 and ear.asked == b"A che ora?"  # «alle sei» is read after it
    ear.lost = True
    assert expect(core, 9) is False
    ear.lost, core.sign_shown = False, lambda: False
    assert expect(core, 9) is False
    core.sign_shown = lambda: True
    core.set_setting("always_listen", False)
    assert expect(core, 9) is False and ear.waits == 7


def test_the_question_comes_after_a_little_calm_in_the_island_and_in_the_news(room):
    room.say("ci vediamo alle 17")
    assert room.asks() is None  # not at once: they may still change it
    room.calm()
    view = room.core.visual_view()
    assert view["text"] == "Segno in agenda: Incontro," and view["tail"].endswith("alle 17:00?")
    assert view["kind"] == "ask" and view["buttons"] == ["Sì", "No"] and view["listening"] == "on"
    (news,) = room.news()
    assert news["text"].startswith("Segno in agenda: Incontro, ") and [b["label"] for b in news["buttons"]] == ["Sì", "No"]
    assert not room.aloud and not room.events()  # never spoken, nothing written yet
    room.say("bene", "ancora alle 17")
    room.calm()
    assert len(room.news()) == 1  # once


def test_no_question_while_they_are_talking(room):
    room.say("alle 17")
    room.inside().ear.quiet = False
    room.calm()
    assert room.asks() is None and room.inside().timer
    since = room.inside().timer.args[2]
    room.inside().timer.args = (*room.inside().timer.args[:2], since - everyday.PATIENCE)  # they never stop
    room.calm()
    assert room.asks()


def test_the_question_lasts_thirty_seconds_from_when_it_is_seen(room, monkeypatch):
    core = room.core
    core.island_free = lambda: False  # the chat is open over it
    room.say("alle 17")
    room.calm()
    core.island_view()
    assert core.island_question["until"] is None
    core.island_free = lambda: True
    assert core.island_view()["kind"] == "ask"
    now = time.time()
    monkeypatch.setattr("mingo.core.assistant.time.time", lambda: now + 29)
    assert core.island_view()["kind"] == "ask"
    monkeypatch.setattr("mingo.core.assistant.time.time", lambda: now + 32)
    assert core.island_view() == {"text": "", "kind": "idle", "busy": False}
    assert room.news()  # who was not there finds it in the menu


def test_yes_writes_it_down_like_one_asked_for(room):
    room.say("alle 17")
    room.calm()
    room.press(0)
    assert room.events() == [("Incontro", "17:00")] and not room.news()
    view = room.core.island_view()
    assert view["text"].startswith("Segnato in agenda, signore: Incontro, ") and view["buttons"] == ["Annulla"]
    assert "Te lo ricordo" in view["text"] and "*" not in view["text"]
    assert not room.aloud
    room.press(0)  # «Annulla»
    assert not room.events()


def test_no_from_the_menu_takes_it_from_the_island_and_it_is_not_asked_again(room):
    room.say("alle 17")
    room.calm()
    no = room.news()[0]["buttons"][1]
    assert room.core.act(no["action"], no["args"])["silent"] is True
    assert room.asks() is None and not room.news()
    room.say("ancora alle 17", "anzi alle 18")
    room.calm()
    assert room.asks() is None and not room.events()  # the same meeting, also at its new hour
    assert room.core.act("overheard_yes", no["args"])["text"] == "Questa domanda non c'è più."


def test_a_new_hour_changes_the_question(room):
    room.say("alle 17")
    room.calm()
    old = room.core.island_question["id"]
    room.say("anzi alle 18")
    room.calm()
    assert room.asks().endswith("alle 18:00?") and len(room.news()) == 1
    room.core.island_press(old, 0)  # the old question, pressed a moment late
    assert not room.events()
    room.press(0)
    assert room.events() == [("Incontro", "18:00")]


def test_a_new_hour_after_yes_moves_the_appointment(room):
    room.say("cena alle 20")
    room.calm()
    room.press(0)
    room.say("facciamo alle 21")
    room.calm()
    assert room.asks().startswith("Sposto in agenda: Cena da Ermenegilda, a ") and room.asks().endswith("alle 21:00?")
    room.press(0)
    assert room.events() == [("Cena da Ermenegilda", "21:00")]
    room.say("no dai alle 20")
    room.calm()
    room.press(0)
    assert room.events() == [("Cena da Ermenegilda", "20:00")]


def test_two_appointments_are_two_questions(room):
    room.say("alle 17")
    room.calm()
    room.say("il dopo dentista alle 10")
    room.calm()
    assert len(room.news()) == 2 and "Dentista" in room.asks()


def test_what_is_in_the_agenda_is_not_asked(room):
    ag = everyday._agenda(room.core)
    ag.add("Cena con Marco", DAY + timedelta(hours=20), DAY + timedelta(hours=22))
    room.say("allora alle 20")  # «ci vediamo alle otto»: that dinner
    room.calm()
    assert room.asks() is None and not room.news()
    room.say("scusa alle 21")  # and now it moves
    room.calm()
    assert room.asks().startswith("Sposto in agenda: Cena con Marco, a ")
    room.press(1)
    room.say("il dentista alle 20")  # something else at that hour: asked, and the island says there are two
    room.calm()
    room.press(0)
    assert "Alla stessa ora hai già: «Cena con Marco»" in room.core.island_view()["text"]


def test_a_connected_calendar_is_never_told_what_was_heard(room):
    """Before «Sì» it is asked for the same three months, whatever was said."""
    asked = []

    class Calendar:
        name = "Google Calendar"

        def list(self, start, end):
            asked.append(end - start)
            return []
    everyday._agenda(room.core).remote = Calendar()
    room.say("alle 17")
    room.calm()
    assert room.asks() and [round(a / timedelta(days=1)) for a in asked] == [90]


def test_called_off_takes_the_question_away(room):
    room.say("alle 17")
    room.calm()
    room.say("no")
    assert room.asks() is None and not room.news()
    room.say("dai va bene alle 17")  # and agreed again
    room.calm()
    assert room.asks()


def test_the_question_stays_when_the_talk_is_only_old(room):
    room.say("alle 17", at=1000.0)
    room.calm()
    room.say("che bel tempo", at=1000.0 + everyday.WINDOW + 1)
    assert room.asks() and room.news() and len(room.inside().phrases) == 1


def test_after_a_pause_the_same_talk_goes_on_an_old_one_is_forgotten(room):
    now = time.monotonic()
    room.say("alle 17", at=now - everyday.WINDOW + 20)
    everyday._forget(room.core, room.inside())
    assert len(room.inside().phrases) == 1
    room.inside().phrases[0] = (now - everyday.WINDOW - 1, "alle 17")
    everyday._forget(room.core, room.inside())
    assert not room.inside().phrases and room.inside().event is None


def test_a_question_whose_hour_has_come_goes_away(room):
    room.say("alle 17")
    room.calm()
    room.inside().asked[0]["event"]["start"] = datetime.now() - timedelta(minutes=1)
    room.core.act("dismiss_news", {"ts": 0})
    everyday.job_agenda(room.core)
    assert room.asks() is None and not room.news()


def test_the_ai_looks_once_and_only_if_it_is_there(room, monkeypatch):
    looks = []

    def agreed(llm, phrases, event):
        looks.append(event["start"].hour)
        if event["start"].hour == 19:
            raise EngineUnavailable("crashed")
        return None if event["start"].hour == 17 else event
    monkeypatch.setattr(overheard, "agreed", agreed)
    big = {"chooses": True}
    monkeypatch.setattr(room.core, "llm_if_ready", lambda: type("AI", (), {"status": lambda self: big})())
    room.say("il film alle 17")
    room.calm()
    room.say("davvero alle 17")
    room.calm()
    assert room.asks() is None and looks == [17]  # no agreement, and not looked at again
    room.say("dentista dopo alle 19")
    room.calm()
    assert room.asks() and looks == [17, 19]  # no AI now: the rules alone
    room.say("dentista dopo alle 18")
    room.calm()
    assert "18:00" in room.asks() and looks == [17, 19]  # only its hour changed
    big["chooses"] = False  # the small AI of the weak PCs is not asked
    room.say("cena alle 17")
    room.press(0)
    room.say("dopo cena alle 20")
    room.calm()
    assert "Ermenegilda" in room.asks() and looks == [17, 19]


def test_turned_off_it_forgets_everything(room):
    room.say("alle 17")
    room.calm()
    inside, ear = room.inside(), room.inside().ear
    room.core.set_setting("always_listen", False)
    assert ear.state == "stopped" and not inside.phrases and inside.event is None
    assert room.asks() is None and not room.news() and room.core.listening() == ""
    assert room.core.island_view()["text"].startswith("Non ascolto più")
    assert Assistant().settings.job("always_listen") is False  # and it stays off


def test_the_ear_waits_for_everyone_else_and_for_its_sign(room, monkeypatch):
    core, busy = room.core, room.inside().ear.busy
    assert not busy() and core.listening() == "on"
    for turn_on, turn_off in ((lambda: setattr(core.recorder, "active", True), lambda: setattr(core.recorder, "active", False)),
                              (lambda: setattr(core, "voice_state", "thinking"), lambda: setattr(core, "voice_state", "")),
                              (lambda: setattr(core.dictation, "active", True), lambda: setattr(core.dictation, "active", False))):
        turn_on()
        assert busy() and core.listening() == ""
        turn_off()
        assert not busy()
    with monkeypatch.context() as m:
        m.setattr(core, "live_status", lambda: {"title": "Storia"})
        assert busy()
    with monkeypatch.context() as m:
        m.setattr(core.speaker, "speaking", lambda: True)
        assert busy()
    core.sign_shown = lambda: False  # a film in full screen, the PC locked, no island: nobody could see that it listens
    assert busy() and core.listening() == "on"  # the sign is wanted: the island shows it, then the microphone opens
    room.inside().ear.lost = True
    assert core.listening() == "lost"


def test_without_its_recogniser_it_is_downloaded_and_then_it_starts(monkeypatch):
    monkeypatch.setattr(ambient, "Ambient", FakeEar)
    core, asked = Assistant(), []
    everyday.start(core)
    try:
        monkeypatch.setattr(core.ears, "start_download", lambda: asked.append(1))
        core.set_setting("always_listen", True)
        assert asked and core.island_view()["text"].startswith("Scarico la voce") and core.listening() == ""
        monkeypatch.setattr(core.ears, "ready", lambda: True)
        everyday.job_agenda(core)
        assert core.listening() == "on" and core.island_view()["text"].startswith("Ti ascolto")
        first = core.state["everyday"]["room"]
        everyday.job_agenda(core)
        everyday.start(core)
        assert core.state["everyday"]["room"] is first  # one ear only
    finally:
        everyday.stop(core)
        core.state["everyday"]["reminders"].stop()


def test_what_was_said_is_in_no_file_and_not_in_the_log(room, caplog, monkeypatch):
    """The heart of it: a whole round answered «No», with an error in the middle, then every file of Mingo is searched."""
    words = ("Ermenegilda", "ermenegilda", "Dentista", "dentista", "17:00", "Incontro")

    def found():
        files = [p for p in data_dir().rglob("*") if p.is_file()]
        return [(p.name, w) for p in files for w in words if w.encode() in p.read_bytes()]
    with caplog.at_level(logging.DEBUG):
        room.say("stasera sento ermenegilda", "cena alle 20")
        room.calm()
        room.core.news.add("mic", "un altro avviso")  # writes the news again, the question among them
        room.core.visual_view(), room.core.home()
        room.press(1)
        room.say("il dentista dopo alle 17")
        with monkeypatch.context() as m:
            m.setattr(room.core.news, "add", lambda *a, **k: (_ for _ in ()).throw(ValueError(a[1])))  # it quotes the words
            room.calm()
        room.inside().asked.clear()
        room.inside().event = None
        room.say("il dentista dopo alle 17")
        room.calm()
        room.core.act("overheard_no", room.news()[0]["buttons"][1]["args"])
        everyday.job_agenda(room.core)
        room.core.settings.save()
        assert found() == [] and "not asked" in caplog.text
        assert not any(w in caplog.text for w in words)
    room.say("cena dopo alle 21")
    room.calm()
    room.press(0)
    assert ("agenda.json", "Ermenegilda") in found()  # after «Sì» it is an appointment of the person's, saved as any other


def test_from_the_sound_to_the_question(monkeypatch, ears):
    """The whole way with the real rules: a microphone, a phrase, its words, «domani alle 5 ci vediamo», the question."""
    core = Assistant()
    mic = Mic(silence(1) + tone(2) + silence(1))
    monkeypatch.setattr(ambient, "microphone", mic)
    monkeypatch.setattr(core.ears, "ready", lambda: True)
    monkeypatch.setattr(core.ears, "transcribe", lambda wav, before: "Sì, domani alle 5 ci vediamo.")
    monkeypatch.setattr(everyday, "CALM", 0.05)
    monkeypatch.setattr(core, "llm_if_ready", lambda: None)
    core.settings.jobs["always_listen"] = True
    core.sign_shown = lambda: False
    everyday.start(core)
    try:
        time.sleep(0.05)
        assert not mic.opened  # nobody could see that it listens
        core.sign_shown = core.island_free = lambda: True
        assert until(lambda: core.island_question)
        view = core.island_view()
        assert view["text"] == "Segno in agenda: Incontro," and view["tail"] == "domani alle 17:00?"
    finally:
        everyday.stop(core)
        core.state["everyday"]["reminders"].stop()
    assert until(lambda: not mic.open) and core.island_question is None


# ---- its place in the island and in the menu ---------------------------------------------------------------

ASK = {"kind": "ask", "buttons": ["Sì", "No"], "listening": "on", "text": "Segno in agenda: Riunione con il commercialista,",
       "tail": "mercoledì 30 settembre 2027 alle 12:30?"}


def test_the_day_and_the_hour_are_never_cut():
    n = island_native
    box = n.layout(ASK)
    room_for = box["text"][2] - box["text"][0]
    assert n._text_width(ASK["tail"], 14) <= room_for  # the longest there is
    assert n._fit(ASK["text"], 14, room_for) == ASK["text"]
    assert n._fit("Segno in agenda: Riunione con il commercialista di papà,", 14, room_for).endswith("…")
    for name in ("ear", "ask0", "ask1"):
        left, top, right, bottom = box[name]
        assert n.hit(ASK, (left + right) / 2, (top + bottom) / 2) == name
    assert box["ask0"][2] - box["ask0"][0] >= 60 and box["ask0"][3] - box["ask0"][1] >= 36
    long = n._two_lines("Segnato in agenda: Incontro, domani alle 17:00. Alla stessa ora hai già: «Dentista», «Cena», «Cinema».", 14, 300)
    assert len(long) == 2 and long[0].startswith("Segnato in agenda: Incontro, domani") and long[1].endswith("…")


@pytest.mark.parametrize("scale", [1.0, 1.5])
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_question_and_the_ear_are_drawn(scale, theme):
    n = island_native
    look = {"appearance": {"theme": theme}}
    assert n.render(ASK | look, scale).size == tuple(round(side * scale) for side in n.layout(ASK)["size"])  # its height is of the font
    assert n.render(ASK | look | {"text": "Fatto.", "tail": "", "buttons": ["Annulla"]}, scale).size == (round(n.ASK_WIDE * scale), round(n.ASK_HEIGHT * scale))
    plain, listening = n.render({"text": ""} | look, scale), n.render({"text": "", "listening": "on"} | look, scale)
    assert listening.width - plain.width == round(n.EAR * scale)
    dot = n.dot(False, scale)
    assert dot.width <= 14 and dot.getpixel((dot.width // 2, dot.width // 2))[0] > 200 and dot.getpixel((0, 0))[3] == 0


@pytest.fixture
def widget(monkeypatch):
    """The native island without its window: what is on the screen is in widget.shown."""
    n = island_native

    class User32:
        def __getattr__(self, name): return lambda *a: 0
    monkeypatch.setattr(n, "user32", User32(), raising=False)
    w = n.NativeIsland.__new__(n.NativeIsland)
    w.state = {"text": "", "gaze": (2, 2)}
    w.hwnd, w.wanted, w.visible, w.allowed, w.clear = 1, True, False, True, True
    w.opened = w._target = w._wanted_at = w._hold = 0.0
    w._animating, w._press, w._drawn, w._anchor, w._ticks, w._scale = False, None, None, (500, 6), 0, 1.0
    w._dpi_scale = lambda: 1.0
    w._autohide, w._mouse_wants_it = (lambda: True), (lambda: False)
    w._blit = lambda img, x, y: setattr(w, "shown", (img.size, x, y))
    return w


def test_hidden_island_only_a_dot_while_it_listens(widget):
    widget._decide()
    assert not widget.visible
    widget.state["listening"] = "on"
    widget._decide()
    size, x, y = widget.shown
    assert widget.visible and widget.opened == 0 and size == (9, 9) and (x, y) == (496, 2)
    assert widget._what(4, 4) is None  # nothing to press on it
    widget.allowed = False  # the chat is open: the dot stays, above it
    widget._decide()
    assert widget.visible and widget.shown[0] == (9, 9)
    widget.clear = False  # a film in full screen, or the PC locked: nothing, and the ear closes with it
    widget._decide()
    assert not widget.visible
    widget.clear, widget.state["listening"] = True, ""
    widget._decide()
    assert not widget.visible
    widget.allowed = True
    widget.state.update(ASK)  # the question: the whole island comes by itself, then the dot again
    widget._decide()
    assert widget._target == 1


def test_a_click_meant_for_something_else_does_not_answer(widget, monkeypatch):
    now, pressed = [1000.0], []
    monkeypatch.setattr(island_native.time, "time", lambda: now[0])
    widget.on_op, widget.quitting = (lambda *op: pressed.append(op)), True
    widget._show_skin = lambda skin: None
    view = {**ASK, "id": "a1"}
    widget.view = lambda: view
    widget._look()
    widget.opened, widget.visible = 1.0, True
    left, top, right, bottom = island_native.layout(widget.state)["ask1"]
    x, y = round((left + right) / 2), round((top + bottom) / 2)

    def click():
        widget._down(x, y)
        widget._up(x, y)
    click()
    assert not until(lambda: pressed, 0.05)  # it came up under the mouse a moment ago
    now[0] += 1
    click()
    assert until(lambda: pressed) and pressed == [("press", {"id": "a1", "n": 1})]
    assert widget.state["buttons"] == []  # pressed once


def test_the_buttons_work_through_the_server(room):
    import json
    import urllib.request

    from mingo.desktop.server import MingoServer

    server = MingoServer(room.core)
    server.start()

    def call(path, body=None):
        request = urllib.request.Request(f"http://127.0.0.1:{server.port}{path}", json.dumps(body).encode() if body else None,
                                         {"X-Mingo-Token": server.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=5) as answer:
            return json.loads(answer.read())
    try:
        assert not room.core.sign_shown() and not room.core.island_free()  # no island: Mingo would not listen

        class Window:
            visible = True
        server.island = Window()
        assert room.core.sign_shown() and room.core.island_free()
        server.shell = Window()
        assert room.core.sign_shown() and not room.core.island_free()  # the chat is open over the island
        room.say("alle 17")
        room.calm()
        view = call("/api/island")
        assert view["buttons"] == ["Sì", "No"] and call("/api/home")["listening"] == "on"
        call("/api/island", {"op": "press", "id": view["id"], "n": 0})
        assert room.events() == [("Incontro", "17:00")]
        call("/api/island", {"op": "hush"})
        assert call("/api/home")["listening"] == "" and room.core.settings.job("always_listen") is False
    finally:
        server.stop()


def test_a_private_news_is_never_on_the_disk(tmp_path):
    from mingo.engines.background import News

    news = News(tmp_path / "news.json")
    ts = news.add("ear", "Segno in agenda: Cena da Ermenegilda?", private=True)
    news.add("mic", "un avviso")
    assert len(news.recent()) == 2 and "Ermenegilda" not in (tmp_path / "news.json").read_text(encoding="utf-8")
    assert [n["text"] for n in News(tmp_path / "news.json").recent()] == ["un avviso"]
    news.dismiss(ts)
    assert len(news.recent()) == 1


@pytest.mark.parametrize("said, on", [
    ("ascolta sempre", True), ("voglio che mi ascolti sempre", True), ("ascolta quello che diciamo", True), ("attiva l'ascolto continuo", True),
    ("tieni il microfono sempre acceso", True), ("smetti di ascoltarmi", False), ("non mi ascoltare più", False),
    ("smetti di ascoltare quello che diciamo", False), ("non voglio che mi ascolti", False), ("disattiva «ascolta sempre»", False),
    ("mi stai ascoltando?", None), ("ascolti tutto quello che diciamo?", None), ("hai il microfono acceso?", None), ("sei in ascolto?", None)])
def test_the_ear_in_words(said, on):
    found = router.route(said)
    assert found and found.name == "listen" and found.args.get("on") is on


@pytest.mark.parametrize("said", ["mia figlia ascolta sempre la radio", "ascolta la lezione", "vorrei ascoltare sempre la stessa canzone",
                                  "mio marito non mi ascolta mai", "smetti di trascrivere", "spegni il microfono", "non mi ascolti mai",
                                  "mi ascolti un attimo? devo trovare una foto"])
def test_listening_to_something_else_is_not_the_ear(said):
    found = router.route(said)
    assert found is None or found.name != "listen"


def test_the_ear_asked_about_never_guesses(room, monkeypatch):
    core = room.core
    assert core.handle("mi stai ascoltando?")["text"].startswith("**Sì, ti ascolto**")
    core.handle("smetti di ascoltarmi")
    assert core.settings.job("always_listen") is False and room.inside() is None
    off = core.handle("mi stai ascoltando?")
    assert off["text"].startswith("**No**") and core.settings.job("always_listen") is False, "asking turns nothing on"
    core.act("listen", off["blocks"][0]["buttons"][0]["args"])
    assert core.settings.job("always_listen") is True and room.inside()
    # a lesson being written down: it is that one that stops
    monkeypatch.setattr(core, "live_status", lambda: {"title": "Storia"})
    assert "trascrivendo" in core.handle("mi stai ascoltando?")["text"]
    core.handle("smetti di ascoltare")
    assert core.settings.job("always_listen") is True


def test_do_you_spy_on_me_says_the_truth(room):
    ask = room.core.handle
    said = ask("mi spii?")["text"]
    assert "ti ascolto sempre" in said and "chi è con te" in said and "Smetti" in said
    room.core.set_setting("always_listen", False)
    assert "solo quando me lo chiedi tu" in ask("mi spii?")["text"]


def test_agenda_keeps_what_the_ear_gives():
    """The real module gives what the agenda wants (the CONTRACT between the two)."""
    found = overheard.appointment(["Allora ci vediamo giovedì.", "Sì, alle dieci e mezza."], datetime(2026, 12, 21, 9, 0))
    assert found and {"title", "start", "end", "all_day", "remind", "heard"} <= set(found)
    assert agenda.stored({k: v for k, v in found.items() if k != "heard"})["start"] == "2026-12-24T10:30"
