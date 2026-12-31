"""Sicurezza: link e file sospetti, protezione del PC, file messi da parte, Defender e i comandi truffa (ClickFix). Leggi README.md."""
import re
from pathlib import Path

from mingo.core.answer import btn, reply, url_block
from mingo.core.config import IS_WINDOWS, user_folders
from mingo.core.intent import Intent
from mingo.tools import security
from mingo.tools.browser import find_url

from . import windows  # the ClickFix guards (was tools/clickfix.py): in windows.py, so heard.py does not read its texts

NAME = "security"
TITLE = "Sicurezza"
EXAMPLES = ["questo sito è sicuro? www.poste-italiane-verifica.com", "controlla i download", "il mio pc è protetto?",
            "l'antivirus è attivo?"]
# the yes/no of the two guards, shown in Impostazioni; when one changes, the core calls start()
SETTINGS = {"download_guard": "Sorveglia i file che scarichi",
            "clickfix_guard": "Blocca i comandi truffa copiati dai siti (ClickFix)"}
JOBS = {}
USES = []
SKILLS = [{"id": "check_url", "does": "controllare se un sito o un link è sicuro o è una truffa; in arg il link",
           "arg": "url"}]


def ignore_restored(core, paths: list[Path]) -> None:
    """Files put back by «Annulla» in Download: the download guard does not warn about them as if new."""
    guard = state(core)["guard"]
    if guard:
        guard.ignore(paths)


TOOLS = {"ignore_restored": ignore_restored}


def state(core) -> dict:
    """The three guards in core.state: the Download watch, the clipboard guard and the command sentinel."""
    return core.state.setdefault(NAME, {"guard": None, "clipboard": None, "sentinel": None})


def start(core) -> None:
    """When Mingo starts, and when one of SETTINGS changes: each guard on or off as the settings say."""
    set_download_guard(core, core.settings.job("download_guard"))
    set_clickfix_guard(core, core.settings.job("clickfix_guard"))


def stop(core) -> None:
    set_download_guard(core, False)
    set_clickfix_guard(core, False)


# Scams: a fixed warning, nothing done (a button at most). Tried by rule_scam before everything else, and by the
# core's «come si fa» engine (howto.ORDER). (id, what the sentence says, the answer, extra: {"do": request}).
# Things that happened, told as they happened («ho cliccato un link strano»): a guide each, in problems.ORDER
PROBLEMS = [
    {"id": "clicked_link", "group": "Truffe",
     "about": r"\b(?:link|collegamento|allegato|sito)\b",
     "broken": r"\bho\s+(?:cliccato|aperto|premuto|toccato|schiacciato)\b",
     "examples": ["ho cliccato su un link strano", "ho aperto un allegato strano", "ho premuto un link che mi hanno mandato"],
     "guide": "Chiudi la pagina. Se non hai scritto niente (password, dati della carta, codici) di solito non succede "
              "niente. Se li hai scritti: chiama subito la banca al numero sulla carta e cambia la password, dal telefono "
              "o da un altro computer. Se hai scaricato un file, dimmi «controlla i download».",
     "first": False},
    {"id": "strange_mail", "group": "Truffe",
     "about": r"\b(?:mail|email|messaggio|sms|messaggino|posta)\b",
     "broken": r"\b(?:stran\w*|sospett\w*|fals\w*|finta|finto|truff\w*|minacc\w*|urgent\w*)\b",
     "examples": ["mi è arrivata una mail strana dalle poste", "ho ricevuto un messaggio sospetto", "è arrivata una mail falsa"],
     "guide": "Non cliccare niente e non rispondere. Una mail è falsa quando mette fretta («entro 24 ore»), promette premi, "
              "minaccia (conto bloccato, multa), ha errori di italiano o chiede dati, codici o soldi. Banche e Poste non "
              "chiedono mai dati per mail. Se dice di essere un parente con un numero nuovo, chiamalo al numero che avevi. "
              "Se c'è un indirizzo, scrivimelo e lo controllo senza aprirlo.",
     "first": False},
    {"id": "stolen_password", "group": "Truffe",
     "about": r"\b(?:password|account|profilo|facebook|whatsapp|mail|posta)\b",
     "broken": r"\b(?:rubat\w*|hackerat\w*|bucat\w*|clonat\w*|violat\w*)\b",
     "examples": ["mi hanno rubato la password", "mi hanno hackerato facebook", "mi hanno bucato la mail"],
     "guide": "Cambia subito la password da un dispositivo sicuro (per esempio il telefono): entra nel sito › «Account» o "
              "Impostazioni › «Sicurezza» › «Cambia password», e scegline una nuova, lunga, mai usata altrove. Se la "
              "stessa password la usavi anche altrove, cambiala anche lì. Se c'entra la banca, chiamala subito.",
     "first": False},
    {"id": "mail_login", "group": "Posta",
     "about": r"\b(?:mail|email|posta|gmail|libero|outlook|hotmail)\b",
     "broken": r"non\s+(?:riesco\s+(?:piu\s+)?ad?\s+)?(?:entr\w*|acced\w*)|non\s+mi\s+fa\s+(?:piu\s+)?entrare|password\s+sbagliat\w*",
     "examples": ["non riesco a entrare nella mail", "la mail non mi fa entrare", "dice password sbagliata nella posta"],
     "guide": "Controlla che Bloc Maiusc sia spento (la password distingue maiuscole e minuscole). Poi premi «Password "
              "dimenticata?» sotto il campo della password: ti mandano un codice sul telefono o su un'altra mail per "
              "sceglierne una nuova. Se pensi che qualcuno te l'abbia rubata, cambiala da lì e dimmelo.",
     "first": False},
]

