"""Conversioni: un file in un altro formato (Word in PDF, Excel in CSV, CSV in XML, foto in PDF…). Leggi README.md."""
import re
from pathlib import Path

from mingo.core.answer import btn, reply
from mingo.core.intent import Intent
from mingo.core.memory import normalize

NAME = "conversions"
TITLE = "Conversioni di file"
EXAMPLES = ["converti il contratto in pdf", "trasforma clienti.csv in xml", "fai diventare questo word un pdf",
            "salva il foglio excel budget come csv", "converti la foto della carta d'identità in pdf"]
SETTINGS = {}
JOBS = {}
TOOLS = {}
USES = []
# What the AI fallback can pick when the rules did not understand (mingo/understanding/catalog.py)
SKILLS = [{"id": "convert_file", "does": "convertire un file in un altro formato (Word in PDF, CSV in XML, foto in PDF)",
           "arg": "text"}]

# The words people use for a format, the longest first. A target word gives one format; as the source («questo
# word», «il csv clienti») the same word stands for its whole family.
FORMATS = [
    (r"pagina web|html?", ".html", {".html"}),
    (r"word|docx?|documento word", ".docx", {".docx", ".doc", ".odt", ".rtf"}),
    (r"excel|xlsx?|foglio(?: excel| di calcolo)?", ".xlsx", {".xlsx", ".xls", ".ods", ".csv"}),
    (r"power ?point|pptx?|presentazione|slide", ".pptx", {".pptx", ".ppt", ".odp"}),
    (r"pdf", ".pdf", {".pdf"}),
    (r"csv", ".csv", {".csv"}),
    (r"tsv", ".tsv", {".tsv"}),
    (r"xml", ".xml", {".xml"}),
    (r"json", ".json", {".json"}),
    (r"txt|testo(?: semplice)?|blocco note", ".txt", {".txt"}),
    (r"rtf", ".rtf", {".rtf"}),
    (r"odt", ".odt", {".odt"}),
    (r"ods", ".ods", {".ods"}),
    (r"odp", ".odp", {".odp"}),
    (r"png", ".png", {".png"}),
    (r"jpe?g", ".jpg", {".jpg", ".jpeg"}),
    (r"gif", ".gif", {".gif"}),
    (r"bmp", ".bmp", {".bmp"}),
    (r"webp", ".webp", {".webp"}),
    (r"tiff?", ".tiff", {".tiff", ".tif"}),
    (r"ico|icona", ".ico", {".ico"}),
    (r"immagine|foto(?:grafia)?|scansione", ".png", {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tiff", ".tif", ".webp"}),
]
FORMAT = "|".join(f"(?:{w})" for w, _, _ in FORMATS)
# the words between «in» and the format: «in un file di testo», «in formato pdf», «in un documento di Word»
BEFORE_FORMAT = r"(?:(?:un|una|file|formato|documento|versione)\s+(?:di\s+)?)*"
VERB =(r"(?:converti\w*|trasforma\w*|cambia\w*|modifica\w*|fa(?:mmi|i|re)? diventare|salva\w*|esporta\w*|"
        r"passa\w*|riporta\w*|mi serve|mi servirebbe|vorrei|voglio|fammi|fai|crea\w*|rendi\w*)")
# «converti il contratto in pdf», «fai diventare questo word un pdf», «salva il foglio budget come csv»
CONVERT = re.compile(rf"\b{VERB}\b(?P<what>.*?)\s+(?:in|a|come|nel|al|ad|un|una)\s+"
                     rf"{BEFORE_FORMAT}(?:\.)?(?P<to>{FORMAT})\b"
                     r"\s*(?:,?\s*(?:per favore|grazie|per piacere|subito|adesso|ora|perfavore|dai))?\s*[?!.]*\s*$")
# the format said before the file
CONVERT_TO_FIRST = [re.compile(p) for p in (
    rf"\b{VERB}\s+(?:in|come|a)\s+{BEFORE_FORMAT}(?P<to>{FORMAT})\s+(?P<what>\S.*)$",  # «converti in pdf la tesina»
    # «fammi il pdf della relazione»: making a pdf (not «voglio il pdf della bolletta»: a file to find; not «fammi una
    # foto dello schermo»)
    r"\b(?:fa(?:mmi|i|re)|crea\w*|prepara\w*|genera\w*)\s+(?:(?:il|lo|un|una)\s+)?(?P<to>pdf)\s+"
    r"(?:di|del|dello|della|dell'?|dei|delle|da|dal|dalla)\s*(?P<what>\S.*)$",
    rf"\bda\s+(?P<source>{FORMAT})\s+a\s+(?:(?:un|una)\s+)?(?P<to>{FORMAT})\s+(?P<what>\S.*)$",  # «da word a pdf la tesina»
)]


def _format(word: str) -> tuple[str, set[str]] | None:
    for words, target, family in FORMATS:
        if re.fullmatch(words, word.strip()):
            return target, family
    return None


def target_format(text: str) -> str | None:
    """The format asked for in «convertilo in pdf», «fammelo diventare un Word»: the one after «in/a/come…»."""
    n = normalize(text)
    m = None
    for m in re.finditer(rf"\b(?:in|a|come|un|una|formato)\s+{BEFORE_FORMAT}({FORMAT})\b", n):
        pass
    found = _format(m.group(1)) if m else None
    return found[0] if found else None


TOOLS["target_format"] = target_format  # the core's «convertilo in pdf» on a file of the conversation


def parse(text: str) -> dict | None:
    """{"query", "to", "kinds"} for «converti il csv clienti in xml»; None when it is not a file conversion."""
    n = normalize(text).strip(" ?!.")
    m = CONVERT.search(n) or next((m for rx in CONVERT_TO_FIRST if (m := rx.search(n))), None)
    if not m:
        return None
    to = _format(m.group("to"))
    if not to:
        return None
    what = m.group("what").strip(" ,.:;'\"«»")
    wanted = re.match(r"(\w+(?:are|ere|ire))\b", what)
    if wanted and not re.fullmatch(VERB, wanted.group(1)):
        return None  # «voglio dettare un testo»: after «voglio» another verb, not a file (but «voglio convertire…»)
    if m.groupdict().get("source"):  # «da word a pdf la tesina»: the format it is in, said apart
        what = f"{m.group('source')} {what}"
    kinds: set[str] = set()
    file_name = re.search(r"[\w ()'-]+\.(\w{2,5})\b", what)
    if file_name and _format(file_name.group(1)):
        return {"query": file_name.group(0).strip(), "to": to[0], "kinds": []}
    # the format named in what to convert («il csv clienti», «questo word», «la foto della ricevuta»)
    for words, _, family in FORMATS:
        found = re.search(rf"\b(?:{words})\b", what)
        if found:
            kinds = set(family)
            what = (what[:found.start()] + " " + what[found.end():]).strip()
            break
    what = re.sub(r"^(?:(?:da|il|lo|la|l'|i|gli|le|un|una|questo|questa|quel|quello|quella|mio|mia|file|documento|"
                  r"del|della|dei|delle|di|d')\s*)+", "", what).strip(" ,'\"«»")
    what = re.sub(r"\b(?:che ho aperto|che sto usando|aperto|aperta|qui)\b", "", what).strip()
    if not what and not kinds:
        return None  # «fammi un pdf»: nothing to convert was named
    return {"query": what, "to": to[0], "kinds": sorted(kinds)}


# ---- rules (their order is in router.RULES) ----------------------------------

def rule_convert_file(raw, n, said, original):
    found = parse(raw)
    if found:
        return Intent("convert_file", found)


# ---- what it does ---------------------------------------------------------------

def _engine():
    from . import engine

    return engine


def _candidates(core, query: str, kinds: list[str], to: str) -> list[dict]:
    eng = _engine()
    able = eng.sources_for(to)
    wanted = (set(kinds) & able) if kinds else able
    if query:
        from mingo.tools import files

        results = core.index.search(query, limit=30)
        return files.without_printouts([r for r in results if eng.norm_ext(Path(r["path"]).suffix) in
                                        {eng.norm_ext(e) for e in wanted} or Path(r["path"]).suffix.lower() in wanted],
                                       query)[:6]
    # «converti questo word in pdf»: the files of that kind changed last (the one you are working on comes first)
    return core.index.recent(sorted(wanted), limit=6)


def do_convert_file(core, query: str = "", to: str = "", kinds: list | None = None, text: str = "") -> dict:
    if text and not to:  # from the AI fallback: the whole request
        found = parse(text) or parse(f"converti {text}")
        if not found:
            return reply("In che formato lo converto? Per esempio: «converti il contratto in pdf».", kind="warn")
        query, to, kinds = found["query"], found["to"], found["kinds"]
    eng = _engine()
    label = eng.NAMES.get(to, to)
    results = _candidates(core, query, kinds or [], to)
    if not results and query:  # found, but this PC cannot convert it: say what is missing, not «not found»
        found = [r for r in core.index.search(query, limit=5)
                 if not kinds or Path(r["path"]).suffix.lower() in set(kinds)]
        if found:
            source = Path(found[0]["path"]).suffix
            need = eng.missing_engine(source, to)
            why = (f"per convertirlo in {label} serve {need}, che su questo PC non trovo" if need else
                   f"non so convertire un file {eng.NAMES.get(eng.norm_ext(source), source)} in {label}")
            return reply(f"Ho trovato «{found[0]['name']}», ma {why}.", kind="warn")
    if not results:
        what = f"«{query}»" if query else "file di quel tipo"
        return reply(f"Non trovo {what} da convertire in {label} nelle tue cartelle. Prova con un'altra parola del "
                     "nome del file.", kind="warn")
    if len(results) == 1 or (query and _exact(results[0], query)):
        return act_convert_file(core, results[0]["path"], to)
    items = [{"icon": "file", "title": r["name"], "subtitle": f"{r['folder']} · {r['modified']}",
              "buttons": [btn(f"Converti in {label}", "convert_file", {"path": r["path"], "to": to}, style="primary")]}
             for r in results[:5]]
    return reply(f"Quale file converto in {label}?", {"type": "list", "items": items})


def _exact(result: dict, query: str) -> bool:
    return normalize(Path(result["name"]).stem) == normalize(Path(query).stem) or \
        normalize(result["name"]) == normalize(query)


def act_convert_file(core, path: str, to: str) -> dict:
    from mingo.tools import files

    eng = _engine()
    p = Path(path)
    if not p.is_file() or not files.is_allowed(p, core.roots()):
        raise PermissionError("Posso convertire solo file delle tue cartelle personali.")
    if p.stat().st_size > 300 * 1024 * 1024:
        raise PermissionError("Il file è troppo grande da convertire qui (più di 300 MB).")
    try:
        out = eng.convert(p, to)
    except eng.CannotConvert as exc:
        return reply(f"Non riesco a convertire «{p.name}»: {exc}.", kind="warn")
    note = _note(p, out)
    return reply(f"Fatto: ho creato «{out.name}» nella stessa cartella. L'originale non l'ho toccato.{note}",
                 {"type": "buttons", "buttons": [btn("Apri il file", "open_file", {"path": str(out)}, style="primary"),
                                                 btn("Apri la cartella", "open_folder", {"folder": str(out.parent)})]},
                 kind="ok")


def _note(src: Path, out: Path) -> str:
    """What a person should know about the result, in one sentence."""
    a, b = src.suffix.lower(), out.suffix.lower()
    if a in (".xlsx", ".xls", ".ods") and b in (".csv", ".tsv", ".txt"):
        return " Attenzione: nel CSV va solo il primo foglio, senza formule né colori."
    if a == ".pdf" and b in (".docx", ".doc", ".odt", ".rtf"):
        return " Controlla l'impaginazione: da un PDF tabelle e colonne non tornano sempre perfette."
    if a == ".pdf" and b == ".txt":
        return " Nel file di testo c'è solo il testo, senza immagini e impaginazione."
    if b in (".jpg", ".jpeg") and a in (".png", ".gif", ".webp", ".ico"):
        return " Nel JPG le parti trasparenti diventano bianche."
    return ""
