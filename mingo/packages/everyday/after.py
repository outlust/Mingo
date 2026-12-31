"""What the person says right after Mingo wrote down an appointment, a reminder or a timer, when the rules (goes_on) do not read it:
«ah no, mercoledì lavoro: giovedì», «si è ammalata, salta tutto», «quanto manca?». The big AI gives a number and the words that say
when; the day and the hour are worked out here, never by the AI."""
import json
import re
from datetime import datetime, timedelta

from mingo.core.memory import normalize

from . import agenda

WANTS = {"1": "when", "2": "gone", "3": "more", "4": "tell", "5": "notice", "6": "name", "7": "daily"}
START = '{"scelta": '
# Always the same, letter by letter: the AI keeps it read on the disk (INSTRUCTIONS). The person's words are after it
SYSTEM = (
    "Sei la parte di Mingo che tiene l'agenda, i promemoria e i timer di una persona. Mingo ha appena segnato una cosa e la persona "
    "dice un'altra frase. Scegli il numero di quello che vuole:\n"
    "1 = cambiare il giorno o l'ora di quella cosa: ha sbagliato, non può, gliel'hanno spostata, meglio prima o dopo\n"
    "2 = toglierla: non ci va più, non serve, è annullata, è già fatta\n"
    "3 = segnare anche un'altra cosa, o la stessa anche un'altra volta\n"
    "4 = risentire che cosa è segnato: che cosa, che giorno, a che ora, quanto manca\n"
    "5 = essere avvisata un certo tempo prima\n"
    "6 = cambiare il nome o aggiungerci qualcosa: dove, con chi, che cosa portare\n"
    "7 = farla ripetere ogni giorno\n"
    "0 = niente di questo: conferma, ringrazia, commenta, chiacchiera, o chiede una cosa che non c'entra\n"
    "In «giorno» e «ora» copia le parole che dicono il momento nuovo, non quello vecchio o sbagliato; lascia vuoto quello che non "
    "dice. In «nome» scrivi il nome della cosa nuova (3) o il nome nuovo tutto intero (6).\n"
    "Esempi, dopo l'appuntamento «Cena», martedì 5 maggio alle 20:00:\n"
    '«macché, martedì sono fuori! Venerdì» → {"scelta": 1, "giorno": "venerdì", "ora": "", "nome": ""}\n'
    '«alle otto è presto, facciamo mezz\'ora dopo» → {"scelta": 1, "giorno": "", "ora": "mezz\'ora dopo", "nome": ""}\n'
    '«si è ammalato il cuoco, salta tutto» → {"scelta": 2, "giorno": "", "ora": "", "nome": ""}\n'
    '«e mercoledì alle nove il gommista» → {"scelta": 3, "giorno": "mercoledì", "ora": "alle nove", "nome": "Gommista"}\n'
    '«la rifacciamo sabato» → {"scelta": 3, "giorno": "sabato", "ora": "", "nome": ""}\n'
    '«per quando l\'hai messa?» → {"scelta": 4, "giorno": "", "ora": "", "nome": ""}\n'
    '«fammi un fischio un\'ora prima» → {"scelta": 5, "giorno": "", "ora": "un\'ora prima", "nome": ""}\n'
    '«ci sono anche i cugini» → {"scelta": 6, "giorno": "", "ora": "", "nome": "Cena con i cugini"}\n'
    '«martedì, giusto»; «che fame!»; «cosa cucino?» → {"scelta": 0, "giorno": "", "ora": "", "nome": ""} /no_think'
)

_DAYS = r"(luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato|domenica)"
_AFTER, _BEFORE = r"(?:dopo|seguente|successiv[oa]|appresso)", r"(?:prima|precedente)"


