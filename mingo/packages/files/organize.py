"""Tidy a folder by topic: name first, then content, then (only if still unsure) the local AI.

Photos, videos and music go to the Windows media folders; documents to Documenti\\<Topic>,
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
from mingo.tools.files import CATEGORIES, IN_PROGRESS_EXT, is_cloud_only
from mingo.tools.finder import TOPICS  # moved to finder: re-exported for old importers
from mingo.tools.textract import extract_text
from . import user_style

log = logging.getLogger(__name__)

UNSURE = "Non so"
TEXT_LIKE = {".pdf", ".doc", ".docx", ".odt", ".txt", ".rtf", ".md", ".xls", ".xlsx", ".csv", ".ods",
             ".ppt", ".pptx", ".odp", ".eml"}
SCREENSHOT_WORDS = ("screenshot", "screen shot", "schermata", "cattura", "snip")
AI_SYSTEM = (
    "Classifica un file di un utente italiano in UNA categoria, guardando nome e inizio del contenuto. "
    "Categorie: " + ", ".join(TOPICS) + f". Se non sei sicuro rispondi «{UNSURE}». /no_think"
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


def topic_by_keywords(name: str, content: str = "") -> tuple[str | None, str]:
    """Returns (topic, how): the name counts three times as much as the content."""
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
    if score >= 2:
        return best, "contenuto"
    return None, ""


_NAME_DATE = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)")


def photo_year(path: Path, mtime: float) -> int:
    """Year the photo was taken: date in the name (IMG_20240812), then EXIF, then the file date."""
    m = _NAME_DATE.search(path.stem)
    if m:
        return int(m.group(1))
    if path.suffix.lower() in {".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".png"}:
        try:
            from PIL import Image

            with Image.open(path) as img:
                exif = img.getexif()
                taken = exif.get_ifd(0x8769).get(36867) or exif.get(306)  # DateTimeOriginal, DateTime
            if taken and str(taken)[:4].isdigit():
                return int(str(taken)[:4])
        except Exception:
            pass
    return time.localtime(mtime).tm_year


def _media_destination(path: Path, mtime: float) -> tuple[str, Path] | None:
    ext = path.suffix.lower()
    folders = user_folders()
    if ext in CATEGORIES["Immagini"]:
        if any(w in normalize(path.stem) for w in SCREENSHOT_WORDS):
            return "Screenshot", screenshots_dir()
        year = photo_year(path, mtime)
        return f"Foto {year}", folders["Immagini"] / str(year)
    if ext in CATEGORIES["Video"]:
        return "Video", folders["Video"]
    if ext in CATEGORIES["Musica"]:
        return "Musica", folders["Musica"]
    return None


def topic_destination(topic: str, memory: Memory | None) -> Path:
    if memory:
        places = memory.places()
        for key in (topic, topic.split()[0]):
            # exact name only: «foto della casa al mare» must not catch the topic «Casa»
            if normalize(key) in places:
                return places[normalize(key)]
    return user_folders()["Documenti"] / topic


def _ask_ai(llm, name: str, content: str) -> str | None:
    raw = llm.chat(AI_SYSTEM, f"Nome file: {name}\nInizio del contenuto: {content[:800] or '(vuoto)'}",
                   max_tokens=40, temperature=0, schema=AI_SCHEMA)
    topic = json.loads(raw).get("categoria")
    return topic if topic in TOPICS else None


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
                  profile: user_style.UserOrderProfile | None = None) -> dict:
    """group_in_place: keep files in `folder`, grouped in topic sub-folders (used for the Desktop)."""
    if profile is None:
        profile = user_style.learn_user_order()
    deadline = time.time() + time_budget
    recent = time.time() - min_age_seconds
    items, left = [], []
    ai_calls = 0
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
    except OSError:
        return {"items": [], "left": [], "installers": 0, "ai_calls": 0}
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
        if ext in CATEGORIES["Programmi di installazione"] | CATEGORIES["Immagini disco"]:
            installers += 1
            continue

        matched_user_dir = profile.match_folder(path.name, "", ext)
        if matched_user_dir and matched_user_dir != folder:
            items.append({"path": str(path), "name": path.name, "dest": str(matched_user_dir),
                          "label": matched_user_dir.name, "how": "stile utente", "new_name": None})
            continue

        topic, how = topic_by_keywords(path.stem)
        if not topic:
            media = _media_destination(path, st.st_mtime)
            if media:
                label, dest = media
                if group_in_place:
                    label = "Screenshot" if label == "Screenshot" else ("Foto" if label.startswith("Foto") else label)
                    dest = folder / label
                if Path(dest) == folder:
                    continue  # e.g. a video already in Video: nothing to do
                items.append({"path": str(path), "name": path.name, "dest": str(dest), "label": label, "how": "tipo"})
                continue
        smart_res = None
        if not topic and ext in TEXT_LIKE and not is_cloud_only(st) and time.time() < deadline:
            content = extract_text(path)
            topic, how = topic_by_keywords(path.stem, content)
            try:
                from mingo.tools.inspector import inspect_deep_document
                smart_res = inspect_deep_document(path, text=content if content else None)
            except Exception:  # a document the inspector cannot read: the file is sorted as before, never stopped
                log.warning("the inspector could not read %s", path.name, exc_info=True)
            if smart_res and not topic and smart_res.sottocartella in INSPECTOR_TOPICS:
                # only the kinds the inspector is sure of; anything else stays where it is, never a guessed «Lavoro»
                topic, how = INSPECTOR_TOPICS[smart_res.sottocartella], "ispezione_contenuto"
            if not topic and llm is not None and ai_calls < ai_budget and time.time() < deadline:
                ai_calls += 1
                try:
                    topic = _ask_ai(llm, path.name, content)
                    how = "IA"
                except Exception:
                    log.warning("AI could not classify %s", path.name, exc_info=True)
                    llm = None  # do not keep trying if the engine is down
        if topic:
            dest = folder / topic if group_in_place else topic_destination(topic, memory)
            if Path(dest) == folder:
                continue  # a remembered place can be this very folder: the file is already where it belongs
            # renamed only with a date read in the document: «Cedolino.pdf» alone says less than the name it had
            new_name = tidy_name(path, smart_res.nome_ordinato if smart_res and smart_res.data_doc else "", profile)
            items.append({"path": str(path), "name": path.name, "dest": str(dest), "label": topic, "how": how, "new_name": new_name})
        else:
            left.append(path.name)
    log.info("organize plan for %s: %d to move, %d left, %d AI calls", folder, len(items), len(left), ai_calls)
    return {"items": items, "left": left, "installers": installers, "ai_calls": ai_calls}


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
            "label": g["label"], "dest": friendly_path(Path(g["dest"])), "count": len(g["names"]),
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
