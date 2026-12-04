"""Writing a live transcription into the document you chose, at its end and in its own format.

- **Word, open**: through Word itself (as in office.py), in the background. A heading in Word's «Titolo 2» style
  (it shows in the navigation pane), a grey line saying what was heard, then one paragraph per phrase with its
  minute in grey. The rest of the document and where you are writing are not touched.
- **Markdown or text file** (open in an editor that reloads it by itself, like Obsidian, or closed): appended on
  disk, only when the file has been still for a moment, so an editor saving what you type never crosses Mingo's
  writing. Markdown gets `##` and the minutes in bold; a text file plain lines. The file's encoding and line
  endings stay as they were.
- **Notepad** (a file open in the Blocco note, which does not reload it from disk): into Notepad's own text box,
  through the messages any program can send it, without taking the keyboard: your cursor and selection stay
  where they were. Only into the tab in front: while you are on another tab the lines wait. You save it.
- **Word file, closed**: the paragraphs go into its document.xml, the heading in the file's own «heading 2»
  style. If you open it in Word meanwhile, Word locks it and Mingo goes on through Word.

Every writer has the same calls, all made from the transcription's one thread: begin(heading, note),
line(stamp, text, who, marks), mark(stamp, kind), picture(stamp, path), end(note), close(). `who` is «Io» or «Altri»
when the microphone and the PC audio are both heard (a call), "" otherwise. `marks` are the kinds you marked the
phrase with while it was said («important», «unclear»: ⭐ and ❓, in Word highlighted too); mark() puts one on a
phrase already written, picture() adds the slide on screen (Word and Word files embed it, Markdown links it from a
folder next to the note, a text file gets its path). A writer that can no longer write raises WriterGone or OSError: the
transcription goes on in Mingo's own copy (mingo/audio/live.py).
"""
import gc
import html
import io
import logging
import os
import re
import shutil
import time
import urllib.parse
import zipfile
from pathlib import Path

from mingo.audio.live import MARKS
from mingo.desktop import winsys
from mingo.engines.engine import EngineUnavailable

from . import office, textdocs

log = logging.getLogger(__name__)

TEXT_TYPES = {".md", ".markdown", ".txt"}
WD_HEADING_2 = -3
WD_GREY = 8421504  # wdColorGray50
ITALIAN = 1040
WD_HIGHLIGHT = {"important": 7, "unclear": 3}  # wdYellow, wdTurquoise
DOCX_HIGHLIGHT = {"important": "yellow", "unclear": "cyan"}


def symbols(marks, plain: bool = False) -> str:
    return " ".join(MARKS[k][1 if plain else 0] for k in marks if k in MARKS)


class WriterGone(EngineUnavailable):
    """The document was closed, or Word cannot be reached ("closed", "no_word", "not_found")."""


# ---- Markdown and text files ---------------------------------------------------------------------------

