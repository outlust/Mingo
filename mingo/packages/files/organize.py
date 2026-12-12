"""Tidy a folder by topic: name first, then content, then (only if still unsure) the local AI.

A file goes in the person's own folder for it when there is one (user_place: «scuola › 1 anno › biologia»);
otherwise photos, videos and music go to the Windows media folders, documents to Documenti\\<Topic>,
or to the folder the user taught Mingo ("ricorda che le bollette sono in ...").
Files Mingo is not sure about are left where they are.
"""
import json
import logging
import os
import re
import time
from collections import Counter
from pathlib import Path

from mingo.core.config import screenshots_dir, user_folders
from mingo.core.memory import Memory, normalize
from mingo.tools.files import CATEGORIES, IN_PROGRESS_EXT, in_use, is_cloud_only
from mingo.tools.finder import TOPICS  # moved to finder: re-exported for old importers
from mingo.tools.textract import extract_text
from . import recon as recon_mod, user_style

log = logging.getLogger(__name__)

UNSURE = "Non so"
TEXT_LIKE = {".pdf", ".doc", ".docx", ".odt", ".txt", ".rtf", ".md", ".xls", ".xlsx", ".csv", ".ods",
             ".ppt", ".pptx", ".odp", ".eml"}
SCREENSHOT_WORDS = ("screenshot", "screen shot", "schermata", "cattura", "snip")
# Notes and lists are not documents of a topic: with «se non sei sicuro» alone the AI put «idee regalo mamma.txt»
# and «lista spesa.txt» in a topic folder (2026-12-09, docs/piani/ordine-cartelle.md)
AI_SYSTEM = (
    "Metti in ordine i file di una persona italiana. Ti do il nome di un file e l'inizio del suo contenuto: dimmi in "
    "quale categoria va. Categorie: " + ", ".join(TOPICS) + ". Scegli una categoria solo se il file è proprio un "
    "documento di quel tipo: una bolletta, un estratto conto, una busta paga, un referto, un biglietto, un compito o "
    "degli appunti per la scuola. Note personali, liste (della spesa, di regali, di cose da fare), idee, promemoria e "
    f"file di cui non capisci cosa siano: rispondi «{UNSURE}», restano dove sono. /no_think"
)
AI_SCHEMA = {
    "type": "object",
    "properties": {"categoria": {"type": "string", "enum": list(TOPICS) + [UNSURE]}},
    "required": ["categoria"],
}
_PATTERNS = {
    topic: [re.compile(r"(?<![a-z0-9])" + re.escape(k).replace(r"\ ", r"[\s_\-.]*") + r"(?![a-z0-9])") for k in words]
    for topic, words in TOPICS.items()
}


def _words(text: str) -> str:
    return re.sub(r"[_\-.()\[\]]+", " ", normalize(text).replace("'", " "))


def topic_by_keywords(name: str, content: str = "", sure: int = 2) -> tuple[str | None, str]:
    """Returns (topic, how): the name counts three times as much as the content. sure: how many words of a topic the
    content alone needs (3 when the AI can read the file instead: two words fooled it, «appunti» and «lezione» in a
    list of test sentences)."""
    n, c = _words(name), _words(content)
    scores: Counter = Counter()
    for topic, patterns in _PATTERNS.items():
        for p in patterns:
            if p.search(n):
                scores[topic] += 3
            if c and p.search(c):
                scores[topic] += 1
    if not scores:
        return None, ""
    (best, score), *rest = scores.most_common()
    if rest and rest[0][1] == score:
        return None, ""
    if score >= 3:
        return best, "nome" if any(p.search(n) for p in _PATTERNS[best]) else "contenuto"
    if score >= sure:
        return best, "contenuto"
    return None, ""


