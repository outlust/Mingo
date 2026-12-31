"""Conversazione: saluti, «aiuto», «grazie», «come stai» e due chiacchiere libere con l'IA. Leggi README.md."""
import logging
import re
from datetime import datetime

from mingo.audio.speech import VOICES
from mingo.core.answer import HELP_EXAMPLES, btn, reply, say_date
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.engines.engine import EngineUnavailable

log = logging.getLogger(__name__)

NAME = "conversation"
TITLE = "Conversazione"
EXAMPLES = ["ciao", "cosa sai fare?", "grazie mille", "come stai?", "chi era Garibaldi?"]
SETTINGS = {"web_answers": "Cerca su internet le risposte alle domande"}
JOBS = {"read_ahead": {"every": 3600, "heavy": True}}
TOOLS = {}
USES = ["web_answer", "listening"]
SKILLS = [{"id": "privacy", "does": "dire se Mingo manda a qualcuno i dati o quello che la persona scrive (no, restano sul PC)"},
          {"id": "what_i_did", "does": "dire le ultime cose che Mingo ha fatto sul PC (file spostati, cartelle riordinate)"}]

# what the AI must know to answer about the microphone, or it makes it up («non ti ascolto mai»): as in do_privacy
EAR = re.compile(r"\b(?:parl(?:o|iamo)|dic(?:o|iamo))\b", re.I)  # with catalog.HEARS: «lo sai cosa dico a mio marito?»
EAR_OFF = " Adesso il microfono di Mingo è SPENTO: Mingo sente solo quando la persona preme il microfono per parlargli."
EAR_ON = (" Adesso il microfono di Mingo è ACCESO, perché la persona ha scelto «Ascolta sempre»: Mingo sente quello che si dice "
          "nella stanza, lo tiene in mente due minuti, non lo salva e non lo manda a nessuno{chime}.")
EAR_CHIME = "; va su internet solo la domanda che la persona fa ad alta voce quando è da sola"
EAR_LIVE = " Adesso il microfono è ACCESO: Mingo sta trascrivendo quello che si dice, come gli è stato chiesto."
CHAT_LIVE = "Oggi è {today}, sono le {now}.{city}"  # the only part that changes: read again at every request
# Is the answer on the internet? One token of the AI, ~0.4 s on the PC of 2026-12-24; 38 right of 40 questions written
# before measuring, the 2 wrong about the computer, which never goes to the internet anyway (COMPUTER)
WEB_JUDGE = (
    "Decidi se per rispondere bene alla richiesta serve cercare su internet. Scrivi 1 se chiede un'informazione sul "
    "mondo: fatti, persone, luoghi, date, orari, prezzi e costi, risultati, notizie, canzoni, film, libri e spettacoli, "
    "numeri di telefono, indirizzi, regole e pratiche di uffici, negozi e servizi. Scrivi 0 se è un saluto, una "
    "chiacchiera, un'opinione, un consiglio, un testo da scrivere, un conto o un aiuto sul computer, su Windows o su "
    "Mingo. /no_think"
)
# the computer's own words: Mingo answers those questions itself. Not PC_WORDS: «che documenti servono per il
# passaporto?», «chi ha scritto i promessi sposi?», «a che ora apre la posta?» are for the internet
COMPUTER = re.compile(r"\b(?:computer|pc|portatile|schermo|monitor|file|cartell[ae]|desktop|wi-?fi|stampante|mouse|"
                      r"tastiera|windows|cestino|chiavetta|usb|bluetooth|browser|excel|powerpoint)\b")
# asked to say more: the AI tells it whole with the conversation, not one more sentence of the internet
MORE = re.compile(r"\b(?:di piu|piu dettagli|nei dettagli|spiegami meglio|approfondisci|raccontami)\b")
# «manda una mail a Carla», «ordina una pizza»: the AI writes the mail, and on the screen it looks sent (2026-12-26)
LETTER = re.compile(r"^\W*(?:oggetto\s*:|(?:ciao|buon\s?giorno|buona\s?sera|salve|gentil\w+|spett\w*|egregi\w*|car[aeio]|carissim\w)\b"
                    r"[^\n.!?]{0,40},\s*\n)", re.I | re.M)
