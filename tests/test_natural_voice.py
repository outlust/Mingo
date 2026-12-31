import io
import math
import os
import sys
import threading
import time
import wave
from collections import defaultdict
from types import SimpleNamespace

import pytest

from mingo.audio import speech


@pytest.fixture
def voice_pc(tmp_path, monkeypatch):
    monkeypatch.setattr(speech, "IS_WINDOWS", True)
    monkeypatch.setattr(speech.NaturalVoice, "binary", lambda self: tmp_path / "espeak-ng.exe")
    return speech.data_dir()


# ---- the voice's files ---------------------------------------------------------------------------

@pytest.mark.parametrize("speaks", ["speak_replies", "always_listen"])
def test_who_hears_mingo_gets_its_voice_by_itself(voice_pc, monkeypatch, speaks):
    from mingo.core.assistant import Assistant

    old = voice_pc / "models" / "piper" / "6099e03d8b3e57a6ab0ba10c7e38c4d79c6e3549"
    old.mkdir(parents=True)
    (old / "it_IT-paola-medium.onnx").write_bytes(b"the woman's voice")
    started = []
    monkeypatch.setattr(speech.Download, "start",  # listening always downloads the recogniser too
                        lambda download: started.append(download) if "Klein" in download.url else None)
    core = Assistant()
    core.set_appearance({"voice": "Leo"})  # the new ones download their own files too
    core.start_natural_voice()
    assert not started, "who does not have the answers read aloud downloads nothing"
    assert not old.parent.exists(), "a voice that Mingo no longer uses does not stay on the disk"
    core.set_setting(speaks, True)
    assert [d.dest.name for d in started] == ["encoder.onnx", "decoder.onnx", "model.json"]
    assert all(speech.KLEIN_REVISION in d.url and len(d.sha256) == 64 for d in started)
    assert "finché non arriva leggo con un'altra" in core.news.recent()[0]["text"]
    for d in started:
        d.dest.parent.mkdir(parents=True, exist_ok=True)
        d.dest.write_bytes(b"downloaded")
    core.start_natural_voice()
    assert len(started) == 3, "already here: not again"


def test_the_voice_waits_for_all_its_files(voice_pc):
    voice = speech.NaturalVoice()
    for d in voice.downloads:
        assert not voice.ready()
        d.dest.parent.mkdir(parents=True, exist_ok=True)
        d.dest.write_bytes(b"downloaded")
    assert voice.ready()


@pytest.mark.parametrize("missing", ["Windows", "espeak-ng"])
def test_a_pc_that_cannot_use_the_voice_does_not_download_it(voice_pc, monkeypatch, missing):
    if missing == "Windows":
        monkeypatch.setattr(speech, "IS_WINDOWS", False)
    else:
        monkeypatch.setattr(speech.NaturalVoice, "binary", lambda self: None)
    monkeypatch.setattr(speech.Download, "start", lambda self: pytest.fail("nothing to download here"))
    assert not speech.NaturalVoice().start_download()


# ---- which voice ---------------------------------------------------------------------------------

def test_the_voice_chosen_is_the_one_that_speaks_also_tomorrow(voice_pc, monkeypatch):
    from mingo.core.assistant import Assistant

    core = Assistant()
    assert core.speaker.voice == "Vittorio", "the one the user chose, if nobody chooses"
    assert [v["name"] for v in core.settings_view()["voices"]] == list(speech.VOICES)
    monkeypatch.setattr(speech.Download, "start", lambda d: None)
    core.set_appearance({**core.settings.appearance, "voice": "Fabio"})
    assert core.speaker.voice == "Fabio" and Assistant().speaker.voice == "Fabio"
    with pytest.raises(ValueError):
        core.set_appearance({"voice": "Paola"})
    assert core.speaker.voice == "Fabio"


def test_no_choice_where_the_voice_is_the_one_of_the_system(voice_pc, monkeypatch):
    from mingo.core.assistant import Assistant

    monkeypatch.setattr(speech.NaturalVoice, "binary", lambda self: None)
    core = Assistant()
    assert core.settings_view()["voices"] == []
    assert "qui non funziona" in core.handle("cambia voce")["text"]