class TextFileWriter:
    QUIET = 2.0  # seconds the file must have been still: Obsidian saves about every 2 s while you type
    WAIT_AT_END = 8.0  # at the end, how long to wait for the editor to be still before writing anyway

    def __init__(self, path: Path):
        self.path = path
        self.name = path.name
        self.kind = "markdown" if path.suffix.lower() in (".md", ".markdown") else "text"
        self.pending: list[str] = []
        self.written_any = False
        self._mine = None  # the file's time after Mingo's own last writing: that change is not an editor saving

    def begin(self, heading: str, note: str) -> None:
        if self.kind == "markdown":
            self.pending += ["", f"## {heading}", "", f"*{note}*", ""]
        else:
            self.pending += ["", f"=== {heading} ===", note, ""]
        self._flush()

    def line(self, stamp: str, text: str, who: str = "", marks=()) -> None:
        sign = symbols(marks, plain=self.kind != "markdown")
        if self.kind == "markdown":
            self.pending += [f"{sign + ' ' if sign else ''}**[{stamp}]{' ' + who + ':' if who else ''}** {text}", ""]
        else:
            self.pending += [f"{sign + ' ' if sign else ''}[{stamp}] {who + ': ' if who else ''}{text}"]
        self._flush()

    def _starts(self, line: str, stamp: str) -> bool:
        head = f"**[{stamp}]" if self.kind == "markdown" else f"[{stamp}]"
        return line.lstrip("⭐❓(!?) ").startswith(head)

    def mark(self, stamp: str, kind: str) -> None:
        """The sign in front of a phrase already written: in the lines still waiting, or in the file if nobody
        touched it since Mingo wrote; otherwise a short line under it says which phrase."""
        sign = symbols([kind], plain=self.kind != "markdown")
        for i in range(len(self.pending) - 1, -1, -1):
            if self._starts(self.pending[i], stamp):
                self.pending[i] = f"{sign} {self.pending[i]}"
                return
        if self._mark_in_file(stamp, sign):
            return
        name = MARKS[kind][2]
        self.pending += ([f"{sign} *{name}: la frase delle {stamp}*", ""] if self.kind == "markdown"
                         else [f"{sign} {name}: la frase delle {stamp}"])
        self._flush()

    def _mark_in_file(self, stamp: str, sign: str) -> bool:
        """The sign in front of the line in the file, if nobody touched the file since Mingo wrote."""
        try:
            st = self.path.stat()
        except FileNotFoundError as exc:
            raise WriterGone("closed") from exc
        if st.st_mtime == self._mine:
            raw = self.path.read_bytes()
            codec = "utf-8"
            try:
                body = raw.decode("utf-8")
            except UnicodeDecodeError:
                codec, body = "cp1252", raw.decode("cp1252", errors="replace")
            lines = body.splitlines(keepends=True)
            for i in range(len(lines) - 1, max(-1, len(lines) - 400), -1):
                if self._starts(lines[i], stamp):
                    lines[i] = f"{sign} {lines[i]}"
                    self.path.write_bytes("".join(lines).encode(codec, errors="replace"))
                    self._mine = self.path.stat().st_mtime
                    return True
        return False

    def picture(self, stamp: str, path: Path) -> None:
        if self.kind == "markdown":  # next to the note, so the link works wherever the folder goes (Obsidian too)
            folder = self.path.with_name(f"{self.path.stem} - immagini")
            folder.mkdir(exist_ok=True)
            copy = folder / path.name
            shutil.copy2(path, copy)
            link = urllib.parse.quote(f"{folder.name}/{copy.name}")
            self.pending += [f"**[{stamp}]** ![Slide delle {stamp}]({link})", ""]
        else:
            self.pending += [f"[{stamp}] Foto della slide: {path}"]
        self._flush()

    def end(self, note: str) -> None:
        self.pending += [f"*{note}*", ""] if self.kind == "markdown" else ["", note, ""]
        deadline = time.time() + self.WAIT_AT_END
        while self.pending and time.time() < deadline:
            if self._flush():
                return
            time.sleep(0.5)
        self._flush(force=True)

    def close(self) -> None:
        pass

    def _flush(self, force: bool = False) -> bool:
        """Appends what is waiting, if the file has been still for a moment (or `force`). True when written."""
        if not self.pending:
            return True
        try:
            st = self.path.stat()
        except FileNotFoundError as exc:
            raise WriterGone("closed") from exc
        if not force and st.st_mtime != self._mine and time.time() - st.st_mtime < self.QUIET:
            return False  # the editor is saving what you type: the lines wait for the next moment
        raw = self.path.read_bytes()
        try:
            raw.decode("utf-8")
            codec = "utf-8"
        except UnicodeDecodeError:
            codec = "cp1252"  # an old Notepad file: it stays in its encoding
        newline = "\r\n" if b"\r\n" in raw else "\n" if b"\n" in raw else ("\n" if self.kind == "markdown" else "\r\n")
        lines = list(self.pending)
        if not raw.strip(b"\xef\xbb\xbf \r\n\t"):
            while lines and not lines[0]:
                lines.pop(0)  # an empty file starts with the heading, not with a blank line
        text = newline.join(lines) + newline
        if raw and not raw.endswith(b"\n"):
            text = newline + text
        with open(self.path, "ab") as f:
            f.write(text.encode(codec, errors="replace"))
        self._mine = self.path.stat().st_mtime
        self.pending.clear()
        self.written_any = True
        return True


