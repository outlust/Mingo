"""File e cartelle: trova e apre i file, mette in ordine le cartelle, toglie i doppioni e libera spazio. Leggi README.md."""
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from mingo.core.answer import btn, reply, undo_block
from mingo.core.config import IS_WINDOWS, IS_MACOS, screenshots_dir, user_folders
from mingo.core.intent import Intent
from mingo.core.memory import normalize
from mingo.tools import docfix, files, finder, pcdo, security, system

from . import folders as folder_names, organize, winsearch

NAME = "files"
TITLE = "File e cartelle"
EXAMPLES = ["trovami il pdf del contratto", "metti in ordine la cartella Download", "trova i file doppi",
            "libera spazio sul disco", "il percorso è troppo lungo"]
SETTINGS = {"tidy_downloads": "Metti in ordine Download ogni giorno", "duplicate_scan": "Cerca file doppi ogni settimana"}
# "setting": the yes/no in Settings.jobs that switches the job off (None: always on)
JOBS = {"index_refresh": {"every": 6 * 3600, "heavy": True, "setting": None},
        "tidy_downloads": {"every": 24 * 3600, "heavy": True, "setting": "tidy_downloads"},
        "duplicate_scan": {"every": 7 * 24 * 3600, "heavy": True, "setting": "duplicate_scan"}}
TOOLS = {}
# What the AI fallback can pick when the rules did not understand (mingo/understanding/catalog.py)
SKILLS = [{"id": "make_folders", "does": "creare una o più cartelle nuove, anche dentro una cartella tua o una per ogni "
                                         "materia, cliente o mese; in arg tutta la richiesta", "arg": "text"},
          {"id": "group_files", "does": "mettere o sistemare in una cartella sola i file di un tipo (tutti i .md, i pdf, "
                                        "le foto) che stanno in una cartella, senza riordinare il resto; in arg tutta "
                                        "la richiesta",
           "arg": "text"},
          {"id": "empty_folder", "does": "svuotare una cartella, togliendo tutti i file che ha dentro; in arg la "
                                         "cartella", "arg": "folder"}]
USES = []

# The known problems about files, tried by the core's engine (mingo/understanding/problems.py) in its ORDER. The
# regexes and the answers moved as they were from the old pcguide; the examples are new.
PROBLEMS = [
    {"id": "long_path", "group": "Copiare, spostare, cancellare",
     "about": r"\b(?:file|cartella|cartelle|percorso|nome)\b",
     "broken": r"percorso\s+(?:e\s+)?troppo\s+lung\w*|nome\s+(?:del\s+file\s+|della\s+cartella\s+)?(?:e\s+)?troppo\s+lung\w*|"
               r"troppo\s+lung\w*\s+per",
     "examples": ["il percorso è troppo lungo", "il nome del file è troppo lungo", "non copia la cartella: percorso troppo lungo"],
     "guide": "Windows ha un limite alla lunghezza dei percorsi. Sposta la cartella più esterna direttamente in C:\\ (così il "
              "percorso si accorcia), poi cancellala o rinominala da lì.",
     "first": True},
    {"id": "wrong_app", "group": "Aprire i file",
     "about": r"\b(?:si\s+apr\w*|apr\w*|parte|partono)\b",
     "broken": r"programma\s+sbagliat\w*|app\s+sbagliat\w*|con\s+(?:il\s+)?browser|nel\s+browser|con\s+(?:un\s+)?altro\s+programma|"
               r"con\s+(?:edge|chrome|firefox|paint|il\s+blocco\s+note)\b",
     "examples": ["il pdf si apre con il browser", "le foto si aprono con il programma sbagliato", "il file si apre con paint"],
     "guide": "Tasto destro sul file › Apri con › Scegli un'altra app › scegli il programma e spunta «Usa sempre questa "
              "app». Per tutti i tipi di file insieme: Impostazioni › App › App predefinite.",
     "settings": "default_apps",
     "first": False},
    {"id": "file_in_use", "group": "Copiare, spostare, cancellare",
     "about": r"\b(?:file|cartella|documento|pdf)\b",
     "broken": r"in\s+uso|aperto\s+in\s+un\s+altro|azione\s+non\s+(?:completata|puo)|"
               r"non\s+(?:riesco\s+a|si\s+(?:puo|lascia|riesce\s+a))\s+(?:rinomin|spost|cancell|elimin)\w*",
     "examples": ["il file è in uso e non si cancella", "il documento è aperto in un altro programma",
                  "la cartella non si lascia rinominare"],
     "guide": "Windows lo tiene «aperto»: chiudi l'anteprima in Esplora file (il riquadro a destra), chiudi il programma o "
              "la scheda del browser in cui l'avevi aperto, poi riprova. Se non basta, riavvio io Esplora risorse.",
     "button": ("Riavvia Esplora risorse", "restart_explorer", "Riavvio Esplora risorse: le cartelle aperte si chiudono.", {}),
     "first": False},
    {"id": "archive", "group": "Aprire i file",
     "about": r"\b(?:zip|rar|7z|archivio|archivi|file\s+compress\w*)\b",
     "broken": r"non\s+(?:riesco\s+ad?\s+)?apr\w*|non\s+si\s+apr\w*|danneggiat\w*|formato\s+sconosciuto|errore|non\s+va|"
               r"non\s+si\s+estra\w*",
     "examples": ["non riesco ad aprire il file zip", "il rar non si apre", "l'archivio è danneggiato"],
     "guide": "Windows 11 aggiornato apre zip, rar e 7z da solo (tasto destro › Estrai tutto). Su Windows 10 serve un "
              "programma gratuito come 7-Zip. Se dà «archivio danneggiato», riscaricalo: il download si era interrotto.",
     "first": False},
    {"id": "recycle_bin", "group": "Cestino",
     "about": r"\bcestino\b",
     "broken": r"non\s+(?:si\s+)?(?:riesco\s+a\s+)?svuot\w*|non\s+si\s+svuota|errore|file\s+fantasma|non\s+trov\w*|"
               r"non\s+(?:si\s+)?cancell\w*|non\s+va",
     "examples": ["il cestino non si svuota", "non riesco a svuotare il cestino", "il cestino dà errore"],
     "guide": "Prova a dirmi «svuota il cestino». Se Windows dà ancora errore, il cestino è rovinato: apri il Prompt dei "
              "comandi come amministratore e scrivi  rd /s /q C:\\$Recycle.Bin  poi Invio (Windows lo ricrea pulito).",
     "first": False},
    {"id": "deleted_by_mistake", "group": "File cancellati",
     "about": r"\b(?:file|foto|fotografi\w*|documento|documenti|cartella|cartelle|lettera|video)\b|\bho\s+(?:cancellato|eliminato|buttato)",
     "broken": r"(?:cancellat\w*|eliminat\w*|buttat\w*)\b.*\bper\s+sbaglio|per\s+sbaglio\b.*\b(?:cancellat\w*|eliminat\w*|buttat\w*)|"
               r"\bho\s+(?:cancellato|eliminato|buttato)\s+(?:via\s+)?(?:tutt\w*|un\w*|il|la|i|le|l)\b",
     "examples": ["ho cancellato un file per sbaglio", "ho eliminato per sbaglio le foto", "ho buttato via una cartella"],
     "guide": "Niente paura: quasi sempre è nel Cestino. Apri il Cestino sul desktop, trova il file, tasto destro › "
              "«Ripristina» e torna dov'era. Se l'ho spostato io, dimmi «annulla».",
     "first": False},
]


def _short_folder(folder: str) -> str:
    """«C:\\Users\\Ada\\Documents\\Bollette» -> «Documenti, Bollette»: how a folder is said aloud."""
    home = str(Path.home())
    rest = folder[len(home):].strip("\\/") if folder.lower().startswith(home.lower()) else folder
    names = {"documents": "Documenti", "downloads": "Download", "desktop": "Desktop", "pictures": "Immagini",
             "music": "Musica", "videos": "Video"}
    parts = [names.get(p.lower(), p) for p in re.split(r"[\\/]", rest) if p]
    return ", ".join(parts[-3:]) or folder


def _folder_names(paths: list[Path]) -> str:
    """«Download», «Desktop» e «Documenti»"""
    names = [f"«{organize.friendly_path(p)}»" for p in paths]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " e " + names[-1]


