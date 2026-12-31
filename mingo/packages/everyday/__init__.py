"""Quotidiano: ora, date, meteo, promemoria, agenda, calcoli, file nuovi e il web. Leggi README.md."""
import re
import threading
import time
import uuid
from collections import deque
from datetime import date, datetime, timedelta
from urllib.parse import quote_plus

from mingo.cloud.google import CALENDAR_SCOPES, GoogleAccount, GoogleCalendar, NotConnected
from mingo.cloud.microsoft import MicrosoftAccount, OutlookCalendar
from mingo.core.answer import WEEKDAYS, btn, reply, say_date, url_block
from mingo.core.config import user_folders
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.engines.engine import EngineUnavailable
from mingo.tools import browser, finder, security
from mingo.understanding import asking, context

from . import after, agenda, compose, everyday, web

NAME = "everyday"
TITLE = "Quotidiano"
EXAMPLES = ["che ore sono", "che tempo fa domani a Milano", "ricordami tra 10 minuti di togliere la pasta",
            "segna dal dentista martedì alle 10", "che impegni ho domani?", "quanto fa il 20% di 350",
            "crea un file sul desktop chiamato spesa e dentro scrivi latte e pane"]
# the city is a text, not a yes/no: it stays in Settings.city
SETTINGS = {"always_listen": "Ascolta sempre (anche chi è con te): se prendi un appuntamento, hai una cosa da ricordare o un "
                             "problema con il PC, ti chiede se pensarci lui. Le parole non si salvano e non escono dal PC",
            "chime_in": "Risponde anche alle domande che fai ad alta voce quando sei da solo («ma quanto è alto il Monte Bianco?»). "
                        "Serve «Ascolta sempre», e di averlo chiamato almeno una volta con «Hey Mingo»: così conosce la tua voce. "
                        "Quella domanda, e solo quella, va su internet per cercare la risposta"}
JOBS = {"agenda": {"every": 60, "heavy": False}}  # the agenda's notices, and its calendar read again
USES = []
# what the AI reads of these actions (mingo/understanding/catalog.py): without them it could not pick them
SKILLS = [{"id": "set_city", "does": "cambiare la città del meteo, quando la persona dice dove abita o quale città usare per le previsioni d'ora in poi; in arg la città", "arg": "city"},
          {"id": "reminders_cancel", "does": "cancellare o togliere un promemoria, una sveglia o un timer già messo; in arg tutta la richiesta", "arg": "text"},
          {"id": "read_page", "does": "riassumere una pagina internet di cui la richiesta dà il link; in arg il link",
           "arg": "url"},
          {"id": "agenda_add", "does": "segnare un appuntamento o un impegno in agenda o nel calendario, con il giorno e "
                                       "l'ora; in arg tutta la richiesta", "arg": "text"},
          {"id": "agenda_list", "does": "dire che impegni o appuntamenti ho in agenda (oggi, domani, in un giorno, se "
                                        "sono libero) o quando ho un appuntamento; in arg tutta la richiesta", "arg": "text"},
          {"id": "agenda_move", "does": "spostare un appuntamento dell'agenda a un altro giorno o a un'altra ora; in arg "
                                        "tutta la richiesta", "arg": "text"},
          {"id": "agenda_cancel", "does": "cancellare o togliere un appuntamento dall'agenda; in arg tutta la richiesta",
           "arg": "text"},
          {"id": "calendar_connect", "does": "collegare il calendario di Google o di Outlook, per vedere gli appuntamenti "
                                             "anche sul telefono; in arg google o outlook", "arg": "which"}]


def __getattr__(name: str):
    """INSTRUCTIONS (docs/pacchetti.md), only for who starts the AI: overheard.py takes 0.1 s to load."""
    if name != "INSTRUCTIONS":
        raise AttributeError(name)
    from . import aloud, overheard

    return overheard.JUDGE, overheard.LISTENS, aloud.JUDGE, after.SYSTEM


def temperature(core, city: str) -> int | None:
    """The temperature now in a city, in °C; None when the forecast cannot be read (no internet, unknown city)."""
    try:
        return round(state(core)["weather"].forecast(city)["current"]["temperature_2m"])
    except (everyday.WeatherError, KeyError, TypeError, ValueError):
        return None


def calendar_status(core) -> dict:
    """The agenda's calendar for the settings page: which ones can be connected, which one is, the sign-in going on."""
    s = state(core)
    google, outlook = s["google"], s["outlook"]
    connected = "google" if google.connected else "outlook" if outlook.connected else None
    return {"google": google.configured, "outlook": outlook.configured, "connected": connected,
            "connecting": google.flow["active"] or outlook.flow["active"],
            "error": google.flow["error"] or outlook.flow["error"], "waiting": len(s["agenda"].events) if connected else 0}


def web_answer(core, question: str, sure: bool = False, as_said: bool = False) -> dict | None:
    """The answer to a question from the internet: a search, the sentences of the results that fit it, a short answer
    of the AI on them and the pages it comes from. None when the search found nothing; a network error is raised.
    `sure`: None also when the AI is not there, or says that the pages do not say it. `as_said`: the person asked to search
    just that, no name or number is taken away."""
    asked = question if as_said else web.outgoing(question)
    results = [r for r in browser.search(asked) if security.check_url(r["url"])["level"] != "pericolo"]
    picked = web.best(question, results)
    if not picked:
        return None
    today = date.today()
    read = web.prompt(question, picked, results)
    try:
        text = core.llm.chat(web.SYSTEM.format(today=f"{say_date(today, today)} {today.year}"), read, max_tokens=90, temperature=0.1)
    except EngineUnavailable:
        text = ""
    if sure and (not text or not web.trusted(text, read) or web.UNSURE.search(text)):
        return None
    if not text or not web.trusted(text, read):  # no AI yet, or a number the pages do not say: the pages' own words
        text = "Ecco cosa dice internet:\n\n" + "\n".join(f"- {sentence} ({web.host(results[rank]['url'])})"
                                                          for rank, sentence in picked[:3])
    engine = browser.engine_for(core.settings.search_engine)
    pages = list(dict.fromkeys(rank for rank, _ in picked))[:3]
    return reply(text, {"type": "list", "title": "Da internet", "items": [
        {"title": results[rank]["title"], "subtitle": web.host(results[rank]["url"]),
         "buttons": [btn("Apri", "open_url", {"url": results[rank]["url"]})]} for rank in pages]},
                 {"type": "buttons", "buttons": [btn(f"Cerca su {browser.ENGINES[engine][0]}", "open_url",
                                                     {"url": browser.search_url(asked, engine)})]})


def listening(core) -> str:
    """Is the microphone open on what is said in the room? "on", "lost" when it does not answer, "" when it is closed
    («Ascolta sempre» is off, or someone else needs the microphone now)."""
    room = core.state.get(NAME, {}).get("room")
    return "" if not room or _mic_taken(core) else "lost" if room.ear.lost else "on"


def expect(core, seconds: float) -> bool:
    """Mingo has just asked something: the next phrase of the room, within these seconds after its voice, is the answer.
    False when the ear cannot hear it."""
    room = state(core)["room"]
    if not room or room.ear.lost or not core.sign_shown():
        return False
    room.ear.expect(seconds, core.speaker.just_said())
    return True


# what is done to an appointment, whatever its name: «cancella la piscina», «sposta il nuoto a giovedì»
_TOUCHES = re.compile(r"\W*(?:(?:no|ok|anzi|allora|poi|scusa|mingo|senti|per favore)\W+)*"
                      r"(?:(?P<gone>cancell|annull|elimin|togli|leva|disdi|rimuov)|spost|anticip|posticip|rimand|rinvi)\w*\b")


_NO_MORE = re.compile(r"\W*(?:(?:no|guarda|scusa)\W+)*non (?:e|è) più\b.*\bma\b.*", re.I)
# «l'hanno annullata», «è saltato»: the appointment just written down
_CALLED_OFF = re.compile(r"\W*(?:(?:no|guarda|purtroppo|alla fine|mi|me|poi)\W+)*(?:l['’]?\s*hanno|(?:è|e')(?:\s+stat[oa])?|si è)\s+"
                         r"(?:annullat|cancellat|disdett|saltat|tolt)[oa]\W*|\W*non (?:si fa|c['’]è|ci vado) più\W*", re.I)
_IS_OFF = re.compile(r"^\W*(.+?)\s+(?:è|e')\s+(?:stat[oa]\s+)?(?:annullat|cancellat|disdett|saltat)[oa]\W*$", re.I)  # «la piscina è saltata»
_TELL_ME = re.compile(r"\b(?:ricordamel[oa]|fammel[oa] sapere|dimmel[oa]|avvisami|avvertimi)\b", re.I)
# «no, erano 25 minuti», «ho sbagliato, 25 minuti»: the timer just set
_HOW_LONG = re.compile(r"^\W*(?:(?:no|anzi|scusa|(?:mi sono |ho )?sbagliat[oa]|volevo dire|sono|erano|era|di|facciamo|fai|metti(?:l[oi])?|meglio)\W+)*"
                       r"((?:\d+|un['’]?|una|mezz['’]?)\s*(?:minut[oi]|or[ae]|second[oi]))\W*$", re.I)
_TAGGED = re.compile(r"[,\s]+(?:giusto|vero|no|eh|o sbaglio|mi pare|dico bene)\s*\?\W*$", re.I)  # «lunedì, giusto?»: asked, not said
# «lo stesso giorno alle 20 cena con Anna», «che tempo fa quella sera?»: the day of the appointment just written down
_THAT_DAY = re.compile(r"\b(?:(?:(?:lo|la|il)\s+)?stess[oa]|quel(?:la)?)\s+(?:giorno|(sera|mattina))\b(?:\s+l[iìaà]\b)?", re.I)


def goes_on(core, text: str, read: Intent | None) -> Intent | None:
    """What says only when («facciamo alle 19», «un'ora dopo», «anche giovedì») is about the appointment or the reminder just written
    down, and «cancella la piscina» about the one in the agenda. The AI took them for talk, and said it had done them. read: as the
    rules read it alone."""
    kind, item = _just_done(core) or ("", None)
    last = item if kind == "agenda" else None
    if last and agenda.notice_said(text, agenda.start_of(last)):  # «me lo ricordi il giorno prima?»
        return Intent("agenda_add", {"text": text})
    # «spostala a martedì», «è spostata a giovedì», «non è più martedì ma mercoledì»
    if last and read and read.name in ("agenda_move", "agenda_cancel") and not agenda.words_of(text) or last and _NO_MORE.fullmatch(text):
        return Intent(read.name if read else "agenda_move", {"text": text})
    if kind and (_HOW_MUCH.fullmatch(text) or _TAGGED.search(text) and _only_when(_TAGGED.sub("", text))):
        return Intent("just_said", {"want": "tell"})
    if last and _CALLED_OFF.fullmatch(text):
        return Intent("agenda_cancel", {"text": "cancellalo"})
    if kind and _only_when(text) and re.match(r"\W*e\s+.*\?\s*$", text, re.I):  # «e martedì?»: what is there
        return Intent("agenda_list", {"text": text})
    if last and _only_when(text) and not re.search(r"\b(?:è|sono)\b.*\?\s*$", text):  # not «domani è domenica?»
        return Intent("agenda_add", {"text": text})
    if last and _THAT_DAY.search(text):
        from mingo.understanding import router
        day = agenda.start_of(last)
        return router.route(_THAT_DAY.sub(lambda m: f"il {day.day} {agenda.MONTHS[day.month - 1]} {m[1] or ''}".strip(), text))
    if read and read.name not in ("agenda_add", "reminder"):
        return None
    if kind == "reminder":
        text = _BARE.sub(r"\1 minuti", agenda.plain(_HOW_LONG.sub(r"tra \1", _TELL_ME.sub("", text))))
        p = everyday.parse_reminder(text)  # «anzi tra mezz'ora»
        if _only_when(text) or p and (not p[1] or agenda.NAMELESS.fullmatch(p[1])):
            return Intent("reminder", {"text": text, "after": item["id"]})
    text = _IS_OFF.sub(r"cancella \1", text)
    touches, (lapse, rest) = not read and _TOUCHES.match(normalize(asking.as_order(text))), agenda.take_lapse(text)
    if last and lapse and not agenda.words_of(rest):  # «me l'hanno anticipata di mezz'ora»
        return Intent("agenda_move", {"text": text})
    if not touches or not agenda.words_of(rest):
        return None
    now = datetime.now()
    found = agenda.matching(_agenda(core).between(now, now + timedelta(days=180))[0], rest, now.date())
    # each word is of its name: not «cancella la foto della piscina»
    if not found or not agenda.exactly(found[0], rest, now.date()) or not all(agenda._names(w, found[0]["title"]) for w in agenda.words_of(rest)):
        return None
    return Intent("agenda_cancel" if touches["gone"] else "agenda_move", {"text": text})


# what the rules read in a sentence about the thing just written down, and is not it: «ci ha già pensato lui, lascia perdere»
_LOOSE = (None, "chat", "dont_act", "recall", "remember_fact")


SURE = 0.8  # the AI's word is enough to take something away; less, and Mingo asks


def follows(core, text: str, read: Intent | None) -> Intent | None:
    """The same, when the rules do not know («ah no, mercoledì lavoro», «si è ammalata, salta tutto», «quanto manca?»): the big AI
    reads it (after.wants). None when it is about something else."""
    done, llm, name = _just_done(core), core.llm_if_ready(), read and read.name
    if not done or not llm or not llm.status().get("chooses"):
        return None
    (kind, item), now, named = done, datetime.now(), None
    if kind == "agenda":  # «quello della banca cancellalo», with the patronato written down after it
        near = _agenda(core).between(now, now + timedelta(days=180))[0] if agenda.words_of(text) else []
        named = next((e for e in agenda.matching(near, text, now.date()) if any(agenda._names(w, e["title"]) for w in agenda.words_of(text))), None)
        item = named or item
    if name in ("agenda_move", "agenda_cancel"):  # «rimandiamolo alla settimana dopo», not «sposta il dentista a giovedì»
        if named:
            return None
    elif name not in _LOOSE and not (name in ("date", "time") and re.search(r"\b(?:hai|ho|avevo)\b", text, re.I)):  # «che giorno hai capito?»
        return None
    got = after.wants(llm, _told_of(kind, item), text)
    from mingo.understanding import router
    asked = got and got[0] != "tell" and (router.to_know(text) or _TAGGED.search(text))  # «alle undici ho finito, no?»
    if not got or asked and got[0] not in ("when", "gone"):  # «che cosa le porto?» changes nothing
        return None
    return Intent("just_said", {"want": got[0], "sure": 0 if asked else got[1], "day": got[2]["giorno"], "hour": got[2]["ora"], "name": got[2]["nome"],
                                "id": item["id"]})


def _told_of(kind: str, item: dict) -> str:
    if kind == "agenda":
        return f"appuntamento «{item['title']}», {_when(item)}"
    due = datetime.fromtimestamp(item["due"])
    return (f"promemoria «{item['text']}»" if item["text"] else "timer") + f", suona {_when({'start': due.isoformat()})}, {_left(due)}"


TOOLS = {"meteo": temperature, "goes_on": goes_on, "follows": follows, "calendar_status": calendar_status, "web_answer": web_answer, "listening": listening,
         "expect": expect, "can_calc": lambda core, text: bool(everyday.calculate(text)),
         # «aggiungi il latte alla lista della spesa» left an empty latte.txt on the desktop
         "can_create_file": lambda core, text: bool(re.search(
             r"\b(?:file|document\w*|fogli\w*|word|excel|appunt\w*|not[ae]|testo|lettera|pagina|elenco)\b|"
             r"\b(?:crea|fa|scriv|prepar|nuov)\w*\b.*\blist", text, re.I)),
         "can_convert": lambda core, text: bool(everyday.convert(text))}


