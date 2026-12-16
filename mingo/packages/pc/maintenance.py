"""Windows upkeep as a system administrator does it, from the user's list of 1002 problems (mingo/data/
problemi_windows.md): repairing Windows' own files, a restore point, the memory test, the health of the disks, why
the PC stopped by itself, hibernation, every program updated, the Microsoft Store reset.

What needs the administrator runs without a question from Mingo (the user's decision, 2026-12-10): Windows asks
its own. The long jobs answer later, in the chat and as a notification (fixit.later)."""
import json
import ntpath
import os
import re
import shutil
import subprocess
from datetime import datetime

from mingo.core.answer import btn, reply
from mingo.tools import fixit

NOT_WINDOWS = "Questo si fa solo su Windows."


# ---- Windows' own files: DISM repairs the store SFC copies from, then SFC checks every file (items 73, 855) -----

REPAIR = r"""
try { $d = Repair-WindowsImage -Online -RestoreHealth -NoRestart -ErrorAction Stop; $r.image = [string]$d.ImageHealthState }
catch { $r.image = 'error'; $r.image_error = $_.Exception.Message }
[Console]::OutputEncoding = [Text.Encoding]::Unicode
$r.sfc = (sfc /scannow) -join "`n"
"""
IMAGE = {"Healthy": "l'immagine di Windows è sana",
         "Repairable": "l'immagine di Windows ha danni che si possono riparare: rifallo dopo un riavvio",
         "NonRepairable": "l'immagine di Windows ha danni che non si riparano da qui: serve un'installazione di "
                          "riparazione dalla ISO di Windows, che tiene file e programmi",
         "error": "DISM non è riuscito a ripararla (di solito serve internet)"}


def sfc_verdict(out: str) -> str:
    """The sentence SFC ends with, in the language of Windows, without its progress lines («Verifica 45% completata»)."""
    lines = [line.strip() for line in re.split(r"[\r\n]+", out) if line.strip()]
    last = max((i for i, line in enumerate(lines) if "%" in line), default=-1)
    return " ".join((lines[last + 1:] or lines[-1:])[:2])


def repair_system() -> dict:
    got = fixit.elevated(REPAIR, timeout=3 * 3600)
    if got is None:
        return reply(fixit.NO_PERMISSION, kind="warn")
    image = IMAGE.get(got.get("image") or "error", IMAGE["error"])
    said = sfc_verdict(got.get("sfc") or "")
    return reply(f"Ho finito di controllare Windows: {image}. " + (f"SFC dice: «{said}»" if said else "SFC non ha risposto.")
                 + " Se ha riparato qualcosa, riavvia il PC.", kind="ok" if got.get("image") == "Healthy" else "warn")


def act_repair_system(core) -> dict:
    if not fixit.IS_WINDOWS:
        return reply(NOT_WINDOWS, kind="warn")
    if not fixit.later(core, "Riparazione di Windows", repair_system):
        return reply("Sto già riparando Windows: ti avviso io quando ho finito.")
    return reply("Controllo e riparo i file di Windows con DISM e SFC. Windows ti chiede il permesso: rispondi «Sì». "
                 "Ci vogliono da 10 a 30 minuti e intanto puoi usare il PC: ti avviso io quando ho finito.", kind="ok")


# ---- a restore point before risky changes (item 1002) --------------------------------------------------------

RESTORE_POINT = r"""
$before = (@(Get-ComputerRestorePoint -ErrorAction SilentlyContinue) | Measure-Object SequenceNumber -Maximum).Maximum
try { Enable-ComputerRestore -Drive "$env:SystemDrive\" -ErrorAction Stop } catch { $r.off = $_.Exception.Message }
try { Checkpoint-Computer -Description 'Mingo' -RestorePointType MODIFY_SETTINGS -ErrorAction Stop -WarningAction SilentlyContinue }
catch { $r.error = $_.Exception.Message }
$last = @(Get-ComputerRestorePoint -ErrorAction SilentlyContinue) | Sort-Object SequenceNumber | Select-Object -Last 1
if ($last) { $r.made = $last.SequenceNumber -gt $before; $r.last = $last.ConvertToDateTime($last.CreationTime).ToString('dd/MM HH:mm') }
"""


