"""«Crea un file sul desktop chiamato test in formato txt e dentro scrivi: oggi sono a Verona, la temperatura è,
non lo so Mingo, scrivicela tu.»

Two things in one request: where the file goes and what it is called, and its text. In the text, what you
dictate is copied word for word; the bits you say to Mingo ("scrivicela tu", "mettila tu", "non lo so Mingo")
are replaced by what you asked for: the temperature, the time, the date, or a short answer of the AI.
"""
import re
import unicodedata

EXTENSIONS = {"txt": ".txt", "testo": ".txt", "text": ".txt", "md": ".md", "markdown": ".md", "nota": ".md",
              "word": ".docx", "docx": ".docx"}

# how you ask (the start of the request, after "Mingo," "ehm", "allora", "per favore"…)
_FILLER = r"(?:(?:ehi|ehy|hey|ok|okay|allora|senti|ehm|eh|dai|mingo|per\s+favore|perfavore|ascolta)\s*[,.!]?\s+)*"
_ASK = (r"(?:crea(?:mi|re)?|crei|fa(?:mmi|i|re)|mi\s+fai|prepara(?:mi|re)?|genera(?:mi|re)?|"
        r"(?:puoi|potresti|riesci\s+a|devi|vorrei\s+che|voglio\s+che|mi\s+serve\s+che|mi\s+crei)(?:\s+(?:creare|crearmi|fare|farmi|"
        r"preparare|preparmi|crei|creassi|faccia|facessi))?|(?:mi\s+)?apri(?:mi)?\s+(?=un\w*\s+(?:\w+\s+)?nuov)|"
        r"(?:voglio|vorrei|mi\s+serve|mi\s+servirebbe|ho\s+bisogno\s+di|serve)(?=\s+(?:un|una)\s+(?:nuov[oa]\s+)?(?:file|documento|nota)\b)|"
        r"(?=(?:un|una)?\s*nuov[oa]\s+(?:file|documento|nota)\b))")
# «un word», «un docx»: the kind of file is its format, so it stays in what follows (where the format is read)
_THING = r"(?:un|una|il|lo|un\s+nuovo|una\s+nuova)?\s*(?:nuov[oa]\s+)?(?:file|documento|nota|testo|(?=(?:word|docx)\b))\b"
# where, said before the file («crea sul desktop un file …»): only places and small words
_BEFORE = r"(?P<pre>(?:\s+(?:per\s+me|subito|adesso|velocemente|mi|sul|sulla|nel|nella|nei|nelle|in|cartella|desktop|scrivania|"
_BEFORE += r"documenti|download|downloads|immagini|scaricati|per\s+favore)){0,5})"
_HEAD = re.compile(rf"^\W*{_FILLER}(?:per\s+favore\s+)?{_ASK}(?:\s+per\s+favore)?{_BEFORE}\s*{_THING}(?P<rest>.*)$", re.I | re.S)
# «crea test.txt sul desktop …»: the file named at once, with its format (not «fammi lo schema di tesina.docx»: an
# article says it is something done to a file)
_BARE = re.compile(rf"^\W*{_FILLER}(?:per\s+favore\s+)?{_ASK}{_BEFORE}\s+(?!(?:il|lo|la|le|gli|i|un|uno|una)\s|l['’])"
                   r"(?P<rest>[«\"'“]?[\w\-]+(?:\s+[\w\-]+){0,3}"
                   r"(?:\.|\s+punto\s+)(?:txt|md|docx)\b.*)$", re.I | re.S)
# «scrivi la lista della spesa in un file chiamato spesa»: the text first, then the file
_REVERSE = re.compile(rf"^\W*{_FILLER}(?:scrivi(?:mi)?|salva(?:mi)?|metti(?:mi)?|annota(?:mi)?|segna(?:mi)?)\s+"
                      r"(?P<content>.+?)\s+(?:in|su|dentro)\s+(?:un|una)\s+(?:nuov[oa]\s+)?(?:file|documento|nota)\b(?P<rest>.*)$",
                      re.I | re.S)
