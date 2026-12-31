import time
from pathlib import Path

import pytest
from PIL import Image

from mingo.desktop import appearance
from mingo.core.assistant import Assistant
from mingo.core.config import Settings
from mingo.desktop import island_native as island


def test_preferences_survive_restart_without_changing_operational_settings():
    assistant = Assistant()
    before = (assistant.settings.jobs.copy(), assistant.settings.profile, assistant.settings.island_autohide)
    saved = assistant.set_appearance({"user_name": "  Pietro  ", "assistant_name": "Mimmo", "color": "mint",
                                      "theme": "light", "size": "large", "animations": False})
    restored = Settings.load()
    assert restored.appearance == saved
    assert saved["user_name"] == "Pietro"
    assert (restored.jobs, restored.profile, restored.island_autohide) == before


@pytest.mark.parametrize("bad", [{"theme": "other"}, {"animations": "false"}, {"color": []},
                                 {"user_name": 123}, {"jobs": {}}, []])
def test_malformed_preferences_do_not_replace_saved_values(bad):
    a = Assistant()
    saved = a.set_appearance({"user_name": "Pietro"})
    with pytest.raises(ValueError):
        a.set_appearance(bad)
    assert a.settings.appearance == saved


def test_visual_activity_follows_real_router_and_reverts_to_idle(monkeypatch):
    a = Assistant()
    called = []
    answer = {"text": "unchanged", "blocks": []}
    def search(**args):
        called.append(args)
        assert a.visual_view()["skin"] == "search"
        return answer
    from mingo.packages import files  # find_file lives in the files package
    monkeypatch.setattr(files, "do_find_file", lambda core, **args: search(**args))
    assert a.handle("trova la bolletta") is answer
    assert len(called) == 1
    assert a.visual_view()["skin"] == "search"
    now = time.monotonic()
    monkeypatch.setattr(appearance.time, "monotonic", lambda: now + appearance.SKIN_LINGER_SECONDS - 1)
    assert a.visual_view()["skin"] == "search"
    monkeypatch.setattr(appearance.time, "monotonic", lambda: now + 21)
    assert a.visual_view()["skin"] == "idle"


def test_nested_activity_and_exception_do_not_leave_a_busy_skin(monkeypatch):
    activity = appearance.Activity()
    with activity.show("find_file"):
        with pytest.raises(RuntimeError):
            with activity.show("check_url"):
                assert activity.current() == "security"
                raise RuntimeError("failed operation")
        assert activity.current() == "search"
    now = time.monotonic()
    monkeypatch.setattr(appearance.time, "monotonic", lambda: now + 21)
    assert activity.current() == "idle"


