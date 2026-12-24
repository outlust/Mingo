"""Quotidiano: ora, date, meteo, promemoria, calcoli, file nuovi e il web. Leggi README.md."""
import re
from datetime import date, datetime

from mingo.core.answer import btn, reply, url_block
from mingo.core.config import user_folders
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.tools import browser, security

from . import compose, everyday

NAME = "everyday"
TITLE = "Quotidiano"
EXAMPLES = ["che ore sono", "che tempo fa domani a Milano", "ricordami tra 10 minuti di togliere la pasta",
            "quanto fa il 20% di 350", "crea un file sul desktop chiamato spesa e dentro scrivi latte e pane"]
SETTINGS = {}  # the city is a text, not a yes/no: it stays in Settings.city
JOBS = {}
USES = []
# what the AI reads of these actions (mingo/understanding/catalog.py): without them it could not pick them
SKILLS = [{"id": "set_city", "does": "cambiare la città del meteo, quando la persona dice dove abita o quale città usare per le previsioni d'ora in poi; in arg la città", "arg": "city"},
          {"id": "reminders_cancel", "does": "cancellare o togliere un promemoria, una sveglia o un timer già messo; in arg tutta la richiesta", "arg": "text"},
          {"id": "read_page", "does": "riassumere una pagina internet di cui la richiesta dà il link; in arg il link",
           "arg": "url"}]


def temperature(core, city: str) -> int | None:
    """The temperature now in a city, in °C; None when the forecast cannot be read (no internet, unknown city)."""
    try:
        return round(state(core)["weather"].forecast(city)["current"]["temperature_2m"])
    except (everyday.WeatherError, KeyError, TypeError, ValueError):
        return None


TOOLS = {"meteo": temperature}


def state(core) -> dict:
    """This package's things in core.state: the weather cache and the reminders, made the first time they serve."""
    if NAME not in core.state:
        core.state[NAME] = {"weather": everyday.Weather(),
                            "reminders": everyday.Reminders(lambda text, late: _on_reminder(core, text, late))}
    return core.state[NAME]


def start(core) -> None:
    """When Mingo starts: the reminders begin to ring (also those due while Mingo was off)."""
    state(core)["reminders"].start()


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


def rule_everyday(raw, n, said, original):
    """Time, dates, weather, timers, sums: questions from everyday life, not about the PC."""
    if re.match(r"(?:mingo,?\s+)?(trova|trovami|cerca|cercami|apri|aprimi|dove)\b", n):
        return None  # "trova la foto della pioggia" is a file search
    if re.search(r"\b(quali|che|quanti) (promemoria|timer|sveglie)\b|\bi miei promemoria\b", n):
        return Intent("reminders_list")
    if re.search(r"\b(annulla|cancella|togli|ferma|elimina)\b.*\b(promemoria|timer|sveglia|sveglie)\b", n):
        return Intent("reminders_cancel", {"text": raw})
    if (re.search(r"\b(ricorda|ricordami|ricordamelo|avvisami|svegliami|dimmi di|chiamami|fammi ricordare)\b|\b(?:mi|me lo|me la) ricordi\b", n) or re.search(r"\b(timer|sveglia|promemoria)\b", n)) \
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
                 r"quanti gradi (?:ci sono|fa|fara|faranno))\b", n):
        return Intent("weather", {"text": raw})
    if re.search(r"\bfara (domani|oggi|stasera|dopodomani|nel weekend|questo weekend)\b", n) and everyday.find_city(raw):
        return Intent("weather", {"text": raw})  # "(che) tempo farà domani a Milano", even if "tempo" was misheard
    if re.search(r"\bche or[ae]\b.*\b(sono|e|è)\b|\bche ora\b|\bl['’ ]?ora esatta\b|\b(?:dimmi|mi dici|sai) l['’ ]?ora\b", n) \
            or re.fullmatch(r"(?:l['’ ]?)?or[ae]\s*\??|orario\s*\??", n):  # «ore?», «ora?»
        return Intent("time")
    if re.search(r"\b(quanti giorni|quante settimane|quanto) manca(no)?\b", n) and everyday.find_date(raw, date.today()):
        return Intent("countdown", {"text": raw})
    if re.search(r"\b(che giorno|che data|in che giorno|giorno della settimana|di che giorno|che settimana|"
                 r"(?:che giorno|quando) cade|quanti ne abbiamo|oggi e (?:lunedi|martedi|mercoledi|giovedi|venerdi|sabato|domenica))\b", n) or re.fullmatch(r"(?:giorno|data|data di oggi|oggi che giorno)\s*\??", n):
        return Intent("date", {"text": raw})
    if re.search(r"\b(quanto fa|quanto fanno|calcola|calcolami|radice quadrata)\b|\d\s*(%|per ?cento)\s*(di|su)\b|"
                 r"^\s*\d[\d.,]*\s*(\+|-|\*|x|per|diviso|piu|meno)\s*\d", n) and everyday.calculate(raw):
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


def rule_web_search(raw, n, said, original):
    m = re.search(r"\b(?:cerca|cercami|trova|trovami)\s+(?:su internet|online|sul web|in rete|su google|in internet)\s+(.+)", raw, re.I) \
        or re.search(r"\b(?:cerca|cercami)\s+(.+?)\s+(?:su internet|online|sul web|in rete|su google)\s*$", raw, re.I) \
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
    city = re.sub(r"^\W*(?:(?:io|abito|vivo|risiedo|sto|sono|la mia (?:citta|città) (?:e|è))\s+)*(?:(?:a|ad|in|di|da)\s+)?", "",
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


def do_reminder(core, text: str) -> dict:
    parsed = everyday.parse_reminder(text)
    if not parsed:
        return reply("Non ho capito quando: prova «ricordami tra 10 minuti di …», «timer di 5 minuti» o «alle 15 ricordami …».")
    due, what = parsed
    daily = bool(everyday.DAILY.search(text))
    item = state(core)["reminders"].add(due, what, daily)
    minutes = max(1, round((due - datetime.now()).total_seconds() / 60))
    when = f"alle {due.hour}:{due.minute:02d}"
    if daily:
        when = f"tutti i giorni {when}"
    elif due.date() != datetime.now().date():
        when = f"{everyday.say_date(due.date(), datetime.now().date())} {when}"
    left = f"tra {minutes} minuti" if minutes < 120 else f"tra circa {round(minutes / 60)} ore"
    text = (f"Ok, {when} ({left}) ti ricordo: {what}." if what
            else f"Timer partito: suono {when} ({left}).")
    return reply(text, {"type": "buttons", "buttons": [btn("Annulla", "reminder_cancel", {"id": item["id"]})]}, kind="ok")


def do_reminders_list(core) -> dict:
    items = state(core)["reminders"].pending()
    if not items:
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
    ok = state(core)["reminders"].cancel(id)
    return reply("Annullato." if ok else "Questo promemoria non c'è più.", kind="ok" if ok else "info")


def _on_reminder(core, text: str, late: bool) -> None:
    title = "Promemoria" if text else "Timer finito"
    body = (text[0].upper() + text[1:]) if text else "Il tempo è scaduto."
    if late:
        body += " (mentre Mingo era spento)"
    core.notify(title, body)
    core.events.push({"type": "reminder", "text": f"{title}: {body}"})
    if core.settings.speak_replies:
        core.speaker.say(f"{title}. {body}")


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
    engine = browser.engine_for(core.settings.search_engine)
    browser.open_in_browser(browser.search_url(query, engine))
    return reply(f"Ho cercato «{query}» su {browser.ENGINES[engine][0]}, nel tuo browser.", kind="ok")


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
