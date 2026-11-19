"""Conversazione: saluti, «aiuto», «grazie», «come stai» e due chiacchiere libere con l'IA. Leggi README.md."""
import re
from datetime import datetime

from mingo.core.answer import HELP_EXAMPLES, reply, say_date
from mingo.core.intent import Intent
from mingo.core.memory import normalize

NAME = "conversation"
TITLE = "Conversazione"
EXAMPLES = ["ciao", "cosa sai fare?", "grazie mille", "come stai?", "chi era Garibaldi?"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

CHAT_LIVE = (
    "Oggi è {today}, sono le {now}.{city} Se ti chiedono notizie recenti, prezzi, risultati sportivi o altre cose "
    "che cambiano e non le sai, dillo e suggerisci di scrivere «cerca su internet» seguito dalla domanda."
)
CHAT_SYSTEM = (
    "Sei Mingo, un amico esperto di computer che aiuta persone non tecniche su Windows. "
    "Rispondi in un italiano corretto, semplice e naturale, con frasi complete, in massimo 5 frasi, senza termini "
    "tecnici. "
    "Non inventare informazioni: se non sai una cosa dillo. Non dire mai di aver fatto azioni sul PC. /no_think"
)


# ---- rules (their order is in router.RULES) ----------------------------------

GREET = r"(?:ciao|salve|buongiorno|buonasera|buonanotte|buona notte|hey|ehi|ei)(?: mingo| caro| cara)*[,!.? ]*"


def rule_greeting(raw, n, said, original):
    # «buonanotte mingo, vado a dormire»: a goodnight, never «sospendi il PC»
    if re.fullmatch(GREET + r"(?:(?:io )?(?:vado a dormire|vado a letto|a domani|ci sentiamo(?: domani)?|alla prossima)"
                    r"(?: mingo)?[!.? ]*)?", n):
        return Intent("greeting", {"night": True} if re.search(r"\b(?:buonanotte|notte|dormire|letto)\b", n) else {})


def rule_thanks(raw, n, said, original):
    # «grazie Mingo, sei stato bravissimo», «ok»
    if re.fullmatch(r"(grazie( mille| tante| infinite| di tutto)?|ti ringrazio|perfetto|ottimo|bravo|brava|gentilissimo|"
                    r"ok grazie|ok|okay)( mingo)?[,!.? ]*((sei|sei stato|sei stata)( proprio| davvero)? (bravissimo|bravissima|"
                    r"bravo|brava|gentilissimo|gentilissima|gentile|un tesoro|un angelo)( mingo)?[!.? ]*)?", n):
        return Intent("thanks")


def rule_how_are_you(raw, n, said, original):
    if re.fullmatch(f"(?:{GREET})?" + r"(come stai|come va|tutto bene|come ti senti)( mingo| caro| cara)?( oggi)?[?!. ]*", n):
        return Intent("how_are_you")


def rule_help(raw, n, said, original):
    # «aiuto» only alone or first: «…me le spieghi così lo aiuto?» is not asking what Mingo can do
    if re.match(r"(?:aiuto|help)\b", n) or re.search(r"\b(cosa sai fare|cosa puoi fare|come funzion\w*)\b", n):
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


def do_greeting(core, night: bool = False) -> dict:
    if night:
        return reply("Buonanotte! Riposa bene. Io resto qui se ti serve qualcosa.")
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


def do_smalltalk(core, text: str) -> dict | None:
    """Not understood and not about the PC («la lavatrice fa un rumore strano»): a kind word instead of «Non ho
    capito». Called by the core before «Non ho capito»; None when it may be a PC request after all."""
    from mingo.understanding import classifier

    n = normalize(text)
    if re.search(r"\b(leggi le mie|mandi (?:tutto|le mie|i miei)|mi spii|privacy)\b", n):
        return reply("No: tutto resta sul tuo computer, non mando niente in giro. Vado su internet solo quando me lo "
                     "chiedi tu, per esempio per il meteo.")
    try:
        label, p = (classifier.top(text, 1) or [("", 0)])[0]
    except Exception:  # a missing model file: just «Non ho capito»
        return None
    # «sì vai», «e poi?», «il primo» follow an answer: short or starting like a reply, they are not chit-chat
    if label != "niente" or p < 0.5 or PC_WORDS.search(n) or len(n.split()) < 6 \
            or re.match(r"(?:e|no|si|ok|quell\w*|non ho capito)\b", n):
        return None
    news = "Che bella notizia! " if re.search(r"\b(si sposa|sposat\w|laureat\w|promoss\w|e nat[oa]|content[oa]|felice)\b", n) else ""
    return reply(news + "Io mi occupo del computer, per questo non posso aiutarti. Se ti serve qualcosa sul PC, dimmelo!",
                 {"type": "chips", "items": HELP_EXAMPLES[:4]})


def do_chat(core, text: str) -> dict:
    now = datetime.now()
    live = CHAT_LIVE.format(today=say_date(now.date(), now.date()) + f" {now.year}",
                            now=f"{now.hour}:{now.minute:02d}",
                            city=f" L'utente abita a {core.settings.city}." if core.settings.city else "")
    short = (" Ti ha chiesto a voce: rispondi in una o due frasi brevi, senza elenchi; se serve dire di più, "
             "dillo nella seconda frase in poche parole.") if core.voice_mode else ""
    answer = core.llm.chat(CHAT_SYSTEM.replace(" /no_think", " ") + live + short + " /no_think", text,
                           max_tokens=160 if core.voice_mode else 400, temperature=0.4)
    return reply(answer)
