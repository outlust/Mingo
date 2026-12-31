"""Small macOS adapters. Commands are argument lists, never shell interpolation."""
from pathlib import Path
import re
import subprocess
import threading


def open_path(path, reveal=False):
    path = Path(path).resolve()
    subprocess.run(["/usr/bin/open", *(["-R"] if reveal and path.is_file() else []), str(path)],
                   check=True, timeout=10, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def copy_text(text):
    try:
        subprocess.run(["/usr/bin/pbcopy"], input=text.encode("utf-8"), check=True, timeout=5)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def italian_man() -> list[str]:
    """The option that makes «say» speak with an Italian man's voice, if this Mac has one: Luca is downloaded from the
    system settings, the others come with macOS. Without it the voice is the Mac's own, a woman in Italian (Alice)."""
    try:
        listed = subprocess.run(["/usr/bin/say", "-v", "?"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    italians = re.findall(r"^(\S.*?)\s+it_IT\b", listed, re.M)  # «Reed (Italian (Italy)) it_IT    # Ciao! …»
    return next((["-v", name] for man in ("Luca", "Reed", "Eddy", "Rocko") for name in italians if name.startswith(man)), [])


class MacSpeaker:
    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()
        self.voice = italian_man()

    def say(self, text, ends=lambda: None):
        """ends() is called when the voice has finished, or has been stopped."""
        with self.lock:
            self.stop()
            try:
                proc = self.proc = subprocess.Popen(["/usr/bin/say", *self.voice], stdin=subprocess.PIPE,
                                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                proc.stdin.write(text.encode("utf-8"))
                proc.stdin.close()
                # Reap the process without blocking the request or accumulating zombies.
                threading.Thread(target=lambda: (proc.wait(), ends()), daemon=True).start()
                return True
            except OSError:
                return False

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
