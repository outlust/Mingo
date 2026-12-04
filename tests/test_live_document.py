"""The live transcription written into your own document: which one Mingo proposes, the date and time first, the
format of each kind of file, and the lesson never lost when the document goes away. Word itself is driven only on
Windows (packaging/windows_check.py does it for real); here the files on disk and the flow."""
import array
import os
import threading
import time
import zipfile
from pathlib import Path

import pytest

from mingo.audio.live import LiveSession, when_said
from mingo.audio.voice import BLOCK
from mingo.core.assistant import Assistant
from mingo.packages import documents, study
from mingo.packages.documents import office, textdocs, writers
from mingo.tools import docfix

HEADING = "Lezione di storia · mercoledì 2 dicembre 2026, ore 21:05"
NOTE = "Trascrizione dal vivo di Mingo (microfono): può contenere errori di ascolto."


def _still(path: Path) -> None:
    """As if the editor saved it a while ago."""
    old = time.time() - 60
    os.utime(path, (old, old))


def test_markdown_gets_a_heading_and_the_minutes_in_bold(tmp_path):
    path = tmp_path / "Appunti.md"
    path.write_text("# Storia\n\nmia nota", encoding="utf-8")  # no newline at the end
    _still(path)
    w = writers.TextFileWriter(path)
    w.begin(HEADING, NOTE)
    w.line("00:12", "Oggi parliamo della rivoluzione francese.")
    w.line("00:20", "Il popolo prende la Bastiglia.")
    w.end("Fine della trascrizione: ore 21:52, 47 minuti.")
    assert path.read_text(encoding="utf-8") == (
        "# Storia\n\nmia nota\n\n"
        f"## {HEADING}\n\n*{NOTE}*\n\n"
        "**[00:12]** Oggi parliamo della rivoluzione francese.\n\n"
        "**[00:20]** Il popolo prende la Bastiglia.\n\n"
        "*Fine della trascrizione: ore 21:52, 47 minuti.*\n\n")


def test_a_text_file_keeps_its_line_endings_and_encoding(tmp_path):
    path = tmp_path / "appunti.txt"
    path.write_bytes("Perché sì\r\n".encode("cp1252"))  # an old Notepad file
    _still(path)
    w = writers.TextFileWriter(path)
    w.begin(HEADING, NOTE)
    w.line("00:12", "Così è.")
    w.end("Fine.")
    raw = path.read_bytes()
    assert raw.startswith("Perché sì\r\n".encode("cp1252")) and b"\n" not in raw.replace(b"\r\n", b"")
    text = raw.decode("cp1252")
    assert f"\r\n=== {HEADING} ===\r\n{NOTE}\r\n\r\n[00:12] Così è.\r\n" in text


def test_an_empty_file_starts_with_the_heading(tmp_path):
    path = tmp_path / "nuovo.md"
    path.write_text("", encoding="utf-8")
    _still(path)
    w = writers.TextFileWriter(path)
    w.begin(HEADING, NOTE)
    assert path.read_text(encoding="utf-8").startswith(f"## {HEADING}")


def test_lines_wait_while_the_editor_is_saving_but_not_after_mingo_writes(tmp_path):
    path = tmp_path / "nota.md"
    path.write_text("scrivo anche io\n", encoding="utf-8")  # just saved by the editor
    w = writers.TextFileWriter(path)
    w.begin(HEADING, NOTE)
    assert HEADING not in path.read_text(encoding="utf-8") and w.pending  # waits: the editor may be saving
    _still(path)
    w.line("00:05", "Prima frase.")
    w.line("00:09", "Seconda frase, subito dopo.")  # Mingo's own writing a moment ago is not a reason to wait
    text = path.read_text(encoding="utf-8")
    assert HEADING in text and "Seconda frase" in text and not w.pending


def test_a_closed_word_file_gets_paragraphs_before_its_section_settings(tmp_path):
    path = tmp_path / "lezione.docx"
    path.write_bytes(docfix.minimal_docx(["Testo di prima."]))
    with zipfile.ZipFile(path) as z:  # a real Word file ends its body with the page settings
        parts = {n: z.read(n) for n in z.namelist()}
    parts["word/document.xml"] = parts["word/document.xml"].replace(
        b"</w:body>", b'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body>')
    with zipfile.ZipFile(path, "w") as z:
        for n, data in parts.items():
            z.writestr(n, data)
    w = writers.DocxFileWriter(path)
    w.begin(HEADING, NOTE)
    w.line("00:05", "Una frase con & e <simboli>.")
    w.end("Fine.")
    assert docfix.docx_paragraphs(path) == ["Testo di prima.", HEADING, NOTE, "[00:05] Una frase con & e <simboli>.",
                                            "Fine."]
    xml = zipfile.ZipFile(path).read("word/document.xml").decode()
    assert xml.index("Fine.") < xml.index("<w:sectPr") and "<w:b/>" in xml  # no heading style: it looks like one