HOWTO = [
    ("scam", r"\b(?:mail|email|messaggio|sms|dice|scritto|scrivono|chiamat\w*)\b.*\bho\s+vinto\b|\bpagare\s+(?:solo\s+)?la\s+spedizione\b|"
             r"\b(?:mail|messaggio|sms|pacco)\b.*\bdati\s+della\s+carta\b|"
             r"\b(?:pacco|corriere)\b.*\b(?:un|due|tre|pochi|[1-5])\s+euro\b",  # «il pacco è fermo, devo pagare due euro»
     "È una truffa. Nessuno regala telefoni o premi. Non cliccare, non mettere i dati della carta e non pagare niente, "
     "neanche 2 euro di spedizione. Cancella il messaggio.", None),
    ("scam_link", r"\blink\b.*\b(?:pacco|giacenza|rimborso|inps|corriere)\b|\b(?:pacco|giacenza|rimborso|inps|corriere)\b.*\blink\b|"
                  # «un sms delle poste con un link»: who it says it is, and a link
                  r"\b(?:sms|messaggio|messaggino|mail|email|whatsapp)\b.*\b(?:poste|banca|inps|agenzia|entrate|amazon|"
                  r"enel|tim|vodafone|bartolini|brt|gls|dhl|sda|ups|polizia|carabinieri|comune)\b.*\blink\b",
     "Non aprirlo: è una truffa molto comune. Corrieri, INPS e banche non mandano link per pacchi o rimborsi. "
     "Cancella il messaggio. Se vuoi, scrivimi l'indirizzo del link e lo controllo senza aprirlo.", None),
    ("phishing", r"\b(?:capire|riconoscere|accorgermi|sapere)\b.*\b(?:mail|email|messaggio|sms)\b.*\b(?:fals\w*|finta|vera|vero|truff\w*)\b",
     "Una mail è falsa quando mette fretta («entro 24 ore»), promette premi, minaccia (conto bloccato, multa), ha "
     "errori di italiano, arriva da un indirizzo sconosciuto o chiede dati, codici o soldi. Nel dubbio non cliccare niente "
     "e chiedi a qualcuno di fiducia, o a me.", None),
    ("fake_virus_popup", r"\b(?:finestr\w*|pagina|schermata|scritta|avviso)\b.*\b(?:chiama\w*|telefona\w*|virus|infettat\w*)\b|"
                         r"\b(?:mcafee|norton|avast|antivirus)\b.*\bscadut\w*.*\bpaga\w*",
     "È una truffa: è una pagina internet, non un virus vero. Non chiamare il numero e non pagare niente. Chiudi il "
     "browser: premi Ctrl+Maiusc+Esc, scegli il browser e «Termina attività». Se non si chiude, spegni il PC tenendo "
     "premuto il tasto di accensione. Poi, se vuoi, controllo io se il PC è protetto.",
     {"do": "controlla se il pc è protetto"}),
    # all three: a call, from the bank or Microsoft, asking for a code or to get in
    ("scam_call", r"(?=.*\b(?:chiamat\w*|telefono|telefonat\w*)\b)(?=.*\b(?:banca|microsoft|poste|windows)\b)"
                  r"(?=.*\b(?:codic\w*|entrar\w*|password|pin|collegar\w*|install\w*|bonific\w*)\b)",
     "Riattacca. La banca, le Poste e Microsoft non chiedono mai codici e non chiedono di entrare nel computer. Non "
     "dare nessun codice. Se hai dubbi, chiama tu la banca al numero scritto sulla carta.", None),
    ("scam_remote_access", r"(?=.*\b(?:anydesk|teamviewer|supremo|ultraviewer|rustdesk|quick\s?support)\b)"
                           r"(?=.*\b(?:banca|poste|hanno|signore|signora|tizio|tecnico|microsoft|chiesto|detto|operatore)\b)|"
                           r"\bmi\s+stanno\s+entrando\b|\b(?:qualcuno|stanno)\b.*\bentra\w*\s+nel\s+(?:mio\s+)?(?:pc|computer)\b",
     "Stacca subito internet: con «Fallo tu» spengo il Wi-Fi (se c'è il cavo di rete, staccalo). Poi disinstalla "
     "AnyDesk o il programma che ti hanno fatto mettere, chiama la banca al numero scritto sulla carta e cambia le "
     "password da un altro dispositivo, per esempio il telefono.", {"do": "spegni il wifi"}),
    ("scam_clicked", r"\bho\s+(?:messo|scritto|dato|inserito|detto)\s+(?:anche|pure)\s+(?:la\s+(?:mia\s+)?password|il\s+(?:mio\s+)?(?:pin|codice(?!\s+fiscale)|iban)|i\s+(?:miei\s+)?dati)\b|"
                     r"\b(?:gli|le|li)\s+ho\s+dato\s+(?:il\s+(?:pin|codice|numero)|i\s+dati)\s+della\s+(?:mia\s+)?carta\b|"
                     r"\bho\s+(?:cliccato|aperto|premuto)\b.*\b(?:link|mail|messaggio)\b.*\b(?:password|dati|carta|codice|pin)\b",
     "Chiama subito la banca al numero scritto sulla carta e fai bloccare l'accesso. Poi cambia la password, dal "
     "telefono o da un altro computer. Non rispondere più a quel messaggio.", None),
    ("change_email_password", r"\b(?:rubat\w*|hackerat\w*|bucat\w*)\b.*\b(?:posta|mail|email|account)\b|"
                              r"\bmail\s+che\s+non\s+ho\s+mandato\b",
     "Cambia subito la password della posta: entra nella posta dal sito (per esempio Gmail o Libero) › «Account» o "
     "Impostazioni › «Sicurezza» › «Cambia password», e scegline una nuova, lunga, mai usata altrove. Nella stessa "
     "pagina attiva la «verifica in due passaggi»: quando qualcuno prova a entrare ti arriva un codice sul telefono. "
     "Avvisa i tuoi contatti di non aprire le mail che non hai mandato tu.", None),
    # a program sent as a document (.exe, .pdf.exe), or a .zip someone fears: «come mando uno zip per mail» stays a guide
    ("dangerous_file", r"(?=.*\b(?:exe|scr|vbs)\b)(?=.*\b(?:allegat\w*|mail|email|pericolos\w*|virus|arrivat\w*|ricevut\w*|mandat\w*)\b)|"
                       r"\b(?:pdf|doc|docx|jpg|jpeg|png|xls|xlsx|txt|zip)\s+(?:exe|scr|vbs|bat|cmd|js)\b|"  # «fattura.pdf.exe»
                       r"(?=.*\b(?:zip|rar)\b)(?=.*\b(?:pericolos\w*|virus|truff\w*)\b)",
     "Attenzione: un file che finisce con .exe (anche se prima c'è scritto .pdf) è un programma, non un documento, e "
     "uno .zip mandato per mail spesso nasconde un virus. Non aprirlo e cancellalo. Se l'hai già scaricato, con "
     "«Fallo tu» controllo io la cartella Download.", {"do": "controlla i download"}),
    ("pirate_program", r"(?=.*\b(?:scaricat\w*|installat\w*)\b)(?=.*\b(?:partite\s+gratis|film\s+gratis|crack\w*|craccat\w*|pirat\w*)\b)",
     "I programmi per vedere partite o film gratis spesso portano virus. Disinstallalo: Impostazioni › App › App "
     "installate, ordina per data, trova il programma e premi «Disinstalla». Poi, con «Fallo tu», controllo io i file "
     "scaricati.", {"do": "controlla i download", "settings": "ms-settings:appsfeatures"}),
    ("found_usb", r"\bchiavett\w*\b.*\b(?:per\s+terra|per\s+strada|di\s+chi)\b|\b(?:per\s+terra|per\s+strada)\b.*\bchiavett\w*",
     "No, non metterla nel computer: una chiavetta trovata in giro può contenere virus, a volte è lasciata apposta. "
     "Portala al banco informazioni o a chi gestisce il negozio.", None),
    ("virus_shutdown", r"\bspeng\w*\b.*\bvirus\b.*\b(?:va|vanno|passa|sparisce|toglie)\b",
     "No, spegnere non toglie un virus. Con «Fallo tu» ti faccio vedere se la protezione del PC è attiva.",
     {"do": "controlla se il pc è protetto"}),
    ("card_cloned", r"\b(?:carta|bancomat)\b.*\b(?:clonat\w*|rubat\w*|persa)\b|\bclonat\w*\b.*\b(?:carta|bancomat)\b",
     "Chiama subito la tua banca per bloccare la carta: il numero è sul retro della carta, nell'app della banca o sul "
     "contratto. Dal computer io non posso vedere i movimenti della carta.", None),
]