# ---- Notepad, open ---------------------------------------------------------------------------------------

class NotepadWriter(TextFileWriter):
    """Writes into a file open in Notepad, through its text box (it would not see a change on disk, and saving
    would wipe it). The lines look as in a text file."""

    def __init__(self, hwnd: int, name: str):
        self.hwnd = hwnd
        self.name = name
        self.path = None
        self.kind = "notepad"
        self.pending: list[str] = []
        self.written_any = False
        self.away = False  # on another tab: the lines are waiting

    def _in_front(self) -> int | None:
        """Notepad's text box, if the tab in front is the file (otherwise the lines wait)."""
        title = winsys.window_title(self.hwnd)
        if title is None:
            raise WriterGone("closed")
        if textdocs.file_name_from_title(title, "notepad.exe") != self.name:
            return None
        return winsys.editor_box(self.hwnd)

    def _mark_in_file(self, stamp: str, sign: str) -> bool:
        return False  # your text, as you are typing it: a short line under it instead

    def _flush(self, force: bool = False) -> bool:
        if not self.pending:
            return True
        box = self._in_front()
        self.away = box is None
        if box is None:
            if force:
                raise WriterGone("other_tab")
            return False
        lines = list(self.pending)
        text = winsys.box_text(box)
        if not text.strip():
            while lines and not lines[0]:
                lines.pop(0)
        body = "\r\n".join(lines) + "\r\n"
        if text and not text.endswith(("\n", "\r")):
            body = "\r\n" + body
        winsys.box_append(box, body)
        self.pending.clear()
        self.written_any = True
        return True


# ---- Word, open -----------------------------------------------------------------------------------------