NOT_SENT = {"type": "tips", "items": [{"level": "media", "text": "È solo il testo: non l'ho mandato a nessuno. Copialo e invialo tu."}]}
CHAT_SYSTEM = (
    "Sei Mingo, un amico esperto di computer che aiuta persone non tecniche su Windows. "
    "Rispondi in un italiano corretto, semplice e naturale, con frasi complete, in massimo 5 frasi, senza termini "
    "tecnici. "
    "Non inventare informazioni: se non sai una cosa dillo. Se ti chiedono notizie recenti, prezzi, risultati sportivi "
    "o altre cose che cambiano e non le sai, dillo e suggerisci di scrivere «cerca su internet» seguito dalla domanda. "
    "Non dire mai di aver fatto azioni sul PC, e nemmeno che non puoi farne. /no_think"
)
# the same for who asks aloud and hears the answer. Apart, not added to the request: it never changes, so it is kept read
CHAT_ALOUD = (
    "Sei Mingo, un amico esperto di computer che aiuta persone non tecniche su Windows. La persona ti parla a voce e "
    "ascolta la risposta: rispondi in un italiano corretto, semplice e naturale, in una o due frasi brevi, senza elenchi "
    "e senza termini tecnici; se serve dire di più, dillo nella seconda frase in poche parole. "
    "Quello che dice è scritto da un riconoscimento vocale: se una parola sembra sbagliata, capisci cosa voleva dire dal "
    "resto e rispondi a quello, senza parlare dell'errore. "
    "Non inventare informazioni: se non sai una cosa, o cambia ogni giorno e non la sai, dillo. Non dire mai di aver "
    "fatto azioni sul PC, e nemmeno che non puoi farne. /no_think"
)
INSTRUCTIONS = (CHAT_SYSTEM, CHAT_ALOUD, WEB_JUDGE)  # the same at every request: the AI has them read (LocalLLM.always)


# ---- rules (their order is in router.RULES) ----------------------------------

DEAR = r"(?: mingo| caro| cara| tesoro| bello| bella| bellissimo| carissimo| carissima| amico mio| amico| mio| tesorino)"
GREET = r"(?:ciao|salve|buongiorno|buonasera|buonanotte|buona notte|hey|ehi|ei)" + DEAR + r"*[,!.? ]*"


# «vado a letto, a domani», «ci sentiamo lunedì»: a goodbye, the day in it is no appointment
BYE = (r"(?:(?:(?:io|adesso|ora|allora|e) )*(?:me ne )?vado(?: a (?:dormire|letto|nanna|riposare|casa))?|"
       r"per oggi (?:ho finito|basta)(?: cosi)?|(?:a|ci (?:ri)?(?:sentiamo|vediamo)(?: a)?) (?:domani|dopo|presto|"
       r"piu tardi|stasera|(?:lune|marte|mercole|giove|vener)di|sabato|domenica)|ci (?:ri)?sentiamo|alla prossima|"
       r"ti saluto|buon riposo|buona (?:serata|giornata|notte))(?: mingo)?[,!.? ]*")


def rule_greeting(raw, n, said, original):
    # «buonanotte mingo, vado a dormire»: a goodnight, never «sospendi il PC»
    if n and re.fullmatch(rf"(?:{GREET})?(?:{BYE})*(?:{GREET})?", n):
        return Intent("greeting", {"night": True} if re.search(r"\b(?:buonanotte|notte|dormire|letto)\b", n)
                      else {"bye": True} if re.search(BYE, n) else {})


