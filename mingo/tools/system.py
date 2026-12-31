import os
import shutil
import subprocess
import time
from collections import defaultdict
from pathlib import Path

import psutil

from mingo.core.config import IS_WINDOWS
from mingo.tools.files import human_size

PROTECTED = {
    "system", "system idle process", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe",
    "services.exe", "lsass.exe", "svchost.exe", "dwm.exe", "explorer.exe", "fontdrvhost.exe",
    "msmpeng.exe", "nissrv.exe", "securityhealthservice.exe", "spoolsv.exe", "audiodg.exe",
    "ctfmon.exe", "sihost.exe", "taskhostw.exe", "runtimebroker.exe", "searchindexer.exe",
    "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe", "conhost.exe",
    "memory compression", "lsaiso.exe", "wudfhost.exe", "dllhost.exe", "systemd", "init", "kthreadd",
    "mingo.exe", "llama-server.exe", "llama-server", "python.exe", "python3", "msedgewebview2.exe",
}

FRIENDLY = {
    "chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge", "firefox.exe": "Firefox",
    "teams.exe": "Microsoft Teams", "ms-teams.exe": "Microsoft Teams", "winword.exe": "Word",
    "excel.exe": "Excel", "powerpnt.exe": "PowerPoint", "outlook.exe": "Outlook",
    "spotify.exe": "Spotify", "discord.exe": "Discord", "steam.exe": "Steam", "onedrive.exe": "OneDrive",
    "zoom.exe": "Zoom", "whatsapp.exe": "WhatsApp", "telegram.exe": "Telegram", "acrord32.exe": "Adobe Reader",
    "code.exe": "Visual Studio Code", "skype.exe": "Skype", "slack.exe": "Slack",
}


def _friendly(name: str) -> str:
    return FRIENDLY.get(name.lower(), Path(name).stem.capitalize())


def heavy_processes(limit: int = 8) -> list[dict]:
    me = os.getpid()
    try:
        own_tree = {me} | {c.pid for c in psutil.Process(me).children(recursive=True)}
    except psutil.Error:
        own_tree = {me}
    procs = list(psutil.process_iter(["pid", "name", "memory_info"]))
    for p in procs:
        try:
            p.cpu_percent(None)
        except psutil.Error:
            pass
    time.sleep(0.5)
    groups: dict[str, dict] = defaultdict(lambda: {"ram": 0, "cpu": 0.0, "pids": []})
    cpus = psutil.cpu_count() or 1
    for p in procs:
        try:
            name = (p.info["name"] or "").strip()
            if not name or p.pid in own_tree or name.lower() in PROTECTED:
                continue
            g = groups[name.lower()]
            g["name"] = name
            g["ram"] += p.info["memory_info"].rss if p.info["memory_info"] else 0
            g["cpu"] += p.cpu_percent(None) / cpus
            g["pids"].append(p.pid)
        except psutil.Error:
            continue
    ranked = sorted(groups.values(), key=lambda g: g["ram"] + g["cpu"] * 50_000_000, reverse=True)
    return [
        {"name": g["name"], "label": _friendly(g["name"]), "ram": human_size(g["ram"]),
         "ram_bytes": g["ram"], "cpu": round(g["cpu"], 1), "count": len(g["pids"])}
        for g in ranked[:limit]
    ]


