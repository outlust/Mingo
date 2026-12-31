import re

from mingo.core.intent import Intent  # re-exported: router.Intent keeps working
from mingo.core.memory import normalize
from mingo.understanding import asking, catalog
from mingo.packages import audio_video, conversation, conversions, devices, documents, everyday, files, memory, pc, phone, screen, security, study

FOLDER_WORDS = {
    "download": "Download", "downloads": "Download", "scaricati": "Download", "scaricamenti": "Download",
    "desktop": "Desktop", "scrivania": "Desktop",
    "documenti": "Documenti", "documents": "Documenti",
    "immagini": "Immagini", "foto": "Immagini", "pictures": "Immagini",
    "musica": "Musica", "video": "Video",
}
EVERYDAY_FOLDERS = ["Download", "Desktop", "Documenti"]
LLM_INTENTS = [s.id for s in catalog.CORE]  # what the AI fallback may pick: see catalog.py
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
# and the dear word after a greeting: «buongiorno caro, come stai oggi?», «ciao bella, alza il volume»
POLITE_START = re.compile(r"^\s*(?:(?:ehi|ciao|ok|okay|allora|senti|scusa|scusami|dai|per favore|perfavore|mingo|"
                          r"per piacere|per cortesia|gentilmente|ti prego|per caso|buongiorno|buonasera)"
                          r"(?:\s+(?:caro|cara|carissimo|carissima|tesoro|bello|bella|amico))?[,!]?\s+)+", re.I)
POLITE_END = re.compile(r"(?:[,]?\s+(?:per favore|perfavore|per piacere|grazie(?: mille| tante)?|please|subito|"
                        r"mingo|dai|ok))+\s*[.!?]*\s*$|\s*[!.]+\s*$", re.I)


DEAR_WORDS = {"caro", "cara", "tesoro", "bello", "bella", "bellissimo", "carissimo", "carissima", "amico", "amico mio",
              "tesorino", "mio"}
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
    if core.lower().strip(" ?!.,") in DEAR_WORDS:
        return text  # «ciao bello», «grazie tesoro»: the greeting is the whole request
    return core if len(core.split()) >= 2 or (core and core.lower().strip(" ?!.,") not in ("mingo",) and core != text.strip()
                                              and len(core) > 3) else text


def _edits(a: str, b: str) -> int:
    from mingo.tools.finder import distance

    return distance(a, b)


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


_FOLLOWUP_WORDS = {"apri", "aprimi", "aprilo", "aprila", "aprimelo", "aprimela", "pure", "ok", "si", "sì", "il", "la",
                   "lo", "l", "quello", "quella", "dov", "dove", "e", "è", "sta", "trova", "fammi", "vedere", "mostra",
                   "mostramelo", "mostramela", "in", "che", "cartella", "nella", "file", "documento", "me", "mi",
                   "quale", "per", "favore", "allora", "dai", "mingo", "grazie"}


def route_followup(text: str, shown: int) -> Intent | None:
    """What follows a list of files, as people say it: «aprilo», «apri il secondo», «fammi vedere dov'è»."""
    n = normalize(polite(text)).strip(" !.?")
    # only the words of a follow-up: «apri la cartella documenti», «dov'è il file curriculum», «apri l'ultimo file
    # scaricato» name something else, and are new requests (they opened the file of the list)
    rest = set(re.findall(r"[a-zà-ù0-9]+", n)) - _FOLLOWUP_WORDS - set(ORDINALS)
    if rest:
        return None
    n = re.sub(r"(?<![\w])l'(?=(?:ultim|prim|second|terz|quart|quint))", "il ", n)  # «l'ultimo dov'è»: an article too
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
    # «in che cartella si trova», «mostramelo nella cartella» (but «trova…», «cerca…»: a new search)
    if (where and re.search(r"\b(lo|la|dov['e ]?e|dove sta|sta|si trova|mostra\w*)\b", n) and shown >= 1
            and not re.match(r"(cerc|trov|ricord)", n)):
        return Intent("open_shown", {"n": 1, "where": True})
    return None


