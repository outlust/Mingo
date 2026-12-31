"""Everyday questions that are not about the PC: time, dates and holidays, weather, timers and reminders,
calculations and unit conversions. All offline except the weather (Open-Meteo: no account, only the city)."""
import ast
import json
import math
import operator
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from mingo.core.answer import MONTHS, WEEKDAYS, say_date
from mingo.core.config import Kept, data_dir
from mingo.core.memory import normalize

UNITS = {"zero": 0, "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6,
         "sette": 7, "otto": 8, "nove": 9, "dieci": 10, "undici": 11, "dodici": 12, "tredici": 13,
         "quattordici": 14, "quindici": 15, "sedici": 16, "diciassette": 17, "diciotto": 18, "diciannove": 19}
TENS = {"venti": 20, "trenta": 30, "quaranta": 40, "cinquanta": 50, "sessanta": 60, "settanta": 70,
        "ottanta": 80, "novanta": 90}


# ---- numbers said in words -----------------------------------------------------------------------

def word_number(word: str) -> int | None:
    """'venticinque' -> 25, 'trecentocinquanta' -> 350, 'duemilaventi' -> 2020, '7' -> 7."""
    w = normalize(word)
    if not w:
        return None
    if w.isdigit():
        return int(w)
    if w in UNITS:
        return UNITS[w]
    for sep, base in (("mila", 1000), ("mille", 1000), ("cent", 100)):
        if sep in w:
            left, rest = w.split(sep, 1)
            if sep == "mille" and left:
                continue
            times = 1 if not left else word_number(left)
            tail = 0 if not rest else word_number(rest)
            if sep == "cent" and rest.startswith("o"):  # trecentocinquanta, but centottanta
                tail = 0 if rest == "o" else word_number(rest[1:]) if word_number(rest[1:]) is not None else tail
            if times is not None and tail is not None and tail < base:
                return times * base + tail
            return None
    for name, value in TENS.items():
        stem = name[:-1]
        if w == name:
            return value
        for rest in (w[len(name):] if w.startswith(name) else None, w[len(stem):] if w.startswith(stem) else None):
            if rest and rest in UNITS:
                return value + UNITS[rest]
    return None


def numbers_to_digits(text: str) -> str:
    return re.sub(r"[a-zàèéìòù]+", lambda m: str(n) if (n := word_number(m.group(0))) is not None and
                  m.group(0).lower() not in ("un", "una", "uno") else m.group(0), text, flags=re.I)


# ---- time and dates ------------------------------------------------------------------------------