# what people call programs, as Windows names them (several names for the same app across versions)
ALIASES = {
    "blocco note": ["notepad.exe"], "notepad": ["notepad.exe"], "calcolatrice": ["calculatorapp.exe", "calc.exe"],
    "word": ["winword.exe"], "excel": ["excel.exe"], "powerpoint": ["powerpnt.exe"], "outlook": ["olk.exe", "outlook.exe"],
    "chrome": ["chrome.exe"], "google chrome": ["chrome.exe"], "google": ["chrome.exe"], "edge": ["msedge.exe"],
    "firefox": ["firefox.exe"], "brave": ["brave.exe"], "opera": ["opera.exe"], "spotify": ["spotify.exe"],
    "discord": ["discord.exe"], "teams": ["ms-teams.exe", "teams.exe"], "whatsapp": ["whatsapp.exe", "whatsapp.root.exe"],
    "telegram": ["telegram.exe"], "steam": ["steam.exe"], "paint": ["mspaint.exe"], "foto": ["photos.exe"],
    "impostazioni": ["systemsettings.exe"], "vlc": ["vlc.exe"], "zoom": ["zoom.exe"], "obs": ["obs64.exe"],
    "visual studio code": ["code.exe"], "vs code": ["code.exe"], "vscode": ["code.exe"], "acrobat": ["acrobat.exe", "acrord32.exe"],
    "adobe reader": ["acrord32.exe", "acrobat.exe"], "lettore multimediale": ["microsoft.media.player.exe"],
    "skype": ["skype.exe"], "slack": ["slack.exe"], "notion": ["notion.exe"], "epic": ["epicgameslauncher.exe"],
}
_SMALL = r"^(?:il|lo|la|l['’]|i|gli|le|un|una|programma|app|applicazione|finestra\s+di)\s+"


def find_program(said: str) -> dict | None:
    """The open program you mean («chrome», «il blocco note», «spotifai»): {"name": exe, "label", "pids"}.
    Programs with a window on screen first; never Windows' own processes nor Mingo. "similar": only its sound is like it."""
    import re

    from mingo.desktop import winsys
    from mingo.tools.finder import close, nearest

    want = said.lower().strip(" .!?")
    want = re.sub(r"\s+(?:per favore|grazie|subito|adesso)$", "", want)
    for _ in range(3):
        want = re.sub(_SMALL, "", want).strip()
    me = os.getpid()
    try:
        own = {me} | {c.pid for c in psutil.Process(me).children(recursive=True)}
    except psutil.Error:
        own = {me}
    running: dict[str, list[int]] = defaultdict(list)
    for p in psutil.process_iter(["name"]):
        name = (p.info["name"] or "").lower()
        if name and p.pid not in own and name not in PROTECTED:
            running[name].append(p.pid)
    if not want or not running:
        return None

    def score(exe: str) -> int:
        stem, label = Path(exe).stem.lower(), _friendly(exe).lower()
        if exe in ALIASES.get(want, []):
            return 100
        if want in (stem, label, exe):
            return 90
        if len(want) >= 3 and (want in label or want in stem):
            return 70
        if len(want) >= 4 and (close(want, stem) or close(want, label)):
            return 50
        return 0

    best = max(running, key=lambda exe: (score(exe), len(winsys.program_windows(set(running[exe]))) > 0))
    if score(best) == 0:
        near = nearest(want, [_friendly(exe) for exe in running if winsys.program_windows(set(running[exe]))], limit=1)
        exe = next((exe for exe in running if near and _friendly(exe) == near[0]), None)
        return {"name": exe, "label": near[0], "pids": running[exe], "similar": True} if exe else None
    return {"name": best, "label": _friendly(best), "pids": running[best]}


def close_gracefully(exe: str, wait: float = 5.0) -> str:
    """Closes the program as its X would: "closed", "asking" (its windows are still there: it is asking to save),
    or "running" (no window to close, or it does not answer)."""
    from mingo.desktop import winsys

    key = exe.lower()
    if key in PROTECTED:
        raise PermissionError("Questo processo serve a Windows: non lo chiudo.")
    procs = [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == key and p.pid != os.getpid()]
    if not procs:
        return "closed"
    windows = winsys.program_windows({p.pid for p in procs})
    if not windows:
        if IS_WINDOWS:
            return "running"
        for p in procs:  # elsewhere (tests): the polite signal
            try:
                p.terminate()
            except psutil.Error:
                pass
    winsys.close_windows(windows)
    gone, alive = psutil.wait_procs(procs, timeout=wait)
    if not alive:
        return "closed"
    return "asking" if winsys.program_windows({p.pid for p in alive}) else "closed"


