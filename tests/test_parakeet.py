"""The microphone's recogniser, Parakeet through onnx-asr (the user, 2026-12-16: «una cosa moooolto simile ma in
locale»): what it is given, when it loads, and how the microphone chooses it over Whisper."""
import sys
import threading
import types

import pytest

from mingo.audio import voice
from mingo.audio.voice import Parakeet, to_wav
from mingo.core.assistant import ISLAND_LISTEN, Assistant


def _on_disk(ears: Parakeet) -> None:
    for d in ears.downloads:
        d.dest.parent.mkdir(parents=True, exist_ok=True)
        d.dest.write_bytes(b"x")


class _Options:  # onnxruntime.SessionOptions (not installed where the tests run on GitHub)
    intra_op_num_threads = 0

    def __init__(self):
        self.entries = {}

    def add_session_config_entry(self, key, value):
        self.entries[key] = value


def _runtime(monkeypatch, load_model) -> None:
    monkeypatch.setitem(sys.modules, "onnx_asr", types.SimpleNamespace(load_model=load_model))
    monkeypatch.setitem(sys.modules, "onnxruntime", types.SimpleNamespace(SessionOptions=_Options))


def test_it_reads_the_microphone_sound_and_loads_once(monkeypatch):
    np = pytest.importorskip("numpy")
    loads, heard = [], []

    class Model:
        def recognize(self, samples, sample_rate):
            heard.append((samples.dtype, round(float(samples.max()), 3), len(samples), sample_rate))
            return " Trova la cartella  scuola. "

    def load_model(name, path, quantization, sess_options):
        loads.append((name, path, quantization, sess_options.intra_op_num_threads))
        assert sess_options.entries == {"session.force_spinning_stop": "1"}  # or each phrase burns 4 s of CPU for nothing
        return Model()

    _runtime(monkeypatch, load_model)
    ears = Parakeet()
    _on_disk(ears)
    wav = to_wav(np.full(16000, 16384, dtype=np.int16).tobytes())  # 1 s at half volume, as the Recorder makes it
    assert ears.transcribe(wav) == "Trova la cartella scuola."
    assert ears.transcribe(wav) and len(loads) == 1
    assert loads[0] == ("nemo-parakeet-tdt-0.6b-v3", ears.folder, "int8", 3)  # the tests' PC: 4 cores, one stays free
    assert heard[0] == (np.float32, 0.5, 16000, 16000)
    assert ears.status()["state"] == "running"


@pytest.mark.parametrize("tokens,times,words", [
    ([" E", "hi", " M", "ingo", "?", " Se", "gna", " le", " ", "6", "."], [0, .1, .2, .3, .6, .8, 1.0, 1.1, 1.2, 1.3, 1.4], "Segna le 6."),
    ([" Se", "gna", " le", " ", "6", "."], [.8, 1.0, 1.1, 1.2, 1.3, 1.4], "Segna le 6."),  # it left out the ones before by itself
    ([" E", "hi", " M", "ingo", "?"], [0, .1, .2, .3, .8], ""),  # nothing was said after
])
def test_the_sound_put_before_is_heard_and_its_words_are_left_out(monkeypatch, tokens, times, words):
    np = pytest.importorskip("numpy")
    heard = []

    class Model:
        def with_timestamps(self):
            return self

        def recognize(self, samples, sample_rate):
            heard.append(samples[[0, 15999, 16000]].tolist())
            return types.SimpleNamespace(tokens=tokens, timestamps=times)

    _runtime(monkeypatch, lambda *_a, **_k: Model())
    ears = Parakeet()
    _on_disk(ears)
    assert ears.transcribe(to_wav(np.zeros(8000, np.int16).tobytes()), np.full(16000, 16384, np.int16).tobytes()) == words
    assert heard == [[0.5, 0.5, 0.0]]


def test_it_warms_up_once_while_you_start_talking(monkeypatch):
    pytest.importorskip("numpy")
    runs = []

    class Model:
        def recognize(self, samples, sample_rate):
            runs.append(len(samples))
            return ""
    _runtime(monkeypatch, lambda *a, **k: Model())
    ears = Parakeet()
    _on_disk(ears)
    ears.warm()
    ears.warm()
    assert runs == [16000]  # a second of silence, once: its first run is the slow one


def test_on_the_pc_it_loads_when_mingo_starts(monkeypatch):
    a = Assistant()
    warmed = threading.Event()
    monkeypatch.setattr(a.ears, "warm", warmed.set)
    monkeypatch.setattr(a.ears, "start_download", lambda: pytest.fail("already on the PC"))
    _on_disk(a.ears)
    a.start_ears()
    assert warmed.wait(2)  # ready before the first press: the words show up live from the first second


def test_a_missing_library_or_a_damaged_model_says_the_voice_does_not_work(monkeypatch):
    ears = Parakeet()
    _on_disk(ears)
    monkeypatch.setitem(sys.modules, "onnx_asr", None)  # not installed
    with pytest.raises(voice.EngineUnavailable, match="no_engine"):
        ears.warm()

    def damaged(*a, **k):
        raise RuntimeError("protobuf parsing failed")
    _runtime(monkeypatch, damaged)
    with pytest.raises(voice.EngineUnavailable, match="crashed"):
        ears.warm()