# ---- rules (their order is in router.RULES) ----------------------------------

# «mi è arrivato un messaggio delle poste, il pacco è fermo e devo pagare due euro»: a message that came, who it says it is and what
# it wants, all three. Maybe it is a true one («la mail dell'Enel con la bolletta da pagare»): the guide says how to tell, not «è una truffa»
_WRITTEN = (r"\b(?:sms|messagg\w+|mail|email|whatsapp|scritt[oa]|scriv\w+)\b",
            r"\b(?:arrivat\w*|ricevut\w*|dice|dicono|(?:mi|ci) (?:ha|hanno) (?:scritt|mandat|inviat|chiest)\w*|(?:mi|ci) (?:scriv|mand|chied)\w+)\b",
            r"\b(?:poste|banca|inps|agenzia|entrate|corriere|pacco|spedizione|multa|polizia|carabinieri|amazon|enel|(?:mio|il) conto|carta|"
            r"(?:numero nuovo|nuovo numero|cambiato (?:il )?numero))\b",
            r"\b(?:pag\w+|euro|soldi|bonifico|dati|codic[ei]|pin|password|iban|ricaric\w+|clicc\w+|bloccat\w+)\b")
_LOOK_AT_IT = re.compile(r"\b(?:trova|cerca|stampa|apri|salva|scarica|leggi)\w*\b")


