"""Memoria: ricorda fatti, link e posti delle cose, e li ritrova quando li chiedi. Leggi README.md."""
import json
import logging
import os
import re
from pathlib import Path

from mingo.core.answer import btn, reply, url_block
from mingo.core.config import home_dir, user_folders
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.tools import browser, security
from mingo.tools.browser import URL_RE, find_url

NAME = "memory"
TITLE = "Memoria"
EXAMPLES = ["ricordati che il commercialista si chiama Rossi", "cosa sai del commercialista?",
            "ricordati che le fatture sono in Documenti", "ricordati il link della banca www.bancaditalia.it"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []

log = logging.getLogger(__name__)

RECALL_SYSTEM = ("Ti do una domanda e le cose che l'utente ti ha chiesto di ricordare, numerate. Quali righe "
                 "rispondono alla domanda, anche con parole diverse (ragioniere = commercialista)? Rispondi solo con "
                 "i numeri. Una riga va bene solo se risponde davvero a quella domanda (le chiavi non dicono dove hai "
                 "parcheggiato): se nessuna risponde, lista vuota. /no_think")
RECALL_SCHEMA = {"type": "object", "properties": {"righe": {"type": "array", "items": {"type": "integer"}}},
                 "required": ["righe"]}


# ---- rules (their order is in router.RULES) ----------------------------------

PATH_RE = re.compile(r"([a-zA-Z]:[\\/][^\n\"']*|\\\\[^\n\"']+|~[\\/][^\n\"']*|/[^\s\"'][^\n\"']*)")


def _after(pattern: str, text: str) -> str:
    m = re.search(pattern, text, re.I)
    return text[m.end():].strip(" :,.?!\"'«»") if m else ""


def rule_remember_place(raw, n, said, original):
    from mingo.understanding.router import FOLDER_WORDS, find_folder_word  # inside: the router imports this package

    m = re.match(r"(?:mingo,?\s+)?ricorda(?:ti)?\s+(?:che\s+)?(?:le |i |gli |la |il |lo |l')?(.+?)\s+(?:sono|è|e'|stanno|si trovano|si trova|li tengo|le tengo|lo tengo|la tengo|tengo)\s+(?:in|nella cartella|nel|nella|dentro|su)\s+(.+)$", raw, re.I)
    if m:
        place = m.group(2).strip(" .\"'«»")
        sub = re.match(r"(?:(?:la\s+)?cartella\s+)?(\w+)\s*[\\/]\s*(.+)", place)
        label = sub and FOLDER_WORDS.get(normalize(sub.group(1)))
        if label:  # «Documenti\Bollette»: the sub-folder stays, the handler finds Documenti on this PC
            return Intent("remember_place", {"name": m.group(1).strip(), "path": label + "\\" + sub.group(2)})
        path_m = PATH_RE.search(place)
        folder = find_folder_word(place) if not path_m else None
        if path_m or folder:
            return Intent("remember_place", {"name": m.group(1).strip(), "path": path_m.group(0).strip() if path_m else folder})


def rule_remember_link(raw, n, said, original):
    url = find_url(raw)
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


def do_remember_place(core, name: str, path: str) -> dict:
    label, _, rest = path.partition("\\")  # «Documenti\Bollette» from the router: a sub-folder of Documenti
    folders = user_folders()
    folder = folders[label] / rest if label in folders else Path(os.path.expandvars(os.path.expanduser(path)))
    folder = Path(os.path.abspath(folder))  # «Documenti\..\..\Windows» must not slip past the checks below
    home = home_dir()
    if folder.parent == folder or folder == home or folder in home.parents:
        # a whole disk or the whole home would become «personal»: duplicates and tidying would touch programs
        return reply(f"{folder} è troppo grande: dimmi una cartella più precisa, per esempio Documenti\\Bollette.",
                     kind="warn")
    inside = folder.relative_to(home) if folder.is_relative_to(home) else folder  # tests keep the home in AppData\Temp
    top = folder.parts[1].lower() if len(folder.parts) > 1 else ""
    if any(p.lower() == "appdata" for p in inside.parts) or top in ("windows", "program files", "program files (x86)", "programdata"):
        # programs live there: duplicates, tidying and quarantine would move their files
        return reply(f"{folder} è una cartella di Windows o dei programmi: dimmi una cartella tua, per esempio "
                     "Documenti\\Bollette.", kind="warn")
    core.memory.remember_place(name, folder)
    note = "" if folder.exists() else " (attenzione: questa cartella ora non esiste)"
    core.index.build_async()
    return reply(f"Fatto! Mi ricorderò che «{name}» sono in {folder}{note}. Cercherò lì per primo.", kind="ok")


def do_remember_fact(core, fact: str) -> dict:
    core.memory.remember_fact(fact)
    return reply(f"Me lo segno: «{fact}».", {"type": "buttons", "buttons": [btn("Apri la memoria", "open_vault")]}, kind="ok")


def do_remember_link(core, name: str, url: str) -> dict:
    verdict = security.check_url(url)
    if verdict["level"] == "pericolo":
        return reply("Non salvo questo link: sembra un sito truffa.", url_block(verdict), kind="error")
    core.memory.remember_link(name, browser.normalize_url(url))
    return reply(f"Salvato il link «{name}».", kind="ok")


def recall_by_meaning(core, query: str) -> list[tuple[str, str]]:
    # the AI picks the remembered lines that answer, by meaning; the lines are shown as you wrote them
    facts = core.memory.facts()
    if not facts or core.llm.status()["state"] not in ("ready", "running"):
        return []
    numbered = "\n".join(f"{i}. {line}" for i, (_, line) in enumerate(facts, 1))
    try:
        raw = core.llm.chat(RECALL_SYSTEM, f"Domanda: {query}\n\nCose da ricordare:\n{numbered}",
                            max_tokens=60, temperature=0, schema=RECALL_SCHEMA)
        picked = [n for n in json.loads(raw).get("righe", []) if isinstance(n, int) and 1 <= n <= len(facts)]
    except Exception:
        log.exception("recall by meaning failed")
        return []
    return [facts[n - 1] for n in dict.fromkeys(picked)][:5]


def do_recall(core, query: str) -> dict:
    hits = core.memory.recall(query) or core.memory.recall_loose(query) or recall_by_meaning(core, query)
    place = core.memory.find_place(query)
    if place:
        hits.insert(0, ("Luoghi", f"{place[0]}: {place[1]}"))
    link = core.memory.links().get(normalize(query))
    if link:
        hits.insert(0, ("Link", f"{query}: {link}"))
    if not hits:
        return reply(f"Non ho niente in memoria su «{query}».")
    return reply("Ecco cosa ricordo:", {"type": "list", "items": [{"title": t, "subtitle": f"da {src}"} for src, t in hits]})


def act_open_vault(core) -> dict:
    return core.act("open_location", {"path": str(core.memory.root)})  # the files package's button


def act_save_note(core, title: str, text: str) -> dict:
    path = core.memory.save_note(title, text)
    return reply(f"Salvato in «{path.name}».", {"type": "buttons", "buttons": [btn("Mostra", "open_location", {"path": str(path)})]}, kind="ok")
