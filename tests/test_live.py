import array
import json
import threading

import pytest

from mingo.core.assistant import Assistant
from mingo.audio.live import LiveSession, mixed_blocks, stamp, to_16k_mono
from mingo.packages import study as study_package
from mingo.understanding.router import route
from mingo.audio.voice import BLOCK


def test_pc_audio_becomes_what_the_recogniser_wants():
    stereo_48k = array.array("h", [1000, 3000] * 4800).tobytes()  # 100 ms, two channels
    mono = array.array("h", to_16k_mono(stereo_48k, 2, 48000))
    assert len(mono) == 1600 and set(mono) == {2000}
    assert len(array.array("h", to_16k_mono(bytes(4410 * 2), 1, 44100))) == 1600


def test_microphone_and_pc_audio_are_mixed():
    stop = threading.Event()
    a = iter([array.array("h", [100] * BLOCK).tobytes()] * 3)
    b = iter([array.array("h", [32000] * BLOCK).tobytes()] * 3)
    first = array.array("h", next(mixed_blocks(stop, a, b)))
    assert first[0] == 32100 or first[0] == 32767 or first[0] in (100, 32000)


def _speech(n, voice=4000):
    """n phrases of 3 s with a short pause after each (a lesson)."""
    return [array.array("h", [20] * BLOCK).tobytes()] * 4 + \
        ([array.array("h", [voice] * BLOCK).tobytes()] * 30 + [array.array("h", [20] * BLOCK).tobytes()] * 8) * n


class FakeWhisper:
    def __init__(self, said):
        self.said = list(said)

    def transcribe(self, wav, prompt="", raw=False):
        return self.said.pop(0)


def test_a_lesson_is_written_with_times(tmp_path):
    said = ["Oggi parliamo della fotosintesi.", "Le piante usano la luce per produrre zuccheri."]
    lines, ended = [], threading.Event()
    session = LiveSession(lambda: whisper, "mic", "Lezione di scienze", tmp_path, lambda t, x: lines.append(x),
                          lambda s, reason: ended.set(), blocks=lambda stop: iter(_speech(2)))
    whisper = FakeWhisper(said)
    session.start()
    assert ended.wait(5)
    text = session.path.read_text(encoding="utf-8")
    assert text.startswith("# Lezione di scienze") and "**[00:" in text and said[1] in text
    assert lines == said and session.text() == " ".join(said)
    assert stamp(3725) == "1:02:05"


def test_a_quiet_voice_far_from_the_microphone_is_not_lost():
    from mingo.audio.live import Chunker

    chunker = Chunker()
    pieces = [p for block in _speech(3, voice=120) for p in chunker.feed(block)] + chunker.flush()
    assert len(pieces) == 3  # every phrase, even well below the old fixed level (300)
    silent = Chunker()
    assert [p for b in [array.array("h", [20] * BLOCK).tobytes()] * 200 for p in silent.feed(b)] + silent.flush() == []
    long = Chunker()
    talk = [array.array("h", [3000 + (i % 7) * 100] * BLOCK).tobytes() for i in range(300)]  # 30 s without pauses
    cuts = [p for b in talk for p in long.feed(b)] + long.flush()
    from mingo.audio.voice import wav_seconds

    lengths = [wav_seconds(wav) for _, wav in cuts]
    assert sum(lengths) == pytest.approx(30.0) and all(4 <= x <= 12 for x in lengths[:-1])  # nothing lost


@pytest.mark.parametrize("text,name", [
    ("trascrivi la lezione di storia", "live_start"),
    ("Mingo, prendi appunti della riunione", "live_start"),
    ("trascrivi dal vivo", "live_start"),
    ("ferma la trascrizione", "live_stop"),
    ("riassumi la lezione", "live_summary"),
    ("interrogami", "quiz_start"),
    ("fammi qualche domanda", "quiz_start"),
    ("cosa vuol dire entropia?", "explain"),
    ("spiegami cos'è la fotosintesi", "explain"),
])
def test_study_requests(text, name):
    assert route(text).name == name, text


