"""Small macOS adapters. Commands are argument lists, never shell interpolation."""
from pathlib import Path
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


class MacSpeaker:
    def __init__(self):
        self.proc = None
        self.lock = threading.Lock()

    def say(self, text):
        with self.lock:
            self.stop()
            try:
                self.proc = subprocess.Popen(["/usr/bin/say"], stdin=subprocess.PIPE,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.proc.stdin.write(text.encode("utf-8"))
                self.proc.stdin.close()
                # Reap the process without blocking the request or accumulating zombies.
                threading.Thread(target=self.proc.wait, daemon=True).start()
                return True
            except OSError:
                return False

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