def state(core) -> dict:
    """This package's things in core.state: the weather cache, the reminders, the agenda and the accounts of the
    calendars it can use, made the first time they serve."""
    if NAME not in core.state:
        core.state[NAME] = {"weather": everyday.Weather(),
                            "reminders": everyday.Reminders(lambda text, late: _on_reminder(core, text, late)),
                            "google": GoogleAccount(scopes=CALENDAR_SCOPES, token_name="google_calendar_token.bin",
                                                    service="Google Calendar"),
                            "outlook": MicrosoftAccount(), "agenda": agenda.Agenda(remote=lambda: _calendar(core)),
                            "room": None, "switch": threading.Lock()}
    return core.state[NAME]


def _calendar(core):
    """The calendar connected (Google's or Outlook's), or None: the agenda is then on this PC."""
    s = core.state[NAME]
    return GoogleCalendar(s["google"]) if s["google"].connected else OutlookCalendar(s["outlook"]) if s["outlook"].connected else None


def start(core) -> None:
    """When Mingo starts: the reminders begin to ring (also those due while Mingo was off) and, for who wants it, Mingo
    listens to the room. Again when «Ascolta sempre» is switched: the island says what changed."""
    s = state(core)
    said = _listen(core)
    if "started" not in s:
        s["started"] = True
        s["reminders"].start()
    elif said:
        core.island_say(said)


def stop(core) -> None:
    _shut(core)


# ---- rules (their order is in router.RULES) ----------------------------------

def rule_create_file(raw, n, said, original):
    # «crea un file sul desktop chiamato test e dentro scrivi …» (before the rest: the text may say anything)
    # the words to write are taken as said («scrivi dentro dentro la scatola…» is not a repeat)
    made = (original and original != said and compose.parse_create(original)) or compose.parse_create(said) \
        or compose.parse_create(raw)
    if made and (made["content"] or made["name"] != "Nota di Mingo"
                 or re.match(r"(?:mingo,?\s+)?(?:crea|creami|fammi|fai|prepara|preparami)\s+(?:un|una)\s+(?:nuov[oa]\s+)?"
                             r"(?:file|documento|nota|word|docx)\b", n)):
        return Intent("create_file", made)


# «ascolta sempre», «smetti di ascoltarmi», «mi stai ascoltando?»: the microphone open on the room. On and off only when
# the request says nothing else: «mia figlia ascolta sempre la radio» is talk, «ascolta la lezione» is for study. «quello che»
# may be cut there: heard takes «diciamo» away, a word that speaking adds
_ROOM = r"(?: (?:sempre|piu|tutto|adesso|ora|quello che(?: (?:dico|diciamo|si dice))?|(?:le (?:mie|nostre) )?conversazioni|in casa))*"
_EAR_ON = re.compile(
    rf"(?:(?:puoi |potresti |devi )?(?:mi |ci )?ascolt(?:a|ami|aci|are|armi|arci)|(?:voglio|vorrei) che (?:tu )?(?:mi |ci )?"
    rf"ascolt(?:i|assi))(?=.*\b(?:sempre|quello che|conversazioni)\b){_ROOM}"
    r"|(?:(?:ri)?attiva|(?:ri)?accendi|metti) (?:l')?ascolt[ao](?: sempre| continuo)?|(?:torna|ricomincia) ad ascoltar(?:e|mi|ci)"
    r"|(?:resta|rimani|stai|mettiti) (?:sempre )?in ascolto(?: sempre)?"
    r"|(?:tieni|lascia)(?=.*\bsempre\b)(?=.*\bmicrofono\b)(?: (?:sempre|il microfono|acceso|aperto)){3}")
_EAR_OFF = re.compile(
    rf"(?:puoi |potresti )?(?:smett\w+|basta)(?: di)? (?:ascoltar(?:e|mi|ci)|sentire(?= quello)){_ROOM}"
    rf"|non (?:devi )?(?:mi |ci )?ascoltar(?:e|mi|ci){_ROOM}|non voglio che (?:tu )?(?:mi |ci )?ascolti{_ROOM}"
    r"|non (?:restare|stare) (?:piu |sempre )?in ascolto|(?:spegni|disattiva|togli|chiudi|ferma) (?:l')?ascolt[ao](?: sempre| continuo)?")
_EAR_ASKED = re.compile(
    r"(?<!\bnon )(?<!\bche )\b(?:(?:(?:mi|ci) (?:stai )?|stai |ma )(?:sempre )?(?:ascolt|registr)(?:i|ando)|(?:sei|resti|stai) (?:sempre )?in "
    r"ascolto|mi senti sempre|hai il microfono (?:acceso|aperto))(?=\W*(?:$|sempre|adesso|ora|anche|quando|mentre|tutto|quello che|le (?:nostre|mie) "
    r"conv|di nascosto|di notte|o no|vero|mingo))"
    r"|^\W*(?:(?:ma|mingo|tu|quindi)\W+)*(?:ascolti|senti) (?:(?:sempre|tutto) )?(?:(?:quello|cio) che (?:dico|diciamo)|sempre\W*$|anche quando|"
    r"le (?:nostre|mie) conversazioni)")

# «cosa hai sentito?»: to see whether Mingo hears well. Not «hai sentito che ha vinto la Juve?» nor «cosa hai capito?»
_EAR_HEARD = re.compile(
    r"(?:(?:ma|e|allora|scusa|senti|mingo)\s+)*(?:(?:fammi (?:vedere|sapere|leggere)|dimmi|mi dici|mostrami|ripeti(?:mi)?|elenca(?:mi)?)\s+)?"
    r"(?:(?:(?:che )?cosa|cos'|che|quello che|(?:quali|che) (?:parole|frasi|cose))\s*hai "
    r"(?:sentito|ascoltato|(?:sentito|capito) (?:di|da) quello che (?:ho|abbiamo) detto)"
    r"(?: (?:finora|prima|adesso|ora|poco fa|fino ad? (?:ora|adesso)|negli ultimi (?:\w+ )?minuti))?"
    r"|(?:mi )?hai sentito(?: (?:(?:che )?cosa|quello che) (?:ho|abbiamo) detto)?)")


def rule_listen(raw, n, said, original):
    whole = re.sub(r"[«»\"?!.]", "", n).strip()
    for on, words in ((True, _EAR_ON), (False, _EAR_OFF)):
        if words.fullmatch(whole):
            return Intent("listen", {"on": on})
    as_said = normalize(original)  # as it came: «senti» and «diciamo» are taken away as words of speaking
    return Intent("listen") if _EAR_ASKED.search(as_said) else _what_it_heard(as_said)


# Apart from the rule: heard puts misheard words back into those of the rules, and these are words of every day
def _what_it_heard(as_said: str) -> Intent | None:
    return Intent("overheard") if _EAR_HEARD.fullmatch(re.sub(r"[«»\"?!.,]", "", as_said).strip()) else None


def rule_everyday(raw, n, said, original):
    """Time, dates, weather, timers, sums: questions from everyday life, not about the PC."""
    if re.match(r"(?:mingo,?\s+)?(trova|trovami|cerca|cercami|apri|aprimi|dove)\b", n):
        return None  # "trova la foto della pioggia" is a file search
    if re.search(r"\b(quali|che|quanti|ho (?:dei|qualche|altri)|ci sono(?: dei| altri)?) (promemoria|timer|sveglie)\b|\bi miei promemoria\b|"
                 r"\b(?:cosa|cose|quello)\b.*\bmi devi ricordare\b|\bcosa ti ho (?:detto|chiesto) di ricordarmi\b", n):
        return Intent("reminders_list")
    if re.search(r"\b(annulla|cancella|togli|ferma|elimina)\b.*\b(promemoria|timer|sveglia|sveglie)\b|"
                 r"\bnon (?:serve|occorre|importa|c'e bisogno)(?: piu)? che (?:tu )?mi (?:ricordi|avvisi|avverta|svegli)\b|"
                 r"\bnon (?:ricordarmi|avvisarmi|svegliarmi) piu\b", n):
        return Intent("reminders_cancel", {"text": raw})
    if (re.search(r"\b(ricorda|ricordami|ricordamelo|avvisami|avvertimi|svegliami|dimmi di|chiamami|fammi ricordare)\b|\b(?:mi|me lo|me la) ricordi\b", n)
            # «dimmi quando sono le 6», «tra un quarto d'ora fammi alzare»
            or re.search(r"\b(?:dimmi|fammi sapere|suona) quando (?:e|sono) (?:le \d|l'una|mezz)|^\W*(?:tra|fra) .*(?:minut[oi]|or[ae])\W+(?:fammi|suona)\b|"
                         r"\bfammi alzare (?:tra|fra)\b", n)
            # «suona tra un'ora», «mi conti venti minuti?», «dimmi quando sono passati dieci minuti»
            or re.search(r"^\W*(?:mingo\W+)?(?:(?:mi )?(?:suon[ai]|squill[ai])|fammi suonare(?: qualcosa)?) (?:tra|fra|alle|all'|a mezz)|"
                         r"\b(?:conta(?:mi)?|mi conti) (?:altri )?(?:\w+ |mezz')(?:minut[oi]|or[ae]|second[oi])\b|\bquando sono passat[ei]\b", n)
            or re.search(r"\b(timer|sveglia|promemoria)\b", n)) \
            and everyday.parse_reminder(raw):
        return Intent("reminder", {"text": raw})
    m = re.search(r"\b(?:abito|vivo|risiedo|sto)\s+(?:a|ad|in)\s+(.+)$|\bla mia (?:citta|città) (?:e|è)\s+(.+)$", raw, re.I)
    if m:
        return Intent("set_city", {"city": (m.group(1) or m.group(2)).strip(" .!?")})
    # the city to use from now on: «mi sono trasferito a Genova», «per il meteo usa la città di Bari», «imposta
    # Firenze come mia città». Not «la città del meteo» with no city: the AI asks or reads it
    m = re.search(r"\bmi sono (?:trasferit|spostat)[oaie]\s+(?:a|ad|in)\s+([^,.!?;]+)|"
                  r"\b(?:usa|imposta|metti|cambia|scegli|seleziona)\w*\s+(?:come\s+)?(?:la\s+)?(?:citta|città)\s+(?:di\s+|a\s+|in\s+)?([^,.!?;]+)|"
                  r"\b(?:usa|imposta|metti|scegli|seleziona)\w*\s+([^,.!?;]+?)\s+come\s+(?:la\s+)?(?:mia\s+)?(?:citta|città)\b", raw, re.I)
    city = next((g for g in m.groups() if g), "").strip() if m else ""
    if city and not re.match(r"(?:del|della|delle|dei|per|nel|nella|che|da)\b", city, re.I):
        return Intent("set_city", {"city": city})
    if re.search(r"\b(meteo|che tempo|tempo fara|tempo fa oggi|previsioni|piove|piovera|pioggia|nevica|nevichera|ombrello|"
                 r"fa (?:freddo|caldo) (?:fuori|oggi|domani|stasera|a)|temperatura (?:fuori|oggi|domani|a|di|c\W*e)|che temperatura|"
                 r"quanti gradi (?:ci sono|fa|fara|faranno)|(?:c'e|ci sara|esce|uscira|ci sono) (?:il )?sole|"
                 r"(?:sara|e|fara) (?:nuvoloso|sereno|soleggiato|bello|brutto) (?:oggi|domani|stasera|dopodomani|nel|questo|a)|"
                 r"(?:pioggia|neve|nebbia|vento|temporali|grandine) (?:oggi|domani|stasera|dopodomani|nel weekend))\b", n):
        return Intent("weather", {"text": raw})
    if raw.endswith("?") and re.search(  # «domani mi serve il cappotto?», «che giacca mi metto?»: what the weather is for
            r"^(?:\w+ )?(?:mi serve|serve|devo (?:metter|prender|portar)\w*|(?:mi )?(?:metto|porto|prendo)|che) (?:\w+ )?"
            r"(?:cappotto|giacca|giubbotto|giaccone|piumino|maglione|sciarpa|guanti)(?: (?:mi )?(?:metto|serve|porto|prendo))?"
            r"(?: (?:oggi|domani|dopodomani|stasera|fuori|per uscire))*\W*$", n):
        return Intent("weather", {"text": raw})
    if re.search(r"\bfara (domani|oggi|stasera|dopodomani|nel weekend|questo weekend)\b", n) and everyday.find_city(raw):
        return Intent("weather", {"text": raw})  # "(che) tempo farà domani a Milano", even if "tempo" was misheard
    if re.search(r"(?<!\ba )(?<!\bper )\b(?:che) or[ae]\b.*\b(sono|e|è)\b|(?<!\ba )(?<!\bper )\b(?:che) ora\b|"
                 r"\bl['’ ]?ora esatta\b|\b(?:dimmi|mi dici|sai) l['’ ]?ora\b", n) \
            or re.fullmatch(r"(?:l['’ ]?)?or[ae]\s*\??|orario\s*\??", n):  # «ore?», «ora?»
        return Intent("time")
    if re.search(r"\b(?:(?:quanti giorni|quante settimane|quanto(?: tempo)?) manca(?:no)?|"
                 r"(?:tra|fra) (?:quanto|quanti giorni|quante settimane) (?:e|sara|viene|arriva))\b", n) and everyday.find_date(raw, date.today()):
        return Intent("countdown", {"text": raw})
    # «quando è Pasqua?», «quand'è ferragosto»: worked out here. Not «quando è Pasqua l'anno prossimo», «quando è nato…»
    m = re.fullmatch(r"\W*quand(?:o|\W) ?(?:e|sara|viene|arriva|capita)\s+(?:l[ao] |l\W ?|il )?(.+?)(?: quest\W ?anno)?\W*", n)
    if m and m[1] in everyday.HOLIDAYS or re.search(r"\b(?:che|quale) (?:anno|mese) (?:e|siamo)\W*$", n):
        return Intent("date", {"text": raw})
    if re.search(r"\b(che giorno|che data|in che giorno|giorno della settimana|di che giorno|che settimana|"
                 r"(?:che giorno|quando) cade|quanti ne abbiamo|oggi e (?:lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica))\b", n) or re.fullmatch(r"(?:giorno|data|data di oggi|oggi che giorno)\s*\??", n):
        return Intent("date", {"text": raw})
    if (re.search(r"[a-z]", n) or not re.search(r"/|-.*-", n)) and everyday.calculate(raw):  # not «10/12/2026»
        return Intent("calc", {"text": raw})
    if re.search(r"\b(converti|quanti|quante|quanto|in)\b", n) and everyday.convert(raw):
        return Intent("convert", {"text": raw})
    return None


# the sites people open by name: «apri youtube», «vai su facebook», «portami sul sito delle poste»
KNOWN_SITES = {
    "youtube": "https://www.youtube.com", "facebook": "https://www.facebook.com", "google": "https://www.google.it",
    "gmail": "https://mail.google.com", "instagram": "https://www.instagram.com", "amazon": "https://www.amazon.it",
    "netflix": "https://www.netflix.com", "wikipedia": "https://it.wikipedia.org", "whatsapp": "https://web.whatsapp.com",
    "whatsapp web": "https://web.whatsapp.com", "poste": "https://www.poste.it", "poste italiane": "https://www.poste.it",
    "inps": "https://www.inps.it", "agenzia delle entrate": "https://www.agenziaentrate.gov.it",
    "fascicolo sanitario": "https://www.fascicolosanitario.gov.it", "ebay": "https://www.ebay.it",
    "subito": "https://www.subito.it", "booking": "https://www.booking.com", "trenitalia": "https://www.trenitalia.com",
    "raiplay": "https://www.raiplay.it", "mediaset infinity": "https://mediasetinfinity.mediaset.it",
    "repubblica": "https://www.repubblica.it", "corriere": "https://www.corriere.it", "outlook": "https://outlook.live.com",
    "hotmail": "https://outlook.live.com", "libero mail": "https://login.libero.it", "maps": "https://www.google.it/maps",
    "google maps": "https://www.google.it/maps", "meteo": "https://www.ilmeteo.it", "spid": "https://www.spid.gov.it",
}
_SITE_RE = re.compile(r"(?:apri|aprimi|vai|andiamo|portami|mettimi|fammi vedere|voglio vedere|voglio andare)\s+"
                      r"(?:(?:sulla|sul|su|alla|al|a|in)\s+)?(?:(?:il\s+)?sito\s+(?:(?:della|delle|dell'|del|di)\s*)?|"
                      r"(?:la\s+)?pagina\s+(?:(?:della|delle|del|di)\s+)?)?(?:l'|(?:il|lo|la|le|i)\s+)?"
                      r"([a-zà-ù][a-zà-ù' ]{2,29}?)\s*(?:\.\w+)?$")