def test_the_file_s_own_heading_style_is_used():
    styles = ('<w:styles><w:style w:type="paragraph" w:styleId="Titolo1"><w:name w:val="heading 1"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Titolo2"><w:name w:val="heading 2"/></w:style></w:styles>')
    assert writers.heading_style(styles) == "Titolo2"
    assert '<w:pStyle w:val="Titolo2"/>' in writers.docx_paragraph("heading", "", HEADING, "Titolo2")


def test_a_closed_word_file_opened_meanwhile_goes_on_through_word(tmp_path, monkeypatch):
    path = tmp_path / "lezione.docx"
    path.write_bytes(docfix.minimal_docx(["Testo."]))
    written = []

    class FakeWord:
        def __init__(self, path):
            self.path = path

        def attach(self):
            pass

        def _paragraph(self, text, style=None, stamp="", grey=False, who="", marks=()):
            written.append(stamp + text)

        def close(self):
            written.append("closed")

    def locked(*args):
        raise PermissionError("Word holds it")
    monkeypatch.setattr(writers, "WordWriter", FakeWord)
    monkeypatch.setattr(writers.os, "replace", locked)
    w = writers.DocxFileWriter(path)
    w.line("00:30", "Scritta mentre è aperto in Word.")
    w.end("Fine.")
    assert written == ["[00:30] Scritta mentre è aperto in Word.", "Fine.", "closed"]
    assert not list(tmp_path.glob("*.mingo-tmp"))


def _speech(n):
    quiet, voice = array.array("h", [20] * BLOCK).tobytes(), array.array("h", [4000] * BLOCK).tobytes()
    return [quiet] * 4 + ([voice] * 30 + [quiet] * 8) * n


class FakeWhisper:
    def __init__(self, said):
        self.said = list(said)

    def transcribe(self, wav, prompt="", raw=False):
        return self.said.pop(0)


class Recorder:
    name, kind, path = "appunti.docx", "word", None

    def __init__(self, fail_at=None):
        self.calls, self.fail_at = [], fail_at

    def begin(self, heading, note):
        self.calls.append(("begin", heading))

    def line(self, stamp, text, who="", marks=()):
        if text == self.fail_at:
            raise writers.WriterGone("closed")
        self.calls.append(("line", text) + ((tuple(marks),) if marks else ()))

    def mark(self, stamp, kind):
        self.calls.append(("mark", stamp, kind))

    def picture(self, stamp, path):
        self.calls.append(("picture", stamp, path.name))

    def end(self, note):
        self.calls.append(("end", note))

    def close(self):
        self.calls.append(("close",))


def _run(tmp_path, writer, said, lost=None):
    ended = threading.Event()
    session = LiveSession(lambda: whisper, "mic", "Lezione di storia", tmp_path, lambda t, x: None,
                          lambda s, reason: ended.set(), blocks=lambda stop: iter(_speech(len(said))),
                          writer=writer, on_writer_lost=lost)
    whisper = FakeWhisper(said)
    session.start()
    assert ended.wait(5)
    return session


def test_the_date_and_time_go_first_then_every_phrase_then_the_end(tmp_path):
    w = Recorder()
    session = _run(tmp_path, w, ["Prima frase.", "Seconda frase."])
    assert w.calls[0] == ("begin", f"Lezione di storia · {when_said(session.started)}")
    assert w.calls[1:3] == [("line", "Prima frase."), ("line", "Seconda frase.")]
    assert w.calls[3][0] == "end" and w.calls[3][1].startswith("Fine della trascrizione: ore ")
    assert session.written == 2


def test_a_closed_document_never_loses_the_lesson(tmp_path):
    w, lost = Recorder(fail_at="Seconda frase."), []
    session = _run(tmp_path, w, ["Prima frase.", "Seconda frase.", "Terza frase."],
                   lost=lambda writer, reason: lost.append(reason))
    assert lost == ["closed"] and ("close",) in w.calls and ("line", "Terza frase.") not in w.calls
    copy = session.path.read_text(encoding="utf-8")
    assert "Seconda frase." in copy and "Terza frase." in copy  # Mingo's copy has everything
    assert session.target == "appunti.docx" and session.writer is None


