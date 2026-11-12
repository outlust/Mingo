"""Small OS adapters shared by the browser and native desktop frontends."""
import os
import subprocess
import sys
from pathlib import Path

# Opening these through Launch Services would execute code, not display a document.
MAC_EXECUTABLE_EXT = {".app", ".command", ".sh", ".bash", ".zsh", ".pkg", ".dmg", ".workflow", ".scpt", ".applescript"}


def open_path(path: Path, *, reveal: bool = False) -> None:
    path = path.resolve()
    if sys.platform == "darwin":
        args = ["/usr/bin/open"]
        if reveal and not path.is_dir():
            args.append("-R")
        subprocess.run([*args, str(path)], check=True, timeout=15,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    elif sys.platform == "win32":
        if reveal:
            subprocess.Popen(["explorer.exe", *([] if path.is_dir() else ["/select,"]), str(path)])
        else:
            os.startfile(str(path))
    else:
        subprocess.run(["xdg-open", str(path.parent if reveal and path.is_file() else path)],
                       check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
