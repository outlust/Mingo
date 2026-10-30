"""Correcting and tidying the text you are writing (in Word or any other program) with the local AI.

Three ways: "correggi" fixes spelling, grammar, style and wrong concepts of the whole text; the live mode
does the same sentence by sentence while you write; "schematizza" turns notes taken in a hurry into tidy
study notes. Wrong concepts are never changed silently: they come back with what was written, what is
right and why, so Mingo can highlight them and you can check.
"""
import difflib
import json
import re
import unicodedata

from mingo.tools import italian

# Measured with packaging/brain_bench.py: when the model writes the corrected text first it copies the wrong
# sentence and only then notices the error (3 of 10 right); listing the wrong concepts first, with two examples,
# makes the same models fix them (8-9 of 10).
# Only the list of wrong facts is asked (the corrected text came back much slower, with the whole sentence
# written again, for the same answer): the replacement is done here, then checked with a second look.
FIX_EXAMPLES = (
    "\n\nEsempi.\nTesto: «Il sole gira intorno alla terra ogni 24 ore.» → concetti: [{sbagliato: «Il sole gira intorno "
    "alla terra», giusto: «La Terra gira su sé stessa», perche: «il giorno dipende dalla rotazione della Terra, che gira "
    "intorno al Sole in un anno»}]\n"
    "Testo: «La fotosintesi avviene nei mitocondri.» → concetti: [{sbagliato: «mitocondri», giusto: «cloroplasti», "
    "perche: «la fotosintesi avviene nei cloroplasti»}]\n"
    "Testo: «l'acqua e fatta di idrogeno e ossigeno» → concetti: []"
)
FIX_SYSTEM = (
    "Sei un professore italiano che controlla quello che ha scritto uno studente o chi lavora (appunti, una relazione, "
    "una mail). Controlla se ogni affermazione è vera (scienze, storia, diritto, economia, date, numeri, nomi): per "
    "ogni affermazione falsa scrivi in «concetti» le parole esatte sbagliate del testo, quelle giuste che vanno al "
    "loro posto e il perché. Gli errori di ortografia, accenti e grammatica non sono concetti. Se è tutto vero, "
    "rispondi con una lista vuota. /no_think" + FIX_EXAMPLES
)
# Measured (16 sentences with everyday mistakes): asked for plain corrected text the small AI is 7 times faster
# than with the JSON above and as good at grammar; the rules and word list of mingo/tools/italian.py fix the
# classic mistakes it misses. So: rules, then this, then the concepts.
GRAMMAR_SYSTEM = (
    "Sei un correttore di bozze italiano. Correggi errori di ortografia, grammatica (accordo tra soggetto e verbo, "
    "e/è, a/ha), accenti e punteggiatura. Non cambiare il significato, lo stile o le parole giuste, non togliere e "
    "non aggiungere niente. Rispondi solo con il testo corretto, senza commenti né virgolette. /no_think"
)
# Measured on 300 real sentences (packaging/italian_corpus.py): asked only "A or B", the AI also picked its own
# rewording of a true sentence ("uccidersi" -> "suicidarsi"); now it can say both are true.
VERIFY_SYSTEM = ("Sei un professore italiano. Ti do due frasi: quale è vera, secondo quello che si studia a scuola e "
                 "all'università? Rispondi A o B; se sono vere tutte e due o dicono la stessa cosa con parole diverse, "
                 "rispondi «entrambe». /no_think")
VERIFY_SCHEMA = {"type": "object", "properties": {"vera": {"type": "string", "enum": ["A", "B", "entrambe"]}},
                 "required": ["vera"]}
CONCEPTS = {"type": "array", "items": {"type": "object", "properties": {
    "sbagliato": {"type": "string"}, "giusto": {"type": "string"}, "perche": {"type": "string"}},
    "required": ["sbagliato", "giusto", "perche"]}}
FIX_SCHEMA = {"type": "object", "properties": {"concetti": CONCEPTS}, "required": ["concetti"]}

