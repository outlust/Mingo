"""Converting a file into another format: who can do each step, and the cheapest way from one format to another.

Every step is an Edge: from some formats to one format, done by an engine. The engines are what this PC has:
- Word, Excel, PowerPoint (Office, through COM, in a separate hidden instance: the user's open windows are never
  touched): the best result for documents, sheets and presentations;
- LibreOffice (soffice --headless), when Office is missing;
- Python: data (CSV, TSV, JSON, XML), images (Pillow), text from PDF and Word, a simple Word file from text.
When there is no direct step the steps are chained (Excel → CSV → XML), at most three. The source file is never
changed: the result is a new file next to it, with a name that does not exist yet.
"""
import heapq
import html
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mingo.core.config import IS_WINDOWS

from . import data

log = logging.getLogger(__name__)

DOCS = {".docx", ".doc", ".odt", ".rtf"}
SHEETS = {".xlsx", ".xls", ".ods"}
SLIDES = {".pptx", ".ppt", ".odp"}
IMAGES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".tif", ".webp", ".ico"}
NAMES = {".pdf": "PDF", ".docx": "Word", ".doc": "Word 97-2003", ".odt": "LibreOffice Writer", ".rtf": "RTF",
         ".xlsx": "Excel", ".xls": "Excel 97-2003", ".ods": "LibreOffice Calc", ".csv": "CSV", ".tsv": "TSV",
         ".json": "JSON", ".xml": "XML", ".txt": "testo", ".html": "pagina web", ".pptx": "PowerPoint",
         ".ppt": "PowerPoint 97-2003", ".odp": "LibreOffice Impress", ".png": "PNG", ".jpg": "JPG", ".jpeg": "JPG",
         ".bmp": "BMP", ".gif": "GIF", ".tiff": "TIFF", ".tif": "TIFF", ".webp": "WEBP", ".ico": "icona"}
TIMEOUT = 180  # seconds for one step: a huge file or a program stuck on a question


class CannotConvert(Exception):
    """Said to the person as it is."""


@dataclass(frozen=True)
class Edge:
    sources: frozenset
    target: str
    engine: str  # "word", "excel", "powerpoint", "libreoffice", "python", "pillow"
    cost: int
    run: Callable[[Path, Path], None]


# ---- Office through COM ---------------------------------------------------------------------------------------

WORD_FORMATS = {".pdf": 17, ".docx": 16, ".doc": 0, ".odt": 23, ".rtf": 6, ".txt": 7, ".html": 10}  # 7 = Unicode text
EXCEL_FORMATS = {".xlsx": 51, ".xls": 56, ".csv": 62, ".ods": 60, ".txt": 42, ".html": 44}  # 62 = CSV UTF-8
SLIDE_FORMATS = {".pdf": 32, ".pptx": 24, ".ppt": 1, ".odp": 35}
OFFICE_EXE = {"Word.Application": "WINWORD.EXE", "Excel.Application": "EXCEL.EXE",
              "PowerPoint.Application": "POWERPNT.EXE"}