def test_listen_says_a_line_also_with_the_answers_silent(voice_pc, monkeypatch):
    from mingo.core.assistant import Assistant

    said, started = [], []
    monkeypatch.setattr(speech.Speaker, "say", lambda self, text: said.append((self.voice, text)))
    monkeypatch.setattr(speech.Download, "start", lambda download: started.append(download))
    core = Assistant()
    assert "riprova" in core.act("hear_voice", {})["text"] and len(started) == 3 + len(speech.SUPERTONIC["files"]) and not said, "never the voice of Windows"
    monkeypatch.setattr(speech.NaturalVoice, "ready", lambda self, voice="Leo": True)
    assert not core.settings.speak_replies
    core.act("hear_voice", {})
    assert said == [("Vittorio", "Buongiorno, signore! Questa è la voce di Vittorio. Come posso aiutarti oggi?")]


@pytest.mark.parametrize("words, name", [
    ("Usa la voce di Fabio", "Fabio"), ("Mingo, vorrei una voce più allegra", "Leo"), ("mettimi la voce calda", "Sandro"),
    ("cambia voce", None), ("che voci hai?", None), ("non mi piace la voce di Fabio", None), ("hai una voce noiosa, cambiala", None)])
def test_the_voice_changes_with_words(voice_pc, words, name):
    from mingo.core.assistant import Assistant

    core = Assistant()
    core.set_appearance({"voice": "Marco"})
    answer = core.handle(words)
    if name:
        assert core.speaker.voice == name and name in answer["text"]
        assert answer["blocks"][0]["buttons"][0]["action"] == "hear_voice"
    else:
        assert core.speaker.voice == "Marco" and answer["text"].endswith("Quale vuoi?")
        assert [row["title"] for row in answer["blocks"][0]["items"]] == [n for n in speech.VOICES if n != "Marco"]


@pytest.mark.parametrize("words, name", [("Fabio", "Fabio"), ("la seconda", "Enea"), ("quella più allegra", "Leo"),
                                         ("usa Sandro", "Sandro"), ("la voce cordiale", "Dario")])
def test_which_voice_do_you_want(voice_pc, words, name):
    from mingo.core.assistant import Assistant

    core = Assistant()
    core.set_appearance({"voice": "Marco"})
    core.handle("cambia voce")
    core.handle(words)
    assert core.speaker.voice == name


def test_the_voice_is_not_asked_to_the_ai_that_does_not_know_it(voice_pc, monkeypatch):
    from mingo.core.assistant import Assistant

    core = Assistant()
    asked = []
    monkeypatch.setattr(core, "llm_if_ready", lambda: True)
    monkeypatch.setattr(core.llm, "status", lambda: {"state": "ready", "chooses": True})
    monkeypatch.setattr(core.llm, "chat", lambda *a, **k: asked.append(a) or "")
    core.conversation.add("che ore sono", {"text": "Sono le 15:00."}, "time")
    for words in ("questa voce non mi piace", "metti un'altra voce", "parlami con la voce cordiale, per favore"):
        core.handle(words)  # «questa», «altra», «parlami»: words that lean on the conversation, elsewhere
    assert core.speaker.voice == "Dario" and not asked


@pytest.mark.parametrize("words", [
    "la mia voce non si sente", "usa la voce per scrivere", "cambia la voce totale nella tabella", "abbassa la voce",
    "cerca la voce Garibaldi su Wikipedia", "cambia la voce del navigatore", "chiama Marco", "senti la voce di Marco Mengoni"])
def test_other_voices_are_not_mingo_s(words):
    from mingo.understanding.router import route

    intent = route(words)
    assert not intent or intent.name != "use_voice"


@pytest.mark.parametrize("words,on", [
    ("leggimi le risposte ad alta voce", True), ("rispondimi a voce", True), ("riattiva la voce", True), ("parla quando rispondi", True),
    ("smetti di leggere le risposte", False), ("non leggermi più le risposte", False), ("non parlare più", False),
    ("rispondi solo per iscritto", False), ("spegni la tua voce", False),
    ("leggimi il file della spesa", None), ("parla più piano", None), ("non parlare di lavoro", None), ("rispondi a Marco", None),
    ("smetti di parlare al telefono", None), ("leggi le risposte del quiz", None), ("abbassa la voce", None),
])
def test_the_answers_read_aloud_or_not_by_word(words, on):
    from mingo.core.assistant import Assistant
    from mingo.understanding.router import route

    intent = route(words)
    assert (intent.args["on"] if intent and intent.name == "speak_answers" else None) is on
    if on is not None:
        core = Assistant()
        core.settings.speak_replies = not on
        core.handle(words)
        assert core.settings.speak_replies is on


