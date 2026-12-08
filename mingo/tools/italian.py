"""The everyday Italian mistakes fixed without the AI: instant, offline, never inventing anything.

Measured with packaging/brain_bench.py (16 sentences with common mistakes): the small AI alone fixes about
half; the classic mistakes it misses (a/ha, o/ho, anno/hanno, qual è, un po') follow fixed rules, and the typos
(aqua, sopratutto, propio) are found with an Italian word list. The AI then only has the grammar left.
"""
import gzip
import json
import re
import threading
import unicodedata
from pathlib import Path

# a past participle: "a detto", "o fatto", "anno visto" are the verb avere without the h
_PARTICIPLE = (r"(?:\w+(?:ato|uto|ito)|fatto|detto|scritto|visto|preso|messo|chiesto|risposto|perso|vinto|"
               r"aperto|chiuso|deciso|corso|rotto|morto|nato|spento|acceso|offerto|sofferto|scelto|tolto|"
               r"raccolto|vissuto|stato|avuto)")
RULES = [
    (r"\bqual'(è|era)\b", r"qual \1"),
    (r"\b(un)'(altro|amico|uomo|anno|esempio|ospite|albero|errore|esame|attimo)\b", r"\1 \2"),
    (r"\bun pò\b|\bun po\b(?![''\w])", "un po'"),
    (r"\bpò\b", "po'"),
    (r"\bdaccordo\b", "d'accordo"),
    (r"\bpapa['’]", "papà"),
    (r"\bce n'è\b", "ce n'è"),
    (r"\bc(?:è|e')\b", "c'è"),
    (r"\bsopratutto\b", "soprattutto"),
    (r"\bpropio\b", "proprio"),
    # the abbreviations of notes and chats; «x» only before an article or a verb («asse x» is a letter)
    (r"(?-i:\b[nN]n\b)", "non"), (r"\bx(?:k|ch)[eéè]\b", "perché"), (r"\bcmq\b", "comunque"),
    (r"(?<=[a-zà-ù)] )(?-i:x)(?= (?:il|lo|la|i|gli|le|l'|un|una|uno|tutt[oaie]|[a-zà-ù]+(?:are|ere|ire))\b)", "per"),
    # the textbook mistakes the word list does not see as mistakes ("aqua" is in it) or cannot guess
    (r"\baqua\b", "acqua"), (r"\bsquol(a|e)\b", r"scuol\1"), (r"\bquor(e|i)\b", r"cuor\1"),
    (r"\bscenz(a|e)\b", r"scienz\1"), (r"\bareo\b", "aereo"), (r"\bareoport(o|i)\b", r"aeroport\1"),
    (r"\bperchè\b", "perché"), (r"\bpoichè\b", "poiché"), (r"\baffinchè\b", "affinché"), (r"\bbenchè\b", "benché"),
    (r"\bfinchè\b", "finché"), (r"\bnè\b", "né"), (r"\bsè stess", "sé stess"), (r"\bquì\b", "qui"), (r"\bquà\b", "qua"),
    (r"\bfà\b", "fa"), (r"\bstà\b", "sta"), (r"\bvà\b", "va"), (r"\bsù\b", "su"),
    (r"\bpiu\b", "più"), (r"\bgia\b", "già"), (r"\bpero\b(?= [a-z])", "però"), (r"\bcosi\b", "così"),
    (r"\bperche\b", "perché"), (r"\bpoiche\b", "poiché"), (r"\bcioe\b", "cioè"),
    (r"\b(lunedi|martedi|mercoledi|giovedi|venerdi)\b", lambda m: m.group(1)[:-1] + "ì"),
    (rf"\b(io) o ({_PARTICIPLE})\b", r"\1 ho \2"),
    (rf"(^|[.!?]\s+|\bnon |\bgià |\bmi |\bti |\bci |\blo |\bla |\bli |\ble |\bne )o ({_PARTICIPLE})\b", r"\1ho \2"),
    (rf"\banno ({_PARTICIPLE})\b", r"hanno \1"),
    (r"\be (stat[oaie])\b", r"è \1"),  # "e stato" is always "è stato"
    (rf"\b(lui|lei|egli|ella|non|che|chi|si|mi|ti|ci|gli|lo|la|ne|già|mai|anche|sempre|professore|professoressa|"
     rf"prof|maestro|maestra|mamma|papà) a ({_PARTICIPLE})\b", r"\1 ha \2"),
    (r"\bc'e\b", "c'è"), (r"\b([sS])'e\b", r"\1'è"),
    # "ce qualcosa", "non ce nessuno": c'è (but "ce la faccio", "ce ne sono", "ce l'ho" are right)
    (r"\bce (?=(?:un|una|uno|un'|qualcosa|qualcuno|qualche|molto|molta|poco|poca|tanto|tanta|troppo|troppa|sempre|"
     r"ancora|nessuno|nessuna|niente|nulla|alcun|alcuna|del|della|dello|dell'|il|lo|un altro|bisogno|tempo|posto|"
     r"modo|spazio|differenza|problema|motivo|qualcos)\b)", "c'è "),
    # "e" before a past participle, after someone or something: "Tom e andato", "si e rivelato" (not "ho mangiato
    # e bevuto": after a participle "e" means "and")
    (r"(?<!ato )(?<!uto )(?<!ito )(?<!ata )(?<!uta )(?<!ita )(?<!ati )(?<!ate )\b(si|mi|ti|ci|vi|ne|non|che|chi|lui|lei|"
     r"egli|ella|esso|essa|tutto|nessuno|cosa|questo|quello|questa|quella|ciò) e ((?:\w+(?:at|ut|it)[oaie])|"
     r"successo|morto|morta|nato|nata|rimasto|rimasta|venuto|venuta|stato|stata)\b", r"\1 è \2"),
]
_COMPILED = [(re.compile(p, re.I), r) for p, r in RULES]
# names are recognised by the capital letter: these rules must not ignore case
_NAMED = [
    (re.compile(rf"(?<=[a-zà-ù,;] )([A-Z][a-zà-ù]+) a ({_PARTICIPLE})\b"), r"\1 ha \2"),  # "Tom a liberato"
    (re.compile(r"(?<=[a-zà-ù,;] )([A-Z][a-zà-ù]+) e ((?:\w+(?:at|ut|it)[oaie])|successo|morto|morta|nato|nata|"
                r"rimasto|rimasta|venuto|venuta)\b"), r"\1 è \2"),  # "Tom e andato"
    (re.compile(rf"^([A-Z][a-zà-ù]+) a ({_PARTICIPLE})\b"), r"\1 ha \2"),  # "Napoleone a vinto"
    (re.compile(r"^([A-Z][a-zà-ù]+) e ((?:\w+(?:at|ut|it)[oaie])|successo|morto|morta|nato|nata|rimasto|rimasta|"
                r"venuto|venuta)\b"), r"\1 è \2"),
]