def rule_url_open(raw, n, said, original):
    m = _SITE_RE.fullmatch(n.strip(" !?.,"))
    if m and m.group(1).strip() in KNOWN_SITES:
        return Intent("open_site", {"url": KNOWN_SITES[m.group(1).strip()]})
    url = browser.find_url(raw)
    if url:
        if re.search(r"\b(leggi|riassu[mn]|cosa dice|di cosa parla|spiegami)", n):
            return Intent("read_page", {"url": url})
        if re.search(r"\b(apri|vai|portami|visita)", n):
            return Intent("open_site", {"url": url})


# searched where the person says: the site's own page of results
_SEARCH_IN = {"youtube": "https://www.youtube.com/results?search_query=", "amazon": "https://www.amazon.it/s?k=",
              "ebay": "https://www.ebay.it/sch/i.html?_nkw=", "wikipedia": "https://it.wikipedia.org/w/index.php?search=",
              "maps": "https://www.google.it/maps/search/", "google maps": "https://www.google.it/maps/search/",
              "subito": "https://www.subito.it/annunci-italia/vendita/usato/?q="}
_LOOK = r"(?:cerca|cercami|cercare|trova|trovami|trovare|guarda|guardami|metti|mettimi|fammi\s+vedere|fai\s+partire|mostrami|vedi)"
_SITES = "|".join(sorted(_SEARCH_IN, key=len, reverse=True))
# «cerca un ristorante a Padova», «trova una ricetta», «cerca lavoro»: something out there. A file of the person is «il», «la», «quel»,
# or has a word of the files (finder.FILE_WORDS), or is said to be theirs
_ANY_ONE = re.compile(r"(?:un|uno|una|dei|degli|delle|qualche)\b|un['’]")
_OUT_THERE = re.compile(r"(?:(?:il|la|lo|l['’]|gli|le|i)\s*)?(?:significato|ricett[ae](?!\s+medic)|lavoro|voli|treni|alberghi|hotel|ristoranti|notizi[ae]|"
                        r"orari[oi]?|prezz[oi]|numero\s+(?:di\s+telefono|del|della|dell))\b")
_THEIRS = re.compile(r"\b(?:ho|hai|avevo|abbiamo|mi[oa]|miei|mie|nostr\w|scaricat\w|salvat\w|scritt\w|nonn[ao]|mamma|dottor\w*|medic\w*|quell?\w?|cosa|qualcosa|error\w|parol\w|"
                     r"programm\w|app|copi[ae]|doppi\w?|desktop|download|chiavetta|pc|computer|mail|email|posta|impegn\w|appuntament\w|canzon\w|bran[oi]|musica|telefono\s+perso)\b")


def rule_search_there(raw, n, said, original):
    """«cerca Sfera Ebbasta su youtube», «cerca su amazon un caricatore», «metti un video di gattini»."""
    m = re.search(rf"\b{_LOOK}\s+(?:su|in|con)\s+(?P<site>{_SITES})\s+(?P<what>.+)", raw, re.I) \
        or re.search(rf"\b{_LOOK}\s+(?P<what>.+?)\s+(?:su|in|con)\s+(?P<site>{_SITES})\W*$", raw, re.I)
    site, what = (m["site"].lower(), m["what"]) if m else ("youtube", "")
    if not m:
        m = re.match(rf"\W*(?:mingo\W+)?{_LOOK}\s+(?:un|dei|qualche)\s+video\s+((?:di|dei|del|della|delle|degli|su|sui|sul|sulla|con|per|dove|che)\b.+)", raw, re.I)
        if m and not _THEIRS.search(n):
            what = m.group(1)
    if what:
        what = re.sub(r"^(?:di|dei|del|della|delle|degli|con)\s+|\s+(?:per favore|grazie)$", "", what.strip(" ?.!«»\""), flags=re.I)
        return Intent("open_site", {"url": _SEARCH_IN[site] + quote_plus(what)})


def rule_out_there(raw, n, said, original):
    m = re.match(r"\W*(?:mingo\W+)?(?:(?:puoi|potresti|mi)\s+)*(?:cerca|cercami|cercare|trova|trovami|trovare|trovi|cerchi)\s+(?P<what>.+)", raw, re.I)
    if m and (_ANY_ONE.match(normalize(m["what"])) or _OUT_THERE.match(normalize(m["what"]))) \
            and not finder.FILE_WORDS.search(n) and not _THEIRS.search(n):
        return Intent("web_search", {"query": m["what"].strip(" ?.")})


def rule_web_search(raw, n, said, original):
    m = re.search(r"\b(?:cerca|cercami|trova|trovami|guarda|guardami|vedi|controlla|(?:dai|dammi) un['’]\s?occhiata)\s+(?:un\s+(?:po['’]?|attimo)\s+)?"
                  r"(?:su internet|online|sul web|in rete|su google|in internet)\s+(.+)", raw, re.I) \
        or re.search(r"\b(?:cerca|cercami|guarda|guardami)\s+(.+?)\s+(?:su internet|online|sul web|in rete|su google)\s*$", raw, re.I) \
        or re.match(r"(?:google|googla)\s+(.+)", raw, re.I)
    if m:
        return Intent("web_search", {"query": m.group(1).strip(" ?.")})


def rule_web_question(raw, n, said, original):
    # «cerca chi ha vinto la partita», «cerca quando apre la posta»: a question to know is looked for on the internet,
    # not among the files (but «cerca dove ho messo la bolletta» is the person's own). After the PC's own checks:
    # «cerca cosa rallenta il computer» is Mingo's check, not Google
    m = re.match(r"(?:mingo,?\s+)?(?:cerca|cercami)\s+((?:chi|come|quando|dove|perch[eé]|quant[oaie]|qual[ei]?|cosa|"
                 r"che cosa)\b(?!.*\b(?:ho|hai|avevo|abbiamo|mio|mia|miei|mie|mi|me)\b).+)", raw, re.I)
    if m:
        return Intent("web_search", {"query": m.group(1).strip(" ?.")})


# ---- the agenda: what is said about it ---------------------------------------------
# A day said is not always an appointment: files, the browser, messages, reminders have their own rules
_NOT_AGENDA = re.compile(r"\b(?:file|cartell\w*|foto\w*|immagin\w*|document\w*|desktop|download\w*|scaricat\w*|video|"
                         r"musica|canzon\w*|pdf|word|excel|powerpoint|icon\w*|finestr\w*|"
                         r"(?<!in )(?<!che )(?<!quali )programm[ai](?!\s+(?:ho|abbiamo|hai|avete)\b)|app|cestino|"
                         r"tv|televisione|in onda|canale|netflix|"
                         r"chiavetta|disco|cronologia|cache|password|mail|email|messagg\w*|chat|whatsapp|notific\w*|"
                         r"account|promemoria|timer|sveglia|sveglie|screenshot|schermat\w*|meteo|tempo fa|piove)\b")
_SOME_DAY = re.compile(rf"\b(?:{agenda._RELATIVE}|{agenda._PLAIN_DAYS}|settimana|weekend|week end|fine settimana|"
                       rf"mese|{agenda._MONTHS}|natale|capodanno|pasqua|pasquetta|ferragosto)\b|"
                       r"\b(?:tra|fra) \d+ (?:giorni|settimane|mesi)\b|\b(?:il|l')\s*\d{1,2}\b|\b\d{1,2}/\d{1,2}\b")
_SOME_TIME = re.compile(r"\b(?:alle|dalle|all'|ore|per le|verso le)\s*\d|\b\d{1,2}:\d{2}\b|\ba mezzogiorno\b|"
                        r"\ball'una\b|\b(?:stasera|stamattina|domattina|pomeriggio|mattin[ao])\b")
_PAST = re.compile(r"\b(?:ieri|scors[oa]|fa)\b|\bl'altro ieri\b|"
                   rf"\bda\s+(?:{agenda._PLAIN_DAYS}|ieri|stamattina|stanotte|oggi|stamani)\b")
# «ho il dottore», «domani vado dal parrucchiere», «ci vediamo con Luca»: the person's own appointment
_HAVE = re.compile(r"(?<!\b(?:non) )(?<!\b(?:cosa) )(?<!\b(?:che) )(?<!\b(?:quando) )(?<!\b(?:ora) )\b(?:ho|abbiamo|avro|devo andare|"
                   r"dobbiamo andare|vado|andiamo|ci vediamo|mi vedo|ci troviamo)\s+(?:con\s|il\s|lo\s|la\s|l'|"
                   r"un\s|una\s|un'|dal\s|dalla\s|dallo\s|dall'|dai\s|al\s|alla\s|allo\s|all'|ai\s|in\s|da\s|a\s)")
# the words are for someone else, or to be put right: «scrivi a Luca che ci vediamo domani alle 5», «traduci: …»
_TO_SOMEONE = re.compile(r"\b(?:traduc\w*|corregg\w*|come si (?:dice|scrive)|messaggi\w*|invito|biglietto|lettera|mail|"
                         r"(?:scriv\w*|di'?|dire|dill[aeio]|digli|mand\w*|rispond\w*|avvis\w*)\s+(?:a|al|allo|alla|ai|agli|alle|all')(?!\w))")
# the words that ask Mingo to write it down: «segna», «segnati», «metti in agenda», «fissa un appuntamento»
_ADD = re.compile(r"(?:mingo,?\s+)?(?:mi\s+)?(?:puoi\s+|potresti\s+)?(?:segna|segnami|segnati|segnatelo|segnatela|"
                  r"segni|annota|annotami|annotati|annoti|fissa|fissami|fissi|appunta|appuntami|appuntati)\b")  # not «ricordami che devo chiamare Luca»: a reminder
_ONLY_NAMED = re.compile(rf"\W*(?:(?:il|lo|la|i|gli|le|un|uno|una|dal|dalla)\s+|l'\s*|un'\s*|dall'\s*)?{agenda.APPOINTMENTS.pattern}")
_IN_AGENDA = re.compile(r"\b(?:in|nell'|nella|sull'|sulla|sul|al|all'|nel)\s*(?:mia\s+|mio\s+)?(?:agenda|calendario)\b")
# a question about the agenda by itself: «i miei impegni», «mostrami l'agenda», «quando ho il dentista?»
_LIST = re.compile(
    r"\b(?:che|quali|quanti|quante|i miei|ho|avro|ci sono|altri|hai|abbiamo|dimmi gli|dimmi i)\s+(?:altri\s+|degli\s+|dei\s+)?"
    r"(?:impegn[oi]|appuntament[oi])\b"
    r"|\b(?:mostra\w*|fammi vedere|fai vedere|leggi\w*|dimmi|apri\w*|guarda\w*|controlla\w*|vedi|elenca\w*)\s+"
    r"(?:(?:la|il|gli|i|le|l')\s*)?(?:mia\s+|mio\s+|miei\s+|tutti\s+(?:i\s+)?(?:miei\s+)?)?(?:agenda|impegni|appuntamenti|calendario)\b"
    r"|\b(?:cosa|che cosa)\s+(?:c'e|ho|abbiamo)\s+(?:di\s+)?(?:segnato\s+)?(?:in|nella|nel|sul|sulla)\s+(?:mia\s+|mio\s+)?(?:agenda|calendario)\b"
    r"|\b(?:quando|quand'e che|a che ora|che giorno|in che giorno|per che ora)\s+(?:ho|c'e|abbiamo|devo andare|dobbiamo andare|"
    r"vado|devo essere)\s+(?:il|lo|la|l'|i|gli|le|un|una|un'|dal|dalla|dallo|dall'|al|alla|appuntamento)\b|\bho in programma\b")
# «a che ora è la riunione?»: about the agenda when what it asks is an appointment, not «la festa della mamma»
_WHEN_IS = re.compile(r"\b(?:quando|a che ora|che giorno|in che giorno|per che ora)\s+(?:e|c'e|sara|era|inizia|comincia|"
                      r"finisce|cade)\s+(?:il|lo|la|l'|i|gli|le|un|una|un')")
# a question about the agenda when it says a time too, anywhere: «cosa devo fare domani», «sabato sono libero?»,
# «il weekend ho qualcosa?», «com'è messa la mia settimana?», «che programmi ho a febbraio?»
_LIST_WITH_TIME = re.compile(
    r"\b(?:cosa|che cosa|cos')\s*(?:mi\s+|ci\s+)?(?:ho|c'e|abbiamo|ho da fare|devo fare|dobbiamo fare|aspetta|tocca)\b"
    r"(?!\s+(?:per|se|con|quando|perche|col|al|sul|nel|fatto|detto|mangiato|bevuto|comprato|speso|perso|visto|sentito|"
    r"letto|scritto|cercato|aperto|scaricato|installato)\b|\s+da\s+(?!fare\b)\w+(?:are|ere|ire)\b)"
    r"|\b(?:sono|siamo)\s+(?:liber|occupat|impegnat)[oaie]\b"
    r"|\b(?:ho|abbiamo|c'e|ci sono|avro)\s+(?:(?:gia|ancora|per caso)\s+)?(?:qualcosa|da fare|niente|nulla|tempo|"
    r"qualche impegno)\b|\b(?:quante|quali|che) cose\s+(?:ho|abbiamo|devo|dobbiamo|ci sono|mi|ci)\b|\bcom'?\s?e mess[oaie]\b|\bcome (?:sono|siamo|sei) mess[oaie]\b"
    r"|\b(?:che|quali) (?:programmi|piani)\b")
# a time asked of: a day, a part of it, the week, a month, the next days
_ASKED_TIME = re.compile(rf"{_SOME_DAY.pattern}|{_SOME_TIME.pattern}|\b(?:prossimi giorni|prossime settimane|sera|serata)\b")


# «ricordami tra 10 minuti che domani ho il dentista»: it rings in ten minutes
_RINGS_SOON = re.compile(r"\b(?:ricorda\w*|avvis\w+|avvert\w+|chiamami|dimmi)\s+(?:tra|fra|dopo)\s+(?:\w+\s+){0,2}"
                         r"(?:minut\w+|(?:d['’ ]\s?|mezz['’ ]?)?or[ae]|second[oi])\b")