# ---- what is said --------------------------------------------------------------------------------

@pytest.mark.parametrize("written, said", [
    ("Domani alle 17:00 e alle 8:30, alle 19:05.", "Domani alle 17 e alle 8 e 30, alle 19 e 5."),
    ("dalle 8.30 alle 12.30", "dalle 8 e 30 alle 12 e 30"),
    ("116,20 euro, € 1.500,50 e 1.220,00 €", "116 euro e 20, 1500 euro e 50 e 1220 euro"),
    ("restano 2.4 GB, 38 MB; massima 12 °C, minima -1°C", "restano 2 virgola 4 giga, 38 mega; massima 12 gradi, minima -1 gradi"),
    ("58,9 milioni su 1.000.000 di 2.0 GB", "58 virgola 9 milioni su 1000000 di 2 giga"),
    ("il 23/12 alle 08:45, il 03/11/2026, il 7.1.2027", "il 23 dicembre alle 8 e 45, il 3 novembre 2026, il 7 gennaio 2027"),
    ("lunedì sereno, 3–12 °C; martedì pioggia, -1–6 °C", "lunedì sereno, da 3 a 12 gradi; martedì pioggia, da -1 a 6 gradi"),
    ("il 1° maggio e il 1 giugno", "il primo maggio e il primo giugno"),
    ("lo 045 812 1111 o il 347-5550182", "lo 0 4 5, 8 1 2, 1 1 1 1 o il 3 4 7, 5 5 5 0 1 8 2"),
    ("nel 2025-2026, 20-30 km, alle 17:00 20 persone", "nel 2025-2026, 20-30 chilometri, alle 17 20 persone"),
    ("192.168.1.1", "192 punto 168 punto 1 punto 1"),
    ("1 file, 1 cartella, 1 programma, capitolo 1 e 2, 1,5 kg", "un file, una cartella, un programma, capitolo 1 e 2, 1 virgola 5 chili"),
    ("minima 1 °C, massima 2,1 °C, 1 GB dall'1 marzo", "minima un grado, massima 2 virgola 1 gradi, un giga dall'1 marzo"),
    ("Ho creato «riassunto storia.docx». Il 45/67 no.", "Ho creato riassunto storia punto docx. Il 45/67 no."),
    ("**Fatto**: https://poste.it/x", "Fatto: un link"),
])
def test_figures_are_written_as_they_are_said(written, said):
    assert speech.speakable(written) == said


def test_a_long_answer_is_read_part_by_part():
    text = ("Ho letto il contratto del dott. Rossi e dura quattro anni. Poi si rinnova da solo! Fatto. "
            "Vuoi che ti ricordi la scadenza un mese prima?")
    assert speech.parts(text) == ["Ho letto il contratto del dott. Rossi e dura quattro anni.",
                                  "Poi si rinnova da solo! Fatto. Vuoi che ti ricordi la scadenza un mese prima?"]
    assert speech.parts("Fatto.") == ["Fatto."]


def espeak(monkeypatch, *lines):
    asked = []

    def run(args, input, **options):
        asked.append(input.decode("utf-8"))
        return SimpleNamespace(returncode=0, stdout="\r\n".join(lines).encode("utf-8"))

    monkeypatch.setattr(speech.subprocess, "run", run)
    return asked


def test_sounds_keep_the_punctuation_of_the_text(voice_pc, monkeypatch):
    asked = espeak(monkeypatch, " t^ʃˈao", " lo mˈando kon (^e^n)ɡˈuːɡə^l(^i^t)")
    assert speech.NaturalVoice()._sounds("Ciao, lo mando con Google?") == "ʧˈao, lo mˈando kon ɡˈuːɡə^l?"
    assert asked == ["Ciao\n\nlo mando con Google\n\n"], "a paragraph for each piece, or the last letter is lost"


def test_no_word_is_lost_when_espeak_cuts_a_piece_in_two(voice_pc, monkeypatch):
    espeak(monkeypatch, "ˈuno", "dˈue", "trˈe")
    assert speech.NaturalVoice()._sounds("Uno due, tre.") == "ˈuno, dˈue, trˈe"