def easter(year: int) -> date:
    """Gregorian Easter (anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month = (h + m - 7 * n + 114) // 31
    return date(year, month, (h + m - 7 * n + 114) % 31 + 1)


HOLIDAYS = {
    "capodanno": lambda y: date(y, 1, 1), "epifania": lambda y: date(y, 1, 6), "befana": lambda y: date(y, 1, 6),
    "san valentino": lambda y: date(y, 2, 14), "pasqua": easter, "pasquetta": lambda y: easter(y) + timedelta(1),
    "festa della liberazione": lambda y: date(y, 4, 25), "liberazione": lambda y: date(y, 4, 25),
    "festa dei lavoratori": lambda y: date(y, 5, 1), "primo maggio": lambda y: date(y, 5, 1),
    "festa della repubblica": lambda y: date(y, 6, 2), "ferragosto": lambda y: date(y, 8, 15),
    "halloween": lambda y: date(y, 10, 31), "ognissanti": lambda y: date(y, 11, 1),
    "immacolata": lambda y: date(y, 12, 8), "vigilia di natale": lambda y: date(y, 12, 24),
    "natale": lambda y: date(y, 12, 25), "santo stefano": lambda y: date(y, 12, 26),
    "san silvestro": lambda y: date(y, 12, 31), "ultimo dell'anno": lambda y: date(y, 12, 31), "capodanno prossimo": lambda y: date(y + 1, 1, 1),
}


NAMED = {"epifania": "l'Epifania", "befana": "la Befana", "festa della liberazione": "la festa della Liberazione", "liberazione": "la Liberazione",
         "festa dei lavoratori": "la festa dei lavoratori", "primo maggio": "il Primo maggio", "festa della repubblica": "la festa della Repubblica",
         "immacolata": "l'Immacolata", "vigilia di natale": "la vigilia di Natale", "san valentino": "San Valentino", "santo stefano": "Santo Stefano",
         "san silvestro": "San Silvestro", "ultimo dell'anno": "San Silvestro"}


def _label(d: date, said: str, today: date) -> str:
    """'Natale', 'la Befana' for a holiday, 'il 15 agosto' for a date said as numbers or words."""
    if said in HOLIDAYS:
        return NAMED.get(said, said.capitalize())
    return f"il {d.day} {MONTHS[d.month - 1]}" + (f" {d.year}" if d.year != today.year else "")


# a day that is not the one meant: «a venerdì, perché domani ho il dentista», «venerdì invece di lunedì», «non il 4, il 6» (text without accents)
OTHER_DAY = re.compile(r"\b(?:perche|siccome|visto che|dato che|poiche|(?<!ogni )tanto)\b[^,.;:]*|"
                       r"\b(?:invece (?:di|che)|anziche|al posto di)\s+(?:di\s+)?(?:il\s+)?\w+|\bnon il \d{1,2}(?:/\d{1,2})?\b")


def find_date(text: str, today: date) -> tuple[date, str] | None:
    """The day a sentence talks about: oggi, domani, il 15 agosto, 15/8, lunedì prossimo, tra 3 giorni, Natale..."""
    t = numbers_to_digits(normalize(text))
    return _date_in(OTHER_DAY.sub(" ", t), today) or _date_in(t, today)


def _date_in(t: str, today: date) -> tuple[date, str] | None:
    for word, delta in (("dopodomani", 2), ("domani", 1), ("ieri l altro", -2), ("altro ieri", -2),
                        ("ieri", -1), ("oggi", 0)):
        if re.search(rf"\b{word}\b", t):
            return today + timedelta(delta), word
    m = re.search(r"\b(?:tra|fra) (\d+) (giorni|giorno|settimane|settimana|mesi|mese)\b", t)
    if m:
        n, unit = int(m.group(1)), m.group(2)
        days = n * (7 if unit.startswith("settiman") else 30 if unit.startswith("mes") else 1)
        return today + timedelta(days), m.group(0)
    for name in sorted(HOLIDAYS, key=len, reverse=True):
        if re.search(rf"\b{name}\b", t):
            d = HOLIDAYS[name](today.year)
            if d < today:
                d = HOLIDAYS[name](today.year + 1)
            return d, name
    months = "|".join(normalize(m) for m in MONTHS)
    m = re.search(rf"\b(\d{{1,2}})(?: |o )?({months})(?: (\d{{4}}))?\b", t) or re.search(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?\b", t)
    if m:
        day = int(m.group(1))
        month = MONTHS.index(m.group(2)) + 1 if not m.group(2).isdigit() else int(m.group(2))
        year = int(m.group(3)) if m.group(3) else today.year
        year += 2000 if year < 100 else 0
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if not m.group(3) and d < today - timedelta(days=1) and "scors" not in t:
            d = d.replace(year=d.year + 1)
        return d, m.group(0)
    week = [normalize(w) for w in WEEKDAYS]
    days = list(re.finditer(rf"\b(?:{'|'.join(week)})\b", t))
    if days:  # the first one said, but for the one it is moved from: «da venerdì a lunedì»
        name = next((m for m in days if not re.search(r"\b(?:da|dal|dalla|non)\s+$", t[:m.start()])), days[0]).group(0)
        ahead = (week.index(name) - today.weekday()) % 7 or 7
        return today + timedelta(ahead - 7 if "scors" in t else ahead), name
    return None


def answer_time(now: datetime | None = None) -> str:
    now = now or datetime.now()
    if now.hour == 1:
        return f"È l'una e {now.minute:02d}." if now.minute else "È l'una in punto."
    return f"Sono le {now.hour}:{now.minute:02d}."


def answer_date(text: str, now: datetime | None = None) -> str:
    today = (now or datetime.now()).date()
    found = find_date(text, today)
    if not found:
        week = today.isocalendar()[1]
        return f"Oggi è {say_date(today, today)} {today.year} (settimana {week} dell'anno)."
    d, said = found
    if d == today:
        return f"Oggi è {say_date(d, today)} {d.year}."
    if d == today + timedelta(1):
        return f"Domani è {say_date(d, today)}."
    if d == today - timedelta(1):
        return f"Ieri era {say_date(d, today)}."
    verb = "era" if d < today else "sarà"
    days = (d - today).days
    when = f"tra {days} giorni" if days > 0 else f"{-days} giorni fa"
    if said in HOLIDAYS:
        label = _label(d, said, today)
        return f"{label[0].upper()}{label[1:]} {verb} {say_date(d, today)} ({when})."
    label = _label(d, said, today) if re.search(r"\d", said) else said.capitalize()
    if label.startswith("il "):
        return f"{label.capitalize()} {verb} {WEEKDAYS[d.weekday()]} ({when})."
    return f"{label} {verb} {say_date(d, today)} ({when})."


def answer_countdown(text: str, now: datetime | None = None) -> str:
    today = (now or datetime.now()).date()
    found = find_date(text, today)
    if not found:
        return "Dimmi la data: per esempio «quanti giorni mancano al 15 agosto» o «quanto manca a Natale»."
    d, said = found
    days = (d - today).days
    if days == 0:
        return f"È oggi! ({say_date(d, today)})"
    if days < 0:
        return f"È già passato: era {say_date(d, today)}, {-days} giorni fa."
    weeks = ""
    if days >= 14:
        weeks = f", cioè {days // 7} settimane" + (f" e {days % 7} giorn{'o' if days % 7 == 1 else 'i'}" if days % 7 else "")
    label = _label(d, said, today)
    if days == 1:
        return f"Manca 1 giorno: {label} è domani."
    when = WEEKDAYS[d.weekday()] if label.startswith("il ") else say_date(d, today)
    return f"Mancano {days} giorni{weeks}: {label} è {when}."


# ---- calculations and conversions ----------------------------------------------------------------

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _evaluate(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("too big")
        return OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_evaluate(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "sqrt" and len(node.args) == 1:
        return math.sqrt(_evaluate(node.args[0]))
    raise ValueError("not arithmetic")


def nice(n: float) -> str:
    if abs(n - round(n)) < 1e-9:
        return f"{round(n):,}".replace(",", ".")
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".").rstrip("0").rstrip(",")


def _vat(t: str) -> str | None:
    """«15 euro più iva», «100 iva compresa senza iva», «scorpora l'iva da 122», «iva al 10% su 50»."""
    if not re.search(r"\biva\b", t):
        return None
    rate = re.search(r"\biva\s+(?:al\s+)?(\d+(?:\.\d+)?)\s*%?", t)
    rate = float(rate.group(1)) if rate else 22.0
    amounts = [float(x) for x in re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)(?!\s*%)", re.sub(r"\biva\s+(?:al\s+)?\d+(?:\.\d+)?\s*%?", " ", t))]
    if not amounts:
        return None
    x = amounts[0]
    if re.search(r"\b(?:scorpor\w*|senza|tolta|togli\w*|meno|compresa|inclusa|ivato|ivata)\b", t):
        net = x / (1 + rate / 100)
        return f"Senza IVA ({nice(rate)}%) {_money(x)} diventa {_money(net)}: l'IVA è {_money(x - net)}."
    gross = x * (1 + rate / 100)
    return f"{_money(x)} più IVA al {nice(rate)}% fa {_money(gross)} (di cui IVA {_money(gross - x)})."


