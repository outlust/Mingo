"""The native island's picture: an oval with nothing around it, at any display scaling."""
import pytest

from mingo.desktop import island_native as n


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 2.0])
@pytest.mark.parametrize("state", [{"text": ""}, {"text": "Ciao, sono Mingo!", "more": True},
                                   {"text": "Ti ascolto…", "kind": "mic", "busy": True, "pulse": 0.0}])
def test_the_corners_are_empty_and_the_middle_is_island(scale, state):
    img = n.render(state, scale)
    w, h = img.size
    assert (w, h) == (round(n.layout(state)["size"][0] * scale), round(n.HEIGHT * scale))
    for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (1, 1), (w - 2, h - 2)):
        assert img.getpixel((x, y))[3] == 0, (x, y)  # nothing: what is behind shows
    assert img.getpixel((w // 2, 1))[3] == 255 and img.getpixel((2, h // 2))[3] > 200  # the oval reaches its edges


def test_buttons_are_where_they_are_drawn():
    small, wide = {"text": ""}, {"text": "Una risposta lunga", "more": True}
    assert [n.hit(small, x, 15) for x in (18, 57, 89, 121)] == ["logo", "talk", "chat", "menu"]
    left, top, right, bottom = n.layout(wide)["more"]
    # Text metrics differ with the fallback font on non-Windows preview machines.
    assert n.hit(wide, (left + right) / 2, (top + bottom) / 2) == "more"
    assert n.hit(wide, 100, 15) is None
    assert n.layout(small)["size"] == (n.SMALL, n.HEIGHT) and n.layout(wide)["size"] == (n.WIDE, n.HEIGHT)


def test_long_text_is_cut_to_fit():
    assert n._fit("parola " * 80, 12.5, 200).endswith("…")
    assert n._fit("ciao", 12.5, 200) == "ciao"


def test_eyes_look_at_the_mouse():
    assert n.gaze_cell(0, 0) == (2, 2)
    assert n.gaze_cell(1000, -1000) == (4, 0) and n.gaze_cell(-1000, 1000) == (0, 4)


def test_without_windows_there_is_no_native_island():
    import sys

    if sys.platform != "win32":
        with pytest.raises(RuntimeError):
            n.NativeIsland(bar=None, settings=None, view=lambda: {}, on_op=lambda op: None)


def test_after_stop_the_island_says_it_is_thinking():
    """■ pressed: the microphone is off, the words are being understood: «Ci penso…», not a stuck square."""
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.voice_state = "listening"
    a.recorder.active, a.recorder.state = False, "done"
    view = a.island_view()
    assert view["kind"] == "think" and view["text"] == "Ci penso…"


def test_the_island_says_wait_until_the_microphone_really_listens():
    """Words said before the microphone is open are lost: «Un attimo…» first, «Ti ascolto…» when it listens."""
    from mingo.core.assistant import Assistant, VOICE_LISTENING, VOICE_WAIT

    a = Assistant()
    a.voice_state = "listening"
    for state, text in (("", VOICE_WAIT), ("opening", VOICE_WAIT), ("hearing", VOICE_LISTENING)):
        a.recorder.state = state
        view = a.island_view()
        assert view["text"] == text and view["voice"] is True, state


def test_the_words_understood_appear_while_you_speak(monkeypatch):
    """While you speak, the island writes what Mingo understood until now; the newest words when they are many."""
    import threading
    from mingo.audio import voice
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.voice_state, a.recorder.state = "listening", "hearing"
    heard, guesses = threading.Event(), []
    detector = a.recorder.detector = voice.PhraseDetector(1.0, 30.0)
    detector.frames, detector.first = [b"\0\0" * voice.BLOCK] * 20, 5

    def understand(wav, live=False):
        assert live and voice.wav_seconds(wav) > 1
        guesses.append(wav)
        if len(guesses) == 2:
            heard.set()  # send pressed: no more guesses
        return "metti in ordine il desktop" if len(guesses) == 1 else "metti in ordine il desktop e poi apri la cartella dei compiti"
    monkeypatch.setattr(Assistant, "LIVE_WORDS_MAX_SECONDS", 99)
    a._live_words(heard, understand)
    assert len(guesses) == 2 and a.voice_words == "metti in ordine il desktop"  # the late guess is not shown
    assert a.island_view()["text"] == "«metti in ordine il desktop»"
    a.voice_words = "metti in ordine il desktop e poi apri la cartella dei compiti"
    assert a.island_view()["text"] == "«metti in ordine il desktop e poi apri la cartella dei compiti»"
    a.voice_state, a.recorder.active = "", True  # the chat's microphone, shown on one line
    assert a.island_view()["text"] == "«…e poi apri la cartella dei compiti»"


def test_the_island_opens_like_a_zip():
    """Closed: nothing. Opening: a dot in the middle that widens to both sides. Open: the whole island."""
    img = n.render({"text": ""}, 1.5)
    w, h = img.size
    closed, early, half, done = (n.zip_frame(img, p) for p in (0.0, 0.08, 0.5, 1.0))
    assert closed.getchannel("A").getextrema() == (0, 0)
    assert early.getpixel((w // 2, h // 2))[3] > 0 and early.getpixel((8, h // 2))[3] == 0  # the middle first
    assert half.getpixel((w // 2, h // 2))[3] == 255
    assert done is img and n.ease(0) == 0 and n.ease(1) == 1 and n.ease(0.5) > 0.5  # fast, then gently


def test_the_island_hides_unless_told_otherwise():
    from mingo.core.assistant import Assistant

    a = Assistant()
    assert a.settings.island_autohide is True
    a.set_setting("island_autohide", False)
    assert a.settings.island_autohide is False
    assert any(i["key"] == "island_autohide" for i in a.settings_view()["items"])


def _pressed(state, name):
    left, top, right, bottom = n.layout(state)[name]
    return n.hit(state, (left + right) / 2, (top + bottom) / 2) == name


def test_while_talking_there_is_send_and_cancel():
    """Talking to the island: the paper plane sends what you said, ■ next to it throws it away."""
    talking = {"text": "Ti ascolto…", "kind": "mic", "busy": True, "voice": True}
    box = n.layout(talking)
    assert box["size"] == (n.ASK_WIDE, n.ASK_HEIGHT) and box["cancel"][2] <= box["talk"][0]
    assert _pressed(talking, "cancel") and _pressed(talking, "talk")
    assert "cancel" not in n.layout({"text": ""}) and "cancel" not in n.layout({"text": "x", "kind": "mic"})
    n.render(talking, 1.5)


def test_the_newest_words_are_always_in_sight_and_do_not_jump():
    said = "crea un file sul desktop chiamato spesa e dentro scrivi latte uova pane e due mele poi ricordami domani di passare dal fornaio".split()
    shown = [n._two_lines(" ".join(said[:i]), 14, 300, newest=True) for i in range(1, len(said) + 1)]
    for i, lines in enumerate(shown):
        assert len(lines) <= 2 and lines[-1].endswith(said[i]) and all(n._text_width(line, 14) <= 300 for line in lines)
    assert shown[0] == ["crea"] and shown[-1][0].startswith("…")
    firsts = [lines[0] for lines in shown if len(lines) == 2]
    assert len(set(firsts)) <= 3  # it moves only when a line is full, not at every word
    assert n._newest("no aspetta magari giovedì", 14, 120).startswith("…") and n._newest("sì", 14, 120) == "sì"


def test_what_it_understood_stays_while_it_thinks():
    """The user, 2026-12-25: «non so se è lui che ha capito bene»: the words stay there, next to «Ci penso…»."""
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.voice_state, a.voice_words = "thinking", "ci vediamo alle 15 al bar"
    view = a.island_view()
    assert (view["text"], view["tail"], view["kind"]) == ("«ci vediamo alle 15 al bar»", "Ci penso…", "think")
    box, before = n.layout(view), n.layout(view | {"kind": "mic", "tail": ""})
    assert box["size"] == before["size"] and "talk" not in box and _pressed(view, "cancel")  # ■: it stops thinking
    assert n._two_lines(view["text"], 14, box["text"][2] - box["text"][0], newest=True) == [view["text"]]
    assert n.render(view, 1).tobytes() != n.render(view | {"tail": ""}, 1).tobytes()


@pytest.mark.parametrize("scale", [1.0, 1.5])
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_answer_is_read_there_with_its_buttons(scale, theme):
    answer = {"voice": True, "kind": "say", "text": "Domani a Padova piove tutto il giorno. Dopodomani torna il sole, ma fa più freddo.",
              "appearance": {"theme": theme}}
    size = (round(n.ASK_WIDE * scale), round(n.ASK_HEIGHT * scale))
    assert n.render(answer | {"more": True, "reading": True}, scale).size == size
    assert _pressed(answer | {"more": True, "reading": True}, "cancel") and _pressed(answer | {"more": True}, "more")
    assert _pressed(answer, "talk")  # quiet again: another request
    ask = answer | {"kind": "ask", "buttons": ["Apri il file"], "more": True}
    assert _pressed(ask, "ask0") and n.render(ask, scale).size == (size[0], round(n.layout(ask)["size"][1] * scale))
    assert n.layout(ask)["ask0"] == n.layout(ask | {"reading": True})["ask0"] == n.layout(ask | {"kind": "mic"})["ask0"]  # it never moves


def test_a_question_that_does_not_fit_is_read_over_its_buttons():
    ask = {"voice": True, "kind": "ask", "text": "Ho trovato 14 file da sistemare nella cartella Download. Li sposto nelle cartelle giuste, signore?",
           "buttons": ["Sì, sistema tutto", "Fammi vedere prima"], "more": True}
    box = n.layout(ask)
    assert box["size"][1] > n.ASK_HEIGHT and "…" not in "".join(n._two_lines(ask["text"], 14, box["text"][2] - box["text"][0]))
    assert all(_pressed(ask, b) for b in ("ask0", "ask1", "more", "talk")) and n.render(ask, 1).size == box["size"]
    assert box["ask0"] == n.layout(ask | {"kind": "mic", "tail": "sì", "more": False})["ask0"]  # it never moves


def test_very_long_buttons_do_not_squeeze_the_question():
    ask = {"kind": "ask", "voice": True, "text": "Lo chiudo?", "buttons": ["Sì, chiudi Microsoft Outlook adesso", "No, lascia aperto Microsoft Outlook"]}
    box = n.layout(ask)
    assert box["size"][1] > n.ASK_HEIGHT and box["text"][2] - box["text"][0] > 400


def test_a_long_message_is_read_whole_and_a_short_one_stays_small():
    short = {"kind": "say", "text": "Agenda: Dentista, oggi alle 15:00."}
    long = {"kind": "say", "text": "Promemoria: portare la macchina dal meccanico prima delle sei e ritirare il pacco in posta."}
    assert n.layout(short)["size"] == (n.WIDE, n.HEIGHT) and n.layout(long)["size"] == (n.ASK_WIDE, n.ASK_HEIGHT)
    box = n.layout(long)["text"]
    assert "…" not in "".join(n._two_lines(long["text"], 14, box[2] - box[0]))
    assert _pressed(short | {"reading": True}, "cancel") and _pressed(long | {"reading": True}, "cancel")


def test_the_island_view_offers_cancel_only_while_it_listens():
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.voice_state = "listening"
    a.recorder.active = True
    assert a.island_view()["voice"] is True
    a.recorder.cancelled = True
    view = a.island_view()
    assert view["text"] == "Annullato." and "cancel" not in n.layout(view)


def test_cancel_throws_away_what_was_said(monkeypatch):
    """■: the recording stops and nothing is understood or done."""
    from mingo.audio import voice
    from mingo.core.assistant import Assistant

    a = Assistant()
    monkeypatch.setattr(a.whisper, "status", lambda: {"state": "ready"})
    monkeypatch.setattr(a, "start_voice_upgrade", lambda: None)
    monkeypatch.setattr(a.whisper, "transcribe", lambda *_a, **_k: pytest.fail("cancelled words were understood"))
    monkeypatch.setattr(a, "handle", lambda text: pytest.fail("cancelled words were done"))

    def record(**_kw):
        a.recorder.cancel()  # ■ pressed while talking
        return b"RIFF"
    monkeypatch.setattr(a.recorder, "record", record)
    assert a.voice_turn() == {"cancelled": True}
    assert a.island_message[0] == "Annullato."
    assert a.recorder.cancelled is False and a.voice_state == ""
    assert isinstance(voice.Recorder().cancelled, bool)


def test_the_microphone_of_the_island_never_opens_the_chat():
    """The user, 2026-12-25: you press it, Mingo listens, writes and answers there. Pressed again: done talking."""
    import threading
    from types import SimpleNamespace
    from mingo.desktop.server import MingoServer

    turns, stopped = threading.Event(), []
    a = SimpleNamespace(voice_state="", by_ear=False, dictation=SimpleNamespace(active=False), voice_turn=turns.set,
                        recorder=SimpleNamespace(active=False, stop=lambda: stopped.append(True)))
    server = SimpleNamespace(assistant=a, island=None, menu=None,
                             shell=SimpleNamespace(show=lambda **kw: pytest.fail("the chat opened")))
    MingoServer.island_op(server, "talk")
    assert turns.wait(2) and not stopped
    a.recorder.active = True
    MingoServer.island_op(server, "talk")
    assert stopped == [True]


# ---- what is said without touching the PC: «Hey Mingo» (Assistant.hear) ----------------------------------------


@pytest.fixture
def called(monkeypatch):
    """Mingo with an ear that is always open: called.hear(...) is what it hears, called.over() waits for the answer."""
    import time
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.settings.speak_replies = False  # only for the answers written in the chat: who speaks is answered aloud
    a.settings.appearance = {"call_me": ""}  # «signore» has its own tests
    a.aloud, a.did = [], []
    monkeypatch.setattr(a.speaker, "say", lambda text: a.aloud.append(text) or True)
    monkeypatch.setattr(a, "warm_ai", lambda: None)
    monkeypatch.setattr(a, "listen", lambda **how: pytest.fail("the ear is listening: no other microphone"))
    monkeypatch.setattr(a, "handle", lambda text, voice=False: a.did.append(text) or {
        "text": f"Fatto: {text}.", "blocks": [], "kind": "ok"})

    def over():
        until = time.time() + 5
        while a.voice_state and time.time() < until:
            time.sleep(0.005)
        assert not a.voice_state and not a.by_ear
    a.over = over
    return a


def test_hey_mingo_is_answered_in_the_island_like_the_microphone(called):
    from mingo.core.assistant import VOICE_LISTENING

    called.hear("", False)
    assert called.by_ear and called.island_view() == {"text": VOICE_LISTENING, "kind": "mic", "busy": True, "voice": True}
    called.hear("che ore", False)
    assert "che ore" in called.island_view()["text"] and not called.did
    called.hear("Che ore sono?", True)
    called.over()
    assert called.did == ["Che ore sono?"] and called.aloud == ["Fatto: Che ore sono?."]
    assert called.island_view()["text"] == called.aloud[0] and called.last_answer["heard"] == "Che ore sono?"


def test_hey_mingo_and_nothing_else_closes_without_a_word(called):
    called.hear("", False)
    called.hear("", True)
    called.over()
    called.hear("", True)  # and once more, with nothing open
    assert not called.voice_state
    assert not called.did and not called.aloud and called.island_view()["kind"] == "idle"


def test_a_whole_request_in_one_go(called):
    """What the ear gives without a «Hey Mingo» before it: an answer to what Mingo has just asked."""
    for n in range(20):  # the turn's thread may start after the words have already come
        called.hear(f"sul desktop {n}", True)
        called.over()
    assert called.did == [f"sul desktop {n}" for n in range(20)]


def test_one_turn_at_a_time(called, monkeypatch):
    import threading

    called.hear("", False)
    assert called.voice_turn() == {"cancelled": True}  # the microphone clicked just as Mingo was called
    thinking, answer = threading.Event(), threading.Event()
    monkeypatch.setattr(called, "handle", lambda text, voice=False: called.did.append(text) or thinking.set() or
                        answer.wait(5) and {"text": "Ecco.", "blocks": [], "kind": "info"})
    called.hear("cos'è la fotosintesi", True)
    assert thinking.wait(5) and called.voice_state == "thinking" and not called.by_ear
    for words, final in (("", False), ("che ore sono", False), ("che ore sono", True)):
        called.hear(words, final)  # still thinking about the first
    assert called.voice_words == "cos'è la fotosintesi" and called.voice_turn() == {"cancelled": True}
    answer.set()
    called.over()
    assert called.did == ["cos'è la fotosintesi"] and called.aloud == ["Ecco."]

    monkeypatch.setattr(called, "listen", lambda **how: called.hear("che ore sono", True) or {"text": "apri word"})
    called.voice_turn()  # and the ear says something while the island's own microphone listens
    assert called.did == ["cos'è la fotosintesi", "apri word"]


def _island_ops(a):
    from types import SimpleNamespace
    from mingo.desktop.server import MingoServer

    server = SimpleNamespace(assistant=a, island=None, menu=None, shell=None)
    return lambda op: MingoServer.island_op(server, op)


def test_what_is_thrown_away_or_sent_is_not_heard_twice(called):
    """■ and the paper plane work for the ear too: the rest of that phrase, which it still hears, is not a new request."""
    press = _island_ops(called)
    called.hear("", False)
    called.hear("spegni il", False)
    press("cancel")
    called.over()
    assert called.island_message[0] == "Annullato."
    called.hear("spegni il computer", False)
    called.hear("spegni il computer", True)
    assert not called.voice_state and not called.did and not called.aloud

    called.hear("", False)  # called again: listened to again
    called.hear("alza il volume", False)
    press("talk")
    called.over()
    called.hear("alza il volume", True)
    assert not called.voice_state and called.did == ["alza il volume"]


def test_an_ear_that_goes_away_leaves_nothing_open_and_nothing_done(called, monkeypatch):
    monkeypatch.setattr(called, "EAR_LOST", 0.1)
    called.hear("", False)
    called.hear("svuota il", False)  # the microphone unplugged here
    called.over()
    assert not called.did and called.island_view()["kind"] == "idle"


def test_mingo_speaks_first_and_all_of_it_is_in_the_chat(called):
    called.say_aloud("Domani piove. Porta l'ombrello. Per il resto della settimana c'è il sole.")
    assert called.aloud == ["Domani piove. Porta l'ombrello."] and called.island_view()["more"]
    assert called.act_last_answer()["text"].startswith("Domani piove.")  # nobody asked: no «Mi hai chiesto»


def test_square_while_mingo_reads_makes_it_quiet(called, monkeypatch):
    stopped = []
    monkeypatch.setattr(called.speaker, "stop", lambda: stopped.append(True))
    _island_ops(called)("cancel")
    assert stopped


# ---- buttons in the island, and the conversation that goes on ---------------------------------------------------


@pytest.fixture
def talk(monkeypatch):
    """Mingo and its own microphone: talk.say(...) are the next things said to it (nothing: nobody speaks), talk.over()
    waits until it has nothing more to listen to. talk.done are the buttons that ran."""
    import time
    from mingo.core.answer import btn, reply
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.settings.appearance = {"call_me": ""}  # «signore» has its own tests
    a.aloud, a.did, a.done, a.waits, a.words = [], [], [], [], []
    a.answers = {}  # what is said › what Mingo answers
    monkeypatch.setattr(a.speaker, "say", lambda text: a.aloud.append(text) or True)
    monkeypatch.setattr(a, "warm_ai", lambda: None)
    monkeypatch.setattr(a, "act", lambda name, args: a.done.append((name, args)) or reply(f"Fatto: {name}.", kind="ok"))
    monkeypatch.setattr(a, "_answer", lambda text: a.did.append(text) or a.answers.get(text) or reply(f"Ecco: {text}."))

    def listen(quick=False, wait=None):
        a.waits.append(wait)
        if a.words:
            return {"text": a.words.pop(0)}
        return {"error": "Non ho sentito niente. Riprova parlando vicino al microfono."}
    monkeypatch.setattr(a, "listen", listen)
    a.say = lambda *words: a.words.extend(words)
    a.shut_down = reply("Spengo il PC tra un minuto?", {"type": "buttons", "buttons": [btn("Sì, spegni", "off", {"n": 1}, "danger")]})
    a.which = reply("Quale formato?", {"type": "buttons", "buttons": [btn("Word", "word"), btn("PDF", "pdf")]})

    def over():
        quiet, until = 0, time.time() + 5
        while quiet < 5 and time.time() < until:  # a moment between a turn and the next is not the end
            quiet = 0 if a.voice_state or any(t.name == "voice-answer" for t in __import__("threading").enumerate()) else quiet + 1
            time.sleep(0.005)
        assert quiet == 5
    a.over = over
    yield a
    over()


def test_after_a_question_mingo_listens_by_itself(talk):
    from mingo.core.assistant import VOICE_ANSWER

    talk.answers["spegni il pc"] = talk.shut_down
    talk.say("spegni il pc", "Sì.")
    talk.voice_turn()
    talk.over()
    assert talk.waits == [None, VOICE_ANSWER] and talk.done == [("off", {"n": 1})]
    assert talk.aloud == ["Spengo il PC tra un minuto?", "Fatto: off."] and talk.island_question is None


def test_nobody_answers_and_it_closes_without_a_word(talk):
    from mingo.core.answer import reply

    talk.answers["spegni il pc"], talk.answers["crea una cartella"] = talk.shut_down, reply("Come la chiamo?")
    talk.say("spegni il pc")
    talk.voice_turn()
    talk.over()
    assert talk.aloud == ["Spengo il PC tra un minuto?"] and not talk.done
    assert talk.island_view()["buttons"] == ["Sì, spegni"]  # for who is slower than the microphone
    talk.say("crea una cartella")
    talk.voice_turn()
    talk.over()
    assert talk.aloud[1:] == ["Come la chiamo?"] and talk.island_view() == {"text": "", "kind": "idle", "busy": False}
    talk.say("che ore sono")
    talk.voice_turn()  # an answer that asks nothing: it does not go on listening
    talk.over()
    assert len(talk.waits) == 5


def test_a_slow_answer_is_announced_and_a_quick_one_is_not(talk, monkeypatch):
    """After two seconds of silence who spoke thinks it was not heard: «Un momento, signore.», another one the next time."""
    import time
    from mingo.core import assistant
    from mingo.core.answer import reply

    monkeypatch.setattr(assistant, "VOICE_PATIENCE", 0.1)
    talk.settings.appearance = {"call_me": "signore"}
    monkeypatch.setattr(talk, "_answer", lambda text: time.sleep(0.3 * text.startswith("perché")) or reply("Ecco."))
    talk.say("che ore sono", "perché il cielo è blu", "perché piove", "perché nevica", "perché tuona")
    for _ in range(5):
        talk.voice_turn()
    said = [text for text in talk.aloud if text != "Ecco, signore."]
    assert talk.aloud[:3:2] == ["Ecco, signore.", "Ecco, signore."] and len(talk.aloud) == 9 and len(said) == 4
    assert len(set(said[:3])) == 3 and said[3] == said[0] and all(text.endswith(", signore.") for text in said)


def test_the_answer_waits_for_the_end_of_those_words(talk, monkeypatch):
    import time
    from mingo.core import assistant
    from mingo.core.answer import reply

    monkeypatch.setattr(assistant, "VOICE_PATIENCE", 0.05)
    said, until = [], [0.0]
    monkeypatch.setattr(talk.speaker, "speaking", lambda: time.monotonic() < until[0])
    monkeypatch.setattr(talk.speaker, "stop", lambda: until.__setitem__(0, 0.0))

    def say(text):
        said.append((text, talk.speaker.speaking()))  # True: it cuts in half what was being said
        until[0] = time.monotonic() + 0.4
        return True
    monkeypatch.setattr(talk.speaker, "say", say)
    monkeypatch.setattr(talk, "_answer", lambda text: time.sleep(0.15) or reply("Ecco."))
    talk.say("perché il cielo è blu")
    talk.voice_turn()
    assert [cut for _, cut in said] == [False, False] and said[1][0] == "Ecco."


def test_a_television_does_not_talk_with_mingo_for_ever(talk, monkeypatch):
    from mingo.core.answer import reply
    from mingo.core.assistant import VOICE_ANSWERS

    monkeypatch.setattr(talk, "_did", "chat")
    monkeypatch.setattr(talk, "_answer", lambda text: talk.did.append(text) or reply("E poi cosa è successo?"))
    talk.say(*["e adesso la pubblicità"] * 50)
    talk.voice_turn()
    talk.over()
    assert len(talk.did) == VOICE_ANSWERS + 1
    talk.did.clear()
    monkeypatch.setattr(talk, "_answer", lambda text: setattr(talk, "_did", "") or talk.did.append(text) or reply("Non ho capito. Puoi ripetere?"))
    talk.voice_turn()
    talk.over()
    assert len(talk.did) == 2  # said again once, not more
    talk.words.clear()


def test_the_choices_are_read_and_one_word_picks(talk):
    from mingo.core.answer import btn, reply

    talk.answers["sposta l'appuntamento"] = reply("Quale sposto?", {"type": "list", "items": [
        {"title": "Dentista", "subtitle": "martedì alle 10:00", "buttons": [btn("Sposta questo", "move", {"id": 1})]},
        {"title": "Cena da Paolo", "subtitle": "venerdì alle 20:00", "buttons": [btn("Sposta questo", "move", {"id": 2})]}]})
    talk.say("sposta l'appuntamento", "Quella di venerdì.")
    talk.voice_turn()
    talk.over()
    assert talk.aloud == ["Quale sposto? Dentista o Cena da Paolo?", "Fatto: move."] and talk.done == [("move", {"id": 2})]
    talk.answers["converti la relazione"] = talk.which  # two buttons: they are in the island, and said
    talk.say("converti la relazione", "PDF")
    talk.voice_turn()
    talk.over()
    assert talk.aloud[2] == "Quale formato? Word o PDF?" and talk.done[-1] == ("pdf", {})


def test_a_list_is_read_with_its_hours(talk):
    from mingo.core.answer import btn, reply
    from mingo.understanding import context

    rows = [{"title": "Chiamare la mamma", "subtitle": "domani alle 8:00", "buttons": [btn("Annulla", "cancel")]},
            {"title": "Dentista", "subtitle": "domani alle 10:00 · Google"}]
    talk.answers["che impegni ho domani"] = reply("Domani hai 2 impegni:", {"type": "list", "items": rows})
    talk.say("che impegni ho domani")
    talk.voice_turn()
    assert talk.aloud == ["Domani hai 2 impegni: Chiamare la mamma, domani alle 8:00; Dentista, domani alle 10:00."]
    files = [{"title": f"foto{n}.jpg", "subtitle": "Immagini › Mare"} for n in range(6)]
    assert context.read_rows([{"type": "list", "items": files}]) == "foto0.jpg; foto1.jpg; foto2.jpg; foto3.jpg; e altri 2."
    assert context.read_rows([]) == ""


def test_a_noise_is_not_a_question_for_the_ai(talk):
    from mingo.understanding import context

    talk.say("Sea.", "che ore sono")
    talk.voice_turn()
    talk.over()
    assert talk.aloud == ["Non ho capito bene. Puoi ripetere?", "Ecco: che ore sono."] and talk.did == ["che ore sono"]
    assert all(context.noise(w) for w in ("Sea", "Uh.", "Але сей", "Yeah"))
    assert not any(context.noise(w) for w in ("Che ore sono?", "Meteo", "Perché è così?", "Müller chi era"))


def test_yes_and_no_as_they_are_said():
    from mingo.understanding.context import AGREES, REFUSES
    from mingo.understanding.router import normalize

    for words in ("Sì.", "Sì, grazie.", "Ok!", "Va bene.", "Eh sì", "Certo, vai pure.", "D'accordo.", "Sì, sì, fallo.", "Mingo, sì", "Certo."):
        assert AGREES.fullmatch(normalize(words)) and not REFUSES.fullmatch(normalize(words)), words
    for words in ("No.", "No, grazie.", "No no", "Lascia stare.", "Ma no, lascia perdere", "Non serve, grazie", "No, aspetta", "Meglio di no."):
        assert REFUSES.fullmatch(normalize(words)) and not AGREES.fullmatch(normalize(words)), words
    for words in ("Grazie.", "sì ma domani", "no, alle sei", "spegni il pc", "va bene la pizza", "certo che piove", "dai", "noleggio auto", "simona"):
        assert not AGREES.fullmatch(normalize(words)) and not REFUSES.fullmatch(normalize(words)), words


def test_a_thanks_is_no_yes(talk):
    """«Ho trovato 4 file doppi.» › «Ok, perfetto»: the files went away. It asked nothing."""
    from mingo.core.answer import btn, reply

    talk.answers["trova i doppioni"] = reply("Ho trovato 4 file doppi.", {"type": "buttons", "buttons": [btn("Mettili da parte", "aside", style="primary")]})
    for thanks in ("Ok, perfetto.", "Va bene, grazie."):
        talk.say("trova i doppioni")
        talk.voice_turn()
        talk.say(thanks)
        talk.voice_turn()
        talk.over()
        assert not talk.done, thanks
    talk.say("trova i doppioni")
    talk.voice_turn()
    talk.say("Sì, fallo.")
    talk.voice_turn()
    talk.over()
    assert talk.done == [("aside", {})]


def test_after_something_done_it_does_not_listen(talk):
    """«Trascrivi la lezione» › «Ascolto il microfono…» [Ferma]: it answered «Non ho capito» to the teacher, in the classroom."""
    from mingo.core.answer import btn, reply

    talk.answers["trascrivi la lezione"] = reply("Ascolto il microfono e scrivo tutto.", {"type": "buttons", "buttons": [
        btn("Ferma", "live_stop", style="primary")]}, kind="ok")
    talk.say("trascrivi la lezione", "Buongiorno a tutti.")
    talk.voice_turn()
    talk.over()
    assert talk.did == ["trascrivi la lezione"] and talk.aloud == ["Ascolto il microfono e scrivo tutto."] and not talk.done
    assert talk.island_view()["buttons"] == ["Ferma"]


def test_a_yes_hours_later_is_for_nothing(talk, monkeypatch):
    from mingo.core import assistant

    talk.answers["spegni il pc"] = talk.shut_down
    talk.handle("spegni il pc")
    talk.waiting["at"] -= assistant.ASKED_MINUTES * 60 + 1
    talk.handle("vai")
    assert not talk.done
    talk.handle("spegni il pc")
    talk.handle("vai")
    assert talk.done == [("off", {"n": 1})]


def test_the_question_at_the_end_is_said_too(talk):
    """The oral exam: «Quasi. …», and then the next question, on another line."""
    from mingo.core.assistant import spoken

    exam = ("Quasi. Il Sole dà alla pianta l'energia, ma lo zucchero la pianta lo fa con l'acqua e l'aria. Rileggi il capitolo.\n\n"
            "**Domanda 2:** Da dove prende l'acqua?")
    said = "Quasi. Il Sole dà alla pianta l'energia, ma lo zucchero la pianta lo fa con l'acqua e l'aria. Domanda 2: Da dove prende l'acqua?"
    assert spoken(exam) == said
    talk.say_aloud(exam)
    talk.over()
    assert talk.aloud == [said]
    talk.say_aloud("Segnato in agenda: **Dentista**, domani alle 10:00.")
    assert talk.island_view()["text"] == "Segnato in agenda: Dentista, domani alle 10:00."
    assert talk.island_view()["more"] is False  # nothing else to read


def test_the_answer_may_be_another_request_or_a_no(talk):
    talk.answers["spegni il pc"] = talk.shut_down
    talk.say("spegni il pc", "no aspetta")
    talk.voice_turn()
    talk.over()
    assert not talk.done and talk.aloud[-1].startswith("Va bene") and not talk.waiting
    talk.answers["in che formato"] = talk.which
    talk.say("in che formato", "sì", "no", "che ore sono")
    talk.voice_turn()
    talk.over()
    assert talk.did[-1] == "sì" and not talk.done  # «Word o PDF?» › «sì» says nothing
    talk.words.clear()
    talk.island_ask("a", "Ho creato «spesa.txt».", "", talk.which["blocks"][0]["buttons"][:1])  # it asks nothing: «ok» is no button
    talk.hear("ok", True)
    talk.over()
    assert talk.did[-1] == "ok" and not talk.done


def test_without_a_question_mark_too(talk):
    """«Per il meteo mi serve la città. Dimmi dove abiti»: what it asked is in the answer's `ask`."""
    from mingo.core.answer import reply

    talk.answers["che tempo fa"] = {**reply("Per il meteo mi serve la città."), "ask": {"action": "weather_in"}}
    talk.say("che tempo fa")
    talk.voice_turn()
    talk.over()
    assert len(talk.waits) == 2


def test_the_ear_listens_when_it_is_open(talk, monkeypatch):
    expected = []
    monkeypatch.setattr(talk, "tool", lambda name: {"expect": lambda core, seconds: expected.append(seconds) or True}.get(name))
    monkeypatch.setattr(talk, "listen", lambda **how: pytest.fail("the ear is open: no other microphone"))
    talk.answers["spegni il pc"] = talk.shut_down
    talk.hear("spegni il pc", True)
    _until(lambda: talk.by_ear)
    assert expected == [7] and talk.island_view()["text"] == "Spengo il PC tra un minuto?"
    assert talk.island_view()["tail"] == "Ti ascolto…" and talk.island_view()["buttons"] == ["Sì, spegni"]
    talk.hear("sì vai", False)
    assert talk.island_view()["tail"] == "«sì vai»"
    talk.hear("sì vai", True)
    talk.over()
    assert talk.done == [("off", {"n": 1})]


def _until(true, seconds=5):
    import time

    end = time.time() + seconds
    while not true() and time.time() < end:
        time.sleep(0.005)
    assert true()


def test_a_button_pressed_in_the_island_answers_there(talk, monkeypatch):
    """No chat: the answer of the button is written and read in the same place, and the microphone that was open closes."""
    import threading

    listening, closed = threading.Event(), threading.Event()

    def listen(quick=False, wait=None):
        if wait is None:
            return {"text": "spegni il pc"}
        listening.set()
        closed.wait(5)
        return {"cancelled": True}
    monkeypatch.setattr(talk, "listen", listen)
    monkeypatch.setattr(talk.recorder, "cancel", closed.set)
    talk.answers["spegni il pc"] = talk.shut_down
    talk.voice_turn()
    assert listening.wait(5)
    talk.island_press("answer", 0)
    talk.over()
    assert talk.done == [("off", {"n": 1})] and talk.aloud[-1] == "Fatto: off."
    assert talk.island_view()["text"] == "Fatto: off." and talk.island_question is None


def test_square_while_it_reads_and_it_does_not_listen(talk, monkeypatch):
    reading = []
    monkeypatch.setattr(talk.speaker, "say", reading.append)
    monkeypatch.setattr(talk.speaker, "speaking", lambda: bool(reading))
    monkeypatch.setattr(talk.speaker, "stop", reading.clear)
    talk.answers["spegni il pc"] = talk.shut_down
    talk.say("spegni il pc", "sì")
    talk.voice_turn()
    assert talk.visual_view()["reading"] is True
    _island_ops(talk)("cancel")
    talk.over()
    assert talk.waits == [None] and not talk.done
    assert talk.island_view()["buttons"] == ["Sì, spegni"]  # still there to be pressed


def test_yes_and_no_said_answer_the_question_in_the_island(talk):
    """The appointment heard in the room («Segno in agenda: …?»): said with «Hey Mingo», or once Mingo expects it."""
    from mingo.core.answer import btn

    buttons = [btn("Sì", "overheard_yes", {"id": "a"}, "primary"), btn("No", "overheard_no", {"id": "a"})]
    for words, ran in (("Sì, grazie.", "overheard_yes"), ("no", "overheard_no")):
        talk.island_ask("a", "Segno in agenda: Incontro,", "domani alle 17:00?", buttons)
        talk.hear(words, True)
        talk.over()
        assert talk.done.pop() == (ran, {"id": "a"}) and not talk.did
    talk.island_ask("a", "Segno in agenda: Incontro,", "domani alle 17:00?", buttons)
    talk.island_question["until"] = 1.0  # not there any more
    talk.hear("sì", True)
    talk.over()
    assert not talk.done and not talk.did and talk.aloud[-1] == "Non ho capito bene. Puoi ripetere?"  # yes to what?


def test_a_button_that_needs_to_be_sure_is_left_to_the_chat(talk):
    from mingo.core.answer import btn
    from mingo.core.assistant import island_buttons

    sure = btn("Riavvia adesso", "power", {}, "primary", confirm="Riavvio il PC adesso?")
    undo, more = btn("Annulla", "undo"), btn("Apri il file", "open", {}, "primary")
    assert island_buttons([{"type": "buttons", "buttons": [sure]}]) == []
    assert island_buttons([{"type": "buttons", "buttons": [undo]}]) == [undo]
    assert island_buttons([{"type": "buttons", "buttons": [undo, more, btn("Correggi", "fix")]}]) == [more]
    assert island_buttons([{"type": "list", "items": [{"title": "a.pdf", "buttons": [more]}]}]) == []
    talk.say_aloud("Serve un riavvio.", "warn", [{"type": "buttons", "buttons": [sure]}])
    assert talk.island_view()["more"] and "buttons" not in talk.island_view()


def test_a_no_pressed_with_nothing_to_say_says_nothing(talk, monkeypatch):
    """The question about an appointment, asked aloud to who is alone: its «No» has an empty answer."""
    monkeypatch.setattr(talk, "act", lambda name, args: {"text": "", "blocks": [], "silent": True})
    talk.island_ask("a", "Segno in agenda: Incontro,", "domani alle 17:00?", talk.which["blocks"][0]["buttons"], voice=True)
    talk.island_press("a", 1)
    assert not talk.aloud and talk.island_view() == {"text": "", "kind": "idle", "busy": False}


def test_a_file_being_read_is_not_talked_over(talk, monkeypatch):
    from mingo.core.answer import reply

    monkeypatch.setattr(talk.speaker, "speaking", lambda: True)
    talk.answers["leggimi la ricetta"] = reply("Ecco «ricetta.docx».\n\nPrendi due uova.") | {"silent": True}
    talk.say("leggimi la ricetta")
    talk.voice_turn()
    assert not talk.aloud and talk.island_view()["text"] == "Ecco «ricetta.docx»." and talk.visual_view()["reading"]
    talk.island_message = None
    assert talk.island_view()["text"] == "Leggo ad alta voce…"  # and ■ to make it stop, until the end


def test_only_two_pictures_while_it_pulses(monkeypatch):
    widget, drawn = n.NativeIsland.__new__(n.NativeIsland), []
    monkeypatch.setattr(n, "render", lambda state, scale, real=n.render: drawn.append(state["pulse"]) or real(state, scale))
    widget.state = {"kind": "think", "text": "«che ore sono»", "tail": "Ci penso…", "voice": True}
    frames = []
    for pulse in (1.0, 0.7, 0.3, 0.0, 0.3, 0.7):
        widget.state["pulse"] = pulse
        frames.append(widget._picture(1.0).tobytes())
    assert drawn == [1.0, 0.0] and len(set(frames)) == 4 and frames[1] == frames[5]
    widget.state["text"] = "«che ora è»"
    assert widget._picture(1.0).tobytes() not in frames


def test_hey_mingo_is_answered_over_the_open_chat(monkeypatch):
    raised = []
    monkeypatch.setattr(n, "user32", type("user32", (), {"SetWindowPos": lambda *a: raised.append(a)}), raising=False)
    widget = n.NativeIsland.__new__(n.NativeIsland)
    widget._anchor, widget._press, widget.hwnd = (500, 6), None, 1
    widget.allowed, widget.clear, widget.visible, widget._animating = False, True, True, True
    widget._target, widget._wanted_at = 0.0, 0.0
    widget._autohide, widget._mouse_wants_it = (lambda: True), (lambda: False)
    widget.state = {"kind": "mic", "text": "«che ore sono»"}
    widget._decide()
    assert widget._target == 0 and not raised  # the chat's own microphone: it is all in the chat
    widget.state["voice"] = True
    widget._decide()
    assert widget._target == 1 and len(raised) == 1
    widget.clear, widget._wanted_at = False, 0.0  # a film in full screen
    widget._decide()
    assert widget._target == 0


# ---- «signore» ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("text, said", [
    ("Fatto.", "Fatto, signore."),
    ("Sono le cinque e dieci.", "Sono le cinque e dieci, signore."),
    ("In quale cartella?", "In quale cartella, signore?"),
    ("Ciao! Sono qui.", "Ciao, signore! Sono qui."),
    ("Domani a Padova piove tutto il giorno, tra 4 e 9 gradi.", "Signore, domani a Padova piove tutto il giorno, tra 4 e 9 gradi."),
    ("L'ultima cosa che posso annullare è quella di ieri sera.", "Signore, l'ultima cosa che posso annullare è quella di ieri sera."),
    # a name keeps its capital letter: the title goes at the end
    ("Garibaldi è stato un generale e un patriota italiano dell'Ottocento.",
     "Garibaldi è stato un generale e un patriota italiano dell'Ottocento, signore."),
    ("Ho creato «spesa.txt».", "Ho creato «spesa.txt», signore."),
    ("«Il signor. Rossi» è pronto. Lo apro?", "«Il signor. Rossi» è pronto, signore. Lo apro?"),
    ("Ho trovato 3 file: a.pdf, b.pdf e c.pdf.", "Ho trovato 3 file, signore: a.pdf, b.pdf e c.pdf."),
    ("Sono le 17:05.", "Sono le 17:05, signore."),
    ("Ti aspetta il dott. Rossi. Buona fortuna!", "Ti aspetta il dott. Rossi, signore. Buona fortuna!"),
    ("Ecco i file\n- a.pdf\n- b.pdf", "Ecco i file, signore\n- a.pdf\n- b.pdf"),
    ("1. Apri le impostazioni. 2. Premi Audio.", "1. Apri le impostazioni, signore. 2. Premi Audio."),
    ("Certo, signore. Lo apro.", "Certo, signore. Lo apro."),  # never twice
    ("Ok, domani alle 9:00 ti ricordo: chiamare Luca.", "Ok, signore, domani alle 9:00 ti ricordo: chiamare Luca."),
    ("Va bene, da adesso parlo con la voce di Fabio, brillante.", "Va bene, signore, da adesso parlo con la voce di Fabio, brillante."),
    ("", ""), ("…", "…"),
])
def test_signore_where_a_butler_puts_it(text, said):
    from mingo.core.answer import titled

    assert titled(text, "signore") == said
    assert titled(text, "") == text


def test_every_answer_said_has_its_signore(talk):
    from mingo.core.answer import reply

    talk.answers["che ore sono"] = reply("Sono le cinque e dieci.")
    talk.settings.appearance = {}  # nobody ever chose: «signore»
    talk.say("che ore sono")
    talk.voice_turn()
    assert talk.aloud == ["Sono le cinque e dieci, signore."] and talk.island_view()["text"] == talk.aloud[0]
    assert talk.act_last_answer()["text"].endswith("Sono le cinque e dieci.")  # not in the chat
    talk.set_appearance({**talk.settings.appearance, "call_me": "signora Anna"})
    talk.say("che ore sono")
    talk.voice_turn()
    assert talk.aloud[-1] == "Sono le cinque e dieci, signora Anna."
    talk.set_appearance({**talk.settings.appearance, "call_me": ""})
    talk.say("che ore sono")
    talk.voice_turn()
    assert talk.aloud[-1] == "Sono le cinque e dieci." and talk.sir("") == ""


def test_how_to_be_called_is_said_in_words():
    from mingo.core.assistant import Assistant
    from mingo.understanding.router import route

    a = Assistant()
    a.set_appearance({"user_name": "Pietro", "color": "mint"})
    assert "signore" in a.handle("come mi chiami?")["text"]
    for words, name in (("Chiamami Anna.", "Anna"), ("Mingo, chiamami signora per favore", "signora"), ("chiamami Grazia", "Grazia"),
                        ("non chiamarmi signore, sono una signora", "signora"), ("non chiamarmi più signore", "")):
        a.handle(words)
        assert a.sir("") == name, words
    assert a.settings.appearance["user_name"] == "Pietro" and a.settings.appearance["color"] == "mint"
    for words in ("chiamami un taxi", "chiamami domani alle cinque", "chiamami Anna al telefono", "chiama Anna", "mi chiamo Marco",
                  "chiamami Uber", "chiamami più tardi", "non chiamarmi", "sono una signora di 70 anni e non capisco il computer"):
        intent = route(words)
        assert not intent or intent.name != "call_me", words


def test_an_offer_pressed_in_silence_has_its_whole_answer_in_the_chat(talk, monkeypatch):
    """«La stampante non va.» Vuoi che ci guardi io?» › «Sì»: several steps and buttons, the island shows only the first."""
    from mingo.core.answer import btn, checks, reply

    buttons = {"type": "buttons", "buttons": [btn("Svuota la coda", "queue", style="primary"), btn("Stampanti", "printers")]}
    done = reply("Ci sono stampe bloccate in coda.\n\nPrima spegni la stampante.\n\nPoi riprova.", checks([(False, "HP: 3 in coda")]), buttons)
    monkeypatch.setattr(talk, "act", lambda name, args: done)
    offer = [btn("Sì", "fix_pc"), btn("No", "nothing")]
    talk.island_ask("a", "«La stampante non va.» Vuoi che ci guardi io?", "", offer)
    talk.island_press("a", 0)
    view = talk.island_view()
    assert view["text"] == "Ci sono stampe bloccate in coda. Poi riprova." and view["more"] and view["buttons"] == ["Svuota la coda"]
    assert talk.act_last_answer()["text"] == done["text"] and talk.act_last_answer()["blocks"] == done["blocks"] and not talk.aloud
    done = reply("Segnato in agenda: **Incontro**, domani alle 17:00.", {"type": "buttons", "buttons": [btn("Annulla", "undo")]})
    talk.island_ask("b", "Segno in agenda: Incontro,", "domani alle 17:00?", offer)
    talk.island_press("b", 0)
    assert talk.island_view()["more"] is False  # it is all there
