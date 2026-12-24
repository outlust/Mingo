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
    # «lo apri?», «me la mandi?»: at the start, where «la» is «it»; mid-sentence it is «the» (seen on the real PC:
    # «chi ha scritto la divina commedia?» went to the AI with the conversation, then to a Google search)
    r"^\W*(?:e\s+|ma\s+|allora\s+)?(?:me\s+|te\s+|ce\s+|se\s+)?(?:lo|la|li|le|gli|ne)\s+\w+(?:i|a|e|o)\b(?=.*\?)|"
    r"\b(?:quello|quella|quelli|quelle|questo|questa|stesso|stessa|altro|altra|precedente|prima|appena|ultimo|ultima)\b|"
    r"\b(?:anche|pure|poi|ancora|invece)\b|"
    r"(?<!\w)(?:lì|là|li dentro|lì dentro|là dentro)(?!\w)",  # «spostali lì», «mettile là dentro»
    re.I)


class Conversation:
    def __init__(self):
        self.clear()

    def clear(self) -> None:
        self.turns: deque[dict] = deque(maxlen=TURNS)
        self.files: list[str] = []  # paths, the most recent first
        self.updated = 0.0
        self.file_at = 0.0  # when the latest file was talked about

    def _fresh(self) -> None:
        if self.updated and time.time() - self.updated > IDLE_MINUTES * 60:
            self.clear()

    def add(self, request: str, answer: dict, did: str = "") -> None:
        """One exchange: what was asked, the start of the answer, what Mingo did, and the files in the answer."""
        self._fresh()
        text = re.sub(r"\s+", " ", answer.get("text") or "").strip()[:160]
        # what the answer showed in its list («scuola › 2 anno · 7 file»): where things went is often there, not in
        # the words above it
        shown = [str(i.get("title", ""))[:60] for b in answer.get("blocks") or [] if isinstance(b, dict)
                 and b.get("type") == "list" for i in b.get("items") or [] if isinstance(i, dict) and i.get("title")]
        if shown:
            text += " [" + "; ".join(shown[:5]) + ("; …" if len(shown) > 5 else "") + "]"
        self.turns.append({"you": request.strip()[:200], "mingo": text, "did": did})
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
            self.updated = self.file_at = time.time()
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


# What the rules understand the same with or without the conversation: their reading stands even when a word
# above matches («torna alla canzone di prima», «è sicuro questo sito www…», «il codice è 4512, ricordatelo»,
# «il cestino lascialo stare»: seen on the real PC, the AI with the conversation read them as «cosa ricordi di…»,
# a Google search, 6-25 s each). Not the requests about a thing of the conversation: files, texts, reminders
STANDS_ALONE = {"pc_do", "fix_pc", "howto", "dont_act", "check_url", "open_site", "remember_fact", "remember_place",
                "remember_link", "weather", "time", "date", "countdown", "calc", "convert", "set_city", "greeting",
                "thanks", "how_are_you", "help", "what_i_did", "undo_last", "space", "duplicates", "performance",
                "pc_security", "check_downloads", "live_stop", "live_summary", "doc_live_stop", "reminders_list",
                "privacy"}


def stands_alone(text: str, intent) -> bool:
    """The rules' reading of a request that `refers`, good without the conversation. Two words or less
    («spegnilo», «alzalo ancora») are all about what was said before."""
    return intent is not None and intent.name in STANDS_ALONE and len(text.split()) > 2


def refers(text: str) -> bool:
    """Does the request lean on the conversation («correggilo», «quello di prima», «anche»)?"""
    return bool(REFERS.search(text))


# A request that goes on from the one before without saying it again: «e domani?», «e a Milano?», «ed in francese?»,
# «ancora», «di più», «più forte», «un altro po'»
FOLLOWS = re.compile(r"^\W*(?:e|ed|ma|invece|allora|anche|pure)\s+\w|"
                     r"^\W*(?:di più|di meno|ancora|un altro|un'altra|un altro po'|un po' di più|un po' di meno)(?!\w)|"
                     r"^\W*(?:più|meno)\s+\w+\W*$", re.I)
# What was understood is put right: «no, intendevo il desktop», «volevo dire la cartella download», «no, la musica»
CORRECTS = re.compile(r"^\W*(?:no\b[\s,!.]*)?(?:intendevo|volevo dire|dicevo)\b|"
                      r"^\W*no[\s,!.]+(?:il|lo|la|i|gli|le|l'|un|una|in|nella|nel|sul|sulla|a|non quell\w*)\b", re.I)


def follows_on(text: str) -> bool:
    """Does the request go on from the one before, so that alone it says too little?"""
    return bool(FOLLOWS.search(text) or REFERS.search(text))


def corrects(text: str) -> bool:
    """Does the request put right what Mingo understood just before («no, intendevo il desktop»)?"""
    return bool(CORRECTS.search(text))


if __name__ == "__main__":
    assert follows_on("e domani?") and follows_on("ancora un po'") and follows_on("più forte") and follows_on("anche excel")
    assert not follows_on("che ore sono") and not follows_on("alza il volume") and not follows_on("elenca i file")
    assert corrects("no, intendevo il desktop") and corrects("volevo dire la cartella download")
    assert not corrects("no grazie") and not corrects("notizie di oggi")