def restore_point() -> dict:
    got = fixit.elevated(RESTORE_POINT, timeout=900)
    if got is None:
        return reply(fixit.NO_PERMISSION, kind="warn")
    when = (got.get("last") or "").replace(" ", " alle ")
    if got.get("made"):
        return reply(f"Ho creato un punto di ripristino ({when}). Se una modifica va storta, si torna indietro da "
                     "«Ripristino configurazione di sistema» (scrivi «rstrui» nel menu Start).", kind="ok")
    if when:
        return reply(f"Ce n'è già uno recente, del {when}: Windows ne crea al massimo uno al giorno, e vale quello.")
    return reply("Windows non ha creato il punto di ripristino" + (f": {got['error']}" if got.get("error") else ".")
                 + " Forse la Protezione sistema è spenta dall'amministratore del PC.", kind="warn")


def act_restore_point(core) -> dict:
    if not fixit.IS_WINDOWS:
        return reply(NOT_WINDOWS, kind="warn")
    if not fixit.later(core, "Punto di ripristino", restore_point):
        return reply("Lo sto già creando: ti avviso io quando è pronto.")
    return reply("Creo un punto di ripristino: Windows ti chiede il permesso, rispondi «Sì». Ti avviso io quando è pronto.",
                 kind="ok")


# ---- the memory test (item 71) ---------------------------------------------------------------------------------

def act_memory_test(core) -> dict:
    if not fixit.IS_WINDOWS:
        return reply(NOT_WINDOWS, kind="warn")
    try:
        os.startfile("mdsched.exe")  # it asks for the administrator by itself
    except OSError:
        return reply(fixit.NO_PERMISSION, kind="warn")
    return reply("Ho aperto la Diagnostica memoria di Windows. Salva il lavoro e scegli «Riavvia ora e verifica la "
                 "presenza di problemi», oppure fallo al prossimo avvio. Il controllo dura una ventina di minuti; il "
                 "risultato lo dice Windows quando si riaccende.", kind="ok")


# ---- the disks: SSD or HDD, healthy or failing (items 59, 70) ---------------------------------------------------

HEALTH = {"Healthy": "sano", "Warning": "con qualche problema", "Unhealthy": "si sta rompendo"}


def disks() -> list[dict]:
    if not fixit.IS_WINDOWS:
        return []
    out = fixit.ps("Get-PhysicalDisk | Select-Object FriendlyName,@{n='MediaType';e={[string]$_.MediaType}},"
                   "@{n='HealthStatus';e={[string]$_.HealthStatus}},Size | ConvertTo-Json -Compress")
    try:
        rows = json.loads(out) if out.strip() else []
    except ValueError:
        return []
    return rows if isinstance(rows, list) else [rows]


def act_disk_health(core) -> dict:
    found = disks()
    if not found:
        return reply("Windows non mi ha detto niente dei dischi: prova da «Deframmenta e ottimizza unità».", kind="warn")
    items, bad = [], False
    for d in found:
        kind = {"SSD": "SSD, veloce", "HDD": "disco meccanico, più lento"}.get(d.get("MediaType"), "tipo non indicato")
        state = HEALTH.get(d.get("HealthStatus"), "stato sconosciuto")
        bad |= d.get("HealthStatus") in ("Warning", "Unhealthy")
        items.append({"title": f"{'⚠️' if d.get('HealthStatus') in ('Warning', 'Unhealthy') else '✅'} "
                               f"{d.get('FriendlyName') or 'Disco'} ({kind}, {round((d.get('Size') or 0) / 2**30)} GB): {state}"})
    text = ("Attenzione: un disco dà segni di guasto. Fai subito una copia dei file importanti su un disco esterno o "
            "su OneDrive, poi fallo controllare da un tecnico." if bad else "I dischi stanno bene.")
    return reply(text, {"type": "list", "items": items}, kind="warn" if bad else "ok")