class WordWriter:
    """Writes at the end of a document open in Word. `target` is its window; `path`, a file open in Word."""

    def __init__(self, target: office.Target | None = None, path: Path | None = None):
        self.target = target
        self.file = path
        self.name = target.name if target else path.name if path else "Word"
        self.path: Path | None = path
        self.kind = "word"
        self.app = self.doc = None
        self._com = False

    def begin(self, heading: str, note: str) -> None:
        self.attach()
        self._paragraph(heading, style=WD_HEADING_2)
        self._paragraph(note, grey=True)

    def line(self, stamp: str, text: str, who: str = "", marks=()) -> None:
        self._paragraph(text, stamp=f"[{stamp}] ", who=who, marks=marks)

    def mark(self, stamp: str, kind: str) -> None:
        """The sign and the colour on a phrase already written: looked for from the end, by its minute."""
        doc, patient = self.doc, office.patient
        try:
            paragraph = patient(lambda: doc.Paragraphs.Last)
        except Exception as exc:
            raise WriterGone("closed") from exc
        for _ in range(200):
            if paragraph is None:
                return
            rng = patient(lambda: paragraph.Range)
            if patient(lambda: str(rng.Text)).lstrip("⭐❓ ").startswith(f"[{stamp}]"):
                start = int(rng.Start)
                patient(lambda: doc.Range(start, start).InsertBefore(symbols([kind]) + " "))
                whole = patient(lambda: paragraph.Range)
                patient(lambda: setattr(doc.Range(int(whole.Start), int(whole.End) - 1), "HighlightColorIndex",
                                        WD_HIGHLIGHT[kind]))
                return
            paragraph = patient(lambda: paragraph.Previous())

    def picture(self, stamp: str, path: Path) -> None:
        """The slide in the document, as wide as the page allows, after its minute."""
        self._paragraph("", stamp=f"[{stamp}] ")
        doc, patient = self.doc, office.patient
        end = patient(lambda: int(doc.Content.End)) - 1
        shape = patient(lambda: doc.InlineShapes.AddPicture(str(path), False, True, doc.Range(end, end)))
        setup = patient(lambda: doc.Sections.Last.PageSetup)
        usable = float(setup.PageWidth - setup.LeftMargin - setup.RightMargin)
        if usable > 0 and float(shape.Width) > usable:
            patient(lambda: setattr(shape, "LockAspectRatio", -1))  # msoTrue: the height follows
            patient(lambda: setattr(shape, "Width", usable))

    def end(self, note: str) -> None:
        try:
            if self.doc is not None:
                self._paragraph(note, grey=True)
        finally:
            self.close()

    def attach(self) -> None:
        import pythoncom
        import win32com.client

        if self.doc is not None:
            return
        pythoncom.CoInitialize()
        self._com = True
        try:
            self.app = win32com.client.GetActiveObject("Word.Application")
        except Exception as exc:
            raise WriterGone("no_word") from exc
        self.doc = office._find_document(self.app, self.target) if self.target else self._by_path()
        if self.doc is None:
            raise WriterGone("not_found")
        self.name = str(self.doc.Name)
        try:
            self.path = Path(str(self.doc.FullName)) if str(self.doc.Path) else None  # «Documento1»: not saved yet
        except Exception:
            self.path = None

    def _by_path(self):
        for d in self.app.Documents:
            try:
                if Path(str(d.FullName)).resolve() == self.file.resolve():
                    return d
            except Exception:
                continue
        return None

    def close(self) -> None:
        if not self._com:
            return
        import pythoncom

        self.app = self.doc = None
        gc.collect()  # Word's objects must be released before leaving COM
        pythoncom.CoUninitialize()
        self._com = False

    def _paragraph(self, text: str, style: int | None = None, stamp: str = "", grey: bool = False, who: str = "",
                   marks=()) -> None:
        """A new paragraph at the very end of the document: the paragraph you are writing in is never filled."""
        doc, patient, wlen = self.doc, office.patient, office.wlen
        try:
            patient(lambda: doc.FullName)
        except Exception as exc:
            raise WriterGone("closed") from exc
        label = f"{who}: " if who else ""
        sign = symbols(marks) + " " if marks else ""
        body = sign + stamp + label + text
        end = patient(lambda: int(doc.Content.End)) - 1
        empty = patient(lambda: str(doc.Content.Text)) in ("", "\r")
        patient(lambda: doc.Range(end, end).InsertAfter(body if empty else "\r" + body))
        start = end if empty else end + 1
        rng = doc.Range(start, start + wlen(body))
        patient(lambda: setattr(rng, "Style", style if style is not None else office.WD_NORMAL))
        patient(lambda: rng.Font.Reset())  # not the bold or the colour of the paragraph before
        patient(lambda: setattr(rng, "HighlightColorIndex", 0))  # nor its highlight (a mark): not a font setting
        patient(lambda: setattr(rng, "LanguageID", ITALIAN))  # Word's spell check reads it as Italian
        if grey:
            patient(lambda: setattr(rng.Font, "Italic", True))
            patient(lambda: setattr(rng.Font, "Color", WD_GREY))
        if stamp:
            at = start + wlen(sign)
            patient(lambda: setattr(doc.Range(at, at + wlen(stamp)).Font, "Color", WD_GREY))
        if label:
            at = start + wlen(sign + stamp)
            patient(lambda: setattr(doc.Range(at, at + wlen(label)).Font, "Bold", True))
        if marks:
            patient(lambda: setattr(rng, "HighlightColorIndex", WD_HIGHLIGHT[marks[0]]))


# ---- Word file, closed -------------------------------------------------------------------------------------