def _money(x: float) -> str:
    """18.3 → «18,30 €»: money with its two decimals."""
    return f"{x:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".") + " €"


# sums as they are said: «dividi 100 per 8» is no «100 per 8», «sottrai 9 da 12» has its numbers the other way round
_N = r"(\d+(?:\.\d+)?)"
SAID_SUMS = [(re.compile(said), sum_) for said, sum_ in (
    (rf"\bdivi(?:di(?:mi)?|do|dere|dendo) {_N} (?:per|in|tra) {_N}", r"\1 / \2"), (r"\bdiviso per\b", "/"),
    (rf"\b(?:sottrai|sottraggo|togli|tolgo) {_N} (?:da|a) {_N}", r"\2 - \1"), (rf"\baggiung(?:i|o) {_N} a {_N}", r"\2 + \1"),
    (rf"\b(?:il )?doppio di {_N}", r"\1 * 2"), (rf"\b(?:il )?triplo di {_N}", r"\1 * 3"), (rf"\b(?:la )?meta di {_N}", r"\1 / 2"),
    (rf"\bun terzo di {_N}", r"\1 / 3"), (rf"\bun quarto di {_N}", r"\1 / 4"), (rf"\bun quinto di {_N}", r"\1 / 5"), (rf"\bun decimo di {_N}", r"\1 / 10"),
    (r"\b(?:fa(?:i|mmi) )?(?:la )?somma(?:mi|re)?(?: di| tra)? ((?:\d[\d.]*(?:,? e |,? piu |, )?)+)",  # «la somma di 12, 30 e 8»
     lambda m: " + ".join(re.findall(r"\d+(?:\.\d+)?", m[1]))),
    (rf"radice quadrata di {_N}", r"sqrt(\1)"), (rf"{_N} ?% (?:di|su) {_N}", r"(\1 * \2 / 100)"),
    (rf"{_N} ?(meno|piu|\+|-) ?(?:il |lo |l'|un )?{_N} ?%", lambda m: f"{m[1]} * (1 {'-' if m[2] in ('meno', '-') else '+'} {m[3]} / 100)"))]
# the words around a sum. With any other one it is no sum: «quanto viene il volo del 12 per 2»
AROUND_A_SUM = re.compile(
    r"\b(?:quant\W?\s?e|quanto|fa|fai|fare|fammi|fanno|viene|verrebbe|calcola\w*|calcoli|moltiplica\w*|risultato|dimmi|sapere|sai|mi|dici|puoi|"
    r"potresti|vorrei|voglio|se|e|il|lo|la|un|di|del|persone|amici|parti|uguale|mingo|ehi|hey|scusa|senti|allora|dai|tipo|ma|per favore|"
    r"per piacere|grazie|please|adesso|ora|subito)\b")