def test_the_download_bar_counts_all_its_files():
    ears = Parakeet()
    assert ears.status()["state"] == "missing"
    ears.downloads[0].state.update(active=True, done=10, total=100)
    ears.downloads[1].state.update(done=50, total=50)
    s = ears.status()
    assert s["state"] == "download" and (s["download"]["done"], s["download"]["total"]) == (60, 150)
    _on_disk(ears)
    assert ears.status()["state"] == "ready"


def _quiet(monkeypatch, a: Assistant) -> None:
    monkeypatch.setattr(a, "warm_ai", lambda: None)
    monkeypatch.setattr(a.ears, "warm", lambda: None)


def test_the_microphone_uses_parakeet_and_ends_when_you_stop_talking(monkeypatch):
    a = Assistant()
    _on_disk(a.ears)
    _quiet(monkeypatch, a)
    calls = []
    monkeypatch.setattr(a.recorder, "record", lambda **kw: calls.append(kw) or b"wav")
    monkeypatch.setattr(a.ears, "transcribe", lambda wav: "Trova la cartella scuola.")
    monkeypatch.setattr(a.whisper, "transcribe", lambda *x, **k: pytest.fail("Whisper is not the microphone's"))
    assert a.listen() == {"text": "Trova la cartella scuola"}
    assert calls[-1] == {"max_seconds": 120}
    a.set_setting("voice_stop_at_pause", False)
    a.listen()
    assert calls[-1] == ISLAND_LISTEN  # until the microphone is pressed again
    a.listen(quick=True)
    assert calls[-1] == ISLAND_LISTEN
    a.set_setting("voice_stop_at_pause", True)
    a.listen(quick=True)
    assert calls[-1] == {"max_seconds": 120}  # the island's too: you talk to Mingo without touching anything else


def test_a_short_answer_is_read_together_with_the_question(monkeypatch):
    """«Alle sei» said alone came out in Russian: too little sound to tell the language."""
    a = Assistant()
    _on_disk(a.ears)
    _quiet(monkeypatch, a)
    question = b"\1\0" * 2 * voice.RATE  # 2 seconds
    monkeypatch.setattr(a.speaker, "just_said", lambda: question)
    said = {"seconds": 1, "alone": "Але сей.", "after": "Alle sei.", "example": ""}
    monkeypatch.setattr(a.recorder, "record", lambda **kw: voice.to_wav(bytes(2 * voice.RATE * said["seconds"])))
    monkeypatch.setattr(a.ears, "transcribe", lambda wav, before=b"": said["after" if before == question else "example" if before else "alone"])
    assert a.listen(quick=True, wait=7) == {"text": "Alle sei"}
    assert a.listen(quick=True) == {"text": "Але сей"}  # Mingo has asked nothing, and after the Italian example nothing is heard
    said["example"] = "Alle sei."
    assert a.listen(quick=True) == {"text": "Alle sei"}
    said.update(alone="Alle sei al bar.")
    assert a.listen(quick=True) == {"text": "Alle sei al bar"}  # more than two words are better alone
    said.update(alone="Ehi Ringo, che ore sono?")
    assert a.listen(quick=True) == {"text": "Ehi Mingo, che ore sono?"}
    said.update(alone="Але сей.", example="")
    said["after"] = ""
    shown = []

    def live_words(heard, understand, warm):
        shown.append(understand(voice.to_wav(bytes(voice.RATE)), live=True))
    monkeypatch.setattr(a, "_live_words", live_words)
    assert a.listen(quick=True, wait=7) == {"text": "Але сей"}  # nothing after the question: as it is alone
    for thread in threading.enumerate():
        if thread.name == "live-words":
            thread.join(5)
    assert shown == [""]  # … but not while it is still being said
    said.update(seconds=4, alone="Giovedì alle undici, anzi venerdì.")
    assert a.listen(quick=True, wait=7) == {"text": "Giovedì alle undici, anzi venerdì"}  # long enough alone


def test_a_finished_question_ends_sooner(monkeypatch):
    """«Che ore sono?»: 0.8 s of silence. Who stops in the middle of a request is thinking: 1.6 s."""
    a = Assistant()
    phrase = a.recorder.detector = voice.PhraseDetector(1.6, 120)
    phrase.last = 5
    monkeypatch.setattr(a.recorder, "so_far", lambda seconds: b"wav")

    def reading(words, goes_on=False):
        heard = threading.Event()

        def understand(wav, live=False):
            heard.set() if understand.calls else None
            understand.calls += 1
            phrase.last += goes_on
            return words
        understand.calls = 0
        monkeypatch.setattr(heard, "wait", lambda seconds: heard.is_set())
        a._live_words(heard, understand)
        return phrase.silence_blocks
    assert reading("Che ore sono?") == 8
    assert reading("Ricordami di") == 16
    assert reading("Che tempo fa?", goes_on=True) == 16  # more was said while it was being read
    a.settings.voice_stop_at_pause, phrase.silence_blocks = False, 600
    assert reading("Che ore sono?") == 600  # until the microphone is pressed again