def _media_destination(path: Path) -> tuple[str, Path] | None:
    ext = path.suffix.lower()
    folders = user_folders()
    if ext in CATEGORIES["Immagini"]:
        if any(w in normalize(path.stem) for w in SCREENSHOT_WORDS):
            return "Screenshot", screenshots_dir()
        # a photo no name or folder of the person placed: in Immagini › Foto, also from the desktop (asked, 2026-12-09)
        return "Foto", folders["Immagini"] / "Foto"
    if ext in CATEGORIES["Video"]:
        return "Video", folders["Video"]
    if ext in CATEGORIES["Musica"]:
        return "Musica", folders["Musica"]
    return None


def _remembered(topic: str, memory: Memory | None) -> Path | None:
    """The place the person taught Mingo for this topic («ricorda che le bollette sono in …»)."""
    if memory:
        places = memory.places()
        for key in (topic, topic.split()[0]):
            # exact name only: «foto della casa al mare» must not catch the topic «Casa»
            if normalize(key) in places:
                return places[normalize(key)]
    return None


def topic_destination(topic: str, memory: Memory | None) -> Path:
    return _remembered(topic, memory) or user_folders()["Documenti"] / topic


def folder_topic(name: str, loose: bool = False) -> str | None:
    """The topic a folder of the person is for, when its name says it: «Scuola» is «Scuola e corsi», «Auto» is «Auto e
    trasporti». loose: one of the topic's words is enough («Medico» is «Salute», «Università» is «Scuola e corsi»; but
    «Condominio» is «Casa» too): only when no folder has the topic's own name, or to tell apart two folders whose names
    both fit the file."""
    w = user_style.words(name)
    topic = next((t for t in TOPICS if w & user_style.words(t)), None)
    return topic or (topic_by_keywords(name)[0] if loose else None)


def _pick(options: list, words: set[str], topic: str | None = None, by_topic: bool = False, recon=None, text=None):
    """The one folder among `options` that this file is for, from what costs nothing to read: None in doubt.
    Its name first («Ricette» for «ricetta tiramisù»; the topic only tells two names apart: «ricetta medica» goes in
    «Medico»). In doubt, what is inside, only that layer: «Casa» holds «Bollette», «Lavoretti» holds «ripetizioni
    marzo» and «ripetizioni aprile». by_topic: then the topic in the folder's name («scuola» for the notes), in the
    names of the folders inside («Personale» holds «Banca»), at last what the AI understood of each folder («UNI» is for
    school, «Bills» for bills: recon.py). Two folders for the topic («Scuola Rodari», «Corsi aggiornamento» both for
    «Scuola e corsi»): text() (the file's words) tells them apart, by what is in them."""
    def one(scores: list[int], least: int):
        ranked = sorted(((s, i) for i, s in enumerate(scores) if s >= least), reverse=True)
        return options[ranked[0][1]] if ranked and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]) else None

    pick = one([5 * len(o.name_tokens & words) + (3 if topic and o.name_tokens & words and folder_topic(o.name, loose=True) == topic
                                                    else 0) for o in options], 5)
    pick = pick or one([3 * len(o.inside & words) + sum(2 if o.file_tokens[w] >= 2 else 1 for w in words if o.file_tokens[w])
                        for o in options], 2)
    if pick is None and by_topic and topic:
        def only(same):
            if len(same) > 1 and text is not None:
                more = words | text()
                score = [len(more & (o.name_tokens | o.inside | set(o.file_tokens))) for o in same]
                same = [o for o, n in zip(same, score) if n == max(score)] if max(score) else same
            return same[0] if len(same) == 1 else None

        for loose in (False, True):  # «Scuola» first; only without it «Università», «Medico»
            same = [o for o in options if folder_topic(o.name, loose) == topic]
            if same:
                return only(same)
        same = [o for o in options if any(folder_topic(n) == topic for n in o.subfolders)]
        if same:
            return only(same)
        if recon is not None:
            orders = recon.orders(options)
            return only([o for o in options if (k := orders.get(str(o.path))) and k.topic == topic])
    return pick


