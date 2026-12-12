"""The things plugged into the PC, on Windows: printers, the Bluetooth radio, USB sticks. Each fix_<id>(core)
looks at the PC, fixes what is safe and answers; the helpers below are the Windows calls they use."""
import json
import re

from mingo.core.answer import btn, checks, reply, settings_btn
from mingo.tools import fixit


# ---- looking and fixing, one problem each (they were the Assistant's _fix_<id>) ---------------------------

def fix_bluetooth(core) -> dict:
    running = service_running("bthserv")
    if running is False:
        return reply("Il servizio Bluetooth di Windows è fermo: riavvia il PC (o accendilo da Servizi). Poi accendi il "
                     "Bluetooth nella pagina che ti apro.",
                     {"type": "buttons", "buttons": [settings_btn("Bluetooth", "bluetooth")]}, kind="warn")
    return reply("Per collegare un dispositivo Bluetooth: 1) mettilo in modalità accoppiamento (di solito tieni "
                 "premuto il tasto finché la luce lampeggia); 2) nella pagina che ti apro scegli «Aggiungi "
                 "dispositivo»; 3) se era già collegato e non va, «Rimuovi» e ricollegalo.",
                 {"type": "buttons", "buttons": [settings_btn("Apri Bluetooth", "bluetooth")]})


def fix_printer(core) -> dict:
    restarted = ""
    if service_running("spooler") is False:  # started as administrator, without asking (the user's decision, 2026-12-10)
        got = fixit.elevated("Start-Service Spooler -ErrorAction SilentlyContinue; "
                             "$r.running = (Get-Service Spooler).Status -eq 'Running'", timeout=90)
        if not (got and got.get("running")):
            return reply("Il servizio di stampa di Windows è fermo e non riparte: riavvia il PC e riprova.", kind="warn")
        restarted = "Il servizio di stampa di Windows era fermo: l'ho fatto ripartire. "
    found = printers()
    if not found:
        return reply("Il PC non ha nessuna stampante installata. Accendila, collegala (cavo o stessa rete Wi-Fi) "
                     "e aggiungila nella pagina che ti apro.",
                     {"type": "buttons", "buttons": [settings_btn("Stampanti", "printers")]}, kind="warn")
    rows, buttons = [], []
    for p in found:
        stuck = p.get("errors") or 0
        state = "offline" if p.get("offline") else (f"{p.get('jobs')} in coda" if p.get("jobs") else "pronta")
        rows.append((not p.get("offline") and not stuck, f"{p['name']}{' (predefinita)' if p.get('default') else ''}: {state}"))
        if p.get("jobs"):
            buttons.append(btn(f"Svuota la coda di {p['name']}", "fix_print_queue", {"name": p["name"]}, style="primary"))
    buttons.append(settings_btn("Stampanti", "printers"))
    if any(p.get("offline") for p in found):
        text = "La stampante risulta offline: accendila e controlla che sia sulla stessa rete Wi-Fi del PC (o il cavo)."
    elif buttons[:-1]:
        text = "Ci sono stampe bloccate in coda: svuotala e riprova a stampare."
    else:
        text = "La stampante risulta pronta. Controlla carta e inchiostro, e che nel programma sia scelta lei."
    return reply(restarted + text, checks(rows), {"type": "buttons", "buttons": buttons},
                 kind="warn" if rows and not all(r[0] for r in rows) else "info")


def fix_keyboard(core) -> dict:
    return reply("Se la tastiera scrive lettere o simboli sbagliati, quasi sempre è cambiata la lingua: premi "
                 "Win+Spazio (o Alt+Shift) e scegli «Italiano». Se escono numeri al posto delle lettere, premi "
                 "Bloc Num (o Fn+Bloc Num). La chiocciola sulla tastiera italiana è AltGr+ò.",
                 {"type": "buttons", "buttons": [settings_btn("Lingua e tastiera", "language")]})


def fix_mouse(core) -> dict:
    return reply("Se il touchpad non va, spesso è stato spento: premi il tasto con il touchpad (o Fn+F-qualcosa) "
                 "oppure accendilo nella pagina che ti apro. Per un mouse senza fili: cambia la pila e riattacca "
                 "la chiavetta USB.",
                 {"type": "buttons", "buttons": [settings_btn("Touchpad", "touchpad"),
                                                 settings_btn("Mouse", "mouse")]})