def test_costume_stays_for_the_entire_operation_then_a_few_seconds(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(appearance.time, "monotonic", lambda: now[0])
    activity = appearance.Activity()
    with activity.show("organize"):
        now[0] += 120
        assert activity.current() == "organize"
    now[0] += appearance.SKIN_LINGER_SECONDS - 0.1
    assert activity.current() == "organize"
    now[0] += 0.1
    assert activity.current() == "idle"


def test_next_action_changes_costume_immediately_without_replaying_old_ones(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(appearance.time, "monotonic", lambda: now[0])
    activity = appearance.Activity()
    with activity.show("find_file"):
        pass
    now[0] += 2
    with activity.show("check_url"):
        assert activity.current() == "security"
    now[0] += appearance.SKIN_LINGER_SECONDS - 1
    with activity.show("greeting"):
        assert activity.current() == "security"
    now[0] += 1
    assert activity.current() == "idle"


def test_all_skin_assets_are_transparent_and_ship_with_the_ui():
    root = island.UI / "skins"
    for name in appearance.SKINS.values():
        with Image.open(root / (name + "_mingo.webp")) as im:
            assert im.mode == "RGBA"
            assert im.getchannel("A").getextrema() == (0, 255)
            assert max(im.size) <= 384


@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("size", ["small", "medium", "large"])
def test_native_skin_and_palette_keep_hit_targets_and_transparent_corners(theme, size):
    state = {"text": "", "skin": "search", "appearance": {"color": "blue", "theme": theme, "size": size}}
    img = island.render(state, 1.5)
    assert img.getpixel((0, 0))[3] == 0
    assert island.hit(state, 57, 15) == "talk"
    assert img.tobytes() != island.render({"text": ""}, 1.5).tobytes()


def test_disabling_motion_also_stops_native_gaze():
    state = {"appearance": {"animations": False}}
    assert island.render({**state, "gaze": (0, 0)}).tobytes() == island.render({**state, "gaze": (4, 4)}).tobytes()


def test_native_costume_change_finishes_and_can_be_interrupted_without_a_flash(monkeypatch):
    from types import SimpleNamespace

    now = [100.0]
    monkeypatch.setattr(island.time, "monotonic", lambda: now[0])
    timers = []
    monkeypatch.setattr(island, "user32", SimpleNamespace(
        SetTimer=lambda *args: timers.append(("start", args[1])),
        KillTimer=lambda *args: timers.append(("stop", args[1]))), raising=False)
    widget = island.NativeIsland.__new__(island.NativeIsland)
    widget.state = {"text": "", "gaze": (2, 2)}
    widget.allowed = widget.visible = True
    widget._animating = False
    widget.hwnd = 1
    widget._draw = lambda: None
    before = island.render(widget.state).tobytes()
    widget._show_skin("search")
    assert island.render(widget.state).tobytes() == before
    assert ("start", 3) in timers
    now[0] += 0.5
    widget._animate_skin()
    midway = island.render(widget.state).tobytes()
    widget._show_skin("security")
    assert island.render(widget.state).tobytes() == midway
    now[0] += widget.state["costume_change"]["duration"] + 0.01
    widget._animate_skin()
    assert "skin_from" not in widget.state
    assert island.render(widget.state).tobytes() == island.render({"skin": "security"}).tobytes()
    assert timers[-1] == ("stop", 3)
    widget._show_skin("idle")
    widget.state["appearance"] = {"animations": False}
    widget._animate_skin()
    assert "skin_from" not in widget.state
    assert island.render(widget.state).tobytes() == island.render({"appearance": {"animations": False}}).tobytes()


def test_costume_keeps_the_island_visible_but_respects_chat_and_fullscreen(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(island.time, "time", lambda: now[0])
    widget = island.NativeIsland.__new__(island.NativeIsland)
    widget.state = {"skin": "search", "text": ""}
    widget._anchor = (500, 6)
    widget.allowed = widget.visible = widget._animating = True
    widget._press = None
    widget._target, widget._wanted_at = 1.0, 0.0
    widget._autohide = lambda: True
    widget._mouse_wants_it = lambda: False
    widget._decide()
    assert widget._target == 1
    widget.allowed = False  # A fullscreen app or the chat still takes precedence.
    widget._decide()
    assert widget._target == 0
    widget.allowed = True
    now[0] += 21
    widget.state["skin"] = "idle"
    widget._decide()
    assert widget._target == 0
    widget.state.update(text="Scarico l'IA 12% di 2.400 MB", kind="download", quiet=True)
    widget._decide()
    assert widget._target == 0  # a download in the background does not keep it open (first run, 2026-12-03)
    widget.state["quiet"] = False
    widget._decide()
    assert widget._target == 1


def test_http_preferences_without_a_listening_socket():
    """Exercise the real HTTP handler, including auth and validation, using in-memory streams."""
    import io
    import json
    from types import SimpleNamespace
    from mingo.desktop.server import MingoServer

    srv = MingoServer.__new__(MingoServer)
    srv.port, srv.token, srv.assistant = 8765, "test-token", Assistant()
    Handler = srv._handler_class()

    class Connection:
        def __init__(self, message):
            self.input, self.output = io.BytesIO(message), bytearray()
        def makefile(self, *args):
            return self.input
        def sendall(self, data):
            self.output.extend(data)

    def call(path, data=None, authorized=True):
        body = b"" if data is None else json.dumps(data).encode()
        lines = [f"{'GET' if data is None else 'POST'} {path} HTTP/1.0", "Host: 127.0.0.1:8765", f"Content-Length: {len(body)}"]
        if authorized:
            lines.append("X-Mingo-Token: test-token")
        connection = Connection(("\r\n".join(lines) + "\r\n\r\n").encode() + body)
        Handler(connection, ("127.0.0.1", 1), SimpleNamespace())
        headers, raw = bytes(connection.output).split(b"\r\n\r\n", 1)
        return int(headers.split()[1]), json.loads(raw)

    assert call('/api/appearance', authorized=False)[0] == 401
    assert call('/api/appearance', {'color': 'mint'}, authorized=False)[0] == 401
    status, prefs = call('/api/appearance', {'user_name': '<b>Pietro</b>', 'color': 'mint'})
    assert status == 200 and prefs['color'] == 'mint'
    assert call('/api/appearance')[1] == prefs
    assert call('/api/island')[1]['appearance'] == prefs
    assert call('/api/appearance', {'animations': 'false'})[0] == 400
    assert call('/api/appearance')[1] == prefs
