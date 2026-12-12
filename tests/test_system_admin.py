"""The system administrator's upkeep (the list of 1002 problems, 2026-12-10): the orders understood, what Windows
answers read right, and the administrator's scripts carried to and from PowerShell."""
import base64
import re
from datetime import datetime
from pathlib import Path

import pytest

from mingo.packages.battery import windows as battery
from mingo.packages.pc import maintenance
from mingo.tools import fixit, pcdo


@pytest.mark.parametrize("said, action", [
    ("ripara i file di sistema", "repair_system"), ("puoi riparare windows", "repair_system"),
    ("crea un punto di ripristino", "restore_point"), ("fai il test della memoria", "memory_test"),
    ("in che stato è il disco", "disk_health"), ("ho un ssd o un hdd?", "disk_health"),
    ("disattiva l'ibernazione", "hibernation_off"), ("aggiorna tutti i programmi", "update_apps"),
    ("resetta lo store", "store_reset"), ("resetta la rete", "network_reset"),
    ("ripara windows update", "update_reset"), ("com'è la salute della batteria", "battery_health"),
    ("quanta batteria ho", "battery_level")])
def test_the_orders_are_understood(said, action):
    assert pcdo.match(said)["action"] == action


NEW = {"update_reset", "repair_system", "restore_point", "memory_test", "disk_health", "crash_report", "hibernation_off",
       "hibernation_on", "update_apps", "store_reset", "network_reset", "battery_health"}


@pytest.mark.parametrize("said", ["non riparare windows", "come si ripara windows", "ripara la lavatrice",
                                  "resetta il pc", "aggiorna windows", "è uscita la schermata blu", "controlla il disco"])
def test_what_is_not_one_of_them(said):
    assert (pcdo.match(said) or {}).get("action") not in NEW


def test_the_sentence_sfc_ends_with():
    out = ("Avvio dell'analisi del sistema in corso. Questo processo richiederà del tempo.\n\n"
           "Avvio della fase di verifica dell'analisi del sistema.\r\nVerifica 1% completata.\rVerifica 100% completata.\r\n\r\n"
           "Protezione risorse di Windows non ha rilevato violazioni di integrità.\r\n")
    assert maintenance.sfc_verdict(out) == "Protezione risorse di Windows non ha rilevato violazioni di integrità."
    assert maintenance.sfc_verdict("Devi essere un amministratore.") == "Devi essere un amministratore."


def test_why_windows_stopped():
    events = [
        {"when": "2026-12-03T14:02:10", "id": 1001, "source": "Microsoft-Windows-WER-SystemErrorReporting",
         "data": {"param1": "0x0000001a (0x0000000000041792, 0xffff, 0x0, 0x0)", "param2": "C:\\Windows\\MEMORY.DMP"}},
        {"when": "2026-12-03T14:01:58", "id": 41, "data": {"BugcheckCode": "26", "PowerButtonTimestamp": "0"}},  # the same
        {"when": "2026-12-05T09:00:00", "id": 41, "data": {"BugcheckCode": "0", "PowerButtonTimestamp": "0",
                                                           "LongPowerButtonPressDetected": "true"}},
        {"when": "2026-12-06T02:18:57", "id": 41, "data": {"BugcheckCode": "0", "SleepInProgress": "6"}},
        {"when": "2026-12-07T19:13:49", "id": 41, "data": {"BugcheckCode": "0", "SleepInProgress": "0"}},
        {"when": "2026-12-09T12:48:20", "id": 1074, "data": {"param1": "C:\\windows\\servicing\\TrustedInstaller.exe (PC)"}},
        {"when": "2026-12-10T16:52:07", "id": 1074, "data": {"param1": "C:\\windows\\SystemApps\\Microsoft.Windows."
                                                                       "StartMenuExperienceHost_cw5n1h2txyewy\\StartMenuExperienceHost.exe (PC)"}},
        {"when": "2026-12-10T18:00:00", "id": 1074, "data": {"param1": "C:\\Program Files\\Setup\\setup.exe (PC)"}},
    ]
    found = maintenance.stops(events)
    assert [s["what"] for s in found] == ["blue", "button", "sleep", "power", "update", "program"]
    assert found[0]["code"] == 0x1A and found[0]["when"] == datetime(2026, 12, 3, 14, 2, 10) and found[-1]["by"] == "setup.exe"
    assert "0x0000001A" in maintenance._said(found[0]) and "memoria" in maintenance._said(found[0])


def test_the_programs_winget_would_update():
    out = ("   - \r   \\ \r\r\n"
           "Nome                         ID                   Versione     Disponibile  Origine\r\n"
           "-----------------------------------------------------------------------------------\r\n"
           "Google Chrome                Google.Chrome        120.0.1      121.0.2      winget\r\n"
           "7-Zip 23.01 (x64)            7zip.7zip            23.01        24.08        winget\r\n"
           "2 aggiornamenti disponibili.\r\n")
    assert maintenance.table_names(out) == ["Google Chrome", "7-Zip 23.01 (x64)"]
    assert maintenance.table_names("Nessun aggiornamento disponibile trovato.") == []


def test_how_worn_the_battery_is():
    report = ('<?xml version="1.0"?><BatteryReport xmlns="http://schemas.microsoft.com/battery/2012"><Batteries>'
              "<Battery><Id>Primary</Id><DesignCapacity>68013</DesignCapacity><FullChargeCapacity>59011</FullChargeCapacity>"
              "<CycleCount>58</CycleCount></Battery></Batteries></BatteryReport>")
    h = battery.parse(report)
    assert h == {"design": 68013, "full": 59011, "cycles": 58} and battery.percent(h) == 87
    assert "87%" in battery.said(h) and "buono stato" in battery.said(h)
    assert battery.parse("<BatteryReport><Batteries/></BatteryReport>") is None  # a PC without a battery


def test_a_script_for_the_administrator_goes_and_comes_back(monkeypatch):
    seen = {}

    def powershell(code, timeout):  # what PowerShell does with it (the tests never run it: conftest.py)
        seen["body"] = base64.b64decode(code).decode("utf-16-le")
        path = re.search(r"-LiteralPath '(.+)'$", seen["body"]).group(1).replace("''", "'")
        Path(path).write_text('{"n":2,"word":"perché"}', encoding="utf-8-sig")  # PowerShell 5 writes a BOM
        seen["path"] = Path(path)

    monkeypatch.setattr(fixit, "IS_WINDOWS", True)
    monkeypatch.setattr(fixit, "_run_as_admin", powershell)
    assert fixit.elevated("$r.n = 1 + 1") == {"n": 2, "word": "perché"}
    assert "try { $r.n = 1 + 1 } catch" in seen["body"] and not seen["path"].exists()  # read, then removed
    monkeypatch.setattr(fixit, "_run_as_admin", lambda code, timeout: None)  # the person said no to Windows
    assert fixit.elevated("$r.n = 1") is None
