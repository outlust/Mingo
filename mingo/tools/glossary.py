"""The words of a course: the names and difficult terms of your notes and slides («Robespierre», «girondini»,
«ribosoma»), given to the voice recogniser so it writes them right during a live transcription.

Whisper takes a short text that it treats as what was said before: a list of the course's words there makes it
spell them as written in your material. Only rare words are worth it: «rivoluzione» it already knows. Rare means
heard less than RARE times in the Italian word list (pyspellchecker's, ~445 million words of real speech).
A rare word written in small letters that the Italian dictionary does not know must appear at least twice: once
is more likely a typo in your notes, and the recogniser would learn the typo.
"""
import logging
import re
import time
import zipfile
from collections import Counter
from pathlib import Path

from mingo.tools import italian

log = logging.getLogger(__name__)

RARE = 1000
MAX_PROMPT = 300  # characters of words: with the last thing said, well inside Whisper's prompt (224 tokens)
TYPES = {".pdf", ".pptx", ".docx", ".odt", ".odp", ".md", ".markdown", ".txt"}
MAX_TEXT = 200_000  # characters read from one file
STOP = set("""della delle dello degli dei del alla alle allo agli nella nelle nello negli sulla sulle sullo sugli
dalla dalle dallo dagli questo questa questi queste quello quella quelli quelle anche come dove quando perché
perche sono essere stato stata hanno aveva molto molti molte tutto tutti tutte ogni altro altra altri altre
loro nostro nostra vostro vostra mentre quindi però pero cioè cioe ancora sempre circa""".split())
_TOKEN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+")


def read(path: Path, budget: int = MAX_TEXT) -> str:
    """All the text of a file: every slide, every page (up to 40), the whole note. "" if it cannot be read."""
    ext = path.suffix.lower()
    try:
        if path.stat().st_size > 60 * 1024 * 1024:
            return ""
        if ext in (".md", ".markdown", ".txt"):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read(budget)
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            if reader.is_encrypted:
                return ""
            out = []
            for page in reader.pages[:40]:
                out.append(page.extract_text() or "")
                if sum(map(len, out)) > budget:
                    break
            return " ".join(out)[:budget]
        if ext in (".pptx", ".docx", ".odt", ".odp"):
            with zipfile.ZipFile(path) as z:
                parts = sorted(n for n in z.namelist() if re.fullmatch(
                    r"ppt/slides/slide\d+\.xml|ppt/notesSlides/notesSlide\d+\.xml|word/document\.xml|content\.xml", n))
                out = []
                for part in parts:
                    with z.open(part) as f:  # only a piece of each: a tiny file can unpack to hundreds of MB
                        xml = f.read(budget).decode("utf-8", errors="ignore")
                    # each paragraph on its own line: a title is not glued to the sentence after it
                    out.append(re.sub(r"<[^>]+>", "", re.sub(r"</(?:a:p|w:p|text:p|text:h)>", "\n", xml)))
                    if sum(map(len, out)) > budget:
                        break
                return "\n".join(out)[:budget]
    except Exception:
        log.debug("cannot read the words of %s", path, exc_info=True)
    return ""


def course_files(document: Path | None, generic: set[Path], most: int = 8, days: int = 120) -> list[Path]:
    """The files of the course next to the document: slides, PDFs and notes of its folder, the newest first.
    None when its folder is a generic one (the Desktop, Documents, Downloads): its files are not one course."""
    if document is None or document.parent.resolve() in {g.resolve() for g in generic}:
        return []
    found = []
    try:
        for p in document.parent.iterdir():
            if p.is_file() and p.suffix.lower() in TYPES and p != document and not p.name.startswith(("~$", ".")):
                if time.time() - p.stat().st_mtime < days * 86400:
                    found.append(p)
    except OSError:
        return []
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)[:most]


def terms(texts: list[str], max_chars: int = MAX_PROMPT) -> list[str]:
    """The rare words of the texts, the most used first, written as in the material («Robespierre», «DNA»)."""
    count: Counter = Counter()
    forms: dict[str, Counter] = {}
    first: dict[str, int] = {}
    for text in texts:
        for m in _TOKEN.finditer(text):
            word = m.group(0)
            low = word.lower()
            acronym = 2 <= len(word) <= 6 and word.isupper()
            if (len(word) < 4 and not acronym) or low in STOP:
                continue
            count[low] += 1
            forms.setdefault(low, Counter())[word] += 1
            first.setdefault(low, len(first))
    words = italian._words()
    frequency = words.word_frequency if words else None
    picked = []
    for low, n in count.items():
        shown = forms[low].most_common(1)[0][0]
        heard = frequency[low] if frequency is not None and low in frequency.dictionary else 0
        acronym = shown.isupper() and len(shown) <= 6 and heard < RARE  # «DNA»; «IL» of a title in capitals is «il»
        if (len(shown) < 4 and not acronym) or heard >= RARE:
            continue  # the recogniser knows it already
        if shown[0].islower() and not acronym and n < 2 and not italian.known(low):
            continue  # once, and not Italian: more likely a typo in the notes
        if shown.isupper() and not acronym:
            shown = shown.capitalize()  # a TITLE IN CAPITALS: the word, not the shouting
        picked.append((n * (2 if shown[0].isupper() else 1), -first[low], shown))
    out, size = [], 0
    for _, _, shown in sorted(picked, reverse=True):
        if size + len(shown) + 2 > max_chars:
            break
        out.append(shown)
        size += len(shown) + 2
    return out