# the recogniser sometimes splits a command in two: «scrivi mi Chanel», «trova mi la bolletta»
SPLIT_VERB = re.compile(r"^(\W*(?:scrivi|trova|cerca|apri|mostra|leggi|di|dim|fam|manda))\s+(mi|ci)\b", re.I)


def clean(text: str) -> str:
    """What is asked, without polite words and with the command words put right: what the rules and the AI read."""
    from mingo.understanding import heard

    # «quanto fa trentasette 37 per dodici»: a number said and then written again is one number
    numbered = re.sub(r"(?<![\w.,])(\d{2,})\s+\1(?![\w.,])", r"\1", heard.numbers(text))
    numbered = re.sub(r"(\b(?:diviso|per|più|piu|meno|fa|x)\s+)(\d+)\s+\2(?![\w.,])", r"\1\2", numbered, flags=re.I)
    return fix_command_words(polite(SPLIT_VERB.sub(r"\1\2", numbered)))


PASTED_TEXT = re.compile(r"^\W*(?:correggi\w*|sistema\w*|rileggi\w*|semplifica\w*|riassumi\w*|rendi\w*|riscrivi\w*|"
                         r"chiarisci\w*|controlla\w*|migliora\w*|traduci\w*|tradurre|tradurmi|traduzione)\b[^:\n]{0,50}:(?!//)\s*\S", re.I)
# a question to know or to have an opinion, not a command nor a problem: «è vero che fa bene spegnere il computer ogni
# sera?», «spiegami la differenza tra RAM e disco», «conviene…?». The AI answers it. Not «secondo te» nor «fa male»:
# «secondo te perché la stampante non va?», «lo schermo mi fa male agli occhi» are problems.
ASKS_OPINION = re.compile(r"\b(?:e vero che|e vero o falso|conviene|fa bene|cosa ne pensi|che ne pensi|che differenza c|"
                          r"qual e la differenza|differenza tra|spiegami (?:la differenza|come funziona)|e meglio)\b")


def route(text: str) -> Intent | None:
    from mingo.tools import howto
    from mingo.understanding import heard, plain

    text = there(text)
    heard_as = heard.fix(text)  # without what speaking added: «ehm», «il il», «uai fai», «l audio»
    said = heard.swaps(heard_as)  # and with the letters typed swapped put back: «gironi» → «giorni»
    meant = plain.translate(said)  # and the words of every day in Mingo's: «la freccina», «la spazzatura»
    # «potresti cercarmi la bolletta?», «vorrei che mi trovassi la bolletta», «mi trovi la bolletta?»: first as the
    # order they ask («cerca la bolletta»), the way the rules know it; then as it was said (asking.py). Not when the
    # way of asking is a lesson: «voglio togliere quel programma» is «how do I» (Mingo cannot do it), not «togli»
    found, asked = None, _as_said
    order = asking.as_order(meant)
    thing = asking.named_first(order)  # «il cestino è pieno, svuotalo» → «svuota il cestino»
    named = thing and _route(thing, text)
    if named and named[1].name in ON_A_THING:
        found, asked = named, _thing_named
    elif order != meant:
        found, asked = _route(order, text), asking.as_order
        if found is not None and found[1].name != "howto" and howto.is_lesson(meant):
            lesson = _route(meant, text)
            if lesson is not None and lesson[1].name == "howto":
                found, asked = lesson, _as_said
    if found is None and not (order != meant and asking.says_not(order)):  # not «non voglio che apri word» as said:
        found, asked = _route(meant, text), _as_said  # without its «non voglio che» it would open Word
    if found is None and asking.says_not(order):
        return Intent("dont_act")  # «non aprire word»: whatever it is about, an order not to do it
    if found is None:
        return None
    rule, intent = found
    keep = KEEP_AS_SAID_PLAIN + (("text",) if intent.name in WRITTEN_DOWN else ())
    if meant != said and any(k in intent.args for k in keep):
        # «trova la lettera sulla spazzatura»: the words to look for are the person's, not the translation
        raw = clean(asked(said)).strip()
        plain_intent = rule(raw, normalize(raw), asked(said), text)
        if plain_intent is not None and plain_intent.name == intent.name:
            intent.args.update({k: plain_intent.args[k] for k in keep if k in plain_intent.args and k in intent.args})
    named = heard.swaps(heard_as, names=False)
    if said != named and any(k in intent.args for k in KEEP_AS_SAID):
        # what is kept (a fact, a file's words) keeps the names as they were said: «ricordati che mirco è
        # allergico» is about Mirco, not a «micro» (the typos are still put right: «allergcio»)
        raw = clean(asked(named)).strip()
        plain = rule(raw, normalize(raw), asked(named), text)
        if plain is not None and plain.name == intent.name:
            intent.args.update({k: plain.args[k] for k in KEEP_AS_SAID if k in plain.args and k in intent.args})
    return intent