def rule_agenda(raw, n, said, original):
    # «segna dal dentista martedì alle 10», «che impegni ho domani?», «sposta la cena a domenica», «cancella il
    # dentista», «collega il calendario di Google». Before rule_everyday: «ricordami che giovedì ho il dentista» is an
    # appointment with its notice, not a reminder at the dentist's hour
    if re.search(r"\b(?:collega\w*|connett\w*|sincronizz\w*|aggancia\w*|abbina\w*|unisci|associa\w*)\b.*"
                 r"\b(?:calendari\w*|agenda|outlook)\b|\b(?:calendari\w*|agenda)\b.*\b(?:collega\w*|sincronizz\w*)\b|"
                 r"\b(?:usa|usare|uso|usiamo|utilizza\w*)\s+(?:il\s+)?(?:mio\s+)?calendario\s+(?:di\s+|del\s+)?"
                 r"(?:google|outlook|gmail|hotmail|microsoft)\b|"
                 # «metti gli appuntamenti nel calendario del cellulare», «collega l'account microsoft per gli impegni»
                 r"\b(?:calendario|agenda)\s+(?:del|sul|nel|dello|dal)\s+(?:mio\s+)?(?:telefono|cellulare|telefonino|"
                 r"smartphone|iphone|android)\b|\b(?:collega\w*|connett\w*|aggancia\w*|associa\w*)\b.*\b(?:account)\b.*"
                 r"\b(?:appuntament\w*|impegn\w*|calendari\w*|agenda)\b", n):
        which = "google" if re.search(r"\b(?:google|android|gmail)\b", n) else \
            "outlook" if re.search(r"\b(?:outlook|hotmail|microsoft|live)\b", n) else ""
        return Intent("calendar_connect", {"which": which})
    if _NOT_AGENDA.search(n) or _RINGS_SOON.search(n):
        return None
    named = agenda.AGENDA_WORDS.search(n)
    day, hour = _SOME_DAY.search(n), _SOME_TIME.search(agenda.plain(n))  # «questa sera» is «stasera»
    usual = agenda.APPOINTMENTS.search(n)  # «cancella il dentista»: what appointments are
    if re.search(r"\b(?:sposta\w*|rimand\w*|rinvi\w*|anticip\w*|posticip\w*|slitt\w*|ritarda(?:re)?)\b", n) and \
            (named or day or hour or usual or re.search(r"\bdi (?:un|una|\d+|due|tre) (?:giorn[oi]|settiman[ae])\b", n)):  # «la gita di un giorno»
        return Intent("agenda_move", {"text": raw})
    # the same said with no «sposta»: «il notaio non è più il 5 ma il 7», «la facciamo sabato invece di domenica»,
    # «la riunione è diventata alle 12»
    if (named or usual) and (day or hour) and re.search(r"\bnon e piu\b.*\bma\b|\b(?:invece) (?:di|che|del|della|dello|dell')\b|"
                                                     r"\be diventat[oa]\b|\b(?:aggiorna|cambia)\w*\b", n):
        return Intent("agenda_move", {"text": raw})
    if re.search(r"\b(?:cancell\w*|annull\w*|togli\w*|elimin\w*|rimuov\w*|disdic\w*|disdire|e saltat[oa])\b", n) and (named or day or usual):
        return Intent("agenda_cancel", {"text": raw})
    plain, _ = agenda.take_remind(n)
    question = plain == n and n.rstrip().endswith("?")  # «…, me lo ricordi?» asks the notice, it is no question
    # «ricordati che ho calcetto lunedì»: what is said after «segna», «ricordati che»; «ho calcetto», «ho palestra»
    # need no article when they name what appointments are
    stated = agenda.LEAD.sub("", plain, count=1)
    have = _HAVE.search(stated) or re.search(rf"(?<!\bnon )\b(?:ho|abbiamo|avro)\s+{agenda.APPOINTMENTS.pattern}", stated)
    if _LIST.search(n) or (_LIST_WITH_TIME.search(n) and _ASKED_TIME.search(n)) \
            or (have and question and (day or hour)) \
            or (_WHEN_IS.search(n) and (usual or named) and not re.search(r"\b(?:fest[ae]) (?:della|del|dei|degli)\b", n)) \
            or (re.search(r"\b(?:c'e|ci sono|ci sara)\b", n) and question and (usual or named) and (day or hour)):
        return Intent("agenda_list", {"text": raw})  # «ho il dentista domani?», «ci sono riunioni questa settimana?»
    # «segna la cena da Paolo»: which day, Mingo asks. Not «segna la ricetta della cena», nor «segna: la cena è costata 35 euro»
    if _ADD.match(n) and _ONLY_NAMED.match(stated) and not question and not re.match(r"(?:mingo\W+)?\w+ che\b", n) and not re.search(r"[:\d]|\b(?:e|sono|ha|si chiama|riceve|cost\w+)\b", stated):
        return Intent("agenda_add", {"text": raw})
    if question or _PAST.search(n) or not (day or hour or named):
        return None
    # a day that is one day: not «a ottobre», nor «il dottore riceve il martedì» (every week: a thing to remember)
    event = agenda.parse_event(raw)
    # «…, segnalo», «scrivilo in agenda»: the same ask said at the end, with the thing as «lo»
    told = _ADD.match(n) or re.search(r"\b(?:segna|scrivi|annota|appunta|metti|aggiungi|fissa|salva|inserisci)"
                                     r"(?:l[oa]|tel[oa]|mel[oa])\b(?:\s+(?:in|nell'|nella|sul|sulla|nel)\s*(?:mia\s+|mio\s+)?"
                                     r"(?:agenda|calendario))?\W*$", n)
    if (told and (event or named)) or (_IN_AGENDA.search(n) and re.match(
            r"(?:mingo,?\s+)?(?:mi\s+)?(?:puoi\s+|potresti\s+)?(?:metti|mettimi|aggiungi|aggiungimi|inserisci|scrivi|"
            r"scrivimi|salva|salvami|segna\w*|annota\w*)\b", n)) \
            or (re.search(r"\b(?:appuntament[oi])\b", n) and (event or re.search(r"\b(?:fissa|prendi|metti)\w*\b", n))) \
            or (event and not _TO_SOMEONE.search(n) and (have or _agreed_on(raw, n))):
        return Intent("agenda_add", {"text": raw})
    return None


def _agreed_on(raw: str, n: str) -> bool:
    # «questa sera cena con Luca», «martedì alle 9 viene il tecnico»: no «segna» and no «ho», but an appointment for the
    # rules of «Ascolta sempre» too (of 3145 requests of every kind they took 5 more, all of them appointments)
    from . import overheard

    # «ricordami che devo chiamare Luca alle 9»: a reminder
    return not re.search(r"\b(?:ricordami|ricordamelo|avvisami|svegliami|mi ricordi)\b", n) and bool(overheard.appointment([raw]))


# ---- everyday life -------------------------------------------------------------

def do_time(core) -> dict:
    return reply(everyday.answer_time())


def do_date(core, text: str) -> dict:
    return reply(everyday.answer_date(text))


def do_countdown(core, text: str) -> dict:
    return reply(everyday.answer_countdown(text))


def do_calc(core, text: str) -> dict:
    return reply(everyday.calculate(text) or "Non ho capito il calcolo: prova «quanto fa 12 per 7» o «il 20% di 350».")


def do_convert(core, text: str) -> dict:
    return reply(everyday.convert(text) or "Non ho capito la conversione: prova «10 miglia in km» o «37 gradi in fahrenheit».")


def do_set_city(core, city: str) -> dict:
    core.settings.city = city[:60]
    core.settings.save()
    return reply(f"Fatto, mi ricordo che abiti a {core.settings.city}: ora chiedimi pure il meteo.", kind="ok")


def do_weather(core, text: str) -> dict:
    city = everyday.find_city(text) or core.settings.city
    if not city:
        return {**reply("Per il meteo mi serve la città. Dimmi dove abiti, per esempio «abito a Bologna», e me lo "
                        "ricordo. Oppure chiedi «che tempo fa a Milano»."),
                "ask": {"action": "weather_in", "intent": "weather", "args": {"text": text}}}
    try:
        data = state(core)["weather"].forecast(city)
    except everyday.WeatherError as exc:
        return reply(str(exc), kind="warn")
    return reply(everyday.describe_weather(data, text, datetime.now().date()))


def act_weather_in(core, text: str, said: str) -> dict | None:
    """«Per il meteo mi serve la città» › «Padova», «abito a Padova», «Abito Apadova» (the voice): the weather asked,
    and the city remembered. None when the answer is no place: it is then a new request."""
    city = re.sub(r"^\W*(?:e\s+)?(?:(?:io|abito|vivo|risiedo|sto|sono|la mia (?:citta|città) (?:e|è))\s+)*(?:(?:a|ad|in|di|da)\s+)?", "",
                  said.strip(" .!?"), flags=re.I).strip(" .!?")
    if not city or len(city.split()) > 3:
        return None
    try:
        data = state(core)["weather"].forecast(city)
    except everyday.WeatherError as exc:
        # a place not found: asked again, the next answer may be it
        return {**reply(str(exc), kind="warn"), "ask": {"action": "weather_in", "intent": "weather", "args": {"text": text}}}
    core.settings.city = data["place"][:60]
    core.settings.save()
    return reply(everyday.describe_weather(data, text, datetime.now().date()) + f"\n\nMi ricordo che abiti a {data['place']}.")


# «aggiungi 5 minuti», «altri 10 minuti»: to the timer
_MORE = re.compile(r"^\W*(?:(?:no|ok|anzi|mingo)\W+)*(?:allunga(?:l[oa])?(?: di)?|(?:aggiungi|metti|dammi|dagli)(?:ci|ne|gli|ene)?(?:\s+(?:altr[ie]|ancora))?|"
                   r"altr[ie]|ancora)\s+(?=\d|un\b|mezz)", re.I)
# «altri cinque», «dagliene ancora dieci»: of what rings, minutes
_BARE = re.compile(r"\b((?:altri|ancora|aggiungi(?:ne|gli)?|dagli(?:ene)?) \d+)\b(?!\s*(?:minut|or[ae]\b|second|giorn))", re.I)
_HOW_MUCH = re.compile(r"\W*(?:(?:e|ma|mingo|ok)\W+)*quanto (?:tempo )?(?:manca|resta|rimane)(?: ancora)?\W*", re.I)


def _lapse_in(text: str) -> tuple[timedelta | None, str]:
    return agenda.take_lapse(_MORE.sub("di ", agenda.plain(text)))


def _just_done(core) -> tuple[str, dict] | None:
    """What the last turns of the conversation wrote down, ("agenda", the appointment) or ("reminder", the reminder or the timer):
    also with a «grazie» or a «che ore sono?» in between."""
    did = next((t["did"] for t in reversed(core.conversation.turns) if t["did"] not in ("", "thanks", "greeting", "time")), "") \
        if not core.conversation.empty() else ""
    if did not in ("agenda_add", "agenda_move", "agenda_move_to", "agenda_restore", "reminder", "just_said"):
        return None
    added, rings = _just_added(core), _just_reminded(core)
    if added and rings:
        added = added if state(core)["agenda_added"]["at"] > state(core)["reminder_last"]["at"] else None
    return ("agenda", added) if added else ("reminder", rings) if rings else None


def _just_reminded(core) -> dict | None:
    last = state(core).get("reminder_last") or {}
    return next((i for i in state(core)["reminders"].pending() if i["id"] == last.get("id") and time.time() - last["at"] < 600), None)


def _rings_instead(item: dict, text: str) -> datetime | None:
    """When the reminder just written down rings, as put right: «facciamo alle 10» (that day), «dopodomani» (that hour), «un'ora dopo»."""
    due = datetime.fromtimestamp(item["due"])
    lapse = _lapse_in(text)[0]
    soon = re.search(r"\b(?:tra|fra)\b", text, re.I) and everyday.parse_reminder(text)
    at = f"{due:%Y-%m-%dT%H:%M}"
    moved = due + lapse if lapse else soon[0] if soon else (_moved({"start": at, "end": at}, text) or (None,))[0]
    return moved if moved and moved > datetime.now() else None


def do_reminder(core, text: str, after: str = "") -> dict:
    """after: the reminder just written down that this puts right («facciamo alle 10»), or the same at another time («anche domani»)."""
    last = after and _just_reminded(core)
    again = last and _rings_instead(last, text)
    parsed = (again, last["text"]) if again else everyday.parse_reminder(text)
    if not parsed:
        how = "Di quanto tempo? Dimmi per esempio «10 minuti»." if "timer" in normalize(text) else \
            "Quando te lo ricordo? Dimmi l'ora, per esempio «alle 15» o «tra 10 minuti»."
        return {**reply(how), "ask": {"action": "reminder_when", "intent": "reminder", "args": {"text": text, "after": after}}}
    due, what = parsed
    daily = bool(everyday.DAILY.search(text) or again and last.get("daily"))
    instead = last if again and (_lapse_in(text)[0] or _corrects(
        core.request, last["text"], due.date() == datetime.fromtimestamp(last["due"]).date(), text)) else None
    return _ring(core, due, what, daily, instead, bool(re.search(r"(?i)svegli", text)))


def _left(due: datetime) -> str:
    minutes = max(1, round((due - datetime.now()).total_seconds() / 60))
    hours = round(minutes / 60)
    return "tra un minuto" if minutes == 1 else f"tra {minutes} minuti" if minutes < 120 else f"tra circa {hours} ore" if hours < 48 else \
        f"tra {round(hours / 24)} giorni"


def _ring(core, due: datetime, what: str, daily: bool = False, instead: dict | None = None, alarm: bool = False) -> dict:
    """A reminder or a timer (no `what`), in the place of another one or not, and what to say about it."""
    # the same said twice rings once
    item = next((i for i in state(core)["reminders"].pending() if what and i["text"] == what and abs(i["due"] - due.timestamp()) < 60
                 and bool(i.get("daily")) == daily), None) or state(core)["reminders"].add(due, what, daily)
    state(core)["reminder_last"] = {"id": item["id"], "at": time.time()}
    instead = instead if instead and instead["id"] != item["id"] else None
    if instead:
        state(core)["reminders"].cancel(instead["id"])
    when = f"alle {due.hour}:{due.minute:02d}"
    if daily:
        when = f"tutti i giorni {when}"
    elif due.date() != datetime.now().date():
        when = f"{everyday.say_date(due.date(), datetime.now().date())} {when}"
    left = _left(due)
    text = (f"{'Ho corretto' if instead else 'Ok'}, {when} ({left}) ti ricordo: {what}." if what else
            f"{'Sveglia messa' if alarm else 'Timer partito'}: suono {when} ({left}).")
    if state(core)["reminders"].file.unsaved:
        text += "\n\n" + NOT_SAVED
    return reply(text, {"type": "buttons", "buttons": [btn("Annulla", "reminder_cancel", {"id": item["id"]})]}, kind="ok")


def act_reminder_when(core, text: str, said: str, after: str = "") -> dict | None:
    """«Quando te lo ricordo?» › «alle sei», «fra mezz'ora». None when the answer is no time: it is then a new request."""
    return do_reminder(core, f"{text} {said}", after) if everyday.parse_reminder(said) else None


def do_reminders_list(core) -> dict:
    items = state(core)["reminders"].pending()
    if not items:
        if state(core)["reminders"].file.unread:
            return reply(NOT_READ.replace("la tua agenda", "i tuoi promemoria").replace("la sta", "li sta"), kind="warn")
        return reply("Non hai promemoria né timer attivi.")
    today = datetime.now().date()
    rows = []
    for i in items:
        due = datetime.fromtimestamp(i["due"])
        day = "ogni giorno " if i.get("daily") else "" if due.date() == today else everyday.say_date(due.date(), today) + " "
        rows.append({"title": i["text"] or "Timer", "subtitle": f"{day}alle {due.hour}:{due.minute:02d}",
                     "buttons": [btn("Annulla", "reminder_cancel", {"id": i["id"]})]})
    return reply(f"Hai {len(items)} promemoria attivi:", {"type": "list", "items": rows})


def do_reminders_cancel(core, text: str = "") -> dict:
    """«Annulla tutti i promemoria» cancels all; «togli il promemoria della torta» only the one about the cake.
    Not sure which: ask with a button for each (cancelling the wrong one cannot be undone)."""
    reminders = state(core)["reminders"]
    items = reminders.pending()
    if not items:
        return reply("Non c'era niente da annullare.", kind="ok")
    n = normalize(text)
    if re.search(r"\b(tutti|tutte|tutto)\b", n):
        reminders.cancel_all()
        return reply(f"Fatto: ho annullato {len(items)} promemoria e timer.", kind="ok")
    # «...della torta che l'ho già tolta»: the words right after «promemoria», up to «che»
    m = re.search(r"\b(?:promemoria|timer|sveglia)\b(.*)", n)
    about = re.split(r"\b(?:che|perche|tanto|ormai)\b", m.group(1) if m else "")[0]
    words = [w for w in re.findall(r"\w{4,}", about) if w not in ("della", "dello", "delle", "sulla", "domani", "oggi")]
    found = [i for i in items if any(w in normalize(i["text"]) for w in words)] if words else items
    if len(found) == 1:
        reminders.cancel(found[0]["id"])
        return reply(f"Fatto: ho annullato «{found[0]['text'] or 'il timer'}».", kind="ok")
    ask = "Quale annullo? Premi «Annulla» su quello giusto." if found else "Non trovo quel promemoria. Quale annullo?"
    return reply(ask, *do_reminders_list(core)["blocks"])


