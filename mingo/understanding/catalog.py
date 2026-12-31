"""The catalog: what Mingo can DO, written down once, so nobody has to read the code to know it.

Every entry is an action that already exists as code (a do_<name> of the core or of a package). The AI fallback
never sees the code: it sees this list, picks one id (JSON constrained to the ids) and the code does the rest.
Packages that are switched off take their actions out of the list, so the AI cannot pick what is not there.

A package can add its own actions without touching the core, with a SKILLS list in its __init__.py:

    SKILLS = [{"id": "send_invoice", "does": "mandare una fattura per mail", "arg": "client"}]

`does` is what the AI reads (short, in the words people use); `arg` names the parameter of do_<id> that gets the
important part of the request (omit it when the action needs nothing). An empty `does` keeps the id in the JSON
schema without describing it in the prompt.

`chat` is the action "no script does this": the answer is written by the AI with the add-ons
(mingo/understanding/addons.py) that fit the request.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    id: str
    does: str = ""
    handler: str = ""  # do_<handler> runs it; empty = the same as id
    arg: str = ""  # for package skills: the do_<id> parameter that gets «arg»

    @property
    def runs(self) -> str:
        return self.handler or self.id


# The actions of the core and of the packages shipped with Mingo, in the order the AI reads them.
CORE = [
    Skill("find_file", "cercare un file sul PC, dal nome o da cosa c'è scritto dentro"),
    Skill("open_file", "aprire un file", handler="find_file"),
    Skill("read_file", "leggere, mostrare o riassumere cosa c'è scritto in un file salvato sul PC"),
    Skill("correct_file", "correggere gli errori dentro un file (Word, PDF, testo)"),
    Skill("where_is", "dove gli avevo detto di aver messo una cosa (un posto che ti ho fatto ricordare)"),
    Skill("web_search", "cercare su internet, solo quando chiedo di cercare (cerca su internet, su google)"),
    Skill("duplicates", "file doppi"),
    Skill("organize", "mettere in ordine una cartella in disordine (Download, Desktop, Documenti): c'è casino, è tutto mischiato"),
    Skill("space", "liberare spazio su disco"),
    Skill("performance", "PC lento, programmi pesanti"),
    Skill("close_program", "chiudere un programma"),
    Skill("write", "correggere o riscrivere un testo che ti incollo nella richiesta"),
    Skill("recall", "cosa ti avevo detto io di ricordare (cosa ti avevo detto su…, cosa ricordi di…)"),
    Skill("remember_fact", "ricordare un'informazione"),
    Skill("check_downloads", "controllare se un file scaricato è pericoloso o è un virus"),
    Skill("pc_security", "il PC è protetto? antivirus, firewall"),
    Skill("help", "cosa sai fare"),
    Skill("time", "che ore sono"),
    Skill("date", "che giorno è, in che giorno cade una data"),
    Skill("countdown", "quanto manca a una data o festa"),
    Skill("weather", "meteo, pioggia, temperatura, serve l'ombrello"),
    Skill("reminder", "promemoria, timer, sveglia a un'ora"),
    Skill("calc", "calcoli e percentuali"),
    Skill("convert", "conversioni di unità"),
    Skill("live_start", "trascrivere dal vivo una lezione o riunione"),
    Skill("live_stop", "fermare la trascrizione"),
    Skill("live_summary", "riassunto della lezione"),
    Skill("doc_correct", "correggere il documento o il testo che ho aperto", handler="doc_work"),
    Skill("doc_outline", "schematizzare, sistemare gli appunti per studiarli", handler="doc_work"),
    Skill("quiz_start", "interrogazione o domande per ripassare"),
    Skill("explain", "il significato di una parola della lezione (cosa vuol dire…)"),
    Skill("remember_place"),
    Skill("create_file"),
    Skill("fix_pc", "un problema del PC da risolvere: internet o wifi, audio o cuffie, microfono, webcam, schermo girato "
                    "o sgranato, secondo monitor, luminosità, bluetooth, stampante, tastiera, mouse, chiavetta USB, "
                    "aggiornamenti, batteria, ora sbagliata, programma bloccato; in arg il problema"),
    Skill("chat", "rispondere tu, senza toccare il PC: domande di cultura generale, consigli, ricette, opinioni, "
                  "spiegazioni, scrivere una mail, un messaggio, una poesia o una lista, tradurre, chiacchierare"),
]

HEAD = ("Sei il classificatore di comandi di Mingo, un assistente per PC Windows. "
        "Leggi la richiesta dell'utente e scegli UNA sola azione dalla lista. Se la richiesta non chiede di fare "
        "qualcosa sul PC, sui suoi file o con quello che ti ha chiesto di ricordare, scegli chat. ")
TAIL = (" In «arg» metti la parte importante della richiesta (nome del file, ricerca, programma, cartella, testo), "
        "altrimenti stringa vuota. /no_think")


def package_skills(packages: list) -> list[Skill]:
    out = []
    for p in packages:
        for s in getattr(p, "SKILLS", []):
            out.append(Skill(s["id"], s.get("does", ""), s.get("handler", ""), s.get("arg", "")))
    return out


def available(core) -> list[Skill]:
    """The actions that can run now: their code exists and its package is on. `chat` is always last."""
    from mingo import packages

    skills = [s for s in CORE if s.id != "chat" and core.handler(s.runs)]
    known = {s.id for s in skills}
    skills += [s for s in package_skills(packages.on(core)) if s.id not in known and core.handler(s.runs)]
    return skills + [CORE[-1]]


# With the conversation: the AI also says which of the files talked about the request is about
CONTEXT = (" Se la richiesta parla di un file della conversazione («correggilo», «quello di prima», «trasformalo», "
           "«anche l'altro»), in «file» metti il suo numero dall'elenco; se non parla di un file dell'elenco, «file» "
           "è 0. Usa la conversazione solo per capire a cosa si riferisce la richiesta: l'azione è quella dell'ultima "
           "richiesta.")

# «Fallo tu» after an answer in words (Assistant._do_it): an action, or «nessuna» when none does it
NONE = Skill("nessuna", "nessuna azione di Mingo fa questa richiesta")
ACT = ("\n\nLa persona ha chiesto a Mingo di farlo lui, non di spiegarle come si fa: scegli l'azione di Mingo che "
       "fa questa richiesta; «nessuna» solo se nessuna azione della lista la fa.")

# A request that leans on the conversation («e domani?», «ancora», «anche excel», «no, intendevo il desktop»): the AI
# writes it whole, as if said first, and Mingo understands that (Assistant._complete). The examples are not the
# phrases of the tests
COMPLETE = ("Sei la parte di Mingo che tiene il filo della conversazione. Ti do gli ultimi scambi tra la persona e "
            "Mingo e la nuova richiesta della persona, che può essere incompleta perché si appoggia su quello che è "
            "stato detto prima. Riscrivi la nuova richiesta come la direbbe la persona se fosse la prima frase della "
            "conversazione: completa, con quello che serve preso dagli scambi precedenti, senza aggiungere altro. Se "
            "la nuova richiesta è già completa o parla d'altro, riscrivila uguale.\n"
            "Esempi:\n"
            "- «quanti giorni mancano a ferragosto?», poi «e a capodanno?» → «quanti giorni mancano a capodanno?»\n"
            "- «che tempo fa a Firenze?», poi «e sabato?» → «che tempo fa a Firenze sabato?»\n"
            "- «apri la calcolatrice», poi «anche il blocco note» → «apri il blocco note»\n"
            "- «alza la luminosità», poi «ancora» → «alza la luminosità»\n"
            "- «quanto fa 20 più 4?» (Mingo: «Fa 24.»), poi «e diviso 3?» → «quanto fa 24 diviso 3?»\n"
            "- «riordina la cartella download», poi «no, intendevo i documenti» → «riordina la cartella documenti»\n"
            "- «chi ha scritto i promessi sposi?» (Mingo: «Alessandro Manzoni…»), poi «e dove è nato?» → «dove è nato "
            "Alessandro Manzoni?»\n"
            "- «trova il file contratto», poi «che ore sono?» → «che ore sono?» /no_think")
COMPLETE_START = '{"richiesta": "'  # the AI's answer begins so: it writes the request, up to the closing quote

# Said into the microphone: the recogniser may have written a word wrong (the user, 2026-12-18)
VOICE = ("\n\nLa richiesta è stata detta a voce e scritta da un riconoscimento vocale: qualche parola può essere "
         "capita male (una parola simile nel suono, un nome storpiato, una parola in più). Scegli l'azione che la "
         "persona voleva dire; in «arg» scrivi le parole come lei le intendeva.")


def system(skills: list[Skill], context: str = "") -> str:
    listed = ", ".join(f"{s.id} ({s.does})" for s in skills if s.does)
    return HEAD + "Azioni: " + listed + "." + TAIL + (CONTEXT + "\n\n" + context if context else "")


def schema(skills: list[Skill], files: int = 0) -> dict:
    out = {
        "type": "object",
        "properties": {"intent": {"type": "string", "enum": [s.id for s in skills]}, "arg": {"type": "string"}},
        "required": ["intent", "arg"],
    }
    if files:
        out["properties"]["file"] = {"type": "integer", "minimum": 0, "maximum": files}
        out["required"].append("file")
    return out


# ---- the AI chooses among the likely actions (Assistant._choose) ------------------------------------------------
# The keywords are a shortcut: what they found is one of the choices, not the answer. The AI reads the whole
# request and picks among it, the tiny model's best guesses and «chat» (docs/flusso-richiesta.md).
# What is about this computer begins with «PC:» in the list (choice): without it the AI took «blocca la porta» for a
# program that hangs, at 99,6% (2026-12-08, docs/piani/modelli-specifici.md)
CHOOSE = ("Sei la parte di Mingo che capisce le richieste. Mingo è l'assistente sul PC Windows di una persona che usa "
          "poco il computer. Ti do una sua richiesta e alcune interpretazioni numerate: leggi tutta la richiesta e "
          "scegli il numero dell'interpretazione giusta, cioè quello che la persona vuole davvero. Una parola in "
          "comune non basta. Le interpretazioni che iniziano con «PC:» vanno bene solo se la richiesta parla di "
          "questo computer: se parla d'altro (la casa, la cucina, l'auto, il telefono, il televisore), anche con le "
          "stesse parole, scegli «rispondere a parole». Le altre azioni di Mingo (meteo, ora e date, promemoria, "
          "ricordi, lezioni, conti, file) scegli quando la persona le chiede: a parole non le sapresti fare. "
          "«Rispondere a parole» va bene per una domanda di cultura generale, un consiglio, una traduzione o un testo "
          "da scrivere, una chiacchiera, o una cosa che non è questo PC. Scegli 0 se nessuna interpretazione va bene.")
# Is it this computer? Asked before a PC action, the answer one token (Assistant._other_thing). Persons and the phone
# named in passing do not count: a first version stopped 30 of 327 real requests («in videochiamata non mi sentono»),
# this one 6, and 93 of 130 traps («il campanello non suona») (2026-12-10, docs/piani/modelli-specifici.md)
THIS_PC = ("Mingo è l'assistente sul computer Windows di una persona. Ti do una sua richiesta: dimmi se è per questo "
           "computer. 1 = sì: un problema o un ordine per il computer, i suoi programmi, file, finestre, schermo, audio, "
           "microfono, webcam, internet e wifi, stampante, tastiera, mouse, chiavette e cuffie collegate; anche le "
           "videochiamate, le email, i messaggi e le truffe viste sul computer, e ogni richiesta che non dice di quale "
           "apparecchio parla («non sento niente», «la batteria si scarica subito»). Le persone nominate (mio figlio, "
           "mia nipote, uno al telefono) non contano. 2 = no: il problema o l'ordine è proprio per un'altra cosa, che la "
           "richiesta nomina: una parte della casa (porta, finestra, cancello, luce, acqua), un elettrodomestico, la "
           "caldaia, la macchina, il televisore o il decoder, il campanello, un orologio da polso o da muro, il telefono "
           "quando è lui che non va. Rispondi solo con il numero.")
THIS_PC_START = '{"parla_di": '
# One action alone, when the AI answered in words and the tiny model sees that one (Assistant._passed_over)
WANTS_IT = ("Mingo è l'assistente sul computer Windows di una persona che usa poco il computer. Ti do una frase della persona e una cosa che Mingo sa "
            "fare: dimmi se la persona sta chiedendo proprio quella cosa, anche con parole sue. 1 = sì. 2 = no: chiede un'altra cosa, parla d'altro o "
            "di un altro oggetto, racconta, o vuole solo un consiglio, una spiegazione, un testo. Rispondi solo con il numero.")
WANTS_START = '{"la_chiede": '
# the words an action picked by the AI needs, asked apart and only then (Assistant._arg)
ARG = ("Ti do una richiesta e l'azione scelta per farla. In «arg» copia dalla richiesta le parole che servono "
       "all'azione: per cercare o aprire un file, il suo nome o cosa c'è dentro; per ricordare, tutta l'informazione, "
       "con i nomi e i numeri; per cercare su internet, cosa cercare; per spiegare, la parola; per chiudere, il "
       "programma.")
ARG_START = '{"arg": "'  # the AI's answer begins so: it writes the words, up to the closing quote
# the last interpretation is always this one: the AI answers in words, Mingo does nothing on the PC. When it fits
# is said in CHOOSE, read once: in the list it would be read again for every request (0,6 s more)
CHAT = "rispondere a parole"
# what the rules can answer that the tiny model was not trained on, in plain words
SAID = {
    "check_url": "controllare se un sito o un link è sicuro", "remember_link": "ricordare un sito o un link",
    "remember_place": "ricordare in quale cartella del PC sta una cosa", "what_i_did": "dire cosa ha fatto Mingo prima",
    "privacy": "dire se Mingo manda i dati a qualcuno (no, restano sul PC)", "set_city": "cambiare la città del meteo",
    "send_to_phone": "mandare un messaggio scritto al telefono",
    "drive_upload": "caricare un file su Google Drive o mandarlo al telefono",
    "reminders_cancel": "cancellare un promemoria", "read_page": "riassumere una pagina internet (un link)",
    "agenda_add": "segnare un appuntamento in agenda", "agenda_list": "dire che impegni ho in agenda",
    "agenda_move": "spostare un appuntamento dell'agenda", "agenda_cancel": "cancellare un appuntamento dall'agenda",
    "calendar_connect": "collegare il calendario del telefono (Google o Outlook)",
    "dictation": "scrivere a voce (dettatura)", "empty_folder": "svuotare una cartella",
    "doc_live_stop": "smettere di correggere mentre scrivo", "open_shown": "aprire un file della lista appena mostrata",
    "doc_work": "correggere o schematizzare il documento aperto", "write": "correggere o riscrivere il testo incollato",
    "correct_file": "correggere gli errori dentro un file salvato", "convert_file": "convertire un file in un altro formato",
    # the system administrator's upkeep (2026-12-10): the tiny model was never trained on them
    "pc_do:repair_system": "riparare i file di Windows (SFC e DISM)", "pc_do:restore_point": "creare un punto di ripristino",
    "pc_do:memory_test": "controllare se la memoria RAM è difettosa", "pc_do:disk_health": "controllare la salute del disco",
    "pc_do:crash_report": "vedere le schermate blu e gli spegnimenti improvvisi",
    "pc_do:hibernation_off": "disattivare l'ibernazione per liberare spazio", "pc_do:hibernation_on": "riattivare l'ibernazione",
    "pc_do:update_apps": "aggiornare tutti i programmi", "pc_do:store_reset": "riparare il Microsoft Store che non scarica",
    "pc_do:network_reset": "rimettere a nuovo la rete di Windows", "pc_do:update_reset": "rimettere a nuovo Windows Update",
    "pc_do:battery_health": "controllare la salute della batteria",
    "fix_pc:sudden_restart": "il PC si spegne o si riavvia da solo",
}
# the actions that need words of the request to run (intent_from_llm): «cerca la bolletta» → «bolletta»
WITH_ARG = {"find_file", "read_file", "correct_file", "where_is", "recall", "remember_fact", "web_search", "explain",
            "close_program", "create_file", "remember_place"}


def describe(label: str) -> str:
    """What the person may want, in plain words: the tiny model's description (written as the person would say it),
    or the catalog's."""
    from mingo.understanding import classifier

    try:
        said = classifier.describe(label)
    except Exception:  # a missing model file: the words below
        said = ""
    from mingo import packages

    name = label.split(":")[0]
    return (OWN.get(label) or said or SAID.get(label) or SAID.get(name) or next((s.does for s in CORE if s.id == name and s.does), "")
            # a package's action: its words, without the note for the AI («; in arg …»). With the bare id the AI
            # that chooses dropped «group_files» for «riordinare una cartella» (2026-12-20)
            or next((s.does.split("; in arg")[0] for s in package_skills(packages.ALL) if s.id == name and s.does), "")
            or name)


