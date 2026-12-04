"""The «Mingo» tab in Word: Mingo.dotm (word/ribbon.xml, word/mingo.bas) copied into Word's STARTUP folder, where
Word loads it at every start, with its macros trusted. Built by packaging/make_word_tab.py."""
import logging
import os
import shutil
from pathlib import Path

log = logging.getLogger(__name__)

TEMPLATE = Path(__file__).resolve().parent / "word" / "Mingo.dotm"


def startup_folder() -> Path:
    return Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Word" / "STARTUP"


def word_installed() -> bool:
    try:
        import winreg

        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Word.Application"))
        return True
    except (ImportError, OSError):
        return False


def install(folder: Path | None = None) -> bool:
    """Puts the tab in Word, or brings it up to date; True if the file was written. Word reads it when it starts:
    while Word is open the template is in use, and it is tried again at Mingo's next start."""
    folder = folder or startup_folder()
    if not TEMPLATE.is_file() or not folder.is_absolute() or not (folder.is_dir() or word_installed()):
        return False
    target = folder / TEMPLATE.name
    try:
        if target.is_file() and target.read_bytes() == TEMPLATE.read_bytes():
            return False
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TEMPLATE, target)
    except OSError:
        log.info("the Word tab is not updated now (Word is using it): next time")
        return False
    log.info("the Mingo tab is in Word (%s)", target)
    return True