# Measured with packaging/brain_bench.py: asked to rewrite the notes, the small model invents (a "British
# occupation" at the Bastille, Napoleon "first president"). So it never writes the content: each line is checked
# with fix() (9 of 10 wrong concepts right, and fix() refuses big rewrites), then the AI only says which lines
# go together and gives each group a title; points and details are cut from your own lines.
GROUP_SYSTEM = (
    "Ti do le righe numerate degli appunti di uno studente. Raggruppale per argomento in sezioni, nell'ordine in cui "
    "conviene studiarle, e dai a ogni sezione un titolo breve (2-6 parole) fatto con parole che compaiono nelle sue "
    "righe. Usa ogni numero una volta sola e non riscrivere le righe. /no_think"
)
GROUP_SCHEMA = {
    "type": "object",
    "properties": {"sezioni": {"type": "array", "items": {"type": "object", "properties": {
        "titolo": {"type": "string"}, "righe": {"type": "array", "items": {"type": "integer"}}},
        "required": ["titolo", "righe"]}}},
    "required": ["sezioni"],
}
GROUP_LINES = 40  # lines per request: the numbered list and the answer fit easily in the model's memory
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
    return ratio >= 0.45  # also with wrong concepts: a correction changes words, it does not rewrite the text


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()).strip()


def safe_spelling(word: str, new: str, at_start: bool = False) -> bool:
    """Take a dictionary's suggestion only for an ordinary word close to it: not a name (capital letter in the
    middle of a sentence), not a code or number, not a different word ("tesina" -> "resina")."""
    if not new or new == word or any(ch.isdigit() for ch in word) or (word[:1].isupper() and not at_start):
        return False
    a, b = _plain(word), _plain(new)
    if a == b:
        return True  # only accents or apostrophes: perchè -> perché, cè -> c'è
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.8 and abs(len(a) - len(b)) <= 2


def only_spelling(wrong: str, right: str) -> bool:
    """"e formato" -> "è formato", "costituz" -> "costituzionale", "debt" -> "debito", "giuramento pallacorda" ->
    "giuramento di pallacorda": writing, not a concept. A changed number, a different word or a different order is."""
    a, b = _plain(wrong).split(), _plain(right).split()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        changed = a[i1:i2] + b[j1:j2]
        if any(ch.isdigit() for w in changed for ch in w):
            return False
        if op == "replace":
            if i2 - i1 != j2 - j1 or not all(
                    y.startswith(x) or x.startswith(y) or difflib.SequenceMatcher(None, x, y).ratio() >= 0.75
                    for x, y in zip(a[i1:i2], b[j1:j2])):
                return False
        elif any(len(w) > 4 for w in changed):  # only little words ("di", "il", "della") added or dropped
            return False
    return True


def _concepts(data: dict, key: str) -> list[dict]:
    out = []
    for c in data.get(key) or []:
        wrong, right, why = (str(c.get(k, "")).strip() for k in ("sbagliato", "giusto", "perche"))
        # "Tu picchiavi i tuoi figli" -> "Non è vero che...": a judgement, not a wrong fact put right (measured)
        if right and wrong and not only_spelling(wrong, right) and "non è vero" not in right.lower():
            out.append({"sbagliato": wrong, "giusto": right, "perche": why})
    return out


def quick(text: str) -> str:
    """What can be fixed at once, without the AI: the classic mistakes and the typos (italian.py)."""
    return italian.tidy(text)


def sure_fix(text: str) -> tuple[str, list[dict]] | None:
    """Only what is sure, without the AI: the rules, LibreOffice's dictionary, the table learnt from 800 000
    sentences. Instant; on 10 000 test sentences it fixed 82% of the mistakes and spoiled no right sentence."""
    body = text.strip()
    after = quick(body)
    if not body or after == body:
        return None
    lead, tail = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
    return lead + after + tail, []