# the request as the rules read it: without what speaking added, the typed letters put back, in Mingo's words (a
# comment, not a docstring: heard reads its words from this module's strings)
def meant(text: str) -> str:
    from mingo.understanding import heard, plain

    return plain.translate(heard.swaps(heard.fix(text)))


# a question to know («la modalità scura consuma meno?»), or something Mingo is asked to do («orgnaizza i download»):
# asking.py on the request with its typos put right
def to_know(text: str) -> bool:
    return asking.to_know(clean(meant(text)))


def asks(text: str) -> bool:
    return asking.asks(clean(meant(text)))


def _as_said(text: str) -> str:
    return text


def _thing_named(text: str) -> str:
    return asking.named_first(asking.as_order(text)) or text


# «spegni il bluetooth e accendi il wifi»: the requests of one sentence, each understood on its own; [] when the
# sentence asks one thing (asking.splits says where it may be cut, and why only there). Comments, not docstrings, in
# this file: heard reads its strings as the words people say (heard._vocab)
# «apri youtube e cerca i gol del Milan», «vai su spotify e metti i Pooh»: one request, done there. Split in two it opened the
# site and then looked for the goals among the files (seen on the real PC, 2026-12-31)
_THERE = re.compile(r"^\W*(?P<call>(?:(?:hey|ehi|ok)\s+)?mingo\W+)?(?:apri(?:mi)?|vai\s+(?:su|sul|in)|entra\s+(?:su|in)|usa)\s+(?P<place>youtube|spotify|google(?:\s+maps)?|"
                    r"amazon|ebay|wikipedia|subito|maps)\s*(?:,|\be(?:\s+poi)?\b|\bpoi\b)\s*(?P<do>cerca(?:mi)?|trova(?:mi)?|metti(?:mi)?|fa(?:i|mmi)\s+"
                    r"(?:partire|sentire|vedere)|riproduci|guarda)\s+(?P<what>.+?)[.!?]*$", re.I)


def there(text: str) -> str:
    """... as one request: «cerca i gol del Milan su youtube»."""
    m = _THERE.match(text)
    return f"{m['do']} {m['what']} su {m['place']}" if m and not re.search(r"\be\s+(?:poi\s+)?(?:apri|chiudi|spegni|manda|scrivi)\b", m["what"], re.I) else text


def route_many(text: str, done: dict | None = None) -> list[Intent]:
    if there(text) != text:
        return []
    done = {} if done is None else done  # each piece once: «alza il volume, alza il volume, …» is not 2ⁿ tries
    if text not in done:
        done[text] = _many(text, done) if len(text.split()) <= 40 else []  # a dictated page is not a list of orders
    return done[text]


