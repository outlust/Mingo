"""The everyday Italian mistakes fixed without the AI: instant, offline, never inventing anything.

Measured with packaging/brain_bench.py (16 sentences with common mistakes): the small AI alone fixes about
half; the classic mistakes it misses (a/ha, o/ho, anno/hanno, qual è, un po') follow fixed rules, and the typos
(aqua, sopratutto, propio) are found with an Italian word list. The AI then only has the grammar left.
"""
import difflib
import re
import unicodedata

# a past participle: "a detto", "o fatto", "anno visto" are the verb avere without the h
_PARTICIPLE = (r"(?:\w+(?:ato|uto|ito)|fatto|detto|letto|scritto|visto|preso|messo|chiesto|risposto|perso|vinto|"
               r"aperto|chiuso|deciso|corso|rotto|morto|nato|spento|acceso|offerto|sofferto|scelto|tolto|"
               r"raccolto|vissuto|stato|avuto)")
RULES = [
    (r"\bqual'(è|era)\b", r"qual \1"),
    (r"\b(un)'(altro|amico|uomo|anno|esempio|ospite|albero|errore|esame|attimo)\b", r"\1 \2"),
    (r"\bun pò\b|\bun po\b(?![''\w])", "un po'"),
    (r"\bpò\b", "po'"),
    (r"\bdaccordo\b", "d'accordo"),
    (r"\bce n'è\b", "ce n'è"),
    (r"\bc(?:è|e')\b", "c'è"),
    (r"\bsopratutto\b", "soprattutto"),
    (r"\bpropio\b", "proprio"),
    (r"\bperchè\b", "perché"), (r"\bpoichè\b", "poiché"), (r"\baffinchè\b", "affinché"), (r"\bbenchè\b", "benché"),
    (r"\bfinchè\b", "finché"), (r"\bnè\b", "né"), (r"\bsè stess", "sé stess"), (r"\bquì\b", "qui"), (r"\bquà\b", "qua"),
    (r"\bfà\b", "fa"), (r"\bstà\b", "sta"), (r"\bvà\b", "va"), (r"\bsù\b", "su"),
    (r"\bpiu\b", "più"), (r"\bgia\b", "già"), (r"\bpero\b(?= [a-z])", "però"), (r"\bcosi\b", "così"),
    (r"\bperche\b", "perché"), (r"\bpoiche\b", "poiché"), (r"\bcioe\b", "cioè"),
    (r"\b(lunedi|martedi|mercoledi|giovedi|venerdi)\b", lambda m: m.group(1)[:-1] + "ì"),
    (rf"\b(io) o ({_PARTICIPLE})\b", r"\1 ho \2"),
    (rf"(^|[.!?]\s+|\bnon |\bgià |\bmi |\bti |\bci |\blo |\bla |\bli |\ble |\bne )o ({_PARTICIPLE})\b", r"\1ho \2"),
    (rf"\banno ({_PARTICIPLE})\b", r"hanno \1"),
    (rf"\b(lui|lei|egli|ella|non|che|chi|si|mi|ti|ci|gli|lo|la|ne|già|mai|anche|sempre|professore|professoressa|"
     rf"prof|maestro|maestra|mamma|papà|[A-Z]\w+) a ({_PARTICIPLE})\b", r"\1 ha \2"),
]
_COMPILED = [(re.compile(p, re.I), r) for p, r in RULES]


def _keep_case(old: str, new: str) -> str:
    return new[:1].upper() + new[1:] if old[:1].isupper() else new


def common_mistakes(text: str) -> str:
    """The classic mistakes that follow a rule (a/ha, qual è, un po', perché...)."""
    for pattern, repl in _COMPILED:
        text = pattern.sub(lambda m: _keep_case(m.group(0), m.expand(repl) if isinstance(repl, str) else repl(m)), text)
    return text


# ---- typos, with an Italian word list ------------------------------------------------------------

_WORDS = None


def _words():
    global _WORDS
    if _WORDS is None:
        try:
            from spellchecker import SpellChecker

            _WORDS = SpellChecker(language="it", distance=2)
        except Exception:  # the word list is missing: Mingo works without it
            _WORDS = False
    return _WORDS


def _plain(word: str) -> str:
    return unicodedata.normalize("NFKD", word.lower()).encode("ascii", "ignore").decode()


def _only_added_letters(word: str, new: str) -> bool:
    """"aqua" -> "acqua", "guera" -> "guerra": letters forgotten, nothing else changed. "tesina" -> "resina" or
    "daccordo" -> "accordo" change the word: never."""
    a, b = _plain(word), _plain(new)
    if a == b:
        return True  # only accents
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    return all(op in ("equal", "insert") for op, *_ in ops) and len(b) - len(a) <= 2


def typos(text: str) -> str:
    """Words that are not Italian and become one only by adding a forgotten letter or accent."""
    words = _words()
    if not words:
        return text

    def fix(m: re.Match) -> str:
        w = m.group(0)
        low = w.lower()
        mid_sentence = m.start() > 0 and not re.search(r"[.!?]\s*$", text[:m.start()])
        if len(low) < 4 or (w[0].isupper() and mid_sentence) or low in words:
            return w
        new = words.correction(low)
        if not new or new == low or not _only_added_letters(low, new):
            return w
        return _keep_case(w, new)

    return re.sub(r"\b[A-Za-zÀ-ÿ]+\b(?!['’])", fix, text)  # "un'", "po'" are cut words, not typos


def tidy(text: str) -> str:
    """Rules first, then typos: what can be fixed without the AI."""
    return typos(common_mistakes(text))
