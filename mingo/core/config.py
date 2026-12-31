import json
import logging
import os
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path


IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"

# The AI ("brain"). Measured with packaging/brain_bench.py on 14 wrong/right facts, 21 everyday mistakes and
# Italian writing: Qwen3-4B-Instruct-2507 got 14/14 and 20/21 and writes the best Italian of the six tried
# (Qwen3-1.7B 12/14, Gemma 3n E2B 10/14, Llama 3.2 3B 11/14 and wrong facts), but needs about 4.6 GB of memory:
# it is used where there is room for it, the small one everywhere else and when memory is short.
LLM_MODELS = {
    "small": {
        "name": "Qwen3-1.7B (Q4_K_M)", "file": "Qwen3-1.7B-Q4_K_M.gguf", "size": "1,1 GB", "ram_gb": 2.4,
        "url": "https://huggingface.co/unsloth/Qwen3-1.7B-GGUF/resolve/main/Qwen3-1.7B-Q4_K_M.gguf",
        "sha256": "b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897",
    },
    "large": {
        "name": "Qwen3-4B Instruct 2507 (Q4_K_M)", "file": "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", "size": "2,4 GB",
        "ram_gb": 4.6,
        "url": "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        "sha256": "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597",
    },
}
LEGACY_LLM_FILES = ("Qwen3-4B-Q4_K_M.gguf",)  # the big AI of earlier versions: replaced, deleted once the new one runs
DEFAULT_MODEL = LLM_MODELS["small"]

# Measured on Italian sentences (packaging/voice_accuracy.py): medium makes fewer mistakes than small but is
# about 3 times slower, so it is used only where the PC has the cores to answer in a few seconds.
VOICE_MODELS = {
    # measured on a Core Ultra 7 (12 cores), 8 spoken Italian commands: half the wrong words of medium
    # (10% against 22%), about 2 s more per phrase on the CPU. For the strong PCs only.
    "turbo": {
        "name": "Whisper large-v3-turbo (Q5_0)", "file": "ggml-large-v3-turbo-q5_0.bin", "size": "574 MB",
        "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin",
        "sha256": "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2",
    },
    "medium": {
        "name": "Whisper medium (Q5_0)", "file": "ggml-medium-q5_0.bin", "size": "540 MB",
        "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium-q5_0.bin",
        "sha256": "19fea4b380c3a618ec4723c3eef2eb785ffba0d0538cf43f8f235e7b3b34220f",
    },
    "small": {
        "name": "Whisper small (Q5_1)", "file": "ggml-small-q5_1.bin", "size": "190 MB",
        "url": "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small-q5_1.bin",
        "sha256": "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb",
    },
}
# Voice models of earlier versions: still used while the new one downloads, then deleted.
LEGACY_VOICE_FILES = ("ggml-small-q5_1.bin",)


def pc_plan(profile: str = "auto"):
    from mingo.engines.machine import Machine, plan

    return plan(Machine.now(), profile)


def default_voice_model() -> dict:
    """The more precise recogniser where the PC runs it fast enough, the light one on weaker PCs."""
    return dict(VOICE_MODELS[pc_plan().voice])


def default_llm_model() -> dict:
    return dict(LLM_MODELS[pc_plan().brain])

DEFAULT_JOBS = {
    "download_guard": True,
    "tidy_downloads": True,
    "duplicate_scan": True,
    "health_watch": True,
    "clickfix_guard": True,
    "web_answers": True,
    "always_listen": False,  # the microphone open all the time: only for who turns it on
    "chime_in": False,  # a question said to nobody goes on the internet: the same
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
    elif IS_MACOS:
        base = _home() / "Library" / "Application Support" / "Mingo"
    else:
        base = _home() / ".local" / "share" / "mingo"
    base.mkdir(parents=True, exist_ok=True)
    return base


KNOWN_FOLDERS = {
    "Desktop": ("Desktop", "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}"),
    "Documenti": ("Documents", "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}"),
    "Download": ("Downloads", "{374DE290-123F-4565-9164-39C4925E467B}"),
    "Immagini": ("Pictures", "{33E28130-4E1E-4676-835A-98395C3BC3BB}"),
    "Musica": ("Music", "{4BD8D571-6D19-48D3-BE97-422220080E43}"),
    "Video": ("Videos", "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}"),
}
_known_cache: dict[str, Path] = {}


def _windows_known_folder(guid: str) -> Path | None:
    """Real location of a user folder: OneDrive backup often moves Documents/Pictures to OneDrive\\..."""
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    g = GUID()
    ctypes.WinDLL("ole32").CLSIDFromString(ctypes.c_wchar_p(guid), ctypes.byref(g))
    out = ctypes.c_wchar_p()
    shell32 = ctypes.WinDLL("shell32")
    if shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) != 0:
        return None
    try:
        return Path(out.value)
    finally:
        ctypes.WinDLL("ole32").CoTaskMemFree(out)


def user_folders() -> dict[str, Path]:
    home = _home()
    folders = {}
    for label, (name, guid) in KNOWN_FOLDERS.items():
        if IS_MACOS and label == "Video":
            name = "Movies"
        path = None
        if IS_WINDOWS and "MINGO_HOME_OVERRIDE" not in os.environ:
            if label not in _known_cache:
                try:
                    found = _windows_known_folder(guid)
                except OSError:
                    found = None
                if found:
                    _known_cache[label] = found
            path = _known_cache.get(label)
        folders[label] = path or home / name
    return folders


SCREENSHOTS_GUID = "{B7BEDE81-DF94-4682-A7D8-57A52620B86F}"