# ---- why the PC stopped by itself: blue screens, power cut, Windows Update (items 13, 25, 26, 78) --------------

EVENTS = r"""
$since = (Get-Date).AddDays(-DAYS)
@(Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,1001,1074; StartTime=$since} -ErrorAction SilentlyContinue |
  ForEach-Object { $d = @{}; foreach ($x in ([xml]$_.ToXml()).Event.EventData.Data) { if ($x.Name) { $d[$x.Name] = $x.'#text' } }
  [pscustomobject]@{when = $_.TimeCreated.ToString('s'); id = $_.Id; source = $_.ProviderName; data = $d} }) |
  ConvertTo-Json -Compress -Depth 3
"""
# what a blue screen's code says, for the person (the most frequent ones)
BUGCHECK = {0x9F: "un driver che non gestisce bene la sospensione", 0xD1: "un driver", 0xA: "un driver",
            0x7E: "un driver", 0x1E: "un driver", 0xC2: "un driver", 0x3B: "un driver o un file di Windows",
            0x133: "un driver (spesso del disco o della scheda video)", 0x116: "la scheda video", 0x119: "la scheda video",
            0x50: "la memoria (RAM) o un driver", 0x1A: "la memoria (RAM)", 0x19: "la memoria (RAM) o un driver",
            0x139: "un driver o la memoria (RAM)", 0x124: "l'hardware (spesso il calore o il processore)",
            0x9C: "l'hardware", 0xEF: "un file di Windows danneggiato", 0x7B: "il disco (Windows non lo trova)",
            0x7A: "il disco", 0x77: "il disco", 0x154: "il disco", 0xF4: "il disco o un file di Windows"}
MEMORY, DISK = {0x50, 0x1A, 0x19, 0x139}, {0x7B, 0x7A, 0x77, 0x154, 0xF4}
UPDATE = {"trustedinstaller.exe", "mousocoreworker.exe", "usoclient.exe", "wuauclt.exe", "musnotification.exe"}
PERSON = {"startmenuexperiencehost.exe", "explorer.exe", "winlogon.exe", "shellexperiencehost.exe", "searchhost.exe"}


def stops(events: list[dict]) -> list[dict]:
    """The times Windows stopped without being asked, oldest first: {"when", "what", "code", "by"}; what is «blue»,
    «power», «button», «sleep», «update» or «program». A blue screen leaves two marks: counted once."""
    out = []
    blue = [datetime.fromisoformat(e["when"]) for e in events if e.get("id") == 1001]
    for e in sorted(events, key=lambda e: e["when"]):
        when, data = datetime.fromisoformat(e["when"]), e.get("data") or {}
        if e.get("id") == 1001:
            code = next((m.group(0) for v in data.values() if (m := re.search(r"0x[0-9a-fA-F]{8,}", str(v)))), "")
            out.append({"when": when, "what": "blue", "code": int(code, 16) if code else 0, "by": ""})
        elif e.get("id") == 41:
            code = int(data.get("BugcheckCode") or 0)
            if code:
                if not any(abs((b - when).total_seconds()) < 900 for b in blue):
                    out.append({"when": when, "what": "blue", "code": code, "by": ""})
            elif str(data.get("LongPowerButtonPressDetected")).lower() == "true" or str(data.get("PowerButtonTimestamp") or "0") != "0":
                out.append({"when": when, "what": "button", "code": 0, "by": ""})
            else:
                asleep = str(data.get("SleepInProgress") or "0") not in ("0", "false")
                out.append({"when": when, "what": "sleep" if asleep else "power", "code": 0, "by": ""})
        elif e.get("id") == 1074:
            # the event log always has Windows paths, also when the tests run on Linux
            exe = ntpath.basename(re.sub(r"\s*\(.*$", "", str(data.get("param1") or ""))).lower()
            if exe and exe not in PERSON:
                out.append({"when": when, "what": "update" if exe in UPDATE else "program", "code": 0, "by": exe})
    return out