# Without the AI, a series of school years still leads to its last one: «1 anno», «Primo_anno», «secondo semestre»,
# «Quinta» (with the AI, recon.py understands this and the rest by itself). Not «2023»: an old bill would go in the last
ORDINALS = {o + end: n for n, o in enumerate(("prim", "second", "terz", "quart", "quint", "sest", "settim", "ottav", "non",
                                             "decim"), 1) for end in "oa"}
PERIODS = {"anno", "classe", "semestre", "quadrimestre", "trimestre"}


def _period(name: str) -> tuple[str, int] | None:
    """The kind of period and its place in the series («2 anno» → ("anno", 2), «Quinta» → ("", 5)); None if not one."""
    words = re.findall(r"[a-z]+|\d+", normalize(name))
    places = [int(w) if w.isdigit() else ORDINALS[w] for w in words if w.isdigit() or w in ORDINALS]
    rest = [w for w in words if not w.isdigit() and w not in ORDINALS]
    if len(places) == 1 and set(rest) <= PERIODS and (rest or words[0] in ORDINALS):
        return " ".join(rest), places[0]
    return None


def _latest(options: list):
    """The last of a series of school years, the only one too: with «1 anno» only the person is in the first year, with
    «1 anno» and «2 anno» in the second (the person's own words, 2026-12-09). None for other folders: «Lavoro» holding
    only «Archivio» is not where new work goes."""
    periods = [_period(o.name) for o in options]
    if None in periods or len({kind for kind, _ in periods}) != 1:
        return None
    return max(zip(periods, options), key=lambda p: p[0][1])[1]


def _now(current, options: list, recon) -> object | None:
    """Folders that are periods («1 anno», «2 anno»; «2025», «2026»): new things go in the one of now, whatever else
    their names say: with «2 anno» there, «appunti biologia» goes in the second year, not in «1 anno › biologia».
    Which one is now, and whether they are periods at all («2024 Sicilia», «2025 Portogallo» are trips), the AI
    understands (recon.py); without it, a series of school years and its last."""
    if not all(re.search(r"\d", o.name) or _period(o.name) for o in options):
        return None
    order = recon.orders([current]).get(str(current.path)) if recon is not None else None
    if order is not None:
        return next((o for o in options if o.name == order.now), None)
    return _latest(options) if not current.file_count else None


def _names(text: str) -> set[str]:
    """The words written with a capital, but the first: in «rilievo Villa Rossi» the names are «villa», «rossi»."""
    return user_style.words(" ".join(w for w in re.findall(r"[^\W\d_]+", text)[1:] if w[:1].isupper()))


def _below_by_name(profile: "user_style.UserOrderProfile", file: Path, words: set[str], recon):
    """A folder further down named for this file, where a person who knows their folders would go straight away:
    «offerta Bianchi» in «Lavoro › Clienti › Bianchi Spa», «planimetria Casa Neri» in «Progetti › 2026 › Casa Neri» and
    not in «Casa», «Fisica1_cinematica» in «UNI › Primo_anno › Fisica_1». Only when it shares more words with the file
    than any main folder, and only one place does (or one inside the other). Not:
    - by the words of a period («orario secondo anno» is not for «Primo_anno»), nor into a past one: with «2 anno»
      there, «appunti biologia» goes in the second year, not in «1 anno › biologia» (_now);
    - when the file and the folder each have a name the other lacks: «rilievo Villa Rossi» is not for «Villa Bianchi»."""
    words = words - {user_style.stem(w) for w in PERIODS | set(ORDINALS)}
    top = max((len(o.name_tokens & words) for o in profile.folders), default=0)
    said = set(user_style._tokenize(file.stem))

    def score(sig) -> int:
        # a short word only as written: «gita» is «gite», but «Luca» is not the folder «Luce»
        same = said & set(user_style._tokenize(sig.name))
        return sum(len(w) > 3 or any(user_style.stem(t) == w for t in same) for w in sig.name_tokens & words)

    best, found = top, []
    for chain in profile.below():
        points = score(chain[-1])
        if points > best:
            best, found = points, [chain]
        elif points == best and found:
            found.append(chain)
    if not found:
        return None
    deepest = max(found, key=len)
    if any(c != deepest[:len(c)] for c in found):
        return None  # two places named for it: the normal way down decides
    if _names(file.stem) - {w for s in deepest for w in s.name_tokens} and _names(deepest[-1].name) - words:
        return None
    for parent, child in zip(deepest, deepest[1:]):
        now = _now(parent, profile.children(parent), recon)
        if now is not None and now.path != child.path:
            return None
    return deepest[-1]


