"""The agenda: appointments said in words («segna dal dentista martedì alle 10»), kept on this PC or, once the person
connects it, in their Google or Outlook calendar (the phone shows them too); a notice on the PC before they start.

Here only reading the words and keeping the appointments: the answers are in __init__.py. heard.py reads this file
(the rules use it): comments instead of docstrings in the functions."""
import re
import threading
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from mingo.core.answer import MONTHS, WEEKDAYS
from mingo.core.config import Kept, data_dir
from mingo.core.memory import normalize
from mingo.tools import finder

from .everyday import HOLIDAYS, OTHER_DAY, find_date, numbers_to_digits

REMIND = 60  # minutes before a timed appointment the PC gives its notice, when the person said nothing
ALL_DAY_AT = 9  # an appointment with no time: its notice at 9 in the morning
LENGTH = timedelta(hours=1)  # an appointment with no end lasts one hour
SYNC_EVERY = 600  # seconds between two readings of the connected calendar (for the notices)

_MONTHS = "|".join(MONTHS)
_WEEKDAYS = r"luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica"
_PLAIN_DAYS = "lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica"  # as normalize() writes them
# what follows the hour: «e mezza», «e venti», «meno un quarto», «meno dieci»
_MORE = r"\s+(?:e\s+(?=[\dmtu])|(?=meno\b))(mezz[ao]|un quarto|tre quarti|3 quarti|\d{1,2}|meno\s+(?:un quarto|\d{1,2}))(?!\s*(?:giorn|settiman|mes))"
# «alle otto venti», «alle 22 10»: the minutes said right after the hour. Not «alle 8 20 persone», «alle 8 20 dicembre»
_ON_THE_DOT = rf"\s+(?=[1-5]\d\b(?!\s*(?:{_MONTHS}|person[ae]|amic[ih]|ospiti|invitati|bambin|ragazz|minut|or[ae]\b|second|giorn|settiman|mes[ei]\b|ann[io]\b|"
_ON_THE_DOT += r"euro|volte|pezzi|metri|chil|etti|litri|gradi|posti|coperti|uomini|donne|pagine|foto|file\b|messaggi|mail|%)))"
_HOUR = rf"(\d{{1,2}})(?:(?:\s*[:.]\s*|,|{_ON_THE_DOT})(\d{{2}})(?!\d)|{_MORE})?"
_PART = r"(?:\s+(?:del|di|della|dal|nel|in)?\s*(mattin[ao]|mattinata|pomeriggio|sera|serata|notte))?"
# «alle 10», «alle 10:30», «alle dieci e mezza», «dalle 15 alle 16», «alle 3 del pomeriggio», «per le 8 di sera»,
# «tra le nove e le undici»
TIME_RE = re.compile(rf"\b(?:dalle|alle|all['’]|per le|verso le|sulle|tra le|fra le|(?:d?alle\s+)?ore|entro le|a partire dalle)\s*{_HOUR}{_PART}"
                     rf"(?:\s*(?:-|alle|fino alle|e le)\s*{_HOUR}{_PART})?", re.I)
BARE_TIME = re.compile(r"(?<![\d/.])\b(\d{1,2}):(\d{2})\b")  # «dentista venerdì 10:30»
NOON = re.compile(rf"\b(?:a|per|verso)\s+(mezzogiorno|mezzanotte)\b(?:{_MORE})?|\b(?:all['’]|per l['’]|verso l['’])\s*una\b"
                  rf"(?:{_MORE})?(?:\s+(?:del|di)\s+(notte|pomeriggio))?", re.I)
# a part of the day with no hour: the hour it most likely means («domani pomeriggio dal medico», «stasera cena»)
PARTS = {"mattina": 9, "mattino": 9, "mattinata": 9, "pomeriggio": 15, "sera": 20, "serata": 20, "notte": 22}
_TODAYS = {"stamattina": "mattina", "stamani": "mattina", "domattina": "mattina", "stasera": "sera", "stanotte": "notte"}
# «ricordami dopo pranzo la pastiglia»: with no hour said. Not «la cena», that is the appointment
_BY_MEAL = re.compile(r"\b(prima di|dopo)\s+(colazione|pranzo|cena|mangiare|mangiato)\b", re.I)
_MEAL_HOURS = {"prima di": {"colazione": 7, "cena": 19}, "dopo": {"colazione": 9, "cena": 21}}
PARTS |= {word: PARTS[part] for word, part in _TODAYS.items()}
_THIS = {"mattina": "stamattina", "pomeriggio": "oggi pomeriggio", "sera": "stasera", "notte": "stanotte"}
DAY_PART = re.compile(rf"\b(?:(?:in|di|nel|nella|del|della)\s+)?({'|'.join(PARTS)})\b", re.I)
_RELATIVE = r"dopodomani|domani|oggi|stasera|stamattina|stamani|stanotte|domattina"
_ONE_DAY = (rf"(?:dopodomani|domani|oggi|ieri|(?:{_WEEKDAYS})(?:\s+\d{{1,2}})?|(?:il|l['’])\s*\d{{1,2}}|"
            rf"\d{{1,2}}\s+(?:di\s+)?(?:{_MONTHS}))")
# a day, a part of it or both, as they are said: «domani mattina», «sabato», «la sera di sabato», «stanotte», «di mattina»
_DAY_SAID = re.compile(rf"\b(?:(?P<now>{'|'.join(_TODAYS)})|(?P<day>{_ONE_DAY})(?:,?\s+(?:(?:di|in|nel|nella|la|al)\s+)?"
                       r"(?P<its>mattin[ao]|mattinata|pomeriggio|sera|serata|notte))?|"
                       r"(?P<part>mattin[ao]|mattinata|pomeriggio|sera|serata|notte)"
                       rf"(?:\s+(?:di|del|dell['’])\s*(?P<of>{_ONE_DAY}))?)\b", re.I)
# the reminder asked: «me lo ricordi un'ora prima?», «avvisami il giorno prima», «ricordamelo mezz'ora prima»
REMIND_RE = re.compile(r"[,;]?\s*(?:e\s+)?(?:(?:me\s+lo|me\s+la|mi)\s+ricord\w*|ricorda(?:mi|mel[oa]|telo)|avvisami|"
                       r"avvertimi|fammelo sapere)?\s*(?:(un|una|mezz|\d+)['’ ]?\s*(or[ae]|minut[oi]|giorn[oi])|"
                       r"(il giorno|la sera|la mattina)|(?:con\s+)?(?:un|1)\s+giorno)\s+(?:prima|d['’]anticipo|in anticipo)\b",
                       re.I)