def calculate(text: str) -> str | None:
    """'quanto fa il 20% di 350', '12 per 7', 'radice quadrata di 81', '3 alla seconda'."""
    t = numbers_to_digits(re.sub(r"\bper ?cento\b", "%", normalize(text)))
    t = re.sub(r"(\d)\.(\d{3})\b", r"\1\2", t)  # 1.500 -> 1500
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)  # 2,5 -> 2.5
    t = re.sub(r"\b(\d+) e mezz[oa]\b", r"\1.5", t)
    vat = _vat(t)
    if vat:
        return vat
    t = re.sub(r" ?(?:\beuro\b|€)", "", t)
    share = re.search(rf"{_N} ?% (?:di|su) {_N}", t)
    if share and not re.search(r"\d", t[:share.start()] + t[share.end():]):
        a, b = float(share[1]), float(share[2])
        return f"Il {nice(a)}% di {nice(b)} fa {nice(a * b / 100)}."
    for said, sum_ in SAID_SUMS:
        t = said.sub(sum_, t)
    t = AROUND_A_SUM.sub(" ", t)
    for words, symbol in ((r"\bpiu\b", "+"), (r"\bmeno\b", "-"), (r"\b(?:per|x|moltiplicato per|volte)\b|(?<=\d)x(?=\d)", "*"),
                          (r"\b(?:diviso|diviso per|fratto)\b", "/"), (r"\balla seconda\b", "**2"),
                          (r"\bal quadrato\b", "**2"), (r"\balla terza\b", "**3"), (r"\belevato (?:alla|a)\b", "**")):
        t = re.sub(words, symbol, t)
    expr = re.sub(r"[^\w+\-*/(). ]", " ", t).strip(" .")
    if "%" in t or re.search(r"(?!sqrt\b)\b[^\W\d]", expr) or not re.search(r"\d\)? *[+\-*/]|sqrt", expr):
        return None
    try:
        value = _evaluate(ast.parse(expr, mode="eval").body)
    except (SyntaxError, ValueError, ZeroDivisionError, TypeError, OverflowError):
        return None
    return f"Fa {nice(value)}."


# unit -> (dimension, factor to the base unit); temperatures are handled apart
UNIT_TABLE = {
    "km": ("lunghezza", 1000), "chilometri": ("lunghezza", 1000), "chilometro": ("lunghezza", 1000),
    "m": ("lunghezza", 1), "metri": ("lunghezza", 1), "metro": ("lunghezza", 1),
    "cm": ("lunghezza", 0.01), "centimetri": ("lunghezza", 0.01), "centimetro": ("lunghezza", 0.01),
    "mm": ("lunghezza", 0.001), "millimetri": ("lunghezza", 0.001),
    "miglia": ("lunghezza", 1609.344), "miglio": ("lunghezza", 1609.344),
    "piedi": ("lunghezza", 0.3048), "piede": ("lunghezza", 0.3048),
    "pollici": ("lunghezza", 0.0254), "pollice": ("lunghezza", 0.0254),
    "kg": ("peso", 1000), "chili": ("peso", 1000), "chilo": ("peso", 1000), "chilogrammi": ("peso", 1000),
    "g": ("peso", 1), "grammi": ("peso", 1), "grammo": ("peso", 1), "etti": ("peso", 100), "etto": ("peso", 100),
    "libbre": ("peso", 453.592), "libbra": ("peso", 453.592), "once": ("peso", 28.3495), "oncia": ("peso", 28.3495),
    "litri": ("volume", 1), "litro": ("volume", 1), "l": ("volume", 1), "ml": ("volume", 0.001),
    "millilitri": ("volume", 0.001), "galloni": ("volume", 3.78541), "gallone": ("volume", 3.78541),
    "tazze": ("volume", 0.24), "tazza": ("volume", 0.24),
    "giorni": ("tempo", 86400), "giorno": ("tempo", 86400), "ore": ("tempo", 3600), "ora": ("tempo", 3600),
    "minuti": ("tempo", 60), "minuto": ("tempo", 60), "secondi": ("tempo", 1), "settimane": ("tempo", 604800),
    "gb": ("dati", 1024**3), "mb": ("dati", 1024**2), "tb": ("dati", 1024**4), "kb": ("dati", 1024),
}
TEMPS = {"celsius": "C", "gradi": "C", "centigradi": "C", "fahrenheit": "F", "kelvin": "K"}


def _unit_after(words: list[str], i: int) -> str | None:
    """The unit right after the number ("100 gradi fahrenheit" -> fahrenheit)."""
    for j in range(i, min(i + 3, len(words))):
        w = words[j]
        if w == "gradi" and j + 1 < len(words) and words[j + 1] in TEMPS:
            continue
        if w in UNIT_TABLE or w in TEMPS:
            return w
    return None


def _whole(m: re.Match) -> str:
    """«2 ore e mezza» → «2.5 ore», «1 metro e 80» → «1.8 metro», «1 ora e 20 minuti» → «1.33 ora»."""
    n, unit, more = float(m[1]), m[2], m[3]
    more = 0.5 if more.startswith("mezz") else 0.25 if more.startswith("un") else float(more.split()[0]) / (100 if unit.startswith("metr") else 60)
    return f"{n + more:.10g} {unit}"