def _keep_case(old: str, new: str) -> str:
    return new[:1].upper() + new[1:] if old[:1].isupper() else new


def common_mistakes(text: str) -> str:
    """The classic mistakes that follow a rule (a/ha, qual è, un po', perché...)."""
    for pattern, repl in _COMPILED:
        text = pattern.sub(lambda m: _keep_case(m.group(0), m.expand(repl) if isinstance(repl, str) else repl(m)), text)
    for pattern, repl in _NAMED:
        text = pattern.sub(repl, text)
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


_HUNSPELL = None
HUNSPELL_DIR = Path(__file__).with_name("hunspell")  # LibreOffice's Italian dictionary (GPL 3, see its README)


_HUNSPELL_LOCK = threading.Lock()


def _hunspell():
    global _HUNSPELL
    with _HUNSPELL_LOCK:  # loaded once: a request waits for the load started at start (Assistant.start_background)
        if _HUNSPELL is None:
            try:
                from spylls.hunspell import Dictionary

                _HUNSPELL = Dictionary.from_files(str(HUNSPELL_DIR / "it_IT"))
            except Exception:  # missing: the word list alone decides
                _HUNSPELL = False
    return _HUNSPELL


def known(word: str) -> bool:
    """An Italian word: LibreOffice's dictionary knows every form of a verb (dovemmo, sposerò, impressionò) and
    no misspelling ("aqua"); the word list (only frequent words) is used if it is missing."""
    hun = _hunspell()
    if hun:
        try:
            return bool(hun.lookup(word))
        except Exception:
            return False
    words = _words()
    return bool(words) and word.lower() in words