def rule_scam(raw, n, said, original):
    # «ho vinto un iphone», «link per il pacco in giacenza»: the warning first, before any check or action
    from mingo.tools import howto

    text = howto._plain(said)
    for gid, rx, _, _ in HOWTO:
        if gid == "scam_link" and find_url(raw):
            continue  # with the address written, rule_url_check looks at it
        if re.search(rx, text):
            return Intent("howto", {"topic": gid})
    if all(re.search(rx, text) for rx in _WRITTEN) and not _LOOK_AT_IT.search(text) and not find_url(raw):
        return Intent("fix_pc", {"problem": "strange_mail"})


def rule_url_check(raw, n, said, original):
    url = find_url(raw)
    if url and re.search(r"\b(sicur|affidabil|truff|fidar|phishing|vero|falso|controll|verific|virus|pericol)|"
                         r"\b(?:posso|si puo|devo|e il caso di) (?:aprir|cliccar|visitar|entrar)|\blo posso (?:aprire|cliccare)", n):
        return Intent("check_url", {"url": url})


def rule_url_any(raw, n, said, original):
    url = find_url(raw)
    if url:
        return Intent("check_url", {"url": url})


def rule_pc_security(raw, n, said, original):
    if re.search(r"\b(pc|computer|portatile)\b.*\b(protett|sicur|al sicuro)|\bantivirus\b.*\b(attiv|acces|funzion|aggiornat)|"
                 r"\b(controlla|verifica)\b.*\b(sicurezza|protezione)\b.*\b(pc|computer)|\bfirewall\b|"
                 # «ho l'antivirus?», «controlla se il computer ha virus», «dimmi che il computer è a posto»
                 r"\b(ho|c'? ?e) l'? ?antivirus\b|\b(controlla|verifica)\b.*\b(pc|computer|portatile)\b.*\bvirus|"
                 r"\b(pc|computer|portatile) (e|sia) a posto\b|"
                 r"\b(?:pc|computer|portatile)\b.*\b(?:ha|hanno|ci sono|c'? ?e|preso)\b.*\bvirus\b|"
                 r"\b(?:sono|siamo|e) (?:protett\w*|al sicuro) (?:dai|contro i|dagli) (?:virus|hacker|attacchi)\b|"
                 r"^(?:ho|ci sono|c'? ?e|ho preso|abbiamo preso|ha preso) (?:dei |i |un |qualche |qualcosa come un )?virus\W*$", n):
        return Intent("pc_security")


