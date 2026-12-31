"""Understands a loose request ("la bolletta della luce di marzo") and ranks files by how well they match it.

- No word is mandatory: files that match more of the words come first.
- Singular/plural and small typos are forgiven ("bollette", "boletta").
- Everyday words find the names people actually use ("luce" -> enel, a2a...; "stipendio" -> cedolino).
- Months, years and "ieri"/"oggi" match the name or the day the file was saved.
- Folders count too: "bolletta" finds enel_03.pdf inside a "Bollette" folder.
"""
import os
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

from mingo.core.memory import normalize

# what says that a file is looked for, not something on the internet
FILE_WORDS = re.compile(r"\b(file|pdf|doc|docx|excel|word|foto|fotografi|immagin|scansion|document|bollett|fattur|"
                        r"contratt|ricevut|scontrin|garanzi|cedolin|busta paga|curriculum|cv|passaporto|carta d|"
                        r"patente|certificat|preventiv|tesina|tesi|relazione|presentazion|slide|video|cartella|"
                        r"modulo|foglio|fogli|tasse|dichiarazion|estratto conto|referto|ricetta medica|biglietto|prenotazion|assicurazion|f24|730|isee|multa|multe|"
                        r"verbale|verbali|appunti|libretto|polizza|mutuo|bonifico|ricevute)")

STOP = {
    "il", "lo", "la", "i", "gli", "le", "l", "un", "una", "uno", "di", "del", "dello", "della", "dei", "degli",
    "delle", "da", "dal", "dalla", "in", "con", "per", "su", "sul", "sulla", "tra", "fra", "e", "ed", "o", "a",
    "al", "allo", "alla", "ai", "agli", "alle", "nel", "nello", "nella", "nei", "negli", "nelle", "che", "ho", "hai",
    "mio", "mia", "miei", "mie", "tuo", "tua", "quel", "quello", "quella", "quelli", "quelle", "questo", "questa",
    "file", "documento", "cartella", "trova", "trovami", "cerca", "cercami", "dove", "sta", "stanno",
    "sono", "c", "mi", "me", "ti", "si", "salvato", "salvata", "messo", "messa", "dammi", "apri", "aprimi",
    "fammi", "vedere", "favore", "mingo", "ciao", "d",
}
MONTHS = {
    "gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8,
    "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12,
}
MONTH_TOKENS = {**MONTHS, **{name[:3]: n for name, n in MONTHS.items()}}
# Words people say -> words that end up in file names (Italian and English).
GROUPS = [
    {"bolletta", "fattura", "ft", "invoice", "bill"},
    {"luce", "enel", "energia", "elettrica", "edison", "a2a", "hera", "iren", "acea", "sorgenia", "kwh", "pod"},
    {"gas", "metano", "italgas", "smc", "pdr", "eni", "plenitude"},
    {"acqua", "idrico", "acquedotto"},
    {"telefono", "cellulare", "tim", "telecom", "vodafone", "windtre", "wind", "iliad", "fastweb"},
    {"internet", "fibra", "adsl", "wifi", "modem"},
    {"stipendio", "cedolino", "busta", "paga", "payslip"},
    {"tasse", "f24", "imu", "tari", "730", "redditi", "irpef", "unico"},
    {"curriculum", "cv", "resume"},
    {"identita", "ci", "cie"},
    {"fiscale", "cf", "sanitaria"},
    {"contratto", "contract", "accordo"},
    {"ricevuta", "receipt", "scontrino"},
    {"garanzia", "warranty", "scontrino"},
    {"assicurazione", "polizza", "insurance", "rca"},
    {"auto", "macchina", "veicolo", "bollo", "libretto"},
    {"referto", "analisi", "esami", "visita", "medico"},
    {"ricetta", "prescrizione"},
    {"affitto", "locazione", "canone", "inquilino"},
    {"mutuo", "finanziamento", "prestito", "rata"},
    {"banca", "estratto", "iban", "bonifico", "statement"},
    {"biglietto", "ticket", "boarding", "volo", "flight", "treno"},
    {"preventivo", "offerta", "quote", "quotazione"},
    {"verbale", "riunione", "meeting", "minuta"},
    {"manuale", "istruzioni", "guida", "manual"},
    {"certificato", "attestato", "certificate"},
    {"multa", "contravvenzione"},
    {"passaporto", "passport"},
    {"patente", "license"},
    {"tesi", "thesis"},
    {"foto", "photo", "img", "immagine"},
]
SYNONYMS: dict[str, set[str]] = {}
for _group in GROUPS:
    for _word in _group:
        SYNONYMS.setdefault(_word, set()).update(_group - {_word})
