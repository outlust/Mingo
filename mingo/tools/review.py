"""Correcting and tidying the text you are writing (in Word or any other program) with the local AI.

Three ways: "correggi" fixes spelling, grammar, style and wrong concepts of the whole text; the live mode
does the same sentence by sentence while you write; "schematizza" turns notes taken in a hurry into tidy
study notes. Wrong concepts are never changed silently: they come back with what was written, what is
right and why, so Mingo can highlight them and you can check.
"""
import difflib
import json
import re

FIX_SYSTEM = (
    "Sei un correttore e tutor italiano. Ti do un pezzo di testo (appunti, una relazione, una mail). Correggi: "
    "ortografia, grammatica, accenti e punteggiatura; le frasi poco chiare o ripetitive, rendendole chiare senza "
    "cambiare il senso né il modo di scrivere; gli errori di contenuto: se un'affermazione è sbagliata (un fatto, "
    "una data, una formula, un concetto di scienze, storia, diritto, economia…) scrivi quella giusta. Ogni errore "
    "di contenuto va anche in «concetti»: cosa c'era scritto, cosa è giusto (le parole esatte che hai messo nel "
    "testo) e perché. Se non sei sicuro che sia un errore, non cambiarlo. Non aggiungere informazioni nuove. /no_think"
)
CONCEPTS = {"type": "array", "items": {"type": "object", "properties": {
    "sbagliato": {"type": "string"}, "giusto": {"type": "string"}, "perche": {"type": "string"}},
    "required": ["sbagliato", "giusto", "perche"]}}
FIX_SCHEMA = {"type": "object", "properties": {"testo": {"type": "string"}, "concetti": CONCEPTS},
              "required": ["testo", "concetti"]}

OUTLINE_SYSTEM = (
    "Sei un tutor italiano. Ti do appunti presi di fretta (frasi spezzate, abbreviazioni, errori, cose sentite male). "
    "Trasformali in appunti ordinati su cui si possa studiare senza riscriverli: dividili in sezioni con un titolo "
    "breve, scrivi i concetti come punti chiari e completi, con i dettagli sotto. Tieni TUTTE le informazioni e il "
    "senso che ha dato chi li ha scritti, sciogli le abbreviazioni, non inventare niente di nuovo. Se c'è un "
    "concetto sbagliato o capito male, nel punto scrivi quello giusto e mettilo anche in «correzioni» (cosa c'era "
    "scritto, cosa è giusto con le parole esatte del punto, perché). Se non sei sicuro che sia sbagliato, lascialo "
    "com'è. /no_think"
)
OUTLINE_SCHEMA = {
    "type": "object",
    "properties": {
        "sezioni": {"type": "array", "items": {"type": "object", "properties": {
            "titolo": {"type": "string"},
            "punti": {"type": "array", "items": {"type": "object", "properties": {
                "testo": {"type": "string"}, "dettagli": {"type": "array", "items": {"type": "string"}}},
                "required": ["testo", "dettagli"]}}},
            "required": ["titolo", "punti"]}},
        "correzioni": CONCEPTS,
    },
    "required": ["sezioni", "correzioni"],
}
OUTLINE_WORDS = 600
CHECK_TITLE = "Da ricontrollare"
ABBREVIATIONS = {"es", "ecc", "etc", "pag", "pagg", "prof", "prof.ssa", "dott", "dr", "sig", "sig.ra", "cap", "art",
                 "vol", "n", "nr", "fig", "tab", "cfr", "ca", "max", "min", "s", "p", "ss"}

_TOKEN = re.compile(r"\s+|\w+|[^\w\s]")


def worth_checking(text: str) -> bool:
    return len(re.findall(r"[A-Za-zÀ-ÿ]{2,}", text)) >= 3


def acceptable(before: str, after: str, concepts: list) -> bool:
    """The model fixed the text instead of writing something else (an answer, a summary, half of it)."""
    if not after.strip() or after.strip() == before.strip():
        return False
    if not 0.5 <= len(after) / max(1, len(before)) <= 1.8:
        return False
    ratio = difflib.SequenceMatcher(None, before.lower(), after.lower(), autojunk=False).ratio()
    return ratio >= (0.3 if concepts else 0.5)


def _concepts(data: dict, key: str) -> list[dict]:
    out = []
    for c in data.get(key) or []:
        wrong, right, why = (str(c.get(k, "")).strip() for k in ("sbagliato", "giusto", "perche"))
        if right and wrong and wrong.lower() != right.lower():
            out.append({"sbagliato": wrong, "giusto": right, "perche": why})
    return out


