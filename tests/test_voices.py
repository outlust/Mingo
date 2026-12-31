"""Is who talks to Mingo alone (mingo/audio/voices.py)? With prints made by hand, no model and no sound of the PC: whose voice
two real phrases have was measured apart."""
import time
from concurrent.futures import Future

import pytest

from mingo.audio import ambient, voice, voices
from mingo.core.assistant import Assistant
from mingo.engines.engine import Download
from mingo.packages import everyday
from test_ambient import FakeEar, Mic, ears, silence, tone, until  # noqa: F401

np = pytest.importorskip("numpy")

MARIA, PAOLO = np.array([1.0, 0.1, 0]), np.array([0.2, 1.0, 0])  # alike for a quarter


@pytest.fixture(autouse=True)
def quiet_pc(monkeypatch):
    monkeypatch.setattr(voices, "sound_in_use", lambda: False)
    monkeypatch.setattr(Download, "start", lambda self: pytest.fail("a download in a test"))


def said(v, it, to_mingo=False, at=None):
    done = Future()
    done.set_exception(it) if isinstance(it, Exception) else done.set_result(it)
    v.note(time.monotonic() if at is None else at, done, to_mingo)
    return v.alone()


def test_alone_is_only_the_voice_that_talks_to_mingo(monkeypatch):
    v = voices.Voices(lambda: True)
    assert v.alone() is None and said(v, MARIA) is None  # whose voice it is comes with «Hey Mingo»
    assert said(v, MARIA, to_mingo=True) is True and said(v, MARIA + 0.3) is True
    assert said(v, None) is None and said(v, MARIA) is True  # too short to tell, and then a longer one
    assert said(v, PAOLO) is False and said(v, MARIA) is False
    later = time.monotonic() + voices.THERE + 1
    monkeypatch.setattr(voices.time, "monotonic", lambda: later)
    assert v.alone() is None and said(v, MARIA) is True  # nobody else for three minutes
    assert len(v.phrases) == 1  # the older ones are gone


def test_who_talks_to_mingo_may_change(monkeypatch):
    v = voices.Voices(lambda: True)
    assert said(v, MARIA, to_mingo=True) is True and said(v, PAOLO, to_mingo=True) is False  # they are two
    later = time.monotonic() + voices.THERE + 1
    monkeypatch.setattr(voices.time, "monotonic", lambda: later)
    assert said(v, PAOLO) is True and said(v, MARIA) is False


@pytest.mark.parametrize("used,alone", [(True, False), (None, None), (False, True)])
def test_a_call_or_a_video_is_somebody(monkeypatch, used, alone):
    monkeypatch.setattr(voices, "sound_in_use", lambda: used)
    assert said(voices.Voices(lambda: True), MARIA, to_mingo=True) is alone


def test_who_does_not_want_it_downloads_and_works_out_nothing(monkeypatch):
    wanted, started = [], []
    monkeypatch.setattr(Download, "start", lambda self: started.append(self.url))
    v = voices.Voices(lambda: bool(wanted))
    sound = tone(2)
    assert v.listen(sound, 20) is None and not started and said(v, None, to_mingo=True) is None
    wanted.append(True)
    assert v.listen(sound, voices.ENOUGH - 1) is None and not started
    assert v.listen(sound, 20) is None and started == [voices.URL]  # while it comes nothing is known
    assert said(v, MARIA, to_mingo=True) is True
    wanted.clear()
    assert said(v, None) is None and v.known is None and not v.phrases  # turned off: forgotten


def test_a_model_that_does_not_work_is_not_tried_again():
    v = voices.Voices(lambda: True)
    said(v, MARIA, to_mingo=True)
    assert said(v, ValueError("damaged")) is None and v.listen(tone(2), 20) is None and said(v, MARIA, to_mingo=True) is None


def whose(sound: bytes):
    """A made-up network: Maria's voice is the loud one."""
    return MARIA if voice.level(sound) > 3000 else PAOLO


def test_the_ear_knows_it_before_it_tells_the_phrase(ears, monkeypatch):  # noqa: F811
    monkeypatch.setattr(voices.Voices, "listen", lambda self, sound, talked: whose(sound))
    monkeypatch.setattr(ambient, "WAITING", 9)
    monkeypatch.setattr(ambient.Ambient, "_watch", lambda self, phrase, done: None)  # here only whole phrases are read
    low, v = (np.frombuffer(tone(1.5), np.int16) // 8).astype(np.int16).tobytes(), voices.Voices(lambda: True)
    words, told = iter(["Ehi Mingo, che ore sono?", "Quanto è alto il Monte Bianco?", "Ciao Maria.", "Ciao Paolo."]), []
    ear = ears(Mic(silence(1) + tone(1.5) + silence(2) + tone(1.5) + silence(1) + low + silence(1) + tone(1.5) + silence(1)),
               lambda wav, before: next(words), on_phrase=lambda phrase, at: told.append((phrase, v.alone())),
               on_call=lambda phrase, final: told.append(phrase), voices=v)
    assert until(lambda: len(told) == 4)
    assert told == ["Che ore sono?", ("Quanto è alto il Monte Bianco?", True), ("Ciao Maria.", False), ("Ciao Paolo.", False)]
    assert ear.alone() is False
    ear.stop()
    assert until(lambda: ear.voices is None) and ear.alone() is None


def test_an_error_never_stops_the_ear(ears, monkeypatch):  # noqa: F811
    monkeypatch.setattr(voices.Voices, "listen", lambda self, sound, talked: 1 / 0)
    ear = ears(Mic(silence(1) + tone(1) + silence(1) + tone(2) + silence(1)), voices=voices.Voices(lambda: True))
    assert until(lambda: ear.heard == ["2", "3"]) and ear.alone() is None


def test_only_with_the_answers_to_what_is_said_aloud(monkeypatch):
    started = []
    monkeypatch.setattr(Download, "start", lambda self: started.append(self.url))
    monkeypatch.setattr(ambient, "Ambient", FakeEar)
    core = Assistant()
    monkeypatch.setattr(core.ears, "ready", lambda: True)
    core.set_setting("always_listen", True)
    try:
        ear = core.state["everyday"]["room"].ear
        assert not ear.voices.wanted() and voices.URL not in started
        core.set_setting("chime_in", True)
        assert ear.voices.wanted() and voices.URL in started  # now: not at the first phrase, whose voice would be lost
    finally:
        everyday.stop(core)
        core.state["everyday"]["reminders"].stop()