ASK_REMIND = re.compile(r"[,;]?\s*(?:e\s+)?(?:(?:me\s+lo|me\s+la|mi)\s+ricord\w*|ricorda(?:mi|mel[oa]|telo)|avvisami|"
                        r"avvertimi)\b[\s?!.]*$", re.I)  # «…, me lo ricordi?»: the usual notice
# the words before what the appointment is: «segna», «metti in agenda», «aggiungi al calendario», «ricordami che»
LEAD = re.compile(r"^\s*(?:mingo,?\s+)?(?:(?:per favore|ehi|senti),?\s+)?(?:mi\s+)?(?:puoi\s+|potresti\s+|devi\s+)?"
                  r"(?:(?:segna|segnami|segnati|segnatelo|segnatela|segnare|segni|annota|annotami|annotati|annoti|"
                  r"scrivi|scrivimi|scriviti|metti|mettimi|aggiungi|aggiungimi|inserisci|salva|salvami|salvi|fissa|"
                  r"fissami|fissi|prendi|prenota|prenotami|prenoti|appunta|appuntami|appuntati|ricorda|ricordami|"
                  r"ricordati|tieni\s+a\s+mente|tienimi\s+a\s+mente|poi|facciamo|mettiamo)\b)?\s*(?:(?:anche|pure)\s+)?"
                  r"(?:che\s+)?", re.I)
IN_AGENDA = re.compile(r"\s*\b(?:in|nell['’]|nella|sull['’]|sulla|sul|al|all['’]|nel|dentro\s+l['’]|dentro\s+il)\s*"
                       r"(?:mia\s+|tua\s+|tuo\s+|mio\s+)?(?:agenda|calendario)\b(?:\s+(?:di\s+)?(?:google|outlook))?\s*:?", re.I)
# «ho il dottore», «c'è la riunione», «devo andare dal dentista», «vado dal parrucchiere», «abbiamo la cena»
HAVE = re.compile(r"^\s*(?:che\s+)?(?:(?:io|noi)\s+)?(?:ho|o(?=\s+(?:il|lo|la|un|una|l['’]))|abbiamo|hai|avrò|avro|c['’]\s*è|c['’]\s*e|ce|ci sarà|ci sara|"
                  r"devo\s+andare|devo\s+essere|devo|vado|andiamo|sono|siamo|tocca)\b\s*(?:(?:anche|pure)\s+)?(?:a\s+(?=fare\b))?", re.I)
ARTICLE = re.compile(r"^\s*(?:(?:il|lo|la|i|gli|le|un|uno|una|dal|dalla|dallo|dai|dagli|dalle|da|al|alla|allo|ai|"
                     r"agli|alle|a|che|di|del|della|e|per)\s+|(?:un|l|dall|all|nell|sull)['’]\s*|[:,-]\s*)+", re.I)
# words that say a sentence is about the agenda even with no day: «metti in agenda il dentista»
AGENDA_WORDS = re.compile(r"\b(?:agenda|calendario|appuntament[oi]|impegn[oi])\b", re.I)
# what appointments usually are: «cancella il dentista», «sposta la riunione» need no «agenda» to be one
APPOINTMENTS = re.compile(r"\b(?:dentist[ai]|dottor\w*|medic[oi]|pediatra|oculista|cardiolog[oi]|dermatolog\w*|"
                          r"ginecolog\w*|fisioterap\w*|veterinari\w*|parrucchier\w*|barbiere|estetista|meccanico|"
                          r"commercialista|notaio|avvocato|riunion[ei]|colloqui[o]?|esam[ei]|visit[ae]|cen[ae]|pranz[oi]|"
                          r"aperitiv[oi]|incontr[oi]|palestra|calcetto|partit[ae]|allenament[oi]|compleann[oi]|fest[ae]|"
                          r"matrimoni[o]?|battesim[oi]|vol[oi]|tren[oi]|vaccin[oi]|prelievi|prelievo|analisi|lezion[ei]|"
                          r"cors[oi])\b", re.I)
# things done from where one is: told at their time, not an hour before («chiamare Luca alle 9», «pagare la bolletta»).
# Not «portare», «prendere», «accompagnare»: they mean going somewhere, and a notice too late is worse than too early
TASKS = re.compile(r"\b(?:(?:devo|dobbiamo|deve|bisogna|ho da|abbiamo da)\s+)?((?:ri)?chiamare|telefonare|pagare|mandare|"
                   r"inviare|spedire|scrivere|rispondere|prenotare|ordinare|comprare|controllare|accendere|spegnere|"
                   r"annaffiare|innaffiare|stendere|preparare|prendere la (?:pastiglia|medicina|pillola))\b", re.I)


def plain(text: str) -> str:
    # what every reader of days and hours starts from: numbers in digits, and «questa sera» said as «stasera»
    return re.sub(r"\b(?:questa|questo) (mattina|pomeriggio|sera|notte)\b", lambda m: _THIS[m.group(1).lower()],
                  numbers_to_digits(text), flags=re.I)


def _minutes(extra: str) -> int:
    # «e mezza» 30, «un quarto» 15, «venti» 20; «meno dieci» -10
    less, words = extra.lower().startswith("meno"), extra.lower().removeprefix("meno").strip()
    minutes = {"mezza": 30, "mezzo": 30, "un quarto": 15, "tre quarti": 45, "3 quarti": 45}.get(words) or int(words)
    return -minutes if less else minutes


