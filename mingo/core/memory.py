import re
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

from mingo.core.config import vault_dir, write_safely

PLACES_FILE = "Luoghi.md"
FACTS_FILE = "Memoria.md"
LINKS_FILE = "Link.md"
INDEX_FILE = "Mingo.md"
ORDER_FILE = "Ordine.md"

_PLACE_RE = re.compile(r"^- \*\*(?P<name>[^*]+)\*\*: `(?P<path>[^`]+)`")
_LINK_RE = re.compile(r"^- \[(?P<name>[^\]]+)\]\((?P<url>[^)]+)\)")
_ORDER_RE = re.compile(r"^- `(?P<path>[^`]+)`: «(?P<topic>[^»]*)»(?:, divisa per «(?P<by>[^»]*)»)?(?:, adesso «(?P<now>[^»]*)»)?"
                       r"(?: \(dentro: (?P<inside>.*)\))?\s*$")
ORDER_LINK = "- [[Ordine]]: come tieni in ordine le tue cartelle, capito da Mingo"


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip()


class Memory:
    """Plain Markdown vault (Obsidian-compatible): the user can read and edit everything Mingo knows."""

    def __init__(self, root: Path | None = None):
        self.root = root or vault_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._ensure(INDEX_FILE, (
            "# Mingo\n\n"
            "Questa è la memoria di Mingo. Puoi aprirla con Obsidian o con il Blocco note.\n\n"
            "- [[Luoghi]]: dove tieni le tue cose\n"
            "- [[Memoria]]: cose da ricordare\n"
            "- [[Link]]: siti utili\n"
            f"{ORDER_LINK}\n"
            "- Cartella `Note`: appunti e testi corretti\n"
        ))
        if "[[Ordine]]" not in (self.root / INDEX_FILE).read_text(encoding="utf-8"):  # a memory made before Ordine.md
            self._append(INDEX_FILE, ORDER_LINK)
        self._ensure(PLACES_FILE, "# Luoghi\n\nDove tieni le tue cose. Torna a [[Mingo]].\n\n")
        self._ensure(FACTS_FILE, "# Memoria\n\nCose da ricordare. Torna a [[Mingo]].\n\n")
        self._ensure(LINKS_FILE, "# Link\n\nSiti utili. Torna a [[Mingo]].\n\n")
        self._ensure(ORDER_FILE, "# Ordine\n\nCome tieni in ordine le tue cartelle: Mingo lo capisce la prima volta che le "
                                 "guarda e lo usa le volte dopo. Se ha capito male, correggi la riga o cancellala. "
                                 "Torna a [[Mingo]].\n\n")
        (self.root / "Note").mkdir(exist_ok=True)

    def _ensure(self, name: str, content: str) -> None:
        path = self.root / name
        if not path.exists():
            path.write_text(content, encoding="utf-8")

    def _append(self, name: str, line: str) -> None:
        with self._lock:
            path = self.root / name
            start = "" if path.read_text(encoding="utf-8").endswith("\n") else "\n"
            with path.open("a", encoding="utf-8") as f:  # appending never empties the file
                f.write(start + line + "\n")

    def places(self) -> dict[str, Path]:
        result = {}
        for line in (self.root / PLACES_FILE).read_text(encoding="utf-8").splitlines():
            m = _PLACE_RE.match(line)
            if m:
                result[normalize(m["name"])] = Path(m["path"])
        return result

    def remember_place(self, name: str, path: Path) -> None:
        name = name.strip()
        key = normalize(name)
        with self._lock:
            file = self.root / PLACES_FILE
            lines = file.read_text(encoding="utf-8").splitlines()
            lines = [l for l in lines if not ((m := _PLACE_RE.match(l)) and normalize(m["name"]) == key)]
            lines.append(f"- **{name}**: `{path}`")
            write_safely(file, "\n".join(lines) + "\n")

    def folder_orders(self) -> dict[str, tuple[str, str, str, tuple]]:
        """How each folder is kept (files package, recon.py): path → (topic, divided by, the one of now, folders inside)."""
        out = {}
        try:
            lines = (self.root / ORDER_FILE).read_text(encoding="utf-8").splitlines()
        except OSError:
            return out
        for line in lines:
            m = _ORDER_RE.match(line)
            if m:
                inside = tuple(sorted(n.strip() for n in (m["inside"] or "").split(" | ") if n.strip()))
                out[m["path"]] = (m["topic"], m["by"] or "", m["now"] or "", inside)
        return out

    def remember_folder_order(self, path: Path, topic: str, by: str = "", now: str = "", inside: tuple = ()) -> None:
        line = (f"- `{path}`: «{topic}»" + (f", divisa per «{by}»" if by else "") + (f", adesso «{now}»" if now else "")
                + (f" (dentro: {' | '.join(inside)})" if inside else ""))
        with self._lock:
            file = self.root / ORDER_FILE
            lines = [l for l in file.read_text(encoding="utf-8").splitlines()
                     if not ((m := _ORDER_RE.match(l)) and m["path"] == str(path))]
            write_safely(file, "\n".join(lines + [line]) + "\n")

    def find_place(self, query: str) -> tuple[str, Path] | None:
        q = normalize(query)
        places = self.places()
        if q in places:
            return q, places[q]
        for name, path in places.items():
            if name in q or q in name or name.rstrip("eio") == q.rstrip("eio"):
                return name, path
        return None

    def remember_fact(self, fact: str) -> None:
        stamp = datetime.now().strftime("%Y-%m-%d")
        self._append(FACTS_FILE, f"- {fact.strip()} _({stamp})_")

    def remember_link(self, name: str, url: str) -> None:
        self._append(LINKS_FILE, f"- [{name.strip()}]({url.strip()})")

    def links(self) -> dict[str, str]:
        result = {}
        for line in (self.root / LINKS_FILE).read_text(encoding="utf-8").splitlines():
            m = _LINK_RE.match(line)
            if m:
                result[normalize(m["name"])] = m["url"]
        return result

    def recall(self, query: str, limit: int = 8) -> list[tuple[str, str]]:
        words = [w for w in normalize(query).split() if len(w) > 2]
        if not words:
            return []
        hits = []
        for md in sorted(self.root.rglob("*.md")):
            try:
                lines = md.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                n = normalize(line)
                if line.startswith("#") or not n:
                    continue
                if all(w in n for w in words):
                    hits.append((md.stem, line.lstrip("- ").strip()))
        return hits[:limit]

    def facts(self, limit: int = 200) -> list[tuple[str, str]]:
        """What you asked Mingo to remember (facts, places, links), the newest last: small enough for the AI."""
        out = []
        for name in (FACTS_FILE, PLACES_FILE, LINKS_FILE):
            try:
                lines = (self.root / name).read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            out += [(Path(name).stem, line.lstrip("- ").strip()) for line in lines
                    if line.strip().startswith("-") and len(line.strip()) > 2]
        return out[-limit:]

    def recall_loose(self, query: str, limit: int = 8) -> list[tuple[str, str]]:
        """When no line has all the words: the remembered lines with the most of them, also in another form
        ("dentisti" finds "dentista")."""
        stems = {w[:5] for w in normalize(query).split() if len(w) > 3}
        if not stems:
            return []
        scored = []
        for src, line in self.facts():
            have = {w[:5] for w in normalize(line).split()}
            score = len(stems & have)
            if score:
                scored.append((score, src, line))
        scored.sort(key=lambda t: -t[0])
        return [(src, line) for _, src, line in scored[:limit]]

    def save_note(self, title: str, body: str) -> Path:
        safe = re.sub(r'[<>:"/\\|?*\n\r\t]', " ", title).strip()[:60] or "Nota"
        stamp = datetime.now().strftime("%Y-%m-%d %H%M")
        path = self.root / "Note" / f"{stamp} {safe}.md"
        path.write_text(f"# {safe}\n\n{body.strip()}\n\nCreata da [[Mingo]].\n", encoding="utf-8")
        return path
