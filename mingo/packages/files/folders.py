"""«Ora dentro 2 anno crea cartelle per ogni materia»: new folders in a folder of the person, found by its name among
theirs, named as they would. Asked by the user on 2026-12-09, when Mingo answered it with a how-to for the PC.

Which ones «per ogni materia» means, Mingo understands from what the person already has: the folders of that kind
beside it («1 anno › biologia, matematica»), and with the AI the files that are in it («tema storia» → «storia»)."""
import json
import os
import re
import unicodedata
from pathlib import Path

from mingo.core.config import user_folders
from mingo.core.memory import normalize
from . import user_style

ROOTS = ("Desktop", "Documenti", "Immagini", "Download")
PLACE = r"(?:dentro|in|nella|nel|nei|sotto|sul|sulla)\s+(?:(?:la|il|alla|al)\s+)?(?:cartella\s+)?"
# «crea cartelle», «creami tre cartelle», «fai una cartella nuova»: not «crea un file nella cartella …»
ASK = re.compile(rf"\b(?:crea|creami|fammi|fai|prepara|preparami|aggiungi)\s+(?:{PLACE}\w+\s+)?(?:(?:una?|delle|la|le|tante|alcune|altre?|"
                 r"nuov[ae]|\d+|due|tre|quattro|cinque|sei|dieci)\s+)*cartell[ae]\b(?! (?:clinic|esattorial|medic)[ah])")
# between «cartella» and its name. After the first ones everything is the name («Regali per Anna», «Viaggio in Grecia»)
CALLED = re.compile(r"\W*(?:nuov[ae]\s+|vuot[ae]\s+)?(?:(?:chiamat|intitolat|nominat)[ae]|(?:di|dal|col|con|con il)\s+nome|"
                    r"(?:(?:che|e)\s+)?(?:(?:si|la|le)\s+)?(?:chiam|nomin|intitol)\w+)\s+")
BEFORE = re.compile(r"\W*(?:(?:nuov|vuot)[ae]\b\W*)*(?:una?\s+)?(?:(?:per|di|con)\s+)?(?:(?:le|la|il|lo|i|gli)\s+|l['’]\s*)?")
AFTER = re.compile(r"\s+(?:per|che|dove|cosi|in cui)\s.*")
MANNERS = re.compile(r"(?:[\W_]|\b(?:per favore|per piacere|grazie|mingo)\b)+$")
NAMES_SYSTEM = (
    "Una persona vuole dentro una sua cartella una cartella per ogni {kind}. Ti do le cartelle di quel tipo che ha già "
    "fatto accanto e i file che ci sono dentro. Rispondi con i nomi delle cartelle da fare: quelle che usa già, più "
    "quelle che servono per i file che ci sono. Corti e scritti come i suoi. /no_think")
NAMES_SCHEMA = {"type": "object", "properties": {"cartelle": {"type": "array", "items": {"type": "string", "maxLength": 40},
                                                              "maxItems": 20}}, "required": ["cartelle"]}


def asked(text: str) -> bool:
    return bool(ASK.search(normalize(text)))


def _theirs(root: Path, depth: int = 4):
    """The person's folders under root, as deep as depth, not hidden ones, programs', Windows' or Mingo's own."""
    stack = [(root, 0)]
    while stack:
        folder, level = stack.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for e in entries:
            if e.is_dir(follow_symlinks=False) and not e.name.startswith((".", "$")) \
                    and normalize(e.name) not in user_style.SKIP_NAMES:
                yield Path(e.path)
                if level + 1 < depth:
                    stack.append((Path(e.path), level + 1))


def place(text: str) -> tuple[list[Path], str]:
    """The folders the request means («dentro 2 anno»: «Desktop › scuola › 2 anno»), and the words that named it.
    More than one when the person has several folders by that name."""
    n = normalize(text)
    roots = {normalize(k): p for k, p in user_folders().items() if k in ROOTS}
    best, words = [], ""
    for root in roots.values():
        for folder in _theirs(root):
            name = normalize(folder.name)
            if len(name) >= 2 and re.search(rf"\b{PLACE}{re.escape(name)}\b", n):
                if len(name) > len(words):
                    best, words = [folder], name
                elif name == words:
                    best.append(folder)
    if not best:
        from mingo.tools.finder import close

        said = re.findall(rf"\b{PLACE}(\w+)", n)
        for word, root in roots.items():
            if word in said or any(len(s) >= 5 and close(s, word) for s in said):  # «sul dekstop», typed or heard
                return [root], word
    return best, words