class DocxFileWriter:
    """Adds paragraphs to a closed .docx; if Word opens it meanwhile (it locks the file), goes on through Word."""

    def __init__(self, path: Path):
        self.path = path
        self.name = path.name
        self.kind = "docx"
        self.word: WordWriter | None = None

    def begin(self, heading: str, note: str) -> None:
        self._add([("heading", "", heading, "", ()), ("note", "", note, "", ())])

    def line(self, stamp: str, text: str, who: str = "", marks=()) -> None:
        if self.word:
            return self.word.line(stamp, text, who, marks)
        self._add([("line", f"[{stamp}] ", text, who, tuple(marks))])

    def mark(self, stamp: str, kind: str) -> None:
        if self.word:
            return self.word.mark(stamp, kind)

        def change(names: dict) -> None:
            xml = names["word/document.xml"].decode("utf-8")
            at = xml.rfind(f">{html.escape(f'[{stamp}] ', quote=False)}</w:t>")
            p = xml.rfind("<w:p>", 0, at)
            if at < 0 or p < 0:
                return
            p += len("<w:p>")
            names["word/document.xml"] = (xml[:p] + docx_run(symbols([kind]) + " ") + xml[p:]).encode("utf-8")
        if self._edit_or_word(change):
            self.word.mark(stamp, kind)

    def picture(self, stamp: str, path: Path) -> None:
        if self.word:
            return self.word.picture(stamp, path)

        def change(names: dict) -> None:
            names.update(docx_picture(names, stamp, path))
        if self._edit_or_word(change):
            self.word.picture(stamp, path)

    def end(self, note: str) -> None:
        try:
            self._add([("note", "", note, "", ())])
        finally:
            self.close()

    def close(self) -> None:
        if self.word:
            self.word.close()

    def _add(self, paragraphs: list[tuple[str, str, str, str, tuple]]) -> None:
        if self.word:
            return self._in_word(paragraphs)

        def change(names: dict) -> None:
            xml = names["word/document.xml"].decode("utf-8")
            heading = heading_style(names.get("word/styles.xml", b"").decode("utf-8", errors="replace"))
            new = "".join(docx_paragraph(what, stamp, text, heading, who, marks)
                          for what, stamp, text, who, marks in paragraphs)
            at = body_end(xml)
            names["word/document.xml"] = (xml[:at] + new + xml[at:]).encode("utf-8")
        if self._edit_or_word(change):
            self._in_word(paragraphs)

    def _edit_or_word(self, change) -> bool:
        """Into the file; True if Word holds it now (you opened it): then the caller goes on through Word."""
        try:
            self._edit(change)
            return False
        except PermissionError:
            self.word = WordWriter(path=self.path)
            self.word.attach()
            return True

    def _in_word(self, paragraphs) -> None:
        for what, stamp, text, who, marks in paragraphs:
            if what == "heading":
                self.word._paragraph(text, style=WD_HEADING_2)
            else:
                self.word._paragraph(text, stamp=stamp, grey=what == "note", who=who, marks=marks)

    def _edit(self, change) -> None:
        """Changes the file's parts (a dict name → bytes, new parts allowed) and puts it back in one go."""
        if not self.path.is_file():
            raise WriterGone("closed")
        with zipfile.ZipFile(self.path) as z:
            infos = z.infolist()
            names = {info.filename: z.read(info.filename) for info in infos}
        change(names)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
            for info in infos:
                out.writestr(info, names.pop(info.filename))
            for name, data in names.items():  # new parts: a picture
                out.writestr(name, data)
        tmp = self.path.with_name(self.path.name + ".mingo-tmp")
        tmp.write_bytes(buf.getvalue())
        try:
            os.replace(tmp, self.path)  # in one go: never half a Word file
        except PermissionError:
            tmp.unlink(missing_ok=True)
            raise


def heading_style(styles_xml: str) -> str | None:
    """The id of the file's «heading 2» style («Heading2», «Titolo2»…), or None if the file has none."""
    for m in re.finditer(r"<w:style\b[^>]*>.*?</w:style>", styles_xml, re.S):
        if re.search(r'<w:name w:val="heading 2"\s*/>', m.group(0), re.I):
            found = re.search(r'w:styleId="([^"]+)"', m.group(0))
            if found:
                return found.group(1)
    return None


def docx_run(words: str, props: str = "") -> str:
    return (f'<w:r><w:rPr>{props}<w:lang w:val="it-IT"/></w:rPr><w:t xml:space="preserve">'
            f"{html.escape(words, quote=False)}</w:t></w:r>")