def _unit(n: float, unit: str) -> str:
    """The unit as said, one or many: «1 ora», «1,5 ore»."""
    same = [u for u in UNIT_TABLE if len(u) > 2 and UNIT_TABLE[u] == UNIT_TABLE[unit]]
    return unit if len(unit) < 3 or not same else same[n == 1 and len(same) > 1]


def convert(text: str) -> str | None:
    """'10 miglia in km', 'quanti grammi sono 2 etti', '100 fahrenheit in celsius': the unit after the number
    is the one you have, the other one is the one you want."""
    t = numbers_to_digits(normalize(text)).replace(",", ".")
    for part, n in ((r"tre quarti", "0.75"), (r"3 quarti", "0.75"), (r"un quarto", "0.25"), (r"mezz[oa]?", "0.5")):
        t = re.sub(rf"\b{part}(?: di |(?: d)?['’ ] ?)(?=(?:{'|'.join(UNIT_TABLE)})\b)", n + " ", t)
    t = re.sub(rf"\bun(?:[oa]? |['’] ?)(?=(?:{'|'.join(UNIT_TABLE)})\b)", "1 ", t)  # «una libbra», «un'ora e mezza»
    t = re.sub(r"\b(\d+) (\w+) e (mezz[oa]\b|un quarto\b(?! d))", _whole, t)
    t = re.sub(r"\b(\d+) (metr[oi]|or[ae]) e (\d\d?(?: minuti)?)\b(?! \w*(?:metr|or[ae]\b|giorn))", _whole, t)
    words = re.findall(r"\d+(?:\.\d+)?|[a-z]+", t)
    if sum(w[0].isdigit() for w in words) > 1:  # «3 giorni e 4 ore»: not «3 giorni»
        return None
    at = next((i for i, w in enumerate(words) if w[0].isdigit()), None)
    if at is None:
        return None
    value, src = float(words[at]), _unit_after(words, at + 1)
    others = [w for i, w in enumerate(words) if i != at and (w in UNIT_TABLE or w in TEMPS) and w != src]
    if not src or not others:
        return None
    if src in TEMPS:
        dst = next((TEMPS[w] for w in others if w in TEMPS and TEMPS[w] != TEMPS[src]), None)
        if not dst:
            return None
        a = TEMPS[src]
        c = value if a == "C" else (value - 32) * 5 / 9 if a == "F" else value - 273.15
        out = c if dst == "C" else c * 9 / 5 + 32 if dst == "F" else c + 273.15
        names = {"C": "°C", "F": "°F", "K": "K"}
        return f"{nice(value)} {names[a]} sono {nice(round(out, 1))} {names[dst]}."
    dst = next((w for w in others if w in UNIT_TABLE and UNIT_TABLE[w][0] == UNIT_TABLE[src][0]), None)
    if not dst:
        return None
    result = value * UNIT_TABLE[src][1] / UNIT_TABLE[dst][1]
    return f"{nice(value)} {_unit(value, src)} sono {nice(round(result, 3))} {_unit(round(result, 3), dst)}."


# ---- weather (Open-Meteo: free, no account; only the city name leaves the PC) ---------------------

WEATHER_CODES = {
    0: "sereno", 1: "quasi sereno", 2: "poco nuvoloso", 3: "nuvoloso", 45: "nebbia", 48: "nebbia",
    51: "pioviggine", 53: "pioviggine", 55: "pioviggine", 56: "pioviggine gelata", 57: "pioviggine gelata",
    61: "pioggia debole", 63: "pioggia", 65: "pioggia forte", 66: "pioggia gelata", 67: "pioggia gelata",
    71: "neve debole", 73: "neve", 75: "neve forte", 77: "nevischio", 80: "rovesci", 81: "rovesci",
    82: "rovesci forti", 85: "rovesci di neve", 86: "rovesci di neve", 95: "temporale", 96: "temporale con grandine",
    99: "temporale con grandine",
}
RAINY = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
SNOWY = {71, 73, 75, 77, 85, 86}


class WeatherError(Exception):
    pass


def _get_json(url: str, timeout: float = 8) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mingo/0.2"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def find_city(text: str) -> str | None:
    """'che tempo fa a Milano', 'meteo di Reggio Emilia domani' -> the place, as written."""
    places = re.findall(r"\b(?:a|ad|di|su|per|in|da)\s+([A-ZÀ-Ý][\wà-ÿ'’-]*(?:\s+(?:di|del|della|sul|sull|d'|de|in)?\s*[A-ZÀ-Ý][\wà-ÿ'’-]*)*)", text)
    return next((p.strip() for p in places if normalize(p) not in HOLIDAYS), None)  # «a Capodanno» is a day