def _many(text: str, done: dict) -> list[Intent]:
    for left, right, again in asking.splits(text):
        first = _one(left)
        if first is None or first.name not in asking.ENDS_THERE:
            continue
        rest = route_many(right, done) or [found for found in [_one(right)] if found is not None]
        if again and any(found.name != first.name for found in rest):
            continue  # «togli l'audio e il video»: the verb said once is for one kind of thing, not «empty a folder»
        if rest and all(found.name not in asking.NOT_ASKED for found in rest):
            # «metti in pausa la musica e il video»: one key for both, pressed twice it would start them again;
            # «torna indietro, annulla l'ultima cosa»: one request said twice
            return [found for i, found in enumerate([first, *rest]) if found not in [first, *rest][:i]]
    return []


def _one(text: str) -> Intent | None:
    from mingo.tools import pcdo

    found = route(text)
    if found is not None and found.name == "pc_do" and not (pcdo.is_order(text) or pcdo.is_order(asking.as_order(text))):
        return None  # «è comparsa una schermata blu, poi…»: a piece of a longer sentence acts only when it is an order
    if found is not None and catalog.changes(found.name) and found.name != "pc_do" and to_know(text):
        return None  # «se metto i pdf in una cartella e …?»: to know, not to do (Assistant._other_thing)
    return found


# the arguments that are someone's words to keep, not words to understand
KEEP_AS_SAID = ("fact", "content")
# and the ones kept as said instead of translated into Mingo's words (plain.py)
KEEP_AS_SAID_PLAIN = ("fact", "content", "query", "term", "name")
# what is done to a thing: the others take the whole sentence («il codice è 4581, ricordatelo», «domani ho il dentista, segnalo»)
ON_A_THING = ("pc_do", "close_program", "organize", "find_file", "read_file", "convert_file", "reminders_cancel", "agenda_cancel")
WRITTEN_DOWN = ("reminder", "reminders_cancel", "agenda_add", "agenda_move", "agenda_cancel")  # «buttare la spazzatura», not «il cestino»


# After the colon only a link, not a text to work on («controlla se questo link è pericoloso: <link>»): the rules of
# links read it. (A comment, not a docstring: heard reads the words of the rules' code.)
def _a_link_only(raw: str) -> bool:
    from mingo.tools.browser import find_url

    body = raw.split(":", 1)[1] if ":" in raw else ""
    url = find_url(body)
    return bool(url) and len(body.replace(url, " ").split()) <= 2


def _route(said: str, text: str):
    raw = clean(said).strip()
    n = normalize(raw)
    if PASTED_TEXT.match(raw) and not _a_link_only(raw):
        # «correggi questo testo: … e o mangiato …»: after the colon is the text to work on, not the request; the
        # other rules would read it («o mangiato» is not the overwrite key, «spegni» in a letter is not the PC)
        intent = documents.rule_write(raw, n, said, text)
        # nothing to correct or rewrite («traduci in inglese: …»): the AI does it with the whole text
        return documents.rule_write, intent if intent is not None else Intent("chat")
    if ASKS_OPINION.search(n):
        return _route_precise(raw, n, said, text) or (rule_howto_fallback, Intent("chat"))
    for owner, rule in RULES:
        if not n and rule is not rule_howto_fallback:  # nothing left after cleaning: only the how-to guide is tried
            continue
        intent = rule(raw, n, said, text)
        if intent is not None:
            return rule, intent
    return None


# For a question to know: only the rules of the conversation, of the person's memory, of every day (weather, dates,
# reminders) and of studying may take it; the PC problems, the PC actions and the guide may not. (A comment, not a
# docstring: heard reads the words of the rules' code, and these are not words people say.)
def _route_precise(raw, n, said, text):
    for _owner, rule in RULES:
        if any(rule.__module__ == m.__name__ for m in PRECISE_PACKAGES):
            intent = rule(raw, n, said, text)
            if intent is not None:
                return rule, intent
    return None


PRECISE_PACKAGES = (conversation, memory, everyday, study)  # the modules, not their names: those are not words said


# Rules: each gets the request cleaned (raw), normalized (n), as said (said) and as it came (original),
# and returns an Intent or None. RULES below says their order.