def close_program(name: str) -> tuple[int, int]:
    """Stops every process with that executable name at once (when it does not close by itself); never touches
    protected ones."""
    key = name.lower()
    if key in PROTECTED:
        raise PermissionError("Questo processo serve a Windows: non lo chiudo.")
    targets = []
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() == key and p.pid != os.getpid():
            targets.append(p)
    for p in targets:
        try:
            p.terminate()
        except psutil.Error:
            pass
    gone, alive = psutil.wait_procs(targets, timeout=4)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    return len(targets), len(alive)


def startup_programs() -> list[str]:
    if not IS_WINDOWS:
        return []
    import winreg

    names = []
    keys = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
    ]
    for hive, path in keys:
        try:
            with winreg.OpenKey(hive, path) as key:
                i = 0
                while True:
                    try:
                        names.append(winreg.EnumValue(key, i)[0])
                        i += 1
                    except OSError:
                        break
        except OSError:
            continue
    startup_folder = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
    if startup_folder.exists():
        names += [p.stem for p in startup_folder.iterdir() if p.suffix.lower() == ".lnk"]
    return sorted(set(names))


def temp_size(time_budget: float = 3.0) -> int:
    deadline = time.time() + time_budget
    total = 0
    tmp = Path(os.environ.get("TEMP", "/tmp"))
    for root, _, files in os.walk(tmp):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                continue
        if time.time() > deadline:
            break
    return total


def performance_report(include_temp: bool = True) -> dict:
    mem = psutil.virtual_memory()
    system_drive = os.environ.get("SystemDrive", "C:") + "\\" if IS_WINDOWS else "/"
    disk = shutil.disk_usage(system_drive)
    uptime_days = (time.time() - psutil.boot_time()) / 86400
    startup = startup_programs()
    tmp = temp_size() if include_temp else 0
    tips = []
    if mem.percent > 85:
        tips.append(("alta", f"La memoria (RAM) è quasi piena ({mem.percent:.0f}%). Chiudere i programmi più pesanti qui sotto aiuta subito."))
    disk_free_pct = disk.free / disk.total * 100
    if disk_free_pct < 10:
        tips.append(("alta", f"Il disco {system_drive} è quasi pieno: restano {human_size(disk.free)}. Windows rallenta molto sotto il 10% libero."))
    elif disk_free_pct < 20:
        tips.append(("media", f"Sul disco {system_drive} restano {human_size(disk.free)}: conviene fare un po' di pulizia."))
    if uptime_days > 7:
        tips.append(("media", f"Il PC non viene riavviato da {uptime_days:.0f} giorni. Un riavvio libera memoria e applica gli aggiornamenti."))
    if len(startup) > 8:
        tips.append(("media", f"Partono {len(startup)} programmi all'accensione. Disattivare quelli che non usi rende l'avvio più veloce."))
    if tmp > 2 * 1024**3:
        tips.append(("bassa", f"I file temporanei occupano {human_size(tmp)}. Puoi liberarli con «Pulizia disco» di Windows."))
    if not tips:
        tips.append(("ok", "Il PC sembra in buona forma. Se è lento in un momento preciso, guarda i programmi qui sotto."))
    return {
        "ram_percent": round(mem.percent),
        "ram_used": human_size(mem.used),
        "ram_total": human_size(mem.total),
        "cpu_percent": round(psutil.cpu_percent(interval=0.3)),
        "disk_free": human_size(disk.free),
        "disk_total": human_size(disk.total),
        "disk_free_percent": round(disk_free_pct),
        "uptime_days": round(uptime_days, 1),
        "startup": startup,
        "temp": human_size(tmp),
        "tips": [{"level": lvl, "text": txt} for lvl, txt in tips],
    }


def open_windows_tool(tool: str) -> bool:
    if not IS_WINDOWS:
        return False
    commands = {
        "startup": ["explorer.exe", "ms-settings:startupapps"],
        "cleanup": ["cleanmgr.exe"],
        "storage": ["explorer.exe", "ms-settings:storagesense"],
        "taskmgr": ["taskmgr.exe"],
        "security": ["explorer.exe", "windowsdefender:"],
    }
    if tool not in commands:
        return False
    subprocess.Popen(commands[tool], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return True
