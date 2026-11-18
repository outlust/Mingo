"""Mingo's IT helper on a real Windows (run in CI): every check runs without errors, and the fixes that can be
tried on a test PC really work (a screen turned upside down is straightened).

Usage: python packaging/fixit_check.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.stdout.reconfigure(encoding="utf-8")
os.environ.setdefault("MINGO_DATA_DIR", os.path.join(os.environ.get("RUNNER_TEMP", "."), "mingo-fixit"))

import ctypes  # noqa: E402

ctypes.windll.user32.SetProcessDPIAware()
from mingo.core.assistant import Assistant  # noqa: E402
from mingo.packages.audio_video import windows as audio_video  # noqa: E402
from mingo.packages.devices import windows as devices  # noqa: E402
from mingo.packages.internet import windows as internet  # noqa: E402
from mingo.packages.pc import windows as pc  # noqa: E402
from mingo.packages.screen import windows as screen  # noqa: E402
from mingo.tools import fixit  # noqa: E402
from mingo.understanding import problems  # noqa: E402

ok = True


def check(name, fn):
    global ok
    try:
        value = fn()
        print(f"✓ {name}: {value}")
        return value
    except Exception as exc:
        ok = False
        print(f"✗ {name}: {type(exc).__name__}: {exc}")
        return None


check("network", internet.network_state)
check("gateways", internet.gateways)
check("wifi details", internet.wifi_details)
check("airplane mode", internet.airplane_mode)
cards = check("network cards", internet.adapters)
ok &= isinstance(cards, list) and bool(cards)  # a CI machine has at least its Ethernet card
check("cable plugged", internet.cable_plugged)
check("known wifi in range", internet.known_networks_in_range)
check("wifi radio", fixit._radios)
check("bluetooth radio", lambda: fixit._radios("bluetooth"))
gw = check("router answers", lambda: internet.ping((internet.gateways() or ["127.0.0.1"])[0]))
internet = check("Mingo on internet", lambda: Assistant().do_fix_pc("internet"))
ok &= bool(internet and internet["text"].startswith("Internet funziona"))  # the runner is online: no false alarm
check("internet", internet.internet_works)
check("can reach", internet.can_reach)
check("names", internet.names_work)
check("printers", devices.printers)
check("spooler", lambda: devices.service_running("spooler"))
check("bluetooth service", lambda: devices.service_running("bthserv"))
check("usb drives", devices.removable_drives)
check("frozen programs", pc.frozen_programs)
check("mic privacy", lambda: audio_video.privacy_blocked("microphone"))
check("monitors", screen.monitor_count)
check("windows off screen brought back", screen.windows_off_screen)


def maximized_is_not_full_screen():
    """A maximized window (Notepad) is not a game or a video: the island must still open over it."""
    import subprocess

    from mingo.desktop import winsys

    p = subprocess.Popen(["cmd", "/c", "start", "/max", "notepad.exe"])
    time.sleep(3)
    try:
        front = winsys.fullscreen_in_front()
    finally:
        subprocess.run(["taskkill", "/f", "/im", "notepad.exe"], capture_output=True)
    p.wait(5)
    if front:
        raise AssertionError("a maximized Notepad was taken for full screen")
    return front


check("maximized window is not full screen", maximized_is_not_full_screen)
check("sound balance centred", audio_video.center_balance)  # None on a machine without a sound card


def audio():
    try:
        a = audio_video.Audio()
    except OSError as exc:  # a CI machine may have no sound card at all
        return f"no audio here ({exc})"
    try:
        return {"outputs": a.devices(audio_video.RENDER), "default": a.default(audio_video.RENDER), "level": a.level(audio_video.RENDER)}
    finally:
        a.close()


check("audio", audio)
from pathlib import Path  # noqa: E402

from mingo.tools import pcdo  # noqa: E402

check("pc info", pcdo.pc_info)
check("local ip", pcdo.local_ip)
check("battery", pcdo.battery)
shot = check("screenshot", lambda: pcdo.screenshot(Path(os.environ.get("RUNNER_TEMP", ".")) / "shots"))
ok &= bool(shot and Path(shot).stat().st_size > 1000)
screens = check("screens", screen.screens) or []
if screens:
    dev = screens[0]["device"]
    turned = screen.rotate(dev, 180)
    time.sleep(1)
    upside = screen.screens()[0]["angle"]
    print(f"  turned upside down: {turned}, angle now {upside}")
    out = Assistant().do_fix_pc("display_rotated")
    time.sleep(1)
    angle = screen.screens()[0]["angle"]
    print(f"  Mingo: «{out['text']}» → angle {angle}")
    if turned and upside == 180:
        ok &= angle == 0
    else:
        print("  (this test PC does not let its screen turn: nothing to straighten)")

a = Assistant()
for problem in problems.for_ai():
    if problem == "second_monitor":
        continue  # it switches the screens of the test PC
    out = check(f"answer for {problem}", lambda: a.do_fix_pc(problem))
    if out and "Non sono riuscito a controllare" in out["text"]:
        ok = False
        print(f"✗ {problem} broke while checking")
print("\n== risultato:", "OK" if ok else "PROBLEMI")
sys.exit(0 if ok else 1)