@pytest.fixture
def mingo(monkeypatch):
    a = Assistant()
    monkeypatch.setattr(a.whisper, "status", lambda: {"state": "ready"})
    started = []
    monkeypatch.setattr(study.LiveSession, "start", lambda self: started.append(self))
    a.started = started
    return a


def test_pressing_live_transcription_asks_about_the_open_document(mingo, monkeypatch):
    place = {"kind": "word", "name": "Appunti di storia.docx", "hwnd": 42, "title": "Appunti di storia.docx - Word"}
    other = {"kind": "file", "name": "Lezione.md", "where": "Note", "path": "C:\\Note\\Lezione.md", "program": "Obsidian"}
    monkeypatch.setattr(documents, "places_to_write", lambda core: [place, other])
    monkeypatch.setitem(documents.TOOLS, "places_to_write", documents.places_to_write)
    r = mingo.handle("trascrivi dal vivo")
    assert r["text"].startswith("Scrivo la trascrizione in «Appunti di storia.docx» (aperto in Word)?")
    assert "prima la data e l'ora" in r["text"]
    buttons = r["blocks"][0]["buttons"]
    assert [b["label"] for b in buttons] == ["Sì, scrivi lì", "No, in «Lezione.md»", "In un file nuovo"]
    assert buttons[0]["args"] == {"source": None, "title": "Trascrizione", "place": place}
    asked = mingo.act("live_start", buttons[0]["args"])  # then what to listen to, still with the document
    assert asked["text"] == "Cosa devo ascoltare?"
    assert asked["blocks"][0]["buttons"][0]["args"] == {"source": "mic", "title": "Trascrizione", "place": place}


def test_the_chosen_file_gets_the_transcription(mingo, tmp_path):
    path = tmp_path / "Lezione.md"
    path.write_text("# Note\n", encoding="utf-8")
    r = mingo.act("live_start", {"source": "mic", "title": "Lezione",
                                 "place": {"kind": "file", "name": path.name, "path": str(path)}})
    session = mingo.started[0]
    assert isinstance(session.writer, writers.TextFileWriter) and session.writer.path == path
    assert "scrivo in «Lezione.md»" in r["text"] and "Una copia resta" in r["text"]
    study.state(mingo)["live"] = None


def test_a_new_file_or_no_document_works_as_before(mingo, monkeypatch):
    monkeypatch.setattr(documents, "places_to_write", lambda core: [])
    monkeypatch.setitem(documents.TOOLS, "places_to_write", documents.places_to_write)
    assert mingo.handle("trascrivi dal vivo")["text"] == "Cosa devo ascoltare?"
    r = mingo.act("live_start", {"source": "mic", "title": "Lezione", "place": {"kind": "new"}})
    assert mingo.started[0].writer is None and "nella memoria di Mingo" in r["text"]
    study.state(mingo)["live"] = None


def test_a_document_gone_before_starting_offers_a_new_file(mingo, tmp_path):
    r = mingo.act("live_start", {"source": "mic", "title": "Lezione",
                                 "place": {"kind": "file", "name": "sparito.md", "path": str(tmp_path / "sparito.md")}})
    assert r["kind"] == "warn" and r["blocks"][0]["buttons"][0]["args"]["place"] == {"kind": "new"}
    assert not mingo.started


def test_the_open_documents_proposed_and_the_ones_left_out(mingo, monkeypatch, tmp_path):
    """Word first; a note open in Obsidian (it reloads the file); a file open in Notepad through Notepad itself, not
    on disk (Notepad would not show the lines and saving would wipe them); one in VS Code is left out."""
    note = tmp_path / "Lezione.md"
    note.write_text("x", encoding="utf-8")
    pad = tmp_path / "lista.txt"
    pad.write_text("x", encoding="utf-8")
    wins = {1: office.Target(1, "Appunti.docx - Word", True), 2: office.Target(2, "Lezione - Note - Obsidian", False),
            3: office.Target(3, "*lista.txt - Blocco note", False), 4: office.Target(4, "x.md - Visual Studio Code", False)}
    code = tmp_path / "x.md"
    code.write_text("x", encoding="utf-8")
    monkeypatch.setattr(documents, "IS_WINDOWS", True)
    seen = []
    monkeypatch.setattr(office, "targets", lambda history: seen.append(list(history)) or list(wins.values()))
    monkeypatch.setattr(documents.winsys, "open_windows", lambda: [3, 1, 4])  # open before Mingo started, too
    mingo.foreground.history = [2, 1]
    monkeypatch.setattr(documents.winsys, "window_program",
                        lambda hwnd: {1: "winword.exe", 2: "obsidian.exe", 3: "notepad.exe", 4: "code.exe"}[hwnd])
    monkeypatch.setattr(textdocs, "find_open_file", lambda title, program, by_name:
                        note if "Obsidian" in title else code if "Code" in title else pad)
    monkeypatch.setattr(mingo.index, "recent", lambda exts, limit=6: [{"path": str(pad)}, {"path": str(code)}])
    places = documents.places_to_write(mingo)
    assert seen == [[2, 1, 3, 4]]  # the windows used since Mingo started first
    assert [p["kind"] for p in places] == ["word", "file", "notepad"]
    assert places[0]["name"] == "Appunti.docx" and places[1]["path"] == str(note) and places[1]["program"] == "Obsidian"
    assert places[2] == {"kind": "notepad", "name": "lista.txt", "hwnd": 3, "title": "*lista.txt - Blocco note",
                         "program": "Blocco note"}


