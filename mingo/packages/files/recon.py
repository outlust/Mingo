"""The «ricognizione»: how the person keeps a folder of theirs, understood by the AI the first time Mingo needs it and
written in Mingo's memory («Ordine.md» in the vault), so the next times it costs nothing and the person can correct it.

The user, 2026-12-09: Mingo must understand by itself that «scuola» is kept by school year and «1 anno» is the one of
now, that «1 anno» is kept by subject and a new subject gets its own folder; not be told rule by rule. The same holds
for clients, trips, children, suppliers: whatever the person divides a folder by (docs/piani/ordine-cartelle.md)."""
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from mingo.core.memory import normalize
from mingo.tools.finder import TOPICS
from . import user_style

log = logging.getLogger(__name__)
MIXED, PROGRAM, NONE = "vari", "programma", "nessuna"


@dataclass(frozen=True)
class Order:
    topic: str  # one of TOPICS, MIXED (things of many topics) or PROGRAM (a program's or a game's, not the person's)
    by: str = ""  # what the folders inside are divided by («materia», «cliente»); "" when not one way
    now: str = ""  # the folder inside for now, when they are periods (school years, classes, years)
    inside: tuple = ()  # the folders seen inside, sorted: when they change, Mingo looks again


RECON_SYSTEM = (
    "Guardi le cartelle di una persona per capire come le tiene in ordine. Per ogni cartella ti do il nome, le cartelle "
    "che ha dentro e qualche file. Rispondi per ognuna, nello stesso ordine:\n"
    "- argomento: di cosa è la cartella, una tra: " + ", ".join(TOPICS) + f"; «{MIXED}» se ha cose di argomenti diversi; "
    f"«{PROGRAM}» se è di un programma o di un gioco e non della persona;\n"
    "- divisa_per: come sono divise le cartelle che ha dentro, in una o due parole (per esempio materia, anno scolastico, "
    "classe, cliente, progetto, viaggio, persona, mese, fornitore); vuoto se non ne ha o non sono divise in un modo solo;\n"
    "- adesso: solo se le cartelle dentro sono periodi di tempo (anni scolastici, classi, semestri, anni) e le cose nuove "
    "vanno in quella di adesso: il suo nome, di solito l'ultima. Se sono viaggi, progetti, persone o altro, anche con un "
    "anno nel nome: vuoto. /no_think")
PLACE_SYSTEM = (
    "Metti in ordine i file di una persona. Il file va dentro una sua cartella, dove le cartelle sono divise per {by}. "
    "Rispondi con il nome della cartella giusta tra quelle che ci sono. Se nessuna va bene ma il file è di un altro {by}, "
    "il nome di una cartella nuova, corto e scritto come le altre. Se il file non è di un {by} in particolare: "
    f"«{NONE}». /no_think")
PLACE_SCHEMA = {"type": "object", "properties": {"cartella": {"type": "string", "maxLength": 60}}, "required": ["cartella"]}

_KNOWN: dict[str, Order] = {}  # folder → its order, this run; the memory's lines win (the person may have corrected them)
_PLACED: dict[tuple, str] = {}  # (file, size, mtime, folder) → the AI's answer: a plan made again asks nothing


