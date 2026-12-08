"""Corrects a document *inside the file*, keeping its formatting: Word (.docx), LibreOffice (.odt, .ods, .odp),
PowerPoint (.pptx), Excel (.xlsx), Markdown (.md, Obsidian notes) and plain text (.txt). A PDF cannot be changed
inside without spoiling its layout: its text is corrected into a new Word file next to it (pdf_to_docx).

Office files store a paragraph as pieces (runs) with their own formatting. Mingo joins the pieces, corrects
the paragraph, then spreads the corrected letters back over the original pieces with a character diff, so
bold/italic/colours stay where they were. In Markdown only the words are corrected: code, links, tags, maths
and the markup (#, -, >, tables) are never touched. Corrections that change a paragraph too much (the model
rewrote it instead of fixing it) are thrown away.
"""
import difflib
import html
import io
import re
import time
import zipfile
from pathlib import Path

SUPPORTED = {".docx", ".odt", ".ods", ".odp", ".pptx", ".xlsx", ".txt", ".md", ".markdown", ".pdf"}
IN_PLACE = SUPPORTED - {".pdf"}  # corrected inside the file; a PDF gets a corrected Word copy instead
KINDS = "Word, Excel, PowerPoint, LibreOffice, PDF, Markdown o testo"
MAX_PARAGRAPHS = 400
MIN_SIMILARITY = 0.8

_PARA_RE = re.compile(r"<w:p[ >].*?</w:p>", re.S)
_TEXT_RE = re.compile(r"<w:t(?P<attrs>(?:\s[^>]*)?)>(?P<text>.*?)</w:t>", re.S)
# (which files of the package, a paragraph, a piece of its text, how a nested paragraph starts)
FORMATS = {
    ".docx": (lambda n: n == "word/document.xml", _PARA_RE, _TEXT_RE, ("<w:p ", "<w:p>")),
    ".pptx": (lambda n: re.fullmatch(r"ppt/slides/slide\d+\.xml", n) is not None,
              re.compile(r"<a:p>.*?</a:p>", re.S), re.compile(r"<a:t(?P<attrs>(?:\s[^>]*)?)>(?P<text>.*?)</a:t>", re.S),
              ("<a:p>",)),
    ".odt": (lambda n: n == "content.xml", re.compile(r"<text:(?P<tag>p|h)[ >].*?</text:(?P=tag)>", re.S),
             re.compile(r"(?<=>)(?P<text>[^<]+)(?=<)"), ("<text:p ", "<text:p>", "<text:h ")),
    # Excel keeps the text of the cells once, in the shared strings (a cell with a number or a formula has none):
    # one <si> is one cell's text, maybe in pieces with their own formatting (<r><t>)
    ".xlsx": (lambda n: n == "xl/sharedStrings.xml", re.compile(r"<si>.*?</si>", re.S),
              re.compile(r"<t(?P<attrs>(?:\s[^>]*)?)>(?P<text>.*?)</t>", re.S), ("<si>",)),
}
FORMATS[".ods"] = FORMATS[".odp"] = FORMATS[".odt"]  # Calc and Impress keep their text like Writer does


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


def _fix_paragraphs(paragraphs: list[str], correct, deadline: float, concepts: list | None = None) -> dict[int, str]:
    """`correct` gives the corrected text (checked here), or (text, wrong concepts) already checked, or None."""
    fixed = {}
    for i, text in enumerate(paragraphs[:MAX_PARAGRAPHS]):
        if time.time() > deadline:
            break
        if not _worth_checking(text):
            continue
        lead = text[: len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()):]
        result = correct(text.strip())
        if not result:
            continue
        if isinstance(result, tuple):
            after = lead + result[0].strip() + tail
            if after != text:
                fixed[i] = after
                if concepts is not None:
                    concepts += result[1]
            continue
        after = lead + result.strip() + tail
        if acceptable(text, after):
            fixed[i] = after
    return fixed