def rule_undo(raw, n, said, original):
    if re.fullmatch(r"(?:no,? )?(annulla|annulla l'?ultima( cosa| azione)?|torna indietro|disfa)"
                    r"(?:,? rimetti (?:tutto )?com'?era)?|(?:no,? )?(?:rimetti (?:tutto )?com'?era|torna (?:tutto )?come prima)|"
                    r"(?:no,? )?(?:annulla|disfa|togli) (?:quello|cio|quel) che hai (?:appena )?fatto|"
                    r"(?:no,? )?(?:rimetti|riporta|torna) (?:tutto |le cose |(?:i |le |il |la |quei |quelle |questi |queste )?"
                    r"(?:file|cartell[ae]|desktop|documenti|download|foto) )?(?:a posto )?come (?:prima|era|erano|stavano)"
                    r"(?: prima)?", n):
        return Intent("undo_last")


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
    from mingo.understanding import heard, problems

    problem = problems.match(heard.numbers(said))
    if problem:
        return Intent("fix_pc", {"problem": problem})


def rule_howto_fallback(raw, n, said, original):
    # «come faccio uno screenshot?»: the how-to guide, when nothing else fits
    from mingo.tools import howto

    topic = howto.match(said)
    if topic:
        return Intent("howto", {"topic": topic})


# The order of the rules, top to bottom: the first that answers wins. The first word is who owns the rule:
# "core" stays in Mingo's core (the engines: the how-to guide, the PC actions, the problems), the others are the
# packages that answer them (docs/piani/pacchetti.md, section 13).
RULES = [
    ("core", rule_undo),
    ("screen", screen.rule_settings),  # «rimetti le impostazioni come prima», «lo schermo è strano»
    ("conversation", conversation.rule_greeting),
    ("conversation", conversation.rule_thanks),
    ("conversation", conversation.rule_how_are_you),
    ("conversation", conversation.rule_what_i_did),
    ("conversation", conversation.rule_privacy),
    ("conversation", conversation.rule_call_me),  # «chiamami signora»: a title or a name alone, not «chiamami domani»
    ("conversation", conversation.rule_voice),  # «cambia voce»: Mingo's own, not the microphone's nor the videos'
    ("conversation", conversation.rule_speak_answers),  # «smetti di parlare»: before «non …» is an order not to act
    ("everyday", everyday.rule_listen),  # «smetti di ascoltarmi»: before study's «smetti di ascoltare» and the microphone's problems
    ("security", security.rule_scam),
    ("files", files.rule_group_files),  # «i .md sul desktop raggruppali in una cartella»: before the other folders
    ("files", files.rule_make_folders),  # «crea cartelle per ogni materia»: before «crea un file»
    ("everyday", everyday.rule_create_file),
    ("core", rule_lesson),
    ("documents", documents.rule_spell),  # «come si scrive qual è?»: a word, not the keyboard (rule_fix_pc)
    ("files", files.rule_empty_folder),
    ("files", files.rule_read_file),  # «leggi il file appunti»: before the AI fallback guesses «correct the open document»  # «cancella gli screenshot»: before the PC actions take «screenshot»
    ("everyday", everyday.rule_search_there),  # «cerca i Pooh su youtube», «metti un video di …»: neither a file nor a song
    ("documents", documents.rule_slides),  # «prossima slide», «avanti» on a slideshow: before the next song
    ("audio_video", audio_video.rule_play_song),  # «fai partire la musica di Vasco»: before «riprendi la musica»
    ("core", rule_pc_do),
    ("conversation", conversation.rule_dont_act),
    ("core", rule_fix_pc),
    ("devices", devices.rule_print),
    ("conversions", conversions.rule_convert_file),
    ("documents", documents.rule_dictation),
    ("documents", documents.rule_type_here),
    ("documents", documents.rule_documents),
    ("study", study.rule_study),
    ("conversation", conversation.rule_help),
    ("everyday", everyday.rule_agenda),  # «ricordami che giovedì ho il dentista»: an appointment, before the reminders
    ("everyday", everyday.rule_everyday),
    ("phone", phone.rule_send_to_phone),
    ("phone", phone.rule_drive_upload),
    ("memory", memory.rule_remember_place),
    ("memory", memory.rule_remember_link),
    ("memory", memory.rule_remember_fact),
    ("memory", memory.rule_recall),
    ("files", files.rule_where_is),
    ("security", security.rule_url_check),
    ("everyday", everyday.rule_url_open),
    ("security", security.rule_url_any),
    ("everyday", everyday.rule_web_search),
    ("files", files.rule_duplicates),
    ("files", files.rule_organize),
    ("security", security.rule_pc_security),
    ("security", security.rule_check_downloads),
    ("files", files.rule_space),
    ("pc", pc.rule_close_program),
    ("pc", pc.rule_performance),
    ("documents", documents.rule_correct_file),
    ("documents", documents.rule_write),
    ("everyday", everyday.rule_web_question),
    ("everyday", everyday.rule_out_there),  # «cerca un ristorante a Padova»: not a file
    ("files", files.rule_find_file),
    ("core", rule_howto_fallback),
]


