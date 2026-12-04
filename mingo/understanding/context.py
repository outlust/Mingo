"""The conversation so far: what the AI needs to understand short requests that lean on it.

«trasformalo in uno schema», «e quello di prima?», «mandalo anche sul telefono»: alone they say nothing; with the
last few exchanges and the files that came up, the AI knows what «-lo» and «quello» are. Nothing here is written to
disk or sent anywhere: it lives while the chat does. The chat's bin (and closing Mingo) forgets it, and so does a
long pause (IDLE_MINUTES): the requests of this morning are not what «-lo» means now.
"""
import re
import time
from collections import deque
from pathlib import Path

TURNS = 4  # exchanges the AI reads: enough for «-lo», short enough to stay fast on a laptop
FILES = 5  # files remembered, the most recent first
IDLE_MINUTES = 30

# A request that leans on what was said: «correggilo», «mandamela», «quello di prima», «anche l'altro», «poi»…
REFERS = re.compile(
    r"\b\w{3,}[aiei](?:me|ce|te|glie|se)?(?:lo|la|li|le)\b|"  # correggilo, leggimelo, mandala, aprili
    r"\b(?:lo|la|li|le|gli|ne)\s+\w+(?:i|a|e|o)\b(?=.*\?)|"  # «lo apri?», «la mandi?»
    r"\b(?:quello|quella|quelli|quelle|questo|questa|stesso|stessa|altro|altra|precedente|prima|appena|ultimo|ultima)\b|"
    r"\b(?:anche|pure|poi|ancora|invece)\b",
    re.I)


class Conversation:
    def __init__(self):
        self.clear()

    def clear(self) -> None:
        self.turns: deque[dict] = deque(maxlen=TURNS)
        self.files: list[str] = []  # paths, the most recent first
        self.updated = 0.0

    def _fresh(self) -> None:
        if self.updated and time.time() - self.updated > IDLE_MINUTES * 60:
            self.clear()

    def add(self, request: str, answer: dict, did: str = "") -> None:
        """One exchange: what was asked, the start of the answer, what Mingo did, and the files in the answer."""
        self._fresh()
        text = re.sub(r"\s+", " ", answer.get("text") or "").strip()
        self.turns.append({"you": request.strip()[:200], "mingo": text[:160], "did": did})
        self.note_files(answer)

    def note_files(self, answer: dict) -> None:
        """The files an answer is about: its «Apri il file» buttons and the files it lists."""
        found = []
        for block in answer.get("blocks") or []:
            if not isinstance(block, dict):
                continue
            for b in block.get("buttons") or []:
                if not isinstance(b, dict):
                    continue
                path = (b.get("args") or {}).get("path")
                if path and b.get("action") in ("open_file", "doc_run", "read_file", "correct_file", "convert_file"):
                    found.append(path)
            for item in block.get("items") or []:
                for b in (item.get("buttons") or []) if isinstance(item, dict) else []:
                    path = (b.get("args") or {}).get("path")
                    if path:
                        found.append(path)
        for path in reversed(list(dict.fromkeys(found))):  # the first of the answer ends up the most recent
            if path in self.files:
                self.files.remove(path)
            self.files.insert(0, path)
        del self.files[FILES:]
        if found:
            self.updated = time.time()
        if self.turns:
            self.updated = time.time()

    def latest_file(self) -> str | None:
        self._fresh()
        return next((f for f in self.files if Path(f).exists()), None)

    def file_list(self) -> list[str]:
        self._fresh()
        return [f for f in self.files if Path(f).exists()]

    def empty(self) -> bool:
        self._fresh()
        return not self.turns and not self.files

    def describe(self) -> str:
        """The conversation for the AI, in a few lines of Italian."""
        self._fresh()
        lines = []
        if self.turns:
            lines.append("Conversazione finora (dalla più vecchia):")
            for t in self.turns:
                lines.append(f"- Utente: {t['you']}")
                if t["mingo"]:
                    lines.append(f"  Mingo: {t['mingo']}")
        files = self.file_list()
        if files:
            lines.append("File di cui si è parlato (1 = il più recente):")
            for i, f in enumerate(files, 1):
                p = Path(f)
                lines.append(f"{i}. {p.name} (cartella {p.parent.name})")
        return "\n".join(lines)


def refers(text: str) -> bool:
    """Does the request lean on the conversation («correggilo», «quello di prima», «anche»)?"""
    return bool(REFERS.search(text))