def _part_said(text: str, start: int, end: int, hour: int) -> str:
    # the part of the day of the hour at text[start:end], when it is not right after it: the one of the day said last
    # before it («domani mattina alle 7», «stanotte alle 2») or just after it («alle 6 domattina»). Not a greeting
    # («buona sera»), one refused («domani mattina no, alle 5»), or another day's («ieri sera ho prenotato, domani alle 9»)
    before, after = ([m for m in _DAY_SAID.finditer(t) if not re.search(r"\b(?:buon[ao]?)\s+$", t[:m.start()], re.I)
                      and not re.match(r"\s*,?\s*non?\b", t[m.end():], re.I)] for t in (text[:start], text[end:]))
    if before:
        last = before[-1]
        part = last["now"] or last["its"] or last["part"]
        if part and hour < 6 and re.search(r"\w.*(?:[,;:.!?]|\b(?:e|ma|poi)\s*$)", text[last.end():start]) and \
                PARTS[part.lower()] == PARTS["mattina"]:
            return ""  # «domani mattina lavoro, alle 5 ho il medico»: another thing, later
        if part:
            return part.lower()
        after = [m for m in after if m["part"] and not m["of"]]  # «domani alle 9 dal dentista, stasera …»: another day
    return (after[0]["now"] or after[0]["its"] or after[0]["part"] or "").lower() if after else ""


def _clock(h: str, m: str | None, extra: str | None, part: str | None, text: str) -> tuple[int, int] | None:
    # the hour said, as a time of day: «alle 3» is in the afternoon, «alle 8 di sera» at 20
    hour, minute = int(h), _minutes(extra) if extra else int(m) if m else 0
    part = (part or "").lower()
    part = _TODAYS.get(part, part)
    evening = not part and re.search(r"\b(?:cena|cenare|cenone|aperitivo|cinema|teatro|concerto|discoteca|pizza|pizzeria)\b", text, re.I)
    if part == "notte" or part.startswith("sera") and hour == 12:  # «stasera alle 12»: midnight
        hour = 0 if hour == 12 else hour + 12 if 8 <= hour < 12 else hour
    elif part.startswith(("pomeriggio", "sera")) or evening:
        hour += 12 if 0 < hour < 12 else 0
    elif not part and 1 <= hour <= 7:
        hour += 12  # nobody has the dentist at 3 in the night
    if hour > 23 or abs(minute) > 59:
        return None
    return divmod((hour * 60 + minute) % 1440, 60)  # «alle due meno dieci»: ten to two


def take_times(text: str) -> tuple[str, tuple[int, int] | None, tuple[int, int] | None]:
    # the start and end time said, and the sentence without them
    m = TIME_RE.search(text)
    if m:
        part = m.group(4) or m.group(5) and int(m.group(1)) < int(m.group(5)) and m.group(8)  # «dalle 8 alle 10 di sera»
        part = part or _part_said(text, m.start(), m.end(), int(m.group(1)))
        start = _clock(m.group(1), m.group(2), m.group(3), part, text)
        end = _clock(m.group(5), m.group(6), m.group(7), m.group(8) or part, text) if m.group(5) else None
        if start and end and end <= start and end[0] < 12:
            end = (end[0] + 12, end[1])  # «dalle 11 alle 1»
        return text[:m.start()] + " " + text[m.end():], start, end
    m = NOON.search(text)
    if m:
        part = m.group(4) or _part_said(text, m.start(), m.end(), 1)
        hour = 12 if (m.group(1) or "").lower() == "mezzogiorno" else 0 if m.group(1) else 1 if "notte" in part.lower() else 13
        more = m.group(2) or m.group(3)  # «all'una e mezza», «a mezzogiorno meno un quarto»
        return text[:m.start()] + " " + text[m.end():], divmod((hour * 60 + (_minutes(more) if more else 0)) % 1440, 60), None
    m = BARE_TIME.search(text)
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        part = _part_said(text, m.start(), m.end(), int(m.group(1)))
        return text[:m.start()] + " " + text[m.end():], _clock(m.group(1), m.group(2), None, part, text), None
    m = _BY_MEAL.search(text)
    if m:
        return text[:m.start()] + " " + text[m.end():], (_MEAL_HOURS[m[1].lower()].get(m[2].lower(), 14 if m[1].lower() == "dopo" else 12), 0), None
    return text, None, None


def at(day: date, clock: tuple[int, int], said: str, now: datetime) -> datetime:
    # that hour of that day. The night goes on after midnight: «stanotte alle 2», «sabato notte alle 2», «domani a
    # mezzanotte» are already the day after; not «domani alle 3 di notte» or «alle 0:30», nor «stanotte alle 2» said at one
    begin = datetime.combine(day, datetime.min.time()).replace(hour=clock[0], minute=clock[1])
    night = clock[0] < 6 and re.search(r"\b(?:sta)?notte\b", NOON.sub(" ", TIME_RE.sub(" ", said)), re.I)
    midnight = clock[0] == 0 and not re.search(r"\b00?\b", said)
    return begin + timedelta(days=1) if (night or midnight) and (day > now.date() or begin <= now) else begin


def take_remind(text: str) -> tuple[str, int | None]:
    # the notice asked («un'ora prima», «il giorno prima»), in minutes before; «la sera prima» is said at the start:
    # -1 (the caller puts it at 20 of the day before). None: nothing said
    m = REMIND_RE.search(text)
    if m:
        number, unit, whole = m.group(1), (m.group(2) or "").lower(), (m.group(3) or "").lower()
        if whole == "la sera":
            minutes = -1
        elif whole or not unit:
            minutes = 24 * 60
        else:
            n = 30 if number and number.lower() == "mezz" else 1 if not number or not number.isdigit() else int(number)
            minutes = n * (60 if unit.startswith("or") else 24 * 60 if unit.startswith("giorn") else 1)
            minutes = 30 if number and number.lower() == "mezz" else minutes
        return text[:m.start()] + " " + text[m.end():], minutes
    m = ASK_REMIND.search(text)
    if m:
        return text[:m.start()], None
    return text, None


def find_day(text: str, today: date) -> tuple[date, str] | None:
    # the day of an appointment: what find_date reads, and «il 12», «venerdì 9», «domattina», «stasera»
    t = plain(normalize(text))
    return _day_in(OTHER_DAY.sub(" ", t), today) or _day_in(t, today)