class Weather:
    def __init__(self):
        self._cache: dict[str, tuple[float, dict]] = {}

    def forecast(self, city: str) -> dict:
        key = normalize(city)
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 900:
            return hit[1]
        try:
            place = self._place(city)
            q = urllib.parse.urlencode({
                "latitude": place["latitude"], "longitude": place["longitude"], "timezone": "auto", "forecast_days": 7,
                "current": "temperature_2m,weather_code",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            })
            data = _get_json(f"https://api.open-meteo.com/v1/forecast?{q}")
        except WeatherError:
            raise
        except (OSError, ValueError, KeyError) as exc:
            raise WeatherError("Non riesco a scaricare il meteo: controlla la connessione a internet.") from exc
        data["place"] = place.get("name", city)
        self._cache[key] = (time.time(), data)
        return data

    @staticmethod
    def _search(name: str) -> list[dict]:
        q = urllib.parse.urlencode({"name": name, "count": 10, "language": "it", "format": "json"})
        return _get_json(f"https://geocoding-api.open-meteo.com/v1/search?{q}").get("results") or []

    def _place(self, city: str) -> dict:
        """'Reggio Emilia' is officially 'Reggio nell'Emilia': if the whole name is unknown, search the first word
        and keep the place whose region or province contains the other words."""
        places = self._search(city)
        if places:
            exact = [p for p in places if normalize(p.get("name", "")) == normalize(city)]
            return next((p for p in exact or places if p.get("country_code") == "IT"), (exact or places)[0])
        glued = re.fullmatch(r"(?:ad|a|in)\s*([^\W\d_]{3,})", city.strip(), re.I)  # «a Padova» heard «Apadova»
        if glued:
            places = self._search(glued.group(1))
            if places:
                return next((p for p in places if p.get("country_code") == "IT"), places[0])
        words = normalize(city).split()
        if len(words) > 1:
            rest = words[1:]
            for p in self._search(words[0]):
                where = normalize(" ".join(str(p.get(k, "")) for k in ("name", "admin1", "admin2", "admin3")))
                if all(w in where for w in rest if len(w) > 2):
                    return p
        raise WeatherError(f"Non trovo la località «{city}».")


def describe_weather(data: dict, text: str, today: date) -> str:
    place = data["place"]
    daily = data["daily"]
    days = [date.fromisoformat(d) for d in daily["time"]]
    found = find_date(text, today)
    n = normalize(text)
    if "settimana" in n or "prossimi giorni" in n or "weekend" in n or "fine settimana" in n:
        if "weekend" in n or "fine settimana" in n:
            # this weekend if we are in it, otherwise the next one
            saturday = today - timedelta(1) if today.weekday() == 6 else today + timedelta((5 - today.weekday()) % 7)
            wanted = [i for i, d in enumerate(days) if d in (saturday, saturday + timedelta(1)) and d >= today]
        else:
            wanted = list(range(len(days)))
        parts = [f"{WEEKDAYS[days[i].weekday()]} {WEATHER_CODES.get(daily['weather_code'][i], 'variabile')}, "
                 f"{round(daily['temperature_2m_min'][i])}–{round(daily['temperature_2m_max'][i])} °C" for i in wanted]
        return f"Meteo a {place}: " + "; ".join(parts) + "."
    target = found[0] if found else today
    if target not in days:
        return f"Ho le previsioni solo fino a {say_date(days[-1], today)}."
    i = days.index(target)
    code = daily["weather_code"][i]
    rain = daily.get("precipitation_probability_max", [None] * len(days))[i]
    label = "Oggi" if target == today else "Domani" if target == today + timedelta(1) else say_date(target, today).capitalize()
    sky = WEATHER_CODES.get(code, "tempo variabile")
    temps = f"tra {round(daily['temperature_2m_min'][i])} e {round(daily['temperature_2m_max'][i])} °C"
    now = ""
    if target == today and data.get("current"):
        now = f" Adesso ci sono {round(data['current']['temperature_2m'])} °C."
    asks_rain = re.search(r"\b(piov|pioggia|ombrello|nevic|neve)", n)
    if asks_rain:
        wet = code in RAINY or code in SNOWY or (rain or 0) >= 50
        yes_no = "Sì" if wet else "Probabilmente no"
        extra = " Porta l'ombrello." if wet and "ombrello" in n else ""
        chance = f" (probabilità di pioggia: {rain}%)" if rain is not None else ""
        return f"{yes_no}: {label.lower()} a {place} le previsioni dicono {sky}{chance}.{extra}"
    return f"{label} a {place}: {sky}, {temps}" + (f", probabilità di pioggia {rain}%" if rain is not None else "") + f".{now}"


# ---- timers and reminders ------------------------------------------------------------------------

LEAD_WORDS = {"mingo", "ricordami", "ricordamelo", "ricordati", "ricorda", "avvisami", "svegliami", "metti", "imposta",
              "fai", "partire", "un", "una", "il", "la", "timer", "sveglia", "promemoria", "domani", "dopodomani", "oggi",
              "stasera", "stamattina", "presto", "dimmi", "fammi", "ricordare", "di", "che", "per", "a", "e", "mi", "ricordi",
              "avvertimi", "sapere", "suona", "suoni", "suonare", "squilla", "chiamami", "conta", "contami", "conti", "qualcosa"}
