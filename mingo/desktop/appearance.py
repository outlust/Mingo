"""Presentation preferences and activity labels. Never chooses or runs an action."""
from contextlib import contextmanager
import threading
import time

from mingo.audio.speech import VOICES

# call_me: how Mingo calls the person when it speaks («signore», the user, 2026-12-25); "": no way
DEFAULTS = {"user_name": "", "call_me": "signore", "assistant_name": "Mingo", "color": "rose",
            "theme": "dark", "size": "medium", "animations": True, "voice": next(iter(VOICES))}
NAMES = ("user_name", "call_me", "assistant_name")
PALETTES = {
    "rose": ("Rosa", "#F38BB5", 0), "violet": ("Viola", "#B7A0F5", 300),
    "blue": ("Blu", "#84B9F5", 245), "mint": ("Verde", "#85D5B5", 190),
    "amber": ("Ambra", "#F0BF78", 70), "coral": ("Corallo", "#F39789", 35),
}
SKINS = {
    "search": "ricerca_file", "security": "sicurezza_pc", "organize": "organizzazione_file",
    "diagnostic": "diagnostica_pc", "performance": "prestazioni_pc", "modify": "modifica_pc",
    "backup": "backup_dati", "clean": "pulizia_pc", "screenshot": "screenshot", "transfer": "trasferimento_file",
}
SKIN_LINGER_SECONDS = 4  # Time to recognise the costume after even an instant operation: the island stays open meanwhile.


def normalize(raw=None):
    raw = raw if isinstance(raw, dict) else {}
    value = dict(DEFAULTS)
    for key in NAMES:
        text = raw.get(key, value[key])
        if isinstance(text, str):
            value[key] = " ".join("".join(c for c in text if c.isprintable()).split())[:32]
    value["assistant_name"] = value["assistant_name"] or "Mingo"
    for key, choices in (("color", PALETTES), ("theme", ("dark", "light")), ("size", ("small", "medium", "large")),
                         ("voice", VOICES)):
        if isinstance(raw.get(key), str) and raw[key] in choices:
            value[key] = raw[key]
    if isinstance(raw.get("animations"), bool):
        value["animations"] = raw["animations"]
    return value


def validate(raw):
    if not isinstance(raw, dict) or set(raw) - set(DEFAULTS):
        raise ValueError("Preferenze non valide.")
    result = normalize(raw)
    for key, value in raw.items():
        if key not in NAMES and (value != result[key] or type(value) is not type(result[key])):
            raise ValueError("Preferenza non valida: " + key)
        if key in NAMES and not isinstance(value, str):
            raise ValueError("Il nome deve essere un testo.")
    return result


def skin_for(action, args=None):
    args = args or {}
    if action == "pc_do":
        sub = args.get("action", "")
        if sub == "screenshot":
            return "screenshot"
        if sub in ("pc_info", "battery_level", "network_info", "disk_info", "ip_address"):
            return "diagnostic"
        return "modify"
    groups = {
        "search": {"find_file", "where_is", "open_shown", "open_location", "open_file", "web_search", "recall"},
        "security": {"check_url", "check_downloads", "pc_security", "defender_scan", "quarantine_file", "quarantine_apply", "clickfix_allow"},
        "organize": {"organize", "organize_apply", "create_file"},
        "clean": {"space", "duplicates", "dup_apply", "empty_bin"},
        "performance": {"performance", "close_program"},
        "diagnostic": {"fix_pc", "howto"},
        "backup": {"undo", "undo_last", "save_note", "remember_fact", "remember_place", "remember_link"},
        "transfer": {"drive_upload", "send_to_phone", "download_model", "download_voice", "download_ears"},
    }
    for skin, names in groups.items():
        if action in names:
            return skin
    if action.startswith(("fix_", "doc_")) or action in {"write", "correct_file", "apply_file_fix", "correct_selection", "restart_explorer", "show_desktop_icons", "power"}:
        return "modify"
    return "idle"


class Activity:
    """A thread-safe visual snapshot; presentation lingers without delaying the operation."""
    def __init__(self):
        self._lock = threading.Lock()
        self._active = {}
        self._last = ("idle", 0)

    @contextmanager
    def show(self, action, args=None):
        skin, ticket = skin_for(action, args), object()
        if skin != "idle":
            with self._lock:
                self._active[ticket] = skin
        try:
            yield skin
        finally:
            if skin != "idle":
                with self._lock:
                    self._active.pop(ticket, None)
                    self._last = (skin, time.monotonic() + SKIN_LINGER_SECONDS)

    def current(self):
        with self._lock:
            if self._active:
                return next(reversed(self._active.values()))
            return self._last[0] if time.monotonic() < self._last[1] else "idle"