def wants(llm, done: str, said: str) -> tuple[str, float, dict] | None:
    """(what is wanted, how sure the AI is, {"giorno", "ora", "nome"}), None when it is none of these."""
    user = f"Ha appena segnato: {done}.\nLa persona dice: «{said.strip()}»"
    odds = llm.next_token(SYSTEM, user, START)
    n = max(odds, key=odds.get, default="0")
    if n not in WANTS:
        return None
    words = {"giorno": "", "ora": "", "nome": ""}
    if WANTS[n] in ("when", "more", "name"):  # asked only what serves: each word is a wait
        begin = START + n + (', "giorno": "", "ora": "", "nome": "' if WANTS[n] == "name" else ', "giorno": "')
        rest = llm.chat(SYSTEM, user, max_tokens=60, temperature=0, start=begin, stop=["}"] + ['"nome"'] * (WANTS[n] == "when"))
        try:
            words |= {k: str(v).strip() for k, v in json.loads(begin + rest.strip(" ,") + "}").items() if k in words}
        except ValueError:
            return None
    # the AI also says what it worked out («il cinque» → «venerdì»), and wrong: only words the person said count, or the sentence
    there = normalize(said)
    day, hour = (all(w in there for w in re.findall(r"\w{3,}", normalize(words[k]))) for k in ("giorno", "ora"))
    words["giorno"] = _day_told(said) or (words["giorno"] if day else "")
    words["ora"] = words["ora"] if hour else said
    return WANTS[n], odds[n], words


def _day_told(said: str) -> str:
    """The day that is only one way in the sentence, whatever the AI wrote: «ci vado il giorno prima», «mi sa che era il cinque»."""
    m = re.search(rf"\b(?:(?:giorno|settimana|{_DAYS}) (?:{_AFTER}|{_BEFORE}|prossima)|indomani)\b", said, re.I) or \
        re.search(rf"\bil \d{{1,2}}\b(?: (?:{agenda._MONTHS})\b)?", agenda.plain(said), re.I)
    return m[0] if m else ""


def new_time(start: datetime, day: str, hour: str, now: datetime) -> datetime | None:
    """The day and the hour said, counted from what was written down: «il giorno prima», «il lunedì dopo», «mezz'ora più tardi». None
    when they say nothing. An hour that may be two («alle sette e mezza») is the one nearer to the old one."""
    said = agenda.plain(f"{day} {hour}")
    base, found = start, False
    for pattern, days in ((rf"\bgiorno {_AFTER}\b|\bindomani\b", 1), (rf"\bgiorno {_BEFORE}\b", -1),
                          (rf"\bsettimana (?:{_AFTER}|prossima)\b", 7), (rf"\bsettimana {_BEFORE}\b", -7)):
        said, n = re.subn(pattern, " ", said, flags=re.I)
        if n:
            base, found = base + timedelta(days), True
    m = re.search(rf"\b{_DAYS} (?:({_AFTER})|{_BEFORE})\b", said, re.I)
    if m:
        ahead = (_weekday(m[1]) - base.weekday()) % 7
        base, found = base + timedelta((ahead or 7) if m[2] else (ahead or 7) - 7), True
        said = said[:m.start()] + said[m.end():]
    lapse, rest = agenda.take_lapse(re.sub(r"\b(?:altr[ie]|ancora)\s+(?=\d|un|mezz)", "di ", said, flags=re.I))
    if lapse:
        return base + lapse
    rest, clock, _end = agenda.take_times(re.sub(r"(?<!\w)(?:verso )?(le \d|l['’] ?una\b)", r"al\1", said, flags=re.I))
    there = None if found else agenda.find_day(rest, now.date())
    if there:
        base, found = datetime.combine(there[0], base.time()), True
    if clock:
        first = agenda.at(base.date(), clock, said, now)
        other = first - timedelta(hours=12) if first.hour >= 12 else first + timedelta(hours=12)
        near = not re.search(r"\b(?:di|del|della|sta)?(?:mattina|pomeriggio|sera|notte)\b|\b1[2-9]\b|\b2[0-4]\b", said, re.I) and \
            abs(other.hour - start.hour) < abs(first.hour - start.hour)
        return other if near and other.date() == first.date() else first
    return base if found else None


def _weekday(name: str) -> int:
    return ["lu", "ma", "me", "gi", "ve", "sa", "do"].index(name[:2].lower())
