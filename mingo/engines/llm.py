import json
import re
import time
import urllib.request
from collections import deque
from pathlib import Path

from mingo.core.config import LEGACY_LLM_FILES, LLM_MODELS, Settings
from mingo.engines.engine import ManagedServer
from mingo.engines.machine import engine_threads, free_ram_gb

SLOW_TOKENS_PER_SECOND = 4.0  # below this the big AI makes you wait too long for a correction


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

    def usable_model(self) -> Path | None:
        """With little free memory the small AI is used, even where the big one is chosen: the PC must not
        start swapping (that is what makes it feel stuck)."""
        chosen = super().usable_model()
        small = self.model_path.with_name(LLM_MODELS["small"]["file"])
        if (chosen == self.model_path and chosen != small and small.exists() and self.loaded_model != chosen
                and free_ram_gb() < self.model.get("ram_gb", 2.0) + 1.0):
            return small
        return chosen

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

    def command(self, binary: Path) -> list[str]:
        return [
            str(binary), "-m", str(self.loaded_model), "--host", "127.0.0.1", "--port", str(self.port),
            "-c", str(self.settings.context()), "-t", str(self._threads()), "--jinja",
            "-ctk", "q8_0", "-ctv", "q8_0", "-np", "1",
        ]

    def chat(self, system: str, user: str, max_tokens: int = 800, temperature: float = 0.2,
             schema: dict | None = None) -> str:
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
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read())
        self.last_used = time.time()
        timings = data.get("timings") or {}
        if timings.get("predicted_n", 0) >= 20 and timings.get("predicted_per_second"):
            self.speeds.append(float(timings["predicted_per_second"]))
            if self.too_slow():
                self.on_slow()
        text = data["choices"][0]["message"]["content"] or ""
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def unavailable_message(reason: str) -> str:
    return {
        "missing": "Per questa funzione mi serve il mio «cervello» (il modello IA, da 1 a 2,5 GB secondo il PC). Si scarica una volta sola e poi funziona senza internet.",
        "no_engine": "Manca il motore IA nell'installazione. Reinstalla Mingo dall'installer ufficiale.",
        "crashed": "Il motore IA si è fermato. Forse il PC ha poca memoria libera: chiudi qualche programma e riprova.",
        "timeout": "Il motore IA ci mette troppo ad avviarsi. Riprova tra poco.",
    }.get(reason, "Il motore IA non è disponibile in questo momento.")
