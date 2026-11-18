"""How an answer is built: its text, its blocks and its buttons. Apart from assistant.py so packages can use it."""
from datetime import date

WEEKDAYS = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
          "ottobre", "novembre", "dicembre"]


def btn(label: str, action: str, args: dict | None = None, style: str = "ghost", confirm: str | None = None) -> dict:
    return {"label": label, "action": action, "args": args or {}, "style": style, "confirm": confirm}


def reply(text: str, *blocks: dict, kind: str = "info") -> dict:
    return {"text": text, "blocks": [b for b in blocks if b], "kind": kind}


def url_block(verdict: dict) -> dict:
    titles = {"sicuro": "Sembra a posto", "attenzione": "Attenzione", "pericolo": "Pericolo: probabile truffa"}
    return {"type": "verdict", "level": verdict["level"], "title": f"{titles[verdict['level']]} · {verdict['host']}",
            "reasons": verdict["reasons"]}


# here and not in quotidiano: the chat (core) says today's date even with that package off
def say_date(d: date, today: date) -> str:
    text = f"{WEEKDAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]}"
    return text if d.year == today.year else f"{text} {d.year}"