def rule_thanks(raw, n, said, original):
    # «grazie Mingo, sei stato bravissimo», «ok»
    if re.fullmatch(r"(grazie( mille| tante| infinite| di tutto)?|ti ringrazio|perfetto|ottimo|bravo|brava|gentilissimo|"
                    r"ok grazie|ok|okay|sei (?:proprio |davvero |molto )?(?:bravo|brava|bravissimo|bravissima|gentile|gentilissimo|gentilissima|un tesoro|un amico|simpatico|simpatica))(?:" + DEAR + r")*[,!.? ]*((sei|sei stato|sei stata)( proprio| davvero)? (bravissimo|bravissima|"
                    r"bravo|brava|gentilissimo|gentilissima|gentile|un tesoro|un angelo)( mingo)?[!.? ]*)?", n):
        return Intent("thanks")


def rule_how_are_you(raw, n, said, original):
    if re.fullmatch(f"(?:{GREET})?" + r"(come stai|come va|tutto bene|come ti senti)( mingo| caro| cara)?( oggi)?[?!. ]*", n):
        return Intent("how_are_you")


# «cosa hai fatto oggi?», «che novità ci sono?»: what the menu's «Novità» shows, asked in words
WHAT_I_DID = re.compile(r"(?:mingo,?\s+)?(?:cosa|che cosa|che) (?:(?:mi |ci )?hai (?:fatto|sistemato|combinato|spostato|cancellato|toccato|cambiato)|"
                        r"ho fatto con te)(?: (?:oggi|ieri|prima|adesso|poco fa|stamattina|questa settimana|di recente|da solo|mentre ero via|"
                        r"per me))*\W*|(?:che |ci sono )?novita(?: ci sono| oggi)?\W*|(?:fammi vedere|mostrami) "
                        r"(?:cosa hai fatto|le novita)\W*")


# «ma i miei dati li mandi a qualcuno?», «mi spii?», «registri quello che dico?»: asked of Mingo (the verb is «tu»:
# «mandi», «invii», not the order «manda»), about the person's things. Before the AI: it read it as «cosa ricordi di…»
PRIVACY = re.compile(
    r"\b(?:privacy|mi spii|ci spii)\b|"  # where the things go, not what: «mi mandi il pdf al telefono?» is a request
    r"\b(?:mandi|invii|spedisci|vendi|passi|carichi|registri|salvi|conservi)\b.*"
    r"\b(?:a qualcuno|ad altri|agli altri|in giro|su internet|in rete|a google|a microsoft|sui server|nel cloud|fuori)\b|"
    r"\b(?:leggi|guardi) (?:le mie|i miei|tutto)\b.*\?|"
    r"\b(?:i miei dati|le mie cose|i miei file|le mie foto)\b.*\b(?:dove (?:vanno|finiscono)|al sicuro|chi li vede|"
    r"li vede qualcuno|vanno su internet)\b")


def rule_privacy(raw, n, said, original):
    if PRIVACY.search(n + ("?" if raw.rstrip().endswith("?") else "")):
        return Intent("privacy")


def do_privacy(core) -> dict:
    ear = "Il microfono lo accendo solo quando me lo chiedi tu."
    if core.tool("listening") and core.settings.job("always_listen"):
        ear = ("**Adesso però ti ascolto sempre**, te e chi è con te, perché hai acceso «Ascolta sempre»: mi serve per "
               "chiederti se segnare un appuntamento. Tengo in mente gli ultimi due minuti e poi li dimentico: non li "
               "salvo e non li mando a nessuno. Per farmi smettere premi «Smetti» nel menu.")
        if core.settings.job("chime_in"):
            ear += (" Una cosa sola va su internet: la domanda che fai ad alta voce quando sei da solo, se per risponderti devo "
                    "cercarla. Si spegne nelle impostazioni, in Quotidiano.")
    return reply("No: tutto resta sul tuo computer, non mando niente in giro. Vado su internet solo per quello che mi "
                 "chiedi tu: il meteo, o una domanda che cerco su DuckDuckGo (solo la domanda, senza il tuo nome). Se "
                 f"non vuoi che cerchi le risposte, spegnilo nelle impostazioni, in Conversazione.\n\n{ear}")


