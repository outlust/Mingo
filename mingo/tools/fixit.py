"""Mingo as an IT helper: the everyday PC problems people have, recognised however they are said («non mi va
internet», «le cuffie non si sentono anche se sono collegate», «lo schermo è girato»), checked on the PC itself,
fixed when it is safe to do it without asking, explained in a few plain steps otherwise.

match() finds the problem in a request (tested on many thousands of sentences: packaging/fixit_corpus.py).
The checks and fixes are Windows calls without administrator rights; elsewhere they say they cannot look.
"""
import logging
import re
import subprocess
import time
import sys

from mingo.tools import pcguide

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# the shared matching is in the core now; the old names stay here for the tests and the corpora
from mingo.understanding.problems import ORDER, _BROKEN, _NOT_A_PROBLEM, _SIMPLE_BY_NOUN, VOCAB, _fix_typos, _plain, _simple, match  # noqa: E402,F401


# ---- what the problem is ---------------------------------------------------------------------------------

_RULES = [
    # second_monitor, display_rotated, display_resolution, brightness: in the screen package (mingo/packages/screen)
    # mic, webcam, audio: in the audio_video package (mingo/packages/audio_video)
    # internet: in the internet package (mingo/packages/internet)
    # updates, battery, time, frozen_app: in the pc package (mingo/packages/pc)
]


# every problem the AI can name, the packages' too; not the ones answered as another (pcguide.SAME_AS)
PROBLEMS = [pid for pid in ORDER if pid not in pcguide.SAME_AS]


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


def _run(cmd: list[str], timeout: float = 15) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return out.stdout.decode("utf-8", "replace") if out.stdout else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _ps(script: str, timeout: float = 20) -> str:
    return _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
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

def restart_explorer() -> bool:
    """Restarts Esplora risorse (the taskbar, the Start menu, the desktop): open folders close, programs do not."""
    if not IS_WINDOWS:
        return False
    _run(["taskkill", "/f", "/im", "explorer.exe"])
    time.sleep(1.5)
    if not any(p.info["name"] and p.info["name"].lower() == "explorer.exe" for p in __import__("psutil").process_iter(["name"])):
        subprocess.Popen(["explorer.exe"], creationflags=NO_WINDOW)  # Windows restarts it by itself; if not, we do
    return True

