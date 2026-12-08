"""Packages: the optional parts of Mingo, each one switched on or off in settings.json ("packages"; there is no
page for it yet). The contract a package must follow is in docs/pacchetti.md."""
import functools

from mingo.packages import (audio_video, battery, conversation, conversions, desktop, devices, documents, everyday, files, internet, memory, pc,
                            phone, screen, security, study, updates)

# Written by hand, one line per package (from mingo.packages import everyday): PyInstaller sees plain imports.
ALL = [everyday, devices, internet, audio_video, screen, desktop, updates, battery, pc, files, security, memory, conversation,
       documents, study, phone, conversions]


def on(core) -> list:
    """The packages switched on. A package missing from the settings is on, so an update never hides anything."""
    return [p for p in ALL if core.settings.packages.get(p.NAME, True)]


def find(core, name: str):
    """do_x, act_x or job_x of a package that is on, ready to call without core; None if there is none."""
    if name.startswith(("do_", "act_", "job_")):
        for p in on(core):
            if hasattr(p, name):
                return functools.partial(getattr(p, name), core)
    return None


def switched_off(core, name: str) -> str | None:
    """The message for a function, a problem or a «come si fa» guide (its id) that exists only in a package switched
    off; None otherwise."""
    for p in ALL:
        if p not in on(core) and ((name.startswith(("do_", "act_", "job_")) and hasattr(p, name))
                                  or any(e["id"] == name for e in getattr(p, "PROBLEMS", []))
                                  or any(g[0] == name for g in getattr(p, "HOWTO", []))):
            return f"Questo è nel pacchetto {p.TITLE}, spento"
    return None


def area(name: str) -> str | None:
    """The package (its NAME) with this problem or «come si fa» guide; None if none has it."""
    return next((p.NAME for p in ALL if any(e["id"] == name for e in getattr(p, "PROBLEMS", []))
                 or any(g[0] == name for g in getattr(p, "HOWTO", []))), None)


def tool(core, name: str):
    """A tool offered by a package that is on (its TOOLS), or None: who uses it must go on without."""
    for p in on(core):
        if name in p.TOOLS:
            return p.TOOLS[name]
    return None