# «chiamami signora», «chiamami Anna», «non chiamarmi signore»: how Mingo calls the person when it speaks. Not «chiamami un
# taxi», «chiamami domani alle cinque», «chiamami Anna al telefono»: a title, or one or two names, and nothing else
_NOW = r"(?:da (?:ora|adesso|oggi)|d'ora)(?: in (?:poi|avanti))?"
CALL_ME = re.compile(
    rf"(?:(?:no|e|ma|invece|guarda|guarda che|{_NOW}) )*"
    r"(?:(?P<no>(?:puoi |potresti )?non (?:mi chiamare|chiamarmi|(?:voglio|mi piace) che (?:tu )?mi chiami)|(?:smetti|smettila|basta|piantala)(?: di)? chiamarmi)|"
    r"(?P<woman>(?:io )?(?:sono|non sono un signore ma))|"
    r"chiamami|mi (?:puoi|potresti) chiamare|(?:puoi|potresti) chiamarmi|(?:voglio|vorrei|preferisco|preferirei) che (?:tu )?mi chiam(?:i|assi))"
    rf" (?:(?:piu|pure|solo|semplicemente|invece|sempre|di nuovo|ancora|{_NOW}) )*(?P<name>.+?)(?: (?:invece|e basta|{_NOW}))*")
TITLES = re.compile(r"signor[ea]?|signorina|dottor(?:e|essa)?|prof|professor(?:e|essa)?|maestr[oa]|ingegnere|avvocat[oa]|architetto|capo|boss|"
                    r"nonn[oa]|papa|mamma|zi[oa]|amic[oa]|tesoro|comandante|presidente|maesta")
NO_NAME = re.compile(r"(?:un|uno|una|il|lo|la|i|gli|le|mi[oa]|al|allo|alla|alle|all|ai|a|di|da|per|se|quando|appena|tra|fra|verso|entro|prima|dopo|"
                     r"dopodomani|domani|domattina|stasera|stamattina|oggi|ora|adesso|subito|presto|tardi|spesso|piu|qui|qualcuno|nessuno|tutti|"
                     r"aiuto|taxi|uber|assistenza|ambulanza|polizia|carabinieri|pompieri|\w+di|sabato|domenica)\b")


def rule_call_me(raw, n, said, original):
    if re.fullmatch(r"(?:e )?(?:tu )?come mi chiami(?: tu)?\W*", n):
        return Intent("call_me")
    name = _wants_to_be_called(said)
    return None if name is None else Intent("call_me", {"name": name})


# Apart from the rule: heard puts misheard words back into those of the rules, and these are names and titles
def _wants_to_be_called(said: str) -> str | None:
    said, name = re.sub(r"\b(?:mingo|per favore|per piacere|grazie)\b", "", said, flags=re.I), None
    for part in filter(None, (" ".join(p.split()) for p in re.split(r"[,.;:!?]+", said))):
        m = CALL_ME.fullmatch(normalize(part))
        if not m:
            return None
        words = part.split()[normalize(part)[:m.start("name")].count(" "):][:m["name"].count(" ") + 1]
        if m["woman"]:
            if m["name"] not in ("una signora", "una signorina", "una donna", "una ragazza"):
                return None
            name = "signorina" if "signorina" in words else "signora"
        elif NO_NAME.match(m["name"]) or len(words) > 3 or not all(
                TITLES.fullmatch(normalize(w)) or w.isalpha() and (w[0].isupper() or len(words) == 1) for w in words):
            return None
        elif m["no"]:
            name = name or ""
        else:
            name = " ".join(w.lower() if TITLES.fullmatch(normalize(w)) else w[0].upper() + w[1:] for w in words)
    return name


def do_call_me(core, name: str | None = None) -> dict:
    """How Mingo calls the person when it speaks: the same as the field in «Personalizza Mingo»."""
    if name is None:
        now = core.sir("")
        return reply(f"Ti chiamo {now}. Se preferisci un altro modo, dimmi per esempio «chiamami Anna»." if now else
                     "Ti parlo senza usare un nome. Se ne vuoi uno, dimmi per esempio «chiamami Anna».")
    core.set_appearance({**core.settings.appearance, "call_me": name})
    return reply(f"Va bene, da adesso ti chiamo {name}." if name else "Va bene, non ti chiamo più così.", kind="ok")