DAILY = re.compile(r"\b(?:tutti i giorni|ogni giorno|ogni (mattina|sera))\b", re.I)


def _rings_at(t: str, day: date | None, now: datetime, daily: bool) -> tuple[datetime | None, str]:
    # When a reminder rings, and the sentence without it. The hours are read as in the agenda: «stasera alle 8», «alle
    # 7 di sera», «a mezzogiorno» («alle 8 di sera la pillola» rang at 8 in the morning, 2026-12-25). An hour with no part
    # of the day is the next time it comes; on another day, or every day, a daytime one; an alarm rings as said.
    # (comments, not a docstring: heard.py reads the strings of this file as words that people say)
    from . import agenda  # it imports this file

    rest, clock, _end = agenda.take_times(t)
    part = re.search(agenda.DAY_PART, t)
    if not clock and part and (day or daily):  # «ricordami stasera la pillola»: at 20
        clock = (agenda.PARTS[part.group(1).lower()], 0)
    if not clock:
        return None, t
    rest = re.sub(agenda.DAY_PART, " ", rest)
    said = agenda.TIME_RE.search(t) or agenda.BARE_TIME.search(t)
    if part or not said or not 1 <= int(said.group(1)) < 12:
        due = agenda.at(day or now.date(), clock, t, now)
        return due + timedelta(days=1) if due <= now and not day else due, rest
    early = datetime.combine(day or now.date(), datetime.min.time()).replace(hour=clock[0] % 12, minute=clock[1])
    late = early + timedelta(hours=12)
    if re.search(r"\b(?:svegliami|sveglia|svegliarmi)\b", t, re.I) and day != now.date():
        times = [early]
    elif daily or day and day > now.date():
        times = [early if early.hour > 5 else late]
    else:
        times = [early, late]
    return next((x for x in times if x > now), None if day else times[0] + timedelta(days=1)), rest


# «un'oretta», «un quarto d'ora», «un'ora e mezza»: how long, in numbers
_LASTS = ((r"\bminutin([io])\b", r"minut\1"), (r"\b(or|mezz['’ ]?or)ett([ae])\b", r"\1\2"), (r"\b(?:una )?mezz['’ ]?ora\b", "30 minuti"),
          (r"\bun quarto d['’ ]?ora\b", "15 minuti"), (r"\b(?:tre|3) quarti d['’ ]?ora\b", "45 minuti"), (r"\bun['’ ]ora\b", "1 ora"),
          (r"\bun paio d(?:i |['’ ])\s*(?=or|min)", "2 "), (r"\b(or[ae]) e mezz[ao]\b", r"\1 e 30 minuti"),
          (r"\b(or[ae]) e un quarto\b", r"\1 e 15 minuti"), (r"\b(or[ae]) e (?:tre|3) quarti\b", r"\1 e 45 minuti"))


def _in_numbers(text: str) -> str:
    for said, number in _LASTS:
        text = re.sub(said, number, text, flags=re.I)
    return text