# What only tells or shows something: a question may start it («quanta batteria ho?», «perché non si sente?»). All the
# rest changes the PC, the files, the agenda or what Mingo remembers: a question to know never starts it
# (Assistant._other_thing). A new action counts as one that changes things until it is written here. The last ones change
# how Mingo itself listens and speaks: their rules read whole sentences, questions too («mi stai ascoltando?»)
TELLS = {"chat", "niente", "dont_act", "help", "greeting", "thanks", "how_are_you", "privacy", "what_i_did", "howto",
         "fix_pc", "explain", "spell", "write", "time", "date", "countdown", "weather", "calc", "convert", "recall",
         "agenda_list", "reminders_list", "web_search", "read_page", "read_file", "find_file", "where_is", "open_shown",
         "undo_last", "space", "performance", "duplicates", "pc_security", "check_downloads", "check_url", "live_summary",
         "quiz_start", "pc_do:battery_level", "pc_do:battery_health", "pc_do:ip_address", "pc_do:pc_info",
         "pc_do:disk_health", "pc_do:crash_report", "smalltalk", "overheard", "listen", "speak_answers", "use_voice", "call_me"}


# What people ask by telling how things are («domani alle 10 ho il dentista», «la visita è stata annullata», «la mia
# città è Padova»). The other actions that change something need an order or a favour asked (asking.asks): «ho provato
# a mettere i pdf in una cartella» moves nothing before the AI has read it (Assistant._sure)
TOLD = {"keep_settings", "agenda_add", "agenda_move", "agenda_cancel", "calendar_connect", "reminder", "remember_fact", "remember_place",
        "remember_link", "set_city", "live_stop", "doc_live_stop"}