def user_place(profile: "user_style.UserOrderProfile", file: Path, topic: str | None, read, guess: bool,
               recon: "recon_mod.Recon | None" = None) -> Path | None:
    """Where the person would put this file among their own folders, looking as a person looks: the names of the main
    folders; in doubt what is inside them, only that layer; then down the chosen one the same way, as deep as it fits.
    guess: the topic may choose the main folder too (False: names only, before the file is read).
    read(): the file's text, read only if the names below do not decide. None: no folder of theirs is sure.
    When nothing below fits by name, text or topic, how the person divides the folder decides (recon.py, the AI, once
    per folder): the school year of now, the subject, the client; the path may then be a folder to make beside the
    others («storia» beside «biologia»). The AI does not choose among all the folders at once: asked that, it took the
    first of the list and almost never said «none», 14 wrong of 44 and up to 47 s (2026-12-09,
    docs/piani/ordine-cartelle.md)."""
    words = user_style.words(file.stem)
    options, current = profile.folders, None
    for _ in range(4):
        if not options:
            break
        if current is None:
            pick = _below_by_name(profile, file, words, recon) or _pick(
                options, words, topic, by_topic=guess, recon=recon, text=lambda: user_style.words(read()))
        else:
            pick = _now(current, options, recon) or _pick(options, words) or _pick(options, words | user_style.words(read()))
            if pick is None and topic:  # «Personale › Banca» for a bank statement
                same = [o for o in options if folder_topic(o.name) == topic]
                pick = same[0] if len(same) == 1 else None
            if pick is None and recon is not None:
                where = recon.where(current, options, file, read)
                if where is not None:
                    pick = next((o for o in options if o.path == where), None)
                    if pick is None:
                        return where  # the folder itself (the file is of none inside), or one to make beside them
        if pick is None:
            break
        current = pick
        options = profile.children(pick)
    return current.path if current else None


def _ask_ai(llm, name: str, content: str) -> str | None:
    raw = llm.chat(AI_SYSTEM, f"Nome file: {name}\nInizio del contenuto: {content[:800] or '(vuoto)'}",
                   max_tokens=40, temperature=0, schema=AI_SCHEMA)
    topic = json.loads(raw).get("categoria")
    return topic if topic in TOPICS else None


# What the AI said of each file while the file does not change: a plan made again («Cambia come ordino», the same
# request twice) asks it nothing. On a desktop the AI took 8 s a file, everything else 0,2 s (2026-12-09)
_AI_SAID: dict[tuple, str | None] = {}
# Plain text is nearly always a note written by hand (bills, contracts, reports come as PDF or Word): it goes in a
# folder when its words say what it is, never on the AI's word. The AI filed every such note it saw, sure at 96-100%:
# «lista spesa.txt» in «Acquisti», «password wifi.txt» in «Casa» (2026-12-09, docs/piani/ordine-cartelle.md)
NOTE_EXT = (".txt", ".md")


# What the inspector recognises from the content (mingo/tools/ispettore_core.py) → Mingo's topic folders
INSPECTOR_TOPICS = {"Bollette": "Bollette", "Fatture": "Lavoro", "Cedolini": "Lavoro", "Banca": "Banca e pagamenti"}