# Where a file is, said in words: these restrict or favour a user folder instead of matching names.
PLACES = {"download": "Download", "downloads": "Download", "scaricati": "Download", "scaricato": "Download",
          "scaricata": "Download", "scaricate": "Download", "desktop": "Desktop",
          "scrivania": "Desktop", "documenti": "Documenti"}
RECENT = {"oggi": 1, "ieri": 2, "recente": 30, "recenti": 30, "ultimo": 30, "ultima": 30, "ultimi": 30, "ultime": 30,
          "nuovo": 30, "settimana": 8}
# Mingo's topic folders and the words that put a file in one (used by organize and by the search).
TOPICS: dict[str, list[str]] = {
    "Bollette": [
        "bolletta", "bollette", "enel", "a2a", "hera", "iren", "acea", "edison", "plenitude", "sorgenia",
        "servizio elettrico", "energia elettrica", "gas naturale", "fornitura", "codice pod", "codice pdr", "kwh", "smc",
        "tim spa", "telecom", "vodafone", "windtre", "wind tre", "fastweb", "iliad", "servizio idrico", "canone rai",
    ],
    "Banca e pagamenti": [
        "estratto conto", "conto corrente", "bonifico", "iban", "banca", "intesa sanpaolo", "unicredit",
        "bper", "fineco", "bancoposta", "postepay", "paypal", "satispay", "carta di credito", "mutuo",
        "prestito", "f24", "pagopa", "ricevuta di pagamento", "addebito", "rendiconto",
    ],
    "Lavoro": [
        "curriculum", "cv", "busta paga", "cedolino", "contratto di lavoro", "assunzione", "dimissioni",
        "preventivo", "offerta commerciale", "fattura elettronica", "partita iva", "riunione", "verbale",
        "report", "colloquio", "progetto", "cliente", "fornitore",
    ],
    "Casa": [
        "affitto", "locazione", "condominio", "amministratore", "rogito", "catasto", "imu", "tari",
        "planimetria", "ristrutturazione", "manuale", "istruzioni", "elettrodomestico", "lavatrice",
        "caldaia", "trasloco",
    ],
    "Auto e trasporti": [
        "bollo auto", "bollo", "assicurazione auto", "rca", "libretto di circolazione", "patente",
        "revisione", "tagliando", "multa", "contravvenzione", "carrozzeria", "officina", "telepass", "targa",
    ],
    "Salute": [
        "referto", "ricetta medica", "ricetta", "analisi del sangue", "analisi", "esami", "visita",
        "medico", "asl", "ospedale", "farmacia", "certificato medico", "tessera sanitaria", "vaccino",
        "prenotazione cup", "fascicolo sanitario", "dentista",
    ],
    "Scuola e corsi": [
        "tesi", "appunti", "lezione", "universita", "esame", "scuola", "compiti", "corso", "attestato",
        "certificato di frequenza", "iscrizione", "libretto universitario", "slide", "dispensa",
    ],
    "Documenti personali": [
        "carta d identita", "carta identita", "carta di identita", "passaporto", "codice fiscale", "spid", "isee",
        "730", "modello 730", "certificazione unica", "cud", "permesso di soggiorno", "certificato di nascita",
        "stato di famiglia", "residenza", "firma digitale", "anagrafe",
    ],
    "Acquisti e garanzie": [
        "conferma d ordine", "ordine n", "amazon", "ebay", "zalando", "scontrino", "ricevuta", "garanzia",
        "reso", "spedizione", "fattura di acquisto", "acquisto", "corriere",
    ],
    "Viaggi": [
        "biglietto", "carta d imbarco", "boarding pass", "prenotazione", "booking", "airbnb", "hotel",
        "volo", "ryanair", "easyjet", "ita airways", "trenitalia", "italo", "itinerario", "check in",
    ],
}