def fix(llm, text: str) -> tuple[str, list[dict]] | None:
    """The corrected text and its wrong concepts, or None when there is nothing (sure) to change.
    The text is corrected on its own: given the text before as context, the model merged the two (measured).
    Three requests at most for a sentence without wrong facts (grammar, a short list of wrong facts)."""
    body = text.strip()
    if not worth_checking(body):
        return None
    tidy = quick(body)
    raw = grammar(llm, tidy)
    concepts, trusted = [], set()
    changed = content_changes(tidy, raw)
    if changed and verified(llm, tidy, raw):  # the grammar pass also fixed a fact (the bigger AI does it)
        concepts = [{"sbagliato": old, "giusto": new, "perche": ""} for old, new in changed]
        trusted = {w for _, new in changed for w in _plain(new).split()}
    after = clean = guard(tidy, raw, trusted)
    found = []
    if not clean.rstrip().endswith("?"):  # a question states nothing: no wrong fact to put right (measured)
        raw = llm.chat(FIX_SYSTEM, clean, max_tokens=400, temperature=0.1, schema=FIX_SCHEMA)
        try:
            found = _concepts(json.loads(raw), "concetti")
        except ValueError:
            found = []  # the answer came back cut: no concept correction
    if found:
        candidate, applied = apply_concepts(clean, found)
        # only a fix, not a longer sentence of the AI's ("non c'è un asteroide...", measured), and only if it
        # survives a second look
        if (applied and len(candidate) <= len(clean) * 1.2 and acceptable(clean, candidate, applied)
                and verified(llm, clean, candidate)):
            after, concepts = candidate, concepts + applied
    if after == body:
        return None
    lead, tail = text[:len(text) - len(text.lstrip())], text[len(text.rstrip()):]
    return lead + after + tail, concepts


def apply_concepts(text: str, concepts: list[dict]) -> tuple[str, list[dict]]:
    """Puts each right version in place of the wrong words; a wrong part that is (almost) the whole sentence is
    replaced by the right sentence. Concepts whose words are not in the text are dropped."""
    out, applied = text, []
    for c in concepts:
        wrong, right = c["sbagliato"].strip(" .«»\""), c["giusto"].strip(" .«»\"")
        i = out.lower().find(wrong.lower())
        if i >= 0 and wrong:
            if i == 0 or not out[:i].strip():
                right = right[:1].upper() + right[1:]
            out = out[:i] + right + out[i + len(wrong):]
            applied.append(c)
        elif difflib.SequenceMatcher(None, _plain(wrong), _plain(out)).ratio() >= 0.75:
            end = out.rstrip()[-1:] if out.rstrip()[-1:] in ".!?" else ""
            out = right[:1].upper() + right[1:] + end
            applied.append(c)
    return out, applied


def content_changes(before: str, after: str) -> list[tuple[str, str]]:
    """The groups of words that changed in meaning, not only in writing: "mitocondri" -> "cloroplasti" yes,
    "e" -> "è" or "propio" -> "proprio" no."""
    a, b = before.split(), after.split()
    plain = lambda words: [_plain(w) for w in words]  # noqa: E731
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, plain(a), plain(b), autojunk=False).get_opcodes():
        if op == "equal":
            continue
        old, new = " ".join(a[i1:i2]).strip(".,;:!?"), " ".join(b[j1:j2]).strip(".,;:!?")
        words = (old + " " + new).split()
        grammar_only = all(len(w) <= 5 for w in words) and not any(ch.isdigit() for w in words for ch in w)
        if (old or new) and not grammar_only and not only_spelling(old, new):  # "è" -> "sono" is grammar
            out.append((old, new))
    return out


