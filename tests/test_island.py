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
    a.recorder.active = False
    view = a.island_view()
    assert view["kind"] == "think" and view["text"] == "Ci penso…"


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