def fix_usb(core) -> dict:
    drives = removable_drives()
    if drives:
        return reply("Windows la vede: è " + ", ".join(drives) + ". La apro?",
                     {"type": "buttons", "buttons": [btn(f"Apri {d}", "open_location", {"path": d}, style="primary")
                                                     for d in drives[:3]]}, kind="ok")
    return reply("Windows non vede nessuna chiavetta o disco esterno. Prova un'altra porta USB (meglio dietro al PC "
                 "fisso), un altro cavo, e se è un disco grande che abbia la sua alimentazione accesa.", kind="warn")


# ---- the buttons and the direct actions («accendi il Bluetooth») -------------------------------------------

# the stuck print jobs Windows cannot cancel go with the print service (items 358, 359 of the list)
SPOOLER_RESET = r"""
Stop-Service Spooler -Force -ErrorAction SilentlyContinue
Remove-Item "$env:windir\System32\spool\PRINTERS\*" -Force -ErrorAction SilentlyContinue
Start-Service Spooler -ErrorAction SilentlyContinue
$r.running = (Get-Service Spooler).Status -eq 'Running'
"""


def act_fix_print_queue(core, name: str) -> dict:
    if clear_print_queue(name):
        return reply(f"Coda di {name} svuotata: riprova a stampare.", kind="ok")
    got = fixit.elevated(SPOOLER_RESET, timeout=120)
    if got is None:
        return reply(fixit.NO_PERMISSION, kind="warn")
    if got.get("running"):
        return reply("Le stampe erano bloccate: ho riavviato il servizio di stampa e le ho cancellate tutte. Riprova a "
                     "stampare.", kind="ok")
    return reply("Non sono riuscito a sbloccarla: riavvia il PC e la stampante.", kind="warn")


def bluetooth(core, on: bool) -> dict:
    done = fixit.set_radio("bluetooth", on)
    if done is None:
        return reply("Non trovo il Bluetooth su questo PC: forse non ce l'ha, o è spento il suo servizio.",
                     {"type": "buttons", "buttons": [settings_btn("Bluetooth", "bluetooth")]}, kind="warn")
    if done:
        return reply("Ho acceso il Bluetooth." if on else "Ho spento il Bluetooth.", kind="ok")
    return reply(f"Windows non mi lascia {'accendere' if on else 'spegnere'} il Bluetooth: fallo nella pagina qui sotto.",
                 {"type": "buttons", "buttons": [settings_btn("Bluetooth", "bluetooth")]}, kind="warn")


# ---- printers, drives, services (Windows calls, no administrator rights) -----------------------------------

def printers() -> list[dict]:
    """[{"name", "default", "offline", "jobs", "errors"}]."""
    if not fixit.IS_WINDOWS:
        return []
    out = fixit.ps("Get-CimInstance Win32_Printer | ForEach-Object { $j = @(Get-PrintJob -PrinterName $_.Name -ErrorAction "
                    "SilentlyContinue); [pscustomobject]@{name=$_.Name; default=$_.Default; offline=$_.WorkOffline; "
                    "jobs=$j.Count; errors=@($j | Where-Object { $_.JobStatus -match 'Error|Blocked|Paused' }).Count} } "
                    "| ConvertTo-Json -Compress")
    try:
        data = json.loads(out or "[]")
    except ValueError:
        return []
    data = data if isinstance(data, list) else [data]
    skip = re.compile(r"microsoft print to pdf|xps|onenote|fax", re.I)
    return [p for p in data if isinstance(p, dict) and not skip.search(p.get("name", ""))]


def clear_print_queue(name: str) -> bool:
    if not fixit.IS_WINDOWS:
        return False
    safe = name.replace("'", "''")
    # True only when no job is left: Remove-PrintJob says nothing when the service holds them
    return fixit.ps(f"try {{ Get-PrintJob -PrinterName '{safe}' -ErrorAction Stop | Remove-PrintJob -ErrorAction Stop; "
                    f"Start-Sleep -Milliseconds 800; @(Get-PrintJob -PrinterName '{safe}' -ErrorAction Stop).Count }} "
                    "catch { 'error' }").strip() == "0"


def service_running(name: str) -> bool | None:
    if not fixit.IS_WINDOWS:
        return None
    out = fixit.run(["sc", "query", name])
    if not out:
        return None
    return "RUNNING" in out


def removable_drives() -> list[str]:
    import psutil

    try:
        return [p.mountpoint for p in psutil.disk_partitions(all=False) if "removable" in (p.opts or "")]
    except OSError:
        return []