def _edit(word: str, new: str) -> str:
    """How a typo became the word: "added" (a letter forgotten), "dropped" (typed twice or too many), "swapped",
    "changed" (another key), "accent"."""
    if _plain(word) == _plain(new):
        return "accent"
    if len(new) == len(word) + 1:
        return "added"
    if len(new) + 1 == len(word):
        return "dropped"
    diff = [i for i in range(min(len(word), len(new))) if word[i] != new[i]]
    if len(diff) == 2 and diff[1] == diff[0] + 1 and word[diff[0]] == new[diff[1]]:
        return "swapped"
    return "changed"


LONG_WORD = 8  # letters: from here a word with one single Italian neighbour is a typo of it
SURE_DOUBLE = 3  # ...or this many times, when the fix only doubles a letter
SURE = 10  # the fix must be this many times more common than any other word one letter away (measured)


def best_fix(word: str) -> str | None:
    """The word a typo was meant to be, only when there is no doubt: the Italian words one letter away, the most
    common by far, and not reached by changing a letter (piagere: piacere or piangere? smsso: sesso or smesso?
    gande: grande. No AI needed for that one)."""
    words, low = _words(), word.lower()
    if not words or not _hunspell():
        return None
    near = {c for c in words.edit_distance_1(low) if c != low and known(c)}
    if not near:
        return None
    ranked = sorted(near, key=lambda c: words[c], reverse=True)
    best = ranked[0]
    second = words[ranked[1]] if len(ranked) > 1 else 0
    kind = _edit(low, best)
    # a long word with one single Italian word a letter away: «fortosintesi», «prievilegi», «evaporazionde» (a
    # letter too many in the middle). Short words have many neighbours and stay as they are (halal, miso, tesina)
    lonely = len(low) >= LONG_WORD and len(ranked) == 1 and kind in ("dropped", "swapped", "added")
    if kind in ("changed", "accent"):
        return None
    if kind == "dropped" and not lonely:  # only a letter typed twice ("giiraffe", "stranne"): not "halal" -> "hall"
        j = next((j for j in range(len(best)) if low[j] != best[j]), len(best))
        if not (0 < j < len(low) - 1 and low[j] in (low[j - 1], low[j + 1])) and not (j == len(best) and low[-1] == low[-2]):
            return None
    alone = lonely or (len(ranked) == 1 and kind in ("dropped", "swapped"))  # "giiraffe": nothing else is near
    i = next((i for i in range(len(low)) if low[i] != best[i]), len(low)) if kind == "added" else 0
    doubled = kind == "added" and 0 < i < len(low) and (best[i] in (best[i - 1], best[i + 1]) or best[i:i + 2] == "cq")
    sure = SURE_DOUBLE if doubled else SURE  # a double letter typed once (piza, apena) is the classic slip
    if not alone and (not words[best] or words[best] < sure * max(second, 1)):
        return None
    if word[:1].isupper() and (best[:1] != low[:1] or best[:-1] == low or best[-1:] != low[-1:]):
        return None  # a name: "David" is not "Davide"
    return best


_CONSONANTS = "bcdfglmnprstvz"