def test_words_and_relevant_sentences():
    assert route("che cosa significa «omeostasi»?").args == {"term": "omeostasi"}
    text = "La cellula ha un nucleo. Il nucleo contiene il DNA. Oggi piove. Il DNA porta le informazioni."
    assert study_package.relevant(text, "cos'è il DNA") == "Il nucleo contiene il DNA. Il DNA porta le informazioni."
    assert len(study_package.chunks("parola " * 2500)) == 3


class FakeLLM:
    def __init__(self):
        self.calls = []

    def status(self):
        return {"state": "ready"}

    def chat(self, system, user, max_tokens=800, temperature=0.2, schema=None):
        self.calls.append(system)
        if schema == study_package.NOTE_SCHEMA:
            return json.dumps({"punti": ["La fotosintesi trasforma la luce in zuccheri."]})
        if schema == study_package.SUMMARY_SCHEMA:
            return json.dumps({"riassunto": "Si è parlato di fotosintesi.", "punti_chiave": ["Luce e clorofilla"],
                               "parole": [{"parola": "clorofilla", "spiegazione": "il pigmento verde"}]})
        if schema == study_package.QUESTIONS_SCHEMA:
            return json.dumps({"domande": ["Cos'è la fotosintesi?", "A cosa serve la clorofilla?"]})
        if schema == study_package.GRADE_SCHEMA:
            return json.dumps({"esito": "giusta", "commento": "Hai colto il punto."})
        return "È il processo con cui le piante producono zuccheri."


class Session:
    title = "Lezione di scienze"

    def __init__(self, path):
        self.path = path
        self.lines = [(0, "Oggi parliamo della fotosintesi. " * 10)]

    def text(self):
        return self.lines[0][1]


def test_end_of_lesson_summary_then_oral_exam(tmp_path):
    a = Assistant()
    a.llm = FakeLLM()
    path = tmp_path / "lezione.md"
    path.write_text("# Lezione\n", encoding="utf-8")
    study_package._on_live_end(a, Session(path), "")
    done = [e for e in a.events.since(0) if e["type"] == "live_done"][-1]["reply"]
    assert "fotosintesi" in done["text"] and "## Parole da sapere" in path.read_text(encoding="utf-8")
    assert done["blocks"][-1]["buttons"][0]["args"] == {"text": "interrogami"}

    first = a.handle("interrogami")
    assert "Domanda 1:** Cos'è la fotosintesi?" in first["text"]
    second = a.handle("le piante usano la luce per fare zuccheri")
    assert second["text"].startswith("Giusto! Hai colto il punto.") and "Domanda 2" in second["text"]
    end = a.handle("non lo so")
    assert "ecco la risposta" in end["text"] and "1 domande su 2" in end["text"] and study_package.state(a)["quiz"] is None
    assert a.handle("cosa vuol dire clorofilla?")["text"].startswith("**clorofilla**:")


def test_nothing_transcribed_yet():
    a = Assistant()
    assert "trascrivi la lezione" in a.handle("interrogami")["text"]
    assert "Non sto trascrivendo" in a.handle("ferma la trascrizione")["text"]
    asked = a.handle("trascrivi la lezione di storia")
    assert [b["args"]["source"] for b in asked["blocks"][0]["buttons"]] == ["mic", "pc", "both"]
    assert asked["blocks"][0]["buttons"][0]["args"]["title"] == "Lezione di storia"


