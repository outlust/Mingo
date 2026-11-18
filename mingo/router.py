import re
from dataclasses import dataclass, field  # unused, but heard._vocab() reads their words: removing it changes heard
from datetime import date

from mingo.intent import Intent  # re-exported: router.Intent keeps working
from mingo.memory import normalize
from mingo.tools import everyday

URL_RE = re.compile(
    r"(https?://[^\s<>\"']+|www\.[^\s<>\"']+|\b(?:[a-z0-9-]+\.)+(?:it|com|net|org|eu|info|io|me|ly|co|de|fr|es|uk|xyz|top|zip|mov|click|app|shop|online|site|store)\b[^\s<>\"']*)",
    re.I,
)
PATH_RE = re.compile(r"([a-zA-Z]:[\\/][^\n\"']*|\\\\[^\n\"']+|~[\\/][^\n\"']*|/[^\s\"'][^\n\"']*)")

FOLDER_WORDS = {
    "download": "Download", "downloads": "Download", "scaricati": "Download", "scaricamenti": "Download",
    "desktop": "Desktop", "scrivania": "Desktop",
    "documenti": "Documenti", "documents": "Documenti",
    "immagini": "Immagini", "foto": "Immagini", "pictures": "Immagini",
    "musica": "Musica", "video": "Video",
}
EVERYDAY_FOLDERS = ["Download", "Desktop", "Documenti"]
# a thing that is a file: "mi serve il pdf della banca" is a file, "mi serve una mano" is not
FILE_WORDS = re.compile(r"\b(file|pdf|doc|docx|excel|word|foto|fotografi|immagin|scansion|document|bollett|fattur|"
                        r"contratt|ricevut|scontrin|garanzi|cedolin|busta paga|curriculum|cv|passaporto|carta d|"
                        r"patente|certificat|preventiv|tesina|tesi|relazione|presentazion|slide|video|cartella|"
                        r"modulo|estratto conto|referto|ricetta medica|biglietto|prenotazion|assicurazion|f24|730|isee|multa|multe|"
                        r"verbale|verbali|appunti|libretto|polizza|mutuo|bonifico|ricevute)")

LLM_INTENTS = [
    "find_file", "where_is", "web_search", "duplicates", "organize", "space", "performance",
    "close_program", "write", "recall", "remember_fact", "check_downloads", "pc_security", "help",
    "time", "date", "countdown", "weather", "reminder", "calc", "convert",
    "live_start", "live_stop", "live_summary", "quiz_start", "explain", "doc_correct", "doc_outline", "remember_place",
    "create_file", "fix_pc",
    "chat",
]
# Everyday questions: their handlers read the whole sentence (dates, places, numbers...).
EVERYDAY_INTENTS = {"time", "date", "countdown", "weather", "reminder", "calc", "convert"}


def find_folder_word(text: str) -> str | None:
    for word in re.findall(r"\w+", normalize(text)):
        if word in FOLDER_WORDS:
            return FOLDER_WORDS[word]
    return None


def organize_args(text: str, everything: bool = False) -> dict:
    """One folder -> {"folder"}; several ("download, desktop e documenti") -> {"folders"};
    none named -> Download, or the everyday folders when the user asked for everything."""
    found = []
    for word in re.findall(r"\w+", normalize(text)):
        label = FOLDER_WORDS.get(word)
        if label and label not in found:
            found.append(label)
    if len(found) > 1:
        return {"folders": found}
    if found:
        return {"folder": found[0]}
    return {"folders": list(EVERYDAY_FOLDERS)} if everything else {"folder": "Download"}


def _after(pattern: str, text: str) -> str:
    m = re.search(pattern, text, re.I)
    return text[m.end():].strip(" :,.?!\"'«»") if m else ""


def route_study(raw: str, n: str) -> Intent | None:
    """Lessons, meetings and oral exams: live transcription, summary, questions, difficult words."""
    events = (r"(lezione|lezioni|riunione|conferenza|call|videochiamata|webinar|interrogazione|seminario|incontro|"
              r"corso|video|audio del pc|dal vivo|in diretta)")
    if re.search(r"\b(ferma|fermati|stoppa|termina|basta|chiudi|smetti|finisci)\b.*\b(trascrizione|trascrivere|registrazione|"
                 r"ascolto|ascoltare|lezione|riunione)\b", n):
        return Intent("live_stop")
    if re.search(r"\b(riassunto|riassumi|riassumimi|punti chiave|sintesi)\b.*\b(lezione|riunione|conferenza|trascrizione|"
                 r"call|incontro|seminario)\b", n) and not re.match(r"[^:]{0,40}:\s*\S", raw):  # "riassumi: <text>"
        return Intent("live_summary")
    if re.search(rf"\b(trascrivi|trascrivimi|trascrivere|ascolta|registra|prendi appunti|prendimi appunti)\b.*\b{events}\b", n) \
            or re.search(r"\b(avvia|inizia|attiva|fai partire|parti con) (la )?trascrizione\b|^trascrivi( dal vivo)?[.!]?$", n):
        return Intent("live_start", {"text": raw})
    if re.search(r"\binterrogami\b|\bfammi (delle |qualche |un paio di |alcune |una )?domand[ae]\b|\bsimula(mi)? (un |una |l |l')?"
                 r"interrogazione\b|\bsimula(?:mi)? un'?interrogazione\b|\bmettimi alla prova\b", n):
        return Intent("quiz_start")
    m = re.match(r"(?:mingo,?\s+)?(?:cosa|che cosa|che) (?:vuol dire|vuole dire|significa)\s+(.+?)[?.!]*$", raw, re.I) \
        or re.match(r"(?:mingo,?\s+)?(?:spiegami|mi spieghi|spiega)\s+(?:cos['’ ]?(?:e|è)\s+|cosa (?:e|è)\s+|cosa (?:vuol dire|significa)\s+|"
                    r"il significato di\s+|la parola\s+)(.+?)[?.!]*$", raw, re.I)
    if m:
        return Intent("explain", {"term": m.group(1).strip(" «»\"'")})
    return None


