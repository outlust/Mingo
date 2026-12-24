"""Conversazione: saluti, «aiuto», «grazie», «come stai» e due chiacchiere libere con l'IA. Leggi README.md."""
import re
from datetime import datetime

from mingo.core.answer import HELP_EXAMPLES, btn, reply, say_date
from mingo.core.intent import Intent
from mingo.core.memory import normalize

NAME = "conversation"
TITLE = "Conversazione"
EXAMPLES = ["ciao", "cosa sai fare?", "grazie mille", "come stai?", "chi era Garibaldi?"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
SKILLS = [{"id": "privacy", "does": "dire se Mingo manda a qualcuno i dati o quello che la persona scrive (no, restano sul PC)"},
          {"id": "what_i_did", "does": "dire le ultime cose che Mingo ha fatto sul PC (file spostati, cartelle riordinate)"}]

CHAT_LIVE = (
    "Oggi è {today}, sono le {now}.{city} Se ti chiedono notizie recenti, prezzi, risultati sportivi o altre cose "
    "che cambiano e non le sai, dillo e suggerisci di scrivere «cerca su internet» seguito dalla domanda."
)
CHAT_SYSTEM = (
    "Sei Mingo, un amico esperto di computer che aiuta persone non tecniche su Windows. "
    "Rispondi in un italiano corretto, semplice e naturale, con frasi complete, in massimo 5 frasi, senza termini "
    "tecnici. "
    "Non inventare informazioni: se non sai una cosa dillo. Non dire mai di aver fatto azioni sul PC, e nemmeno "
    "che non puoi farne. /no_think"
)


# ---- rules (their order is in router.RULES) ----------------------------------

DEAR = r"(?: mingo| caro| cara| tesoro| bello| bella| bellissimo| carissimo| carissima| amico mio| amico| mio| tesorino)"
GREET = r"(?:ciao|salve|buongiorno|buonasera|buonanotte|buona notte|hey|ehi|ei)" + DEAR + r"*[,!.? ]*"


def rule_greeting(raw, n, said, original):
    # «buonanotte mingo, vado a dormire»: a goodnight, never «sospendi il PC»
    if re.fullmatch(GREET + r"(?:(?:io )?(?:vado a dormire|vado a letto|a domani|ci sentiamo(?: domani)?|alla prossima)"
                    r"(?: mingo)?[!.? ]*)?", n):
        return Intent("greeting", {"night": True} if re.search(r"\b(?:buonanotte|notte|dormire|letto)\b", n) else {})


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
WHAT_I_DID = re.compile(r"(?:mingo,?\s+)?(?:cosa|che cosa|che) (?:hai fatto|hai sistemato|hai combinato|hai spostato|"
                        r"ho fatto con te)(?: (?:oggi|ieri|stamattina|questa settimana|di recente|da solo|mentre ero via|"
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
    return reply("No: tutto resta sul tuo computer, non mando niente in giro. Vado su internet solo quando me lo "
                 "chiedi tu, per esempio per il meteo.")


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


def do_chat(core, text: str) -> dict:
    """No action of Mingo does it: the AI answers, with the add-ons that fit the request (mingo/addons/).

    The system prompt never changes, so llama-server keeps it computed between requests; what changes (the
    add-ons, today's date, the city) goes into the user turn, before the request."""
    from mingo.understanding import addons, catalog, windows_kb

    picked = addons.pick(list(core.recent) or [text])
    addons.note_unscripted(text, picked)
    windows = windows_kb.note(text)  # the procedure from the list of 1002 Windows problems, when one is close
    does = windows_kb.action(text)  # and what Mingo does for it itself, as a button under the answer
    now = datetime.now()
    live = CHAT_LIVE.format(today=say_date(now.date(), now.date()) + f" {now.year}",
                            now=f"{now.hour}:{now.minute:02d}",
                            city=f" L'utente abita a {core.settings.city}." if core.settings.city else "")
    spoken = core.voice_mode and not picked.addons and not windows  # a mail, a formula, a procedure: read on screen
    short = (" Ti ha chiesto a voce: rispondi in una o due frasi brevi, senza elenchi; se serve dire di più, "
             "dillo nella seconda frase in poche parole.") if spoken else ""
    if core.from_voice:  # the recogniser may have written a word wrong (the user, 2026-12-18)
        short += (" La domanda è scritta da un riconoscimento vocale: se una parola sembra sbagliata, capisci cosa "
                  "voleva dire dal resto e rispondi a quello, senza parlare dell'errore.")
    # the last exchanges, as the request that leans on them gets them (understanding/context.py): «ora dentro 2 anno
    # crea cartelle per ogni materia» after a tidy was answered as if nothing had happened (2026-12-09)
    before = core.conversation.describe()
    before = f"[{before}]" if before else ""
    user = "\n\n".join(part for part in (addons.render(picked), windows, f"[{live}{short}]", before, text) if part)
    answer = core.llm.chat(CHAT_SYSTEM, user, max_tokens=160 if spoken else max(450 if windows else 400, picked.answer_tokens),
                           temperature=0.2 if picked.addons or windows else 0.4)
    if does:
        verb = "Controlla tu" if does.startswith("fix_pc:") else "Fallo tu"
        return reply(answer, {"type": "buttons", "buttons": [
            btn(f"{verb}: {catalog.describe(does)}", "guess", {"label": does, "text": text}, style="primary")]})
    return reply(answer)