def _package(data: bytes, ext: str, correct, deadline: float, concepts=None) -> tuple[bytes, list[tuple[str, str]]]:
    """Word, LibreOffice and PowerPoint files: zip packages of XML."""
    members, para_re, text_re, nested = FORMATS[ext]
    zin = zipfile.ZipFile(io.BytesIO(data))
    names = sorted((n for n in zin.namelist() if members(n)), key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n)])
    xmls = {n: zin.read(n).decode("utf-8") for n in names}
    paragraphs = []
    for name in names:
        for m in para_re.finditer(xmls[name]):
            block = m.group(0)
            if any(tag in block[1:] for tag in nested):
                continue  # text boxes and notes nest paragraphs: leave them alone
            pieces = list(text_re.finditer(block))
            if pieces:
                paragraphs.append((name, m, pieces, [html.unescape(p.group("text")) for p in pieces]))
    fixed = _fix_paragraphs(["".join(segs) for *_, segs in paragraphs], correct, deadline, concepts)
    if not fixed:
        return data, []
    changes, new_xml = [], {}
    for name in names:
        xml, out, last = xmls[name], [], 0
        for i, (pname, m, pieces, segs) in enumerate(paragraphs):
            if pname != name or i not in fixed:
                continue
            new_segs = distribute(segs, fixed[i])
            block, rebuilt, pos = m.group(0), [], 0
            for piece, text in zip(pieces, new_segs):
                rebuilt.append(block[pos:piece.start("text")])
                if ext in (".docx", ".xlsx") and "xml:space" not in (piece.group("attrs") or ""):
                    rebuilt[-1] = rebuilt[-1][:-1] + ' xml:space="preserve">'  # keep the spaces at the ends
                rebuilt.append(html.escape(text, quote=False))
                pos = piece.end("text")
            rebuilt.append(block[pos:])
            out.append(xml[last:m.start()])
            out.append("".join(rebuilt))
            last = m.end()
            changes.append(("".join(segs), fixed[i]))
        out.append(xml[last:])
        new_xml[name] = "".join(out).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zout:
        for info in zin.infolist():
            payload = new_xml.get(info.filename) or zin.read(info.filename)
            zout.writestr(info, payload, compress_type=info.compress_type)
    return buf.getvalue(), changes


def _docx(data: bytes, correct, deadline: float, concepts=None) -> tuple[bytes, list[tuple[str, str]]]:
    return _package(data, ".docx", correct, deadline, concepts)


# ---- Markdown: only the words are corrected ------------------------------------------------------

_MD_PREFIX = re.compile(r"^(\s*(?:#{1,6}\s+|[-*+]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+|>\s*)*)")
_MD_PROTECT = re.compile(
    r"`[^`]*`|\$[^$]+\$|\[\[[^\]]*\]\]|!?\[(?=[^\]]*\]\()|\]\([^)]*\)|<[^>]+>|https?://\S+|(?<!\w)#[\w/-]+|"
    r"\*\*|__|\*|(?<!\w)_|_(?!\w)|~~|==|\^\[|\[\^[^\]]*\]")


def _mask(text: str) -> tuple[str, list[str]]:
    kept = []

    def hide(m):
        kept.append(m.group(0))
        return f"⟦{len(kept) - 1}⟧"
    return _MD_PROTECT.sub(hide, text), kept


def _unmask(text: str, kept: list[str]) -> str | None:
    if re.findall(r"⟦(\d+)⟧", text) != [str(i) for i in range(len(kept))]:
        return None  # the AI lost or moved a piece of markup: this line stays as it was
    return re.sub(r"⟦(\d+)⟧", lambda m: kept[int(m.group(1))], text)


def markdown_lines(text: str) -> list[tuple[int, str, str]]:
    """(line number, markup prefix, words) of each line that holds words: not code, front matter, tables, html."""
    out, fence, lines = [], None, text.split("\n")
    front = bool(lines) and lines[0].strip() == "---"
    for i, line in enumerate(lines):
        stripped = line.strip()
        if front:
            if i > 0 and stripped in ("---", "..."):
                front = False
            continue
        if fence:
            if stripped.startswith(fence):
                fence = None
            continue
        if stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            continue
        if not stripped or stripped.startswith(("|", "<", "$$", "[^")) or re.fullmatch(r"[-*_=\s]{3,}", stripped) \
                or line.startswith(("    ", "\t")):
            continue
        prefix = _MD_PREFIX.match(line).group(1)
        out.append((i, prefix, line[len(prefix):]))
    return out


def _markdown(data: bytes, correct, deadline: float, concepts=None) -> tuple[bytes, list[tuple[str, str]]]:
    bom = data.startswith(b"\xef\xbb\xbf")
    text = data.decode("utf-8-sig", errors="replace")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    targets = markdown_lines("\n".join(lines))
    masked = [_mask(words) for _, _, words in targets]
    found: list = []
    fixed = _fix_paragraphs([m for m, _ in masked], correct, deadline, found)
    changes = []
    for k, after in fixed.items():
        i, prefix, words = targets[k]
        new_words = _unmask(after, masked[k][1])
        if new_words is None or new_words == words:
            continue
        lines[i] = prefix + new_words
        changes.append((words, new_words))
    if concepts is not None:
        concepts += found
    if not changes:
        return data, []
    new = newline.join(lines).encode("utf-8")
    return (b"\xef\xbb\xbf" + new if bom else new), changes