def distance(a: str, b: str) -> int:
    """Letters added, dropped, changed or swapped to go from one word to the other."""
    d = [[i + j if not i * j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


# how an Italian hears and writes the names of others: «uotsap», «spotifai», «cróm»
_HEARD = [(r"xc|x", "cs"), (r"ph", "f"), (r"ck|ch|k|q", "c"), (r"sh|sch", "s"), (r"[yj]|ee|ea|ai\b", "i"), (r"oo|ou", "u"), (r"wha|uo|wa", "ua"),
          (r"w", "u"), (r"z", "s"), (r"h", ""), (r"(.)\1", r"\1")]


@lru_cache(maxsize=20000)
def heard(word: str) -> str:
    for a, b in _HEARD:
        word = re.sub(a, b, word)
    return word


def nearness(said: str, name: str) -> float:
    """How much a name sounds like the one said, 0 to 1: each word said against the nearest of the name."""
    words, there = [heard(w) for w in tokens(said) if w not in STOP], [heard(w) for w in tokens(name) if len(w) > 2 or w.isdigit()]
    if not words or not there:
        return 0.0
    whole = SequenceMatcher(None, "".join(words), "".join(there)).ratio()
    each = sum(len(w) * max(SequenceMatcher(None, w, t).ratio() for t in there) for w in words) / (sum(map(len, words)) or 1)
    return max(whole, each)


def nearest(said: str, names, enough: float = 0.72, limit: int = 3) -> list[str]:
    """The names most like the one said, the best first; [] when none is."""
    scored = sorted(((nearness(said, name), name) for name in set(names)), reverse=True)
    return [name for score, name in scored[:limit] if score >= max(enough, scored[0][0] - 0.05)]


def tokens(text: str) -> list[str]:
    """'BollettaEnel_03-2024' -> ['bolletta', 'enel', '03', '2024']"""
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return re.findall(r"[a-z]+|\d+", normalize(text))


def stem(word: str) -> str:
    """Rough Italian stem, enough to match singular and plural: bollette/bolletta, banche/banca."""
    if len(word) < 5 or not word.isalpha():
        return word
    word = word.rstrip("aeio") or word
    return word[:-1] if word.endswith(("ch", "gh")) else word


def close(a: str, b: str) -> bool:
    """One typo for words of 4-8 letters, two for longer ones (swapped letters count as one)."""
    limit = 1 if len(a) < 9 else 2
    if len(a) < 4 or abs(len(a) - len(b)) > limit or a[0] != b[0] and a[1:2] != b[1:2]:
        return False
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1]))
            if prev2 and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return False
        prev2, prev = prev, cur
    return prev[-1] <= limit


@lru_cache(maxsize=1)
def _topics() -> list[tuple[set[str], set[str]]]:
    """Mingo's topic folders (Bollette, Salute...) and their one-word keywords (enel, referto, imu...)."""
    out = []
    for name, keywords in TOPICS.items():
        words = {k for k in (normalize(k) for k in keywords) if k.isalnum() and len(k) >= 3}
        out.append((set(tokens(name)) - STOP, words))
    return out