def _day_in(t: str, today: date) -> tuple[date, str] | None:
    # said in ways find_date does not know: «domani l'altro», «tra una settimana», «il primo novembre», «il 21 di
    # novembre», «il 15 del mese prossimo», «martedì della settimana prossima»
    t = re.sub(r"\b(?:dopo domani|domani l['’ ] ?altro)\b", "dopodomani", t)
    t = re.sub(r"\b(tra|fra) una? (?=giorno|settimana|mese)", r"\1 1 ", t)
    t = re.sub(rf"\b(?:primo|(\d{{1,2}})) (?:di )?(?=(?:{_MONTHS})\b)", lambda m: f"{m.group(1) or 1} ", t)
    m = re.search(r"\b(?:il |l['’ ] ?)(\d{1,2}|primo) (?:del mese prossimo|del prossimo mese)\b", t)
    if m:
        first = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
        try:
            return first.replace(day=1 if m.group(1) == "primo" else int(m.group(1))), m.group(0)
        except ValueError:
            return None
    m = re.search(rf"\b({_PLAIN_DAYS})\b", t)
    if m and re.search(r"\b(?:settimana prossima|prossima settimana)\b", t):
        return today + timedelta(7 - today.weekday() + _PLAIN_DAYS.split("|").index(m.group(1))), m.group(1)
    if re.search(r"\b(?:domattina)\b", t):
        return today + timedelta(1), "domattina"
    m = re.search(rf"\b(?:(?:{_PLAIN_DAYS})\s+|il\s+|l['’ ]\s*)(\d{{1,2}})\b"
                  rf"(?!\s*(?:[/.-]\s*\d|{_MONTHS}|ore|or[ae]|minut|giorn|settiman|mes|anni|volt|person|euro|%))", t)
    if m and 1 <= int(m.group(1)) <= 31:
        day, year, month = int(m.group(1)), today.year, today.month
        if day < today.day:
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        try:
            return date(year, month, day), m.group(0)
        except ValueError:
            return None
    if re.search(r"\b(?:stasera|stamattina|stamani|stanotte)\b", t) and not re.search(r"\b(?:domani|dopodomani)\b", t):
        return today, "oggi"
    return find_date(t, today)


def eve(day: date, text: str) -> date:
    # «il cenone di Capodanno», «la vigilia dell'Epifania» are on the day before it
    if re.search(r"\bvigilia\s+d(?:i|el|ella|ell['’])\s*(?!natale\b)\w", text, re.I):
        return day - timedelta(1)
    if (day.month, day.day) != (1, 1) or not re.search(r"\bcapodanno\b", text, re.I):
        return day
    clock = take_times(plain(text))[1]  # «a capodanno alle 22», «a mezzanotte»
    return day - timedelta(1) if clock and (clock[0] >= 19 or clock[0] == 0) or \
        re.search(r"\b(?:cenone|veglione|cen[ae]|ceniamo|sera|serata|notte)\b", text, re.I) else day


def _strip_day(text: str, said: str) -> str:
    # the sentence without the day: «martedì», «il 3 gennaio», «domani pomeriggio», «tra due settimane», «a Natale»
    patterns = [rf"\b(?:il|l['’]|lo|per il|entro il|dal)?\s*(?:\d{{1,2}}|primo)\s*(?:°\s*)?(?:di\s+)?(?:{_MONTHS})(?:\s+\d{{4}})?",
                rf"\b(?:il|l['’])\s*(?:\d{{1,2}}|primo) del (?:mese prossimo|prossimo mese)\b",
                rf"\b(?:dopo domani|domani l['’]\s*altro|{_RELATIVE})\b", rf"\b(?:(?:il|di|per|questo|questa|prossimo|prossima)\s+)?(?:{_WEEKDAYS})"
                rf"(?:\s+(?:prossim[oa]|che viene|della prossima settimana|della settimana prossima))?(?:\s+\d{{1,2}}\b(?!\s*:))?",
                r"\b(?:il|l['’])?\s*\d{1,2}\s*/\s*\d{1,2}(?:\s*/\s*\d{2,4})?\b",
                r"\b(?:tra|fra)\s+(?:\d+|un|una|due|tre|quattro|cinque|sei|sette|otto|nove|dieci)\s+"
                r"(?:giorni|giorno|settimane|settimana|mesi|mese)\b",
                r"\b(?:la\s+)?(?:prossima\s+settimana|settimana\s+prossima|questa\s+settimana)\b"]
    if said in HOLIDAYS:
        patterns.append(rf"\b(?:a|per|il giorno di|la sera di|la vigilia di|di|l['’])?\s*{said}\b")
    if re.fullmatch(r"(?:il|l) \d{1,2}", said):  # «il 12»: only that, not every number
        patterns.append(rf"\b(?:il|l['’])\s*{said.split()[-1]}\b")
    for p in patterns:
        text = re.sub(p, " ", text, flags=re.I)
    return text


def title_of(text: str) -> str:
    # what the appointment is, from what is left once the day, the time and the notice are taken out
    t = LEAD.sub("", re.sub(r"^\W*(?:invece(?: di| che)?|anziché|al posto di)\W+", "", text, flags=re.I), count=1)
    # «… perché lunedì era chiuso», «…, la macchina è pronta giovedì», «… invece di lunedì»: not its name
    t = re.sub(r"(?<=\w)[\s,]+(?:perch[eé]|siccome|visto che|dato che|poich[eé])\b.*$|"
               r"(?<=\w)\s*,\s+(?=[^,]*\b(?:è|sono|ha|hanno|era|non|torno|devo|posso|può)\b).*$", "", t, flags=re.I)
    t = re.sub(r"\s+(?:invece(?: di| che)?|e non|anziché|al posto di)\W*$", "", t, flags=re.I)
    t = IN_AGENDA.sub(" ", t)
    t = re.sub(r"\b(?:un|l['’])?\s*appuntament[oi]\s+(?=(?:con|col|coi|dal|dalla|dallo|dall['’]|da|per|dai|in)\b)", "Appuntamento ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,.;:!?-")
    for _ in range(2):  # «che venerdì ho la riunione»: «che», then «ho», then «la»
        t = HAVE.sub("", t, count=1).strip(" ,.;:!?-")
        t = ARTICLE.sub("", t, count=1).strip(" ,.;:!?-")
    t = re.sub(r"\s+(?:per favore|grazie|grazie mille|ok)$|^(?:per favore|ok)\s+", "", t, flags=re.I)
    t = re.sub(r"[,;]?\s*\b(?:segna|scrivi|annota|appunta|metti|aggiungi|fissa|salva|inserisci)(?:l[oa]|tel[oa]|mel[oa])\b"
               r"(?:\s+(?:in|nell['’]|nella|sul|sulla|nel)\s*(?:mia\s+|mio\s+)?(?:agenda|calendario))?\W*$", "", t, flags=re.I)
    t = re.sub(r"\s+(?:e|è|e'|di|a|al|alla|per|il|la|lo|che|da|in)$", "", t, flags=re.I).strip(" ,.;:!?-")
    t = re.sub(r"^(?:s[iì],? )?ci (?:vediamo|troviamo|incontriamo)\b", "Incontro", t, flags=re.I)  # «sì domani alle 5 ci vediamo»
    return (t[0].upper() + t[1:]) if t else ""