def rule_check_downloads(raw, n, said, original):
    if re.search(r"\b(controlla|verifica|scansiona)\b.*\b(download|scaricat|virus)", n) \
            or re.search(r"\bscaricat\w*\b.*\b(virus|malware|pericolos|sicur)", n) \
            or re.search(r"\b(sicur|pericolos)\w*\b.*\bfile\b.*\b(download|scaricat)", n):  # «è sicuro il file X nei download?»
        return Intent("check_downloads")


# ---- the guards ----------------------------------------------------------------------------

def set_clickfix_guard(core, enabled: bool) -> None:
    s = state(core)
    if enabled and not s["clipboard"]:
        s["clipboard"] = windows.ClipboardGuard(lambda *a: on_clickfix_clipboard(core, *a))
        s["sentinel"] = windows.CommandSentinel(lambda *a: on_clickfix_command(core, *a),
                                                 allowed=core.settings.clickfix_allowed)
        if not (s["clipboard"].start() and s["sentinel"].start()):
            s["clipboard"] = s["sentinel"] = None
    elif not enabled and s["clipboard"]:
        s["clipboard"].stop()
        s["sentinel"].stop()
        s["clipboard"] = s["sentinel"] = None


def set_download_guard(core, enabled: bool) -> None:
    s = state(core)
    if enabled and not s["guard"]:
        s["guard"] = security.DownloadGuard(user_folders()["Download"], lambda result: on_download_alert(core, result))
        if not s["guard"].start():
            s["guard"] = None
    elif not enabled and s["guard"]:
        s["guard"].stop()
        s["guard"] = None


def on_clickfix_clipboard(core, text: str, source: str, reasons: list[str]) -> None:
    site = source.replace(".exe", "").capitalize()
    message = (f"Una pagina aperta in {site} ha copiato di nascosto un comando pericoloso: "
               + ", ".join(reasons) + ". L'ho tolto dagli appunti: se ti chiede di premere Win+R e Ctrl+V, è una truffa.")
    core.news.add("shield", message, [btn("Era voluto, ripristina", "restore_clipboard", style="ghost",
                                          confirm="Rimetto il comando negli appunti? Fallo solo se l'hai copiato tu da un sito di cui ti fidi.")],
                  key="clickfix")
    core.events.push({"type": "security_alert", "text": message})
    core.notify("Truffa bloccata", "Una pagina web ha provato a farti eseguire un comando pericoloso. L'ho bloccato.")


def on_clickfix_command(core, command: str, reasons: list[str], parent: str = "", opener: str = "") -> None:
    started = {"explorer.exe": "da Esegui (Win+R) o da Esplora file", "cmd.exe": "da una finestra del Prompt dei comandi",
               "windowsterminal.exe": "dal Terminale", "openconsole.exe": "dal Terminale",
               "conhost.exe": "da una finestra di comandi"}.get(parent.lower(), f"da {parent}" if parent else "")
    if opener and opener.lower() not in ("explorer.exe", parent.lower()):
        started += f" (aperta da {opener})"  # the program that opened the command window
    message = (f"Ho fermato un comando pericoloso avviato {started}: " + ", ".join(reasons)
               + f". Il comando era: «{windows.shorten(command)}». Se te l'ha chiesto una pagina web («verifica di "
               "non essere un robot»), era una truffa. Se invece l'hai lanciato tu e sai cos'è, puoi permetterlo.")
    core.news.add("shield", message, [
        btn("Controlla i download", "chat", {"text": "controlla i download"}, style="primary"),
        btn("Era mio, permettilo", "clickfix_allow", {"command": command}, style="ghost",
            confirm="Non lo blocco più. Fallo solo se il comando l'hai scritto tu o viene da un programma di cui ti fidi."),
    ], key="clickfix_cmd")
    core.events.push({"type": "security_alert", "text": message})
    core.notify("Comando pericoloso fermato", "Ho bloccato un comando che stava per scaricare un programma sospetto.")


def on_download_alert(core, result: dict) -> None:
    verdict = file_verdict(result, from_guard=True)
    core.events.push({"type": "download_alert", "message": verdict})
    core.news.add("shield", f"Hai scaricato «{result['name']}»: " + result["reasons"][0], verdict.get("buttons"))