def tidy_name(path: Path, proposed: str, profile: "user_style.UserOrderProfile") -> str | None:
    """The tidy name the inspector proposes («Fattura Enel 2024-03-15.pdf»), in the person's style, keeping the
    file's own extension: a name must never change what kind of file it is. None when there is nothing better."""
    if not proposed:
        return None
    from mingo.tools.inspector import sanitize_filename

    name = profile.format_name(sanitize_filename(Path(proposed).stem) + path.suffix)
    return name if name and Path(name).stem.strip(" ._-") and name != path.name else None


def plan_by_topic(folder: Path, memory: Memory | None = None, llm=None, min_age_seconds: float = 120,
                  ai_budget: int = 25, time_budget: float = 90.0, group_in_place: bool = False,
                  profile: user_style.UserOrderProfile | None = None, my_folders: bool = True) -> dict:
    """group_in_place: keep files in `folder`, grouped in topic sub-folders (used for the Desktop).
    my_folders: a file goes in the person's own folder for it when there is one (asked the first time, files package)."""
    if profile is None:
        profile = user_style.learn_user_order()
    deadline = time.time() + time_budget
    recon = recon_mod.Recon(llm, memory)
    recon.can_ask = lambda: ai_calls + recon.calls < ai_budget and time.time() < deadline
    recent = time.time() - min_age_seconds
    items, left, busy = [], [], []
    ai_calls = 0
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
    except OSError:
        return {"items": [], "left": [], "busy": [], "installers": 0, "ai_calls": 0}
    installers = 0
    for entry in entries:
        if not entry.is_file(follow_symlinks=False) or entry.name.startswith((".", "~$")):
            continue
        path = Path(entry.path)
        ext = path.suffix.lower()
        if ext in IN_PROGRESS_EXT or ext in {".ini", ".lnk", ".url", ".tmp"}:
            continue
        try:
            st = entry.stat()
        except OSError:
            continue
        if st.st_mtime > recent:
            continue
        if st.st_mtime > time.time() - 600 and not is_cloud_only(st) and in_use(path):
            busy.append(path.name)  # still open (Word): moved now, it would be saved again in the old place
            continue
        if ext in CATEGORIES["Programmi di installazione"] | CATEGORIES["Immagini disco"]:
            installers += 1
            continue

        if ext in TEXT_LIKE:  # the same document in another format goes with it: «tema storia.pdf» after «.docx»
            twin = next((i for i in items if Path(i["name"]).stem.lower() == path.stem.lower()
                         and Path(i["name"]).suffix.lower() in TEXT_LIKE), None)
            if twin:
                items.append({**twin, "path": str(path), "name": path.name, "new_name": None})
                continue
            if any(Path(n).stem.lower() == path.stem.lower() and Path(n).suffix.lower() in TEXT_LIKE for n in left):
                left.append(path.name)
                continue
        text = None

        def read(path=path, ext=ext, st=st) -> str:
            nonlocal text
            if text is None:
                text = extract_text(path) if ext in TEXT_LIKE and not is_cloud_only(st) and time.time() < deadline else ""
            return text

        topic, how = topic_by_keywords(path.stem)
        # the person's own folders, by their names and what is in them: before the AI reads the file. What they
        # taught («ricorda che le bollette sono in …») comes first
        found = None
        if my_folders and not (topic and _remembered(topic, memory)):
            found = user_place(profile, path, topic, read, guess=False, recon=recon)
        if found:
            if found != folder:
                items.append({"path": str(path), "name": path.name, "dest": str(found), "label": found.name,
                              "how": "stile utente", "new_name": None, "mine": True})
            continue
        if not topic:
            media = _media_destination(path)
            if media:
                label, dest = media
                if group_in_place and label != "Foto":
                    dest = folder / label
                if Path(dest) == folder:
                    continue  # e.g. a video already in Video: nothing to do
                items.append({"path": str(path), "name": path.name, "dest": str(dest), "label": label, "how": "tipo"})
                continue
        smart_res = None
        if not topic and ext in TEXT_LIKE and not is_cloud_only(st) and time.time() < deadline:
            content = read()
            topic, how = topic_by_keywords(path.stem, content, sure=2 if llm is None else 3)
            try:
                from mingo.tools.inspector import inspect_deep_document
                smart_res = inspect_deep_document(path, text=content if content else None)
            except Exception:  # a document the inspector cannot read: the file is sorted as before, never stopped
                log.warning("the inspector could not read %s", path.name, exc_info=True)
            if smart_res and not topic and smart_res.sottocartella in INSPECTOR_TOPICS:
                # only the kinds the inspector is sure of; anything else stays where it is, never a guessed «Lavoro»
                topic, how = INSPECTOR_TOPICS[smart_res.sottocartella], "ispezione_contenuto"
            said = (str(path), st.st_size, st.st_mtime)
            if topic or ext in NOTE_EXT:
                pass
            elif said in _AI_SAID:
                topic, how = _AI_SAID[said], "IA"
            elif llm is not None and recon.can_ask():
                ai_calls += 1
                try:
                    topic = _ask_ai(llm, path.name, content)
                    how = "IA"
                    if len(_AI_SAID) > 5000:
                        _AI_SAID.clear()
                    _AI_SAID[said] = topic
                except Exception:
                    log.warning("AI could not classify %s", path.name, exc_info=True)
                    llm = None  # do not keep trying if the engine is down
        if topic:
            label = topic
            found = None if not my_folders or _remembered(topic, memory) else user_place(
                profile, path, topic, read, guess=True, recon=recon)
            if found:
                dest, label, how = found, found.name, "IA" if how == "IA" else "stile utente"
            else:
                dest = folder / topic if group_in_place else topic_destination(topic, memory)
            if Path(dest) == folder:
                continue  # a remembered place can be this very folder: the file is already where it belongs
            # renamed only with a date read in the document: «Cedolino.pdf» alone says less than the name it had
            new_name = tidy_name(path, smart_res.nome_ordinato if smart_res and smart_res.data_doc else "", profile)
            items.append({"path": str(path), "name": path.name, "dest": str(dest), "label": label, "how": how, "new_name": new_name,
                          "mine": bool(found)})
        else:
            left.append(path.name)
    log.info("organize plan for %s: %d to move, %d left, %d AI calls", folder, len(items), len(left), ai_calls + recon.calls)
    return {"items": items, "left": left, "busy": busy, "installers": installers, "ai_calls": ai_calls + recon.calls}


def summarize(plan: dict) -> list[dict]:
    """Groups for the preview: one row per destination."""
    groups: dict[str, dict] = {}
    for item in plan["items"]:
        g = groups.setdefault(item["dest"], {"label": item["label"], "dest": item["dest"], "names": [], "how": Counter()})
        display_name = f"{item['name']} → {item['new_name']}" if item.get("new_name") else item["name"]
        g["names"].append(display_name)
        g["how"][item["how"]] += 1
    rows = []
    for g in sorted(groups.values(), key=lambda g: (-len(g["names"]), g["label"])):
        rows.append({
            "label": g["label"], "dest": friendly_path(Path(g["dest"])), "path": g["dest"], "count": len(g["names"]),
            "examples": g["names"][:3], "ai": g["how"].get("IA", 0),
        })
    return rows


def friendly_path(path: Path) -> str:
    """'Documenti › Bollette' instead of 'C:\\Users\\mario\\OneDrive\\Documents\\Bollette'."""
    for label, root in user_folders().items():
        try:
            rest = path.relative_to(root)
        except ValueError:
            continue
        return " › ".join([label, *rest.parts])
    return str(path)