def changes(label: str) -> bool:
    """Does this action change something, more than telling or showing it?"""
    return label not in TELLS and label.split(":")[0] not in TELLS


# What Mingo looks up on this PC. The same words are in questions about the world («dove si fa il passaporto?», «il
# bluetooth acceso consuma tanto?»), where they fool the rules and the tiny model together: a question to know is read by
# the AI too, and its «in words» wins (Assistant._sure, _choose). 2026-12-26: of 501 sentences 11 more right, none lost
LOOKS = ("fix_pc", "find_file", "where_is", "space", "performance", "duplicates", "pc_security", "check_downloads")
# What only Mingo can tell, and the AI in its own words would make up: the hour, the weather, a sum, the agenda, what it was
# told, what it can do, who hears it
KNOWS = ("time", "date", "countdown", "weather", "calc", "convert", "agenda_list", "reminders_list", "recall", "what_i_did",
         "help", "privacy", "listen", "speak_answers", "use_voice", "call_me")


# Mingo's own ear and voice, said in ways the rules do not read («tappati le orecchie», «niente voce, solo scritto»). The
# tiny model never learnt them: a word of hearing or of speaking puts them among the AI's choices (Assistant._choose).
# Measured 2026-12-26 on 28 sentences never seen: from 7 right to 20
OWN = {
    "listen:on": "tenere il microfono di Mingo sempre acceso, per ascoltare quello che si dice nella stanza",
    "listen:off": "far smettere Mingo di ascoltare quello che si dice nella stanza",
    "listen:asked": "sapere se Mingo sta ascoltando o registra quello che si dice",
    "speak_answers:on": "avere le risposte di Mingo lette ad alta voce",
    "speak_answers:off": "far tacere Mingo: risposte solo scritte, non più a voce",
    # without this one «puoi parlare più lentamente» was «far tacere Mingo»
    "use_voice:asked": "cambiare come parla Mingo: più lento, più piano, un'altra voce",
}
HEARS = re.compile(r"\b(?:ascolt|orecchi|origli|registr|microfon|accorg|spi(?:a|i|ando|are|ate)\b|\b(?:che|tu) senta\b|"
                   r"sent(?:i|ire|irmi|irci|iss\w*|endo)\b(?!\s+(?:più\s+)?(?:i|il|la|le|l'|quest\w+|quell?\w*)\s*(?:suon|notific|rumor|music|audio|"
                   r"canzon|video|bip|allarm|avvis)))", re.I)  # «non farmi più sentire i suoni di Windows»