def act_reminder_cancel(core, id: str) -> dict:
    item = next((i for i in state(core)["reminders"].pending() if i["id"] == id), None)
    if not item or not state(core)["reminders"].cancel(id):
        return reply("Questo promemoria non c'è più.")
    keep = {"due": item["due"], "text": item["text"], "daily": bool(item.get("daily"))}
    return reply("Annullato.", {"type": "buttons", "buttons": [btn("Rimettilo", "reminder_restore", keep)]}, kind="ok")


def act_reminder_restore(core, due: float, text: str, daily: bool = False) -> dict:
    if due <= time.time():
        return reply("Doveva suonare prima di adesso: dimmi un'altra ora.", kind="warn")
    return _ring(core, datetime.fromtimestamp(due), text, daily)


def _on_reminder(core, text: str, late: bool) -> None:
    title = "Promemoria" if text else "Timer finito"
    body = (text[0].upper() + text[1:]) if text else "Il tempo è scaduto."
    if late:
        body += " (mentre Mingo era spento)"
    core.notify(title, body)
    core.events.push({"type": "reminder", "text": f"{title}: {body}"})
    if core.settings.speak_replies:
        core.speaker.say(f"{title}. {body}")


# ---- the agenda --------------------------------------------------------------------

def _agenda(core) -> agenda.Agenda:
    return state(core)["agenda"]


def _when(event: dict, today: date | None = None) -> str:
    """«domani alle 10:00», «martedì 29 dicembre alle 10:00», «sabato 26 dicembre» (all day)."""
    today = today or date.today()
    start = agenda.start_of(event)
    days = (start.date() - today).days
    day = "oggi" if days == 0 else "domani" if days == 1 else say_date(start.date(), today)
    return day if event.get("all_day") else f"{day} alle {start.hour}:{start.minute:02d}"


def _where(core) -> str:
    cal = _agenda(core).calendar()
    return f"nel calendario {cal.name}" if cal else "in agenda"


def _unreachable(ag) -> dict:
    cal = ag.calendar()
    name = f"il calendario {cal.name}" if cal else "il calendario del telefono (ora è scollegato)"
    return reply(f"Non riesco a raggiungere {name}: controlla internet e riprova.", kind="warn")


def _row(event: dict, today: date) -> dict:
    return {"title": event["title"], "subtitle": _when(event, today) + (f" · {event['source']}" if event.get("source") else ""),
            "buttons": [btn("Cancella", "agenda_delete", {"id": event["id"]})]}


def do_agenda_add(core, text: str) -> dict:
    """«segna dal dentista martedì alle 10»: the appointment, its notice, and where it went (also the phone's
    calendar when one is connected)."""
    found, before = agenda.parse_event(text), _just_added(core)
    notice = before and agenda.notice_said(text, agenda.start_of(before))
    ahead = before and agenda.start_of(before) - timedelta(minutes=notice or 0)
    if notice and ahead > datetime.now() and re.search(r"\banche\b", text, re.I):  # one more: an appointment has a single notice
        item = state(core)["reminders"].add(ahead, f"{before['title']}, {_when(before, ahead.date())}")
        return reply(f"Va bene, te lo ricordo anche {_when({'start': ahead.strftime('%Y-%m-%dT%H:%M')})}.",
                     {"type": "buttons", "buttons": [btn("Annulla", "reminder_cancel", {"id": item["id"]})]}, kind="ok")
    if notice:  # «me lo ricordi il giorno prima?»
        new = _agenda(core).change(before, remind=notice)
        rings = {"start": agenda.notice_at(new).strftime("%Y-%m-%dT%H:%M")}
        return reply(f"Va bene, te lo ricordo {_when(rings)}." if agenda.notice_at(new) > datetime.now() else
                     f"A quell'ora è già passato: **{new['title']}** è {_when(new)}.", kind="ok")
    lapse = not found and before and not before.get("all_day") and agenda.take_lapse(text)[0]
    if lapse:  # «facciamo un'ora dopo», «meglio mezz'ora prima»
        start, end = ((t + lapse).strftime("%Y-%m-%dT%H:%M") for t in (agenda.start_of(before), agenda.end_of(before)))
        return act_agenda_move_to(core, before["id"], start, end, event=before)
    if not found and re.search(r"\b(?:ogni|tutti i|tutte le)\b", normalize(text)):
        return reply("Gli appuntamenti che si ripetono ogni settimana non li so ancora segnare: dimmi un giorno preciso, "
                     "per esempio «segna la palestra martedì alle 18».")
    if not found:
        return {**reply("Per quando lo segno? Dimmi il giorno e, se c'è, l'ora: per esempio «martedì alle 10»."),
                "ask": {"action": "agenda_when", "intent": "agenda_add", "args": {"text": text}}}
    now = datetime.now()
    if found["end"] <= now:
        return reply(f"Quel giorno è già passato ({_when(agenda.stored(found))}): dimmi un giorno da oggi in poi.", kind="warn")
    # «facciamo alle 19», «stessa cosa giovedì», «segnala giovedì alla stessa ora»: that one at another time
    if _names_none(found, text):
        start, end = before and _moved(before, text) or (found["start"], found["end"])
        found |= {"title": before["title"] if before else "Impegno", "start": start, "end": end,
                  "all_day": found["all_day"] and (not before or bool(before.get("all_day")))}
    elif before and normalize(before["title"]) != normalize(found["title"]):
        before = None
    same_day = before and agenda.start_of(before).date() == found["start"].date()
    if not before or same_day and (found["all_day"] or not before.get("all_day") and agenda.start_of(before) == found["start"]):
        return _write_down(core, found if not before else agenda.said_again(before), text)
    # that one put right, not a second one. «segna piscina lunedì», then «… lunedì alle 18»: the hour it did not have
    if _corrects(core.request, before["title"], same_day, text) or same_day and before.get("all_day"):
        moved = act_agenda_move_to(core, before["id"], found["start"].strftime("%Y-%m-%dT%H:%M"),
                                   found["end"].strftime("%Y-%m-%dT%H:%M"), event=before)
        moved["text"] = moved["text"].replace("Fatto: ho spostato", "Ho corretto:", 1).replace("** a ", "**, ", 1)
        return moved
    # «segna piscina lunedì alle 18», «segna piscina giovedì alle 18»: two of them. Or the first was misheard: one press
    answer = _write_down(core, found, text)
    answer["text"] += f"\n\nResta anche {_when(before)}."
    answer["blocks"][-1]["buttons"].append(btn(f"Togli {_when(before)}", "agenda_delete", {"id": before["id"]}))
    return answer


def _just_added(core) -> dict | None:
    just = state(core).get("agenda_added") or {}
    return _agenda(core).find(just["id"]) if just and time.time() - just["at"] < 600 else None


def _only_when(text: str) -> bool:
    """A day, an hour or «un'ora dopo», and nothing else: «facciamo alle 19», «anche giovedì», «altri 5 minuti»."""
    lapse, rest = _lapse_in(text)
    if lapse:
        return not rest.strip(" ,.!?") or bool(agenda.NAMELESS.fullmatch(rest.strip()))
    found = agenda.parse_event(text)
    return bool(found) and _names_none(found, text)


def _names_none(found: dict, text: str) -> bool:
    return bool(agenda.NAMELESS.fullmatch(found["title"])) or found["title"] == "Impegno" and "impegn" not in normalize(text)


def _corrects(said: str, title: str, same_day: bool, when: str = "") -> bool:
    """«no, alle 16», «meglio giovedì», «alle 16» right after «segna dal dentista martedì alle 10». Not «e anche alle 16», nor
    another day with nothing that says the first was wrong: they are two, and the answer has a button for the first. when: the
    words of `said` that say when, a reason before them is of a change («il sette è chiuso, vado il quattordici»)."""
    n = normalize(said)
    if re.search(r"\b(?:anche|pure)\b", n):  # «facciamo anche giovedì»
        return False
    if when and re.fullmatch(rf".*\w.*\W{re.escape(normalize(when))}\W*", n, re.S):
        return True
    if re.match(r"\W*(?:(?:ma|ah|eh|ops|oddio|ecco|guarda|scusa(?:mi)?|aspetta|mingo)\W+)*(?:no|non|anzi|macche|facciamo|spostiamo|mettiamo)\b", n) or \
            re.search(r"\b(?:sbagliat[oaie]|sbagliavo|volevo dire|intendevo|cambiato idea|non (?:era|posso|riesco)|sono via|meglio|piuttosto|invece)\b", n):
        return True
    more = re.match(r"\W*(?:e|poi)\b", n) or re.search(r"\b(?:altr[oaie]|stess[oa]|ripet\w+)\b", n)
    return same_day and not more and not any(agenda._names(w, title) for w in agenda.words_of(said))


NOT_READ = "Non riesco ad aprire la tua agenda in questo momento: forse la sta usando un altro programma. Richiedimelo tra un minuto."
NOT_SAVED = "Ora però non riesco a scriverlo sul disco: ci riprovo da solo, tu tieni acceso il computer."


def _write_down(core, found: dict, text: str = "") -> dict:
    """An appointment into the agenda, asked for in words (`text`) or heard in the room, and what to say about it."""
    now, ag = datetime.now(), _agenda(core)
    same, _ = ag.between(found["start"], found["end"])
    there = next((e for e in same if normalize(e["title"]) == normalize(found["title"]) and agenda.start_of(e) == found["start"]
                  and bool(e.get("all_day")) == found["all_day"] and found["remind"] in (None, e.get("remind"))), None)
    if there:  # the same said twice
        state(core)["agenda_last"] = there["id"]
        return reply(f"È già in agenda: **{there['title']}**, {_when(there)}.", kind="ok")
    event, where = ag.add(**found)
    state(core)["agenda_last"] = event["id"]  # «spostalo alle 11», «cancellalo»: this one
    state(core)["agenda_added"] = {"id": event["id"], "title": event["title"], "at": time.time()}
    lines = [f"Segnato {_where(core) if where == 'remote' else 'in agenda'}: **{event['title']}**, {_when(event)}."]
    said = re.search(rf"\b({'|'.join(WEEKDAYS)}|{agenda._PLAIN_DAYS})\b", text, re.I)
    if said and normalize(said.group(1)) != normalize(WEEKDAYS[found["start"].weekday()]) and \
            not re.search(r"\b(?:domani|dopodomani|oggi|tra|fra)\b", normalize(text)):
        lines.append(f"Attenzione: il {found['start'].day} {agenda.MONTHS[found['start'].month - 1]} è "
                     f"{WEEKDAYS[found['start'].weekday()]}, non {said.group(1)}: se intendevi un altro giorno, dimmelo.")
    notice = agenda.notice_at(event)
    if notice > now:
        before = agenda.REMIND if event.get("remind") is None else event["remind"]
        ahead = "" if event.get("all_day") or not before else f" ({_ahead(before)} prima)"
        lines.append(f"Te lo ricordo {_when({'start': notice.strftime('%Y-%m-%dT%H:%M')}, now.date())}{ahead}.")
    if same and not found["all_day"]:
        lines.append("Alla stessa ora hai già: " + ", ".join(f"«{e['title']}»" for e in same[:3]) + ".")
    if ag.file.unsaved:
        lines.append(NOT_SAVED)
    if where == "pending":
        lines.append(f"Per ora è solo qui sul PC: lo mando al calendario {ag.calendar().name} appena torna internet.")
    buttons = [btn("Annulla", "agenda_delete", {"id": event["id"], "undo": True})]
    can = calendar_status(core)
    if where == "pc" and (can["google"] or can["outlook"]) and not core.throttled("agenda_phone", 7 * 86400):
        buttons.append(btn("Vedilo anche sul telefono", "calendar_connect", {}))  # at most once a week
    return reply("\n\n".join(lines), {"type": "buttons", "buttons": buttons}, kind="ok")


def _ahead(minutes: int) -> str:
    if minutes % 1440 == 0:
        return "il giorno" if minutes == 1440 else f"{minutes // 1440} giorni"
    if minutes % 60 == 0:
        return "un'ora" if minutes == 60 else f"{minutes // 60} ore"
    return "mezz'ora" if minutes == 30 else f"{minutes} minuti"


def act_agenda_when(core, text: str, said: str) -> dict | None:
    """«Per quando lo segno?» › «martedì alle 10»: the appointment with that day. None when the answer is no day:
    it is then a new request."""
    if not agenda.parse_event(said):
        return None
    return do_agenda_add(core, f"{text} {said}")


def do_agenda_list(core, text: str = "") -> dict:
    """«che impegni ho domani?», «sono libero sabato sera?», «quando ho il dentista?»: the appointments of the time
    asked (also the reminders due then), or of the thing asked."""
    now = datetime.now()
    start, end, label = agenda.parse_range(text, now)
    ag = _agenda(core)
    if ag.file.unread:  # «non hai impegni» would not be true
        return reply(NOT_READ, kind="warn")
    words = agenda.words_of(text)
    # a search when the question asks when, or names what is in the agenda («ho il dentista domani?»); otherwise the
    # words left are only a way of asking («cosa mi tocca fare domani»), and the answer is the list of that time
    searching = False
    if words:
        year, ok = ag.between(now - timedelta(hours=1), now + timedelta(days=365))
        hits = agenda.matching(year, " ".join(words), now.date())
        searching = bool(hits) or bool(re.search(r"\b(?:quando|quand|a che ora|che ora|che giorno|per che ora)\b",
                                                 normalize(text)))
    if searching:
        events = [e for e in hits if label == "nei prossimi giorni" or (agenda.end_of(e) > start and agenda.start_of(e) < end)]
    else:
        events, ok = ag.between(start, end)
    rows = [(agenda.start_of(e), _row(e, now.date())) for e in events]
    if not searching:
        for r in state(core)["reminders"].pending():
            due = datetime.fromtimestamp(r["due"])
            if start <= due < end and r["text"]:
                rows.append((due, {"title": "Promemoria: " + r["text"], "subtitle": _when({"start": due.isoformat()}, now.date()),
                                   "buttons": [btn("Annulla", "reminder_cancel", {"id": r["id"]})]}))
    rows = [row for _, row in sorted(rows, key=lambda r: r[0])]
    late = "" if ok else f"\n\n(Non riesco a leggere il calendario {ag.calendar().name}: controlla internet. Ti mostro solo quelli segnati sul PC.)"
    said = label[0].upper() + label[1:]
    if searching:
        what = " ".join(words)
        if not events and hits:  # «ho il dentista domani?»: not then, but on another day
            other = hits[0]
            return reply(f"{said} no: «{other['title']}» è {_when(other, now.date())}.{late}",
                         {"type": "buttons", "buttons": _row(other, now.date())["buttons"]})
        if not events:
            return reply(f"Non trovo «{what}» in agenda{'' if label == 'nei prossimi giorni' else ' ' + label}.{late}")
        first = events[0]
        if len(events) == 1:
            state(core)["agenda_last"] = first["id"]
        head = f"«{first['title']}» è {_when(first, now.date())}." if len(events) == 1 else f"Ho trovato {len(events)} impegni con «{what}»:"
        return reply(head + late, {"type": "list", "items": rows}) if len(events) > 1 else \
            reply(head + late, {"type": "buttons", "buttons": rows[0]["buttons"]})
    free = re.search(r"\b(?:liber|occupat|impegnat)[oaie]\b", normalize(text))
    if not rows:
        after = [] if free or not ok else ag.between(now, now + timedelta(days=60))[0]
        more = f" Il prossimo è «{after[0]['title']}», {_when(after[0], now.date())}." if after else ""
        return reply((f"{said} sei libero: non hai impegni in agenda." if free else f"{said} non hai impegni in agenda.{more}") + late)
    head = f"{said} hai già " + ("un impegno:" if len(rows) == 1 else f"{len(rows)} impegni:") if free else \
        f"{said} hai " + ("un impegno:" if len(rows) == 1 else f"{len(rows)} impegni:")
    return reply(head + late, {"type": "list", "items": rows})


