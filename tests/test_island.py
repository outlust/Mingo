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

    def transcribe(wav, **kw):
        assert kw["live"] and voice.wav_seconds(wav) > 1
        guesses.append(wav)
        if len(guesses) == 2:
            heard.set()  # send pressed: no more guesses
        return "metti in ordine il desktop" if len(guesses) == 1 else "metti in ordine il desktop e poi apri la cartella dei compiti"
    monkeypatch.setattr(a.whisper, "transcribe", transcribe)
    monkeypatch.setattr(Assistant, "LIVE_WORDS_MAX_SECONDS", 99)
    a._live_words(heard)
    assert len(guesses) == 2 and a.voice_words == "metti in ordine il desktop"  # the late guess is not shown
    assert a.island_view()["text"] == "«metti in ordine il desktop»"
    a.voice_words = "metti in ordine il desktop e poi apri la cartella dei compiti"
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


def test_while_talking_there_is_send_and_cancel():
    """Talking to the island: the paper plane sends what you said, ■ next to it throws it away."""
    talking = {"text": "Ti ascolto…", "kind": "mic", "busy": True, "voice": True}
    box = n.layout(talking)
    assert "cancel" in box and box["cancel"][2] <= box["talk"][0]
    for name in ("cancel", "talk", "chat", "menu"):
        left, top, right, bottom = box[name]
        assert n.hit(talking, (left + right) / 2, (top + bottom) / 2) == name
    assert "cancel" not in n.layout({"text": ""}) and "cancel" not in n.layout({"text": "x", "kind": "mic"})
    n.render(talking, 1.5)


def test_the_island_view_offers_cancel_only_while_it_listens():
    from mingo.core.assistant import Assistant

    a = Assistant()
    a.voice_state = "listening"
    a.recorder.active = True
    assert a.island_view()["voice"] is True
    a.recorder.cancelled = True
    view = a.island_view()
    assert view["text"] == "Annullato." and not view.get("voice")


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
