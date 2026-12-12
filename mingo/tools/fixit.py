"""Mingo as an IT helper: the everyday PC problems people have, recognised however they are said («non mi va
internet», «le cuffie non si sentono anche se sono collegate», «lo schermo è girato»), checked on the PC itself,
fixed when it is safe to do it without asking, explained in a few plain steps otherwise.

Here: the Windows settings pages and the Windows calls the packages' checks share (without administrator rights; elsewhere they say they cannot look). The problems themselves
are in the packages' PROBLEMS; mingo/understanding/problems.py finds them in a request (match).
"""
import logging
import re
import subprocess
import time
import sys

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---- the Windows settings pages, by problem ---------------------------------------------------------------

SETTINGS = {
    "wifi": "ms-settings:network-wifi", "network": "ms-settings:network-status", "airplane": "ms-settings:network-airplanemode",
    "sound": "ms-settings:sound", "sound_devices": "ms-settings:sound-devices", "mic_privacy": "ms-settings:privacy-microphone",
    "cam_privacy": "ms-settings:privacy-webcam", "display": "ms-settings:display", "night_light": "ms-settings:nightlight",
    "bluetooth": "ms-settings:bluetooth", "printers": "ms-settings:printers", "language": "ms-settings:regionlanguage",
    "touchpad": "ms-settings:devices-touchpad", "mouse": "ms-settings:mousetouchpad", "update": "ms-settings:windowsupdate",
    "battery": "ms-settings:batterysaver", "power": "ms-settings:powersleep", "time": "ms-settings:dateandtime",
    "troubleshoot": "ms-settings:troubleshoot", "default_apps": "ms-settings:defaultapps", "apps": "ms-settings:appsfeatures",
    "startup": "ms-settings:startupapps", "spatial_sound": "ms-settings:sound", "adapters": "ms-settings:network-advancedsettings",
}


def open_settings(page: str) -> bool:
    uri = SETTINGS.get(page, page)
    if not IS_WINDOWS or not re.fullmatch(r"ms-settings:[a-z\-]+", uri):
        return False
    subprocess.Popen(["explorer.exe", uri], creationflags=NO_WINDOW)
    return True


def run(cmd: list[str], timeout: float = 15) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return out.stdout.decode("utf-8", "replace") if out.stdout else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def ps(script: str, timeout: float = 20) -> str:
    return run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + script], timeout)


# ---- the Wi-Fi and Bluetooth radios (the internet and devices packages use them) ---------------------

def _radios(kind: str = "wifi", turn: bool | None = None) -> dict:
    """The Wi-Fi or Bluetooth radio through Windows' own switch (as the buttons in the quick settings).
    turn: True/False to switch it on/off, None only to look. {"on": bool} when the PC has that radio, else {}."""
    import asyncio
    import threading

    result = {}

    async def work():
        from winrt.windows.devices.radios import Radio, RadioKind, RadioState

        want = RadioKind.WI_FI if kind == "wifi" else RadioKind.BLUETOOTH
        await Radio.request_access_async()
        for r in await Radio.get_radios_async():
            if r.kind == want:
                if turn is not None and (r.state == RadioState.ON) != turn:
                    await r.set_state_async(RadioState.ON if turn else RadioState.OFF)
                result["on"] = r.state == RadioState.ON

    def run():
        try:
            asyncio.run(work())
        except Exception as exc:
            log.info("radios: %s", exc)

    t = threading.Thread(target=run, daemon=True)  # its own event loop and COM apartment
    t.start()
    t.join(10)
    return result


def set_radio(kind: str, on: bool) -> bool | None:
    """Switch the Wi-Fi or the Bluetooth on or off: True if it is now as asked, None if the PC has no such radio."""
    if not IS_WINDOWS:
        return None
    got = _radios(kind, on)
    return None if not got else got["on"] == on


# ---- what Mingo can fix by itself, from the team's list ----------------------------------------------------

# ---- as administrator, and the jobs that take long (the user's decision of 2026-12-10: Mingo runs the
# administrator's commands without asking first; Windows itself asks, and the risky ones [!] still have a button) ---

def _run_as_admin(code: str, timeout: float) -> None:
    ps("Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList "
       f"'-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-EncodedCommand','{code}'", timeout)


def elevated(script: str, timeout: float = 600) -> dict | None:
    """Runs a PowerShell script as administrator (Windows asks the person) and gives back what it put in $r, an
    ordered dictionary. None when the person said no, or not on Windows. The script travels encoded on the command
    line: never in a file another program could change before it runs as administrator."""
    if not IS_WINDOWS:
        return None
    import base64
    import json
    import tempfile
    import uuid
    from pathlib import Path

    out = Path(tempfile.gettempdir()) / f"mingo-admin-{uuid.uuid4().hex}.json"
    body = (f"$ErrorActionPreference = 'Continue'; $r = [ordered]@{{}}; try {{ {script} }} catch {{ $r.error = $_.Exception.Message }}; "
            f"$r | ConvertTo-Json -Compress -Depth 4 | Set-Content -Encoding UTF8 -LiteralPath '{str(out).replace(chr(39), chr(39) * 2)}'")
    _run_as_admin(base64.b64encode(body.encode("utf-16-le")).decode(), timeout)
    try:
        return json.loads(out.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    finally:
        out.unlink(missing_ok=True)


NO_PERMISSION = "Non l'ho fatto: serviva il permesso di amministratore e Windows non l'ha dato (alla sua domanda va risposto «Sì»)."


def later(core, title: str, work) -> bool:
    """A long job (repairing Windows takes half an hour) runs apart: its answer comes in the chat and as a notification
    when it ends. False when the same job is already running."""
    import threading

    running = core.state.setdefault("fixit", {}).setdefault("running", set())
    if title in running:
        return False
    running.add(title)

    def run():
        try:
            answer = work()
        except Exception as exc:
            log.exception("%s failed", title)
            answer = {"text": f"{title}: qualcosa è andato storto ({exc}).", "blocks": [], "kind": "error"}
        finally:
            running.discard(title)
        core.events.push({"type": "job_done", "reply": answer})
        core.notify(title, answer["text"].split("\n")[0][:200])

    threading.Thread(target=run, name=f"job {title}", daemon=True).start()
    return True


def restart_explorer() -> bool:
    """Restarts Esplora risorse (the taskbar, the Start menu, the desktop): open folders close, programs do not."""
    if not IS_WINDOWS:
        return False
    run(["taskkill", "/f", "/im", "explorer.exe"])
    time.sleep(1.5)
    if not any(p.info["name"] and p.info["name"].lower() == "explorer.exe" for p in __import__("psutil").process_iter(["name"])):
        subprocess.Popen(["explorer.exe"], creationflags=NO_WINDOW)  # Windows restarts it by itself; if not, we do
    return True