def _office(prog_id: str, job) -> None:
    """Office reads a relative path from its own folder (C:\\Windows\\System32): the callers pass full paths."""
    import pythoncom
    import win32com.client

    import psutil

    exe = OFFICE_EXE[prog_id]
    before = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").upper() == exe}
    pythoncom.CoInitialize()
    app, ours = None, []
    try:
        app = win32com.client.DispatchEx(prog_id)  # a new hidden instance, never the window the person is using
        # which process it is, taken at once: a Word the person opens later is never confused with it
        ours = [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").upper() == exe and p.pid not in before]
        # a program stuck on a hidden question would hold the chat forever: after TIMEOUT it is closed, and the call
        # in progress fails with an error, said as «Word non è riuscito a convertirlo»
        watchdog = threading.Timer(TIMEOUT, lambda: [_kill(p) for p in ours])
        watchdog.daemon = True
        watchdog.start()
        try:
            job(app)
        finally:
            watchdog.cancel()
    finally:
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        app = None
        pythoncom.CoUninitialize()
        # Office can stay alive hidden after an error (measured: a Word that failed to open a file), holding memory
        # until the PC restarts. Only the process started here is closed: never one that was already running.
        gone, alive = psutil.wait_procs(ours, timeout=8)
        for p in alive:
            _kill(p)


def _kill(process) -> None:
    try:
        process.kill()
    except Exception:  # already gone
        pass


def word(src: Path, dst: Path) -> None:
    src, dst = src.resolve(), dst.resolve()
    def job(app):
        app.Visible = False
        app.DisplayAlerts = 0
        doc = app.Documents.Open(str(src), ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False,
                                 Visible=False)
        try:
            if dst.suffix.lower() == ".pdf":
                doc.ExportAsFixedFormat(str(dst), 17)
            else:
                doc.SaveAs2(str(dst), FileFormat=WORD_FORMATS[dst.suffix.lower()], AddToRecentFiles=False,
                            Encoding=65001)
        finally:
            doc.Close(SaveChanges=0)
    _office("Word.Application", job)


def excel(src: Path, dst: Path) -> None:
    src, dst = src.resolve(), dst.resolve()
    def job(app):
        app.Visible = False
        app.DisplayAlerts = False
        book = app.Workbooks.Open(str(src), UpdateLinks=0, ReadOnly=True, AddToMru=False, Local=True)
        try:
            if dst.suffix.lower() == ".pdf":
                book.ExportAsFixedFormat(0, str(dst))
            else:
                book.SaveAs(str(dst), FileFormat=EXCEL_FORMATS[dst.suffix.lower()], Local=True)
        finally:
            book.Close(SaveChanges=False)
    _office("Excel.Application", job)


def powerpoint(src: Path, dst: Path) -> None:
    src, dst = src.resolve(), dst.resolve()
    def job(app):
        deck = app.Presentations.Open(str(src), ReadOnly=True, Untitled=False, WithWindow=False)
        try:
            deck.SaveAs(str(dst), SLIDE_FORMATS[dst.suffix.lower()])
        finally:
            deck.Close()
    _office("PowerPoint.Application", job)


def _registered(prog_id: str) -> bool:
    if not IS_WINDOWS:
        return False
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id + r"\CLSID"))
        return True
    except OSError:
        return False


# ---- LibreOffice ------------------------------------------------------------------------------------------------

def soffice() -> Path | None:
    found = shutil.which("soffice")
    if found:
        return Path(found)
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        candidate = Path(base) / "LibreOffice" / "program" / "soffice.exe" if base else None
        if candidate and candidate.exists():
            return candidate
    return None


def libreoffice(src: Path, dst: Path) -> None:
    binary = soffice()
    with tempfile.TemporaryDirectory() as out:
        subprocess.run([str(binary), "--headless", "--norestore", "--convert-to", dst.suffix.lstrip(".").lower(),
                        "--outdir", out, str(src)], capture_output=True, timeout=TIMEOUT,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        made = Path(out) / f"{src.stem}{dst.suffix.lower()}"
        if not made.exists():
            raise CannotConvert("LibreOffice non è riuscito a convertirlo")
        shutil.move(str(made), dst)


# ---- Python: images, text ----------------------------------------------------------------------------------------

def image(src: Path, dst: Path) -> None:
    from PIL import Image

    with Image.open(src) as img:
        img.load()
        target = dst.suffix.lower()
        if target in (".jpg", ".jpeg", ".pdf", ".bmp") and img.mode not in ("RGB", "L"):
            # no transparency there: transparent parts become white, not black
            background = Image.new("RGB", img.size, "white")
            rgba = img.convert("RGBA")
            background.paste(rgba, mask=rgba.split()[-1])
            img = background
        if target == ".ico":
            img.save(dst, sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256) if s <= max(img.size)] or [(16, 16)])
        elif target in (".jpg", ".jpeg"):
            img.save(dst, quality=92)
        else:
            img.save(dst)


