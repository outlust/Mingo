import hashlib
import json
import logging
import math
import re
import shutil
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

from mingo.core.config import LEGACY_LLM_FILES, LLM_MODELS, Settings, data_dir
from mingo.engines.engine import ManagedServer
from mingo.engines.machine import engine_threads, free_ram_gb

log = logging.getLogger(__name__)

SLOW_TOKENS_PER_SECOND = 4.0  # below this the big AI makes you wait too long for a correction
PIECE = 900  # letters of instructions read at once in the background: 4-5 s, the most a request waits for them


class LocalLLM(ManagedServer):
    """llama.cpp's llama-server, run only on 127.0.0.1."""

    binary_name = "llama-server"

    def __init__(self, settings: Settings):
        self.settings = settings
        super().__init__(settings.model)
        self.legacy_files = tuple(m["file"] for m in LLM_MODELS.values() if m["file"] != settings.model["file"]) \
            + LEGACY_LLM_FILES
        self.idle_shutdown = settings.plan().idle_seconds
        self.speeds: deque[float] = deque(maxlen=3)  # words per second of the last answers (tokens, really)
        self.on_slow = lambda: None  # the assistant moves to the small AI
        self.always = lambda: []  # the instructions that never change, the assistant gives them: kept once read
        self._turn = threading.RLock()  # the server does one request at a time: each with its own instructions ready
        self._has: tuple | None = None  # (the server's process, the instructions it has ready)

    def usable_model(self) -> Path | None:
        """With little free memory the small AI is used, even where the big one is chosen: the PC must not
        start swapping (that is what makes it feel stuck)."""
        chosen = super().usable_model()
        small = self.model_path.with_name(LLM_MODELS["small"]["file"])
        if (chosen == self.model_path and chosen != small and small.exists() and self.loaded_model != chosen
                and free_ram_gb() < self.model.get("ram_gb", 2.0) + 1.0):
            return small
        return chosen

    def status(self) -> dict:
        """…and whether the AI that answers is the big one: only it chooses what a request means (Assistant._choose).
        The small one, on the weak PCs, mostly says «none of these»: 8 more right of 350 for 0,7 s more on a fast PC,
        more on a weak one (2026-12-08)."""
        out = super().status()
        model = self.loaded_model if self.proc and self.proc.poll() is None else self.usable_model()
        out["chooses"] = model is not None and model.name == LLM_MODELS["large"]["file"]
        return out

    def _drop_legacy(self) -> None:
        if self.model_path.name == LLM_MODELS["large"]["file"]:
            for name in LEGACY_LLM_FILES:  # the small AI stays: it is used when memory is short
                self.model_path.with_name(name).unlink(missing_ok=True)
            return
        super()._drop_legacy()

    def too_slow(self) -> bool:
        """Measured on this PC: the last three answers of the big AI were all too slow."""
        return (self.loaded_model is not None and self.loaded_model.name == LLM_MODELS["large"]["file"]
                and len(self.speeds) == self.speeds.maxlen and max(self.speeds) < SLOW_TOKENS_PER_SECOND)

    def _threads(self) -> int:
        return self.settings.llm_threads or engine_threads()

    # ---- the instructions already read -------------------------------------------------------------------------
    # On a CPU most of the wait is the AI reading its instructions, again each time it starts after a rest: 5 s to choose
    # an action, 22 s for the list of all of them. What the server worked out stays on the disk (78 KB a token) and comes
    # back in 15 ms, with the same answers (2026-12-25)

    def _kept(self, system: str) -> Path:
        model = self.loaded_model or self.usable_model()
        name = hashlib.sha1(f"{model.name}\n{system}".encode()).hexdigest()[:16]
        return data_dir() / "models" / "istruzioni" / f"{name}.bin"

    def _slot(self, action: str, file: Path) -> None:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/slots/0?action={action}",
                                     data=json.dumps({"filename": file.name}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            resp.read()

    def _recall(self, system: str) -> None:
        """Right before a request: its instructions back from the disk, unless the server has them ready."""
        if self._has == (self.proc, system):
            return
        self._has = (self.proc, system)
        known = max((s for s in self.always() if system.startswith(s)), key=len, default=None)  # «…» + what this one adds
        file = known and self._kept(known)
        if file and file.exists():
            try:
                self._slot("restore", file)
            except OSError:  # another version of llama.cpp, a file cut short: read as usual, kept again later
                log.info("instructions kept on the disk not usable: read again")
                file.unlink(missing_ok=True)

    def keep_read(self) -> None:
        """In the background, once on each PC (and when they change): the instructions of `always` are read and kept.
        Never a word of the person with them: between the reading and the saving no other request gets in."""
        if all(self._kept(system).exists() for system in self.always()):
            return  # not worth starting the AI
        self.ensure_running()
        files = {self._kept(system): system for system in self.always()}
        for old in (data_dir() / "models" / "istruzioni").glob("*.bin"):
            if old not in files:
                old.unlink(missing_ok=True)
        if shutil.disk_usage(data_dir()).free < 3 * 1024**3:
            return
        for file, system in files.items():
            for end in [] if file.exists() else [*range(PIECE, len(system), PIECE), len(system)]:
                with self._turn:
                    self.next_token(system[:end], "ciao", "")
                    if end == len(system):
                        self._slot("save", file)

    def command(self, binary: Path) -> list[str]:
        kept = data_dir() / "models" / "istruzioni"
        kept.mkdir(parents=True, exist_ok=True)
        return [
            str(binary), "-m", str(self.loaded_model), "--host", "127.0.0.1", "--port", str(self.port),
            "-c", str(self.settings.context()), "-t", str(self._threads()), "--jinja",
            "-ctk", "q8_0", "-ctv", "q8_0", "-np", "1",
            # the requests already read are kept in RAM to answer the next ones sooner: 8 GB by default, it reached
            # 7 GB after a few hundred requests (2026-12-08). A few are enough: the instructions are always the same
            "--cache-ram", "256",
            "--slot-save-path", str(kept), "--no-warmup",  # the first request warms it up: half a second sooner
        ]

    def chat(self, system: str, user: str, max_tokens: int = 800, temperature: float = 0.2,
             schema: dict | None = None, start: str = "", stop: list[str] | None = None) -> str:
        """The AI's answer. `start`: how the answer begins (the AI goes on from there, only the rest is returned);
        `stop`: where it ends («"» after «{"arg": "»)."""
        self.ensure_running()
        if self.loaded_model and "qwen3" not in self.loaded_model.name.lower():
            system = system.replace(" /no_think", "").replace("/no_think", "")  # only Qwen3 knows this switch
        self.last_used = time.time()
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if schema:
            body["response_format"] = {"type": "json_object", "schema": schema}
        if start:
            body["messages"].append({"role": "assistant", "content": start})
        if stop:
            body["stop"] = stop
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
        )
        with self._turn:
            self._recall(system)
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read())
        self.last_used = time.time()
        timings = data.get("timings") or {}
        if timings.get("predicted_n", 0) >= 20 and timings.get("predicted_per_second"):
            self.speeds.append(float(timings["predicted_per_second"]))
            if self.too_slow():
                self.on_slow()
        text = data["choices"][0]["message"]["content"] or ""
        if start and text.startswith(start):  # the server gives the beginning back with the rest
            text = text[len(start):]
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()

    def next_token(self, system: str, user: str, start: str) -> dict[str, float]:
        """How likely each token is to come right after `start`, the beginning of the AI's answer: {token: 0..1}.
        One token is read, not a whole answer: «{"scelta": » → «2» costs only reading the request (Assistant._choose)."""
        self.ensure_running()
        if self.loaded_model and "qwen3" not in self.loaded_model.name.lower():
            system = system.replace(" /no_think", "").replace("/no_think", "")
        self.last_used = time.time()
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user},
                         {"role": "assistant", "content": start}],  # the server goes on from here
            "max_tokens": 1, "temperature": 0, "logprobs": True, "top_logprobs": 10,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
        )
        with self._turn:
            self._recall(system)
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read())
        self.last_used = time.time()
        first = ((data["choices"][0].get("logprobs") or {}).get("content") or [{}])[0]
        out: dict[str, float] = {}
        for t in first.get("top_logprobs", []):  # «2» and « 2» are the same answer
            key = t["token"].strip(' "')
            out[key] = out.get(key, 0.0) + math.exp(t["logprob"])
        return out


def unavailable_message(reason: str) -> str:
    return {
        "missing": "Per questa funzione mi serve il mio «cervello» (il modello IA, da 1 a 2,5 GB secondo il PC). Si scarica una volta sola e poi funziona senza internet.",
        "no_engine": "Manca il motore IA nell'installazione. Reinstalla Mingo dall'installer ufficiale.",
        "crashed": "Il motore IA si è fermato. Forse il PC ha poca memoria libera: chiudi qualche programma e riprova.",
        "timeout": "Il motore IA ci mette troppo ad avviarsi. Riprova tra poco.",
    }.get(reason, "Il motore IA non è disponibile in questo momento.")
