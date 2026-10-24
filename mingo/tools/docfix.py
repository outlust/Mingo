"""Corrects spelling and grammar *inside* a document, keeping Word formatting.

Word stores a paragraph as runs (<w:t> pieces) with their own formatting. Mingo joins the runs,
corrects the paragraph, then spreads the corrected letters back over the original runs with a
character diff, so bold/italic/colours stay where they were. Corrections that change a paragraph
too much (the model rewrote it instead of fixing it) are thrown away.
"""
import difflib
import html
import io
import re
import time
import zipfile
from pathlib import Path

SUPPORTED = {".docx", ".txt", ".md"}
MAX_PARAGRAPHS = 150
MIN_SIMILARITY = 0.8

_PARA_RE = re.compile(r"<w:p[ >].*?</w:p>", re.S)
_TEXT_RE = re.compile(r"<w:t(?P<attrs>(?:\s[^>]*)?)>(?P<text>.*?)</w:t>", re.S)


def distribute(segments: list[str], corrected: str) -> list[str]:
    """Spread `corrected` over the original pieces: unchanged letters stay in their piece,
    replacements and insertions go to the piece where the change starts."""
    original = "".join(segments)
    owner = [i for i, seg in enumerate(segments) for _ in seg]
    out = ["" for _ in segments]
    if not owner:
        if segments:
            out[0] = corrected
        return out
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, original, corrected, autojunk=False).get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                out[owner[i1 + k]] += corrected[j1 + k]
        elif op in ("replace", "insert"):
            target = owner[i1] if i1 < len(owner) else owner[-1]
            if op == "insert" and i1 > 0:
                target = owner[i1 - 1]
            out[target] += corrected[j1:j2]
    return out


def acceptable(before: str, after: str) -> bool:
    if not after.strip() or after == before:
        return False
    ratio = difflib.SequenceMatcher(None, before, after, autojunk=False).ratio()
    return ratio >= MIN_SIMILARITY and 0.7 <= len(after) / max(1, len(before)) <= 1.3


def _worth_checking(text: str) -> bool:
    return len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", text)) >= 3


def _fix_paragraphs(paragraphs: list[str], correct, deadline: float) -> dict[int, str]:
    fixed = {}
    for i, text in enumerate(paragraphs[:MAX_PARAGRAPHS]):
        if time.time() > deadline:
            break
        if not _worth_checking(text):
            continue
        lead = text[: len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()):]
        after = lead + correct(text.strip()).strip() + tail
        if acceptable(text, after):
            fixed[i] = after
    return fixed


def _docx(data: bytes, correct, deadline: float) -> tuple[bytes, list[tuple[str, str]]]:
    zin = zipfile.ZipFile(io.BytesIO(data))
    xml = zin.read("word/document.xml").decode("utf-8")
    paragraphs = []
    for m in _PARA_RE.finditer(xml):
        block = m.group(0)
        if "<w:p " in block[1:] or "<w:p>" in block[1:]:
            continue  # text boxes nest paragraphs: leave them alone
        pieces = list(_TEXT_RE.finditer(block))
        if pieces:
            paragraphs.append((m, pieces, [html.unescape(p.group("text")) for p in pieces]))
    fixed = _fix_paragraphs(["".join(segs) for _, _, segs in paragraphs], correct, deadline)
    if not fixed:
        return data, []
    changes, out, last = [], [], 0
    for i, (m, pieces, segs) in enumerate(paragraphs):
        if i not in fixed:
            continue
        new_segs = distribute(segs, fixed[i])
        block, rebuilt, pos = m.group(0), [], 0
        for piece, text in zip(pieces, new_segs):
            attrs = piece.group("attrs") or ""
            if "xml:space" not in attrs:
                attrs += ' xml:space="preserve"'
            rebuilt.append(block[pos:piece.start()])
            rebuilt.append(f"<w:t{attrs}>{html.escape(text, quote=False)}</w:t>")
            pos = piece.end()
        rebuilt.append(block[pos:])
        out.append(xml[last:m.start()])
        out.append("".join(rebuilt))
        last = m.end()
        changes.append(("".join(segs), fixed[i]))
    out.append(xml[last:])
    new_xml = "".join(out).encode("utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zout:
        for info in zin.infolist():
            payload = new_xml if info.filename == "word/document.xml" else zin.read(info.filename)
            zout.writestr(info, payload, compress_type=info.compress_type)
    return buf.getvalue(), changes


def _text(data: bytes, correct, deadline: float) -> tuple[bytes, list[tuple[str, str]]]:
    bom = data.startswith(b"\xef\xbb\xbf")
    try:
        text, encoding = data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        text, encoding = data.decode("cp1252"), "cp1252"
    parts = re.split(r"(\n\s*\n)", text)
    paragraphs = parts[::2]
    fixed = _fix_paragraphs(paragraphs, correct, deadline)
    if not fixed:
        return data, []
    changes = [(paragraphs[i], fixed[i]) for i in sorted(fixed)]
    for i, value in fixed.items():
        parts[i * 2] = value
    new = "".join(parts).encode(encoding)
    return (b"\xef\xbb\xbf" + new if bom else new), changes


def correct_file(path: Path, correct, time_budget: float = 240.0) -> tuple[bytes, list[tuple[str, str]]]:
    """Returns (new file bytes, [(paragraph before, after)]). Nothing is written here."""
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError("Per ora correggo dentro i file Word (.docx) e di testo (.txt, .md).")
    data = path.read_bytes()
    deadline = time.time() + time_budget
    return _docx(data, correct, deadline) if ext == ".docx" else _text(data, correct, deadline)