# ---- rules (their order is in router.RULES) ----------------------------------

# a thing that is a file: "mi serve il pdf della banca" is a file, "mi serve una mano" is not
FILE_WORDS = re.compile(r"\b(file|pdf|doc|docx|excel|word|foto|fotografi|immagin|scansion|document|bollett|fattur|"
                        r"contratt|ricevut|scontrin|garanzi|cedolin|busta paga|curriculum|cv|passaporto|carta d|"
                        r"patente|certificat|preventiv|tesina|tesi|relazione|presentazion|slide|video|cartella|"
                        r"modulo|foglio|fogli|tasse|dichiarazion|estratto conto|referto|ricetta medica|biglietto|prenotazion|assicurazion|f24|730|isee|multa|multe|"
                        r"verbale|verbali|appunti|libretto|polizza|mutuo|bonifico|ricevute)")


def rule_make_folders(raw, n, said, original):
    # «ora dentro 2 anno crea cartelle per ogni materia», «creami le cartelle storia e inglese in Documenti»
    if folder_names.asked(n):
        return Intent("make_folders", {"text": original or said or raw})


def rule_where_is(raw, n, said, original):
    m = re.search(r"dove (sono|ho messo|si trova(?:no)?|trovo|tengo|stanno|sta|ho salvato|e'|è)\s+(?:le |i |gli |la |il |lo |l')?(.+)", raw, re.I) \
        or re.search(r"\b(?:dov['’ ]\s*|dove\s+|dov(?=è))(è|e'|e|sono)\s+(?:finit[oaie]\s+|andat[oaie]\s+)?(?:le |i |gli |la |il |lo |l'|quel |quella )?(.+)",
                     raw, re.I)
    if m and not re.search(r"\bdov['’ ]?(?:è|e)\??\s*$", raw, re.I):
        return Intent("where_is", {"query": m.group(2).strip(" ?.")})


# «i doppioni», «file doppi», «foto ripetute». Not «vorrei una camera doppia», «te l'ho detto ripetute volte»
_THINGS = r"\b(?:file|cose|foto\w*|immagin\w*|document\w*|copie|cartell\w*|canzon\w*|video|film|pdf)\b"
_TWICE = r"\b(?:doppie?|ripetut[ie])\b"
_SAME = re.compile(rf"\b(?:doppion|duplicat|(?:copie|file|foto) uguali)|{_THINGS}.*{_TWICE}|{_TWICE}.*{_THINGS}")


def rule_duplicates(raw, n, said, original):
    from mingo.understanding.router import find_folder_word  # inside: the router imports this package

    if _SAME.search(n):
        return Intent("duplicates", {"folder": find_folder_word(raw)})


# «svuota la cartella degli screenshot», «cancella gli screenshot», «elimina i file nei download»
REMOVE = r"(?:cancell|elimin|svuot|butt|rimuov|togl|togli|sbarazz)\w*"
SCREENSHOTS = r"(?:screenshot|screen\s*shot|schermat\w*|catture\s+(?:dello|di)\s+schermo)"


def rule_empty_folder(raw, n, said, original):
    from mingo.understanding.router import FOLDER_WORDS  # inside: the router imports this package

    if not re.match(rf"(?:no,?\s+|mingo,?\s+|allora\s+|ora\s+|adesso\s+|per favore\s+)*{REMOVE}\b", n) \
            or re.search(r"\b(?:cestino|cronologia|cache|appunti|notifich\w*)\b", n):
        return None  # «svuota il cestino» and the like are something else
    if re.search(rf"\b{SCREENSHOTS}\b", n):
        return Intent("empty_folder", {"folder": "Screenshot"})
    m = re.search(r"\b(?:la\s+cartella|cartella|tutti\s+i\s+file|i\s+file|tutto|il\s+contenuto)\s+"
                  r"(?:(?:di|del|della|dei|degli|delle|in|nella|nel|nei|dalla|dal|dai|sulla|sul)\s+)?(?:la\s+|il\s+|i\s+)?(\w+)", n) \
        or re.match(rf"(?!(?:togli|leva)\w*\s+(?:la\s+musica|il\s+video)$){REMOVE}\s+(?:il|la|i|gli|le)\s+(\w+)$", n)  # that one is playing
    if m and m.group(1) in FOLDER_WORDS:
        return Intent("empty_folder", {"folder": FOLDER_WORDS[m.group(1)]})


# «leggi il file appunti sul desktop», «cosa c'è scritto nel documento verbale», «riassumi il pdf contratto»
READ_VERB = (r"(?:leggi|leggimi|rileggimi|fammi\s+leggere|fammi\s+vedere\s+cosa\s+c\W*e\s+scritto|"
             r"cosa\s+c\W*e\s+scritto|che\s+cosa\s+c\W*e\s+scritto|cosa\s+dice|che\s+cosa\s+dice|"
             r"riassumi|riassumimi|fammi\s+(?:un|il)\s+riassunto|di\s+cosa\s+parla|di\s+che\s+parla)")
READ_WHAT = r"(?:il\s+|nel\s+|del\s+|dal\s+|lo\s+|la\s+|nella\s+|della\s+)?(?:file|documento|testo|pdf|word)\s+(.+)"
# what is called by its name, not «file»: «leggimi la lettera dell'INPS», «cosa dice il regolamento del condominio?»
READ_PAPER = (r"(?:in\s+(?:breve|poche\s+parole)\s+)?(?:il|la|nel|nella)\s+((?:lettera|contratto|regolamento|verbale|relazione|preventivo|fattura|"
              r"bolletta|referto|curriculum|modulo|tesi|tesina)\b.*)")


def rule_read_file(raw, n, said, original):
    if "://" in raw or re.search(r"\b(?:mail|email|messaggi|notifiche|appunti\s+copiati)\b", n):
        return None  # a web page or the mail: not a file
    m = re.search(rf"\b{READ_VERB}\b(?:\s+ad\s+alta\s+voce)?\s+(?:{READ_WHAT}|{READ_PAPER})", n) \
        or re.search(rf"\b{READ_VERB}\b(?:\s+ad\s+alta\s+voce)?\s+(?:il\s+|la\s+)?([\w ()'-]+\.(?:txt|md|docx?|odt|pdf|rtf))\b", raw, re.I)
    if not m:
        return None
    query = re.sub(r"\s+(?:ad\s+alta\s+voce|per\s+favore|grazie)\s*$", "", (m.group(1) or m.group(2)).strip(" ?.!\"'«»"))
    summary = bool(re.search(r"\b(?:riassum|riassunto|di\s+cosa\s+parla|di\s+che\s+parla|cosa\s+dice|che\s+cosa\s+dice)", n))
    aloud = bool(re.search(r"\bad\s+alta\s+voce\b", n))
    return Intent("read_file", {"query": query, "summary": summary, "aloud": aloud})


def rule_organize(raw, n, said, original):
    from mingo.understanding.router import organize_args  # inside: the router imports this package

    # "riordina tutto", "metti in ordine tutte le cartelle" (but "tutto il desktop" is just the desktop)
    everything = re.search(r"\b(ordina|metti in ordine|riordina|sistema|organizza|fai ordine)\s+(?:un po' )?"
                           r"(tutto|tutti i (?:miei )?file|tutte le (?:mie )?cartelle|i miei file|le mie cartelle)\b", n)
    if everything or re.search(r"\b(ordina|metti in ordine|metti a posto|riordina|sistema|sistemami|organizza|fai ordine|fai (?:un po' )?"
                               r"(?:di )?ordine|pulisci|fai (?:un po' )?(?:di )?pulizia)\b.*\b(cartell|download|scaricati|desktop|scrivania|documenti|"
                               r"immagini|foto)", n):
        return Intent("organize", organize_args(raw, everything=bool(everything)))


# «Win+Spazio», «Alt+Spazio», «il tasto spazio», «barra spazio»: a key, not the space on the disk
KEY_SPACE = re.compile(r"\b(?:win|windows|tasto\s+windows|alt|ctrl|control|maiusc|shift|tasto|barra)\s*(?:\+|e|piu|con)?\s*spazio\b")


def rule_space(raw, n, said, original):
    n = KEY_SPACE.sub(" ", n)
    if re.search(r"\b(spazio|disco (?:c:? |c['’])?(?:(?:e|è) )*(?:quasi |tutto |completamente )?pieno|liberare|libera|occupa|file grandi|file pesanti|pulizia)\b", n) \
            or re.search(r"\bfile\b.*\b(?:piu |più )?(?:pesant|grand)i\b", n):
        return Intent("space")


