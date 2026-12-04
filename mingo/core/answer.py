"""How an answer is built: its text, its blocks and its buttons. Apart from assistant.py so packages can use it."""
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