def _split_move(text: str) -> tuple[str, str]:
    """«sposta la cena di sabato a domenica alle 21» → («sposta la cena di sabato», «a domenica alle 21»): what to move
    and where to. «di sabato» says which one; «a», «al», «alle», «per» say the new time; «non è più il 5 ma il 7»
    and «sabato invece di domenica» say the old one and the new one."""
    m = re.search(r"\bnon (?:e|è) più\b(.*?)\bma\b(.*)", text, re.I)
    if m:
        return text[:m.start()] + " " + m.group(1), m.group(2)
    m = re.search(r"\b(?:invece) (?:di|che|del|della|dello|dell['’])(.*)", text, re.I)
    if m:  # what: the old day and the words before; where: the new day, said before «invece»
        before = text[:m.start()]
        return agenda._strip_day(agenda.take_times(before)[0], "") + " " + m.group(1), before
    m = re.search(r"\s(?:a|al|ad|alle|all['’]|per|verso|tra|fra|in|di nuovo a)\s*(?=(?:\d|domani|dopodomani|oggi|stasera|"
                  r"domattina|luned|marted|mercoled|gioved|venerd|sabato|domenica|il\s+\d|l['’]\s*\d|prossim|mezzogiorno|"
                  r"una\b|le\s+\d|ore\s+\d|settimana|pomeriggio|mattin[ao]|sera))", text, re.I)
    return (text[:m.start()], text[m.start():]) if m else (text, "")


def _moved(event: dict, where: str) -> tuple[datetime, datetime] | None:
    """The new start and end of an appointment moved «a giovedì» (same hour), «alle 11» (same day) or both."""
    t, start, _end = agenda.take_times(agenda.plain(where))
    day = agenda.find_day(t, date.today())
    if not start and not day:
        return None
    old, length = agenda.start_of(event), agenda.end_of(event) - agenda.start_of(event)
    new = datetime.combine(day[0] if day else old.date(), datetime.min.time())
    if start:
        new = agenda.at(new.date(), start, where, datetime.now())
        length = agenda.LENGTH if event.get("all_day") else length  # «sposta la gita alle 9»: it is no longer the whole day
    elif not event.get("all_day"):
        new = new.replace(hour=old.hour, minute=old.minute)
    return new, new + length


def do_agenda_move(core, text: str) -> dict:
    """«sposta il dentista a giovedì», «anticipa la riunione alle 9», «posticipa di un'ora la cena»: the one appointment
    named, to the new time. When it is not just the one said, Mingo asks first."""
    lapse, rest = agenda.take_lapse(text)
    what, where = (rest, "") if lapse else _split_move(text)

    def moved(event: dict) -> tuple[datetime, datetime] | None:
        if not lapse:
            return _moved(event, where)
        return None if event.get("all_day") and lapse % timedelta(days=1) else (agenda.start_of(event) + lapse, agenda.end_of(event) + lapse)

    now = datetime.now()
    if _agenda(core).file.unread:
        return reply(NOT_READ, kind="warn")
    events, _ok = _agenda(core).between(now - timedelta(days=1), now + timedelta(days=180))
    # named («il dentista», «la cena di sabato»): that one; «spostalo»: the one just talked about, or which
    named = agenda.words_of(what) or agenda.find_day(what, now.date())
    found = agenda.matching(events, what, now.date()) if named else _the_last(core, events) or events
    said = not found and _just_added(core) and agenda.parse_event(core.request)
    if said and _names_none(said, core.request):  # «invece di lunedì facciamo giovedì», that the AI took for a move of another one
        return do_agenda_add(core, core.request)
    if not found:
        return reply("Non trovo quell'appuntamento in agenda. Dimmi come si chiama, per esempio «sposta il dentista a giovedì».")
    found = [e for e in found if moved(e)] or found[:1]  # «di un'ora»: not what lasts the whole day
    new = moved(found[0])
    if new and new[1] <= now:
        return reply(f"Così andrebbe a {_when({'start': new[0].isoformat(), 'all_day': found[0].get('all_day')}, now.date())}, che è già "
                     "passato: dimmi un giorno da oggi in poi.", kind="warn")
    if not new or new[0] == agenda.start_of(found[0]) and len(found) == 1:
        there = f"**{found[0]['title']}** è già {_when(found[0], now.date())}. " if new else ""
        return {**reply(there + "A quando lo sposto? Dimmi il giorno o l'ora, per esempio «giovedì alle 11»."),
                "ask": {"action": "agenda_move_when", "intent": "agenda_move", "args": {"text": what}}}

    def press(event: dict, label: str, style: str = "ghost") -> dict:
        start, end = (t.strftime("%Y-%m-%dT%H:%M") for t in moved(event))
        return btn(label, "agenda_move_to", {"id": event["id"], "start": start, "end": end}, style=style)

    if len(found) > 1:
        return reply("Quale sposto?", {"type": "list", "items": [
            {"title": e["title"], "subtitle": _when(e, now.date()), "buttons": [press(e, "Sposta questo")]} for e in found[:8]]})
    if named and not agenda.exactly(found[0], what, now.date()):
        to = _when({"start": new[0].isoformat(), "all_day": found[0].get("all_day") and not new[0].hour}, now.date())
        return _not_just_that(found[0], f"Lo sposto a {to}?", press(found[0], "Sì, spostalo", "primary"))
    return act_agenda_move_to(core, found[0]["id"], new[0].strftime("%Y-%m-%dT%H:%M"), new[1].strftime("%Y-%m-%dT%H:%M"),
                              event=found[0])


def act_agenda_all(core) -> dict:
    """The «Agenda» page of the menu: every appointment of the next year and every reminder, in time order."""
    now, ag = datetime.now(), _agenda(core)
    if ag.file.unread:
        return reply(NOT_READ, kind="warn")
    events, ok = ag.between(now, now + timedelta(days=365))
    rows = [(agenda.start_of(e), _row(e, now.date())) for e in events]
    for r in state(core)["reminders"].pending():
        due = datetime.fromtimestamp(r["due"])
        rows.append((due, {"title": r["text"] or "Timer", "subtitle": "Promemoria · " + _when({"start": due.isoformat()}, now.date()),
                           "buttons": [btn("Annulla", "reminder_cancel", {"id": r["id"]})]}))
    text = "" if rows else "Non hai niente in programma."
    if not ok:
        text = f"Non riesco a leggere il calendario {ag.calendar().name}: controlla internet. Qui ci sono solo quelli segnati sul PC."
    return reply(text, {"type": "list", "items": [row for _, row in sorted(rows, key=lambda r: r[0])]})


def act_agenda_move_when(core, text: str, said: str) -> dict | None:
    """«A quando lo sposto?» › «giovedì alle 11». None when the answer is no day and no hour: it is then a new request."""
    said = agenda.plain(said)
    if agenda.take_lapse(said)[0]:  # «di un'ora», «un'ora dopo»
        return do_agenda_move(core, f"{text} {said}")
    if not agenda.take_times(said)[1] and not agenda.find_day(said, date.today()):
        return None
    to = "" if re.match(r"(?:a|al|alle|all|per)\b", said, re.I) else "a "
    return do_agenda_move(core, f"{text} {to}{said}")


def _not_just_that(event: dict, ask: str, yes: dict) -> dict:
    """What was said fits no appointment whole, but this one in part («la cena con Franco», and there is «Cena da Marta»)."""
    return reply(f"Proprio così non lo trovo. In agenda c'è **{event['title']}**, {_when(event)}. {ask}", {"type": "buttons", "buttons": [yes]})


def _the_last(core, events: list[dict]) -> list[dict]:
    """The appointment just written down or found, for «spostalo», «cancellalo» that do not say which."""
    last = state(core).get("agenda_last")
    return [e for e in events if e["id"] == last][:1]


def act_agenda_move_to(core, id: str, start: str, end: str, event: dict | None = None) -> dict:
    ag = _agenda(core)
    event = event or ag.find(id)
    if not event:
        return reply("Questo appuntamento non c'è più.", kind="info")
    try:
        new = ag.change(event, start=start, end=end, all_day=start.endswith("T00:00") and end.endswith("T00:00"))
    except Exception:
        return _unreachable(ag)
    state(core)["agenda_last"] = id
    state(core)["agenda_added"] = {"id": id, "at": time.time()}
    back = btn("Annulla", "agenda_move_to", {"id": id, "start": event["start"], "end": event.get("end") or end})
    return reply(f"Fatto: ho spostato **{new['title']}** a {_when(new)}.", {"type": "buttons", "buttons": [back]}, kind="ok")


def do_agenda_cancel(core, text: str) -> dict:
    """«cancella la cena di sabato», «togli il dentista dall'agenda»: the one named goes, with a button to put it back;
    more than one: which."""
    now = datetime.now()
    if _agenda(core).file.unread:
        return reply(NOT_READ, kind="warn")
    events, _ok = _agenda(core).between(now - timedelta(days=1), now + timedelta(days=180))
    if not events:
        return reply("In agenda non c'è niente da cancellare.")
    named = agenda.words_of(text) or agenda.find_day(text, now.date())
    last = [] if named else _the_last(core, events)
    named = named or last
    found = agenda.matching(events, text, now.date()) if not last and named else last or events
    if not found:
        return reply("Non trovo quell'appuntamento in agenda. Dimmi come si chiama, per esempio «cancella il dentista».")
    if len(found) > 1 or not named:
        return reply("Quale tolgo?", {"type": "list", "items": [_row(e, now.date()) for e in found[:8]]})
    if not last and not agenda.exactly(found[0], text, now.date()):
        return _not_just_that(found[0], "Lo tolgo?", btn("Sì, toglilo", "agenda_delete", {"id": found[0]["id"]}, style="primary"))
    return act_agenda_delete(core, found[0]["id"], event=found[0])


def act_agenda_delete(core, id: str, undo: bool = False, event: dict | None = None) -> dict:
    ag = _agenda(core)
    event = event or ag.find(id)
    try:
        gone = ag.delete(id)
    except Exception:
        return _unreachable(ag)
    if not gone or not event:
        return reply("Questo appuntamento non c'è più.", kind="info")
    keep = {k: event[k] for k in ("title", "start", "end", "all_day", "remind") if k in event}
    # undo: «Annulla» right after it was written down
    return reply(f"Ok, ho tolto «{event['title']}»." if undo else f"Ho tolto **{event['title']}** ({_when(event)}) dall'agenda.",
                 {"type": "buttons", "buttons": [btn("Rimettilo", "agenda_restore", {"event": keep})]}, kind="ok")


def act_agenda_restore(core, event: dict) -> dict:
    new, _where_ = _agenda(core).add(event["title"], datetime.fromisoformat(event["start"]),
                                     datetime.fromisoformat(event["end"]), event.get("all_day", False), event.get("remind"))
    state(core)["agenda_last"] = new["id"]
    state(core)["agenda_added"] = {"id": new["id"], "at": time.time()}
    return reply(f"Rimesso in agenda: **{new['title']}**, {_when(new)}.", kind="ok")


def do_just_said(core, want: str, sure: float = 1, day: str = "", hour: str = "", name: str = "", id: str = "") -> dict:
    """What the big AI read in «ah no, mercoledì lavoro: giovedì» or «quanto manca?» (follows), done to the thing just written down, or
    to the one of this id. The answer always says what changed, with the button to go back."""
    now, item = datetime.now(), next((i for i in state(core)["reminders"].pending() if i["id"] == id), None) or id and _agenda(core).find(id)
    item = item or (_just_done(core) or ("", None))[1]
    if not item:
        return reply("Questo non c'è più.")
    booked = "due" not in item
    start = agenda.start_of(item) if booked else datetime.fromtimestamp(item["due"])
    what = item["title"] if booked else item["text"] or "il timer"
    early = agenda.take_remind(agenda.plain(core.request))[1] if want == "notice" else None
    if want == "notice":  # «a che ora mi avvisi?» only asks. A reminder has no notice: it rings before
        want = "tell" if early is None else "notice" if booked else "when"
        early = timedelta(minutes=agenda._the_evening(start) if early == -1 else early or 0)
    new = start - early if early and not booked else after.new_time(start, day, hour, now)
    long = not new and not booked and agenda._LAPSE.search(agenda.plain(hour))
    if long:  # «basta mezz'ora», for a timer
        new = everyday.parse_reminder("tra " + re.sub(r"^di\s+", "", long[0]))[0]
    if sure < SURE and (want == "gone" or want == "when" and new and new != start):
        yes = {"want": want, "day": day, "hour": hour, "name": name, "id": item["id"]}
        return reply(f"Tolgo «{what}»?" if want == "gone" else f"Sposto «{what}» a {_when({'start': new.isoformat()})}?",
                     {"type": "buttons", "buttons": [btn("Sì, toglilo" if want == "gone" else "Sì, spostalo", "just_said", yes, style="primary")]})
    if want == "gone":
        return act_agenda_delete(core, item["id"], event=item) if booked else act_reminder_cancel(core, item["id"])
    if want == "tell":
        notice = booked and agenda.notice_at(item)
        rings = f" Te lo ricordo {_when({'start': notice.isoformat()})}." if notice and notice > now else ""
        return reply(f"**{what}** è {_when(item)}.{rings}" if booked else
                     (f"Ti ricordo «{what}» " if item["text"] else "Il timer suona ") + f"{_when({'start': start.isoformat()})}, {_left(start)}.")
    if want == "daily":
        return _ring(core, start, item["text"], True, item) if not booked else do_agenda_add(core, "ogni giorno")
    if want == "notice":
        return do_agenda_add(core, f"ricordamelo {int(early.total_seconds() // 60)} minuti prima")
    if want == "name":
        if not name:
            return reply("Come lo chiamo?")
        if not booked:
            return _ring(core, start, name, bool(item.get("daily")), item)
        new = _agenda(core).change(item, title=(name[0].upper() + name[1:])[:120])
        return reply(f"Ho corretto: **{new['title']}**, {_when(new)}.", kind="ok")
    if not new or new == start and not name:
        if booked:
            return do_agenda_move(core, "spostalo") if want == "when" else do_agenda_add(core, f"segna {name}")
        return do_reminder(core, f"ricordami di {name or item['text']}", item["id"] if want == "when" else "")
    if new <= now:
        return reply(f"Così andrebbe a {_when({'start': new.isoformat()})}, che è già passato: dimmi un giorno da oggi in poi.", kind="warn")
    if not booked:
        return _ring(core, new, name if want == "more" and name else item["text"], bool(item.get("daily")) and want == "when",
                     item if want == "when" else None)
    if want == "when":
        length = agenda.end_of(item) - start
        return act_agenda_move_to(core, item["id"], *(t.strftime("%Y-%m-%dT%H:%M") for t in (new, new + length)), event=item)
    return _write_down(core, {"title": agenda.title_of(name) or item["title"], "start": new, "end": new + agenda.LENGTH, "all_day": False, "remind": None})


def act_just_said(core, **said) -> dict:
    return do_just_said(core, **said)


def do_calendar_connect(core, which: str = "") -> dict:
    return act_calendar_connect(core, which)