def rule_find_file(raw, n, said, original):
    if re.match(r"(?:mingo,?\s+)?cerca(?:re)? di (?:non\b|\w+(?:are|ere|ire)(?:mi|ti|si|ci|vi|lo|la|li|le|ne)?\b)", n):
        return None  # «cerca di non arrabbiarti», «cerca di stare calmo»: «try to», not a search
    m = re.match(r"(?:mingo,?\s+)?(?:(?:puoi|potresti|riesci a|devo|vorrei|voglio) )?(?:cerca|cercami|cercare|trova|"
                 r"trovami|trovare|ritrova|ritrovare|dov'?e|dove e|apri|aprimi|aprire|recuperami|ritrovami|"
                 r"mi (?:ritrovi|trovi|cerchi|recuperi)|fammi vedere|mostrami)\s+(.+)", raw, re.I) \
        or re.match(r"(?:mingo,?\s+)?(?:non trovo (?:più |piu )?|che fine ha(?:nno)? fatto |c['’ ]?(?:è|e) da qualche parte |"
                    r"mi serve |mi servono |ho bisogno del(?:la|lo|l')? ?|ho scaricato .{0,40}?(?=\b(?:un|una|il|la)\b))(.+)",
                    raw, re.I)
    if m and (re.match(r"(?:mingo,?\s+)?(?:(?:puoi|potresti|riesci a|devo|vorrei|voglio) )?(?:cerca|cercami|cercare|"
                       r"trova|trovami|trovare|ritrova|ritrovare|apri|aprimi|aprire|recuperami|ritrovami)", raw, re.I)
              or FILE_WORDS.search(normalize(m.group(1)))):
        query = re.sub(r",?\s*(dov['’]?(?:è|e)|dove (?:si trova|sta))\??\s*$", "", m.group(1), flags=re.I)
        return Intent("find_file", {"query": query.strip(" ?.,")})


# ---- finding and opening files ----------------------------------------------------------

#  «quel documento con scritto rachele piccoli», «il file che contiene 345469»: what is written inside, not the name
WRITTEN_INSIDE = re.compile(r"\b(?:con (?:sopra |dentro )?scritt[oa]|che contiene|che contengono|dove c['’ ]?(?:è|e) "
                            r"scritto|in cui c['’ ]?(?:è|e)(?: scritto)?|che parla(?:no)? di|che dice)\s+(.+)", re.I)


FOLDER_ASKED = re.compile(r"\bcartell[ae]\b")

# «apri zoom», «avvia il programma VLC»: a program of the Start menu. With an article it is a file: «apri la relazione»
OPEN_ASKED = re.compile(r"\b(?:apri|aprimi|aprire|avvia\w*|lancia\w*|partire)\b", re.I)
A_PROGRAM = re.compile(r"(?:(?:(?:il|la|un)\s+|l['’]\s*)?(?:programma|app|applicazione)\s+(?:(?:di|per)\s+)?)?"
                       r"(?!(?:il|lo|la|i|gli|le|un|uno|una|quest\w+|quel\w*|ultim\w+)\b)(.+)", re.I)


def do_find_file(core, query: str) -> dict:
    m = WRITTEN_INSIDE.search(query)
    if m:
        words = m.group(1).strip(" ?.,«»\"'")
        inside = winsearch.search(words, core.roots())
        if inside:
            return reply(f"{len(inside)} file {'contiene' if len(inside) == 1 else 'contengono'} «{words}»:", file_list(core, [file_row(p) for p in inside]))
        query = words  # nothing inside (or Windows does not index there): maybe it is in the name
    program = OPEN_ASKED.search(core.request) and A_PROGRAM.fullmatch(query)
    if program and pcdo.open_app(normalize(program.group(1))):
        return reply(f"Apro {program.group(1)}.", kind="ok") | {"silent": True}
    folders = core.index.folders(query)
    if folders and FOLDER_ASKED.search(normalize(query)):  # «trova la cartella delle fatture»: the folder itself
        if core.voice_mode:  # said aloud: open the best one
            listing = file_list(core, folders)
            act_open_file(core, folders[0]["path"])
            return reply(f"Ho aperto la cartella «{folders[0]['name']}».", listing, kind="ok")
        n = len(folders)
        return reply(f"Ho trovato {n} {'cartella' if n == 1 else 'cartelle'}:", file_list(core, folders))
    place = core.memory.find_place(query)
    priority = [place[1]] if place else []
    priority += [p for p in core.memory.places().values() if p not in priority]
    results = core.index.search(query, priority=priority)
    if folders and not core.voice_mode:  # «trova scuola»: the folder «Scuola» too, before its files
        shown = {r["path"] for r in folders}
        results = [r for r in results if r["path"] not in shown]
        n, m = len(folders), len(results)
        found = f"{n} {'cartella' if n == 1 else 'cartelle'}" + (f" e {m} file" if m else "")
        return reply(f"Ho trovato {found}:", file_list(core, folders + results))
    if not results:  # no name matches: what is written inside, from the index Windows already keeps
        inside = winsearch.search(query, core.roots())
        if inside:
            return reply(f"Nessun nome corrisponde, ma {len(inside)} file {'parla' if len(inside) == 1 else 'parlano'} di «{query}» al loro interno:",
                         file_list(core, [file_row(p) for p in inside]))
    near = pcdo.similar_apps(program.group(1)) if program and not results else []
    if near:
        return reply(f"Non trovo «{program.group(1)}». Intendevi {' o '.join(near)}?", {"type": "buttons", "buttons": [
            btn(name, "pc_do", {"action": "open_app", "app": normalize(name)}, style="primary") for name in near]})
    alike = core.index.similar(query) if not results else []
    if alike:
        return reply(f"Con il nome «{query}» non trovo niente. Forse intendevi {'questo' if len(alike) == 1 else 'uno di questi'}:",
                     file_list(core, alike))
    if not results and core.index.building:
        return reply("Sto ancora imparando dove sono i tuoi file (succede solo la prima volta). Riprova tra un minuto.")
    if not results:
        return reply(
            f"Non ho trovato file che corrispondono a «{query}». Prova con un'altra parola del nome, "
            "oppure dimmi dove lo tieni di solito: «ricorda che i contratti sono in …».", kind="warn")
    if core.voice_mode:  # said aloud: open where the best one is, and say it in a few words
        top = results[0]
        file_list(core, results)  # «aprilo», «la seconda» keep working
        act_open_location(core, top["path"])
        others = f" Ne ho trovati altri {len(results) - 1}: li vedi nella chat." if len(results) > 1 else ""
        return reply(f"Trovato «{top['name']}» in {_short_folder(top['folder'])}: ti ho aperto la cartella.{others}",
                     file_list(core, results), kind="ok")
    return reply(f"Ho trovato {len(results)} file:", file_list(core, results))


def file_row(p: Path) -> dict:
    st = p.stat()
    return {"path": str(p), "name": p.name, "folder": str(p.parent), "size": files.human_size(st.st_size),
            "modified": time.strftime("%d/%m/%Y", time.localtime(st.st_mtime))}


def file_list(core, results: list[dict]) -> dict:
    core.last_files = [r["path"] for r in results]  # "aprilo", "apri il secondo": what was just shown
    items = []
    for r in results:
        buttons = [btn("Mostra", "open_location", {"path": r["path"]})]
        if r.get("is_folder"):
            items.append({"title": "📁 " + r["name"], "subtitle": f"{r['folder']} · {r['modified']}",
                          "buttons": [btn("Apri", "open_file", {"path": r["path"]}, style="primary"), *buttons]})
            continue
        if Path(r["path"]).suffix.lower() not in security.RISKY_EXT:
            buttons.insert(0, btn("Apri", "open_file", {"path": r["path"]}, style="primary"))
        if Path(r["path"]).suffix.lower() in docfix.SUPPORTED:
            buttons.append(btn("Correggi", "correct_file", {"path": r["path"]}))
        if core.google.connected:
            buttons.append(btn("Drive", "drive_upload", {"path": r["path"]}))
        items.append({"title": r["name"], "subtitle": f"{r['folder']} · {r['size']} · {r['modified']}", "buttons": buttons})
    return {"type": "list", "items": items}