def _text(data: bytes, correct, deadline: float, concepts=None) -> tuple[bytes, list[tuple[str, str]]]:
    bom = data.startswith(b"\xef\xbb\xbf")
    try:
        text, encoding = data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        text, encoding = data.decode("cp1252"), "cp1252"
    parts = re.split(r"(\n\s*\n)", text)
    paragraphs = parts[::2]
    fixed = _fix_paragraphs(paragraphs, correct, deadline, concepts)
    if not fixed:
        return data, []
    changes = [(paragraphs[i], fixed[i]) for i in sorted(fixed)]
    for i, value in fixed.items():
        parts[i * 2] = value
    new = "".join(parts).encode(encoding)
    return (b"\xef\xbb\xbf" + new if bom else new), changes


# ---- PDF: the corrected text goes into a new Word file -----------------------------------------------------

class NoText(ValueError):
    """A PDF with no text to read: a scan or a photo, or protected by a password."""


def pdf_paragraphs(path: Path, max_pages: int = 60) -> list[str]:
    """The paragraphs of a PDF: its lines joined back together. A PDF keeps lines, not paragraphs: a line that ends a
    sentence and is clearly shorter than the others ends a paragraph; «parola-» at the end of a line is rejoined."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        raise NoText("encrypted")
    paragraphs: list[str] = []
    for page in reader.pages[:max_pages]:
        lines = [ln.rstrip() for ln in (page.extract_text() or "").replace("\r", "").split("\n")]
        full = max((len(ln.strip()) for ln in lines), default=0)
        current = ""
        for line in lines:
            stripped = line.strip()
            if not stripped:
                if current:
                    paragraphs.append(current)
                current = ""
                continue
            if current.endswith("-") and current[-2:-1].isalpha() and stripped[:1].islower():
                current = current[:-1] + stripped
            else:
                current = f"{current} {stripped}" if current else stripped
            if re.search(r"[.!?:»\"]$", stripped) and len(stripped) < 0.8 * full:
                paragraphs.append(current)
                current = ""
        if current:
            paragraphs.append(current)
    if sum(len(p) for p in paragraphs) < 40:
        raise NoText("scan")
    return paragraphs


def docx_paragraphs(path: Path, lists: bool = False) -> list[str]:
    """The text of a Word file, one paragraph per item (the outline needs the lines as they were written).
    lists: a line of a Word list (bullets, numbers) starts with «- » as if typed by hand, so the outline keeps it
    under «fasi:» (seen on the real PC: Word's bullets are not in the text)."""
    import html
    import zipfile

    z = zipfile.ZipFile(path)
    xml = z.read("word/document.xml").decode("utf-8")
    listed: set[str] = set()  # the styles that number their paragraphs («Punto elenco»)
    if lists and "word/styles.xml" in z.namelist():
        styles = z.read("word/styles.xml").decode("utf-8")
        listed = {m.group(1) for m in re.finditer(r'<w:style\b[^>]*w:styleId="([^"]+)"[^>]*>((?:(?!</w:style>).)*)',
                                                   styles, re.S) if "<w:numPr>" in m.group(2)}
    out = []
    for p in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        text = "".join(html.unescape(t) for t in re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", p, re.S))
        if lists and text.strip():
            num = re.search(r'<w:numId w:val="(\d+)"', p)  # numId 0: numbering taken away
            style = re.search(r'<w:pStyle w:val="([^"]+)"', p)
            if (num.group(1) != "0") if num else bool(style and style.group(1) in listed):
                text = "- " + text
        out.append(text)
    return out


def minimal_docx(paragraphs: list[str]) -> bytes:
    """A plain Word file with these paragraphs, marked as Italian (Word's own spell check works on it)."""
    def para(text: str) -> str:
        return ('<w:p><w:r><w:rPr><w:lang w:val="it-IT"/></w:rPr><w:t xml:space="preserve">'
                f"{html.escape(text, quote=False)}</w:t></w:r></w:p>")
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.'
        'openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.'
        'openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
        f'wordprocessingml.document.main+xml"/>{_SETTINGS_TYPE}</Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.'
        'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.'
        'org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships '
        f'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{_SETTINGS_REL}</Relationships>',
        "word/settings.xml": _SETTINGS,
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {ns}><w:body>'
        + "".join(para(p) for p in paragraphs) + "</w:body></w:document>",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return buf.getvalue()


_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
# Without it Word opens the file in «Modalità compatibilità», as if made by Word 2007 (seen on the real PC with a
# file made by «crea un file word»): 15 is today's Word
_SETTINGS = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:settings xmlns:w="{_W}"><w:compat>'
             '<w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/>'
             '</w:compat></w:settings>')
_SETTINGS_TYPE = ('<Override PartName="/word/settings.xml" '
                  'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>')
_SETTINGS_REL = f'<Relationship Id="rIdSettings" Type="{_REL}/settings" Target="settings.xml"/>'


def outline_docx(lines: list[tuple[str, str, str | None]]) -> bytes:
    """Study notes as a real Word document: titles in the «Titolo 1» style (they show in the navigation pane) and
    points/details as real bulleted lists on two levels, so Word can restyle them in one go. lines: (kind, text,
    note) from review.outline_lines; a corrected line gets its note as a yellow highlighted remark."""
    def run(text: str, extra: str = "") -> str:
        return (f'<w:r><w:rPr><w:lang w:val="it-IT"/>{extra}</w:rPr><w:t xml:space="preserve">'
                f"{html.escape(text, quote=False)}</w:t></w:r>")

    body = []
    for kind, text, note in lines:
        if kind == "h":
            body.append(f'<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr>{run(text)}</w:p>')
            continue
        level = 0 if kind == "p" else 1
        mark = run(f"  ({note})", '<w:highlight w:val="yellow"/>') if note else ""
        body.append(f'<w:p><w:pPr><w:pStyle w:val="ListParagraph"/><w:numPr><w:ilvl w:val="{level}"/>'
                    f'<w:numId w:val="1"/></w:numPr></w:pPr>{run(text)}{mark}</w:p>')
    styles = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{_W}">'
        '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="22"/>'
        '<w:lang w:val="it-IT"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="80"/></w:pPr>'
        '</w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
        '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="100"/>'
        '<w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:color w:val="2F5496"/><w:sz w:val="30"/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/>'
        '<w:basedOn w:val="Normal"/><w:qFormat/><w:pPr><w:ind w:left="720"/><w:contextualSpacing/></w:pPr></w:style>'
        '</w:styles>')
    numbering = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:numbering xmlns:w="{_W}">'
        '<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
        '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>'
        '<w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl>'
        '<w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="–"/><w:lvlJc w:val="left"/>'
        '<w:pPr><w:ind w:left="1440" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>'
        '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>')
    main = "application/vnd.openxmlformats-officedocument.wordprocessingml"
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.'
        'openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.'
        'openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/word/document.xml" ContentType="{main}.document.main+xml"/>'
        f'<Override PartName="/word/styles.xml" ContentType="{main}.styles+xml"/>'
        f'<Override PartName="/word/numbering.xml" ContentType="{main}.numbering+xml"/>{_SETTINGS_TYPE}</Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.'
        'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.'
        'org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships '
        'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{_REL}/styles" Target="styles.xml"/>'
        f'<Relationship Id="rId2" Type="{_REL}/numbering" Target="numbering.xml"/>{_SETTINGS_REL}</Relationships>',
        "word/settings.xml": _SETTINGS,
        "word/styles.xml": styles,
        "word/numbering.xml": numbering,
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{_W}">'
        f'<w:body>{"".join(body)}</w:body></w:document>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return buf.getvalue()