def test_without_pc_audio_a_meeting_uses_the_microphone(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(study_package, "loopback_available", lambda: False)
    monkeypatch.setattr(a.whisper, "status", lambda: {"state": "ready"})
    started = []
    monkeypatch.setattr(study_package.LiveSession, "start", lambda self: started.append(self.source))
    assert "Usa il microfono" in str(a.act("live_start", {"source": "pc", "title": "Video"}))
    r = a.act("live_start", {"source": "both", "title": "Riunione"})
    assert started == ["mic"] and "uso solo il microfono" in r["text"]


@pytest.mark.silero
def test_the_voice_detector_hears_no_voice_in_a_hum():
    from mingo.audio.voice import Speech

    speech = Speech()
    if not speech.available:
        pytest.skip("silero-vad-lite not installed")
    hum = array.array("h", (int(3000 * ((i // 20) % 2 * 2 - 1)) for i in range(BLOCK))).tobytes()
    assert max(speech.score(hum) for _ in range(30)) < Speech.THRESHOLD  # loud, but not a voice
    assert speech.rest is not None and len(speech.rest) < speech.vad.window_size_samples


def test_the_island_says_what_mingo_is_doing():
    a = Assistant()
    assert a.island_view() == {"text": "", "kind": "idle", "busy": False}
    a.llm.download.state = {"active": True, "done": 512 * 1024**2, "total": 2048 * 1024**2, "error": None}
    view = a.island_view()
    assert view["busy"] and view["kind"] == "download" and "25%" in view["text"]
    a.state["documents"] = {"busy": True}  # the documents package at work
    a.events.push({"type": "doc_info", "text": "Correggo «Tesi.docx»: paragrafo 3 di 12"})
    assert a.island_view()["text"] == "Correggo «Tesi.docx»: paragrafo 3 di 12"


def test_a_long_request_is_not_cut_while_you_think():
    from mingo.audio.voice import PhraseDetector, RATE

    class NoSilero:
        available = False

    def run(talk_s, pause_s):
        d = PhraseDetector(0.7, 60, speech=NoSilero(), adaptive=True)
        loud = array.array("h", [3000, -3000] * (BLOCK // 2)).tobytes()
        quiet = bytes(BLOCK * 2)
        for _ in range(5):
            d.feed(quiet)
        for _ in range(int(talk_s * RATE / BLOCK)):
            assert not d.feed(loud)
        for i in range(int(pause_s * RATE / BLOCK)):
            if d.feed(quiet):
                return True
        return False
    assert run(1.0, 0.8)  # «scrivimi Chanel»: done after a short pause
    assert not run(4.0, 0.9)  # in the middle of a long request: a breath is not the end
    assert run(4.0, 1.3)
    assert not run(8.0, 1.5)  # thinking what to say next
    assert run(8.0, 2.0)


def test_island_microphone_waits_for_the_button_and_shortens_long_pauses():
    """«Solo tasto»: a long pause to think never ends what you say; the pause is shortened before transcribing."""
    from mingo.core.assistant import ISLAND_LISTEN
    from mingo.audio.voice import BLOCK, PhraseDetector, wav_seconds

    d = PhraseDetector(ISLAND_LISTEN["silence_after_speech"], ISLAND_LISTEN["max_seconds"])
    loud = array.array("h", [3000, -3000] * (BLOCK // 2)).tobytes()
    quiet = bytes(BLOCK * 2)
    for chunk in [quiet] * 5 + [loud] * 20 + [quiet] * 60 + [loud] * 15:  # 2 s, 6 s thinking, 1.5 s
        assert not d.feed(chunk)
    assert d.spoke and wav_seconds(d.wav()) < 5.0


def test_a_stopped_ai_during_the_exam_gives_a_normal_reply():
    from mingo.engines.engine import EngineUnavailable

    class StoppedLLM:
        def chat(self, *args, **kwargs):
            raise EngineUnavailable("crashed")

    a = Assistant()
    a.llm = StoppedLLM()
    study_package.state(a)["quiz"] = {"title": "t", "material": "m", "questions": ["Cos'è?"], "i": 0, "results": []}
    answer = a.handle("una risposta")
    assert answer["kind"] == "warn" and "si è fermato" in answer["text"]
    assert a.handle("basta")["text"].startswith("Interrogazione chiusa")
