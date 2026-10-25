"""Checks Mingo's Windows integrations on a real Windows (run in CI): typing into another window,
backspace, copying the selection, global hotkeys.

Usage: python packaging/windows_check.py
"""
import os
import sys
import threading
import time
import tkinter as tk

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from mingo import winsys  # noqa: E402
from mingo.tools import clickfix  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")  # the CI console is cp1252: "✓" could not be printed
EXPECTED = "Ciao, è già pronto: «perché» ✓\nSeconda riga"
results: dict[str, bool] = {}

root = tk.Tk()
root.title("Mingo check")
text = tk.Text(root, width=60, height=6)
text.pack()
root.attributes("-topmost", True)
root.update()
root.focus_force()
text.focus_set()
root.update()


def on_ui(fn):
    done = threading.Event()
    out = {}

    def call():
        out["value"] = fn()
        done.set()

    root.after(0, call)
    done.wait(5)
    return out.get("value")


def scenario():
    time.sleep(1.0)
    winsys.type_text(EXPECTED + "XY")
    time.sleep(0.8)
    winsys.backspace(2)
    time.sleep(0.8)
    got = on_ui(lambda: text.get("1.0", "end-1c"))
    print("typed:", repr(got))
    results["type_text + backspace"] = got == EXPECTED

    on_ui(lambda: (text.tag_add("sel", "1.0", "1.4"), text.focus_set()))
    user32, kernel32 = clickfix._dlls()
    seq = user32.GetClipboardSequenceNumber()
    winsys.press_ctrl("c")
    for _ in range(40):
        if user32.GetClipboardSequenceNumber() != seq:
            break
        time.sleep(0.05)
    copied = clickfix.read_clipboard(user32, kernel32)
    print("copied:", repr(copied))
    results["press_ctrl(c) copies the selection"] = copied == "Ciao"

    taken = winsys.start_hotkeys({"M": lambda: None, "D": lambda: None, "C": lambda: None})
    print("hotkeys:", taken)
    results["hotkeys Ctrl+Alt+M/D/C"] = all(taken.values())
    root.after(0, root.destroy)


threading.Thread(target=scenario, daemon=True).start()
root.after(20000, root.destroy)  # never hang the job
root.mainloop()
for name, ok in results.items():
    print(("OK   " if ok else "FAIL ") + name)
sys.exit(0 if results and all(results.values()) else 1)