# «cambia voce», «usa la voce di Fabio», «metti la voce più calda»: Mingo's own voice. Every word must be one of these: not
# «cambia la voce totale nella tabella», «la mia voce non si sente», «usa la voce per scrivere»
ANOTHER_VOICE = r"cambi\w*|scegli\w*|altr[ae]|diversa|nuova|voci|piace|noiosa|brutta|uomo|donna|maschile|femminile"
VOICE_WORD = re.compile(
    rf"{ANOTHER_VOICE}|(?:us[ai]|mett|prov|parl|legg|passa|sent)\w*|voce|mingo|per|favore|piacere|e|ma|no|non|che|quali|quale|"
    r"hai|fai|fare|fammi|sai|puoi|potresti|vorrei|voglio|preferisco|mi|con|alla|la|le|l|un|una|tua|tue|questa|di|a|da|piu|invece|adesso|ora")


def rule_voice(raw, n, said, original):
    return _voice_asked(n)


def _voice_asked(n: str) -> Intent | None:  # apart from the rule, for the same reason
    words = set(re.findall(r"\w+", n))
    called = {word: name for name, how in VOICES.items() for word in (name.lower(), how[0])}  # «Fabio», or what it is like
    if words & {"voce", "voci"} and all(word in called or VOICE_WORD.fullmatch(word) for word in words):
        name = None if "non" in words else next((called[word] for word in called if word in words), None)
        if name or re.search(rf"\b(?:{ANOTHER_VOICE})\b", n):
            return Intent("use_voice", {"name": name})


def do_use_voice(core, name: str | None = None) -> dict:
    """The voice Mingo speaks with: the same as the choice in «Personalizza Mingo»."""
    if not core.speaker.natural.usable():
        return reply("Su questo computer parlo con la voce che c'è già: la mia, che si può scegliere, qui non funziona.", kind="warn")
    if name is None:
        return reply(f"Adesso parlo con la voce di **{core.speaker.voice}**. Quale vuoi?", {"type": "list", "items": [
            {"title": who, "subtitle": f"voce {how[0]}", "buttons": [btn("Usa", "use_voice", {"name": who})]}
            for who, how in VOICES.items() if who != core.speaker.voice]})
    core.set_appearance({**core.settings.appearance, "voice": name})
    return reply(f"Va bene, da adesso parlo con la voce di **{name}**, {VOICES[name][0]}.",
                 {"type": "buttons", "buttons": [btn("Ascolta", "hear_voice")]}, kind="ok")


act_use_voice = do_use_voice


# «leggimi le risposte ad alta voce», «smetti di parlare», «rispondi solo per iscritto»: the switch of the settings. Every word
# must be one of these, as for the voice: not «leggimi il file», «non parlare di lavoro», «parla più piano»
SPEAK_WORD = re.compile(
    r"(?:legg|parl|rispond|smett|finisc|piant|accend|riaccend|attiv|riattiv|disattiv|spegn|torn|ricominci)\w*|risposte|tu[ae]|voce|alta|ad|a|la|le|"
    r"di|con|non|basta|piu|sempre|solo|soltanto|per|iscritto|scritto|scrivendo|quando|mi|ti|me|che|vorrei|voglio|puoi|potresti|mingo|favore|"
    r"piacere|e|ma|invece|adesso|ora")
QUIET = re.compile(r"\b(?:non|smett\w+|basta|finiscila|piantala)\b.*\b(?:legg\w+.*\brisposte|rispond\w+.*\bvoce|parl\w+ piu|piu parl\w+)\b|"
                   r"\b(?:smett\w+|basta|finiscila|piantala)(?: di)? parlare\b|\b(?:spegn|disattiv)\w+ la (?:tua )?voce\b|"
                   r"\brispond\w+ (?:solo|soltanto) (?:per |in |con lo )?(?:iscritto|scritto|scrivendo)\b")