def do_where_is(core, query: str) -> dict:
    place = core.memory.find_place(query)
    if place:
        name, path = place
        return reply(f"Mi avevi detto che «{name}» sono qui: {path}",
                     {"type": "buttons", "buttons": [btn("Apri la cartella", "open_location", {"path": str(path)}, style="primary")]})
    return do_find_file(core, query)


def do_open_shown(core, n: int = 1, where: bool = False) -> dict:
    """«Aprilo», «apri il secondo», «fammi vedere dov'è»: a file of the last answer (the core's route_followup)."""
    if not 1 <= n <= len(core.last_files):
        return reply(f"Ti ho mostrato {len(core.last_files)} file: quale apro?", kind="warn")
    path = core.last_files[n - 1]
    return act_open_location(core, path) if where else act_open_file(core, path)


def act_open_location(core, path: str, **_) -> dict:
    p = Path(path)
    if not p.exists():
        return reply("Questo file non esiste più.", kind="warn")
    if IS_WINDOWS:
        if p.is_dir():
            subprocess.Popen(["explorer.exe", str(p)])
        else:
            subprocess.Popen(["explorer.exe", "/select,", str(p)])
    elif IS_MACOS:
        from mingo.desktop.macos_system import open_path
        open_path(p, reveal=True)
    return reply(f"Ho aperto la cartella di «{p.name}».", kind="ok") | {"silent": True}


def act_open_file(core, path: str) -> dict:
    p = Path(path)
    if p.suffix.lower() in security.RISKY_EXT | security.MACRO_EXT:
        raise PermissionError("Questo è un programma: per sicurezza non lo avvio io. Usa «Mostra» per vederlo nella cartella.")
    if not p.exists():
        return reply("Questo file non esiste più.", kind="warn")
    if IS_WINDOWS:
        os.startfile(str(p))
    elif IS_MACOS:
        from mingo.desktop.macos_system import open_path
        open_path(p)
    return reply(f"Ho aperto «{p.name}».", kind="ok") | {"silent": True}


# ---- tidying, copies and space --------------------------------------------------------------

def do_duplicates(core, folder: str | None = None) -> dict:
    roots = [core.resolve_folder(folder)] if folder else core.roots()
    groups = files.find_duplicates(roots)
    if not groups:
        where = folder or "nelle tue cartelle"
        return reply(f"Nessun file doppio trovato {('in ' + where) if folder else where}.", kind="ok")
    to_move = [f["path"] for g in groups for f in g if not f["keep"]]
    wasted = sum(g[0]["bytes"] * (len(g) - 1) for g in groups)
    pid = core.make_plan("duplicates", paths=to_move)
    items = []
    for g in groups[:25]:
        keep = next(f for f in g if f["keep"])
        others = [f for f in g if not f["keep"]]
        items.append({
            "title": f"{keep['name']} · {keep['size']}",
            "subtitle": f"Tengo: {keep['folder']}\nCopie da togliere: " + "; ".join(o["folder"] for o in others)
            if others else "File molto grande, confrontato solo in parte: decidi tu quale tenere.",
        })
    return reply(
        f"Ho trovato {len(groups)} file con copie identiche: liberando le copie recuperi {files.human_size(wasted)}. "
        "Tengo l'originale (quello più vecchio e fuori da Download) e metto le copie da parte: "
        "puoi annullare in qualsiasi momento.",
        {"type": "list", "items": items},
        {"type": "buttons", "buttons": [btn("Togli la copia" if len(to_move) == 1 else f"Togli {len(to_move)} copie", "dup_apply", {"plan": pid}, style="primary")]},
    )


def act_dup_apply(core, plan: str) -> dict:
    data = core.take_plan(plan, "duplicates")
    return core.quarantine([Path(p) for p in data["paths"]], "Ho tolto i file doppi")