def pdf_to_text(src: Path, dst: Path) -> None:
    from mingo.tools import docfix

    try:
        paragraphs = docfix.pdf_paragraphs(src, max_pages=500)
    except docfix.NoText as exc:
        raise CannotConvert("il PDF è protetto da password" if str(exc) == "encrypted" else
                            "il PDF è una scansione: dentro ci sono solo immagini, non testo") from exc
    if dst.suffix.lower() == ".txt":
        dst.write_text("\n\n".join(paragraphs) + "\n", encoding="utf-8-sig")
    else:
        dst.write_bytes(docfix.minimal_docx(paragraphs))


def docx_paragraphs(src: Path) -> list[str]:
    xml = zipfile.ZipFile(src).read("word/document.xml").decode("utf-8")
    out = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        text = "".join(html.unescape(t) for t in re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", p, re.S))
        out.append(text)
    return out


def docx_to_text(src: Path, dst: Path) -> None:
    dst.write_text("\n".join(docx_paragraphs(src)) + "\n", encoding="utf-8-sig")


def text_to_docx(src: Path, dst: Path) -> None:
    from mingo.tools import docfix

    dst.write_bytes(docfix.minimal_docx(data.read_text(src).replace("\r\n", "\n").split("\n")))


def images_to_pdf(src: Path, dst: Path) -> None:
    image(src, dst)


# ---- the map of the steps ----------------------------------------------------------------------------------------

def edges() -> list[Edge]:
    f = frozenset
    out = [Edge(f({a}), b, "python", 1, data.convert) for a, b in data.PAIRS]
    out += [Edge(f(IMAGES - {t}), t, "pillow", 1, image) for t in IMAGES | {".pdf"} if t not in (".jpeg", ".tif")]
    out += [
        Edge(f({".pdf"}), ".txt", "python", 2, pdf_to_text),
        Edge(f({".pdf"}), ".docx", "python", 6, pdf_to_text),  # only the text: Word does it better (cost 3)
        Edge(f({".docx"}), ".txt", "python", 2, docx_to_text),
        Edge(f({".txt", ".md"}), ".docx", "python", 2, text_to_docx),
    ]
    # Word: documents, text, web pages, and PDFs (Word rebuilds the layout of a PDF it opens)
    out += [Edge(f((DOCS | {".txt", ".html", ".pdf"}) - {t}), t, "word", 3 if t != ".txt" else 4, word)
            for t in WORD_FORMATS]
    out += [Edge(f((SHEETS | {".csv"}) - {t}), t, "excel", 3, excel) for t in list(EXCEL_FORMATS) if t != ".txt"]
    out += [Edge(f(SHEETS | {".csv"}), ".pdf", "excel", 3, excel)]
    out += [Edge(f(SLIDES - {t}), t, "powerpoint", 3, powerpoint) for t in SLIDE_FORMATS]
    lo_docs, lo_sheets, lo_slides = DOCS | {".txt", ".html"}, SHEETS | {".csv"}, SLIDES
    for group, targets in ((lo_docs, {".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".html"}),
                           (lo_sheets, {".pdf", ".xlsx", ".xls", ".ods", ".csv", ".html"}),
                           (lo_slides, {".pdf", ".pptx", ".ppt", ".odp"})):
        out += [Edge(f(group - {t}), t, "libreoffice", 5, libreoffice) for t in targets]
    return out


def available_engines() -> set[str]:
    have = {"python"}
    try:
        import PIL  # noqa: F401
        have.add("pillow")
    except ImportError:
        pass
    for engine, prog in (("word", "Word.Application"), ("excel", "Excel.Application"),
                         ("powerpoint", "PowerPoint.Application")):
        if _registered(prog):
            have.add(engine)
    if soffice():
        have.add("libreoffice")
    return have


def norm_ext(ext: str) -> str:
    ext = ext.lower()
    return {".jpeg": ".jpg", ".tif": ".tiff", ".htm": ".html", ".markdown": ".md"}.get(ext, ext)


def route(source: str, target: str, engines: set[str] | None = None, max_steps: int = 3) -> list[Edge] | None:
    """The cheapest chain of steps from one format to another with the engines of this PC; None if there is none."""
    engines = available_engines() if engines is None else engines
    source, target = norm_ext(source), norm_ext(target)
    usable = [e for e in edges() if e.engine in engines]
    queue: list = [(0, 0, source, [])]
    best = {source: 0}
    n = 0
    while queue:
        cost, _, fmt, path = heapq.heappop(queue)
        if fmt == target:
            return path
        if len(path) >= max_steps:
            continue
        for e in usable:
            if fmt in e.sources and cost + e.cost < best.get(e.target, 1 << 30):
                best[e.target] = cost + e.cost
                n += 1
                heapq.heappush(queue, (cost + e.cost, n, e.target, path + [e]))
    return None


def missing_engine(source: str, target: str) -> str | None:
    """Which program would make this conversion possible, in words; None if not even that would."""
    for need, label in (({"word"}, "Word"), ({"excel"}, "Excel"), ({"powerpoint"}, "PowerPoint"),
                        ({"libreoffice"}, "LibreOffice (gratuito)")):
        if route(source, target, {"python", "pillow"} | need):
            return label
    return None


def unique_target(src: Path, target: str) -> Path:
    from mingo.core.actions import unique_path

    return unique_path(src.with_suffix(norm_ext(target)))


def convert(src: Path, target: str, engines: set[str] | None = None) -> Path:
    """Converts `src` into a new file of format `target` next to it and returns its path; `src` is never touched."""
    source, target = norm_ext(src.suffix), norm_ext(target)
    if source == target:
        raise CannotConvert(f"è già un file {NAMES.get(target, target)}")
    steps = route(source, target, engines)
    if steps is None:
        need = missing_engine(source, target)
        raise CannotConvert(f"per convertirlo serve {need}, che su questo PC non trovo" if need else
                            f"non so convertire un file {NAMES.get(source, source)} in {NAMES.get(target, target)}")
    final = unique_target(src, target)
    with tempfile.TemporaryDirectory(prefix="mingo-converti-") as work:
        current = src
        for i, step in enumerate(steps):
            nxt = Path(work) / f"passo{i}{step.target}"
            try:
                step.run(current, nxt)
            except CannotConvert:
                raise
            except data.Unreadable as exc:
                raise CannotConvert(str(exc)) from exc
            except Exception as exc:
                log.exception("conversion step %s → %s with %s failed", current.suffix, step.target, step.engine)
                if _engine_name(step.engine) == "Mingo":  # Mingo's own step: the file itself could not be read
                    raise CannotConvert("il file sembra rovinato, oppure non è davvero del tipo che dice il suo nome "
                                        f"({current.suffix.lstrip('.').upper()})") from exc
                raise CannotConvert(f"{_engine_name(step.engine)} non è riuscito a convertirlo") from exc
            if not nxt.exists():
                raise CannotConvert(f"{_engine_name(step.engine)} non ha creato il file")
            current = nxt
        shutil.move(str(current), final)
    return final


def _engine_name(engine: str) -> str:
    return {"word": "Word", "excel": "Excel", "powerpoint": "PowerPoint", "libreoffice": "LibreOffice"}.get(engine, "Mingo")


def sources_for(target: str, engines: set[str] | None = None) -> set[str]:
    """Every format that can become `target` on this PC."""
    engines = available_engines() if engines is None else engines
    every = {s for e in edges() for s in e.sources} | {e.target for e in edges()}
    return {s for s in every if s != norm_ext(target) and route(s, target, engines)}