ALOUD = re.compile(r"\blegg\w+.*\brisposte\b|\brispond\w+.*\bvoce\b|\b(?:ri)?(?:accend|attiv)\w+ la (?:tua )?voce\b|"
                   r"\b(?:torna|ricomincia) a (?:parlar|legger)\w+|\bparla\w* (?:sempre )?quando (?:mi )?rispondi\b")


def rule_speak_answers(raw, n, said, original):
    return _speak_answers_asked(n)


def _speak_answers_asked(n: str) -> Intent | None:  # apart from the rule, for the same reason
    words = " ".join(re.findall(r"\w+", n))
    if not words or not all(map(SPEAK_WORD.fullmatch, words.split())):
        return None
    quiet = QUIET.search(words)
    return Intent("speak_answers", {"on": not quiet}) if quiet or ALOUD.search(words) else None


def do_speak_answers(core, on: bool) -> dict:
    core.set_setting("speak_replies", on)
    return reply("Va bene, da adesso leggo le risposte ad alta voce." if on else
                 "Va bene, quando mi scrivi rispondo solo per iscritto. Se mi parli, ti rispondo a voce lo stesso.",
                 {"type": "buttons", "buttons": [btn("Non leggerle più" if on else "Leggile di nuovo", "speak_answers", {"on": not on})]}, kind="ok")


act_speak_answers = do_speak_answers


def rule_what_i_did(raw, n, said, original):
    if WHAT_I_DID.fullmatch(n):
        return Intent("what_i_did")


def do_what_i_did(core) -> dict:
    """The last things Mingo did (with «Annulla» where it can still be undone) and its news of the week."""
    import time

    week = time.time() - 7 * 86400
    done = [a for a in core.log.recent(20) if a["ts"] > week][:8]
    news = core.news.recent(4)
    if not done and not news:
        return reply("In questi giorni non ho fatto niente da solo: nessun file spostato, nessun avviso. Tutto tranquillo.")
    today = datetime.now().date()
    items = []
    for a in done:
        when = datetime.fromtimestamp(a["ts"])
        day = "oggi" if when.date() == today else say_date(when.date(), today)
        items.append({"title": a["summary"], "subtitle": f"{day} alle {when:%H:%M}" + (" · annullato" if a["undone"] else ""),
                      "buttons": [btn("Annulla", "undo", {"id": a["id"]})] if a["undoable"] else None})
    items += [{"title": i["text"], "subtitle": "avviso"} for i in news]
    return reply("Ecco cosa ho fatto ultimamente:", {"type": "list", "items": items})


def rule_help(raw, n, said, original):
    # «aiuto» only alone or first: «…me le spieghi così lo aiuto?» is not asking what Mingo can do
    # «come funzioni?», «come funziona questo programma?»: Mingo, not «come funziona lo spid?»
    if re.match(r"(?:aiuto|help)\b", n) or re.search(r"\b(?:cosa sai fare|cosa puoi fare|come funzioni)\b|\bcome funziona"
                                                    r"(?: mingo| quest\w (?:programma|app|applicazione|coso|cosa))?\W*$", n):
        return Intent("help")


# «non svuotare il cestino», «il wifi non lo staccare», «lascialo acceso», «ma adesso no»: the person says what
# NOT to do. Before the problems engine, which would see «cestino» or «wifi» and start a check.
DONT = re.compile(
    r"\b(?:non|mai)\s+(?:(?:lo|la|li|le|mi|ti|ci|me lo|me la)\s+)?(?:spegnere|svuotare|cancellare|staccare|riavviare|"
    r"toccare|togliere|eliminare|buttare|chiudere|disattivare|spostare|disinstallare|formattare|fare (?:niente|nulla))\b"
    r"|\b(?:lascia|lascialo|lasciala|lasciali|lasciale)\s+(?:stare|perdere|acces[oaie]|cosi)\b|\blo lascio acces[oa]\b|\b(?:ma|pero)\s+(?:adesso|ora|oggi|per ora)\s+no\b")


def rule_dont_act(raw, n, said, original):
    if DONT.search(n) and not re.match(r"(?:ma\s+)?(?:come|perche|cosa|posso|si puo)\b", n):  # «come faccio a non…» is a question
        return Intent("dont_act", {"bin": bool(re.search(r"\b(cestino|cancell|elimin|butt)", n))})


