import json
import re
import time
import urllib.request
from pathlib import Path

import psutil

from mingo.config import Settings
from mingo.engine import ManagedServer


class LocalLLM(ManagedServer):
    """llama.cpp's llama-server, run only on 127.0.0.1."""

    binary_name = "llama-server"

    def __init__(self, settings: Settings):
        self.settings = settings
        super().__init__(settings.model)

    def _threads(self) -> int:
        if self.settings.llm_threads:
            return self.settings.llm_threads
        return max(1, min(psutil.cpu_count(logical=False) or 2, 8))

    def command(self, binary: Path) -> list[str]:
        return [
            str(binary), "-m", str(self.loaded_model), "--host", "127.0.0.1", "--port", str(self.port),
            "-c", str(self.settings.llm_context), "-t", str(self._threads()), "--jinja",
            "-ctk", "q8_0", "-ctv", "q8_0", "-np", "1",
        ]

    def chat(self, system: str, user: str, max_tokens: int = 800, temperature: float = 0.2,
             schema: dict | None = None) -> str:
        self.ensure_running()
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
        text = data["choices"][0]["message"]["content"] or ""
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def unavailable_message(reason: str) -> str:
    return {
        "missing": "Per questa funzione mi serve il mio «cervello» (il modello IA, circa 1 GB). Si scarica una volta sola e poi funziona senza internet.",
        "no_engine": "Manca il motore IA nell'installazione. Reinstalla Mingo dall'installer ufficiale.",
        "crashed": "Il motore IA si è fermato. Forse il PC ha poca memoria libera: chiudi qualche programma e riprova.",
        "timeout": "Il motore IA ci mette troppo ad avviarsi. Riprova tra poco.",
    }.get(reason, "Il motore IA non è disponibile in questo momento.")
