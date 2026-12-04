"""«Importante», «Non ho capito» and the slide on screen, during a live transcription: they go on the phrase said
at that moment, in Mingo's copy and in your document, in its format."""
import array
import threading
import time
import zipfile
from types import SimpleNamespace

import pytest
from PIL import Image

from mingo.audio.live import LiveSession
from mingo.audio.voice import BLOCK
from mingo.core.assistant import Assistant
from mingo.packages import study
from mingo.packages.documents import writers
from mingo.tools import docfix

QUIET, VOICE = array.array("h", [20] * BLOCK).tobytes(), array.array("h", [4000] * BLOCK).tobytes()
# three phrases, the voice at 0.4-3.4 s, 4.2-7.2 s and 8.0-11.0 s
LESSON = [QUIET] * 4 + ([VOICE] * 30 + [QUIET] * 8) * 3
SAID = ["Prima frase.", "Seconda frase.", "Terza frase."]


class FakeWhisper:
    def __init__(self, said):
        self.said = list(said)

    def transcribe(self, wav, prompt="", raw=False):
        return self.said.pop(0)


class Recorder:
    name, kind, path = "appunti.md", "markdown", None

    def __init__(self):
        self.calls = []

    def begin(self, heading, note):
        pass

    def line(self, stamp, text, who="", marks=()):
        self.calls.append(("line", stamp, text, tuple(marks)))

    def mark(self, stamp, kind):
        self.calls.append(("mark", stamp, kind))

    def picture(self, stamp, path):
        self.calls.append(("picture", stamp, path.name))

    def end(self, note):
        pass

    def close(self):
        pass


def _lesson(tmp_path, actions):
    """The lesson, with `actions` {block number: f(session)} done by the listener while the audio goes by."""
    holder, ended = {}, threading.Event()

    def blocks(stop):
        for i, block in enumerate(LESSON):
            if i in actions:
                actions[i](holder["s"])
            yield block
    w = Recorder()
    session = LiveSession(lambda: FakeWhisper.one, "mic", "Storia", tmp_path, lambda t, x: None,
                          lambda s, r: ended.set(), blocks=blocks, writer=w)
    FakeWhisper.one = FakeWhisper(SAID)
    holder["s"] = session
    session.start()
    assert ended.wait(5)
    return session, w


def _after_written(n):
    """Waits for the transcription to have written n phrases: the mark comes after, as when you react late."""
    def wait(session):
        deadline = time.time() + 3
        while len(session.lines) < n and time.time() < deadline:
            time.sleep(0.01)
    return wait


def test_a_mark_goes_on_the_phrase_being_said(tmp_path):
    session, w = _lesson(tmp_path, {60: lambda s: s.mark("important", when=6.0)})
    assert ("line", "00:04", "Seconda frase.", ("important",)) in w.calls
    assert ("line", "00:00", "Prima frase.", ()) in w.calls  # not the phrase written before it
    assert "⭐ **[00:04]** Seconda frase." in session.path.read_text(encoding="utf-8")
    assert session.marks == [("important", pytest.approx(4.2), "Seconda frase.")]  # where the voice begins


def test_a_mark_on_a_phrase_already_written_goes_back_on_it(tmp_path):
    session, w = _lesson(tmp_path, {44: lambda s: (_after_written(1)(s), s.mark("unclear", when=3.0))})
    assert ("mark", "00:00", "unclear") in w.calls
    assert "❓ **[00:00]** Prima frase." in session.path.read_text(encoding="utf-8")


def test_a_mark_in_the_pause_after_a_phrase_is_about_that_phrase(tmp_path):
    def blocks_with_pause():
        return [QUIET] * 4 + [VOICE] * 30 + [QUIET] * 80 + [VOICE] * 30 + [QUIET] * 50
    ended, w = threading.Event(), Recorder()
    holder = {}

    def blocks(stop):
        for i, block in enumerate(blocks_with_pause()):
            if i == 70:  # 3.6 s after the first phrase ended, the next one 4 s away: still about the first
                holder["s"].mark("important", when=7.0)
            yield block
    session = LiveSession(lambda: whisper, "mic", "Storia", tmp_path, lambda t, x: None, lambda s, r: ended.set(),
                          blocks=blocks, writer=w)
    whisper = FakeWhisper(["Prima frase.", "Dopo la pausa."])
    holder["s"] = session
    session.start()
    assert ended.wait(5)
    assert [k for k, _, text in session.marks] == ["important"] and session.marks[0][2] == "Prima frase."