@dataclass
class Concept:
    word: str
    synonyms: set[str] = field(default_factory=set)
    folders: set[str] = field(default_factory=set)  # topic folder names that hold this kind of file
    related: set[str] = field(default_factory=set)  # other words of the same topic: "bolletta" -> enel, a2a...
    fuzzy: set[str] = field(default_factory=set)  # words of the index one typo away
    month: int | None = None
    year: int | None = None
    _seen: dict[str, float] = field(default_factory=dict, repr=False)

    @property
    def stem(self) -> str:
        return stem(self.word)

    def match(self, name: list[str], folder: list[str], mtime: float) -> float:
        """How well a file matches this word: 1 exact ... 0 not at all."""
        if self.month or self.year:
            when = time.localtime(mtime)
            if self.month:
                if any(MONTH_TOKENS.get(t) == self.month for t in name):
                    return 1.0
                if any(t.isdigit() and len(t) <= 2 and int(t) == self.month for t in name):
                    return 0.6
                return 0.6 if when.tm_mon == self.month else 0.0
            return 1.0 if str(self.year) in name else 0.7 if when.tm_year == self.year else 0.0
        best = max((self._token(t) for t in name), default=0.0)
        if best < 1.0 and folder:
            best = max(best, 0.6 * max(self._token(t) for t in folder))
            if self.folders and any(t in self.folders for t in folder):
                best = max(best, 0.6)
        return best

    def _token(self, t: str) -> float:
        score = self._seen.get(t)
        if score is None:
            score = self._seen[t] = self._score(t)
        return score

    def _score(self, t: str) -> float:
        w, s = self.word, self.stem
        if t == w:
            return 1.0
        if len(s) >= 4 and t.startswith(s):
            return 0.9
        if t in self.synonyms:
            return 0.8
        if len(w) >= 4 and w in t:
            return 0.75  # "enel" inside "fatturaenel"
        if t in self.fuzzy:
            return 0.65
        if any(len(x) >= 4 and x in t for x in self.synonyms):
            return 0.6
        if t in self.related:
            return 0.5
        return 0.0

    @property
    def is_date(self) -> bool:
        return bool(self.month or self.year)

    def name_terms(self) -> set[str]:
        """Pieces of names that can match, for the database query (short ones would match everything)."""
        if self.is_date:
            return set()
        # the listed synonyms count even when short («curriculum» › «cv»): the ranking checks whole words
        return ({self.word} | {t for t in {self.stem} | self.fuzzy | self.related if len(t) >= 3}
                | {t for t in self.synonyms if len(t) >= 2})

    def folder_terms(self) -> set[str]:
        return set() if self.is_date else {t for t in {self.word, self.stem} | self.folders if len(t) >= 4}


@dataclass
class Query:
    concepts: list[Concept]
    exts: set[str]
    places: set[str]  # user folder labels ("Download", "Desktop"...)
    recent_days: int | None

    @property
    def words(self) -> list[Concept]:
        return [c for c in self.concepts if not c.is_date]

    @property
    def dates(self) -> list[Concept]:
        return [c for c in self.concepts if c.is_date]

    @property
    def empty(self) -> bool:
        return not (self.concepts or self.exts or self.recent_days)


def parse(text: str, kinds: dict[str, set[str]]) -> Query:
    concepts, exts, places, recent = [], set(), set(), None
    for w in tokens(text.replace("'", " ")):
        if w in STOP:
            continue
        if w in kinds:
            exts |= kinds[w]
        elif w in PLACES:
            places.add(PLACES[w])
        elif w in RECENT:
            recent = min(recent or 999, RECENT[w])
        elif w in MONTHS:
            concepts.append(Concept(w, month=MONTHS[w]))
        elif w.isdigit() and len(w) == 4 and w[:2] in ("19", "20"):
            concepts.append(Concept(w, year=int(w)))
        elif len(w) >= 2 and not any(c.word == w for c in concepts):
            c = Concept(w, synonyms=set(SYNONYMS.get(w, ())) | set(SYNONYMS.get(stem(w), ())))
            for folder_words, keywords in _topics():
                if w in keywords or w in folder_words or any(stem(k) == stem(w) for k in keywords | folder_words):
                    c.folders |= folder_words
                    c.related |= keywords - {w}
            concepts.append(c)
    return Query(concepts, exts, places, recent)