class FakeNotepad:
    """Notepad's window and its text box, with the user's cursor."""

    def __init__(self, monkeypatch, text="Mie note.\r\n", title="MarcoB.txt - Blocco note"):
        self.text, self.title, self.appended = text, title, []
        monkeypatch.setattr(writers.winsys, "window_title", lambda h: self.title)
        monkeypatch.setattr(writers.winsys, "editor_box", lambda h: 77)
        monkeypatch.setattr(writers.winsys, "box_text", lambda box: self.text)
        monkeypatch.setattr(writers.winsys, "box_append", self.append)

    def append(self, box, text):
        self.appended.append(text)
        self.text += text


def test_notepad_gets_the_lines_in_its_own_box(monkeypatch):
    pad = FakeNotepad(monkeypatch)
    w = writers.NotepadWriter(5, "MarcoB.txt")
    w.begin(HEADING, NOTE)
    w.line("00:05", "Prima frase.", marks=["important"])
    w.line("00:09", "Seconda.", "Altri")
    w.mark("00:09", "unclear")
    w.end("Fine.")
    assert pad.text == ("Mie note.\r\n\r\n=== " + HEADING + " ===\r\n" + NOTE + "\r\n\r\n"
                        "(!) [00:05] Prima frase.\r\n[00:09] Altri: Seconda.\r\n"
                        "(?) Non ho capito: la frase delle 00:09\r\n\r\nFine.\r\n\r\n")


def test_notepad_on_another_tab_the_lines_wait(monkeypatch):
    pad = FakeNotepad(monkeypatch, title="*altro.txt - Blocco note")
    w = writers.NotepadWriter(5, "MarcoB.txt")
    w.line("00:05", "Prima frase.")
    assert pad.appended == [] and w.away and w.pending
    pad.title = "*MarcoB.txt - Blocco note"  # you came back to its tab
    w.line("00:09", "Seconda.")
    assert pad.appended == ["[00:05] Prima frase.\r\n[00:09] Seconda.\r\n"] and not w.away
    pad.title = "altro.txt - Blocco note"
    w.WAIT_AT_END = 0
    w.pending.append("[00:12] Ultima.")
    with pytest.raises(writers.WriterGone, match="other_tab"):
        w.end("Fine.")
    pad.title = None  # Notepad closed
    with pytest.raises(writers.WriterGone, match="closed"):
        w.line("00:20", "Altra.")


def test_writer_for_each_kind(mingo, tmp_path):
    for name, kind in (("a.md", writers.TextFileWriter), ("a.txt", writers.TextFileWriter),
                       ("a.docx", writers.DocxFileWriter)):
        (tmp_path / name).write_bytes(b"")
        assert isinstance(documents.writer_for(mingo, {"kind": "file", "path": str(tmp_path / name)}), kind)
    (tmp_path / "a.pdf").write_bytes(b"")
    with pytest.raises(ValueError):
        documents.writer_for(mingo, {"kind": "file", "path": str(tmp_path / "a.pdf")})
    assert isinstance(documents.writer_for(mingo, {"kind": "word", "hwnd": 5, "title": "x - Word"}), writers.WordWriter)
    monkeypatch_title = documents.winsys.window_title
    try:
        documents.winsys.window_title = lambda h: "lista.txt - Blocco note"
        w = documents.writer_for(mingo, {"kind": "notepad", "hwnd": 3, "name": "lista.txt", "title": "lista.txt"})
        assert isinstance(w, writers.NotepadWriter) and w.name == "lista.txt" and w.hwnd == 3
        documents.winsys.window_title = lambda h: None
        with pytest.raises(ValueError, match="è stato chiuso"):
            documents.writer_for(mingo, {"kind": "notepad", "hwnd": 3, "name": "lista.txt", "title": "lista.txt"})
    finally:
        documents.winsys.window_title = monkeypatch_title
