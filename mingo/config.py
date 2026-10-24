import json
import os
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

DEFAULT_MODEL = {
    "name": "Qwen3-1.7B (Q4_K_M)",
    "file": "Qwen3-1.7B-Q4_K_M.gguf",
    "url": "https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf",
    "sha256": "",
}

DEFAULT_VOICE_MODEL = {
    "name": "Whisper small (Q5_1)",
    "file": "ggml-small-q5_1.bin",
    "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin",
    "sha256": "",
}

DEFAULT_JOBS = {
    "download_guard": True,
    "tidy_downloads": True,
    "duplicate_scan": True,
    "health_watch": True,
}

HOTKEY_LABEL = "Ctrl+Alt+M"


def home_dir() -> Path:
    return Path(os.environ.get("MINGO_HOME_OVERRIDE", Path.home()))


_home = home_dir


def data_dir() -> Path:
    override = os.environ.get("MINGO_DATA_DIR")
    if override:
        base = Path(override)
    elif IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA", _home() / "AppData" / "Local")) / "Mingo"
    else:
        base = _home() / ".local" / "share" / "mingo"
    base.mkdir(parents=True, exist_ok=True)
    return base


def user_folders() -> dict[str, Path]:
    home = _home()
    names = {
        "Desktop": "Desktop",
        "Documenti": "Documents",
        "Download": "Downloads",
        "Immagini": "Pictures",
        "Musica": "Music",
        "Video": "Videos",
    }
    return {label: home / folder for label, folder in names.items()}


def vault_dir() -> Path:
    path = user_folders()["Documenti"] / "Mingo"
    path.mkdir(parents=True, exist_ok=True)
    return path


def bundled_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    model: dict = field(default_factory=lambda: dict(DEFAULT_MODEL))
    voice_model: dict = field(default_factory=lambda: dict(DEFAULT_VOICE_MODEL))
    llm_threads: int = 0
    llm_context: int = 4096
    jobs: dict = field(default_factory=lambda: dict(DEFAULT_JOBS))
    tidy_after_days: int = 7
    extra_folders: list[str] = field(default_factory=list)
    welcomed: bool = False
    speak_replies: bool = False

    def job(self, name: str) -> bool:
        return bool(self.jobs.get(name, DEFAULT_JOBS.get(name, False)))

    @classmethod
    def load(cls) -> "Settings":
        path = data_dir() / "settings.json"
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
                return cls(**known)
            except (ValueError, TypeError):
                pass
        return cls()

    def save(self) -> None:
        path = data_dir() / "settings.json"
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
