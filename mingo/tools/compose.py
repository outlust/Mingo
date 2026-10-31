"""«Crea un file sul desktop chiamato test in formato txt e dentro scrivi: oggi sono a Verona, la temperatura è,
non lo so Mingo, scrivicela tu.»

Two things in one request: where the file goes and what it is called, and its text. In the text, what you
dictate is copied word for word; the bits you say to Mingo ("scrivicela tu", "mettila tu", "non lo so Mingo")
are replaced by what you asked for: the temperature, the time, the date, or a short answer of the AI.
"""
import re
import unicodedata

EXTENSIONS = {"txt": ".txt", "testo": ".txt", "text": ".txt", "md": ".md", "markdown": ".md", "nota": ".md"}
_HEAD = re.compile(
    r"^\W*(?:mingo,?\s+)?(?:per favore\s+)?(?:crea(?:mi)?|fa(?:mmi|i)|prepara(?:mi)?|scrivi(?:mi)?\s+(?=un\s+(?:file|documento)))\s+(?:un\s+|una\s+|il\s+)?"
    r"(?:nuovo\s+)?(?:file|documento|nota|testo)\b(?P<rest>.*)$", re.I | re.S)
_BODY = re.compile(
    r"(?:,\s*|\s+)(?:(?:(?:e\s+|ed\s+)?(?:all['’ ]?interno|dentro)|(?:e|ed)\s+(?:d?ento|into|entro))(?:\s+(?:del|al)\s+(?:file|documento))?|"
    r"con\s+(?:scritto|il\s+testo))"
    r"\s*[,:.]?\s*(?:(?:ci\s+)?(?:devi|devo|deve|puoi|voglio)\s+)?(?:a\s+)?[\"«]?(?:scriver[ei]|scrivi(?:ci)?|mett(?:ere|i|ici)|"
    r"c['’]?è\s+scritto|ci\s+sia\s+scritto)?[\"»]?\s*(?:che\s+)?[:,.]?\s*", re.I)
# what the recogniser makes of «crea un file …» when it mishears the first word: «Prea un file», «Che è un file»,
# «Create un fie»; taken only when the rest says it is a new file (its name, its place, what goes in it)
_LOOSE_HEAD = re.compile(r"^\W*(?:\d+\.\s*)?(?:mingo,?\s+)?(?P<verb>\w+(?:\s+(?:è|ha))?)\s+(?:un|una|il)\s+(?:nuovo\s+)?(?P<thing>\w{3,9})\b"
                         r"(?P<rest>.*)$", re.I | re.S)
_NEW_FILE_HINTS = re.compile(r"\b(?:chiamat[oa]|di\s+nome|intitolat[oa]|in\s*formato|d?entro|all['’ ]?interno|"
                             r"con\s+scritto)\b", re.I)
_NAME = re.compile(r"\b(?:chiamat[oa]|di\s+nome|che\s+si\s+chiama|nominat[oa]|intitolat[oa]|col\s+nome|con\s+nome)\s+"
                   r"[«\"']?(?P<name>[\w\- àèéìòù]+?(?:\.(?:txt|md))?)[»\"']?(?=\s*(?:in\s*formato|formato)|\s+(?:di\s+tipo|"
                   r"sul|sulla|nel|nella|nei|in)\b|[,.?!]|\s*$)", re.I)
_FORMAT = re.compile(r"\b(?:in\s*formato|formato|di\s+tipo|estensione)\s+\.?(txt|testo|text|md|markdown)\b|"
                     r"\.(txt|md)\b", re.I)
_FOLDERS = {"desktop": "Desktop", "scrivania": "Desktop", "documenti": "Documenti", "download": "Download",
            "downloads": "Download", "scaricati": "Download", "immagini": "Immagini"}


def _plain(s: str) -> str:
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def _misheard_create(text: str) -> str | None:
    """The rest of «Prea un file chiamato …» (the recogniser got «crea» wrong), None if it is something else."""
    from mingo.tools.review import _distance

    m = _LOOSE_HEAD.match(text.strip())
    if not m or not _NEW_FILE_HINTS.search(m.group("rest")):
        return None
    verb, thing = _plain(m.group("verb")), _plain(m.group("thing"))
    if verb in ("che e", "che ha", "chi ha"):  # «che ha un file chiamato bollette?» is a question, unless it says what to write
        if not _BODY.search(m.group("rest")):
            return None
    elif min(_distance(verb, v) for v in ("crea", "creami", "creare")) > 2:
        return None
    if min(_distance(thing, t) for t in ("file", "documento", "nota")) > 1:
        return None
    return m.group("rest")


