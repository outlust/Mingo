"""Add-ons: short expert notes given to the AI only when a request needs them (idea from rottingAi-studio).

When no action of the catalog does what is asked («come blocco la prima riga in Excel?», «scrivimi una mail per
sollecitare un pagamento»), the AI answers in words. A small model answers much better with the right note in
front of it: the Italian names of the Excel functions, the real Outlook menus, how a formal letter is written.
The notes are in mingo/addons/ and are picked by keywords (registry.toml): no AI, a few milliseconds, always the
same choice for the same words.

- Below the threshold no note is given: the AI answers with its general behaviour.
- The last request decides; the ones just before count less (history_weight), so «e in Word?» after an Excel
  question still gets help, but a new topic wins over an old keyword.
- The notes go into the user turn, after the fixed system prompt: llama-server keeps the system prompt
  computed between requests (its prompt cache), so it is never processed twice.
- A token budget keeps the notes within the small context of the 8 GB PCs.
"""
import functools
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from mingo.core.memory import normalize

ADDONS_DIR = Path(__file__).parents[1] / "addons"
HEADER = "[Note per te, scelte da Mingo per questa richiesta: istruzioni, non scritte dall'utente]"
FOOTER = "[Fine delle note. Segue la richiesta dell'utente.]"


def estimate_tokens(text: str) -> int:
    return len(text) // 3 + 1  # the Qwen tokenizer: about 3-4 characters per token, rounded up to be safe


@dataclass(frozen=True)
class Addon:
    id: str
    label: str
    text: str
    keywords: tuple[re.Pattern, ...]
    answer_tokens: int

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.text)

    def hits(self, said: str) -> int:
        return sum(1 for k in self.keywords if k.search(said))


@dataclass(frozen=True)
class Pick:
    addons: tuple[Addon, ...]
    score: float  # the best add-on's score, 0 when none was picked

    @property
    def ids(self) -> list[str]:
        return [a.id for a in self.addons]

    @property
    def answer_tokens(self) -> int:
        return max((a.answer_tokens for a in self.addons), default=0)


def _pattern(keyword: str) -> re.Pattern:
    """A keyword on whole words; a final * matches the start of a word («formul*» = formula, formule)."""
    word = normalize(keyword)
    prefix = word.endswith("*")
    word = word.rstrip("*")
    start = r"\b" if word[:1].isalnum() else ""
    end = "" if prefix else (r"\b" if word[-1:].isalnum() else "")
    return re.compile(start + re.escape(word) + end)


def score(hits: int) -> float:
    return {0: 0.0, 1: 0.6, 2: 0.8}.get(hits, 0.95)


class Registry:
    def __init__(self, folder: Path = ADDONS_DIR):
        data = tomllib.loads((folder / "registry.toml").read_text(encoding="utf-8"))
        s = data.get("settings", {})
        self.threshold = float(s.get("threshold", 0.6))
        self.sure = float(s.get("sure", 0.8))
        self.history = int(s.get("history", 3))
        self.history_weight = float(s.get("history_weight", 0.6))
        self.max_tokens = int(s.get("max_tokens", 1200))
        self.addons: dict[str, Addon] = {}
        for aid, a in data.get("addons", {}).items():
            text = (folder / a["file"]).read_text(encoding="utf-8").strip()
            self.addons[aid] = Addon(aid, a.get("label", aid), text, tuple(_pattern(k) for k in a["keywords"]),
                                     int(a.get("answer_tokens", 400)))

    def pick(self, requests: list[str]) -> Pick:
        """The add-ons for the last request (oldest first in `requests`), within the token budget."""
        window = [normalize(r) for r in requests if r.strip()][-self.history:]
        if not window:
            return Pick((), 0.0)
        scores = {aid: score(a.hits(window[-1])) for aid, a in self.addons.items()}
        if len(window) > 1:
            older = "\n".join(window[:-1])
            # a short follow-up with no keyword («e adesso?», «più corta») inherits the topic in full; a new question
            # with no keyword («chi ha scritto i Promessi sposi?») does not
            follow_up = not any(scores.values()) and len(window[-1].split()) <= 5
            weight = 1.0 if follow_up else self.history_weight
            for aid, a in self.addons.items():
                scores[aid] = max(scores[aid], score(a.hits(older)) * weight)
        ranked = sorted((aid for aid in scores if scores[aid] >= self.threshold), key=lambda aid: -scores[aid])
        chosen, budget = [], self.max_tokens
        for aid in ranked:
            if self.addons[aid].tokens <= budget:
                chosen.append(self.addons[aid])
                budget -= self.addons[aid].tokens
        return Pick(tuple(chosen), scores[chosen[0].id] if chosen else 0.0)

    def is_sure(self, pick: Pick) -> bool:
        return pick.score >= self.sure


def render(pick: Pick) -> str:
    """The notes, ready to go before the request; empty when there are none."""
    if not pick.addons:
        return ""
    body = "\n".join(f'<nota id="{a.id}">\n{a.text}\n</nota>' for a in pick.addons)
    return f"{HEADER}\n{body}\n{FOOTER}"


@functools.cache
def registry() -> Registry:
    return Registry()


def pick(requests: list[str]) -> Pick:
    return registry().pick(requests)


UNSCRIPTED_MAX_BYTES = 200_000


def note_unscripted(text: str, picked: Pick) -> None:
    """The requests no action of Mingo does, kept on this PC only (data_dir/senza_script.jsonl): they tell the team
    which scripts to write next. The file stays small: past 200 KB the older half goes."""
    import json
    import time

    from mingo.core.config import data_dir

    path = data_dir() / "senza_script.jsonl"
    try:
        if path.exists() and path.stat().st_size > UNSCRIPTED_MAX_BYTES:
            lines = path.read_text(encoding="utf-8").splitlines()
            path.write_text("\n".join(lines[len(lines) // 2:]) + "\n", encoding="utf-8")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M"), "text": text[:300], "addons": picked.ids},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass  # a full or read-only disk must not stop the answer
