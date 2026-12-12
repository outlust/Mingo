"""The battery: fix_battery(core) says the steps, with how worn the battery is, and opens the Battery page of
Windows; health() reads Windows' battery report."""
import os
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from mingo.core.answer import reply, settings_btn
from mingo.tools import fixit


# it was the Assistant's _fix_battery, then in the pc package
def fix_battery(core) -> dict:
    h = health()
    worn = f"{said(h)} " if h else ""
    return reply(worn + "Per la batteria: controlla che il caricabatterie sia quello giusto e ben inserito (la spia si "
                 "accende?), poi attiva «Risparmio batteria» e abbassa la luminosità. Se resta ferma a una percentuale, "
                 "a volte è voluto: alcuni PC si fermano all'80% per proteggerla.",
                 {"type": "buttons", "buttons": [settings_btn("Batteria", "battery")]},
                 kind="warn" if h and percent(h) < 60 else "info")


def parse(xml_text: str) -> dict | None:
    """{"design", "full" (mWh), "cycles"} of every battery in a battery report; None when there is none."""
    design = full = cycles = 0
    for el in ET.fromstring(xml_text).iter():
        if el.tag.rsplit("}", 1)[-1] == "Battery":
            values = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in el}
            design += int(values.get("DesignCapacity") or 0)
            full += int(values.get("FullChargeCapacity") or 0)
            cycles = max(cycles, int(values.get("CycleCount") or 0))
    return {"design": design, "full": full, "cycles": cycles} if design and full else None


def health() -> dict | None:
    """The battery report of Windows (powercfg /batteryreport, no administrator needed); None without a battery."""
    if not fixit.IS_WINDOWS:
        return None
    path = Path(tempfile.gettempdir()) / f"mingo-battery-{os.getpid()}.xml"
    fixit.run(["powercfg", "/batteryreport", "/xml", "/output", str(path)], timeout=30)
    try:
        return parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ET.ParseError):
        return None
    finally:
        path.unlink(missing_ok=True)


def percent(h: dict) -> int:
    return min(100, round(100 * h["full"] / h["design"]))


def said(h: dict) -> str:
    p = percent(h)
    state = ("in buono stato" if p >= 80 else "un po' consumata, normale dopo qualche anno" if p >= 60 else
             "molto consumata: conviene cambiarla (dal produttore o da un tecnico)")
    cycles = f", dopo {h['cycles']} cicli di ricarica" if h["cycles"] else ""
    the = "l'" if str(p).startswith("8") or p == 11 else "il "  # l'87%, l'11%, il 60%: as it is read aloud
    return f"La batteria tiene {the}{p}% della carica di quando era nuova{cycles}: è {state}."
