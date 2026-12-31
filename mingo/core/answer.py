"""How an answer is built: its text, its blocks and its buttons. Apart from assistant.py so packages can use it."""
import re
from datetime import date

WEEKDAYS = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
          "ottobre", "novembre", "dicembre"]


# the examples shown by «aiuto», the greeting and «non ho capito» (core and conversation package)
HELP_EXAMPLES = [
    "Trovami il pdf del contratto",
    "Metti in ordine la cartella Download",
    "Trova i file doppi",
    "Libera spazio sul disco",
    "Il PC è lento",
    "Correggi il file relazione.docx",
    "Questo sito è sicuro? poste-ita1iane.com",
    "Cerca su internet orari farmacia di turno",
    "Ricorda che le fatture sono in C:\\Lavoro\\Fatture",
    "Controlla i download",
    "Che tempo fa domani?",
    "Ricordami tra 10 minuti di togliere la pasta",
    "Quanti giorni mancano a Natale?",
    "Quanto fa il 22% di 350?",
]


def count(n: int, one: str, many: str) -> str:
    """«1 file messo da parte», «3 file messi da parte»: the number with the words that agree with it."""
    return f"{n} {one if n == 1 else many}"


def btn(label: str, action: str, args: dict | None = None, style: str = "ghost", confirm: str | None = None) -> dict:
    return {"label": label, "action": action, "args": args or {}, "style": style, "confirm": confirm}


def reply(text: str, *blocks: dict, kind: str = "info") -> dict:
    return {"text": text, "blocks": [b for b in blocks if b], "kind": kind}


# The first clause of an answer: not cut inside a name in quotes, «17:05», «spesa.txt», «dott. Rossi»
_CLAUSE = re.compile(r"(?:^\d+\. |«[^»]*»|\([^)]*\)|\b(?:dott|dr|sig|prof|avv|ing|geom|art|pag|es|ecc|n)\.(?= )|[.!?…:;](?=\S)|"
                     r"[^.!?…:;\n])+", re.I)
# Words an answer begins with that are no names: after «Signore, » they get their small letter. Before an apostrophe too
_SMALL = set("""il lo la i gli le l un uno una di a da in con su per tra fra del dello della dei degli delle dell al allo alla ai agli alle all
dal dallo dalla dai dagli dalle dall nel nello nella nei negli nelle nell sul sullo sulla sui sugli sulle sull io tu lui lei noi voi loro mi ti si
ci vi ne me te c d questo questa questi queste quest quello quella quelli quelle quel quell quei chi che cosa cos quale quali qual quanto quanta
quanti quante non no sì se quando mentre come com dove dov perché poi ora adesso oggi domani dopodomani ieri stasera stamattina ecco anche ancora
già forse certo purtroppo prima dopo qui così allora però ma e o ogni tutto tutti tutte nessun nessuno nessuna solo mi ho hai ha abbiamo hanno è
era erano sono sei siamo puoi può posso possono vuoi va vado vanno fai sto stai sta devi deve serve servono apro creo cerco spengo riavvio rimetto
metto tolgo sposto segno scrivo correggo controllo aggiorno svuoto blocco fermo salvo preparo leggo trovo copio mando chiudo accendo""".split())
_LONG = 45  # letters: a longer sentence is over before its «signore» comes
_OPENING = re.compile(r"(?:ok|va bene|sì|no|certo|fatto|perfetto|d'accordo|ciao|buongiorno|buonasera|scusa|mi dispiace), ", re.I)


def titled(text: str, title: str) -> str:
    """What Mingo says, with how the person wants to be called, once and where a good butler puts it: «Fatto, signore.»,
    «Ecco i file, signore: …», «Va bene, signore, …», «Signore, domani a Padova piove tutto il giorno, tra 4 e 9 gradi.»
    No title, or already there: the text as it is."""
    clause = _CLAUSE.match(text)
    if not title or not clause or re.search(rf"\b{re.escape(title)}\b", text, re.I):
        return text
    if opening := _OPENING.match(text):
        return f"{opening.group()}{title}, {text[opening.end():]}"
    head = clause.group().rstrip(" .!?…:;")
    first = re.match(r"\w+", head)
    if len(head) > _LONG and first and first.group().lower() in _SMALL:
        return f"{title[:1].upper()}{title[1:]}, {text[:1].lower()}{text[1:]}"
    return f"{head}, {title}{text[len(head):]}" if head else text


def settings_btn(label: str, page: str) -> dict:
    """A button that opens a Windows settings page (the pages are in fixit.SETTINGS)."""
    return btn(label, "fix_settings", {"page": page})


def checks(rows: list[tuple[bool | None, str]]) -> dict:
    """What Mingo looked at, one line each: ✓ fine, ✗ broken, • could not tell."""
    mark = {True: "✓", False: "✗", None: "•"}
    return {"type": "list", "items": [{"title": f"{mark[ok]} {text}"} for ok, text in rows]}


def together(answers: list[dict]) -> dict:
    """Several checks in one answer: all their texts and blocks, each button once, the worst kind wins."""
    if len(answers) == 1:
        return answers[0]
    blocks, seen = [], set()
    for a in answers:
        for b in a["blocks"]:
            if b.get("type") == "buttons":
                b = {**b, "buttons": [x for x in b["buttons"] if x["label"] not in seen]}
                seen.update(x["label"] for x in b["buttons"])
                if not b["buttons"]:
                    continue
            blocks.append(b)
    kinds = {a["kind"] for a in answers}
    kind = next((k for k in ("error", "warn", "ok") if k in kinds), "info")
    return reply("\n\n".join(a["text"] for a in answers if a["text"]), *blocks, kind=kind)


def undo_block(action_id: int | None) -> dict | None:
    """The «Annulla» button of something Mingo did (core.log)."""
    if not action_id:
        return None
    return {"type": "buttons", "buttons": [btn("Annulla", "undo", {"id": action_id})]}


def url_block(verdict: dict) -> dict:
    titles = {"sicuro": "Sembra a posto", "attenzione": "Attenzione", "pericolo": "Pericolo: probabile truffa"}
    return {"type": "verdict", "level": verdict["level"], "title": f"{titles[verdict['level']]} · {verdict['host']}",
            "reasons": verdict["reasons"]}


# here and not in the everyday package: the chat (conversation package) says today's date even with that package off
def say_date(d: date, today: date) -> str:
    text = f"{WEEKDAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]}"
    return text if d.year == today.year else f"{text} {d.year}"