def _close_to_write(word: str) -> bool:
    from mingo.tools.review import _distance

    word = _plain(word)
    return len(word) >= 4 and min(_distance(word, w) for w in ("scrivi", "scrivici", "scrivere")) <= 2


def parse_create(text: str) -> dict | None:
    """{"name", "ext", "folder", "content"} of a «crea un file … e dentro scrivi …» request; None if it is not one."""
    m = _HEAD.match(text.strip())
    rest = m.group("rest") if m else _misheard_create(text)
    if rest is None:
        return None
    body = _BODY.search(rest)
    head, content = (rest[:body.start()], rest[body.end():]) if body else (rest, "")
    first = re.match(r"\s*[\"«]?(\w+)[\"»]?[,:.]?\s+", content)
    if body and first and _close_to_write(first.group(1)):  # «dentro ascrivi …»: the verb, misheard
        content = content[first.end():]
    name_m = _NAME.search(head)
    fmt = _FORMAT.search(head)
    ext = EXTENSIONS.get((fmt.group(1) or fmt.group(2) or "").lower(), ".txt") if fmt else ".txt"
    folder = next((label for word, label in _FOLDERS.items() if re.search(rf"\b{word}\b", _plain(head))), "Desktop")
    name = (name_m.group("name").strip() if name_m else "") or "Nota di Mingo"
    name = re.sub(r"\.(txt|md)$", "", name, flags=re.I).strip()
    return {"name": name, "ext": ext, "folder": folder, "content": content.strip().lstrip(".,:;\"«» ").rstrip("\"» ")}


# ---- what is said to Mingo inside the text ------------------------------------------------------------------

# "non lo so Mingo, scrivicela tu", "mettila tu", "aggiungi tu", "Mingo scrivi tu la temperatura"
# (only a request counts: "Questo è il mio primo test con Mingo" is text to write)
_ASKS = r"(?:scriv|mett|aggiung|inserisc|cerc|trov)"
ASIDE = re.compile(r"(?:,\s*)?(?:\b(?:non\s+(?:lo\s+)?so|boh)\b[^.!?]*|"
                   rf"\bmingo\s*,?\s*(?:ha\s+|a\s+)?(?:{_ASKS}|dimm|guard|controll)\w*[^.!?]*|"
                   rf"\b{_ASKS}\w*(?:\s+(?:ce|ci|me|mi|la|lo|li|le)){{0,2}}\s+tu\b[^.!?]*|"
                   rf"\b{_ASKS}\w*tu(?:la|lo|li|le)?\b[^.!?]*)", re.I)
TOPICS = (("weather", re.compile(r"\b(temperatur|gradi|meteo|che tempo|piove|caldo|freddo)", re.I)),
          ("time", re.compile(r"\b(ora|ore|orario)\b", re.I)),
          ("date", re.compile(r"\b(data|giorno|oggi)\b", re.I)))


def city_in(text: str) -> str | None:
    m = re.search(r"\b(?i:sono|abito|vivo|mi trovo|siamo)\s+(?i:a|ad|in)\s+([A-ZÀ-Ù][\wà-ù']+(?:\s+[A-ZÀ-Ù][\wà-ù']+)?)", text)
    return m.group(1) if m else None


def fill(content: str, info) -> tuple[str, list[str]]:
    """The text to write: your words as dictated; each bit said to Mingo replaced by info(topic, sentence), which
    returns (words that finish your sentence, a whole sentence) — ("di 14 °C", "A Verona ci sono 14 °C") — or
    None (then the request is just left out). Returns (text, what was filled in)."""
    out, filled = [], []
    for sentence in re.split(r"(?<=[.!?])\s+", content.strip()):
        m = ASIDE.search(sentence)
        if not m:
            out.append(sentence)
            continue
        head = sentence[:m.start()].rstrip(" ,;:")
        topic = next((t for t, rx in TOPICS if rx.search(sentence)), "other")
        found = info(topic, sentence)
        short, whole = found if isinstance(found, tuple) else (found, found)
        if found:
            filled.append(whole)
        if head and short:
            out.append(f"{head} {short}".rstrip(".") + ".")
        elif whole:
            out.append(whole[:1].upper() + whole[1:].rstrip(".") + ".")
        elif head:
            out.append(head.rstrip(".") + ".")
    return " ".join(s for s in out if s.strip()), filled