def do_dont_act(core, bin: bool = False) -> dict:
    extra = " Io non cancello mai niente senza chiedertelo." if bin else ""
    return reply("Va bene, non tocco niente." + extra, kind="ok")


def do_greeting(core, night: bool = False, bye: bool = False) -> dict:
    if night:
        return reply("Buonanotte! Riposa bene. Io resto qui se ti serve qualcosa.")
    if bye:
        return reply("A presto! Io resto qui se ti serve qualcosa.")
    return reply("Ciao! Sono qui. Dimmi cosa ti serve, a voce o scrivendo.",
                 {"type": "chips", "items": HELP_EXAMPLES[:6]})


def do_thanks(core) -> dict:
    return reply("Di niente! Se ti serve altro, sono qui.")


def do_how_are_you(core) -> dict:
    return reply("Tutto bene, grazie! Il tuo PC è tranquillo e io sono pronto. Cosa facciamo?",
                 {"type": "chips", "items": HELP_EXAMPLES[:4]})


def do_help(core) -> dict:
    return reply(
        "Ecco cosa so fare. Tutto resta sul tuo PC: niente abbonamenti, niente dati mandati in giro.",
        {"type": "list", "items": [{"title": t, "chip": t} for t in HELP_EXAMPLES]},
    )


PC_WORDS = re.compile(r"\b(computer|pc|portatile|schermo|monitor|file|cartell\w*|internet|wifi|stampa\w*|mouse|tastiera|"
                      r"programm\w*|app|finestr\w*|mail|posta|password|chiavetta|usb|cuffie|audio|volume|alza\w*|"
                      r"abbass\w*|foto|video|mingo|cestino|whatsapp|document\w*|scriv\w*|scritt\w*|apri\w*|excel|word)\b")


GOOD_NEWS = re.compile(r"\b(si sposa|sposat\w|laureat\w|promoss\w|e nat[oa]|diplomat\w|aspetta un bambino|"
                       r"aspettiamo un bambino|sono diventat[oa] (?:nonn[oa]|bisnonn[oa]))")


def do_smalltalk(core, text: str) -> dict | None:
    """Not understood and not about the PC («la lavatrice fa un rumore strano»): a kind word instead of «Non ho
    capito». Called by the core before «Non ho capito»; None when it may be a PC request after all."""
    from mingo.understanding import classifier

    n = normalize(text)
    if PRIVACY.search(n + "?"):  # what the rule missed: asked without «?»
        return do_privacy(core)
    if GOOD_NEWS.search(n) and not PC_WORDS.search(n):  # «mio nipote si è laureato!»: even when it is short
        return reply("Che bella notizia! Complimenti! Se ti serve qualcosa sul PC, sono qui.")
    try:
        label, p = (classifier.top(text, 1) or [("", 0)])[0]
    except Exception:  # a missing model file: just «Non ho capito»
        return None
    # «sì vai», «e poi?», «il primo» follow an answer: short or starting like a reply, they are not chit-chat
    if label != "niente" or p < 0.5 or PC_WORDS.search(n) or len(n.split()) < 6 \
            or re.match(r"(?:e|no|si|ok|quell\w*|non ho capito)\b", n):
        return None
    news = "Che bella notizia! " if re.search(r"\b(content[oa]|felice)\b", n) else ""
    return reply(news + "Io mi occupo del computer, per questo non posso aiutarti. Se ti serve qualcosa sul PC, dimmelo!",
                 {"type": "chips", "items": HELP_EXAMPLES[:4]})


def wants_internet(core, text: str) -> bool:
    """The AI says whether the answer is on the internet (a fact, a price, a time, a result) rather than a chat, an
    opinion, a text to write or help with the PC."""
    try:
        p = core.llm.next_token(WEB_JUDGE, text, '{"internet": ')
    except EngineUnavailable:
        raise  # no AI: the core says so, as for any answer
    except Exception:  # the AI's yes or no failing must not stop the answer: it answers with what it knows
        log.exception("the AI did not say whether to search the internet")
        return False
    return p.get("1", 0.0) > p.get("0", 0.0)