def test_why_espeak_failed_is_in_the_log(voice_pc, monkeypatch, caplog):
    pytest.importorskip("numpy")
    failed = SimpleNamespace(returncode=1, stdout=b"", stderr=b"The specified espeak-ng voice does not exist.\r\n")
    monkeypatch.setattr(speech.subprocess, "run", lambda args, **options: failed)
    monkeypatch.setattr(speech.NaturalVoice, "ready", lambda self, voice="Leo": voice == "Leo")
    monkeypatch.setattr(speech.NaturalVoice, "_load", lambda self: (None, None, {}, None))
    monkeypatch.setitem(sys.modules, "winsound", SimpleNamespace(PlaySound=lambda sound, flags: None))
    speech.Speaker().say("Ciao.")
    finished()
    assert "voice does not exist" in caplog.text


@pytest.mark.parametrize("loud", [2.0, 0.05])
def test_the_sounds_become_a_wav(voice_pc, monkeypatch, loud):
    np = pytest.importorskip("numpy")
    given = {"times": 0}

    def encoder(_, inputs):
        given["times"] += 1
        given.update(tokens=inputs["tokens"].tolist(), style=inputs["style"])
        return np.array([[1.2, 0.1, 3.0, 1.0]]), np.zeros((1, 4, 8), np.float32)

    def decoder(_, inputs):
        assert inputs["noise"].shape == (1, 9, inputs["frames"].shape[1] * 300)
        assert inputs["style"] is given["style"]
        return [loud * np.sin(np.arange(inputs["frames"].shape[1] * 300, dtype=np.float32))[None, None]]

    voice = speech.NaturalVoice()
    speakers = {name: np.full(256, n, np.float32) for name, n in (("im_nicola", 1), ("am_fenrir", 2), ("if_sara", 3))}
    voice._model = SimpleNamespace(run=encoder), SimpleNamespace(run=decoder), {"a": 5, "o": 6}, speakers
    monkeypatch.setattr(voice, "_sounds", lambda text: "a^o")
    with wave.open(io.BytesIO(voice.wav("ao", "Leo"))) as w:
        assert w.getframerate() == 24000 and w.getnframes() == (1 + 1 + 3 + 1) * 2 * 300
        strength = np.std(np.frombuffer(w.readframes(9999), np.int16)) / 32767
        assert strength == pytest.approx(speech.LOUD, rel=0.05), "neither a shout nor a whisper, whatever voice it is"
    assert voice.wav("ao", "Leo") and given["times"] == 1, "what it has just said is ready at once"
    assert given["tokens"] == [[0, 5, 6, 0]], "a sign the voice never learnt is left out"
    assert given["style"].shape == (1, 256) and given["style"].dtype == np.float32
    assert given["style"][0, [0, 127, 128, 255]] == pytest.approx([1.6, 1.6, 1.9, 1.9]), "the timbre first, then the melody"


def test_every_voice_is_a_whole_mix():
    for name, (like, *mixes) in speech.VOICES.items():
        assert name.istitle() and like.isalpha()
        if len(mixes) == 1:
            assert all(f"voice_styles/{v}.json" in speech.SUPERTONIC["files"] for v in mixes[0]) and abs(sum(mixes[0].values()) - 1) < 1e-6, name
            continue
        for mix in mixes:
            assert sum(mix.values()) == pytest.approx(1), name
            assert not set(mix) - {"im_nicola", "if_sara", "em_alex", "am_fenrir", "am_michael", "bm_fable", "bm_george"}, name


def test_until_the_better_voice_is_here_another_one_speaks(voice_pc, monkeypatch):
    voice, made = speech.NaturalVoice(), []
    monkeypatch.setattr(speech.NaturalVoice, "_made", lambda self, text, who: made.append(who))
    for d in voice.downloads:
        d.dest.parent.mkdir(parents=True, exist_ok=True)
        d.dest.write_bytes(b"downloaded")
    voice.wav("ciao", "Enea")
    for d in voice.better.files.values():
        d.dest.parent.mkdir(parents=True, exist_ok=True)
        d.dest.write_bytes(b"downloaded")
    voice.wav("ciao", "Enea")
    assert made == ["Leo", "Enea"] and voice.ready("Enea")