class Vocabulary:
    """Every word of the file names, grouped by length and letters so a typo is checked against few words."""

    def __init__(self, words: set[str]):
        self.words = {w for w in words if w.isalpha() and len(w) >= 3}
        self.by_prefix: dict[str, set[str]] = {}
        self.buckets: dict[tuple[int, int, str], set[str]] = {}
        for w in self.words:
            self._put(w)

    def _put(self, w: str) -> None:
        self.by_prefix.setdefault(w[:4], set()).add(w)
        self.buckets.setdefault((len(w), 0, w[0]), set()).add(w)
        self.buckets.setdefault((len(w), 1, w[1]), set()).add(w)

    def add(self, words) -> None:
        """The words of a file that just appeared (the index's watcher): no need to rebuild everything."""
        for w in words:
            if w.isalpha() and len(w) >= 3 and w not in self.words:
                self.words.add(w)
                self._put(w)

    def known(self, word: str, stem_: str) -> bool:
        """The word, or a plural/singular of it, is already in some file name."""
        return word in self.words or (len(stem_) >= 4 and any(v.startswith(stem_) for v in self.by_prefix.get(stem_[:4], ())))

    def close_to(self, word: str) -> set[str]:
        limit = 1 if len(word) < 9 else 2
        found = set()
        for n in range(len(word) - limit, len(word) + limit + 1):
            for key in ((n, 0, word[0]), (n, 1, word[1:2])):
                found |= {w for w in self.buckets.get(key, ()) if close(word, w)}
        return found


def add_typos(query: Query, vocabulary: Vocabulary) -> None:
    """Words not found as written get the closest words of the index ("boletta" -> "bolletta")."""
    for c in query.concepts:
        if c.is_date or len(c.word) < 4 or not c.word.isalpha() or vocabulary.known(c.word, c.stem):
            continue
        c.fuzzy = vocabulary.close_to(c.word)


DOCUMENT_EXTS = {"pdf", "doc", "docx", "odt", "rtf", "txt", "md", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp",
                 "jpg", "jpeg", "png", "heic", "gif", "mp3", "mp4", "mov", "zip", "eml", "msg"}


def rank(query: Query, rows: list[tuple[str, int, float]], folder_tokens, prio: list[str], place_roots: list[str]):
    """rows: (path, size, mtime). Returns the rows that match enough, best first.

    A file must match every word when there are one or two, at least half of them otherwise; if nothing
    does, the closest files are shown anyway. Months and years only push files up, they never hide them."""
    now = time.time()
    words, dates = query.words, query.dates
    scored = []
    for path, size, mtime in rows:
        if query.recent_days and now - mtime > query.recent_days * 86400:
            continue
        name = tokens(re.split(r"[\\/]", path)[-1].rsplit(".", 1)[0])
        folder = folder_tokens(path)
        quality = [c.match(name, folder, mtime) for c in words]
        when = [c.match(name, folder, mtime) for c in dates]
        hits = sum(1 for q in quality if q > 0)
        if not words and dates and not all(when):
            continue  # "i file di marzo": here the month is the whole request
        boost = sum(when)
        file_name = path.replace("\\", "/").rsplit("/", 1)[-1]
        if "." in file_name and file_name.rsplit(".", 1)[-1].lower() in DOCUMENT_EXTS:
            boost += 0.1  # a tie between «CV_mario.pdf» and a program's «cv» data file: people look for documents
        if any(path.startswith(p) for p in prio):
            boost += 0.5
        if place_roots and any(path.startswith(p) for p in place_roots):
            boost += 0.8
            if any(path.startswith(p) and os.sep not in path[len(p):] for p in place_roots):
                boost += 0.3  # «sul desktop»: on the Desktop itself before Desktop\ITS\Linux\...
        if words and name and all(any(c.match([t], [], mtime) >= 1.0 for c in words) for t in name):
            boost += 0.5  # «appunti»: the file called just «appunti» before «appunti_GOAT_Mirko_10»
        scored.append(((hits, sum(quality) + boost, mtime), (path, size, mtime)))
    n = len(words)
    needed = n if n <= 2 else (n + 1) // 2
    good = [s for s in scored if s[0][0] >= needed]
    if not good and n:
        good = [s for s in scored if s[0][0] >= max(1, needed - 1)]  # nothing matches all: the closest ones
    good.sort(key=lambda s: s[0], reverse=True)
    return [row for _, row in good]