def test_marks_never_pressed_out_of_a_transcription():
    a = Assistant()
    r = a.act("live_mark", {"kind": "important"})
    assert r["text"].startswith("Non sto trascrivendo niente")


def test_the_picture_goes_after_the_phrase_of_its_moment(tmp_path):
    shot = tmp_path / "slide 00.06.png"
    Image.new("RGB", (40, 30), "white").save(shot)
    session, w = _lesson(tmp_path, {60: lambda s: s.add_picture(shot, when=6.0)})
    names = [c[0] + ":" + c[2] for c in w.calls]
    assert names == ["line:Prima frase.", "line:Seconda frase.", "picture:slide 00.06.png", "line:Terza frase."]
    copy = session.path.read_text(encoding="utf-8")
    assert "**[00:06]** ![Slide delle 00:06](slide%2000.06.png)" in copy
    assert copy.index("Seconda frase.") < copy.index("![Slide") < copy.index("Terza frase.")


# ---- the writers -------------------------------------------------------------------------------------------

def _still(path):
    import os
    old = time.time() - 60
    os.utime(path, (old, old))


def test_markdown_and_text_files_show_the_marks(tmp_path):
    md, txt = tmp_path / "a.md", tmp_path / "a.txt"
    for p in (md, txt):
        p.write_text("Note\n", encoding="utf-8")
        _still(p)
    m, t = writers.TextFileWriter(md), writers.TextFileWriter(txt)
    m.line("00:05", "Questa è da sapere.", marks=["important"])
    t.line("00:05", "Questa non l'ho capita.", "Altri", marks=["unclear"])
    assert "⭐ **[00:05]** Questa è da sapere." in md.read_text(encoding="utf-8")
    assert "(?) [00:05] Altri: Questa non l'ho capita." in txt.read_text(encoding="utf-8")


def test_a_mark_afterwards_in_a_text_file(tmp_path):
    path = tmp_path / "a.md"
    path.write_text("Note\n", encoding="utf-8")
    _still(path)
    w = writers.TextFileWriter(path)
    w.line("00:05", "Prima.")
    w.line("00:09", "Seconda.")
    w.mark("00:05", "unclear")  # nobody touched the file since: the sign goes in front of the line
    assert "❓ **[00:05]** Prima." in path.read_text(encoding="utf-8")
    path.write_text(path.read_text(encoding="utf-8") + "\nscritto da te\n", encoding="utf-8")
    _still(path)
    w.mark("00:09", "important")  # you wrote in it: a short line under it instead
    body = path.read_text(encoding="utf-8")
    assert "**[00:09]** Seconda." in body and body.rstrip().endswith("⭐ *Importante: la frase delle 00:09*")


def test_a_picture_in_markdown_goes_next_to_the_note_and_in_text_as_a_path(tmp_path):
    shot = tmp_path / "slide 01.02.png"
    Image.new("RGB", (40, 30), "white").save(shot)
    md = tmp_path / "Storia.md"
    md.write_text("# Storia\n", encoding="utf-8")
    _still(md)
    writers.TextFileWriter(md).picture("01:02", shot)
    assert (tmp_path / "Storia - immagini" / "slide 01.02.png").is_file()
    assert "![Slide delle 01:02](Storia%20-%20immagini/slide%2001.02.png)" in md.read_text(encoding="utf-8")
    txt = tmp_path / "Storia.txt"
    txt.write_text("x\n", encoding="utf-8")
    _still(txt)
    writers.TextFileWriter(txt).picture("01:02", shot)
    assert f"[01:02] Foto della slide: {shot}" in txt.read_text(encoding="utf-8")