def grammar(llm, text: str) -> str:
    """Spelling and grammar by the AI, as plain text; a rewrite instead of a correction is refused."""
    out = llm.chat(GRAMMAR_SYSTEM, text, max_tokens=len(text) // 2 + 120, temperature=0.1).strip().strip("«»\"")
    if not out or difflib.SequenceMatcher(None, text.lower(), out.lower(), autojunk=False).ratio() < 0.75:
        return text
    if not 0.8 <= len(out) / max(1, len(text)) <= 1.25:
        return text
    return out


# a right word the AI may still change: the same sound written another way, the verb that agrees
SAME_SOUND = {("a", "ha"), ("o", "ho"), ("anno", "hanno"), ("ai", "hai"), ("li", "gli"), ("ce", "c'è"), ("e", "è")}
AGREEING = {"è", "sono", "ha", "hanno", "era", "erano", "sia", "siano", "fu", "furono", "ho", "abbiamo", "avete"}
COMMON = 100  # a word seen more often than this in the word list is a real word, not a typo (it has "aqua" 72 times)
_WORD = re.compile(r"[\wÀ-ÿ]+(?:['’][\wÀ-ÿ]+)?['’]?|[^\w\s]")


def _distance(a: str, b: str) -> int:
    """Letters added, dropped, changed or swapped to go from one word to the other."""
    d = [[i + j if not i * j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _word_ok(old: str, new: str, at_start: bool, trusted: set) -> bool:
    if old == new:
        return True
    if not old[0].isalnum():
        return False  # the punctuation stays ("?" -> "." changes the sentence)
    lo, ln = old.lower().replace("’", "'"), new.lower().replace("’", "'")
    if lo == ln:
        return at_start  # a capital letter only where a sentence starts ("terra" stays "terra")
    if _plain(new) in trusted:
        return True
    if _plain(old) == _plain(new) or (lo, ln) in SAME_SOUND or (lo in AGREEING and ln in AGREEING):
        return True  # accents, apostrophes, e/è, a/ha, è/sono
    if old[:1].isupper() and not at_start:
        return False  # a name
    if ("'" in lo or "'" in ln) and lo.split("'")[0] != ln.split("'")[0]:
        return False  # "l'inglese" stays "l'inglese", not "inglese"
    lo, ln = lo.split("'")[-1], ln.split("'")[-1]
    if italian._hunspell():  # LibreOffice's dictionary: a word it knows is right, the AI may not swap it
        return not italian.known(lo) and _distance(_plain(old), _plain(new)) <= 2 and italian.known(ln)
    words = italian._words()
    if not words:
        return difflib.SequenceMatcher(None, lo, ln).ratio() >= 0.8
    if words[lo] > COMMON:
        return False  # a right word is not swapped for another ("fotografia" -> "foto", "sbronza" -> "sbronzo")
    return _distance(_plain(old), _plain(new)) <= 2 and (ln in words or not ln.isalpha())


def guard(before: str, after: str, trusted: set = frozenset()) -> str:
    """The AI's correction word by word: kept where it fixes the writing (a typo, an accent, e/è, a capital letter
    at the start, a comma), the original where it changes a right word, adds or drops words or changes the
    punctuation (measured on 300 real sentences: one right sentence in five came back reworded). Changes of
    meaning already checked as wrong facts are `trusted`."""
    a, b = list(_WORD.finditer(before)), list(_WORD.finditer(after))
    if not b:
        return before
    starts = {0} | {i + 1 for i, m in enumerate(a) if m.group(0) in ".!?"}
    out, last = [], 0

    def put(i1: int, i2: int, j1: int, j2: int) -> None:
        nonlocal last
        if i1 < i2:
            lo, hi = a[i1].start(), a[i2 - 1].end()
            new = after[b[j1].start():b[j2 - 1].end()] if j1 < j2 else ""
        else:  # added: with the space before it, after the word before
            lo = hi = a[i1 - 1].end() if i1 else 0
            new = after[b[j1 - 1].end() if j1 else 0:b[j2 - 1].end()]
        out.append(before[last:lo] + new)
        last = hi

    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [m.group(0).lower() for m in a],
                                                      [m.group(0).lower() for m in b], autojunk=False).get_opcodes():
        old, new = [m.group(0) for m in a[i1:i2]], [m.group(0) for m in b[j1:j2]]
        if op == "equal" or (op == "replace" and len(old) == len(new)):
            for k, (o, n) in enumerate(zip(old, new)):
                same_kind = o[0].isalnum() == n[0].isalnum()
                if o != n and same_kind and _word_ok(o, n, i1 + k in starts, trusted):
                    put(i1 + k, i1 + k + 1, j1 + k, j1 + k + 1)
        elif re.sub(r"[\s'’]", "", "".join(old)).lower() == re.sub(r"[\s'’]", "", "".join(new)).lower():
            put(i1, i2, j1, j2)  # "un'altro" -> "un altro"
        elif new and not old and all(_plain(t) in trusted or t == "," for t in new):
            put(i1, i2, j1, j2)
        elif new and not old and i1 == len(a) and "".join(new) in ".?!":
            put(i1, i2, j1, j2)  # the full stop at the end
        elif new and old and all(_plain(t) in trusted or not t.isalnum() for t in new + old if _plain(t)):
            put(i1, i2, j1, j2)
    return "".join(out) + before[last:]


def verified(llm, before: str, after: str) -> bool:
    """A wrong concept is corrected only if the AI, asked again which sentence is true, picks the corrected one
    with the two sentences in both orders (measured: alone it sometimes "corrected" true facts)."""
    for first, second, right in ((before, after, "B"), (after, before, "A")):
        raw = llm.chat(VERIFY_SYSTEM, f"A: {first}\nB: {second}", max_tokens=40, temperature=0.0, schema=VERIFY_SCHEMA)
        try:
            if json.loads(raw).get("vera") != right:
                return False
        except ValueError:
            return False
    return True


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

def split_line(line: str) -> tuple[str, list[str]]:
    """A line of notes as a point and its details: "cause: crisi economica, debito" -> ("Cause", [...])."""
    line = line.strip().lstrip("-•*· ").strip()
    m = re.match(r"(.{3,60}?)\s*(?::|\s[-–]\s)\s*(.+)$", line)
    if m and ("," in m.group(2) or ";" in m.group(2)):
        details = [d.strip(" .") for d in re.split(r"[;,]", m.group(2)) if d.strip(" .")]
        point = m.group(1).strip()
    elif m:
        point, details = m.group(1).strip(), [m.group(2).strip(" .")]
    else:
        point, details = line, []
    return point[:1].upper() + point[1:], [d[:1].upper() + d[1:] for d in details]


def _groups(llm, lines: list[str]) -> list[tuple[str, list[int]]]:
    """(title, line numbers) for each section; every line ends up in exactly one section, in a sensible order."""
    out: list[tuple[str, list[int]]] = []
    for base in range(0, len(lines), GROUP_LINES):
        part = lines[base:base + GROUP_LINES]
        numbered = "\n".join(f"{i}. {line}" for i, line in enumerate(part, 1))
        try:
            data = json.loads(llm.chat(GROUP_SYSTEM, numbered, max_tokens=600, temperature=0.1, schema=GROUP_SCHEMA))
        except ValueError:
            data = {}
        used: set[int] = set()
        for s in data.get("sezioni") or []:
            rows = []
            for n in s.get("righe") or []:
                if isinstance(n, int) and 1 <= n <= len(part) and base + n - 1 not in used:
                    used.add(base + n - 1)
                    rows.append(base + n - 1)
            if rows:
                out.append((_title(str(s.get("titolo", "")), [lines[r] for r in rows]), rows))
        missing = [base + i for i in range(len(part)) if base + i not in used]
        if missing:  # lines the AI forgot are never lost
            out.append(("Altri appunti" if out else "Appunti", missing))
    return out


def _title(title: str, rows: list[str]) -> str:
    """The AI's title if it speaks of what is in the lines (measured: it wrote "diritti dell'homo sapiens"),
    otherwise the start of the first line."""
    said = {w[:5] for row in rows for w in _plain(row).split()}
    words = [w for w in _plain(title).split() if len(w) > 3]
    if title.strip() and words and sum(w[:5] in said for w in words) == len(words):
        return title.strip()
    point = split_line(rows[0])[0]
    return point if len(point) <= 50 else point[:50].rsplit(" ", 1)[0] + "…"


def outline(llm, text: str, on_progress=None, correct=None) -> dict:
    """{"sezioni": [{"titolo", "punti": [{"testo", "dettagli"}]}], "correzioni": [...]} for the whole text.
    The lines are never rewritten (only `correct`ed: by default the sure corrections): the AI only groups them
    and gives each group a title made of their words."""
    correct = correct or sure_fix
    lines = [line for line in text.split("\n") if line.strip()]
    fixes, checked = [], []
    for i, line in enumerate(lines, 1):  # first the facts, line by line
        if on_progress:
            on_progress(i, len(lines) + 1)
        result = correct(line)
        if result:
            line, concepts = result
            fixes += concepts
        checked.append(line.strip())
    if on_progress:
        on_progress(len(lines) + 1, len(lines) + 1)
    sections = []
    for title, rows in _groups(llm, checked):  # then the order: only titles and groups come from the AI
        points = []
        for row in rows:
            point, details = split_line(checked[row])
            points.append({"testo": point, "dettagli": details})
        same = next((x for x in sections if x["titolo"].lower() == title.lower()), None)
        if same:  # the same topic in another piece of long notes
            same["punti"] += points
        else:
            sections.append({"titolo": title, "punti": points})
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


def outline_markdown(lines: list[tuple[str, str, str | None]]) -> str:
    """For Markdown notes (Obsidian): titles, lists, corrections highlighted with ==...==."""
    out = []
    for kind, text, mark in lines:
        if kind == "h":
            out += ["", f"## {text}", ""] if out else [f"## {text}", ""]
            continue
        line = ("- " if kind == "p" else "    - ") + text
        out.append(line + (f" ==⚠ {mark.removeprefix('Mingo: ')}==" if mark else ""))
    return "\n".join(out) + "\n"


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