def fix(llm, text: str, before: str = "") -> tuple[str, list[dict]] | None:
    """The corrected text and its wrong concepts, or None when there is nothing (sure) to change."""
    body = text.strip()
    if not worth_checking(body):
        return None
    prompt = (f"Testo che viene prima (solo per capire il discorso, non correggerlo): {before[-400:]}\n\n"
              f"Testo da correggere: {body}") if before.strip() else body
    raw = llm.chat(FIX_SYSTEM, prompt, max_tokens=max(300, len(body) // 2 + 200), temperature=0.1, schema=FIX_SCHEMA)
    data = json.loads(raw)
    after = str(data.get("testo", "")).strip().strip("«»\"")
    concepts = _concepts(data, "concetti")
    if not acceptable(body, after, concepts):
        return None
    lead, tail = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
    return lead + after + tail, concepts


def edits(before: str, after: str) -> list[tuple[int, int, str]]:
    """The smallest replacements (start, end, new text) that turn `before` into `after`, last first, so they
    can be applied one by one to a document without moving the ones still to do (and keep its formatting)."""
    a, b = _TOKEN.findall(before), _TOKEN.findall(after)
    starts, pos = [], 0
    for tok in a:
        starts.append(pos)
        pos += len(tok)
    starts.append(pos)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            out.append((starts[i1], starts[i2], "".join(b[j1:j2])))
    return out[::-1]


def changed_span(before: str, after: str) -> tuple[int, int]:
    """Where `after` differs from `before` (in `after`), to highlight a correction the model did not place."""
    ops = [o for o in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes() if o[0] != "equal"]
    if not ops:
        return 0, 0
    return ops[0][3], ops[-1][4]


def concept_spans(before: str, after: str, concepts: list[dict]) -> list[tuple[int, int, str]]:
    """(start, end, note) in `after` for each wrong concept that was corrected: to highlight and comment."""
    spans, low = [], after.lower()
    for c in concepts:
        i = low.find(c["giusto"].lower())
        start, end = (i, i + len(c["giusto"])) if i >= 0 else changed_span(before, after)
        if end > start:
            spans.append((start, end, note(c)))
    return spans


def note(c: dict) -> str:
    why = c["perche"].rstrip(".")
    return f"Mingo: avevi scritto «{c['sbagliato']}», ma è «{c['giusto']}»." + (f" {why[:1].upper()}{why[1:]}." if why else "")


def finished_sentences(text: str, cursor: int | None = None) -> list[tuple[int, int]]:
    """The sentences already finished: they end with . ? ! followed by a space or the end of the text, before
    the cursor. With cursor=None the whole paragraph is finished (the writer went on to the next one)."""
    out, start = [], 0
    for m in re.finditer(r"[.?!…]+[»\"')]*(?=\s|$)", text):
        end = m.end()
        if cursor is not None and end > cursor:
            break
        before = text[start:m.start()].split()
        last = before[-1].lower() if before else ""
        if m.group(0).startswith(".") and (last in ABBREVIATIONS or re.fullmatch(r"\d{1,3}|[a-z]", last)):
            continue  # "es. ", "prof. ", "1. " in a list: not the end of a sentence
        out.append((start, end))
        start = end
    if cursor is None and text[start:].strip():
        out.append((start, len(text.rstrip())))
    return [(s + len(text[s:e]) - len(text[s:e].lstrip()), e) for s, e in out if text[s:e].strip()]


# ---- notes taken in a hurry -> study notes --------------------------------------------------------

def _chunks(text: str, size: int = OUTLINE_WORDS) -> list[str]:
    parts, current = [], []
    for para in [p for p in text.split("\n") if p.strip()]:
        if current and sum(len(p.split()) for p in current) + len(para.split()) > size:
            parts.append("\n".join(current))
            current = []
        current.append(para)
    if current:
        parts.append("\n".join(current))
    return parts


def outline(llm, text: str, on_progress=None) -> dict:
    """{"sezioni": [{"titolo", "punti": [{"testo", "dettagli"}]}], "correzioni": [...]} for the whole text."""
    sections, fixes = [], []
    parts = _chunks(text)
    for i, part in enumerate(parts, 1):
        if on_progress:
            on_progress(i, len(parts))
        raw = llm.chat(OUTLINE_SYSTEM, part, max_tokens=1600, temperature=0.2, schema=OUTLINE_SCHEMA)
        data = json.loads(raw)
        for s in data.get("sezioni") or []:
            points = [{"testo": str(p.get("testo", "")).strip(),
                       "dettagli": [str(d).strip() for d in p.get("dettagli") or [] if str(d).strip()]}
                      for p in s.get("punti") or [] if str(p.get("testo", "")).strip()]
            title = str(s.get("titolo", "")).strip()
            if sections and title.lower() == sections[-1]["titolo"].lower():
                sections[-1]["punti"] += points  # a section split between two pieces of the notes
            elif points or title:
                sections.append({"titolo": title or "Appunti", "punti": points})
        fixes += _concepts(data, "correzioni")
    return {"sezioni": sections, "correzioni": fixes}


def outline_lines(data: dict) -> list[tuple[str, str, str | None]]:
    """The study notes as lines (kind, text, note): kind is "h" (title), "p" (point) or "d" (detail); note is
    set on the lines where a wrong concept was corrected. A last section lists what to check again."""
    lines: list[tuple[str, str, str | None]] = []
    for s in data["sezioni"]:
        lines.append(("h", s["titolo"], None))
        for p in s["punti"]:
            lines.append(("p", p["testo"], None))
            lines += [("d", d, None) for d in p["dettagli"]]
    for c in data["correzioni"]:
        right = c["giusto"].lower()
        for i, (kind, text, mark) in enumerate(lines):
            if kind != "h" and mark is None and right in text.lower():
                lines[i] = (kind, text, note(c))
                break
    if data["correzioni"]:
        lines.append(("h", CHECK_TITLE, None))
        lines += [("p", note(c).removeprefix("Mingo: ").capitalize(), None) for c in data["correzioni"]]
    return lines


def outline_text(lines: list[tuple[str, str, str | None]]) -> str:
    """For programs that only take plain text (Notepad, a browser...): corrections marked with ⚠ in the line."""
    out = []
    for kind, text, mark in lines:
        if kind == "h":
            out += ["", text.upper()] if out else [text.upper()]
            continue
        line = ("• " if kind == "p" else "    – ") + text
        out.append(line + (f"  ⚠ ({mark.removeprefix('Mingo: ')})" if mark else ""))
    return "\n".join(out) + "\n"