def test_a_closed_word_file_gets_marks_and_the_picture_inside(tmp_path):
    path = tmp_path / "lezione.docx"
    path.write_bytes(docfix.minimal_docx(["Testo di prima."]))
    shot = tmp_path / "slide.png"
    Image.new("RGB", (960, 540), "white").save(shot)
    w = writers.DocxFileWriter(path)
    w.line("00:05", "Importante questa.", marks=["important"])
    w.line("00:09", "Questa no.")
    w.mark("00:09", "unclear")
    w.picture("00:10", shot)
    w.picture("00:20", shot)
    assert docfix.docx_paragraphs(path)[1:4] == ["⭐ [00:05] Importante questa.", "❓ [00:09] Questa no.", "[00:10] "]
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode()
        rels = z.read("word/_rels/document.xml.rels").decode()
        types = z.read("[Content_Types].xml").decode()
        assert {"word/media/mingo-1.png", "word/media/mingo-2.png"} <= set(z.namelist())
    assert '<w:highlight w:val="yellow"/>' in xml
    assert 'r:embed="rIdMingo1"' in xml and 'Target="media/mingo-2.png"' in rels
    assert types.count('Extension="png"') == 1
    assert '<wp:docPr id="1" ' in xml and '<wp:docPr id="2" ' in xml
    assert 'cx="5486400" cy="3086100"' in xml  # 960x540 at 96 dpi is wider than the page: 6 inches wide


# ---- in Studio -----------------------------------------------------------------------------------------------

@pytest.fixture
def mingo():
    a = Assistant()
    yield a
    study.state(a)["live"] = None


def test_the_buttons_and_keys_mark_and_say_so(mingo, tmp_path):
    marked = []
    live = SimpleNamespace(mark=lambda kind: marked.append(kind) or True, elapsed=75.0, active=True)
    study.state(mingo)["live"] = live
    notes = []
    mingo.notify = lambda title, text: notes.append(text)
    r = mingo.act("live_mark", {"kind": "unclear", "from_key": True})
    assert r["silent"] and marked == ["unclear"]
    assert notes == ["❓ Segnato «Non ho capito» alle 01:15"]
    assert [e["text"] for e in mingo.events.since(0) if e["type"] == "live_note"] == notes


def test_the_slide_is_taken_from_the_window_you_looked_at_not_from_your_notes(mingo, tmp_path, monkeypatch):
    from mingo.desktop import winsys

    added = []
    live = SimpleNamespace(active=True, elapsed=62.0, target="appunti.docx", writer=SimpleNamespace(kind="word"),
                           picture_folder=lambda: tmp_path / "imm", add_picture=lambda p, w: added.append((p, w)))
    study.state(mingo)["live"] = live
    mingo.foreground = SimpleNamespace(history=[1, 2, 3])
    windows = {1: ("OpusApp", "appunti.docx - Word"), 2: ("Chrome_WidgetWin_1", "Lezione 4 - Slide - Brave"),
               3: ("Notepad", "x")}
    monkeypatch.setattr(winsys, "window_info", lambda h: windows.get(h))
    taken = []
    monkeypatch.setattr(winsys, "window_picture", lambda h: taken.append(h) or Image.new("RGB", (80, 60), "blue"))
    r = mingo.act("live_picture", {})
    assert r["silent"] and taken == [2]
    assert added == [(tmp_path / "imm" / "slide 01.02.png", 62.0)] and added[0][0].is_file()


def test_at_the_end_the_points_not_understood_can_be_explained(mingo, tmp_path, monkeypatch):
    path = tmp_path / "lezione.md"
    path.write_text("x", encoding="utf-8")
    lines = [(0.0, "Robespierre guida i giacobini."), (4.0, "Il Terrore inizia nel 1793."), (8.0, "Poi Termidoro.")]
    session = SimpleNamespace(title="Storia", path=path, lines=lines, text=lambda: " ".join(t for _, t in lines),
                              marks=[("unclear", 4.0, "Il Terrore inizia nel 1793."), ("important", 0.0, "x")],
                              pictures=[(5.0, path)], written=0, target="", writer=None)
    monkeypatch.setattr(mingo.llm, "status", lambda: {"state": "missing"})
    study._on_live_end(mingo, session, "")
    done = [e["reply"] for e in mingo.events.since(0) if e["type"] == "live_done"][-1]
    assert "1 punto importante (⭐), 1 punto da capire (❓) e 1 foto delle slide" in done["text"]
    assert study.state(mingo)["last_lesson"]["unclear"][0][:2] == ("00:04", "Il Terrore inizia nel 1793.")
    asked = []
    monkeypatch.setattr(mingo.llm, "status", lambda: {"state": "ready"})
    monkeypatch.setattr(mingo.llm, "chat", lambda system, prompt, **k: asked.append(prompt) or "Vuol dire che…")
    r = mingo.act("live_unclear", {})
    assert r["text"].startswith("**[00:04]** «Il Terrore inizia nel 1793.»\n\nVuol dire che…")
    assert "Robespierre guida i giacobini." in asked[0] and "Poi Termidoro." in asked[0]