class Recon:
    def __init__(self, llm, memory=None, can_ask=lambda: True):
        self.llm, self.memory, self.can_ask, self.calls = llm, memory, can_ask, 0
        if memory is not None:
            for path, (topic, by, now, inside) in memory.folder_orders().items():
                _KNOWN[path] = Order(topic, by, now, inside)

    def orders(self, sigs: list) -> dict[str, Order]:
        """The order of each folder, asking the AI once for all those not known yet or whose folders inside changed."""
        out, ask = {}, []
        for s in sigs:
            known = _KNOWN.get(str(s.path))
            if known and known.inside == tuple(sorted(s.subfolders)):
                out[str(s.path)] = known
            else:
                ask.append(s)
        for start in range(0, len(ask), 12):
            if self.llm is None or not self.can_ask():
                break
            chunk = ask[start:start + 12]
            try:
                found = self._ask_orders(chunk)
            except Exception:
                log.warning("AI could not look at the folders", exc_info=True)
                self.llm = None
                break
            for s, order in zip(chunk, found):
                _KNOWN[str(s.path)] = out[str(s.path)] = order
                if self.memory is not None:
                    self.memory.remember_folder_order(s.path, order.topic, order.by, order.now, order.inside)
        return out

    def _ask_orders(self, sigs: list) -> list[Order]:
        self.calls += 1
        lines = [f"{i}. «{s.name}» — dentro: {', '.join(s.subfolders[:12]) or 'niente'} — file: "
                 f"{', '.join(s.examples[:5]) or 'nessuno'}" for i, s in enumerate(sigs, 1)]
        item = {"type": "object", "properties": {
            "argomento": {"type": "string", "enum": list(TOPICS) + [MIXED, PROGRAM]},
            "divisa_per": {"type": "string", "maxLength": 30}, "adesso": {"type": "string", "maxLength": 60}},
            "required": ["argomento", "divisa_per", "adesso"]}
        schema = {"type": "object", "properties": {"cartelle": {"type": "array", "items": item, "minItems": len(sigs),
                                                                "maxItems": len(sigs)}}, "required": ["cartelle"]}
        raw = self.llm.chat(RECON_SYSTEM, "\n".join(lines), max_tokens=50 * len(sigs) + 20, temperature=0, schema=schema)
        out = []
        for s, it in zip(sigs, json.loads(raw)["cartelle"]):
            now = next((n for n in s.subfolders if normalize(n) == normalize(it.get("adesso", ""))), "")
            out.append(Order(it.get("argomento", MIXED), it.get("divisa_per", "").strip(), now, tuple(sorted(s.subfolders))))
        log.info("folders looked at: %s", [(s.name, o.topic, o.by, o.now) for s, o in zip(sigs, out)])
        return out

    def where(self, current, options: list, file: Path, read) -> Path | None:
        """Inside `current`: the folder this file goes in as the person divides it. One of `options`, a new folder beside
        them («storia» beside «biologia», «matematica»), or `current` itself when the file is of none in particular.
        None: nothing understood (no AI, or the folders inside are not divided one way). Not for an empty folder kept
        like its sibling («2 anno» like «1 anno»): asked that, the AI made «2 anno › 1 anno» (2026-12-09)."""
        order = self.orders([current]).get(str(current.path))
        if order is None or not order.by or not options:
            return None
        names = [o.name for o in options]
        inside = ", ".join(names)
        try:
            st = file.stat()
            key = (str(file), st.st_size, st.st_mtime, str(current.path))
        except OSError:
            key = None
        answer = _PLACED.get(key) if key else None
        if answer is None:
            if self.llm is None or not self.can_ask():
                return None
            self.calls += 1
            try:
                raw = self.llm.chat(
                    PLACE_SYSTEM.format(by=order.by),
                    f"Cartella: «{current.name}», divisa per {order.by}. Dentro: {inside}.\n"
                    f"File: {file.name}\nInizio del contenuto: {read()[:600] or '(vuoto)'}",
                    max_tokens=40, temperature=0, schema=PLACE_SCHEMA)
                answer = re.sub(r'[«»"<>:/\\|?*]', " ", json.loads(raw).get("cartella", "")).strip(" .")[:40].strip()
            except Exception:
                log.warning("AI could not place %s", file.name, exc_info=True)
                self.llm = None
                return None
            if key:
                _PLACED[key] = answer
        if not answer or normalize(answer) in (NONE, "nessuno", normalize(current.name)):
            return current.path
        same = _same(answer, options)
        if same is not None:
            return same.path
        if all(n == n.lower() for n in names):  # written as theirs: «storia» beside «biologia»
            answer = answer.lower()
        elif all(n[:1].isupper() for n in names):
            answer = answer[:1].upper() + answer[1:]
        return current.path / answer


def _same(answer: str, options: list):
    """The folder the AI named: the same name, or the only one whose name holds it or is held by it («4B» is «Classe 4B»),
    or the only one with most words in common."""
    a = normalize(answer)
    for test in (lambda n: n == a, lambda n: a in n or n in a):
        hit = [o for o in options if test(normalize(o.name))]
        if len(hit) == 1:
            return hit[0]
    words = user_style.words(answer)
    scored = sorted(((len(o.name_tokens & words), i) for i, o in enumerate(options)), reverse=True)
    if scored and scored[0][0] and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return options[scored[0][1]]
    return None