# where what goes in it starts: the first of these after the file's name
_BODY = re.compile(
    r"(?:[,.;:]\s*|\s+)(?:"
    r"(?:(?:e|ed)\s+)?(?:poi\s+)?(?:(?:al\s+suo|all['’ ]?)\s*interno(?:\s+(?:del|al)\s+(?:file|documento))?|"
    r"dentro(?:\s+(?:al|il|del)\s+(?:file|documento))?|nel\s+(?:file|documento))"
    r"(?:\s*,)?(?:\s+ci)?(?:\s+(?:devi|puoi|dovresti|voglio\s+che|vorrei\s+che)\s+)?(?:\s*(?:a\s+)?[\"«]?(?:scriv(?:i|ici|ere|imi)|"
    r"mett(?:i|ici|ere)|inserisci|aggiungi|c['’]?è\s+scritto|ci\s+sia\s+scritto|ci\s+deve\s+essere)[\"»]?)?"
    r"|(?:e|ed)\s+(?:d?ento|into|entro)(?:\s*,)?(?:\s+ci)?(?:\s*(?:a\s+)?(?:scriv\w*|mett\w*))?"
    r"|(?:e|ed)\s+(?:poi\s+)?(?:ci\s+)?(?:scriv(?:i|ici|ere)|mett(?:i|ici)|inserisci|aggiungi)(?:\s+(?:dentro|all['’ ]?interno))?"
    r"|(?<=[,.;:]\s)(?:poi\s+)?(?:ci\s+)?(?:scriv(?:i|ici)|mett(?:i|ici)|inserisci)(?:\s+(?:dentro|all['’ ]?interno))?"
    r"|con\s+(?:dentro(?:\s+scritto)?|scritto|il\s+testo|questo\s+testo|la\s+frase|il\s+contenuto|contenuto)"
    r"|col\s+testo|che\s+(?:contiene|contenga|conterrà)|contenente|che\s+dica|che\s+dice|"
    r"(?:in\s+cui|dove)\s+(?:scrivi|c['’]?è\s+scritto|ci\s+sia\s+scritto|metti)"
    r"|(?:e\s+)?(?:il\s+)?(?:contenuto|testo)\s+(?:è|deve\s+essere|sarà|del\s+file\s+è)"
    r"|(?:e\s+)?(?:ci\s+)?(?:c['’]?è|ci\s+sia)\s+scritto"
    r"|(?:la|questa)\s+frase|(?:il|questo)\s+testo|le\s+parole"  # «… chiamato idee la frase comprare un regalo»
    r")(?![\w'])\s*(?:che\s+)?[:,.]?\s*", re.I)
# «salva in un file chiamato idee …», «scrivi in una nota …»: the verb said to the file, not to the text
_SAVE_IN = re.compile(r"^(\W*(?:(?:ehm|eh|allora|senti|ok|ehi|mingo|per\s+favore|dai|scusa)[,\s]+)*)"
                      r"(?:salva|scrivi|metti|annota|segna)(?:mi)?\s+(?:in|su|dentro)\s+(?=(?:un|una)\s+(?:nuov[oa]\s+)?"
                      r"(?:file|documento|nota)\b)", re.I)
# what the recogniser makes of «crea un file …» when it mishears the first word: «Prea un file», «Che è un file»,
# «Create un fie»; taken only when the rest says it is a new file (its name, its place, what goes in it)
_LOOSE_HEAD = re.compile(r"^\W*(?:\d+\.\s*)?(?:mingo,?\s+)?(?P<verb>\w+(?:\s+(?:è|ha))?)\s+(?:un|una|il)\s+(?:nuovo\s+)?(?P<thing>\w{3,9})\b"
                         r"(?P<rest>.*)$", re.I | re.S)
_NEW_FILE_HINTS = re.compile(r"\b(?:chiamat[oa]|di\s+nome|intitolat[oa]|in\s*formato|d?entro|all['’ ]?interno|"
                             r"con\s+scritto)\b", re.I)
_STOP = (r"(?=\s*(?:in\s*)?formato|\s*(?:di\s+tipo|con\s+estensione|estensione)\b|\s+punto\s+(?:txt|md|testo|docx)\b|\s+(?:sul|sulla|sui|nel|nella|nei|nelle|in|e|ed|"
         r"dentro|con|col|che|all['’ ]?interno|al\s+suo)\b|\s*[,;!?:]|\.(?!(?:txt|md|docx)\b)|\s*$)")
_NAME = re.compile(r"\b(?:chiamat[oa]|chiamal[oa]|chiamars[ie]|(?:si\s+)?(?:deve|dovrà|devi|dovrebbe)\s+chiamar(?:e|si|lo|la)|"
                   r"(?:lo|la)\s+chiami|chiamandol[oa]|di\s+nome|dal\s+nome|con\s+(?:il\s+)?nome|col\s+nome|"
                   r"che\s+si\s+chiam[ai]|(?:il\s+(?:cui\s+)?)?nome\s+(?:è|sarà|deve\s+essere|del\s+file\s+è)|"
                   r"intitolat[oa]|nominat[oa]|titolo|chiam\w*)\s*:?\s+[«\"'“]?(?P<name>[^«»\"“”,;!?:]+?)[»\"'”]?" + _STOP, re.I)
_DIRECT_NAME = re.compile(r"^\s*(?:di\s+testo\s+|txt\s+)?[«\"'“]?(?P<name>[\w\-]+(?:\s+[\w\-]+){0,3}\.(?:txt|md|docx))[»\"'”]?(?![\w.])",
                          re.I)
_FORMAT = re.compile(r"\.(txt|md|docx)\b|\bpunto\s+(txt|md|testo|docx)\b|\b(?:in\s*formato|formato|di\s+tipo|estensione|tipo)\s+\.?"
                     r"(txt|testo|text|md|markdown|word|docx)\b|^\s*(?:di\s+)?(txt|md|markdown|word|docx)\b|"
                     r"\bfile\s+(txt|md|markdown|word|docx)\b", re.I)