def test_while_parakeet_downloads_whisper_understands(monkeypatch):
    a = Assistant()
    _quiet(monkeypatch, a)
    started = []
    monkeypatch.setattr(a.ears, "start_download", lambda: started.append(True))
    monkeypatch.setattr(a.whisper, "status", lambda: {"state": "ready"})
    monkeypatch.setattr(a.whisper, "transcribe", lambda wav, **k: "apri i download")
    monkeypatch.setattr(a.recorder, "record", lambda **kw: b"wav")
    monkeypatch.setattr(a, "start_voice_upgrade", lambda: None)
    monkeypatch.setattr(a, "_check_voice_speed", lambda: None)
    assert a.listen() == {"text": "apri i download"} and started == [True]


def test_who_already_talks_to_mingo_gets_parakeet_in_the_background(monkeypatch):
    a = Assistant()
    started = []
    monkeypatch.setattr(a.ears, "start_download", lambda: started.append(True))
    a.start_ears()
    assert not started  # nobody used the voice here: it comes at the first press of the microphone
    monkeypatch.setattr(a.whisper, "usable_model", lambda: a.whisper.model_path)
    a.start_ears()
    assert started == [True]


def test_parakeet_loads_while_you_start_talking_and_reads_the_whole_phrase(monkeypatch):
    a = Assistant()
    heard, order, windows = threading.Event(), [], []
    monkeypatch.setattr(a.recorder, "so_far", lambda seconds=10.0: windows.append(seconds) or to_wav(b"\0\0" * 16000))

    def understand(wav, live=False):
        order.append("guess")
        heard.set()
        return "ciao"
    a._live_words(heard, understand, warm=lambda: order.append("warm"))
    assert order == ["warm", "guess"] and windows == [30]


def test_the_ai_is_told_a_spoken_request_may_have_misheard_words(monkeypatch):
    from mingo.understanding import catalog

    a = Assistant()
    seen, systems = [], []
    monkeypatch.setattr(a, "_answer", lambda text: seen.append(a.from_voice) or {"text": "ok"})
    a.handle("apri i download", voice=True)
    a.handle("apri i download")
    assert seen == [True, False] and a.from_voice is False
    monkeypatch.setattr(a.llm, "status", lambda: {"state": "running"})
    monkeypatch.setattr(a.llm, "chat", lambda system, *x, **k: systems.append(system) or '{"intent": "chat", "arg": ""}')
    a.from_voice = True
    a._llm_route("apri la cartella cuola")
    a.from_voice = False
    a._llm_route("apri la cartella cuola")
    assert systems[0].endswith(catalog.VOICE) and not systems[1].endswith(catalog.VOICE)


@pytest.mark.parametrize("written, said", [
    ("Ci vediamo domani alle 6-10 al bar.", "Ci vediamo domani alle 6 meno 10 al bar."), ("Facciamo alle 2-1 quarto.", "Facciamo alle 2 meno un quarto."),
    ("Domani alle 4.5 da me.", "Domani alle 4 e 5 da me."), ("Giovedì alle 12.3 quarti.", "Giovedì alle 12 e tre quarti."),
    ("A luna siamo lì, o alluna e mezza.", "All'una siamo lì, o all'una e mezza."), ("Alle due, è un quarto dal medico.", "Alle due e un quarto dal medico."),
    ("Domani alle 18, le 30 al bar.", "Domani alle 18 e 30 al bar."), ("Allora facciamo alleotto da me.", "Allora facciamo alle otto da me."),
    ("Giovedì, alle 16, 30 ho il dentista.", "Giovedì, alle 16 e 30 ho il dentista."), ("Alle 22 ore 45 da me.", "Alle 22 e 45 da me."),
    ("Alle 3 meno, 5, ho il dentista.", "Alle 3 meno 5, ho il dentista."), ("Alle 10, meno un parto da me.", "Alle 10 meno un quarto da me."),
    ("Facciamo alle dieci le dieci.", "Facciamo alle dieci e dieci."), ("Domani alle 7, 30 in palestra.", "Domani alle 7 e 30 in palestra."), ("Ci vediamo domani nelle 7.20.", "Ci vediamo domani alle 7.20."),
    # these are what they say
    *[(t, t) for t in ("Il corso è dalle 6-10 persone in su.", "Alle 18.30 in punto.", "Alle 2.20 dal dentista.", "Andiamo a luna park alle nove.",
                       "Alle due è un quarto d'ora che aspetto.", "Siamo in 6-10.", "Vengo alle dieci o alle undici.",
                       "Verso le quattro le cinque.", "Alle quattro le cinque, dipende.", "Alle 5, 20 euro.",
                       "Alle 8, 20 a testa.", "Alle 8, 30 in tutto.", "Partiamo alle 5 e le 10 siamo lì.", "Alle dieci meno un minuto.")]])
def test_the_hours_as_they_were_said(written, said):
    from mingo.audio.voice import hours_as_said

    assert hours_as_said(written) == said
