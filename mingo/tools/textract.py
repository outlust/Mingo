"""Reads the first lines of common documents so Mingo can tell what they are about (all local)."""
import html
import logging
import re
import zipfile
from pathlib import Path

from mingo.tools import ocr

log = logging.getLogger(__name__)
logging.getLogger("pypdf").setLevel(logging.ERROR)  # damaged PDFs are common, not worth a log line

MAX_CHARS = 2000
OFFICE_PARTS = {
    ".docx": ["word/document.xml"],
    ".xlsx": ["xl/sharedStrings.xml"],
    ".pptx": [f"ppt/slides/slide{i}.xml" for i in range(1, 4)],
    ".odt": ["content.xml"], ".ods": ["content.xml"], ".odp": ["content.xml"],
}
PLAIN = {".txt", ".md", ".csv", ".rtf", ".eml"}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]


def _office(path: Path, parts: list[str]) -> str:
    chunks = []
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        for part in parts:
            if part in names:
                with z.open(part) as f:  # read only the start: a tiny file can unpack to hundreds of MB
                    xml = f.read(400_000).decode("utf-8", errors="ignore")
                chunks.append(html.unescape(re.sub(r"<[^>]+>", " ", xml)))  # «&gt;», «&amp;»: the characters
            if sum(len(c) for c in chunks) > MAX_CHARS * 2:
                break
    return " ".join(chunks)


def _pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            return ""
        text = []
        for page in reader.pages[:2]:
            text.append(page.extract_text() or "")
            if sum(len(t) for t in text) > MAX_CHARS:
                break
        res = " ".join(text).strip()
        if res:
            return res
    except Exception:
        pass

    # Fallback su motore nativo zlib stream di inspector
    try:
        from mingo.tools.inspector import extract_text_native
        return extract_text_native(path)
    except Exception:
        return ""


def extract_text(path: Path) -> str:
    ext = path.suffix.lower()
    try:
        if path.stat().st_size > 60 * 1024 * 1024:
            return ""
        if ext == ".pdf":
            return _clean(_pdf(path))
        if ext in OFFICE_PARTS:
            return _clean(_office(path, OFFICE_PARTS[ext]))
        if ext in PLAIN:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return _clean(f.read(MAX_CHARS * 2))
        if ext in ocr.IMAGES:  # a photo of a receipt, a scanned bill: the OCR built into Windows
            return _clean(ocr.read_image(path))
    except Exception:
        log.debug("cannot read text from %s", path, exc_info=True)
    return ""