def _the_evening(begin: datetime) -> int:
    # «la sera prima»: at 20 of the day before, in minutes
    return int((begin - (datetime.combine(begin.date() - timedelta(1), datetime.min.time()) + timedelta(hours=20))).total_seconds() // 60)


def notice_said(text: str, begin: datetime) -> int | None:
    # «me lo ricordi il giorno prima?», said alone after the appointment: how many minutes before
    rest, remind = take_remind(re.sub(r"\banche\s", "", plain(text), flags=re.I))
    if remind is None or not re.search(r"\b(?:ricord|avvis|avvert)", text, re.I) or re.search(r"\w", re.sub(NAMELESS, "", rest)):
        return None
    return _the_evening(begin) if remind == -1 else remind


def parse_event(text: str, now: datetime | None = None) -> dict | None:
    # an appointment said in words: {"title", "start", "end", "all_day", "remind"}; None with no day and no time
    now = now or datetime.now()
    said, remind = take_remind(plain(text))
    t, start, end = take_times(said)
    found = find_day(t, now.date())
    part = DAY_PART.search(t)
    if not start and part and found:
        start = (PARTS[part.group(1).lower()], 0)  # «domani pomeriggio»: in the afternoon
    if not found and not start:
        return None
    if found and found[1] in _PLAIN_DAYS.split("|") and re.search(rf"\b(?:il|ogni|tutti i|tutte le)\s+{found[1]}\b",
                                                                  normalize(t)):
        return None  # «il dottore riceve il martedì», «ogni lunedì»: every week, not one day
    t = _strip_day(t, found[1] if found else "")
    t = DAY_PART.sub(" ", t)
    if start and 8 <= start[0] <= 10 and found and found[1] in ("capodanno", "san silvestro", "ultimo dell'anno") and not part:
        start, said = (start[0] + 12, start[1]), f"{said} sera"  # «ci vediamo a capodanno alle nove»: of the evening
    day = eve(found[0], said) if found else now.date()
    if start:
        begin = at(day, start, said, now)
        if begin <= now and not found:
            begin += timedelta(days=1)  # «alle 10 dal dentista» said in the afternoon: tomorrow
        elif begin <= now and day == now.date() and start[0] < 12 and not DAY_PART.search(said):
            begin += timedelta(hours=12)  # «oggi alle 9 calcetto» said in the afternoon: at 21
        finish = datetime.combine(begin.date(), datetime.min.time()).replace(hour=end[0], minute=end[1]) if end else begin + LENGTH
        if finish <= begin:
            finish = begin + LENGTH
    else:
        begin = datetime.combine(day, datetime.min.time())
        finish = begin + timedelta(days=1)
    remind = _the_evening(begin) if remind == -1 else remind
    title = title_of(t) or "Impegno"
    task = TASKS.search(text)
    if remind is None and task and (task.group(0) != task.group(1) or title.lower().startswith(task.group(1).lower())):
        remind = 0  # «devo pagare la bolletta», «chiamare Luca»: a thing to do, said at its time
    return {"title": title, "start": begin, "end": finish, "all_day": not start, "remind": remind}


def parse_range(text: str, now: datetime | None = None) -> tuple[datetime, datetime, str]:
    # the time a question about the agenda asks of: (from, to, how to say it). Nothing said: the next seven days
    now = now or datetime.now()
    today = now.date()
    t = plain(normalize(text))
    midnight = datetime.combine(today, datetime.min.time())
    if re.search(r"\b(?:prossima settimana|settimana prossima)\b", t):
        monday = midnight + timedelta(days=7 - today.weekday())
        return monday, monday + timedelta(days=7), "la prossima settimana"
    if re.search(r"\b(?:questa settimana|settimana)\b", t):
        return now, midnight + timedelta(days=7 - today.weekday()), "questa settimana"
    if re.search(r"\b(?:weekend|week end|fine settimana)\b", t):
        saturday = midnight + timedelta(days=max(0, 5 - today.weekday()))
        return max(now, saturday), midnight + timedelta(days=7 - today.weekday()), "nel fine settimana"
    if re.search(r"\b(?:prossimo mese|mese prossimo)\b", t):
        first = (midnight.replace(day=1) + timedelta(days=32)).replace(day=1)
        return first, (first + timedelta(days=32)).replace(day=1), "il mese prossimo"
    if re.search(r"\b(?:questo mese)\b|\b(?:mese)\b", t):
        return now, (midnight.replace(day=1) + timedelta(days=32)).replace(day=1), "questo mese"
    month = re.search(rf"\b(?:a|ad|di|in|per|nel mese di|del mese di|questo|questa)?\s*({_MONTHS})\b(?!\s+\d)", t)
    if month and not re.search(rf"\b\d{{1,2}}\s*(?:°\s*)?{month.group(1)}\b", t):  # «a febbraio», not «il 3 febbraio»
        n = MONTHS.index(month.group(1)) + 1
        first = midnight.replace(year=today.year + (n < today.month), month=n, day=1)
        return max(now, first), (first + timedelta(days=32)).replace(day=1), f"a {month.group(1)}"
    found = find_day(t, today)
    part = DAY_PART.search(t)
    name = part.group(1).lower() if part else ""
    name = {"mattinata": "mattina", "mattino": "mattina", "serata": "sera", **_TODAYS}.get(name, name)
    if name and not found:
        found = (today, "oggi")  # «ho impegni questo pomeriggio?»
    if not found:
        return now, midnight + timedelta(days=8), "nei prossimi giorni"
    start = datetime.combine(found[0], datetime.min.time())
    days = (found[0] - today).days
    if found[1] in _PLAIN_DAYS.split("|"):  # «sabato»: as the person said it
        label = WEEKDAYS[found[0].weekday()]
    else:
        label = {0: "oggi", 1: "domani", 2: "dopodomani"}.get(days) or _day_label(found[0], today)
    if name:
        hours = {"mattina": (0, 12), "pomeriggio": (12, 18), "sera": (17, 24), "notte": (21, 30)}[name]
        label = {("oggi", "sera"): "stasera", ("oggi", "mattina"): "stamattina", ("oggi", "notte"): "stanotte"}.get((label, name), f"{label} {name}")
        return max(now, start + timedelta(hours=hours[0])) if found[0] == today else start + timedelta(hours=hours[0]), \
            start + timedelta(hours=hours[1]), label
    return (max(now, start) if found[0] == today else start), start + timedelta(days=1), label


def _day_label(d: date, today: date) -> str:
    from mingo.core.answer import say_date

    return say_date(d, today)


def words_of(text: str) -> list[str]:
    # the words naming an appointment in «sposta il dentista a giovedì», «cancella la cena di sabato»
    t = normalize(plain(text))
    t = re.sub(TIME_RE.pattern, " ", t, flags=re.I)
    t = _strip_day(t, "")
    t = re.sub(rf"\b(?:com e|come sono|come siamo|come e)\s+mess[oaie]\b|\b(?:{_MONTHS})\b", " ", t)
    t = re.sub(r"\b(?:sposta\w*|spostare|rimand\w*|rinvi\w*|anticip\w*|posticip\w*|ritard\w*|slitt\w*|cancell\w*|annull\w*|togli\w*|"
               r"elimin\w*|rimuov\w*|leva\w*|disdici|disdire|cambia\w*|metti\w*|quando|che ora|a che ora|ho|c e|"
               r"dall agenda|dal calendario|in agenda|nel calendario|agenda|calendario|appuntament[oi]|impegn[oi]|"
               r"orario|ora|giorno|data|non|piu|vado|devo|andare|mio|mia|tutto|tutti|perche|siccome|tanto|subito|adesso|dai|avanti|indietro|"
               r"(?:fissat|programmat|previst|prenotat|segnat|organizzat|stabilit)[oaie])\b", " ", t)
    return [w for w in re.findall(r"[a-zàèéìòù0-9]{3,}", t)
            if w not in ("della", "dello", "delle", "degli", "dalla", "dallo", "alle", "allo", "agli", "nella", "sulla",
                         "per", "con", "col", "che", "del", "dal", "dei", "gli", "una", "uno", "sono", "favore", "grazie",
                         "mingo", "puoi", "potresti", "prossim", "prossimo", "prossima", "mattina", "mattino", "pomeriggio", "sera",
                         "dall", "nell", "sull", "all", "dell", "quello", "quella", "cosa", "fare", "libero", "libera",
                         "liberi", "qualcosa", "niente", "nulla", "programma", "mostra", "mostrami", "fammi", "vedere",
                         "dimmi", "leggi", "leggimi", "apri", "quali", "quanti", "quante", "miei", "mie", "hai", "abbiamo",
                         "dobbiamo", "settimana", "mese", "weekend", "fine", "oggi", "domani", "dopodomani", "stasera",
                         "aspetta", "giornata", "serata", "mattinata", "impegnato", "impegnata", "occupato", "occupata",
                         "tempo", "ancora", "dentro", "questo", "questa", "quel", "quella", "ricordi", "sai",
                         "gia", "cose", "tocca", "toccano", "elenca", "elencami", "programmi", "nei", "prossimi",
                         "giorni", "ore", "qualche", "altro", "altri", "tutte", "devi", "ricordarmi", "hanno", "aspettano", "aspetto", "succede", "c'e", "esserci", "sapere")]


def matching(events: list[dict], text: str, today: date) -> list[dict]:
    # the appointments a sentence names: those with the most of its words and, if it says them, of that day and hour
    # («la cena di sabato», «la riunione delle 10»). When none is just the one said, the nearest: see exactly()
    words, day, clock = words_of(text), _day_of(text, today), _clock_of(text)
    named = [(sum(_names(w, e["title"]) for w in words), e) for e in events]
    most = max((n for n, _ in named), default=0)
    if words and not most:  # «dottor Zamboin» heard for «Zamboni»: the one that sounds most like it, asked for (exactly)
        near = finder.nearest(" ".join(words), [e["title"] for e in events], limit=1)
        if near:
            return [e for e in events if e["title"] == near[0]]
    found = [e for n, e in named if n == most and (most or not words)]
    if day:
        same = [e for e in found if start_of(e).date() == day[0]]
        found = same or found if words else same
    return [e for e in found if _begins(e, clock)] or found


# what is left of «facciamo alle 19», «meglio giovedì», «stessa cosa giovedì»: nothing named, it is about what was said before
NAMELESS = re.compile(r"(?:\W*\b(?:no|non|(?:spost|anticip|posticip|rimand)al[oa]|\d+|però|s[iì]|ma|e|è|era|poi|anzi|allora|ok|va bene|scusa(?:mi)?|ecco|ah|guarda(?: che)?|più|(?:ho )?sbagliat[oa](?: (?:il )?(?:giorno|orario)| (?:l['’])?ora| (?:la )?data)?|volevo dire|intendevo|meglio|"
                      r"piuttosto|invece|(?:facci|sposti|metti|ripeti)am(?:o|ol[oa])|(?:ri)?f(?:ai|are|all[oa])|ripet(?:i|il[oa])|segnal[oa]|"
                      r"mettil[oa]|(?:(?:al)?l[oa] )?stess[oa](?: (?:cosa|ora|giorno))?|uguale|idem|anche|pure)\b)+\W*", re.I)


def said_again(event: dict) -> dict:
    # an appointment as parse_event gives it
    return {"title": event["title"], "start": start_of(event), "end": end_of(event), "all_day": bool(event.get("all_day")), "remind": None}


def exactly(event: dict, text: str, today: date) -> bool:
    # is it the appointment said, its day and its hour, and with nobody and nothing else named? «La cena con Franco» and «la
    # cena aziendale» are not «Cena da Marta»; «il notaio lo facciamo sabato» is «Notaio»
    day, n = _day_of(text, today), normalize(plain(text))
    for word in words_of(text):
        with_whom = rf"\b(?:con|col|per|(?:d[aei]|a)l?l?[aeio]?)['’ ]\s*(?:(?:il|lo|la|i|gli|le|un|una|mi[oa]|su[oa]|nostr[oa])\s+)*{re.escape(word)}\b"
        if _names(word, event["title"]) or word in ("visita", "incontro"):
            continue
        before = re.search(rf"(\w+) {re.escape(word)}\b", n)
        if re.search(with_whom, n) or APPOINTMENTS.fullmatch(word) or before and _names(before[1], event["title"]):
            return False
    return (not day or start_of(event).date() == day[0]) and _begins(event, _clock_of(text))


# how much an appointment is moved by: «di un'ora», «mezz'ora dopo», «di due giorni»
_LAPSE = re.compile(r"\b(di\s+)?(?:(\d+|una?|mezz)['’]?\s*(or[ae]|minut[oi]|giorn[oi]|settiman[ae])"
                    r"(\s+e\s+(?:mezz[oa]|un quarto|3 quarti|\d+(?:\s+minut[oi])?))?|(un|3) quart[oi] d['’]\s*ora)\b"
                    r"(?:\s+(prima|dopo|avanti|indietro|(?:più|in)\s+(?:tardi|avanti|là|presto|anticipo|più)))?", re.I)


def take_lapse(text: str) -> tuple[timedelta | None, str]:
    # «posticipa di un'ora la riunione delle 10» → (one hour, «posticipa la riunione delle 10»): the hour said is the one it
    # has now. Not «sposta la riunione di due ore a giovedì», nor «… e ricordamelo un'ora prima»
    t = re.sub(r"\bun paio d(?:i\s+|['’]\s*)", "2 ", plain(text), flags=re.I)
    t = re.sub(r"\b(or|minut)(?:ett|in)([aeio])\b", r"\1\2", t, flags=re.I)  # «di mezz'oretta», «di 5 minutini»
    for m in _LAPSE.finditer(t):
        before, way = t[:m.start()], (m[6] or "").lower()
        moves = m[1] and (re.search(r"\b(?:anticip|posticip|ritard|rimand|rinvi|slitt)\w*", t, re.I)
                          or re.search(r"\bspost\w*\s+(?:(?:in\s+)?(?:avanti|indietro)\s+)?$", before, re.I) or not re.search(r"\w", t[m.end():]))
        if not (moves or way) or re.search(r"\b(?:ricord|avvis|avvert)\w+\s+$", before, re.I):
            continue
        if m[5]:
            lapse = timedelta(minutes=15 if m[5] == "un" else 45)
        else:
            n = 0.5 if m[2].lower() == "mezz" else int(m[2]) if m[2].isdigit() else 1
            unit = next(u for u in ("ore", "minut", "giorn", "settiman") if m[3].lower().startswith(u[:2]))
            one = {"ore": timedelta(hours=1), "minut": timedelta(minutes=1), "giorn": timedelta(days=1), "settiman": timedelta(weeks=1)}[unit]
            more = re.sub(r"\s+e\s+|\s+minut\w", "", m[4] or "").lower()
            lapse = n * one + (one / 2 if more.startswith("mezz") else timedelta(minutes=_minutes(more) if more else 0))
        back = re.search(r"\banticip", t, re.I) or re.search(r"prima|presto|anticipo", way) or re.search(r"\bindietro\b", t, re.I)
        return -lapse if back else lapse, before + t[m.end():]
    return None, text


def _day_of(text: str, today: date) -> tuple[date, str] | None:
    return find_day(re.sub(TIME_RE.pattern, " ", plain(text), flags=re.I), today)


def _clock_of(text: str) -> tuple[int, int] | None:
    return take_times(re.sub(r"\bdell(e\s+(?=\d)|['’]\s*(?=una\b))", r"all\1", plain(text), flags=re.I))[1]  # «la riunione delle 10»


def _begins(event: dict, clock: tuple[int, int] | None) -> bool:
    # «la riunione delle 3» is the one at 15 too
    start = start_of(event)
    return not clock or (start.hour, start.minute) in (clock, (clock[0] + 12, clock[1]))


def _names(word: str, title: str) -> bool:
    # «riunioni» names «Riunione», «dentista» «Dentista dal dottor Bianchi»: the start of one of the title's words
    stem = word[:-1] if len(word) > 4 else word
    return any(w.startswith(stem) for w in re.findall(r"[a-zàèéìòù0-9]+", normalize(title)))


def start_of(event: dict) -> datetime:
    return datetime.fromisoformat(event["start"])


def end_of(event: dict) -> datetime:
    return datetime.fromisoformat(event["end"]) if event.get("end") else start_of(event) + LENGTH


def notice_at(event: dict) -> datetime:
    # when the PC gives the notice of an appointment
    start = start_of(event) + (timedelta(hours=ALL_DAY_AT) if event.get("all_day") else timedelta(0))
    remind = event.get("remind")
    return start - timedelta(minutes=(0 if event.get("all_day") else REMIND) if remind is None else remind)


def outgoing(event: dict) -> dict:
    # what the phone's calendar gets: the notice Mingo said («un'ora prima») also when the person said none, so the
    # phone rings when the PC does and not at its own default (Outlook's 15 minutes). A whole day: the PC's 9:00
    if event.get("remind") is None and not event.get("all_day"):
        return event | {"remind": REMIND}
    return event


def stored(event: dict) -> dict:
    # an appointment as agenda.json and the buttons keep it: times as text, local, to the minute
    out = dict(event)
    for key in ("start", "end"):
        if isinstance(out.get(key), datetime):
            out[key] = out[key].strftime("%Y-%m-%dT%H:%M")
    return out


def _there(cal, event_id: str) -> dict | None:
    # None: deleted from the calendar meanwhile, or of another account
    try:
        return cal.get(event_id)
    except Exception as exc:
        if re.search(r"\b(?:404|410)\b", str(exc)):
            return None
        raise


def _said(event: dict) -> list:
    return [event.get(k) for k in ("title", "start", "end", "all_day", "remind")]


class Agenda:
    """The appointments on this PC (agenda.json) or, with a calendar connected (`remote`: GoogleCalendar or
    OutlookCalendar, see mingo/cloud), in that calendar: then the PC keeps only those not sent yet (no internet when
    they were said), which it sends at the next sync. The notices of both come from here."""

    def __init__(self, path: Path | None = None, remote=None):
        self._lock = threading.Lock()
        self.events: list[dict] = []
        self.notified: list[str] = []
        self.file = Kept(path or data_dir() / "agenda.json", self._take, lambda: {"events": self.events, "notified": self.notified})
        self.remote = remote  # a callable giving the connected calendar, or None
        self.upcoming: list[dict] = []  # the connected calendar's next two days, read at the last sync
        self.synced = 0.0

    def _take(self, data: dict) -> None:
        self.events[:0], self.notified[:0] = data.get("events", []), data.get("notified", [])

    def calendar(self):
        return self.remote() if callable(self.remote) else self.remote

    # ---- what the person asks -----------------------------------------------------------------

    def add(self, title: str, start: datetime, end: datetime, all_day: bool = False, remind: int | None = None) -> tuple[dict, str]:
        """(the appointment, where it went: "pc", "remote" or "pending" when the calendar could not be reached)."""
        event = stored({"id": "pc-" + uuid.uuid4().hex[:8], "title": title[:120], "start": start, "end": end,
                        "all_day": all_day, "remind": remind, "created": time.time()})
        cal = self.calendar()
        late = notice_at(event) <= datetime.now()  # said when its notice time had passed: no late notice, ever
        if cal:
            try:
                event = event | {"id": cal.add(outgoing(event)), "source": cal.name}
                with self._lock:
                    self.upcoming.append(event)
                    if late:
                        self.notified.append(f"{event['id']}@{event['start']}")
                        self._save()
                return event, "remote"
            except Exception:
                event["pending"] = True
        with self._lock:
            self.events.append(event)
            if late:
                self.notified.append(f"{event['id']}@{event['start']}")
            self._save()
        return event, "pending" if cal else "pc"

    def between(self, start: datetime, end: datetime) -> tuple[list[dict], bool]:
        """The appointments from start to end, in time order, and False if the connected calendar could not be
        read (then only those on the PC)."""
        cal, ok, found = self.calendar(), True, []
        if cal:
            try:
                found = cal.list(start, end)
            except Exception:
                ok = False
        with self._lock:
            found += [e for e in self.events if end_of(e) > start and start_of(e) < end]
        return sorted(found, key=start_of), ok

    def change(self, event: dict, **values) -> dict:
        new = stored(event | values)
        if event["id"].startswith("pc-"):
            with self._lock:
                self.events = [new if e["id"] == event["id"] else e for e in self.events]
                self._save()
        else:
            self.calendar().update(event["id"], outgoing(new))
            self.upcoming = [new if e["id"] == event["id"] else e for e in self.upcoming]
        return new

    def delete(self, event_id: str) -> bool:
        if event_id.startswith("pc-"):
            with self._lock:
                before = len(self.events)
                self.events = [e for e in self.events if e["id"] != event_id]
                self._save()
                return len(self.events) < before
        cal = self.calendar()
        if not cal:
            return False
        cal.delete(event_id)
        self.upcoming = [e for e in self.upcoming if e["id"] != event_id]
        return True

    def find(self, event_id: str) -> dict | None:
        with self._lock:
            known = [e for e in self.events + self.upcoming if e["id"] == event_id]
        if known:
            return known[0]
        cal = self.calendar()
        return _there(cal, event_id) if cal and not event_id.startswith("pc-") else None

    # ---- in the background --------------------------------------------------------------------

    def sync(self, now: float | None = None, force: bool = False) -> None:
        """With a calendar connected: sends what the PC still keeps (said without internet, or before connecting),
        then reads the next two days for the notices. Every SYNC_EVERY seconds, or at once with something to send."""
        cal = self.calendar()
        now = now or time.time()
        if not cal or not (force or self.events or now - self.synced >= SYNC_EVERY):
            return
        with self._lock:
            waiting = list(self.events)
        sent = []
        for event in waiting:
            try:
                new_id = self._send(cal, event)
            except Exception:
                break  # no internet: the next sync
            sent.append(event["id"])
            if f"{event['id']}@{event['start']}" in self.notified:
                self.notified.append(f"{new_id}@{event['start']}")
        if sent:
            with self._lock:
                self.events = [e for e in self.events if e["id"] not in sent]
                self._save()
        start = datetime.fromtimestamp(now) - timedelta(hours=1)
        try:
            self.upcoming = cal.list(start, start + timedelta(days=2))
            self.synced = now
        except Exception:
            pass

    @staticmethod
    def _send(cal, event: dict) -> str:
        """Its id in the calendar. One that came from there (take_out) is there still, unless it was deleted or this is
        another account: never twice."""
        name, old_id, was = event.get("from") or ("", "", None)
        if name != cal.name or not _there(cal, old_id):
            return cal.add(outgoing(event))
        if was != _said(event):
            cal.update(old_id, outgoing(event))
        return old_id

    def take_out(self, days: int = 180) -> int:
        """Before disconnecting the calendar: its next appointments come back on the PC, so the agenda is not empty."""
        cal = self.calendar()
        if not cal:
            return 0
        try:
            coming = cal.list(datetime.now(), datetime.now() + timedelta(days=days))
        except Exception:
            return 0
        back = []
        for e in coming:
            back.append({k: v for k, v in stored(e).items() if k not in ("source", "pending")}
                        | {"id": "pc-" + uuid.uuid4().hex[:8], "from": [cal.name, e["id"], _said(e)]})
            if f"{e['id']}@{back[-1]['start']}" in self.notified:  # its notice already given: not again
                self.notified.append(f"{back[-1]['id']}@{back[-1]['start']}")
        with self._lock:
            self.events += back
            self._save()
        self.upcoming = []
        return len(back)

    def notices(self, now: datetime | None = None) -> list[dict]:
        """The appointments whose notice is due now and was not given yet (each once, also across restarts). Not one
        whose notice time had passed when it was said, nor one already begun."""
        now = now or datetime.now()
        with self._lock:
            events = self.events + [e for e in self.upcoming if e["id"] not in {x["id"] for x in self.events}]
            due = []
            for e in events:
                key = f"{e['id']}@{e['start']}"
                at, begins = notice_at(e), start_of(e) + (timedelta(days=1) if e.get("all_day") else timedelta(0))
                if key in self.notified or not at <= now < begins:
                    continue
                if e.get("created") and datetime.fromtimestamp(e["created"]) >= at:
                    continue
                due.append(e)
                self.notified.append(key)
            if due:
                self.notified = self.notified[-300:]
                self._save()
            self.file.again()
        return due

    def _save(self) -> None:
        self.file.save()