def screenshots_dir() -> Path:
    """Windows' own screenshot folder (Win+Stamp saves there): «Pictures\\Screenshots», which Explorer shows as
    «Screenshot» in Italian. Never a second folder next to it with the same name on screen."""
    if IS_WINDOWS and "MINGO_HOME_OVERRIDE" not in os.environ:
        try:
            found = _windows_known_folder(SCREENSHOTS_GUID)
        except OSError:
            found = None
        if found:
            return found
    pictures = user_folders()["Immagini"]
    for name in ("Screenshots", "Screenshot"):
        if (pictures / name).is_dir():
            return pictures / name
    return pictures / "Screenshots"


def vault_dir() -> Path:
    path = user_folders()["Documenti"] / "Mingo"
    path.mkdir(parents=True, exist_ok=True)
    return path


def bundled_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


@dataclass
class Settings:
    appearance: dict = field(default_factory=dict)  # visual preferences only
    model: dict = field(default_factory=default_llm_model)
    voice_model: dict = field(default_factory=default_voice_model)
    llm_threads: int = 0  # 0 = decided by Mingo each time the engine starts (mingo/engines/machine.py)
    llm_context: int = 0  # 0 = decided by the PC profile
    profile: str = "auto"  # "auto", "leggero", "medio", "forte": how much of the PC Mingo may use
    jobs: dict = field(default_factory=lambda: dict(DEFAULT_JOBS))
    tidy_after_days: int = 7
    tidy_style: dict = field(default_factory=dict)  # how to tidy, asked the first time (files package): {} = not yet
    extra_folders: list[str] = field(default_factory=list)
    welcomed: bool = False
    tutorial_done: bool = False
    island_autohide: bool = True  # the island shows when the mouse goes to the top of the screen  # the mini tutorial opens by itself until it is seen once
    city: str = ""  # for the weather: "abito a Bologna"
    speak_replies: bool = False
    voice_stop_at_pause: bool = True  # the microphone: the request goes when you stop talking (off: press again)
    search_engine: str = "auto"  # "auto": Google, or Brave/DuckDuckGo/Ecosia if that is your browser; or a name of ENGINES
    ai_correction: bool = False  # off: only the sure corrections (rules, dictionary, learnt table), instant
    voice_choice: str = ""  # "" = chosen for this PC; "medium"/"small" = the more precise one turned out too slow here
    brain_choice: str = ""  # "" = chosen for this PC; "small" = the big AI turned out too slow here
    clickfix_allowed: list[str] = field(default_factory=list)  # commands you said were yours: never stopped again
    packages: dict = field(default_factory=dict)  # package NAME -> on/off; a missing name is on

    def plan(self):
        return pc_plan(self.profile)

    def apply_profile(self) -> None:
        """The models the profile wants, unless one was measured too slow on this PC."""
        p = self.plan()
        self.model = dict(LLM_MODELS["small" if self.brain_choice == "small" else p.brain])
        self.voice_model = dict(VOICE_MODELS[self.voice_choice if self.voice_choice in VOICE_MODELS else p.voice])

    def context(self) -> int:
        return self.llm_context or self.plan().context

    def job(self, name: str) -> bool:
        return bool(self.jobs.get(name, DEFAULT_JOBS.get(name, False)))

    @classmethod
    def load(cls) -> "Settings":
        path = data_dir() / "settings.json"
        if path.exists():
            try:
                raw = json.loads(_patiently(lambda: path.read_text(encoding="utf-8")))
                known = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
                if known.get("llm_context") == 4096:
                    known["llm_context"] = 0  # the old fixed value: now the profile decides
                settings = cls(**known)
                settings.apply_profile()  # a new PC, more RAM, a new version: the models follow
                return settings
            except (ValueError, TypeError) as exc:
                logging.warning("settings.json is damaged, using the defaults: %s", exc)
        return cls()

    def save(self) -> None:
        write_safely(data_dir() / "settings.json", json.dumps(asdict(self), indent=2, ensure_ascii=False))


def write_safely(path: Path, text: str) -> None:
    """A power cut while writing leaves the old file, never an empty one."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())  # on disk before the swap, or a power cut can still leave it empty
    _patiently(lambda: os.replace(tmp, path))


def _patiently(do):
    """do(), again for some seconds while an antivirus or a backup holds the file."""
    for wait in (0.1, 0.4, 1, 2):
        try:
            return do()
        except PermissionError:
            time.sleep(wait)
    return do()


class Kept:
    """The json file of something of the person (the agenda, the reminders). Held by another program it is not an empty one:
    nothing is written over it, and what was said meanwhile goes in with the rest as soon as it opens (again)."""

    def __init__(self, path: Path, take, give):
        """take(data): what was on the disk, to put with what is in memory; give(): what to write."""
        self.path, self._take, self._give = path, take, give
        self.unread, self.unsaved, self._tried = True, False, 0.0
        try:
            self._read()
        except OSError as exc:
            logging.warning("%s cannot be read now: %s", path.name, exc)

    def _read(self) -> None:
        try:
            self._take(json.loads(_patiently(lambda: self.path.read_text(encoding="utf-8"))))
        except FileNotFoundError:
            pass
        except ValueError:  # damaged: put aside, never written over, it may still be read by hand
            _patiently(lambda: self.path.replace(self.path.with_name(self.path.stem + ".broken.json")))
        self.unread = False

    def save(self) -> None:
        self._tried = time.time()
        try:
            if self.unread:
                self._read()
            write_safely(self.path, json.dumps(self._give(), ensure_ascii=False))
            self.unsaved = False
        except OSError as exc:
            logging.warning("%s was not saved: %s", self.path.name, exc)
            self.unsaved = True

    def again(self) -> None:
        """What could not be read or written, every half a minute."""
        if (self.unread or self.unsaved) and time.time() - self._tried > 30:
            self.save()