def do_chat(core, text: str) -> dict:
    """No action of Mingo does it: the AI answers, with the add-ons that fit the request (mingo/addons/).

    The system prompt never changes, so llama-server keeps it computed between requests; what changes (the
    add-ons, today's date, the city) goes into the user turn, before the request."""
    from mingo.understanding import addons, catalog, windows_kb

    picked = addons.pick(list(core.recent) or [text])
    addons.note_unscripted(text, picked)
    windows = windows_kb.note(text)  # the procedure from the list of 1002 Windows problems, when one is close
    does = windows_kb.action(text)  # and what Mingo does for it itself, as a button under the answer
    # «quanto costa il passaporto?», «chi ha vinto lo scudetto?»: the answer is looked for on the internet (the user,
    # 2026-12-24), not made up by the AI. Never for the PC: Mingo knows it, and a page of results does not. A procedure
    # of the 1002 problems close to the request is no reason not to search («quando inizia l'ora legale?» is close to
    # «Mettere l'ora legale»): only one Mingo does itself (`does`)
    search = core.tool("web_answer")
    if search and core.settings.job("web_answers") and not picked.addons and not does \
            and not COMPUTER.search(normalize(text)) and not MORE.search(normalize(text)) and wants_internet(core, text):
        try:
            found = search(core, text)
        except OSError:  # no internet: the AI answers with what it knows
            found = None
        if found:
            return found
    now = datetime.now()
    live = CHAT_LIVE.format(today=say_date(now.date(), now.date()) + f" {now.year}",
                            now=f"{now.hour}:{now.minute:02d}",
                            city=f" L'utente abita a {core.settings.city}." if core.settings.city else "")
    if EAR.search(text) or catalog.HEARS.search(text):
        chime = EAR_CHIME if core.settings.job("chime_in") else ""
        live += (EAR_LIVE if core.live_status() else EAR_ON.format(chime=chime) if core.settings.job("always_listen") else EAR_OFF) \
            + " Se te lo chiedono, rispondi solo con questi fatti."
    spoken = core.voice_mode and not picked.addons and not windows  # a mail, a formula, a procedure: read on screen
    # the recogniser may have written a word wrong (the user, 2026-12-18)
    heard = (" La domanda è scritta da un riconoscimento vocale: se una parola sembra sbagliata, capisci cosa voleva "
             "dire dal resto e rispondi a quello, senza parlare dell'errore.") if core.from_voice and not spoken else ""
    # the last exchanges, as the request that leans on them gets them (understanding/context.py): «ora dentro 2 anno
    # crea cartelle per ogni materia» after a tidy was answered as if nothing had happened (2026-12-09)
    before = core.conversation.describe()
    before = f"[{before}]" if before else ""
    user = "\n\n".join(part for part in (addons.render(picked), windows, f"[{live}{heard}]", before, text) if part)
    answer = core.llm.chat(CHAT_ALOUD if spoken else CHAT_SYSTEM, user, max_tokens=160 if spoken else max(450 if windows else 400, picked.answer_tokens),
                           temperature=0.2 if picked.addons or windows else 0.4)
    if does:
        verb = "Controlla tu" if does.startswith("fix_pc:") else "Fallo tu"
        return reply(answer, {"type": "buttons", "buttons": [
            btn(f"{verb}: {catalog.describe(does)}", "guess", {"label": does, "text": text}, style="primary")]})
    return reply(answer, NOT_SENT) if LETTER.search(answer) else reply(answer)


# ---- jobs (JOBS; run by the core's engines/background.py) ------------------------------------------------

def job_read_ahead(core) -> None:
    """The AI reads its instructions while nobody is asking (about 45 s, once on each PC and after an update that changes
    them): or the first questions wait for it. Not the small AI of the weak PCs, never started ahead."""
    if core.llm.status().get("chooses"):
        core.llm.keep_read()