def spelling_fix(word: str, proper: bool = False) -> str | None:
    """The classic spelling slips of Italian, which best_fix leaves alone because they change a letter:
    «conprato» (m before p and b), «qualke», «perke» (k for ch/c), «dotore», «aqua» (a double letter or the cq
    written single), «Bastilia» (gl written l), «osiggeno» (the double on the wrong letter). Only for a word that is
    not Italian, and only when exactly one Italian word comes out (the most common by far when more do).
    proper: a word with its capital mid-sentence, which may become a place or a name («Bastiglia»)."""
    low = word.lower()
    if len(low) < 4 or not low.isalpha() or known(low) or (proper and known(low.capitalize())):
        return None  # «spesa» is not «spessa»: an Italian word is never touched
    found: set[str] = set()
    words = _words()

    def keep(candidate: str, common: int = 0) -> None:
        accented = {"e": "é", "a": "à", "o": "ò", "i": "ì", "u": "ù"}.get(candidate[-1])  # perke › perché
        for c in (candidate, candidate[:-1] + accented if accented else ""):
            if c and c != low and (known(c) or (proper and known(c.capitalize()))) and \
                    (not common or (words and words[c] >= common)):
                found.add(c)
                return

    fixed = re.sub(r"n(?=[pb])", "m", low)  # conprato, inpossibile, canbio
    fixed = re.sub(r"k(?=[ei])", "ch", fixed)  # qualke, perke, ki
    fixed = fixed.replace("k", "c")  # kasa
    if fixed != low:
        keep(fixed)
    if not found:
        for i in range(1, len(fixed) - 1):  # dotore, maciina: one consonant typed once instead of twice
            if fixed[i] in _CONSONANTS and fixed[i - 1] != fixed[i] != fixed[i + 1] and fixed[i - 1] in "aeiou":
                # a common word only: «miso» (the Japanese soup) is not the rare «misso». A long word is
                # rarely a foreign one that happens to double into Italian: «clorofila» is «clorofilla»
                keep(fixed[:i + 1] + fixed[i:], common=1000 if len(low) < 7 else 0)
        q = fixed.find("qu")
        if q > 0 and fixed[q - 1] != "c":
            keep(fixed[:q] + "c" + fixed[q:], common=1000)  # aqua, aquisto
    if not found:
        # «gl» written «l» before i + vowel: Bastilia, famila (famiglia), moliera (mogliera)
        for m in re.finditer(r"(?<!g)li(?=[aeou])", fixed):
            keep(fixed[:m.start()] + "g" + fixed[m.start():], common=1000 if len(low) < 7 else 0)
    if not found:
        # the double on the wrong letter: osiggeno (ossigeno), sorpresa ok, colleggio › collegio
        for m in re.finditer(r"([bcdfglmnprstvz])\1", fixed):
            single = fixed[:m.start()] + fixed[m.start() + 1:]
            for i in range(1, len(single) - 1):
                if (single[i] in _CONSONANTS and i != m.start() and single[i - 1] in "aeiou"
                        and single[i - 1] != single[i] != single[i + 1]):
                    keep(single[:i + 1] + single[i:], common=1000 if len(low) < 7 else 0)
    if len(found) == 1:
        return next(iter(found))
    if found and words:
        ranked = sorted(found, key=lambda c: words[c], reverse=True)
        if words[ranked[0]] >= SURE * max(words[ranked[1]], 1):
            return ranked[0]
    return None


def _plain(word: str) -> str:
    return unicodedata.normalize("NFKD", word.lower()).encode("ascii", "ignore").decode()


_VERB_ENDINGS = ("anno", "emmo", "ammo", "immo", "este", "aste", "iste", "erai", "erà", "erò", "irò", "irà", "arono",
                 "erono", "irono", "assi", "essi", "issi", "ate", "ete", "ite", "ando", "endo", "arsi", "ersi", "irsi")


def _only_added_letters(word: str, new: str) -> bool:
    """A slip of the fingers, not another word (measured on 10 000 sentences: the word list misses many verb forms
    and names, so a "correction" there makes a wrong word out of a right one): a letter typed twice ("leeggere"),
    two letters swapped ("dvoere"), a doubled letter typed once ("guera"), a letter forgotten in the middle of a
    long word that is not a verb form ("modstamente"). Never a different letter ("tesina" -> "resina"), never at
    the start or the end ("anale" -> "canale", "David" -> "Davide"), never an apostrophe ("l'ungherese")."""
    a, b = _plain(word), _plain(new)
    if "'" in new or "’" in new or " " in new:
        return False
    if a == b:
        return False  # accents: see accents(), the word list misses accented verb forms (impressionò)
    if len(a) == len(b) + 1 and any(a[i] == a[i + 1] and a[:i] + a[i + 1:] == b for i in range(len(a) - 1)):
        return True  # a letter typed twice
    if len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 2:
        i = next(i for i in range(len(a)) if a[i] != b[i])
        return i + 1 < len(a) and a[i] == b[i + 1] and a[i + 1] == b[i] and i > 0  # two letters swapped
    if len(b) == len(a) + 1:
        i = next((i for i in range(len(a)) if a[i] != b[i]), len(a))
        if b[:i] + b[i + 1:] != a or i == 0 or i >= len(a):
            return False
        if b[i] in (b[i - 1], b[i + 1]) or (b[i] == "c" and b[i + 1] == "q"):
            return True  # a doubled letter typed once: guera, aqua
        return len(a) >= 8 and not a.endswith(_VERB_ENDINGS)
    return False