OPEN_DOC = r"(?:il |la |questo |quel |questa |quella |sul |nel |l )?(?:file|documento|doc|testo|word|pagina|relazione|tesina)"
HERE = r"(?: (?:aperto|aperta|che ho aperto|che sto scrivendo|su cui (?:sto lavorando|lavoro)|attuale|di word|in word|qui|davanti))"


def route_documents(raw: str, n: str) -> Intent | None:
    """The document you are working on: correct it, turn the notes into study notes, correct while you write."""
    n = re.sub(r"[,.!?;]", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    if re.search(r"\b(ferma|fermati|basta|stop|smetti|termina|spegni|disattiva|togli)\b.*\bcorre(zione|ggere|ggermi)\b", n):
        return Intent("doc_live_stop")
    if re.search(r"\bcorrezion[ei] (live|dal vivo|in diretta|automatica|mentre scrivo)\b|"
                 r"\bcorreggi(mi)?\b.*\b(mentre scrivo|mentre sto scrivendo|dal vivo|in diretta|live)\b|"
                 r"\b(attiva|avvia|accendi) (la )?correzione\b", n):
        return Intent("doc_work", {"mode": "live"})
    if re.search(r"\bschematizz|\b(fai|fammi|crea|prepara) (lo |uno )?schema (del|dei|degli|della|di) (?:questo |quel |mio |miei )?"
                 r"(documento|file|appunti|testo|tesina|relazione)|"
                 r"\b(sistema|sistemami|ordina|riordina|metti in ordine|trasforma|riscrivi|sistemare)\b.*\bappunti\b|"
                 r"\bappunti (in ordine|da studiare|per studiare)\b", n):
        return Intent("doc_work", {"mode": "outline"})
    if re.fullmatch(rf"(?:mingo )?(?:correggi|correggimi|controlla gli errori (?:del|nel|di)|rileggi) {OPEN_DOC}{HERE}?(?: per favore)?", n) \
            or re.fullmatch(r"(?:mingo )?(?:correggi|correggimi|rileggi) (?:questo|quello che (?:ho|sto) scritt\w*|cio che ho scritto|"
                            r"il mio testo|tutto)(?: per favore)?", n):
        return Intent("doc_work", {"mode": "correct"})
    return None


def route_everyday(raw: str, n: str) -> Intent | None:
    """Time, dates, weather, timers, sums: questions from everyday life, not about the PC."""
    if re.match(r"(?:mingo,?\s+)?(trova|trovami|cerca|cercami|apri|aprimi|dove)\b", n):
        return None  # "trova la foto della pioggia" is a file search
    if re.search(r"\b(quali|che|quanti) (promemoria|timer|sveglie)\b|\bi miei promemoria\b", n):
        return Intent("reminders_list")
    if re.search(r"\b(annulla|cancella|togli|ferma|elimina)\b.*\b(promemoria|timer|sveglia|sveglie)\b", n):
        return Intent("reminders_cancel")
    if (re.search(r"\b(ricorda|ricordami|ricordamelo|avvisami|svegliami)\b", n) or re.search(r"\b(timer|sveglia|promemoria)\b", n)) \
            and everyday.parse_reminder(raw):
        return Intent("reminder", {"text": raw})
    m = re.search(r"\b(?:abito|vivo|risiedo|sto)\s+(?:a|ad|in)\s+(.+)$|\bla mia citta (?:e|è)\s+(.+)$", raw, re.I)
    if m:
        return Intent("set_city", {"city": (m.group(1) or m.group(2)).strip(" .!?")})
    if re.search(r"\b(meteo|che tempo|tempo fara|tempo fa oggi|previsioni|piove|piovera|pioggia|nevica|nevichera|ombrello|"
                 r"fa (?:freddo|caldo) (?:fuori|oggi|domani|stasera|a)|temperatura (?:fuori|oggi|domani|a|di))\b", n):
        return Intent("weather", {"text": raw})
    if re.search(r"\bfara (domani|oggi|stasera|dopodomani|nel weekend|questo weekend)\b", n) and everyday.find_city(raw):
        return Intent("weather", {"text": raw})  # "(che) tempo farà domani a Milano", even if "tempo" was misheard
    if re.search(r"\bche or[ae]\b.*\b(sono|e|è)\b|\bche ora\b|\bl['’ ]?ora esatta\b|\b(?:dimmi|mi dici|sai) l['’ ]?ora\b", n) \
            or re.fullmatch(r"(?:l['’ ]?)?or[ae]\s*\??|orario\s*\??", n):  # «ore?», «ora?»
        return Intent("time")
    if re.search(r"\b(quanti giorni|quante settimane|quanto) manca(no)?\b", n) and everyday.find_date(raw, date.today()):
        return Intent("countdown", {"text": raw})
    if re.search(r"\b(che giorno|che data|in che giorno|giorno della settimana|di che giorno|che settimana|"
                 r"(?:che giorno|quando) cade)\b", n) or re.fullmatch(r"(?:giorno|data|data di oggi|oggi che giorno)\s*\??", n):
        return Intent("date", {"text": raw})
    if re.search(r"\b(quanto fa|quanto fanno|calcola|calcolami|radice quadrata)\b|\d\s*(%|per ?cento)\s*(di|su)\b|"
                 r"^\s*\d[\d.,]*\s*(\+|-|\*|x|per|diviso|piu|meno)\s*\d", n) and everyday.calculate(raw):
        return Intent("calc", {"text": raw})
    if re.search(r"\b(converti|quanti|quante|quanto|in)\b", n) and everyday.convert(raw):
        return Intent("convert", {"text": raw})
    return None


# The words that start Mingo's commands: a misheard or mistyped one ("cetca", "ordinie") is corrected.
COMMAND_WORDS = {
    "cerca", "cercami", "trova", "trovami", "metti", "ordine", "ordina", "riordina", "sistema", "cartella",
    "ricordami", "ricordati", "avvisami", "svegliami", "controlla", "correggi", "libera", "chiudi", "tempo",
    "meteo", "quanto", "quanti", "giorni", "mancano", "internet", "promemoria", "documenti", "download",
    # the words that tell what is asked, measured on 10 000 requests with typos (packaging/intent_corpus.py)
    "scaricati", "scansiona", "duplicati", "doppioni", "trascrizione", "trascrivi", "registra", "lezione",
    "riunione", "documento", "aperto", "schema", "giorno", "settimana", "natale", "pasqua", "capodanno",
    "chilometri", "pollici", "centimetri", "diviso", "significa", "spiegami", "antivirus", "protetto",
    "computer", "lentissimo", "spazio", "pulizia", "segnati", "memorizza", "interrogami", "domande",
    "buongiorno", "buonasera", "grazie", "ritrovami", "recuperami", "mostrami", "chiudimi", "termina",
    "organizza", "desktop", "scrivania", "verifica", "firewall", "sicurezza", "riassumi", "riassunto",
    "converti", "calcola", "svegliami", "aspetta", "qualche", "ricorda", "ringrazio", "google", "online", "minuti",
    "pulisci", "sistemami", "nevica", "piove", "perfetto", "simula", "interrogazione", "sintesi", "chiave", "pesanti",
    "rallenta", "velocizza", "googla", "ricordi", "salvato", "registrare", "trascrivere", "smetti", "vedere",
    "cercare", "mettimi", "attivo", "acceso",
}
# polite words around a request: they change nothing of what is asked
POLITE_START = re.compile(r"^\s*(?:(?:ehi|ciao|ok|okay|allora|senti|scusa|scusami|dai|per favore|perfavore|mingo)[,!]?\s+)+",
                          re.I)
POLITE_END = re.compile(r"(?:[,]?\s+(?:per favore|perfavore|per piacere|grazie(?: mille| tante)?|please|subito|"
                        r"mingo|dai|ok))+\s*[.!?]*\s*$|\s*[!.]+\s*$", re.I)


POLITE_WORDS = ("favore", "piacere", "please", "grazie", "subito")


def _polite_tail(text: str) -> str:
    """Also polite words typed in a hurry at the end: «per faovre», «pelase», «subtio»."""
    from mingo.tools.finder import close

    words = text.rstrip(" !.?").split()
    while words and any(close(re.sub(r"\W", "", words[-1].lower()), p) for p in POLITE_WORDS) and len(words) > 2:
        words.pop()
        if words and words[-1].lower() == "per":
            words.pop()
    tail = text.rstrip()[len(text.rstrip(" !.?")):]
    return " ".join(words) + (tail if "?" in tail else "")


def polite(text: str) -> str:
    """«Mingo, per favore chiudi spotify grazie!» -> «chiudi spotify». Never empties a request that is only
    politeness («grazie», «ciao mingo»)."""
    core = _polite_tail(POLITE_END.sub("", POLITE_START.sub("", text)).strip())
    return core if len(core.split()) >= 2 or (core and core.lower() not in ("mingo",) and core != text.strip()
                                              and len(core) > 3) else text


def _edits(a: str, b: str) -> int:
    from mingo.tools.finder import _distance

    return _distance(a, b)


def _italian_word(word: str) -> bool:
    from mingo.tools import italian

    return italian.known(word) if italian._hunspell() else False


def fix_command_words(text: str) -> str:
    """Heard or typed a bit wrong: 'Cetca su internet' -> 'Cerca su internet', 'I corda mi tra...' -> 'Ricordami tra...'.
    Only the first words are touched, where the command is; the rest (names, notes) stays as said."""
    text = re.sub(r"^(\W*)(?:[ie] ?|ri ?)corda ?(mi|ti)\b", r"\1ricorda\2", text, flags=re.I)
    words = text.split(" ")
    for i, w in enumerate(words[:5]):
        core = re.sub(r"\W", "", w).lower()
        if len(core) < 5 or core in COMMAND_WORDS or not core.isalpha() or (i and w[:1].isupper()):  # a name
            continue
        if _italian_word(core):
            continue  # a right word is not a typo of a command: "mettimi alla prova" is not "trova"
        near = [c for c in COMMAND_WORDS if abs(len(c) - len(core)) <= 1 and everyday_close(core, c)]
        # the closest one: "ricoradmi" is "ricordami", not "ricordati" (measured: the first close word was taken)
        match = min(near, key=lambda c: (_edits(core, c), c)) if near else None
        if match and not (len(match) == len(core) and match[:-1] == core[:-1]):  # giorno/giorni: both real words
            words[i] = w.lower().replace(core, match)
    return " ".join(words)


def everyday_close(a: str, b: str) -> bool:
    from mingo.tools.finder import close
    return close(a, b)


ORDINALS = {"primo": 1, "prima": 1, "1": 1, "secondo": 2, "seconda": 2, "2": 2, "terzo": 3, "terza": 3, "3": 3,
            "quarto": 4, "quarta": 4, "4": 4, "quinto": 5, "quinta": 5, "5": 5, "ultimo": -1, "ultima": -1}


def route_followup(text: str, shown: int) -> Intent | None:
    """What follows a list of files, as people say it: «aprilo», «apri il secondo», «fammi vedere dov'è»."""
    n = normalize(text)
    where = bool(re.search(r"\b(dov['e ]|cartella|mostra(?:melo|mela)?\b|fammi vedere dove|in che cartella)", n))
    m = re.search(r"\b(primo|prima|secondo|seconda|terzo|terza|quarto|quarta|quinto|quinta|ultimo|ultima|[1-5])\b", n)
    short = len(n.split()) <= 6
    if not short:
        return None
    if re.fullmatch(r"(aprilo|aprila|apri(?:lo|la)? pure|si apri(?:lo|la)?|apri quello|apri quella|aprimelo|aprimela|"
                    r"ok aprilo|ok aprila)[!. ]*", n) and shown >= 1:
        return Intent("open_shown", {"n": 1})
    if m and re.search(r"\b(apri|aprimi|quello|quella|il|la)\b", n) and not re.search(r"\b(cerc|trov|ricord)\w*", n):
        k = ORDINALS[m.group(1)]
        return Intent("open_shown", {"n": shown if k == -1 else k, "where": where})
    if where and re.search(r"\b(lo|la|dov['e ]?e|dove sta|sta|si trova)\b", n) and shown >= 1 and not re.search(r"\b(cerc|trov|ricord)\w*", n):
        return Intent("open_shown", {"n": 1, "where": True})
    return None


# the recogniser sometimes splits a command in two: «scrivi mi Chanel», «trova mi la bolletta»
SPLIT_VERB = re.compile(r"^(\W*(?:scrivi|trova|cerca|apri|mostra|leggi|di|dim|fam|manda))\s+(mi|ci)\b", re.I)


def clean(text: str) -> str:
    """What is asked, without polite words and with the command words put right: what the rules and the AI read."""
    from mingo import heard

    return fix_command_words(polite(SPLIT_VERB.sub(r"\1\2", heard.numbers(text))))


def route(text: str) -> Intent | None:
    from mingo import heard

    said = heard.swaps(heard.fix(text))  # without what speaking added: «ehm», «il il», «uai fai», «l audio»
    raw = clean(said).strip()
    n = normalize(raw)
    for owner, rule in RULES:
        if not n and rule is not rule_howto_fallback:  # nothing left after cleaning: only the how-to guide is tried
            continue
        intent = rule(raw, n, said, text)
        if intent is not None:
            return intent
    return None


# Rules: each gets the request cleaned (raw), normalized (n), as said (said) and as it came (original),
# and returns an Intent or None. RULES below says their order.

def _url(raw):
    url_m = URL_RE.search(raw)
    return url_m.group(0).rstrip(".,;)") if url_m else None


def rule_undo(raw, n, said, original):
    if re.fullmatch(r"(annulla|annulla l'?ultima( cosa| azione)?|torna indietro|disfa)", n):
        return Intent("undo_last")


def rule_greeting(raw, n, said, original):
    if re.fullmatch(r"(ciao|salve|buongiorno|buonasera|hey|ehi|ei)( mingo)?[!.? ]*", n):
        return Intent("greeting")


def rule_thanks(raw, n, said, original):
    if re.fullmatch(r"(grazie( mille| tante| infinite)?|ti ringrazio|perfetto|ottimo|bravo|brava|gentilissimo|ok grazie)"
                    r"( mingo)?[!.? ]*", n):
        return Intent("thanks")


def rule_how_are_you(raw, n, said, original):
    if re.fullmatch(r"(come stai|come va|tutto bene|come ti senti)( mingo)?[?!. ]*", n):
        return Intent("how_are_you")


def rule_create_file(raw, n, said, original):
    # «crea un file sul desktop chiamato test e dentro scrivi …» (before the rest: the text may say anything)
    from mingo.tools import compose

    # the words to write are taken as said («scrivi dentro dentro la scatola…» is not a repeat)
    made = (original and original != said and compose.parse_create(original)) or compose.parse_create(said) \
        or compose.parse_create(raw)
    if made and (made["content"] or made["name"] != "Nota di Mingo"):
        return Intent("create_file", made)


def rule_lesson(raw, n, said, original):
    # «come faccio a…», «mi insegni a…»: the how-to guide first (not the action, not the IT check)
    from mingo.tools import howto

    if howto.is_lesson(said):
        topic = howto.match(said)
        if topic:
            return Intent("howto", {"topic": topic})


def rule_pc_do(raw, n, said, original):
    # «alza il volume», «fammi uno screenshot», «blocca il PC», «apri la calcolatrice»: done on the PC
    from mingo.tools import pcdo

    action = pcdo.match(said)
    if action:
        return Intent("pc_do", action)


def rule_fix_pc(raw, n, said, original):
    # «non mi va internet», «le cuffie non si sentono», «lo schermo è girato»: Mingo as an IT helper
    from mingo.tools import fixit

    from mingo import heard

    problem = fixit.match(heard.numbers(said))
    if problem:
        return Intent("fix_pc", {"problem": problem})


def rule_type_here(raw, n, said, original):
    # «scrivimi Chanel», «come si scrive Chanel»: a word written where you were writing (not a mail to compose)
    m = re.fullmatch(r"(?:mingo,?\s+)?(?:scrivi(?:mi)?|digita(?:mi)?|metti(?:mi)?|inserisci)\s+(?:la parola\s+|il nome\s+)?"
                     r"[«\"']?(.{1,60}?)[»\"']?[.!?]*", raw, re.I)
    if m and len(m.group(1).split()) <= 4 and not re.match(
            r"(?:una?|un'|il|lo|la|le|i|gli|del|della|qualcosa|che|di|a|al|alla|in|nel|nella|su|per|questo|questa)\b",
            m.group(1), re.I) and not re.search(r"\b(mail|email|messaggio|lettera|testo|post|riassunto|appunt)", m.group(1), re.I):
        return Intent("type_here", {"text": m.group(1).strip()})


def rule_spell(raw, n, said, original):
    m = re.fullmatch(r"(?:mingo,?\s+)?come si scrive\s+[«\"']?(.{1,60}?)[»\"']?[?.!]*", raw, re.I)
    if m:
        return Intent("spell", {"text": m.group(1).strip()})


def rule_documents(raw, n, said, original):
    return route_documents(raw, n)


def rule_study(raw, n, said, original):
    return route_study(raw, n)


def rule_help(raw, n, said, original):
    if re.search(r"\b(aiuto|cosa sai fare|cosa puoi fare|come funzion\w*|help)\b", n):
        return Intent("help")


def rule_everyday(raw, n, said, original):
    return route_everyday(raw, n)


def rule_send_to_phone(raw, n, said, original):
    m = re.match(r"(?:mingo,?\s+)?(?:manda|invia|scrivi|passa)\s+(?:al|sul|nel)\s+(?:telefono|cellulare|telefonino)\s*[:,]?\s*(.+)", raw, re.I)
    if m:
        return Intent("send_to_phone", {"text": m.group(1).strip()})


def rule_drive_upload(raw, n, said, original):
    if re.search(r"\b(?:su|in|sul|nel)\s+(?:google\s+)?drive\b", n) and re.search(r"\b(carica|caricami|metti|salva|manda|invia|copia|backup)\b", n):
        query = re.sub(r"\b(?:su|in|sul|nel)\s+(?:google\s+)?drive\b", " ", raw, flags=re.I)
        query = re.sub(r"^\s*(?:mingo,?\s+)?(?:carica|caricami|metti|salva|manda|invia|copia|fai\s+il\s+backup\s+di|backup)\s+", "", query, flags=re.I)
        return Intent("drive_upload", {"query": query.strip(" .,:?!")})


def rule_remember_place(raw, n, said, original):
    m = re.match(r"(?:mingo,?\s+)?ricorda(?:ti)?\s+(?:che\s+)?(?:le |i |gli |la |il |lo |l')?(.+?)\s+(?:sono|è|e'|stanno|si trovano|si trova|li tengo|le tengo|lo tengo|la tengo|tengo)\s+(?:in|nella cartella|nel|nella|dentro|su)\s+(.+)$", raw, re.I)
    if m:
        place = m.group(2).strip(" .\"'«»")
        path_m = PATH_RE.search(place)
        folder = find_folder_word(place) if not path_m else None
        if path_m or folder:
            return Intent("remember_place", {"name": m.group(1).strip(), "path": path_m.group(0).strip() if path_m else folder})


def rule_remember_link(raw, n, said, original):
    url = _url(raw)
    if url and re.match(r"(?:mingo,?\s+)?(ricorda|salva)(?:ti)?\s+(il |questo )?(sito|link|indirizzo)", n):
        name = URL_RE.sub("", _after(r"(sito|link|indirizzo)", raw))
        name = re.sub(r"^(di|del|della|come|per)\s+", "", name.strip(" :,."), flags=re.I) or url
        return Intent("remember_link", {"name": name, "url": url})


def rule_remember_fact(raw, n, said, original):
    if re.match(r"(?:mingo,?\s+)?(ricorda(?:ti|mi)?|memorizza|segna(?:ti)?|tieni a mente|annota(?:ti)?)\b", n):
        fact = _after(r"(ricorda(?:ti|mi)?|memorizza|segna(?:ti)?|tieni a mente|annota(?:ti)?)\s*(che|di)?", raw)
        if fact:
            return Intent("remember_fact", {"fact": fact})


def rule_recall(raw, n, said, original):
    m = re.search(r"cosa (sai|ricordi|hai salvato)( su| di| del| della| dei| delle| sul| sulla| a proposito di)?\s+(.+)", raw, re.I) \
        or re.search(r"(?:cosa|che cosa) ti (?:avevo|ho) (?:detto|scritto|chiesto di ricordare)\s+(su|sul|sulla|di|del|della|"
                     r"dei|delle|a proposito di|riguardo a|riguardo al)\s+(.+)", raw, re.I)
    if m:
        return Intent("recall", {"query": m.group(m.lastindex).strip(" ?.")})


def rule_where_is(raw, n, said, original):
    m = re.search(r"dove (sono|ho messo|si trova(?:no)?|trovo|tengo|stanno|ho salvato|e'|è)\s+(?:le |i |gli |la |il |lo |l')?(.+)", raw, re.I) \
        or re.search(r"\bdov['’ ]?(è|e'|e|sono)\s+(?:finit[oaie]\s+|andat[oaie]\s+)?(?:le |i |gli |la |il |lo |l'|quel |quella )?(.+)",
                     raw, re.I)
    if m and not re.search(r"\bdov['’ ]?(?:è|e)\??\s*$", raw, re.I):
        return Intent("where_is", {"query": m.group(2).strip(" ?.")})


def rule_url_check(raw, n, said, original):
    url = _url(raw)
    if url and re.search(r"\b(sicur|affidabil|truff|fidar|phishing|vero|falso|controll|verific|virus)", n):
        return Intent("check_url", {"url": url})


def rule_url_open(raw, n, said, original):
    url = _url(raw)
    if url:
        if re.search(r"\b(leggi|riassum|cosa dice|di cosa parla|spiegami)", n):
            return Intent("read_page", {"url": url})
        if re.search(r"\b(apri|vai|portami|visita)", n):
            return Intent("open_site", {"url": url})


def rule_url_any(raw, n, said, original):
    url = _url(raw)
    if url:
        return Intent("check_url", {"url": url})


def rule_web_search(raw, n, said, original):
    m = re.search(r"\b(?:cerca|cercami|trova|trovami)\s+(?:su internet|online|sul web|in rete|su google|in internet)\s+(.+)", raw, re.I) \
        or re.search(r"\b(?:cerca|cercami)\s+(.+?)\s+(?:su internet|online|sul web|in rete|su google)\s*$", raw, re.I) \
        or re.match(r"(?:google|googla)\s+(.+)", raw, re.I)
    if m:
        return Intent("web_search", {"query": m.group(1).strip(" ?.")})


def rule_duplicates(raw, n, said, original):
    if re.search(r"\b(doppi|doppioni|duplicat|copie uguali|file uguali)", n):
        return Intent("duplicates", {"folder": find_folder_word(raw)})


def rule_organize(raw, n, said, original):
    # "riordina tutto", "metti in ordine tutte le cartelle" (but "tutto il desktop" is just the desktop)
    everything = re.search(r"\b(ordina|metti in ordine|riordina|sistema|organizza|fai ordine)\s+(?:un po' )?"
                           r"(tutto|tutti i (?:miei )?file|tutte le (?:mie )?cartelle|i miei file|le mie cartelle)\b", n)
    if everything or re.search(r"\b(ordina|metti in ordine|metti a posto|riordina|sistema|sistemami|organizza|fai ordine|fai (?:un po' )?"
                               r"(?:di )?ordine|pulisci)\b.*\b(cartell|download|scaricati|desktop|scrivania|documenti|immagini|foto)", n):
        return Intent("organize", organize_args(raw, everything=bool(everything)))


def rule_pc_security(raw, n, said, original):
    if re.search(r"\b(pc|computer|portatile)\b.*\b(protett|sicur|al sicuro)|\bantivirus\b.*\b(attiv|acces|funzion|aggiornat)|"
                 r"\b(controlla|verifica)\b.*\b(sicurezza|protezione)\b.*\b(pc|computer)|\bfirewall\b", n):
        return Intent("pc_security")


def rule_check_downloads(raw, n, said, original):
    if re.search(r"\b(controlla|verifica|scansiona)\b.*\b(download|scaricat|virus)", n) \
            or re.search(r"\bscaricat\w*\b.*\b(virus|malware|pericolos|sicur)", n):
        return Intent("check_downloads")


def rule_space(raw, n, said, original):
    if re.search(r"\b(spazio|disco (?:c:? |c['’])?(?:(?:e|è) )*(?:quasi |tutto |completamente )?pieno|liberare|libera|occupa|file grandi|file pesanti|pulizia)\b", n) \
            or re.search(r"\bfile\b.*\b(?:piu |più )?(?:pesant|grand)i\b", n):
        return Intent("space")


def rule_close_program(raw, n, said, original):
    m = re.match(r"(?:mingo,?\s+)?(?:chiudi|chiudimi|termina|ferma|killa)\s+(?:il programma |l'app |il processo )?(.+)", raw, re.I)
    if m and not re.search(r"\b(finestra|file|documento)\b", n):
        name = re.sub(r"^(?:il|lo|la|l['’]|i|gli|le)\s*", "", m.group(1).strip(" .!?"), flags=re.I)
        return Intent("close_program", {"name": re.sub(r"\s+(?:per favore|grazie)$", "", name, flags=re.I)})


def rule_performance(raw, n, said, original):
    if re.search(r"\b(lent[oaie]\b|lentissim|rallent|velocizz|prestazion|performance|bloccat|scatta|processi\b|ram\b|ventola|si blocca)", n):
        return Intent("performance")


def rule_correct_file(raw, n, said, original):
    m = re.search(r"\b(?:correggi|controlla gli errori (?:del|nel)|sistema gli errori (?:del|nel))\s+(?:il\s+|nel\s+|dentro\s+(?:il\s+)?)?(?:file|documento|doc)\s+(.+)", raw, re.I) \
        or re.search(r"\bcorreggi\s+(?:il\s+|la\s+)?(.+?\.(?:docx|odt|pptx|txt|md|markdown))\b", raw, re.I)
    if m:
        return Intent("correct_file", {"query": m.group(1).strip(" .?!\"'«»")})


def rule_write(raw, n, said, original):
    # body first: on Python 3.14 a function's first string is kept apart, and heard would read the modes' words
    body = raw.split(":", 1)[1].strip() if ":" in raw else ""
    write_modes = [
        (r"\b(fraintend|ambigu|chiar)", "chiarisci"), (r"\b(formale|professional|cortese)", "formale"),
        (r"\b(semplific|piu semplice)", "semplifica"), (r"\b(riassum|riassunto)", "riassumi"),
        (r"\b(correggi|correzione|errori|sistema il testo|rileggi)", "correggi"),
    ]
    for pattern, mode in write_modes:
        if re.search(pattern, n):
            if not body and mode == "correggi" and re.search(rf"\b{OPEN_DOC}{HERE}", n):
                return Intent("doc_work", {"mode": "correct"})  # the document in front, not a pasted text
            return Intent("write", {"mode": mode, "text": body})


def rule_find_file(raw, n, said, original):
    m = re.match(r"(?:mingo,?\s+)?(?:(?:puoi|potresti|riesci a|devo|vorrei|voglio) )?(?:cerca|cercami|cercare|trova|"
                 r"trovami|trovare|ritrovare|dov'?e|dove e|apri|aprimi|aprire|recuperami|ritrovami|"
                 r"mi (?:ritrovi|trovi|cerchi|recuperi)|fammi vedere|mostrami)\s+(.+)", raw, re.I) \
        or re.match(r"(?:mingo,?\s+)?(?:non trovo (?:più |piu )?|che fine ha(?:nno)? fatto |c['’ ]?(?:è|e) da qualche parte |"
                    r"mi serve |mi servono |ho bisogno del(?:la|lo|l')? ?|ho scaricato .{0,40}?(?=\b(?:un|una|il|la)\b))(.+)",
                    raw, re.I)
    if m and (re.match(r"(?:mingo,?\s+)?(?:(?:puoi|potresti|riesci a|devo|vorrei|voglio) )?(?:cerca|cercami|cercare|"
                       r"trova|trovami|trovare|ritrovare|apri|aprimi|aprire|recuperami|ritrovami)", raw, re.I)
              or FILE_WORDS.search(normalize(m.group(1)))):
        query = re.sub(r",?\s*(dov['’]?(?:è|e)|dove (?:si trova|sta))\??\s*$", "", m.group(1), flags=re.I)
        return Intent("find_file", {"query": query.strip(" ?.,")})


def rule_howto_fallback(raw, n, said, original):
    # «come faccio uno screenshot?»: the how-to guide, when nothing else fits
    from mingo.tools import howto

    topic = howto.match(said)
    if topic:
        return Intent("howto", {"topic": topic})


# The order of the rules, top to bottom: the first that answers wins. The first word is who owns the rule:
# "nucleo" stays in Mingo's core, the others are the packages they will move to (docs/piani/pacchetti.md, section 13).
RULES = [
    ("nucleo", rule_undo),
    ("nucleo", rule_greeting),
    ("nucleo", rule_thanks),
    ("nucleo", rule_how_are_you),
    ("quotidiano", rule_create_file),
    ("aiuto_pc", rule_lesson),
    ("aiuto_pc", rule_pc_do),
    ("aiuto_pc", rule_fix_pc),
    ("nucleo", rule_type_here),
    ("nucleo", rule_spell),
    ("documenti", rule_documents),
    ("studio", rule_study),
    ("nucleo", rule_help),
    ("quotidiano", rule_everyday),
    ("telefono", rule_send_to_phone),
    ("telefono", rule_drive_upload),
    ("nucleo", rule_remember_place),
    ("nucleo", rule_remember_link),
    ("nucleo", rule_remember_fact),
    ("nucleo", rule_recall),
    ("nucleo", rule_where_is),
    ("sicurezza", rule_url_check),
    ("quotidiano", rule_url_open),
    ("sicurezza", rule_url_any),
    ("quotidiano", rule_web_search),
    ("riordino", rule_duplicates),
    ("riordino", rule_organize),
    ("sicurezza", rule_pc_security),
    ("sicurezza", rule_check_downloads),
    ("riordino", rule_space),
    ("aiuto_pc", rule_close_program),
    ("aiuto_pc", rule_performance),
    ("documenti", rule_correct_file),
    ("documenti", rule_write),
    ("nucleo", rule_find_file),
    ("aiuto_pc", rule_howto_fallback),
]


LLM_SYSTEM = (
    "Sei il classificatore di comandi di Mingo, un assistente per PC Windows. "
    "Leggi la richiesta dell'utente e scegli UNA sola azione dalla lista. "
    "Azioni: find_file (cercare un file sul PC), where_is (dove ha messo qualcosa), web_search (cercare su internet), "
    "duplicates (file doppi), organize (mettere in ordine una cartella), space (liberare spazio su disco), "
    "performance (PC lento, programmi pesanti), close_program (chiudere un programma), "
    "write (correggere o riscrivere un testo), recall (cosa ricordi di...), remember_fact (ricordare un'informazione), "
    "check_downloads (controllare file scaricati), pc_security (il PC è protetto? antivirus, firewall), help (cosa sai fare), time (che ore sono), "
    "date (che giorno è, in che giorno cade una data), countdown (quanto manca a una data o festa), "
    "weather (meteo, pioggia, temperatura, serve l'ombrello), reminder (promemoria, timer, sveglia a un'ora), "
    "calc (calcoli e percentuali), convert (conversioni di unità), live_start (trascrivere dal vivo una lezione o "
    "riunione), live_stop (fermare la trascrizione), live_summary (riassunto della lezione), doc_correct (correggere il documento "
    "o il testo che ho aperto), doc_outline (schematizzare, sistemare gli appunti per studiarli), quiz_start (interrogazione "
    "o domande per ripassare), explain (cosa vuol dire una parola), fix_pc (un problema del PC da risolvere: internet o wifi, "
    "audio o cuffie, microfono, webcam, schermo girato o sgranato, secondo monitor, luminosità, bluetooth, stampante, "
    "tastiera, mouse, chiavetta USB, aggiornamenti, batteria, ora sbagliata, programma bloccato; in arg il problema), "
    "chat (nessuna delle precedenti). "
    "In «arg» metti la parte importante della richiesta (nome del file, ricerca, programma, cartella, testo), altrimenti stringa vuota. /no_think"
)
LLM_SCHEMA = {
    "type": "object",
    "properties": {"intent": {"type": "string", "enum": LLM_INTENTS}, "arg": {"type": "string"}},
    "required": ["intent", "arg"],
}


def intent_from_llm(data: dict) -> Intent | None:
    name, arg = data.get("intent"), (data.get("arg") or "").strip()
    if name not in LLM_INTENTS:
        return None
    if name in ("doc_correct", "doc_outline"):
        return Intent("doc_work", {"mode": "correct" if name == "doc_correct" else "outline"}, confidence=0.6)
    args = {
        "find_file": {"query": arg}, "where_is": {"query": arg}, "web_search": {"query": arg},
        "duplicates": {"folder": find_folder_word(arg)}, "organize": organize_args(arg),
        "close_program": {"name": arg}, "write": {"mode": "correggi", "text": arg},
        "recall": {"query": arg}, "remember_fact": {"fact": arg}, "explain": {"term": arg}, "live_start": {"text": arg},
    }.get(name, {})
    if name in ("find_file", "where_is", "web_search", "close_program", "recall", "remember_fact", "explain") and not arg:
        return None
    if name == "fix_pc":
        from mingo.tools import fixit

        problem = fixit.match(arg) or (arg if arg in fixit.PROBLEMS else None)
        return Intent("fix_pc", {"problem": problem}, confidence=0.6) if problem else None
    if name == "create_file":
        from mingo.tools import compose

        made = compose.parse_create(arg if re.match(r"\W*(crea|fa|prepara|scrivi)", arg, re.I) else f"crea un file {arg}")
        return Intent("create_file", made, confidence=0.6) if made else None
    if name == "write" and len(arg.split()) < 4:
        return Intent("chat", confidence=0.6)  # nothing pasted to correct: "scrivimi una mail" is writing anew
    if name == "remember_place":
        folder = find_folder_word(arg)
        if not folder:
            return Intent("remember_fact", {"fact": arg}, confidence=0.6) if arg else None
        what = re.split(r"\b(?:le tengo|li tengo|la tengo|lo tengo|sono|stanno|si trovano)\b", arg)[0].strip(" ,.")
        return Intent("remember_place", {"name": what or arg, "path": folder}, confidence=0.6)
    return Intent(name, args, confidence=0.6)