# The prompt and the JSON schema of the AI fallback, with every package on. Assistant._llm_route builds them
# from catalog.available() instead, so a package switched off takes its actions away.
LLM_SYSTEM = catalog.system(catalog.CORE)
LLM_SCHEMA = catalog.schema(catalog.CORE)


def intent_from_llm(data: dict, skills: list | None = None) -> Intent | None:
    """The AI's {"intent", "arg"} made into an Intent, or None when it is not a usable action. `skills` are the
    actions offered (catalog.available); without them, the core ones."""
    name, arg = data.get("intent"), (data.get("arg") or "").strip()
    offered = {s.id: s for s in (skills or catalog.CORE)}
    if name not in offered:
        return None
    if name not in LLM_INTENTS:  # a package's own action (its SKILLS)
        skill = offered[name]
        if skill.arg and not arg:
            return None
        return Intent(skill.runs, {skill.arg: arg} if skill.arg else {}, confidence=0.6)
    if name in ("doc_correct", "doc_outline"):
        return Intent("doc_work", {"mode": "correct" if name == "doc_correct" else "outline"}, confidence=0.6)
    if name == "open_file":
        name = "find_file"  # by name: found, then opened from the list (a file of the conversation: Assistant)
    if name in ("read_file", "correct_file") and not arg:
        return None
    if name == "read_file":
        summary = bool(re.search(r"riassun|riassum|in breve|di cosa parla", arg, re.I))
        return Intent("read_file", {"query": arg, "summary": summary, "aloud": False}, confidence=0.6)
    if name == "correct_file":
        return Intent("correct_file", {"query": arg}, confidence=0.6)
    args = {
        "find_file": {"query": arg}, "where_is": {"query": arg}, "web_search": {"query": arg},
        "duplicates": {"folder": find_folder_word(arg)}, "organize": organize_args(arg),
        "close_program": {"name": arg}, "write": {"mode": "correggi", "text": arg},
        "recall": {"query": arg}, "remember_fact": {"fact": arg}, "explain": {"term": arg}, "live_start": {"text": arg},
    }.get(name, {})
    if name in ("find_file", "where_is", "web_search", "close_program", "recall", "remember_fact", "explain") and not arg:
        return None
    if name == "fix_pc":
        from mingo.understanding import problems

        # «il wifi fa i capricci» → arg «wifi»: the AI already says something is broken, the thing is enough
        problem = (problems.match(arg) or (arg if arg in problems.for_ai() else None)
                   or (problems.match(f"{arg} non funziona") if arg else None))
        return Intent("fix_pc", {"problem": problem}, confidence=0.6) if problem else None
    if name == "create_file":
        made = everyday.compose.parse_create(arg if re.match(r"\W*(crea|fa|prepara|scrivi)", arg, re.I) else f"crea un file {arg}")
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