def test_the_phrases_to_say_soon_are_made_as_they_will_be_said(voice_pc, monkeypatch):
    made = []
    monkeypatch.setattr(speech.NaturalVoice, "ready", lambda self: True)
    monkeypatch.setattr(speech.NaturalVoice, "wav", lambda self, text, voice: made.append((text, voice)))
    speaker = speech.Speaker()
    speaker.voice = "Dario"
    speaker.prepare("Un momento, signore.", "Sono le 8:30.")
    finished("voice-ready")
    assert made == [("Un momento, signore.", "Dario"), ("Sono le 8 e 30.", "Dario")], "the same words that say() asks for"


# ---- while it is read ----------------------------------------------------------------------------

class Clock:
    """Time that moves only when the test says so."""

    def __init__(self):
        self.now, self.moved = 100.0, threading.Condition()

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        with self.moved:
            until = self.now + seconds
            assert self.moved.wait_for(lambda: self.now >= until, timeout=5)

    def forward(self, seconds):
        with self.moved:
            self.now += seconds
            self.moved.notify_all()


@pytest.fixture
def quiet_pc(voice_pc, monkeypatch):
    """Nothing is played for real, the clock moves by hand, and the natural voice makes a part (two seconds of audio)
    only when the test says so."""
    clock = Clock()
    pc = SimpleNamespace(clock=clock, played=[], voices=[], silenced=0, made=defaultdict(threading.Event),
                         heard=threading.Condition())

    def play(sound, flags):
        with pc.heard:
            if sound:
                pc.played.append(sound)
            else:
                pc.silenced += 1
            pc.heard.notify_all()

    def make(self, text, voice):
        pc.voices.append(voice)
        assert pc.made[text].wait(5)
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
            w.writeframes(bytes(2 * 2 * 8000))
        return out.getvalue()

    def wait_played(n):
        with pc.heard:
            assert pc.heard.wait_for(lambda: len(pc.played) >= n, timeout=5)

    pc.wait_played = wait_played
    monkeypatch.setitem(sys.modules, "winsound", SimpleNamespace(SND_FILENAME=1, SND_ASYNC=2, PlaySound=play))
    monkeypatch.setattr(speech, "time", clock)
    monkeypatch.setattr(speech.tempfile, "gettempdir", lambda: str(voice_pc))
    monkeypatch.setattr(speech.NaturalVoice, "ready", lambda self: True)
    monkeypatch.setattr(speech.NaturalVoice, "wav", make)
    return pc


def finished(name="reading-aloud"):
    for thread in threading.enumerate():
        if thread.name == name:
            thread.join(5)
            assert not thread.is_alive()


def test_the_question_just_asked_for_who_understands_the_answer(quiet_pc):
    speaker = speech.Speaker()
    assert speaker.just_said() == b"", "nothing read yet"
    first, question = "Ho segnato in agenda il dentista per domani mattina.", "A che ora ci devi andare, alle 8 e 30?"
    quiet_pc.made[first].set(), quiet_pc.made[question].set()
    speaker.say(f"{first} A che ora ci devi andare, alle 8:30?")
    quiet_pc.wait_played(1)
    quiet_pc.clock.forward(2)
    quiet_pc.wait_played(2)
    quiet_pc.clock.forward(2)
    finished()
    assert len(speaker.just_said()) == 2 * 2 * 16000, "two seconds at 16 kHz, from the rate the voice has"


def test_what_was_read_aloud_does_not_stay_on_the_disk(quiet_pc, voice_pc):
    left = voice_pc / "mingo-voce-1.wav"  # of a Mingo closed in the middle of a phrase, or of the versions before
    left.write_bytes(b"Segno in agenda")
    os.utime(left, (0, 0))
    speaker = speech.Speaker()
    words = "Segno in agenda: dentista, domani alle 10?"
    said = [part for part in speech.parts(speech.speakable(words))]
    for part in said:
        quiet_pc.made[part].set()
    quiet_pc.clock.time = lambda: 10**9
    speaker.say(words)
    for n in range(len(said)):
        quiet_pc.wait_played(n + 1)
        assert len(list(voice_pc.glob("mingo-voce-*.wav"))) == 1, "the one being heard"
        quiet_pc.clock.forward(2)
    finished()
    assert not list(voice_pc.glob("mingo-voce-*.wav"))