_FOLDERS = {"desktop": "Desktop", "scrivania": "Desktop", "documenti": "Documenti", "download": "Download",
            "downloads": "Download", "scaricati": "Download", "immagini": "Immagini"}


def _plain(s: str) -> str:
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def _misheard_create(text: str) -> str | None:
    """The rest of «Prea un file chiamato …» (the recogniser got «crea» wrong), None if it is something else."""
    from mingo.tools.finder import distance

    m = _LOOSE_HEAD.match(text.strip())
    if not m or not _NEW_FILE_HINTS.search(m.group("rest")):
        return None
    verb, thing = _plain(m.group("verb")), _plain(m.group("thing"))
    if verb in ("che e", "che ha", "chi ha"):  # «che ha un file chiamato bollette?» is a question, unless it says what to write
        if not _BODY.search(m.group("rest")):
            return None
    elif min(distance(verb, v) for v in ("crea", "creami", "creare")) > 2:
        return None
    if min(distance(thing, t) for t in ("file", "documento", "nota")) > 1:
        return None
    return m.group("rest")


def _close_to_write(word: str) -> bool:
    from mingo.tools.finder import distance

    word = _plain(word)
    return len(word) >= 4 and min(distance(word, w) for w in ("scrivi", "scrivici", "scrivere")) <= 2


_NOT_A_NAME = {"nuovo", "nuova", "vuoto", "vuota", "di", "per", "con", "che", "sul", "sulla", "nel", "nella", "nei", "in",
               "e", "ed", "dove", "dentro", "txt", "md", "testo", "markdown", "chiamato", "chiamata", "da", "a", "qui", "li",
               "lì", "qua", "adesso", "subito", "il", "lo", "la", "un", "una", "col", "dal", "intitolato", "nominato", "word",
               "docx"}


def _name_of(head: str, rest: str) -> str:
    m = _NAME.search(head)
    name = m.group("name") if m else ""
    if not name:
        m = _DIRECT_NAME.match(rest)  # «crea un file test.txt …»
        name = m.group("name") if m else ""
    if not name:  # «crea un file test sul desktop …», «un file word appunti»: one word after "file" (and its format)
        m = re.match(r"\s*(?:(?:di\s+)?(?:word|docx|txt|md)\s+)?[«\"'“]?(?P<name>[\w\-]+)[»\"'”]?" + _STOP, head)
        if m and _plain(m.group("name")) not in _NOT_A_NAME:
            name = m.group("name")
    name = re.sub(r"\s*(?:\.|\bpunto\s+)(?:txt|md|testo|docx)$", "", name.strip(), flags=re.I)
    name = re.sub(r"\s+(?:txt|md|docx|word)$", "", name, flags=re.I)  # «chiamato test txt»
    return name.strip(" .-'\"«»") or "Nota di Mingo"


def parse_create(text: str) -> dict | None:
    """{"name", "ext", "folder", "content"} of a «crea un file … e dentro scrivi …» request; None if it is not one."""
    text = _SAVE_IN.sub(r"\1crea ", text.strip())
    content = None
    rev = _REVERSE.match(text)
    if rev:
        rest, content, pre = rev.group("rest"), rev.group("content"), ""
    else:
        m = _HEAD.match(text) or _BARE.match(text)
        pre = m.group("pre") if m else ""
        rest = m.group("rest") if m else _misheard_create(text)
        if rest is None:
            return None
    if content is None:
        body = _BODY.search(rest)
        head, content = (rest[:body.start()], rest[body.end():]) if body else (rest, "")
        if not body and re.search(r"\w:\s+\S", rest):  # «… chiamato idee: comprare un regalo»
            head, content = rest.split(":", 1)
        first = re.match(r"\s*[\"«]?(\w+)[\"»]?[,:.]?\s+", content)
        marker = body.group(0) if body else ""
        if (body and first and re.search(r"dentro|ento|into|interno", marker, re.I)
                and not re.search(r"scriv|mett|inseris|aggiung|scritto|essere", marker, re.I)
                and _close_to_write(first.group(1)) and _plain(first.group(1)) != "scrivere"):
            content = content[first.end():]  # «dentro ascrivi …»: the verb, misheard
    else:
        head = rest
    where = f"{pre} {head}"
    ext = ".txt"
    found = list(_FORMAT.finditer(head))
    if found:  # what you said about the format («in formato markdown», «.md») over the kind of file («un file txt»)
        best = next((m for m in found if not m.group(4) and not m.group(5)), found[0])
        ext = EXTENSIONS.get(next(g for g in best.groups() if g).lower(), ".txt")
    folder = next((label for word, label in _FOLDERS.items() if re.search(rf"\b{word}\b", _plain(where))), "Desktop")
    name = _name_of(head, rest)
    content = re.sub(r"^\s*(?:la\s+frase|questa\s+frase|il\s+testo|questo\s+testo|le\s+parole)\s*:?\s+", "", content, flags=re.I)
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