def pdf_to_docx(path: Path, correct, deadline: float, concepts=None) -> tuple[bytes, list[tuple[str, str]]]:
    """(a Word file with the PDF's text corrected, the changes); the PDF itself is never touched."""
    paragraphs = pdf_paragraphs(path)
    fixed = _fix_paragraphs(paragraphs, correct, deadline, concepts)
    if not fixed:
        return b"", []
    changes = [(paragraphs[i], fixed[i]) for i in sorted(fixed)]
    return minimal_docx([fixed.get(i, p) for i, p in enumerate(paragraphs)]), changes


def corrected_copy_name(path: Path) -> Path:
    return path.with_name(f"{path.stem} (corretto).docx")


def correct_file(path: Path, correct, time_budget: float = 240.0, concepts: list | None = None) -> tuple[bytes, list[tuple[str, str]]]:
    """Returns (new file bytes, [(paragraph before, after)]); wrong concepts found are added to `concepts`.
    Nothing is written here. For a PDF the bytes are a new Word file (corrected_copy_name), not a PDF."""
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"Correggo i file {KINDS}.")
    deadline = time.time() + time_budget
    if ext == ".pdf":
        return pdf_to_docx(path, correct, deadline, concepts)
    data = path.read_bytes()
    if ext in FORMATS:
        return _package(data, ext, correct, deadline, concepts)
    if ext in (".md", ".markdown"):
        return _markdown(data, correct, deadline, concepts)
    return _text(data, correct, deadline, concepts)