def test_speaking_from_the_preparation_to_the_last_word(quiet_pc):
    speaker = speech.Speaker()
    assert not speaker.speaking()
    assert speaker.say("Uno.")
    quiet_pc.clock.forward(60)
    assert speaker.speaking(), "nothing is heard yet, but it is about to"
    quiet_pc.made["Uno."].set()
    quiet_pc.wait_played(1)
    assert speaker.speaking()
    quiet_pc.clock.forward(2)
    finished()
    assert speaker.speaking(), "the last word is still in the room"
    quiet_pc.clock.forward(speech.TAIL)
    assert not speaker.speaking()


def test_the_second_part_follows_the_first_without_covering_it(quiet_pc):
    first, second = "Questa è la prima parte, lunga abbastanza da sola.", "E questa è la seconda."
    speaker = speech.Speaker()
    quiet_pc.made[first].set()
    speaker.say(f"{first} {second}")
    quiet_pc.wait_played(1)  # heard while the second is still being made
    quiet_pc.made[second].set()
    time.sleep(0.1)
    assert len(quiet_pc.played) == 1, "the first is still being heard"
    quiet_pc.clock.forward(2)
    quiet_pc.wait_played(2)
    assert quiet_pc.played[0] != quiet_pc.played[1], "the file being heard is not written over"
    assert speaker.speaking()
    quiet_pc.clock.forward(2)
    finished()
    quiet_pc.clock.forward(speech.TAIL)
    assert not speaker.speaking()


def test_a_new_voice_starts_from_the_next_phrase(quiet_pc):
    first, second = "Questa è la prima parte, lunga abbastanza da sola.", "E questa è la seconda."
    for part in (first, second, "Poi."):
        quiet_pc.made[part].set()
    speaker = speech.Speaker()
    speaker.say(f"{first} {second}")
    quiet_pc.wait_played(1)
    speaker.voice = "Sandro"
    quiet_pc.clock.forward(2)
    quiet_pc.wait_played(2)
    quiet_pc.clock.forward(2)
    finished()
    speaker.say("Poi.")
    quiet_pc.wait_played(3)
    assert quiet_pc.voices == ["Vittorio", "Vittorio", "Sandro"]
    quiet_pc.clock.forward(2)
    finished()


def test_stop_ends_speaking_at_once(quiet_pc):
    speaker = speech.Speaker()
    speaker.say("Uno.")
    speaker.stop()
    assert not speaker.speaking()
    quiet_pc.made["Uno."].set()
    finished()
    assert not quiet_pc.played and not speaker.speaking(), "ready after the stop: it must not start"
    quiet_pc.made["Due."].set()
    speaker.say("Due.")
    quiet_pc.wait_played(1)
    silenced = quiet_pc.silenced
    speaker.stop()
    assert quiet_pc.silenced == silenced + 1 and not speaker.speaking()
    quiet_pc.clock.forward(2)
    finished()
    assert not speaker.speaking()


def test_a_phrase_that_interrupts_another_never_looks_like_silence(quiet_pc):
    speaker = speech.Speaker()
    quiet_pc.made["Uno."].set()
    speaker.say("Uno.")
    quiet_pc.wait_played(1)
    speaker.say("Due.")  # while «Uno.» is heard
    speaker.say("Tre.")  # while «Due.» is being prepared
    quiet_pc.clock.forward(60)
    assert speaker.speaking(), "the end of «Uno.» is not the end"
    quiet_pc.made["Due."].set()
    quiet_pc.made["Tre."].set()
    quiet_pc.wait_played(2)
    assert speaker.speaking()
    quiet_pc.clock.forward(2)
    finished()
    assert len(quiet_pc.played) == 2, "«Due.» was interrupted before it was ready: it is not played"
    quiet_pc.clock.forward(speech.TAIL)
    assert not speaker.speaking()


@pytest.mark.parametrize("broken", ["speakers", "voice"])
def test_a_voice_that_fails_does_not_leave_the_microphone_shut(quiet_pc, monkeypatch, caplog, broken):
    def fail(*args):
        if args[0]:
            raise RuntimeError("it does not work")
    if broken == "speakers":
        monkeypatch.setattr(sys.modules["winsound"], "PlaySound", fail)
    else:
        monkeypatch.setattr(speech.NaturalVoice, "wav", fail)
    speaker = speech.Speaker()
    quiet_pc.made["Uno."].set()
    speaker.say("Uno.")
    finished()
    assert speaker._until < math.inf and "it does not work" in caplog.text