SPEAKS = re.compile(r"\b(?:zitt|mut[oai]\b|voce\b|parla\w*|rispo(?:nd|st)\w*)", re.I)


def own(text: str) -> list[str]:
    """What Mingo may be asked about its own ear and voice, by the words of the request."""
    return [label for label in OWN if (HEARS if label.startswith("listen") else SPEAKS).search(text)]


# the upkeep of the PC: about the computer like its problems, its orders and its guides
UPKEEP = ("performance", "space", "duplicates", "organize", "close_program", "check_downloads", "pc_security")


def choice(label: str) -> str:
    """A label as the AI that chooses reads it: «PC: » first when it is about this computer. Not the security guides:
    a scam, a call, a card are not the PC («mi ha chiamato uno della banca»)."""
    from mingo import packages

    kind, _, what = label.partition(":")
    on_pc = kind in ("fix_pc", "pc_do") or label in UPKEEP or (kind == "howto" and packages.area(what) != "security")
    return ("PC: " if on_pc else "") + describe(label)


def choose_prompt(text: str, options: list[str]) -> str:
    """The request and what the person may want, numbered from 1, the answer in words last; 0 is none of them."""
    listed = "\n".join(f"{i}) {words}" for i, words in enumerate([*options, CHAT], 1))
    return f"Richiesta: «{text}»\nInterpretazioni:\n{listed}\n0) nessuna di queste"


CHOOSE_START = '{"scelta": '  # the AI's answer begins so: the next token is the number