def parse_reminder(text: str, now: datetime | None = None) -> tuple[datetime, str] | None:
    """'ricordami tra 10 minuti di spegnere il forno', 'timer di 5 minuti', 'sveglia alle 7', 'domani alle 9 chiama Luca',
    'domani alle 10 ho il dottore, me lo ricordi un'ora prima?', 'il 3 dicembre pago la luce, me lo ricordi?' (at 9)."""
    from . import agenda  # it imports this file

    now = now or datetime.now()
    t = agenda.plain(DAILY.sub(lambda every: f"di {every.group(1)}" if every.group(1) else "", text))
    t = re.sub(r"\bquando (?:è|e'|e|sono) (?=(le |l['’])|mezz)", lambda m: "al" if m[1] else "a ", t, flags=re.I)  # «quando sono le 5»: «alle 5»
    t = re.sub(r"\bquando (?:è|e'|e|sono|saranno|sarà) passat[aeio]\b", "tra", t, flags=re.I)
    # «domani alle 15 di studiare 2 ore»: with a day or an hour that is how long it lasts, not when it rings («tra 2 ore»,
    # «avvisami dopo 20 minuti», «un timer di 20 minuti per la torta di domani»)
    lasts = (agenda.take_times(t)[1] or agenda.find_day(t, now.date())) and \
        not re.search(r"\b(?:tra|fra)\s+(?:circa\s+)?\d+\s*(?:or[ae]|min|second)|^\W*(?:\w+\W+){0,3}dopo\s+\d+\s*(?:or[ae]|min|second)|"
                      r"\b(?:timer|conto alla rovescia)\b", _in_numbers(t), re.I)
    t = re.sub(r"(?:\S+\s+){1,3}prima\b", lambda m: _in_numbers(m.group(0)), t, flags=re.I) if lasts else _in_numbers(t)
    t = re.sub(r"[,\s]*\b(?:me lo|me la|mi) ricord\w*\s*", " ", t, flags=re.I)  # «…, me lo ricordi?»
    if agenda.TIME_RE.search(t):  # «stasera, dopo cena, verso le nove»: the hour is enough
        t = re.sub(r"\s*,\s*(?:dopo|prima di)\s+(?:cena|pranzo|colazione|merenda)\s*(?=,|$)", " ", t, flags=re.I)
    early = timedelta(0)
    b = re.search(r"\b(\d+)\s*(ore|ora|minuti)\s+prima\b", t, re.I)  # «un'ora prima»: of the time said
    if b:
        early = timedelta(hours=int(b.group(1))) if b.group(2).lower().startswith("or") else timedelta(minutes=int(b.group(1)))
        t = t[:b.start()] + t[b.end():]
    # «alle 5 di comprare il pane per domani»: what the bread is for, not when it rings
    aim = re.search(rf"\b(?:di|a)\s+\w+r(?:e|(?:m|t|s|c|l|v|n)\w{{1,3}})\b.*?(\s+per\s+(?:l[ao]\s+|il\s+)?(?:{agenda._ONE_DAY}|"
                    rf"{'|'.join(agenda.PARTS)}))\W*$", t, re.I) if agenda.take_times(t)[1] else None
    t = t[:aim.start(1)] if aim else t
    m = re.search(r"\b(?:(?:tra|fra|di|da|dopo)\s+(?:circa\s+)?)?(\d+)\s*(ore|ora|minuti|minuto|min|secondi|secondo)\b"
                  r"(?:\s+e\s+(\d{1,2})\b(?:\s*(?:minuti|minuto)\b)?)?", t, re.I) if not (b or lasts) else None
    day = agenda.find_day(t, now.date())
    if m:
        n, unit = int(m.group(1)), m.group(2).lower()
        seconds = n * (3600 if unit.startswith("or") else 1 if unit.startswith("second") else 60)
        if m.group(3):
            seconds += int(m.group(3)) * 60
        due, rest = now + timedelta(seconds=seconds), t[:m.start()] + " " + t[m.end():]
    else:
        due, rest = _rings_at(t, day and day[0], now, bool(DAILY.search(text)))
        if not due and day and day[0] > now.date():  # a day but no time: in the morning, at 9
            due = datetime.combine(day[0], datetime.min.time()).replace(hour=9)
    if not due or due - early <= now:
        return None
    # «un timer di 20 minuti per la torta di domani»; «suona tra un'ora, che devo tirare fuori il pane»
    words = re.sub(r"(?<!\w)[,;:](?=\s*che\b)", " ", agenda._strip_day(rest, day[1]) if day and not m else rest).split()
    lead = ""
    while words and words[0].lower().strip(",.:") in LEAD_WORDS and lead not in ("di", "che"):  # «di partire»: the thing itself
        lead = words.pop(0).lower()
    what = re.sub(r"^(?:devo|dobbiamo|bisogna|c'è da|ho da) (?=\w+r(?:e|mi|ti|ci|lo|la|li|le)\b)", "", " ".join(words).strip(" ,.:;!?"), flags=re.I)
    return due - early, what + (aim.group(1) if aim else "")


class Reminders:
    """Timers and reminders that survive a restart; due ones call on_due(text)."""

    def __init__(self, on_due, path: Path | None = None):
        self.on_due = on_due
        self._lock = threading.Lock()
        self.items: list[dict] = []
        self.file = Kept(path or data_dir() / "reminders.json", lambda kept: self.items.extend(kept), lambda: self.items)
        self._stop = threading.Event()

    def add(self, due: datetime, text: str, daily: bool = False) -> dict:
        item = {"id": uuid.uuid4().hex[:8], "due": due.timestamp(), "text": text} | ({"daily": True} if daily else {})
        with self._lock:
            self.items.append(item)
            self._save()
        return item

    def cancel(self, item_id: str) -> bool:
        with self._lock:
            before = len(self.items)
            self.items = [i for i in self.items if i["id"] != item_id]
            self._save()
            return len(self.items) < before

    def cancel_all(self) -> int:
        with self._lock:
            n, self.items = len(self.items), []
            self._save()
        return n

    def pending(self) -> list[dict]:
        with self._lock:
            return sorted(self.items, key=lambda i: i["due"])

    def start(self) -> None:
        threading.Thread(target=self._loop, name="reminders", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def check(self, now: float | None = None) -> None:
        now = now or time.time()
        with self._lock:
            due = [i for i in self.items if i["due"] <= now]
            self.items = [i for i in self.items if i["due"] > now]
            for i in due:
                if i.get("daily"):  # «tutti i giorni»: the same time tomorrow
                    self.items.append(i | {"due": i["due"] + 86400 * (1 + int((now - i["due"]) // 86400))})
            if due:
                self._save()
            self.file.again()
        for item in due:
            late = now - item["due"] > 120  # Mingo was off when it was due
            self.on_due(item["text"], late)

    def _loop(self) -> None:
        while not self._stop.wait(1.0):
            self.check()

    def _save(self) -> None:
        self.file.save()