# ---- the voices of the system --------------------------------------------------------------------

def windows_voice(monkeypatch):
    """SAPI with Elsa (a woman) on the shelf that everyone looks at, and Cosimo on the other."""
    running, said = [], []

    class Shelf:
        def SetId(self, key, create):
            self.voices = ["Cosimo", "Elsa"] if "OneCore" in key else ["Elsa"]

        def EnumerateTokens(self, required, optional):
            assert (required, optional) == ("Language=410", "Gender=Male")
            return SimpleNamespace(Count=len(self.voices), Item=lambda i: self.voices[i])

    class Voice:
        Voice = None

        def __init__(self):
            self.over = threading.Event()
            running.append(self.over)

        def Speak(self, text, flags):
            if text:
                said.append((self.Voice, text))
            else:
                self.over.set()

        def WaitUntilDone(self, ms):
            return self.over.wait(ms / 1000)

    objects = {"SAPI.SpVoice": Voice, "SAPI.SpObjectTokenCategory": Shelf}
    client = SimpleNamespace(Dispatch=lambda name: objects[name]())
    monkeypatch.setitem(sys.modules, "win32com", SimpleNamespace(client=client))
    monkeypatch.setitem(sys.modules, "win32com.client", client)
    monkeypatch.setitem(sys.modules, "pythoncom", SimpleNamespace(CoInitialize=lambda: None, CoUninitialize=lambda: None))
    monkeypatch.setattr(speech.NaturalVoice, "ready", lambda self: False)
    return speech.Speaker(), said, lambda: running[-1].set()


def mac_voice(monkeypatch):
    from mingo.desktop import macos_system

    running, said = [], []

    def popen(args, **options):
        over = threading.Event()
        running.append(over)
        return SimpleNamespace(stdin=SimpleNamespace(write=lambda data: said.append((args[-1], data.decode())), close=lambda: None),
                               terminate=over.set, wait=lambda: over.wait(5), poll=lambda: 0 if over.is_set() else None)

    listed = ("Alice               it_IT    # Salve, mi chiamo Alice e sono una voce italiana.\n"
              "Daniel              en_GB    # Hello! My name is Daniel.\n"
              "Reed (Italian (Italy)) it_IT    # Ciao! Mi chiamo Reed.\n")
    monkeypatch.setattr(macos_system.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=listed))
    monkeypatch.setattr(macos_system.subprocess, "Popen", popen)
    speaker = speech.Speaker()
    speaker._mac = macos_system.MacSpeaker()
    return speaker, said, lambda: running[-1].set()


@pytest.mark.parametrize("voice, man", [(windows_voice, "Cosimo"), (mac_voice, "Reed (Italian (Italy))")])
def test_the_voices_of_the_system_are_men_and_say_when_they_have_finished(quiet_pc, monkeypatch, voice, man):
    speaker, said, finish = voice(monkeypatch)

    def wait_said(n):
        deadline = time.time() + 5
        while len(said) < n and time.time() < deadline:
            time.sleep(0.01)
        assert len(said) == n

    speaker.say("Uno.")
    wait_said(1)
    speaker.say("Due.")
    wait_said(2)
    assert said == [(man, "Uno."), (man, "Due.")]
    time.sleep(0.2)  # the thread of «Uno.» sees that it has been silenced
    quiet_pc.clock.forward(60)
    assert speaker.speaking(), "«Due.» is being read"
    finish()
    finished()
    assert speaker.speaking(), "the last word is still in the room"
    quiet_pc.clock.forward(speech.TAIL)
    assert not speaker.speaking()
    speaker.say("Tre.")
    wait_said(3)
    speaker.stop()
    assert not speaker.speaking()
    finished()
    assert not speaker.speaking()


def test_a_mac_without_an_italian_man_keeps_its_own_voice(monkeypatch):
    from mingo.desktop import macos_system

    monkeypatch.setattr(macos_system.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="Alice   it_IT    # Salve"))
    assert macos_system.italian_man() == []