def _said(s: dict) -> str:
    when = f"{s['when']:%d/%m} alle {s['when']:%H:%M}"
    if s["what"] == "blue":
        return (f"{when}: schermata blu, codice 0x{s['code']:08X}"
                + (f" (di solito {BUGCHECK[s['code']]})" if s["code"] in BUGCHECK else ""))
    return when + {"power": ": spento di colpo (corrente staccata, batteria finita o PC bloccato)",
                   "sleep": ": spento mentre era in sospensione (spesso la batteria finita)",
                   "button": ": spento tenendo premuto il tasto di accensione (era bloccato?)",
                   "update": ": riavviato da Windows Update"}.get(s["what"], f": riavviato dal programma {s['by']}")


def crash_report(days: int = 30) -> dict:
    """What Windows wrote about its stops of the last days, in plain words, with what to do next."""
    if not fixit.IS_WINDOWS:
        return reply(NOT_WINDOWS, kind="warn")
    out = fixit.ps(EVENTS.replace("DAYS", str(int(days))), timeout=60)
    try:
        events = json.loads(out) if out.strip() else []
    except ValueError:
        events = []
    found = stops(events if isinstance(events, list) else [events])
    if not found:
        return reply(f"Negli ultimi {days} giorni Windows non si è mai fermato da solo: nessuna schermata blu, nessuno "
                     "spegnimento improvviso. Se il PC si spegne, guarda la temperatura (le ventole) e il caricabatterie.",
                     kind="ok")
    codes = {s["code"] for s in found if s["what"] == "blue"}
    buttons = [btn("Ripara i file di Windows", "repair_system", style="primary")] if codes else []
    if codes & MEMORY:
        buttons.append(btn("Controlla la memoria (RAM)", "memory_test"))
    if codes & DISK:
        buttons.append(btn("Controlla la salute del disco", "disk_health"))
    advice = []
    if codes:
        advice.append("per le schermate blu: aggiornamenti di Windows e driver, poi la riparazione dei file qui sotto")
    if any(s["what"] in ("power", "sleep") for s in found):
        advice.append("per gli spegnimenti di colpo: caricabatterie, presa e calore")
    if any(s["what"] == "update" for s in found):
        advice.append("per i riavvii di Windows Update: imposta l'«Orario di attività» in Windows Update")
    return reply(f"Negli ultimi {days} giorni Windows si è fermato da solo {len(found)} "
                 f"{'volta' if len(found) == 1 else 'volte'}. Cosa fare: " + "; ".join(advice) + ".",
                 {"type": "list", "items": [{"title": _said(s)} for s in found[-10:]]},
                 {"type": "buttons", "buttons": buttons} if buttons else None, kind="warn" if codes else "info")


def act_crash_report(core) -> dict:
    return crash_report()


def fix_sudden_restart(core) -> dict:
    return crash_report()


# ---- hibernation: its file takes as much as the RAM (items 38, 100) ---------------------------------------------

def _hiberfil_gb() -> float:
    try:
        return os.stat(os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, "hiberfil.sys")).st_size / 2**30
    except OSError:
        return 0.0


def act_hibernation_off(core) -> dict:
    if not fixit.IS_WINDOWS:
        return reply(NOT_WINDOWS, kind="warn")
    size = _hiberfil_gb()
    got = fixit.elevated("powercfg /hibernate off; $r.code = $LASTEXITCODE", timeout=180)
    if got is None:
        return reply(fixit.NO_PERMISSION, kind="warn")
    if got.get("code") != 0:
        return reply("Windows non mi ha lasciato spegnere l'ibernazione.", kind="warn")
    return reply(f"Ho disattivato l'ibernazione{f': ho liberato {size:.0f} GB' if size >= 1 else ''}. Con lei si spegne "
                 "anche l'avvio rapido: l'accensione può metterci qualche secondo in più. Si rimette con «riattiva "
                 "l'ibernazione».", kind="ok")