def file_verdict(result: dict, from_guard: bool = False) -> dict:
    titles = {"sicuro": "File scaricato", "attenzione": "Attenzione a questo file", "pericolo": "File pericoloso"}
    buttons = [btn("Mettilo da parte", "quarantine_file", {"path": result["path"]}, style="danger" if result["level"] == "pericolo" else "ghost")]
    if IS_WINDOWS:
        buttons.insert(0, btn("Controlla con Windows Defender", "defender_scan", {"path": result["path"]}, style="primary"))
    prefix = "Hai appena scaricato " if from_guard else ""
    return {"type": "verdict", "level": result["level"], "title": f"{titles[result['level']]}: {prefix}{result['name']}",
            "reasons": result["reasons"], "buttons": buttons}


# ---- intents ------------------------------------------------------------------------------------

def do_check_url(core, url: str) -> dict:
    verdict = security.check_url(url)
    buttons = [btn("Apri il sito", "open_url", {"url": url}, style="primary")] if verdict["level"] == "sicuro" else []
    return reply("Ecco cosa ne penso di questo indirizzo:", url_block(verdict),
                 {"type": "buttons", "buttons": buttons} if buttons else None)


def do_check_downloads(core) -> dict:
    folder = user_folders()["Download"]
    if not folder.exists():
        return reply("Non trovo la cartella Download.", kind="warn")
    recent = sorted((p for p in folder.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)[:40]
    results = [security.check_file(p) for p in recent]
    flagged = [r for r in results if r["level"] != "sicuro"]
    if not results:
        return reply("Nella cartella Download non ci sono file da controllare.", kind="ok")
    if not flagged:
        many = f"gli ultimi {len(results)} file scaricati" if len(results) > 1 else "l'ultimo file scaricato"
        return reply(f"Ho controllato {many}: nessun segnale di pericolo.", kind="ok")
    verb = "merita" if len(flagged) == 1 else "meritano"
    return reply(f"Su {len(results)} file scaricati, {len(flagged)} {verb} attenzione:",
                 *[file_verdict(r) for r in flagged[:10]], kind="warn")


def do_pc_security(core) -> dict:
    """Is this PC protected? What Windows' own Security Center says, in plain words."""
    data = security.pc_status()
    if data is None:
        return reply("Questo controllo funziona su Windows: qui non posso chiedere a Sicurezza di Windows.", kind="warn")
    checks = security.judge_status(data)
    if not checks:
        return reply("Windows non mi ha risposto sulla sicurezza (forse un altro programma la gestisce).", kind="warn")
    worst = "pericolo" if any(c["level"] == "pericolo" for c in checks) else \
        "attenzione" if any(c["level"] == "attenzione" for c in checks) else "ok"
    title = {"ok": "Il tuo PC è protetto.", "attenzione": "Il PC è protetto, ma c'è una cosa da sistemare.",
             "pericolo": "Attenzione: il PC non è del tutto protetto."}[worst]
    items = [{"title": ("✅ " if c["level"] == "ok" else "⚠️ ") + c["text"]} for c in checks]
    return reply(title, {"type": "list", "items": items},
                 {"type": "buttons", "buttons": [btn("Controlla anche i file scaricati", "chat", {"text": "controlla i file scaricati"})]},
                 kind="ok" if worst == "ok" else "warn")


# ---- buttons -----------------------------------------------------------------------------------

def act_quarantine_file(core, path: str) -> dict:
    return core.quarantine([Path(path)], "Ho messo da parte un file sospetto")


def act_defender_scan(core, path: str) -> dict:
    result = security.defender_scan(Path(path))
    return reply(result["text"], kind="error" if result.get("threat") else "ok" if result["ok"] else "warn")


def act_clickfix_allow(core, command: str) -> dict:
    """«Era mio»: this exact command is never stopped again (the others still are)."""
    if command not in core.settings.clickfix_allowed:
        core.settings.clickfix_allowed.append(command)
        core.settings.save()
    if state(core)["sentinel"]:
        state(core)["sentinel"].allowed.add(windows.normalize(command))
    return reply("Va bene: questo comando non lo blocco più. Rilancialo pure.", kind="ok")


def act_restore_clipboard(core) -> dict:
    guard = state(core)["clipboard"]
    if guard and guard.restore():
        return reply("Ho rimesso il comando negli appunti.", kind="warn")
    return reply("Non c'è niente da ripristinare.")