_APOSTROPHE_ACCENT = re.compile(r"\b([A-Za-z]+?)([aeiouAEIOU])['’](?=[\s.,;:!?)]|$)")
_ELISIONS = {"po", "mo", "di", "da", "fa", "sta", "va", "be", "to", "ve", "ne", "so", "de", "co", "pe", "ca"}
_GRAVE = {"a": "à", "e": "è", "i": "ì", "o": "ò", "u": "ù"}
FORGOTTEN_ACCENTS = {"puo", "cio", "pero", "percio", "giu", "piu", "gia", "cosi", "cioe", "caffe", "te", "falo", "oblo",
                     "comò", "papa", "virtu", "gioventu", "tribu", "lassu", "quaggiu", "laggiu", "sara", "avra", "fara",
                     "dara", "stara", "andra", "potra", "dovra", "vorra", "verra", "terra"}
_ACUTE_E = ("ch", "n", "s")  # perché, poiché, né, sé: the closed e


def accents(text: str) -> str:
    """Accents written as an apostrophe ("citta'", "perche'", "e'") or forgotten at the end ("citta", "puo"):
    only when the accented word exists and the plain one does not."""
    words = _words()

    def with_accent(stem: str, vowel: str) -> str:
        low = vowel.lower()
        accented = "é" if low == "e" and stem.lower().endswith(_ACUTE_E) and stem.lower() not in ("") else _GRAVE[low]
        return stem + (accented.upper() if vowel.isupper() else accented)

    def apostrophe(m: re.Match) -> str:
        stem, vowel = m.group(1), m.group(2)
        if (stem + vowel).lower() in _ELISIONS:
            return m.group(0)
        if not stem and vowel.lower() == "e":
            return "È" if vowel.isupper() else "è"  # e' -> è
        new = with_accent(stem, vowel)
        return new if not words or known(new.lower()) or not known((stem + vowel).lower()) else m.group(0)

    text = re.sub(r"(?<![\w'])([Ee])['’](?=\s)", lambda m: "È" if m.group(1).isupper() else "è", text)
    text = _APOSTROPHE_ACCENT.sub(apostrophe, text)
    if not words:
        return text

    def forgotten(m: re.Match) -> str:
        w = m.group(0)
        low = w.lower()
        if len(w) < 3 or known(low) or (w[0].isupper() and m.start() > 0):
            return w
        # only the endings that are almost always accented: città, virtù, lunedì, perché (not "-o": verbs, impressionò)
        if not (low.endswith(("ta", "tu", "di", "che")) or low in FORGOTTEN_ACCENTS):
            return w
        new = with_accent(w[:-1], w[-1])
        return new if known(new.lower()) else w
    return re.sub(r"\b[A-Za-z]+[aeiou]\b(?!['’])", forgotten, text)


def capital(text: str) -> str:
    """A whole sentence starts with a capital letter ("il professore ha spiegato." -> "Il professore...")."""
    m = re.match(r"^(\W*)([a-zà-ù])(?=[a-zà-ù'’ ])", text)
    if m and text.rstrip()[-1:] in ".?!":
        return text[:m.start(2)] + m.group(2).upper() + text[m.end(2):]
    return text


def typos(text: str) -> str:
    """Words that are not Italian and become one only by adding a forgotten letter or accent."""
    words = _words()
    if not words:
        return text

    def fix(m: re.Match) -> str:
        w = m.group(0)
        low = w.lower()
        mid_sentence = m.start() > 0 and not re.search(r"[.!?]\s*$", text[:m.start()])
        if len(low) < 4:
            return w
        if w[0].isupper() and mid_sentence:
            # a name, unless it is a long common word misspelt with its capital («la Rivoluione francese»)
            if len(low) < LONG_WORD or not _hunspell() or known(w) or known(low):
                return w
            new = best_fix(w)
            if new and words[new] >= 1000:
                return _keep_case(w, new)
            new = spelling_fix(w, proper=True)  # «la presa della Bastilia»: a spelling slip, not another name
            return _keep_case(w, new) if new else w
        if _hunspell():
            if known(w) or known(low) or known(low.capitalize()):
                return w  # a name written small ("socrate", "giovanni") is not a typo (measured on notes)
            new = spelling_fix(w) or best_fix(w)
            return _keep_case(w, new) if new else w
        if low in words:
            return w
        new = words.correction(low)
        if not new or new == low or not _only_added_letters(low, new):
            return w
        if _plain(new) == _plain(low) and not any(ch in "àèéìòù" for ch in new):
            return w  # never take an accent away: the word list misses some accented words (papà)
        return _keep_case(w, new)

    return re.sub(r"\b[A-Za-zÀ-ÿ]+\b(?!['’])", fix, text)  # "un'", "po'" are cut words, not typos