def _flat(text: str) -> str:
    """The text small and without accents, letter for letter: what is found in it is cut from the text as it was said."""
    return "".join((unicodedata.normalize("NFKD", c.lower()) or c)[0] for c in text)


def wanted(text: str, place_words: str) -> tuple[list[str], str]:
    """The names said, as they were said («le cartelle Storia, Inglese e Latino»), or, «una per ogni materia», the kind
    («materia»)."""
    for m in reversed(list(re.finditer(rf"\b{PLACE}{re.escape(place_words)}\b", _flat(text))) if place_words else []):
        text = text[:m.start()] + text[m.end():]
    flat = _flat(text)
    kind = re.search(r"\bper\s+(?:ogni|ciascun[ao]?)\s+(?:tipo\s+di\s+)?(\w+)(\s*:)?", flat)
    if kind:  # «una per ogni figlio: Marco, Giulia e Paolo»
        return (names(text[kind.end():]), "") if kind.group(2) else ([], kind.group(1))
    said = re.search(r"\bcartell([ae])\b", flat)
    return names(text[said.end():], one=said.group(1) == "a") if said else [], ""


def names(said: str, one: bool = False) -> list[str]:
    """The names in what was said after «cartella», or as an answer to «Come la chiamo?». one: a folder alone, and
    «Dolci e torte» is its name."""
    end, called, out = MANNERS.search(_flat(said)), CALLED.match(_flat(said)), []
    said = said[called.end() if called else 0:end.start() if end else None]
    for part in [said] if one else re.split(r"[,;]|\s+ed?\s+", said):
        part = part[BEFORE.match(_flat(part)).end():] if not called else part
        if not called and (more := AFTER.search(_flat(part))):
            part = part[:more.start()]
        out.append(part.strip(" «»\"'“”.,:;"))
    return [name for name in out if name]


def elsewhere(text: str) -> bool:
    """Is a place named, that is none of the person's folders («sulla chiavetta»)? Not inside a name («Viaggio in Grecia»)."""
    flat = _flat(text)
    folder = re.search(r"\bcartell[ae]\b", flat)
    called = folder and CALLED.search(flat, folder.end())
    return bool(re.search(rf"\b{PLACE}\w", flat[:called.start()] if called else flat))


def like_it(folder: Path) -> list[str]:
    """The folders of the same kind beside `folder`: the ones inside its siblings («2 anno» → what «1 anno» holds)."""
    names: list[str] = []
    try:
        siblings = sorted((p for p in folder.parent.iterdir() if p.is_dir() and p != folder), key=lambda p: p.name)
    except OSError:
        return names
    for s in siblings:
        for p in sorted(s.iterdir(), key=lambda p: p.name.lower()):
            if p.is_dir() and normalize(p.name) not in {normalize(x) for x in names}:
                names.append(p.name)
    return names


def names_for(folder: Path, kind: str, llm=None) -> list[str]:
    """«Una per ogni materia» in `folder`: the ones the person already makes beside it, and with the AI the ones its
    files need. Without the AI only the first."""
    have = like_it(folder)
    files = sorted(p.name for p in folder.iterdir() if p.is_file()) if folder.is_dir() else []
    out = list(have)
    if llm is not None and files:
        try:
            raw = llm.chat(NAMES_SYSTEM.format(kind=kind),
                           f"Cartella: «{folder.name}»\nCartelle di questo tipo che ha già: {', '.join(have) or 'nessuna'}\n"
                           f"File dentro: {', '.join(files[:30])}", max_tokens=200, temperature=0, schema=NAMES_SCHEMA)
            for name in json.loads(raw).get("cartelle", []):
                clean = safe(name)
                if clean and normalize(clean) not in {normalize(x) for x in out} | {normalize(folder.name)}:
                    out.append(clean)
        except Exception:  # the AI is optional here: what the person already has is enough to start
            pass
    if out and all(x == x.lower() for x in have):  # written as theirs: «storia» beside «biologia»
        out = [x.lower() for x in out]
    return out


def safe(name: str) -> str:
    """A folder name Windows accepts, never a path: «../x» or «a\\b» become plain names."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(name)).strip(" .")[:60].strip()