def act_calendar_connect(core, which: str = "", quiet: bool = False) -> dict:
    """The calendar of the phone, Google's or Outlook's: Mingo opens the browser on its sign-in page and from then on
    the appointments go there. Only one at a time: connecting one brings the other's appointments here first."""
    s = state(core)
    accounts = {"google": s["google"], "outlook": s["outlook"]}
    ready = [k for k, a in accounts.items() if a.configured]
    which = normalize(which or "")
    which = "google" if "google" in which else "outlook" if re.search(r"outlook|hotmail|microsoft", which) else ""
    if which not in ready:
        if not ready:
            return reply("Il collegamento con il calendario di Google o di Outlook non è ancora attivo in questa versione "
                         "di Mingo. Intanto l'agenda funziona qui sul PC: dimmi pure «segna dal dentista martedì alle 10».")
        return reply("Quale calendario usi sul telefono?", {"type": "buttons", "buttons": [
            btn(label, "calendar_connect", {"which": key}, style="primary") for key, label in
            (("google", "Google (Android, Gmail)"), ("outlook", "Outlook (Hotmail, Microsoft)")) if key in ready]})
    other = "outlook" if which == "google" else "google"
    if accounts[other].connected:
        _agenda(core).take_out()
        accounts[other].disconnect()
    accounts[which].start_connect()
    if quiet:
        return {"text": "", "blocks": [], "silent": True}
    name = "Google" if which == "google" else "Microsoft"
    return reply(f"Ho aperto il browser: accedi con il tuo account {name} e premi «Consenti». Da lì gli appuntamenti che "
                 "mi dici finiscono anche nel calendario del telefono, e quelli che metti sul telefono li vedo anch'io.",
                 kind="ok")


def act_calendar_disconnect(core, quiet: bool = False) -> dict:
    s = state(core)
    back = _agenda(core).take_out()
    for account in (s["google"], s["outlook"]):
        if account.connected:
            account.disconnect()
    if quiet:
        return {"text": "", "blocks": [], "silent": True}
    brought = "" if not back else " (ci ho riportato il prossimo appuntamento)" if back == 1 else \
        f" (ci ho riportato i prossimi {back} appuntamenti)"
    return reply(f"Ho scollegato il calendario: da ora l'agenda è solo su questo PC{brought}.", kind="ok")


# ---- what is said in the room («Ascolta sempre») --------------------------------------------

def do_listen(core, on: bool | None = None) -> dict:
    """«Ascolta sempre» turned on or off in words, or only asked about: always the truth, never the AI's guess."""
    if core.live_status():  # a lesson being written down: this is what Mingo is listening to
        if on is False:
            return core.act("live_stop", {})
        return reply("**Sì**: sto trascrivendo quello che si dice, come mi hai chiesto.",
                     {"type": "buttons", "buttons": [btn("Ferma la trascrizione", "live_stop")]})
    if on is not None:
        core.set_setting("always_listen", on)
    if not core.settings.job("always_listen"):
        head = "Va bene, **non ascolto più**" if on is False else "**No**, non ti sto ascoltando"
        return reply(f"{head}: il microfono si accende solo quando premi per parlarmi." + (
            "" if on is False else " Se vuoi posso ascoltare sempre, e chiederti se segnare gli appuntamenti che prendi a voce."),
            {"type": "buttons", "buttons": [btn("Ascolta sempre", "listen", {"on": True})]})
    head = "Va bene, **da ora ti ascolto**" if on else "**Sì, ti ascolto**"
    wait = "" if core.ears.ready() else f" Prima però scarico la voce ({core.ears.model['size']}): comincio appena è arrivata."
    out = " Esce solo la domanda che fai ad alta voce quando sei da solo, per cercare la risposta su internet." if core.settings.job("chime_in") else ""
    return reply(f"{head}, te e chi è con te: diglielo. Se prendete un appuntamento ti chiedo se segnarlo. Quello che dite non lo "
                 f"salvo e non esce dal PC.{out} Quando il microfono è aperto c'è un puntino rosso in alto.{wait}",
                 {"type": "buttons", "buttons": [btn("Smetti di ascoltare", "listen", {"on": False})]})


def act_listen(core, on: bool) -> dict:
    return do_listen(core, on)


def do_overheard(core) -> dict:
    """«Cosa hai sentito?»: the phrases that are still in memory, for who wonders whether Mingo hears well."""
    room = state(core)["room"]
    if not room:
        return do_listen(core)
    now = time.monotonic()
    with room.lock:
        said = [(now - at, words) for at, words in room.phrases if now - at <= WINDOW]
    if not said:
        return reply("Negli ultimi due minuti non ho sentito niente.")
    return reply(f"L'ultima cosa che ho sentito è «{said[-1][1]}».",
                 {"type": "list", "title": "Negli ultimi due minuti", "items": [
                     {"title": words, "subtitle": f"alle {datetime.now() - timedelta(seconds=ago):%H:%M}"} for ago, words in said]})


WINDOW = 120  # seconds of talk kept, only in memory: the day may be in one phrase and the hour in the next
CALM = 5  # seconds from the words that changed the appointment to the question: «anzi, alle sei» comes at once
PATIENCE = 30  # … at most, while they go on talking
REPLY = 30  # seconds after it spoke first in which «sì», «no», «zitto» are for Mingo
OFTEN = 60  # seconds between two things Mingo says by itself
HUSHED = 3600  # … in which it says nothing by itself, after «zitto»
LOOKS = {"fix_pc", "performance", "space", "find_file", "where_is"}  # what Mingo offers for a trouble of the PC
DOUBTS = 3  # questions about what only the AI calls an agreement that did not get a «Sì»: then no more, until Mingo starts again
AGAIN = 2  # times an appointment that got a «No» is asked again, when they say it once more from scratch
SAME = timedelta(minutes=3)  # «fra un'ora», read again two minutes later, is still the same hour


class _Room:
    """What is said in the room while Mingo listens and what Mingo asked about it: in memory, gone when it stops."""

    def __init__(self):
        self.ear = self.timer = None
        self.lock = threading.RLock()  # the ear, the wait before a question and the person's answer are three threads
        self.phrases: deque[tuple[float, str]] = deque()  # (when, words)
        self.event: dict | None = None  # the appointment they make, after the last phrase
        self.told: tuple | None = None  # a day and an hour the rules make nothing of: for the AI to read (overheard.read)
        self.read: deque[tuple] = deque(maxlen=20)  # … those it has read
        self.mark = 0.0  # when Mingo last asked, or was answered: an appointment said whole after it is said again
        # those already seen to: {"id", "event", "state", "at", "news", "saved" (its id in the agenda), "no" (how many got),
        # "ai" (only the AI called it an agreement)}.
        # state: "open" until the answer, "yes" (in the agenda), "no", "doubt" (no agreement for the AI), "off" (called
        # off, corrected, asked again)
        self.asked: list[dict] = []
        self.spoke = self.silent = -HUSHED  # time.monotonic(): when Mingo last spoke first, and until when it must not
        self.question = ""  # the id of what it has just asked aloud
        self.hushes: list[date] = []  # the days it was told to be quiet
        self.looking = False  # an answer is being looked up
        self.offered: dict[str, float] = {}  # what it offered to do, and when (time.monotonic())


def _mic_taken(core) -> bool:
    """You are talking to Mingo with the microphone of the island, dictating, at a lesson, or Mingo is thinking or
    talking: the room waits. Not after «Hey Mingo»: it is the ear that hears the request (core.hear)."""
    return bool(core.recorder.active or core.voice_state and not core.by_ear or core.dictation.active or core.live_status()
                or core.speaker.speaking())


def _listen(core) -> str:
    """The ear open or closed, as «Ascolta sempre» says, and what there is to say about it. Never without its sign on
    the screen: no island, a film in full screen or a locked PC, and it waits."""
    from mingo.audio.ambient import Ambient  # inside: router.py, which loads this package, does not need the voice
    from mingo.audio.voices import Voices

    s, on = state(core), core.settings.job("always_listen")
    with s["switch"]:
        if s["room"] and not on:
            _shut(core)
            return "Non ascolto più. Si riaccende dalle impostazioni."
        if on and core.settings.job("chime_in"):
            Voices(None).model.start()  # 26 MB: the first «Hey Mingo» then already tells whose voice it is
        if s["room"] or not on:
            return ""
        if not core.ears.ready():
            core.ears.start_download()
            return f"Scarico la voce ({core.ears.model['size']}), poi comincio ad ascoltare."
        room = s["room"] = _Room()
        room.ear = Ambient(core.ears.transcribe, lambda: _mic_taken(core) or not core.sign_shown(),
                           lambda words, at: _heard(core, room, words, at), on_call=core.hear,
                           voices=Voices(lambda: core.settings.job("chime_in")))
        room.ear.start()
        return "Ti ascolto. Per smettere premi l'orecchio rosso."


def _shut(core) -> None:
    """The ear closes and all it heard is forgotten, with the questions nobody answered."""
    s = state(core)
    room, s["room"] = s["room"], None
    if room:
        room.ear.stop()
        with room.lock:
            if room.timer:
                room.timer.cancel()
            room.phrases.clear()
            room.event = None
            for q in room.asked:
                _close(core, q, "off")
        core.island_unask("offer")


def _heard(core, room: _Room, words: str, at: float) -> None:
    """A phrase said in the room. An appointment, or a new hour for the last one, is asked after a little calm, and so is
    one said again from scratch; one that is called off is not asked any more."""
    from . import overheard

    if _to_mingo(core, room, words):
        return
    with room.lock:
        room.phrases.append((at, words))
        while at - room.phrases[0][0] > WINDOW:
            room.phrases.popleft()
        said = [w for _, w in room.phrases]
    event, before, told = overheard.appointment(said), room.event, overheard.when_told(said)
    if event:
        room.event, room.told = event, None
        if told not in room.read:
            room.read.append(told)  # the rules have read this hour: the AI must not find it again, a bit different
        waiting = room.timer and room.timer.is_alive()
        if not before or not _same_hour(event, before) or not waiting and _from_scratch(room, event):
            _wait(core, room, CALM, time.monotonic())
    elif before and overheard.appointment(said[:-1]):  # without these last words it was still there: they called it off
        with room.lock:
            room.event = None
            for q in room.asked:
                if q["state"] == "open" and _same_hour(q["event"], before):
                    _close(core, q, "off")
    elif told and told not in room.read:
        room.told = told
        _wait(core, room, CALM, time.monotonic())
    _offer(core, room, words) or _chime_in(core, room, words)


def _wait(core, room: _Room, seconds: float, since: float) -> None:
    with room.lock:
        if room.timer:
            room.timer.cancel()
        room.timer = threading.Timer(seconds, _ask, (core, room, since))
        room.timer.daemon = True
        room.timer.start()


def _ask(core, room: _Room, since: float) -> None:
    """«Segno in agenda: Incontro, domani alle 17:00?», once they are quiet: for something still to come that is not in the
    agenda already, not asked yet or said again from scratch."""
    from mingo.audio.ambient import log_blind

    try:
        taken = _taken(core, room)
        if (taken or not room.ear.quiet) and time.monotonic() - since < PATIENCE * (1 + taken):
            return _wait(core, room, 1, since)
        told = room.told
        by_ai = bool(told) and _read_by_ai(core, room)
        event = room.event
        if not event or event["start"] <= datetime.now():
            return
        whole, seen = _from_scratch(room, event, told if by_ai else None), _seen(room, event)
        room.mark = time.monotonic()
        if seen and (not whole or seen["no"] > AGAIN):
            return
        old = seen or _corrected(room, event, whole)
        there = _in_agenda(core, event, old and old["saved"])
        # the AI looks once: not again when only the hour changes
        sure = there or by_ai or old and old["state"] != "doubt" or _agreed(core, room, event)
        while _taken(core, room) and time.monotonic() - since < PATIENCE * 2:  # somebody spoke to Mingo meanwhile
            time.sleep(1)
        with room.lock:
            if state(core)["room"] is not room or not room.event or not _same_hour(room.event, event) or _seen(room, event) is not seen:
                return  # turned off, called off or changed meanwhile: the new hour has its own wait
            q = {"id": uuid.uuid4().hex[:8], "event": {k: event[k] for k in ("title", "start", "end", "all_day", "remind")},
                 "at": time.time(), "saved": old and not seen and old["saved"], "news": None, "no": seen["no"] if seen else 0, "ai": by_ai,
                 "state": "yes" if there else "no" if old and old["state"] == "no" and not whole else "open" if sure else "doubt"}
            if there:
                q["saved"], q["event"]["title"] = there["id"], there["title"]
            elif old and _nameless(event):
                q["event"]["title"] = old["event"]["title"]
            if old:
                _close(core, old, "off")
            room.asked.append(q)
            if there:  # said, not asked: silence would look like not having heard
                core.island_say(f"È già in agenda: {there['title']}, {_when(agenda.stored(q['event']))}.")
            elif q["state"] == "open":
                _show(core, room, q)
    except Exception as exc:
        log_blind("overheard: not asked", exc)


def _read_by_ai(core, room: _Room) -> bool:
    """The AI reads the talk with an hour in it that the rules make nothing of; True when it finds an agreement (room.event). Not when
    the PC has other to do, nor after a few of its questions that did not get a «Sì»."""
    from mingo.engines.background import pc_is_busy

    from . import overheard

    told, room.told, llm = room.told, None, core.llm_if_ready()
    if not llm or not llm.status().get("chooses") or sum(q["ai"] and q["state"] != "yes" for q in room.asked) >= DOUBTS or pc_is_busy():
        return False
    with room.lock:
        said = [w for _, w in room.phrases]
    before = room.event
    try:
        found = overheard.read(llm, said)
    except (EngineUnavailable, OSError):
        return False
    if found != "open":  # a proposal is read again with its answer
        room.read.append(told)
    if not isinstance(found, dict) or room.event is not before or _seen(room, found):
        return False  # … or the rules saw one meanwhile
    room.event = found
    return True


def _taken(core, room: _Room) -> bool:
    """Is the island busy with what somebody asked Mingo («Spengo il PC?»)? The «sì» for that one would write this down instead."""
    view, shown = core.island_view(), core.island_question
    return view["kind"] in ("mic", "think") or view["kind"] == "ask" and shown["id"] not in [q["id"] for q in room.asked] \
        and context.wants_yes(f"{shown['text']} {shown['tail']}")


def _same_hour(a: dict, b: dict) -> bool:
    return abs(a["start"] - b["start"]) <= SAME


def _seen(room: _Room, event: dict) -> dict | None:
    return next((q for q in room.asked if q["state"] != "off" and _same_hour(q["event"], event)), None)


def _from_scratch(room: _Room, event: dict, told: tuple | None = None) -> bool:
    """Said whole after Mingo's last question, or after the answer to it: not only talked about again. told: the day and the hour
    of one the AI read."""
    from . import overheard

    with room.lock:
        said = [w for at, w in room.phrases if at > room.mark]
    if told:
        return overheard.when_told(said) == told
    again = overheard.appointment(said)
    return bool(again and _same_hour(again, event))


def _nameless(event: dict) -> bool:
    return event["title"].startswith("Incontro") and " con " not in event["title"]


def _corrected(room: _Room, event: dict, whole: bool) -> dict | None:
    """The appointment of a few minutes ago that this one corrects («anzi, facciamo alle sei»): the same thing or, when
    one of the two has no name (both, if this one is said from scratch), the same day or the same hour. With both
    different it is another appointment."""
    for q in reversed(room.asked):
        before = q["event"]
        near = before["start"].date() == event["start"].date() or before["start"].time() == event["start"].time()
        nameless = _nameless(before) + _nameless(event)
        same = near if nameless > whole else before["title"] == event["title"]
        if same and q["state"] in ("open", "yes", "no") and time.time() - q["at"] < 600:
            return q
    return None


def _in_agenda(core, event: dict, moving: str | None) -> dict | None:
    """What the agenda already has of this kind at that hour; for «ci vediamo alle cinque», anything beginning then."""
    def begins_then(e: dict) -> bool:
        return abs(agenda.start_of(e) - event["start"]) <= SAME

    # three months, always: to ask a calendar on the internet for that hour would tell it what was said in the room
    coming, _ok = _agenda(core).between(datetime.now(), datetime.now() + timedelta(days=90))
    there = [e for e in coming if agenda.start_of(e) < event["end"] and agenda.end_of(e) > event["start"]
             and not e.get("all_day") and (e["id"] != moving or begins_then(e))]
    same = agenda.matching(there, event["title"], date.today()) or \
        [e for e in there if (_nameless(event) or e["id"] == moving) and begins_then(e)]
    return same[0] if same else None