# ---- words that sound the same (e/è, a/ha, li/gli...), learnt from real sentences --------------------------

# what is written -> what it may have to be
SOUND_ALIKE = {"e": ("è",), "a": ("ha",), "o": ("ho",), "anno": ("hanno",), "ai": ("hai",), "li": ("gli", "lì"),
               "ce": ("c'è",), "la": ("là",), "da": ("dà",), "se": ("sé",), "ne": ("né",), "si": ("sì",)}
# Not è/sia, ha/abbia, era/fosse: measured on 10 000 sentences, the words around do not tell them apart ("so che
# è", "penso che sia"): 1 subjunctive in 51 fixed, and the table got worse for the others. The AI's work.
# a word as it appears in a right sentence -> the ways it may have been written
WRITTEN_AS: dict[str, list[str]] = {}
for _written, _rights in SOUND_ALIKE.items():
    for _w in (_written, *_rights):
        WRITTEN_AS.setdefault(_w, []).append(_written)
TOKEN = re.compile(r"c'è|[a-zà-ù0-9]+'?|[.,;:!?]")
TABLE_FILE = Path(__file__).with_name("omofoni.json.gz")


def tokens(text: str) -> list[re.Match]:
    """Lowercase words (an elided "l'" stays apart, "c'è" is one word) and punctuation, with their place."""
    return list(TOKEN.finditer(text.lower().replace("’", "'")))


class SoundAlike:
    """Which of two words that sound the same goes in a place, from the words around it. The table is learnt by
    packaging/italian_corpus.py on about 800 000 Italian sentences (Tatoeba, CC BY 2.0 FR) and keeps only the
    decisions: for the word before and after together ("che e vegetariano"), else for one of them when it is
    almost always so ("e stato": è) and the other does not say otherwise."""

    def __init__(self, table: dict):
        self.pairs = table.get("pairs", {})  # "e\tche\tvegetariano" -> "è", "" = stays as written
        self.sides = table.get("sides", {})  # "e\tche\t*" / "e\t*\tstato" -> "è"
        self.against = set(table.get("against", []))  # "e\tpane\t*\tè": with this word, rarely è

    def choice(self, written: str, before: str, after: str) -> str | None:
        got = self.pairs.get(f"{written}\t{before}\t{after}")
        if got is not None:
            return got or None
        for side, other in ((f"{written}\t{before}\t*", f"{written}\t*\t{after}"),
                            (f"{written}\t*\t{after}", f"{written}\t{before}\t*")):
            right = self.sides.get(side)
            if right and f"{other}\t{right}" not in self.against:
                return right
        return None

    def fix(self, text: str) -> str:
        found = tokens(text)
        out, last = [], 0
        for i, m in enumerate(found):
            if m.group(0) not in SOUND_ALIKE:
                continue
            before = found[i - 1].group(0) if i else "<s>"
            after = found[i + 1].group(0) if i + 1 < len(found) else "</s>"
            right = self.choice(m.group(0), before, after)
            if right:
                old = text[m.start():m.end()]
                out += [text[last:m.start()], _keep_case(old, right)]
                last = m.end()
        return "".join(out) + text[last:] if out else text


_SOUND_ALIKE = None


def sound_alike(text: str) -> str:
    global _SOUND_ALIKE
    if _SOUND_ALIKE is None:
        try:
            with gzip.open(TABLE_FILE, "rt", encoding="utf-8") as f:
                _SOUND_ALIKE = SoundAlike(json.load(f))
        except OSError:  # no table: the rules above still work
            _SOUND_ALIKE = SoundAlike({})
    return _SOUND_ALIKE.fix(text)


def tidy(text: str) -> str:
    """Rules first, then the words that sound the same, accents and typos, then the capital letter: what can be
    fixed without the AI. Word writes the apostrophe curly (’): the rules read it as ' («un’altro», «qual’è»
    stayed, seen on the real PC) and the apostrophes they add come out curly too («c’è», «un po’»)."""
    curly = "’" in text and "'" not in text
    out = capital(typos(sound_alike(common_mistakes(accents(text.replace("’", "'") if curly else text)))))
    return out.replace("'", "’") if curly else out