def act_hibernation_on(core) -> dict:
    if not fixit.IS_WINDOWS:
        return reply(NOT_WINDOWS, kind="warn")
    got = fixit.elevated("powercfg /hibernate on; $r.code = $LASTEXITCODE", timeout=180)
    if got is None:
        return reply(fixit.NO_PERMISSION, kind="warn")
    return reply("Ho riattivato l'ibernazione e l'avvio rapido." if got.get("code") == 0 else
                 "Windows non mi ha lasciato riattivare l'ibernazione.", kind="ok" if got.get("code") == 0 else "warn")


# ---- every program updated with winget (item 481) ---------------------------------------------------------------

WINGET = ["winget", "upgrade", "--accept-source-agreements", "--disable-interactivity"]


def table_names(out: str) -> list[str]:
    """The programs in winget's table (its first column), whatever the language of its headings: a row has something
    under the last heading, the lines after the table do not."""
    lines = re.split(r"[\r\n]+", out)
    dash = next((i for i, line in enumerate(lines) if i and re.fullmatch(r"-{10,}", line.strip())), None)
    if dash is None:
        return []
    cols = [m.start() for m in re.finditer(r"\S+", lines[dash - 1])]
    if len(cols) < 3:
        return []
    names = []
    for line in lines[dash + 1:]:
        if len(line) <= cols[-1] or not line[cols[-1]:].strip() or not line[:cols[1]].strip():
            break
        names.append(line[:cols[1]].strip())
    return names


def update_apps() -> dict:
    listed = fixit.run(WINGET, timeout=300)
    before = table_names(listed)
    if not before and not re.search(r"^\s*-{10,}\s*$", listed, re.M):
        return reply("I programmi che winget conosce sono già tutti aggiornati.", kind="ok")
    fixit.run([*WINGET, "--all", "--silent", "--accept-package-agreements"], timeout=3 * 3600)
    if not before:  # a table Mingo could not read (winget changed it): updated all the same
        return reply("Ho fatto aggiornare a winget tutti i programmi che conosce (non ho saputo leggere quali).", kind="ok")
    left = set(table_names(fixit.run(WINGET, timeout=300)))
    done = [n for n in before if n not in left]
    stuck = [n for n in before if n in left]
    text = (f"Ho aggiornato {len(done)} {'programma' if len(done) == 1 else 'programmi'}: {', '.join(done)}." if done
            else "Non sono riuscito ad aggiornare nessun programma.")
    if stuck:
        text += f" Non si {'è' if len(stuck) == 1 else 'sono'} aggiornat{'o' if len(stuck) == 1 else 'i'}: " \
                f"{', '.join(stuck)} (forse erano aperti: chiudili e riprova, o aggiornali dal loro menu)."
    return reply(text, kind="warn" if stuck else "ok")


def act_update_apps(core) -> dict:
    if not fixit.IS_WINDOWS or not shutil.which("winget"):
        return reply("Su questo PC manca winget, il programma di Windows che aggiorna le app: installa «Programma di "
                     "installazione app» dal Microsoft Store.", kind="warn")
    if not fixit.later(core, "Aggiornamento dei programmi", update_apps):
        return reply("Sto già aggiornando i programmi: ti avviso io quando ho finito.")
    return reply("Aggiorno tutti i programmi con winget. Alcuni chiedono il permesso a Windows: rispondi «Sì». Se puoi, "
                 "chiudi i programmi aperti. Ti avviso io quando ho finito.", kind="ok")


# ---- the Microsoft Store that does not download (item 504) -------------------------------------------------------

def act_store_reset(core) -> dict:
    if not fixit.IS_WINDOWS:
        return reply(NOT_WINDOWS, kind="warn")
    subprocess.Popen(["wsreset.exe"], creationflags=fixit.NO_WINDOW)
    return reply("Ho fatto ripartire il Microsoft Store da pulito: tra mezzo minuto si riapre da solo. Riprova a "
                 "scaricare; se ancora non va, controlla che data e ora del PC siano giuste.", kind="ok")