def docx_paragraph(what: str, stamp: str, text: str, heading: str | None, who: str = "", marks=()) -> str:
    run = docx_run
    grey = '<w:color w:val="808080"/>'
    if what == "heading":
        if heading:
            return f'<w:p><w:pPr><w:pStyle w:val="{heading}"/></w:pPr>{run(text)}</w:p>'
        looks = '<w:b/><w:color w:val="2F5496"/><w:sz w:val="28"/>'  # a file without the style: it looks like one
        return (f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="80"/></w:pPr>'
                f"{run(text, looks)}</w:p>")
    if what == "note":
        return f'<w:p>{run(text, "<w:i/>" + grey)}</w:p>'
    light = f'<w:highlight w:val="{DOCX_HIGHLIGHT[marks[0]]}"/>' if marks else ""
    sign = run(symbols(marks) + " ", light) if marks else ""
    label = run(f"{who}: ", "<w:b/>" + light) if who else ""
    return f"<w:p>{sign}{run(stamp, grey + light) if stamp else ''}{label}{run(text, light)}</w:p>"


EMU = 914400  # per inch
PAGE_WIDTH = 6 * EMU  # a picture is at most this wide: an A4 page with normal margins


def docx_picture(names: dict, stamp: str, path: Path) -> dict:
    """The new and changed parts of a .docx with the picture embedded in a paragraph at its end."""
    from PIL import Image

    with Image.open(path) as im:
        w, h = im.size
    cx = min(PAGE_WIDTH, int(w * EMU / 96))
    cy = int(cx * h / max(1, w))
    n = 1 + sum(name.startswith("word/media/mingo-") for name in names)
    media = f"mingo-{n}{path.suffix.lower()}"
    rid = f"rIdMingo{n}"
    rels_name = "word/_rels/document.xml.rels"
    rels = names.get(rels_name, b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships '
                     b'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>').decode("utf-8")
    rels = rels.replace("</Relationships>", f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/'
                        f'officeDocument/2006/relationships/image" Target="media/{media}"/></Relationships>')
    types = names["[Content_Types].xml"].decode("utf-8")
    ext = path.suffix.lower().lstrip(".")
    if f'Extension="{ext}"' not in types:
        mime = "image/png" if ext == "png" else "image/jpeg"
        types = re.sub(r"(<Types\b[^>]*>)", rf'\1<Default Extension="{ext}" ContentType="{mime}"/>', types, count=1)
    xml = names["word/document.xml"].decode("utf-8")
    ids = [int(x) for x in re.findall(r'<wp:docPr[^>]*\bid="(\d+)"', xml)]
    pid = max(ids, default=0) + 1
    drawing = (
        f'<w:r><w:drawing><wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        f'distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:docPr id="{pid}" name="Slide delle {stamp}"/>'
        f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:nvPicPr><pic:cNvPr id="{pid}" name="{media}"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        f'r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
        f'</wp:inline></w:drawing></w:r>')
    grey = '<w:color w:val="808080"/>'
    at = body_end(xml)
    xml = xml[:at] + f"<w:p>{docx_run(f'[{stamp}] ', grey)}{drawing}</w:p>" + xml[at:]
    return {f"word/media/{media}": path.read_bytes(), rels_name: rels.encode("utf-8"),
            "[Content_Types].xml": types.encode("utf-8"), "word/document.xml": xml.encode("utf-8")}


def body_end(xml: str) -> int:
    """Where new paragraphs go: before the document's own section settings, which must stay last."""
    end = xml.rfind("</w:body>")
    sect = xml.rfind("<w:sectPr", 0, end)
    last = max(xml.rfind("</w:p>", 0, end), xml.rfind("</w:tbl>", 0, end))
    return sect if sect > last else end


def for_file(path: Path):
    """The writer for a file on disk, by its type; None for a type Mingo cannot write into."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return DocxFileWriter(path)
    if suffix in TEXT_TYPES:
        return TextFileWriter(path)
    return None
