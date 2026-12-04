"""Desktop glow lifecycle without opening windows or touching the real desktop."""
from types import SimpleNamespace

import pytest

from mingo.desktop.screen_glow import GlowController, attach, edge_rects, render_edge


class Desktop:
    def __init__(self):
        self.area = ((0, 0, 1920, 1080), 1.0)
        self.motion = True
        self.frames = []
        self.hidden = 0
        self.interval = 0

    def monitor(self, hwnd):
        assert hwnd == 123
        return self.area

    def motion_allowed(self):
        return self.motion

    def present(self, area, phase, opacity):
        self.frames.append((area, phase, opacity))

    def hide(self):
        self.hidden += 1

    def timer(self, interval):
        self.interval = interval


def glow():
    desktop = Desktop()
    settings = SimpleNamespace(appearance={"animations": True})
    return GlowController(desktop, settings), desktop, settings


def test_opens_with_chat_and_finishes_closing_with_no_timer():
    g, d, _ = glow()
    assert not d.frames and d.interval == 0
    g.set_chat(True, 123, now=0)
    g.tick(now=1)
    assert d.frames[-1][2] == 1 and d.interval > 0
    g.set_chat(False, 0, now=2)
    g.tick(now=3)
    assert d.interval == 0 and g.alpha == 0


def test_rapid_reopening_cancels_pending_close():
    g, d, _ = glow()
    g.set_chat(True, 123, now=0)
    g.tick(now=1)
    g.set_chat(False, 0, now=2)
    g.tick(now=2.1)
    assert 0 < g.alpha < 1
    g.set_chat(True, 123, now=2.15)
    g.tick(now=4)
    assert g.alpha == 1 and d.interval > 0


@pytest.mark.parametrize("system", [False, True])
def test_reduced_motion_is_static_and_closes_immediately(system):
    g, d, settings = glow()
    if system:
        d.motion = False
    else:
        settings.appearance["animations"] = False
    g.set_chat(True, 123, now=0)
    count = len(d.frames)
    g.tick(now=5)
    assert len(d.frames) == count and g.alpha == 1
    g.set_chat(False, 0, now=6)
    assert g.alpha == 0 and d.interval == 0


def test_minimized_or_missing_monitor_hides_then_restores_without_old_frames():
    g, d, _ = glow()
    g.set_chat(True, 123, now=0)
    g.tick(now=1)
    d.area = None
    g.tick(now=2)
    assert g.alpha == 0 and d.hidden
    count = len(d.frames)
    g.tick(now=3)
    assert len(d.frames) == count
    d.area = ((-2560, -200, 0, 1240), 1.5)
    g.tick(now=4)
    g.tick(now=5)
    assert d.frames[-1][0] == d.area and g.alpha == 1


def test_monitor_switch_hides_old_edges_and_uses_new_bounds_and_dpi():
    g, d, _ = glow()
    g.set_chat(True, 123, now=0)
    g.tick(now=1)
    before = d.hidden
    d.area = ((1920, 0, 4080, 3840), 2.0)
    g.tick(now=2)
    g.tick(now=3)
    assert d.hidden > before and d.frames[-1][0] == d.area


def test_disabling_motion_mid_fade_settles_and_stops_drawing():
    g, d, settings = glow()
    g.set_chat(True, 123, now=0)
    g.tick(now=.2)
    settings.appearance["animations"] = False
    g.tick(now=.3)
    count = len(d.frames)
    g.tick(now=3)
    assert g.alpha == 1 and len(d.frames) == count
    g.close()
    assert d.interval == 0 and g.alpha == 0
    g.set_chat(True, 123, now=4)
    assert d.interval == 0


@pytest.mark.parametrize("bounds,scale", [((0, 0, 1920, 1080), 1), ((-3440, 0, 0, 1440), 1.25),
                                         ((0, -3840, 2160, 0), 2), ((0, 0, 5120, 1440), 1.5)])
def test_only_thin_edges_cover_the_monitor_and_never_its_center(bounds, scale):
    l, t, r, b = bounds
    rects = edge_rects(bounds, scale)
    for x, y, w, h in rects:
        assert l <= x < x+w <= r and t <= y < y+h <= b
        assert not (x <= (l+r)/2 < x+w and y <= (t+b)/2 < y+h)
    assert sum(w*h for _, _, w, h in rects) < (r-l)*(b-t)*.2


def test_light_is_pink_and_fades_to_transparent_inside_each_edge():
    a = render_edge(600, 32, 0)
    b = render_edge(600, 32, 4)
    assert a.size == (600, 32) and a.mode == "RGBA"
    assert a.tobytes() != b.tobytes()
    for x in (0, 300, 599):
        red, green, blue, alpha = a.getpixel((x, 0))
        assert red > blue > green and alpha > 80
        assert a.getpixel((x, 31))[3] == 0


def test_attachment_keeps_island_callback_and_cleans_up(monkeypatch):
    from mingo.desktop import screen_glow as module

    calls = []
    bar = SimpleNamespace(on_visible=lambda visible: calls.append(("island", visible)),
                          visible=False, _hwnd=lambda: 123)
    previous = bar.on_visible

    class Native:
        def __init__(self, settings): pass
        def set_chat(self, visible, hwnd=0): calls.append(("glow", visible, hwnd))
        def destroy(self): calls.append(("destroy",))

    monkeypatch.setattr(module.sys, "platform", "win32")
    monkeypatch.setattr(module, "NativeScreenGlow", Native)
    binding = attach(bar, None)
    calls.clear()
    bar.on_visible(True)
    bar.on_visible(False)
    assert calls == [("island", True), ("glow", True, 123), ("island", False), ("glow", False, 0)]
    binding.destroy()
    assert bar.on_visible is previous and calls[-1] == ("destroy",)


def test_native_animation_reuses_pictures_instead_of_repainting_pixels(monkeypatch):
    from mingo.desktop import screen_glow as module

    widget = module.NativeScreenGlow.__new__(module.NativeScreenGlow)
    widget.handles = [1, 2, 3, 4]
    widget._geometry = None
    widget._pictures = []
    widget._visible = True
    widget._free_surfaces = lambda: None
    frames = []
    widget._blit = lambda hwnd, image, x, y, alpha: frames.append((hwnd, id(image), alpha))
    area = ((0, 0, 1920, 1080), 1)
    widget.present(area, 0, 1)
    pictures = [frame[1] for frame in frames]
    def no_repaint(*args):
        raise AssertionError("animation must reuse existing bitmaps")
    monkeypatch.setattr(module, "render_edge", no_repaint)
    widget.present(area, 4, 1)
    assert [frame[1] for frame in frames[4:]] == pictures
    assert [frame[2] for frame in frames[:4]] != [frame[2] for frame in frames[4:]]