def _agreed(core, room: _Room, event: dict) -> dict | None:
    from . import overheard

    llm = core.llm_if_ready()
    with room.lock:
        said = [w for _, w in room.phrases]
    try:  # the small AI of the weak PCs mostly says no to everything (LocalLLM.status)
        return overheard.agreed(llm, said, event) if llm and llm.status().get("chooses") else event
    except (EngineUnavailable, OSError):  # no AI now: the rules alone
        return event


def _show(core, room: _Room, q: dict) -> None:
    """The question in the island, and among the news for who was not there: the same two buttons. Aloud too when the person
    is alone, and then «sì» or «no» is enough (_to_mingo)."""
    event, start = agenda.stored(q["event"]), q["event"]["start"]
    head, to = ("Sposto", "a ") if q["saved"] else ("Segno", "")
    text = f"{head} in agenda: {event['title']},"
    buttons = [btn("Sì", "overheard_yes", {"id": q["id"]}, style="primary"),
               btn("No", "overheard_no", {"id": q["id"]}) | {"quiet": True}]  # quiet: the menu does not open the chat
    day = say_date(start.date(), date.today())  # not «domani»: the news may be read tomorrow
    q["news"] = core.news.add("ear", f"{text} {to}{day} alle {start.hour}:{start.minute:02d}?", buttons, private=True)
    aloud = _alone(core, room)
    text, tail = core.sir(text) if aloud else text, f"{to}{_when(event)}?"
    core.island_ask(q["id"], text, tail, buttons, voice=aloud)
    if aloud:
        room.question, room.spoke = q["id"], time.monotonic()
        core.speaker.say(f"{text} {tail}")


def _close(core, q: dict, how: str) -> None:
    if q["state"] == "open":
        core.news.dismiss(q["news"])
        core.island_unask(q["id"])
    q["state"] = how


def _answered(core, id: str, how: str) -> dict | None:
    room = state(core)["room"]
    if room:
        with room.lock:
            for q in room.asked:
                if q["id"] == id and q["state"] == "open":
                    _close(core, q, how)
                    q["no"] += how == "no"
                    room.mark = time.monotonic()
                    return q
    return None


def act_overheard_yes(core, id: str) -> dict:
    """«Sì»: from here on it is an appointment like those asked for in words, with its calendar, notice and «Annulla»."""
    q = _answered(core, id, "yes")
    if not q:
        return reply("Questa domanda non c'è più.")
    if q["saved"] and _agenda(core).find(q["saved"]):
        event = agenda.stored(q["event"])
        return act_agenda_move_to(core, q["saved"], event["start"], event["end"])
    answer = _write_down(core, q["event"])
    q["saved"] = state(core)["agenda_last"]
    return answer


def act_overheard_no(core, id: str) -> dict:
    _answered(core, id, "no")
    return {"text": "", "blocks": [], "silent": True}


# ---- what Mingo says first ---------------------------------------------------------------------

def _alone(core, room: _Room) -> bool:
    """May Mingo speak first? Only with nobody else there, nor on the phone (two phrases of the last minute said to
    somebody), not after «zitto» and not over another voice."""
    from . import aloud

    now = time.monotonic()
    with room.lock:
        said = [w for at, w in room.phrases if now - at < 60]
    return room.ear.alone() is True and now > room.silent and not _mic_taken(core) and sum(map(aloud.to_someone, said)) < 2


def _to_mingo(core, room: _Room, words: str) -> bool:
    """Said to Mingo just after it spoke first: «sì» or «no» to what it asked, «zitto»."""
    from . import aloud

    if time.monotonic() - room.spoke > REPLY:
        return False
    if aloud.HUSH.search(words):
        _hush(core, room)
        return True
    yes, no = context.AGREES.fullmatch(words), context.REFUSES.fullmatch(words)
    if not room.question or not (yes or no):
        return False  # anything else is not an answer, and never an order
    asked, room.question = room.question, ""
    threading.Thread(target=core.island_press, args=(asked, 0 if yes else 1), name="room-answer", daemon=True).start()
    return True


def _hush(core, room: _Room) -> None:
    """«Zitto», «non ce l'avevo con te»: nothing said first for an hour; the second time in a day, how to turn it off."""
    core.speaker.stop()
    if room.question:
        core.act("overheard_no", {"id": room.question})
        core.island_unask(room.question)
    room.question, room.spoke, room.silent = "", -HUSHED, time.monotonic() + HUSHED
    room.hushes.append(date.today())
    if room.hushes.count(date.today()) > 1 and core.settings.job("chime_in"):
        core.island_ask("chime_in", "Vuoi che non parli più per primo?", "Si riaccende dalle impostazioni.",
                        [btn("Sì", "chime_in", {"on": False}, style="primary"), btn("No", "chime_in", {"on": True})])
    else:
        core.island_say(core.sir("Scusa. Per un'ora parlo solo se mi chiami."))


def act_chime_in(core, on: bool) -> dict:
    core.set_setting("chime_in", on)
    return reply("Va bene, continuo a rispondere alle domande che fai ad alta voce." if on else
                 "Va bene, rispondo solo se mi chiami.", kind="ok")


def _offer(core, room: _Room, words: str) -> bool:
    """A trouble of the PC, or a thing not to forget, said while busy with something else: Mingo offers to see to it, only
    written, so also with other people there. Once an hour for the same thing, never over another question. True when the
    phrase is one of these, offered or not."""
    from mingo.understanding import router

    from . import aloud, overheard

    asked, trouble = None if overheard.appointment([words]) else aloud.to_remember(words), aloud.complaint(words)
    if asked:
        if not everyday.parse_reminder(asked):  # no day, or only «oggi»: Mingo says when
            when = "oggi alle 18" if datetime.now().hour < 17 else "domani alle 9"
            asked = f"{when} {re.sub(r'(?i)oggi|stamattina', '', asked)}"
        due, thing = everyday.parse_reminder(asked) or (None, "")
        text, tail = core.sir(f"Ti ricordo: {thing},"), due and f"{_when({'start': due.isoformat()})}?"
        do = Intent("reminder", {"text": asked})
    elif trouble:
        do = router.route(trouble)
        thing = do and do.name in LOOKS and f"{do.name} {do.args}"
        text, tail = f"«{words}»", core.sir("Vuoi che lo cerchi io?" if do and "query" in do.args else "Vuoi che ci guardi io?")
    else:
        return False
    now = time.monotonic()
    if not thing or now < room.silent or now - room.offered.get(thing, -HUSHED) < HUSHED \
            or core.island_view()["kind"] in ("ask", "say", "mic", "think"):
        return True
    room.offered[thing] = now
    alone = _alone(core, room)
    core.island_ask("offer", text, tail, [btn("Sì", "meant", {"name": do.name, "args": do.args}, style="primary"),
                                          btn("No", "overheard_no", {"id": "offer"}) | {"quiet": True}], voice=alone)
    if alone:  # «sì» said aloud is enough
        room.question, room.spoke = "offer", now
    return True


def _chime_in(core, room: _Room, words: str) -> None:
    """A question said to nobody by who is alone gets its answer, for who wants it: one a minute at most."""
    from . import aloud

    if not core.settings.job("chime_in") or room.looking or time.monotonic() - room.spoke < OFTEN or not _alone(core, room):
        return
    text = aloud.question(words)
    if text:
        room.looking = True
        threading.Thread(target=_answer_aloud, args=(core, room, text), name="chime-in", daemon=True).start()


def _answer_aloud(core, room: _Room, text: str) -> None:
    from mingo.audio.ambient import log_blind

    try:
        answer = _from_here(core, text) or _from_internet(core, text)
        end = time.monotonic() + PATIENCE / 3
        while answer and not room.ear.quiet and time.monotonic() < end:
            time.sleep(0.1)  # never over who is speaking
        if answer and room.ear.quiet and state(core)["room"] is room and _alone(core, room):
            room.spoke = time.monotonic()
            core.say_aloud(answer["text"], answer["kind"], answer["blocks"])
    except Exception as exc:
        log_blind("aloud: not answered", exc)
    finally:
        room.looking = False


def _from_here(core, text: str) -> dict | None:
    """What Mingo knows without looking it up on the internet: the time, a date, a sum, the weather."""
    known = {"time": do_time, "date": do_date, "countdown": do_countdown, "calc": do_calc, "convert": do_convert, "weather": do_weather}
    intent = rule_everyday(text, normalize(text), text, text)
    answer = known[intent.name](core, **intent.args) if intent and intent.name in known else None
    return answer if answer and not answer.get("ask") and answer["kind"] != "warn" else None


def _from_internet(core, text: str) -> dict | None:
    """The answer of the pages found, only to a question that is general for the rules and for the local AI, and only when
    the AI finds it there. The question is in the island while it is looked for: it is all that leaves the PC."""
    from . import aloud

    llm = core.llm_if_ready()
    if not core.settings.job("web_answers") or not aloud.for_everybody(text) or not llm or not llm.status().get("chooses") \
            or not aloud.general(llm, text):
        return None
    core.island_say(f"Cerco: {text}", seconds=30)
    shown, found = core.island_message, None
    try:
        found = web_answer(core, text, sure=True)
    finally:
        if not found and core.island_message is shown:
            core.island_message = None
    return found


def _forget(core, room: _Room) -> None:
    """Every minute: the words older than the window, and the questions whose hour has come."""
    with room.lock:
        while room.phrases and time.monotonic() - room.phrases[0][0] > WINDOW:
            room.phrases.popleft()
        if not room.phrases:
            room.event = None
        for q in [q for q in room.asked if q["event"]["start"] <= datetime.now()]:
            _close(core, q, "off")
            room.asked.remove(q)


def job_agenda(core) -> None:
    # every minute: what waits to go to the connected calendar, its next days read again (every 10 minutes), and
    # the notices due
    s, ag = state(core), _agenda(core)
    said = _listen(core)
    if s["room"]:
        if said:  # its recogniser has just arrived
            core.island_say(said)
        _forget(core, s["room"])
    connected = calendar_status(core)["connected"]
    if s.get("was_connected") and not connected and not calendar_status(core)["connecting"]:
        core.news.add("cloud", "Il calendario del telefono si è scollegato: ricollegalo dalle impostazioni.",
                      [{"label": "Ricollega", "action": "calendar_connect", "args": {}, "style": "primary"}], key="calendar_off")
    s["was_connected"] = connected
    try:
        ag.sync()
    except NotConnected:
        pass
    today = date.today()
    for event in ag.notices():
        body = f"{event['title']}: {_when(event, today)}"
        core.notify("Agenda", body)
        core.events.push({"type": "reminder", "text": f"Agenda: {body}"})
        if core.settings.speak_replies:
            core.speaker.say(f"Promemoria. {body}")


# ---- a new file with your words ------------------------------------------------

def _fill_info(core, content: str):
    """What Mingo puts where you asked it to ("la temperatura scrivicela tu"): (end of your sentence, whole one)."""
    now = datetime.now()

    def info(topic: str, sentence: str):
        if topic == "weather":
            city = compose.city_in(content) or core.settings.city
            t = temperature(core, city) if city else None  # same package: a direct call, core.tool is for other packages
            if t is None:
                return None
            return f"di {t} °C", f"A {city} ci sono {t} °C"
        if topic == "time":
            return f"le {now.hour}:{now.minute:02d}", f"Sono le {now.hour}:{now.minute:02d}"
        if topic == "date":
            day = everyday.say_date(now.date(), now.date()).replace("oggi, ", "")
            return f"{day} {now.year}", f"Oggi è {day} {now.year}"
        if core.llm.status()["state"] in ("ready", "running"):  # anything else: a short answer of the AI
            answer = core.llm.chat("Rispondi in poche parole, solo l'informazione chiesta, senza commenti. /no_think",
                                   sentence, max_tokens=60, temperature=0.2).strip()
            return (answer, answer) if answer else None
        return None
    return info


def do_create_file(core, name: str, ext: str = ".txt", folder: str = "Desktop", content: str = "") -> dict:
    """«Crea un file sul desktop chiamato test e dentro scrivi …»: your words as dictated, what you asked Mingo
    to add filled in."""
    folder = folder if folder in user_folders() else "Desktop"
    place = user_folders()[folder]
    place.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*]', "", name).strip(" .") or "Nota di Mingo"
    path, n = place / f"{safe}{ext}", 2
    while path.exists():  # never over a file you already have
        path, n = place / f"{safe} ({n}){ext}", n + 1
    text, filled = compose.fill(content, _fill_info(core, content)) if content else ("", [])
    if ext == ".docx":  # «crea un file word»: a real Word file, Word opens it
        from mingo.tools import docfix

        path.write_bytes(docfix.minimal_docx(text.splitlines() or [""]))
    else:
        path.write_text(text + ("\n" if text else ""), encoding="utf-8")
    added = f" Ho aggiunto io: {'; '.join(filled)}." if filled else ""
    preview = {"type": "list", "items": [{"title": text[:300] or "(vuoto)", "subtitle": str(path)}]}
    return reply(f"Ho creato «{path.name}» in {folder}.{added}", preview,
                 {"type": "buttons", "buttons": [btn("Apri", "open_file", {"path": str(path)}, style="primary"),
                                                 btn("Mostra", "open_location", {"path": str(path)})]}, kind="ok")


# ---- the web --------------------------------------------------------------------

def do_web_search(core, query: str) -> dict:
    # «cerca su google "fotosintesi"»: quotes around all the words only say where they start (as for «scrivi»); for
    # Google they would mean «this exact phrase». «"fotosintesi" pdf» keeps them
    quoted = re.fullmatch(r"\s*[«\"“]([^«»\"“”]+)[»\"”]\s*", query)
    query = quoted.group(1).strip() if quoted else query
    try:
        found = web_answer(core, query, as_said=True)  # the answer here, in the chat
    except OSError:  # the search did not answer (no internet, too many searches): the browser, as before
        found = None
    if found:
        return found
    engine = browser.engine_for(core.settings.search_engine)
    browser.open_in_browser(browser.search_url(query, engine))
    return reply(f"Ho cercato «{query}» su {browser.ENGINES[engine][0]}, nel tuo browser.", kind="ok")


def act_web_search_for(core, query: str) -> dict:
    return do_web_search(core, query)


def do_open_site(core, url: str) -> dict:
    verdict = security.check_url(url)
    if verdict["level"] == "pericolo":
        return reply("Mi sono fermato: questo sito sembra una truffa.", url_block(verdict),
                     {"type": "buttons", "buttons": [btn("Aprilo lo stesso", "open_url", {"url": url, "force": True}, style="danger",
                                                         confirm="Sei sicuro? Non inserire password o dati della carta.")]}, kind="error")
    browser.open_in_browser(browser.normalize_url(url))
    extra = url_block(verdict) if verdict["level"] == "attenzione" else None
    return reply(f"Ho aperto {verdict['host']}.", extra, kind="ok" if not extra else "warn")


def do_read_page(core, url: str) -> dict:
    from mingo.tools import writing  # inside: it loads the AI's modules, which router.py does not need

    verdict = security.check_url(url)
    if verdict["level"] == "pericolo":
        return reply("Non apro questa pagina: sembra una truffa.", url_block(verdict), kind="error")
    title, text = browser.fetch_text(browser.normalize_url(url))
    if len(text) < 200:
        return reply("Non riesco a leggere il contenuto di questa pagina (forse richiede di accedere o usa troppi effetti).", kind="warn")
    summary = core.llm.chat(writing.PROMPTS["riassumi"] + " /no_think", text[:9000], max_tokens=500)
    return reply(f"**{title or verdict['host']}** in breve:\n\n{summary}",
                 {"type": "buttons", "buttons": [btn("Apri la pagina", "open_url", {"url": url}),
                                                 btn("Salva il riassunto", "save_note", {"title": title or verdict["host"], "text": summary + f"\n\nFonte: {url}"})]})