def do_empty_folder(core, folder: str) -> dict:
    """«svuota la cartella degli screenshot»: the files in it go to the safe area (30 days, then the Recycle Bin),
    only after «Sì», and with Annulla. The folders inside it are left alone."""
    path = screenshots_dir() if folder == "Screenshot" else core.resolve_folder(folder)
    shown = "Immagini › Screenshot" if folder == "Screenshot" else folder
    if not path.is_dir() or not files.is_allowed(path, core.roots()):
        return reply(f"Non trovo la cartella {shown}.", kind="warn")
    inside = sorted((p for p in path.iterdir() if p.is_file() and not p.name.startswith((".", "~$"))
                     and p.name.lower() != "desktop.ini"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not inside:
        return reply(f"La cartella {shown} è già vuota.", kind="ok")
    size = sum(p.stat().st_size for p in inside)
    pid = core.make_plan("quarantine", paths=[str(p) for p in inside], reason=f"Ho svuotato {shown}")
    folders_left = sum(1 for p in path.iterdir() if p.is_dir())
    note = f" Le {folders_left} sottocartelle restano dove sono." if folders_left else ""
    items = [{"icon": "file", "title": p.name, "subtitle": files.human_size(p.stat().st_size)} for p in inside[:6]]
    if len(inside) > 6:
        items.append({"icon": "file", "title": f"… e altri {len(inside) - 6}", "subtitle": ""})
    return reply(
        f"Tolgo {len(inside)} file da {shown} ({files.human_size(size)})?{note} Restano in un'area sicura per 30 "
        "giorni, poi vanno nel Cestino: puoi annullare.",
        {"type": "list", "items": items},
        {"type": "buttons", "buttons": [btn(f"Sì, togli {len(inside)} file", "quarantine_apply", {"plan": pid}, style="primary"),
                                        btn("Apri la cartella", "open_location", {"path": str(path)})]},
        kind="warn")


READ_LIMIT = 4000  # characters shown in the chat: a long document is opened instead
READABLE = {".txt", ".md", ".markdown", ".doc", ".docx", ".odt", ".rtf", ".pdf", ".csv"}


def do_read_file(core, query: str, summary: bool = False, aloud: bool = False) -> dict:
    """«leggi il file appunti sul desktop»: what is written in it, in the chat (aloud if asked), or a summary."""
    results = [r for r in core.index.search(query) if Path(r["path"]).suffix.lower() in READABLE]
    if not results:
        return reply(f"Non trovo un documento da leggere per «{query}». Prova con un'altra parola del nome.", kind="warn")
    return act_read_file(core, results[0]["path"], summary=summary, aloud=aloud,
                         others=[r["path"] for r in results[1:4]])


def act_read_file(core, path: str, summary: bool = False, aloud: bool = False, others: list | None = None) -> dict:
    from mingo.tools.textract import extract_text

    p = Path(path)
    if not p.is_file() or not files.is_allowed(p, core.roots()):
        return reply("Questo file non lo trovo più tra le tue cartelle.", kind="warn")
    text = extract_text(p).strip()
    if not text:
        return reply(f"In «{p.name}» non trovo testo da leggere (forse è una scansione o è protetto).", kind="warn")
    buttons = [btn("Apri il file", "open_file", {"path": str(p)}, style="primary")]
    if not summary and len(text) > 600:
        buttons.append(btn("Riassumilo", "read_file", {"path": str(p), "summary": True}))
    if summary:
        if core.llm.status()["state"] not in ("ready", "running"):
            return core.llm_missing("missing")
        from mingo.tools import writing
        body = core.llm.chat(writing.PROMPTS["riassumi"] + " /no_think", text[:9000], max_tokens=500)
        head = f"«{p.name}» in breve:"
    else:
        body = text if len(text) <= READ_LIMIT else text[:READ_LIMIT].rsplit("\n", 1)[0] + "\n\n…"
        head = f"Ecco cosa c'è scritto in «{p.name}»" + (" (l'inizio: è lungo, il resto lo vedi aprendolo):" if len(text) > READ_LIMIT else ":")
    buttons.append(btn("Leggimelo ad alta voce", "read_aloud", {"text": body}))
    buttons += [btn(f"No, «{Path(o).name}»", "read_file", {"path": o, "summary": summary}) for o in (others or [])]
    if aloud:
        act_read_aloud(core, body)
    return reply(f"{head}\n\n{body}", {"type": "buttons", "buttons": buttons}, kind="info") | {"silent": aloud}


def act_read_aloud(core, text: str) -> dict:
    if not core.speaker.available:
        return reply("Su questo PC non riesco a leggere ad alta voce.", kind="warn")
    threading.Thread(target=core.speaker.say, args=(text[:READ_LIMIT],), name="read-aloud", daemon=True).start()
    return reply("Te lo leggo.", kind="ok") | {"silent": True}


def act_quarantine_apply(core, plan: str) -> dict:
    """«Metti da parte i vecchi installer» of the space answer."""
    data = core.take_plan(plan, "quarantine")
    return core.quarantine([Path(p) for p in data["paths"]], data["reason"])


# The first time, how the person wants things tidied: one question at a time, each only when it matters
STYLE = {"my_folders": (True, False), "desktop": ("here", "documents")}


def _style_question(core, paths: list[Path], asked: list[str], profile) -> dict | None:
    style, desktop = core.settings.tidy_style, user_folders()["Desktop"]
    pending = [k for k, needed in (("my_folders", bool(profile.folders)), ("desktop", desktop in paths))
               if needed and k not in style]
    if not pending:
        return None
    intro = "" if style else ("Prima di mettere in ordine, " + ("due domande veloci" if len(pending) == 2 else
                                                                "una domanda veloce") + ": te lo chiedo solo la prima volta.\n")
    more = {"folders": asked}
    if pending[0] == "my_folders":
        # first the ones that look like the person's: a topic in the name, documents inside (not «League of Legends»)
        mine = sorted(profile.folders, key=lambda f: not (organize.folder_topic(f.name, loose=True) or any(
            ext in organize.TEXT_LIKE for ext in f.extensions)))
        names = [f.name for f in mine]
        shown = ", ".join(f"«{n}»" for n in names[:6]) + (f" e altre {len(names) - 6}" if len(names) > 6 else "")
        deep = next((f for f in mine if f.subfolders), None)  # the example too: «scuola › 1 anno», not a game's «Replays»
        example = f" (per esempio «{deep.name} › {deep.subfolders[0]}»)" if deep else ""
        return reply(
            f"{intro}Hai già delle cartelle tue: {shown}. Quando un file è proprio di una di queste, lo metto lì dentro, "
            f"anche in una sottocartella{example}?",
            {"type": "buttons", "buttons": [
                btn("Sì, usa le mie cartelle", "organize_style", {"key": "my_folders", "value": True, **more}, style="primary"),
                btn("No, fai cartelle nuove per argomento", "organize_style", {"key": "my_folders", "value": False, **more})]})
    theirs = " che non vanno in una tua cartella" if profile.folders and style.get("my_folders", True) else ""
    return reply(
        f"{intro}I file sparsi sul desktop{theirs}, dove li metto?",
        {"type": "buttons", "buttons": [
            btn("Sul desktop, in cartelle per argomento", "organize_style", {"key": "desktop", "value": "here", **more},
                style="primary"),
            btn("In Documenti", "organize_style", {"key": "desktop", "value": "documents", **more})]})


def act_organize_style(core, key: str, value, folders: list[str] | None = None) -> dict:
    if key not in STYLE or value not in STYLE[key]:
        raise ValueError("Risposta sconosciuta.")
    core.settings.tidy_style = {**core.settings.tidy_style, key: value}
    core.settings.save()
    return do_organize(core, folders=folders or ["Download"])


def act_organize_style_again(core, folders: list[str] | None = None) -> dict:
    core.settings.tidy_style = {}
    core.settings.save()
    return do_organize(core, folders=folders or ["Download"])


def do_organize(core, folder: str = "Download", folders: list[str] | None = None) -> dict:
    asked = [str(f) for f in (folders or [folder])]
    paths = [core.resolve_folder(f) for f in asked]
    paths = list(dict.fromkeys(paths))
    roots = core.roots()
    if not all(files.is_allowed(p, roots) for p in paths):
        return reply("Questa cartella non la tocco: posso ordinare solo le tue cartelle personali.", kind="warn")
    desktop = user_folders()["Desktop"]
    profile = organize.user_style.learn_user_order()  # once for all the folders: only their first layer
    question = _style_question(core, paths, asked, profile)
    if question:
        return question
    style = core.settings.tidy_style
    llm = core.llm_if_ready()
    deadline, ai_left = time.time() + 90, 25  # shared by all the folders
    plan = {"items": [], "left": [], "busy": [], "installers": 0}
    per_folder = []
    for path in paths:
        # asked now: a file saved a moment ago is tidied too, unless it is still open (the 2 minutes of the planner
        # are for the tidy that runs by itself). «appunti (2)» saved 36 s before was left out without a word
        part = organize.plan_by_topic(path, memory=core.memory, llm=llm, ai_budget=ai_left, min_age_seconds=0,
                                      time_budget=max(5.0, deadline - time.time()), profile=profile,
                                      group_in_place=path == desktop and style.get("desktop", "here") == "here",
                                      my_folders=style.get("my_folders", True))
        ai_left = max(0, ai_left - part["ai_calls"])
        for key in ("items", "left", "busy"):
            plan[key] += part[key]
        plan["installers"] += part["installers"]
        per_folder.append((path, len(part["items"])))
    where = _folder_names(paths)
    notes = []
    left, inst = len(plan["left"]), plan["installers"]
    if left:
        notes.append("1 file lo lascio dov'è perché non sono sicuro di cosa sia." if left == 1 else
                     f"{left} file li lascio dove sono perché non sono sicuro di cosa siano.")
    if plan["busy"]:
        busy = plan["busy"]
        notes.append(f"«{busy[0]}» è ancora aperto: lo lascio dov'è, chiudilo e richiedimelo." if len(busy) == 1 else
                     f"{len(busy)} file sono ancora aperti ({', '.join(busy[:3])}): li lascio dove sono, chiudili e "
                     "richiedimelo.")
    if inst:
        notes.append(("C'è 1 programma di installazione" if inst == 1 else f"Ci sono {inst} programmi di installazione")
                     + ": se vuoi li metto da parte con «Libera spazio».")
    if not plan["items"]:
        return reply(f"In {where} non c'è niente che saprei sistemare meglio. " + " ".join(notes), kind="ok")
    pid = core.make_plan("organize", folders=[str(p) for p in paths], items=plan["items"])
    rows = organize.summarize(plan)
    by = "nelle tue cartelle e per argomento" if any(i.get("mine") for i in plan["items"]) else "divisi per argomento"
    if len(paths) > 1:
        counts = ", ".join(f"{organize.friendly_path(p)} {n}" for p, n in per_folder if n)
        how = f"{by} ({counts})"
        if desktop in paths and style.get("desktop", "here") == "here":
            how += ". Gli altri del desktop li raggruppo in cartelle sul desktop stesso"
    elif paths[0] == desktop and style.get("desktop", "here") == "here":
        how = f"{by}; gli altri li raggruppo in cartelle sul desktop stesso"
    else:
        how = by
    return reply(
        f"Ecco come metterei in ordine {where}: {len(plan['items'])} file, {how}. "
        "Collegamenti e programmi restano dove sono. Non cancello niente e puoi annullare. " + " ".join(notes),
        {"type": "list", "items": [{
            "icon": "folder",
            "title": f"{r['label']} · {r['count']} file",
            "subtitle": f"→ {r['dest']}\n" + ", ".join(r["examples"]) + (" …" if r["count"] > 3 else "")
                        + (f"\n(riconosciuti con l'IA: {r['ai']})" if r["ai"] else ""),
            # «questo no»: the × on the right takes this group out of the plan (the person's idea, 2026-12-09)
            "buttons": [{**btn("×", "organize_drop", {"plan": pid, "dest": r["path"]}), "drop": True,
                         "hint": f"Non spostare questi file in {r['label']}"}],
        } for r in rows]},
        {"type": "buttons", "buttons": [btn("Metti in ordine", "organize_apply", {"plan": pid}, style="primary"),
                                        btn("Cambia come ordino", "organize_style_again", {"folders": asked})]},
    )


# ---- grouping some files in a folder («i 3 .md sul desktop raggruppali in una cartella», the user 2026-12-19) ----

FILE_TYPES = {"pdf": {"pdf"}, "foto": {"jpg", "jpeg", "png", "heic", "webp", "gif"},
              "immagini": {"jpg", "jpeg", "png", "heic", "webp", "gif", "bmp"}, "word": {"doc", "docx"},
              "excel": {"xls", "xlsx", "csv"}, "powerpoint": {"ppt", "pptx"}, "video": {"mp4", "mov", "avi", "mkv"},
              "markdown": {"md"}, "musica": {"mp3", "wav", "m4a", "flac"}, "zip": {"zip", "rar", "7z"}}
EXT_SAID = re.compile(r"(?:\.|\bpunto\s+)([a-z0-9]{1,5})\b")  # «i .md», «i punto md» (said)
# «le file md», «i md del desktop»: the extension said bare, after «file» or an article (the voice drops the dot)
KNOWN_EXT = set().union(*FILE_TYPES.values()) | {"md", "txt", "rtf", "odt", "ods", "odp", "epub"}
BARE_EXT = re.compile(rf"\b(?:file|i|gli|le|tutti i|tutte le)\s+({'|'.join(sorted(KNOWN_EXT))})\b")
ANY_EXT = re.compile(rf"\b({'|'.join(sorted(KNOWN_EXT))})\b")  # none of them is an Italian word
# with a type of file and «in una cartella»: «sistemare tutti i file.md del desktop in una cartella» (2026-12-19)
GROUP_VERB = re.compile(r"\b(?:raggrupp\w*|riunisc\w*|raccogli\w*|metti\w*\s+insieme|mett\w*|spost\w*|"
                        r"butta\w*|infila\w*|sistem\w*|ordin\w*|organizz\w*)\b")


def _said_types(n: str, present: set[str]) -> set[str]:
    """The extensions asked, among those in the folder; one letter off is the voice («punto med» for «punto md»)."""
    want = set()
    for ext in EXT_SAID.findall(n) + ANY_EXT.findall(n):  # here the request is about files: «le cose md» too
        close = [e for e in present if e == ext] or [e for e in present if finder.distance(ext, e) == 1]
        if len(close) == 1:
            want.add(close[0])
    for word, exts in FILE_TYPES.items():
        if re.search(rf"\b{word}\b", n):
            want |= exts & present
    return want


def rule_group_files(raw, n, said, original):
    low = original.lower()
    if GROUP_VERB.search(n) and re.search(r"\bcartell[ae]\b", n) and (
            EXT_SAID.search(low) or BARE_EXT.search(n) or re.search(rf"\b(?:i|le|tutti i|tutte le|\d+|tre|due|quattro|cinque)\s+"
                                              rf"(?:file\s+)?(?:{'|'.join(FILE_TYPES)})\b", n)):
        return Intent("group_files", {"text": original})


def do_group_files(core, text: str) -> dict:
    from mingo.understanding import router

    text = router.clean(text)  # «sul dekstop» → «sul desktop»
    found = _folders_said(core, text)
    if len(found) > 1:
        return _which_folder(text, f"Hai più cartelle «{found[0].name}»: in quale sono i file?", found)
    if found:
        return _group_in(core, found[0], text)
    # no folder said («mettimi i file md in una cartella»): where such files are, among the person's own folders
    roots = core.roots()
    have = [f for f in (user_folders().get(label) for label in folder_names.ROOTS)
            if f and f.is_dir() and files.is_allowed(f, roots) and _of_type(f, text)]
    if len(have) == 1:
        return _group_in(core, have[0], text)
    if have:
        return _which_folder(text, "Ne trovo in più cartelle: quali metto insieme?", have)
    return {**reply("Non trovo file di quel tipo sul desktop, nei Documenti, nelle Immagini o nei Download. In quale "
                    "cartella sono? Dimmi per esempio «sul desktop» o «dentro scuola».", kind="warn"),
            "ask": {"action": "group_files_in", "intent": "group_files", "args": {"text": text}}}


def act_group_files_in(core, text: str, path: str = "", said: str = "") -> dict | None:
    """The folder for «metti i .md in una cartella»: pressed among those proposed (`path`) or said answering Mingo's
    question (`said`, «sul desktop»). None when the answer names no folder: it is then a new request."""
    if path:
        folder = Path(path)
        if not files.is_allowed(folder, core.roots()):
            raise PermissionError("Questa cartella non la tocco.")
        return _group_in(core, folder, text)
    found = _folders_said(core, said) or _folders_said(core, "in " + said)  # «scuola», «desktop» alone
    if len(found) != 1:
        return None
    return _group_in(core, found[0], text + " " + said)


def _folders_said(core, text: str) -> list[Path]:
    from mingo.understanding import router

    found, _words = folder_names.place(text)
    # «le foto del desktop»: not after «sul», «nella»; «foto» is the type asked here, not the Immagini folder
    labels = [router.FOLDER_WORDS.get(w) for w in re.findall(r"\w+", normalize(text)) if w not in FILE_TYPES]
    labels = [label for label in labels if label]
    if not found and labels:
        found = [core.resolve_folder(labels[0])]
    roots = core.roots()
    return [f for f in found if files.is_allowed(f, roots)]


def _of_type(folder: Path, text: str) -> list[Path]:
    """The files right in `folder` of the types the request asks («i .md», «le foto»)."""
    try:
        entries = [p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")]
    except OSError:
        return []
    want = _said_types(text.lower(), {p.suffix[1:].lower() for p in entries if p.suffix})
    return sorted((p for p in entries if p.suffix[1:].lower() in want), key=lambda p: p.name.lower())


def _which_folder(text: str, question: str, folders: list[Path]) -> dict:
    """A button per folder; the folder can also be said («sul desktop»), Mingo remembers it asked."""
    return {**reply(question, {"type": "buttons", "buttons": [
                btn(organize.friendly_path(f), "group_files_in", {"text": text, "path": str(f)}) for f in folders[:6]]}),
            "ask": {"action": "group_files_in", "intent": "group_files", "args": {"text": text}}}


def _group_in(core, folder: Path, text: str) -> dict:
    where = organize.friendly_path(folder)
    chosen = _of_type(folder, text)
    if not chosen:
        return reply(f"Non trovo file di quel tipo in «{where}»: dimmi il tipo, per esempio «i .md» o «i pdf».", kind="warn")
    named = re.search(r"\b(?:chiamat[ao]|di nome|che si chiam[ai]|con (?:il )?nome)\s+[«\"']?([^»\"',.?!]+)", text, re.I)
    exts = sorted({p.suffix[1:].lower() for p in chosen})
    name = folder_names.safe(named.group(1)) if named else "File " + " e ".join(e.upper() for e in exts)
    batch = core.log.begin("group_files", f"Ho messo {len(chosen)} file di «{where}» nella cartella «{name}»")
    moved = []
    for p in chosen:
        try:
            moved.append(batch.move(p, folder / name).name)
        except OSError:
            continue
    action_id = batch.commit()
    core.reindex_moves(action_id)
    if not moved:
        return reply("Non sono riuscito a spostarli: forse sono aperti. Chiudili e richiedimelo.", kind="warn")
    return reply(f"Fatto: ho messo {len(moved)} file di «{where}» nella cartella «{name}»: {', '.join(moved)}.",
                 undo_block(action_id), kind="ok")


def do_make_folders(core, text: str) -> dict:
    """New folders in a folder of the person, on the desktop if they name none: those called by name are made at once, those
    that Mingo chose itself («una per ogni materia») are proposed first, each with its × («questa no»), and made on «Crea»."""
    found, words = folder_names.place(text)
    names, kind = folder_names.wanted(text, words)
    if not found and not kind and not folder_names.elsewhere(text):
        found = [user_folders()["Desktop"]]
    roots = core.roots()
    found = [f for f in found if files.is_allowed(f, roots)]
    if not found:
        return {**reply("In quale cartella? Dimmi per esempio «dentro scuola», «nei Documenti» o «sul desktop».",
                        kind="warn"),
                "ask": {"action": "make_folders_answer", "intent": "make_folders", "args": {"text": text}}}
    if len(found) > 1:
        return reply(f"Hai più cartelle «{found[0].name}»: in quale?",
                     {"type": "buttons", "buttons": [btn(organize.friendly_path(f), "make_folders_in",
                                                         {"path": str(f), "text": text}) for f in found[:6]]})
    return _new_folders(core, found[0], names, kind, one=not re.search(r"\bcartelle\b", normalize(text)))


def act_make_folders_answer(core, text: str, said: str) -> dict | None:
    """«In quale cartella?» › «dentro scuola», «sul desktop», «scuola»; None when no folder is named."""
    where = said if re.search(rf"\b{folder_names.PLACE}\w", normalize(said)) else "in " + said
    if not folder_names.place(where)[0]:
        return None
    return do_make_folders(core, f"{text} {where}")


def act_make_folders_in(core, path: str, text: str) -> dict:
    folder = Path(path)
    if not files.is_allowed(folder, core.roots()):
        raise PermissionError("Questa cartella non la tocco.")
    names, kind = folder_names.wanted(text, normalize(folder.name))
    return _new_folders(core, folder, names, kind, one=not re.search(r"\bcartelle\b", normalize(text)))


def act_make_folders_names(core, path: str, one: bool, said: str) -> dict | None:
    """«Come la chiamo?» › «Vacanze», «chiamala Casa al mare». None when it is a question or a speech: a new request."""
    names = folder_names.names(said, one)
    return _new_folders(core, Path(path), names, "", one) if names and "?" not in said and len(said.split()) < 9 else None


def _new_folders(core, folder: Path, names: list[str], kind: str, one: bool) -> dict:
    where = organize.friendly_path(folder)
    if kind and not names:
        names = folder_names.names_for(folder, kind, core.llm_if_ready())
    said = [n for n in dict.fromkeys(folder_names.safe(n) for n in names) if n]
    names = [n for n in said if not (folder / n).exists()]
    if said and not names and not kind:
        return reply(f"C'è già in «{where}»: {', '.join(f'«{n}»' for n in said)}.",
                     {"type": "buttons", "buttons": [btn("Mostra", "open_location", {"path": str(folder / said[0])})]})
    if not names:
        ask = f"Non so ancora quali fare in «{where}», una per ogni {kind}: dimmi i nomi, per esempio «storia e inglese»." if kind else \
            "Come la chiamo?" if one else "Come le chiamo? Dimmi i nomi, per esempio «storia e inglese»."
        return {**reply(ask), "ask": {"action": "make_folders_names", "intent": "make_folders",
                                      "args": {"path": str(folder), "one": one and not kind}}}
    pid = core.make_plan("make_folders", folder=str(folder), names=names, per=kind)
    if not kind:  # their own words: nothing to choose, and «Annulla» is there
        return act_make_folders(core, pid)
    return reply(
        f"Creo in «{where}» una cartella per ogni {kind}. Togli con la × quelle che non vuoi.",
        {"type": "list", "items": [{"icon": "folder", "title": n, "buttons": [
            {**btn("×", "make_folders_drop", {"plan": pid, "name": n}), "drop": True, "hint": f"Non creare «{n}»"}]}
            for n in names]},
        {"type": "buttons", "buttons": [btn("Crea le cartelle", "make_folders", {"plan": pid}, style="primary")]})


def act_make_folders_drop(core, plan: str, name: str) -> dict:
    data = core.plans.get(plan)
    if not data or data["kind"] != "make_folders":
        raise ValueError("Questa proposta è scaduta. Chiedimelo di nuovo e la rifaccio.")
    data["names"] = [n for n in data["names"] if n != name]
    return {"text": "", "blocks": [], "silent": True}


def act_make_folders(core, plan: str) -> dict:
    data = core.take_plan(plan, "make_folders")
    folder = Path(data["folder"])
    if not files.is_allowed(folder, core.roots()):
        raise PermissionError("Questa cartella non la tocco.")
    names = [n for n in (folder_names.safe(n) for n in data["names"]) if n]
    if not names:
        return reply("Non creo niente: hai tolto tutte le cartelle.", kind="ok")
    where = organize.friendly_path(folder)
    made = f"la cartella «{names[0]}» in «{where}»" if len(names) == 1 else f"{len(names)} cartelle in «{where}»"
    batch = core.log.begin("make_folders", f"Ho creato {made}")
    for n in names:
        batch.mkdir(folder / n)
    action_id = batch.commit()
    if data.get("per"):  # what the person said goes in Mingo's memory: «2 anno» is kept by subject
        known = core.memory.folder_orders()
        topic = next((known[str(p)][0] for p in (folder, folder.parent) if str(p) in known), "vari")
        inside = tuple(sorted(p.name for p in folder.iterdir() if p.is_dir()))
        core.memory.remember_folder_order(folder, topic, data["per"], "", inside)
    listed = f": {', '.join(names)}" if len(names) > 1 else ""
    return reply(f"Fatto: ho creato {made}{listed}.", undo_block(action_id), kind="ok")


def act_organize_drop(core, plan: str, dest: str) -> dict:
    """The × beside a group of the preview: those files stay where they are, the rest is still to be tidied."""
    data = core.plans.get(plan)
    if not data or data["kind"] != "organize":
        raise ValueError("Questa proposta è scaduta. Chiedimelo di nuovo e la rifaccio.")
    data["items"] = [i for i in data["items"] if i["dest"] != dest]
    return {"text": "", "blocks": [], "silent": True}


def act_organize_apply(core, plan: str) -> dict:
    data = core.take_plan(plan, "organize")
    if not data["items"]:
        return reply("Non c'è più niente da spostare: hai tolto tutte le proposte.", kind="ok")
    folders = [Path(f) for f in data["folders"]]
    roots = core.roots()
    if not all(files.is_allowed(f, roots) for f in folders):
        raise PermissionError("Questa cartella non la tocco.")
    items = [i for i in data["items"] if files.is_allowed(Path(i["dest"]), roots)]
    where = _folder_names(folders)
    summary = f"Ho messo in ordine {where}: {len(items)} file {'sistemato' if len(items) == 1 else 'divisi per argomento'}"
    action_id, moved = files.apply_plan(core.log, folders, items, summary)
    core.reindex_moves(action_id)
    return reply(f"Fatto! Ho sistemato {moved} file di {where} per argomento.", undo_block(action_id), kind="ok")


def _italian_name(folder: dict) -> str:
    """«Downloads», «Documents» on the disk are «Download», «Documenti» in Windows (and in Mingo's words)."""
    by_name = {p.name.lower(): label for label, p in user_folders().items()}
    return by_name.get(folder["name"].lower(), folder["name"])


def do_space(core) -> dict:
    report = files.folder_report(core.roots())
    perf = system.performance_report()
    blocks = [{"type": "stats", "items": [
        {"label": "Spazio libero", "value": f"{perf['disk_free']} su {perf['disk_total']}",
         "level": "alta" if perf["disk_free_percent"] < 10 else "media" if perf["disk_free_percent"] < 20 else "ok"},
        {"label": "File temporanei", "value": perf["temp"], "level": "ok"},
    ] + [{"label": _italian_name(f), "value": f["size"], "level": "ok"} for f in report["folders"][:4]]}]
    if report["old_installers"]:
        total = sum(f["bytes"] for f in report["old_installers"])
        pid = core.make_plan("quarantine", paths=[f["path"] for f in report["old_installers"]], reason="Vecchi file di installazione")
        blocks.append({"type": "list", "title": f"Programmi di installazione vecchi ({files.human_size(total)})",
                       "items": [{"title": f["name"], "subtitle": f"{f['folder']} · {f['size']}"} for f in report["old_installers"][:8]]})
        blocks.append({"type": "buttons", "buttons": [btn("Metti da parte i vecchi installer", "quarantine_apply", {"plan": pid}, style="primary")]})
    if report["big_files"]:
        blocks.append({"type": "list", "title": "I file più grandi",
                       "items": [{"title": f["name"], "subtitle": f"{f['folder']} · {f['size']}",
                                  "buttons": [btn("Mostra", "open_location", {"path": f["path"]})]} for f in report["big_files"]]})
    blocks.append({"type": "buttons", "buttons": [
        btn("Trova i file doppi", "chat", {"text": "trova i file doppi"}),
        btn("Apri Pulizia disco di Windows", "open_tool", {"tool": "cleanup"}),
    ]})
    return reply("Ecco dove se ne va lo spazio:", *blocks)


# ---- jobs (JOBS; run by the core's engines/background.py) ------------------------------------

def job_index_refresh(core) -> None:
    # watched (Windows tells Mingo every change at once): a full scan once a day, just to be safe
    if core.index.is_stale(max_age=23 * 3600 if core.index.watching else 5 * 3600):
        core.index.build()


def job_tidy_downloads(core) -> None:
    folder = user_folders()["Download"]
    if not folder.exists():
        return
    days = core.settings.tidy_after_days
    llm = core.llm if core.llm.status()["state"] == "running" else None  # never starts the AI nobody asked for
    plan = organize.plan_by_topic(folder, memory=core.memory, llm=llm, min_age_seconds=days * 24 * 3600, ai_budget=10,
                                  time_budget=60, my_folders=core.settings.tidy_style.get("my_folders", True))
    roots = core.roots()
    items = [i for i in plan["items"] if files.is_allowed(Path(i["dest"]), roots)]
    if not items:
        return
    summary = f"Ho messo in ordine {len(items)} file vecchi di Download"
    action_id, moved = files.apply_plan(core.log, [folder], items, summary)
    if not moved:
        return
    core.reindex_moves(action_id)
    topics = ", ".join(r["label"] for r in organize.summarize({"items": items})[:4])
    core.news.add(
        "tidy", f"{summary} (più vecchi di {days} giorni), per argomento: {topics}.",
        [{"label": "Annulla", "action": "undo", "args": {"id": action_id}, "style": "ghost"},
         {"label": "Apri Download", "action": "open_location", "args": {"path": str(folder)}, "style": "ghost"}],
    )
    core.notify("Download in ordine", f"{summary}. Se vuoi, puoi annullare da Mingo.")


def job_duplicate_scan(core) -> None:
    groups = files.find_duplicates(core.roots(), time_budget=120)
    copies = sum(len(g) - 1 for g in groups)
    wasted = sum(g[0]["bytes"] * (len(g) - 1) for g in groups)
    if copies < 3 and wasted < 50 * 1024**2:
        return
    text = f"Ho trovato {copies} copie di file identici: togliendole recuperi {files.human_size(wasted)}."
    core.news.add("copy", text, [{"label": "Vedi e sistema", "action": "chat", "args": {"text": "trova i file doppi"}, "style": "primary"}], key="duplicates")
    core.notify("File doppi", text)


# The «come si fa» guides of this area (they were mingo/tools/howto.py's GUIDE): the core's engine tries them in
# howto.ORDER, do_howto answers. (id, what the question is about, the answer, extra: {"settings": page} or
# {"do": request for Mingo}).
HOWTO = [
    ("unzip", r"\bestra(?:rre|ggo|rlo|rla|rli|rle|i|e|endo)\b|scompatt\w*|decomprim\w*|apr\w*\s+(?:un\s+|il\s+|uno\s+)?(?:file\s+)?(?:zip|rar|7z)|unzip|\brar\b|\b7z\b|zippat\w*\b.*\bapr\w*|apr\w*\b.*\bzippat\w*|"
              r"\b(?:cartella|file)\s+compress\w*\b.*\bapr\w*|\bapr\w*\b.*\b(?:cartella|file)\s+compress\w*",
     "Tasto destro sul file ZIP › «Estrai tutto» › «Estrai». I RAR e 7z si aprono allo stesso modo su Windows 11; "
     "su Windows 10 serve un programma come 7-Zip.", None),
    ("zip", r"\bzip\w*|comprim\w*|compress\w*|archivio\s+zip|file\s+zip|cartella\s+compressa|ridurre\s+(?:il\s+)?peso\s+di\s+una\s+cartella",
     "Tasto destro sulla cartella (o sui file) › «Comprimi in» › «File ZIP» (su Windows 10: «Invia a» › «Cartella "
     "compressa»). Per aprire uno ZIP: tasto destro › «Estrai tutto».", None),
    ("rename", r"rinomin\w*|cambiare\s+(?:il\s+)?nome\s+(?:a\s+|di\s+|al\s+|alla\s+)?(?:un\s+|una\s+|il\s+|la\s+|questo\s+|questa\s+)?(?:file|cartella|documento|foto)|cambio\s+nome\s+a\s+un\s+file",
     "Clicca una volta sul file e premi F2, scrivi il nuovo nome e Invio.", None),
    ("downloads_folder", r"a\s+finire\b.*\b(?:scaric\w*|allegat\w*|download)|(?:scaric\w*|allegat\w*)\b.*\bdove\s+(?:va|vanno|finisc\w*)|"
                          r"\bdove\s+(?:va|vanno|finisc\w*)\b.*\b(?:scaric\w*|allegat\w*|download)",
     "I file scaricati (anche gli allegati delle mail) finiscono nella cartella Download. Te la apro io.",
     {"do": "apri i download"}),
    ("bin_explain", r"cestino\b.*\b(?:devo|bisogna|va)\s+svuot\w*|svuot\w*\b.*\bo\s+no\b|(?:cestino|svuot\w*)\b.*\bper\s+sempre\b|"
                    r"^(?!.*\b(?:cartell\w*|download|memoria|cache)\b)(?:.*\bsvuot\w*\b.*\b(?:perd\w*|recuper\w*|riprend\w*)|"
                    r".*\b(?:perd\w*|recuper\w*|riprend\w*)\b.*\bsvuot\w*)",
     "Quando svuoti il Cestino le cose buttate spariscono per sempre: finché non lo svuoti si possono ancora riprendere. "
     "Svuotarlo non è obbligatorio, e io non lo faccio mai senza chiedertelo.", None),
    ("empty_bin", r"svuot\w*\s+(?:il\s+)?cestino",
     "Tasto destro sul Cestino (sul desktop) › «Svuota cestino». Oppure dimmi «svuota il cestino».", {"do": "svuota il cestino"}),
    ("recover_deleted", r"recuper\w*|ripristin\w*\s+(?:un\s+)?file|file\s+cancellat\w*|cancellato\s+(?:un\s+)?file|cestino",
     "Apri il Cestino sul desktop, tasto destro sul file › «Ripristina»: torna dov'era. Se l'ho spostato io, dimmi «annulla».", None),
    ("backup", r"backup|copia\s+di\s+sicurezza|salvare\s+tutti\s+i\s+(?:miei\s+)?file",
     "Il modo più semplice: copia Documenti, Immagini e Desktop su un disco esterno. In automatico: Impostazioni › "
     "Account › «Backup di Windows» (su OneDrive). Posso anche caricare io i file su Google Drive.",
     {"settings": "ms-settings:backup"}),
    ("open_with", r"aprire\s+(?:un\s+file\s+|i\s+file\s+)?con\s+(?:un\s+altro|un\s+altra|sempre)|programma\s+predefinit\w*|apri\s+con",
     "Tasto destro sul file › «Apri con» › «Scegli un'altra app», selezionala e spunta «Usa sempre».", None),
    ("extensions", r"estension\w*|vedere\s+(?:il\s+)?tipo\s+(?:di\s+)?file|\.pdf\s+alla\s+fine",
     "In Esplora file: Visualizza › Mostra › «Estensioni nomi file» (su Windows 10: scheda Visualizza › spunta).", None),
    ("hidden_files", r"file\s+nascost\w*|cartelle\s+nascost\w*|mostra\w*\s+(?:i\s+)?nascost\w*",
     "In Esplora file: Visualizza › Mostra › «Elementi nascosti».", None),
]


# The PC actions of this area (they were mingo/tools/pcdo.py's RULES): the core's engine pcdo.match tries them in
# pcdo.ORDER, Assistant.do_pc_do runs act_<action>. (action, the regex on the request as pcdo._plain writes it).
ACTIONS = [
    ("open_folder", r"(?:\b(?:apri|aprimi|mostrami|fammi\s+vedere|vai\s+(?:nei|nella|in))\s+|^(?=(?:la\s+)?cartella\s))(?:(?:la\s+)?cartella\s+(?:dei\s+|delle\s+)?|i\s+|le\s+|la\s+|gli\s+)?"
                    r"(download|downloads|scaricati|documenti|desktop|scrivania|immagini|foto|musica|video)\b(?!\s+\w+\s+\w+)"),
]


def act_open_folder(core, folder: str) -> dict:
    # «apri i download»: found by pcdo.match, done here (Assistant.do_pc_do asks for act_<action>)
    path = user_folders().get(folder)
    if path and path.exists():
        if IS_MACOS:
            from mingo.desktop.macos_system import open_path
            open_path(path)
        else:
            os.startfile(str(path))
        return reply(f"Apro {folder}.", kind="ok") | {"silent": True}
    return reply(f"Non trovo la cartella {folder}.", kind="warn")
