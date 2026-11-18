"""The PC's connection to internet, on Windows: the Wi-Fi switch, the network cards, the router, the names of the
sites (DNS). fix_internet(core) looks at the PC, fixes what is safe and answers; the helpers below are the Windows
calls it uses."""
import re
import socket
import subprocess
import urllib.request

from mingo.core.answer import checks, reply, settings_btn
from mingo.tools import fixit


# ---- looking and fixing (it was the Assistant's _fix_internet) --------------------------------------------


def fix_internet(core) -> dict:
    """From the most basic to the least: is the Wi-Fi on, is the card on, is the PC on a network, is the cable
    in, does the router answer, and only then the line, the names of the sites (DNS) and the provider."""
    rows: list[tuple[bool | None, str]] = []
    wifi_btns = {"type": "buttons", "buttons": [settings_btn("Scegli la rete Wi-Fi", "wifi"),
                                                settings_btn("Modalità aereo", "airplane")]}
    if not gateways():
        got = join_a_network(rows)
        if isinstance(got, dict):
            return got
    gw = gateways()
    if not gw:
        return reply("Il PC non riesce a collegarsi a nessuna rete. Scegli la tua rete Wi-Fi qui sotto; se usi il cavo, "
                     "staccalo e riattaccalo bene.", checks(rows), wifi_btns, kind="warn")
    wifi = wifi_details()
    if wifi.get("connected"):
        sig = wifi.get("signal")
        rows.append((sig is None or sig >= 40, f"Collegato al Wi-Fi «{wifi['ssid']}»" + (f", segnale {sig}%" if sig is not None else "")))
    else:
        rows.append((True, "Collegato alla rete"))
    weak = wifi.get("signal") is not None and wifi["signal"] < 40
    if internet_works():
        rows.append((True, "Internet risponde"))
        fixed = [t for ok, t in rows if ok and t.startswith(("Ho ", "Mi sono"))]
        head = ("Risolto: " + "; ".join(t[0].lower() + t[1:] for t in fixed) + ". Ora internet va."
                if fixed else "Internet funziona.")
        tip = (" Il segnale è debole: avvicinati al router o metti il PC più in alto." if weak else
               "" if fixed else " Se un sito non si apre, il problema è di quel sito o del programma: prova a riavviare il browser.")
        return reply(head + tip, checks(rows), kind="warn" if weak else "ok")
    router_ok = ping(gw[0])
    rows.append((router_ok, "Il router risponde" if router_ok else "Il router non risponde"))
    if not router_ok and weak:
        return reply("Il PC è collegato al Wi-Fi ma il segnale è troppo debole e il router non risponde. Avvicinati al "
                     "router; se sei vicino, spegnilo per 30 secondi e riaccendilo.", checks(rows), wifi_btns, kind="warn")
    if can_reach() and not names_work():
        flush_dns()
        rows.append((True, "Ho svuotato la memoria dei nomi dei siti (DNS)"))
        if internet_works():
            return reply("Risolto: il PC non trovava gli indirizzi dei siti. Ho svuotato la memoria dei nomi (DNS) "
                         "e ora internet va.", checks(rows), kind="ok")
        return reply("Il PC raggiunge internet ma non trova gli indirizzi dei siti (DNS). Riavvia il router; se non "
                     "basta, lo strumento di Windows qui sotto lo ripara.", checks(rows),
                     {"type": "buttons", "buttons": [settings_btn("Risoluzione problemi di rete", "network")]},
                     kind="warn")
    rows.append((False, "Internet non risponde"))
    return reply("Il PC è collegato al router, ma il router non va su internet. Spegni il modem/router, aspetta 30 "
                 "secondi e riaccendilo; se ancora niente, il problema è della linea: chiama il tuo gestore.",
                 checks(rows),
                 {"type": "buttons", "buttons": [settings_btn("Risoluzione problemi di rete", "network")]}, kind="warn")


def join_a_network(rows: list) -> dict | None:
    """The PC is on no network: switch on what is off and join a network it knows. A reply when it cannot."""
    wifi_btns = {"type": "buttons", "buttons": [settings_btn("Scegli la rete Wi-Fi", "wifi"),
                                                settings_btn("Modalità aereo", "airplane")]}
    cards = adapters()
    for card in cards:
        if card["status"] == "Disabled" and (card["wifi"] or card["wired"]):
            what = "del Wi-Fi" if card["wifi"] else "di rete"
            if enable_adapter(card["name"]):
                rows.append((True, f"Ho riattivato la scheda {what} (era disattivata)"))
            else:
                rows.append((False, f"La scheda {what} è disattivata"))
                return reply(f"La scheda {what} di questo PC è disattivata e non sono riuscito a riaccenderla (serve il "
                             "permesso di amministratore). Aprila qui sotto e premi «Attiva».", checks(rows),
                             {"type": "buttons", "buttons": [settings_btn("Schede di rete", "adapters")]}, kind="warn")
    wifi = wifi_details()
    airplane = airplane_mode()
    if airplane:
        rows.append((False, "La modalità aereo è attiva"))
    if wifi.get("present") and not wifi.get("radio_on"):
        if wifi.get("hardware_off"):
            rows.append((False, "Il Wi-Fi è spento dal tasto del PC"))
            return reply("Il Wi-Fi è spento dal tasto del portatile: premi il tasto con l'antenna (spesso Fn + F2, F5 o "
                         "F12) o l'interruttore sul lato, poi riprova.", checks(rows), wifi_btns, kind="warn")
        if turn_wifi_on():
            rows.append((True, "Ho riacceso il Wi-Fi (era spento)"))
            wait_for_network(15)
        else:
            rows.append((False, "Il Wi-Fi è spento"))
            return reply("Il Wi-Fi è spento e Windows non mi lascia riaccenderlo. Premi l'icona del Wi-Fi in basso a "
                         "destra (vicino all'orologio) e accendilo" + (", poi togli la modalità aereo." if airplane else "."),
                         checks(rows), wifi_btns, kind="warn")
    elif airplane and not wifi.get("present"):
        return reply("La modalità aereo è attiva: per questo il PC non va su internet. Toglila qui sotto.",
                     checks(rows), wifi_btns, kind="warn")
    if gateways():
        return None
    wifi = wifi_details()
    if wifi.get("present") and wifi.get("radio_on") and not wifi.get("connected"):
        known = known_networks_in_range()
        for name in known[:2]:
            if connect_wifi(name) and wait_for_network(15):
                rows.append((True, f"Mi sono ricollegato al Wi-Fi «{name}»"))
                return None
        rows.append((False, "Il Wi-Fi è acceso ma non è collegato a nessuna rete"))
        if known:
            return reply(f"Ho provato a collegarmi a «{known[0]}» ma non risponde. Spegni il router per 30 secondi e "
                         "riaccendilo, poi scegli la rete qui sotto.", checks(rows), wifi_btns, kind="warn")
        return reply("Il Wi-Fi è acceso ma non vedo nessuna rete che il PC conosce. Scegli la tua rete qui sotto e "
                     "scrivi la password (è sotto il router). Se la tua rete non c'è, il router è spento.",
                     checks(rows), wifi_btns, kind="warn")
    plugged = cable_plugged(cards or None)
    if plugged is False and not wifi.get("present"):
        rows.append((False, "Il cavo di rete è scollegato"))
        return reply("Il cavo di rete non è collegato: controlla che sia ben inserito nel PC e nel router (deve fare "
                     "«clic») e che le lucine vicino alla presa siano accese.", checks(rows), kind="warn")
    if network_state()["apipa"]:
        renew_address()
        if wait_for_network(8):
            rows.append((True, "Ho chiesto un nuovo indirizzo al router"))
            return None
        rows.append((False, "Il router non dà un indirizzo al PC"))
        return reply("Il PC è collegato, ma il router non gli dà un indirizzo. Spegni il router (o il modem) per "
                     "30 secondi e riaccendilo: quasi sempre basta.", checks(rows),
                     {"type": "buttons", "buttons": [settings_btn("Risoluzione problemi di rete", "network")]},
                     kind="warn")
    return None


# ---- «accendi il Wi-Fi», «spegni il Wi-Fi» (they were the Assistant's _do_wifi_on/_do_wifi_off) ---------


def wifi_on(core) -> dict:
    wifi = wifi_details()
    if wifi.get("connected") and gateways():
        return reply(f"Il Wi-Fi è già acceso e collegato a «{wifi['ssid']}».", kind="ok")
    return fix_internet(core)  # switches it on, joins a known network, says how it went


def wifi_off(core) -> dict:
    done = fixit.set_radio("wifi", False)
    if done is None:
        return reply("Questo PC non ha il Wi-Fi.", kind="info")
    if done:
        return reply("Ho spento il Wi-Fi. Per riaccenderlo dimmi «accendi il Wi-Fi».", kind="ok")
    return reply("Windows non mi lascia spegnere il Wi-Fi: fallo dall'icona della rete in basso a destra.",
                 {"type": "buttons", "buttons": [settings_btn("Wi-Fi", "wifi")]}, kind="warn")


# ---- the network, the router, the names of the sites (Windows calls, no administrator rights) ------------


def network_state() -> dict:
    """What the PC knows about its connection: adapters with an address, Wi-Fi name and signal."""
    import psutil

    stats, addrs = psutil.net_if_stats(), psutil.net_if_addrs()
    up, apipa = [], []
    for name, st in stats.items():
        if not st.isup or re.search(r"loopback|vethernet|virtual|vmware|hyper-v|bluetooth|tap|vpn", name, re.I):
            continue
        for a in addrs.get(name, []):
            if a.family == socket.AF_INET and not a.address.startswith("127."):
                (apipa if a.address.startswith("169.254.") else up).append(name)
    wifi = {}
    if fixit.IS_WINDOWS:
        out = fixit._run(["netsh", "wlan", "show", "interfaces"])
        ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
        signal = re.search(r"(\d{1,3})\s*%", out)
        if ssid:
            wifi = {"ssid": ssid.group(1).strip(), "signal": int(signal.group(1)) if signal else None}
    return {"up": sorted(set(up)), "apipa": sorted(set(apipa) - set(up)), "wifi": wifi}


def gateways() -> list[str]:
    """The routers the PC can send to (its default gateways): none means it is not on any network."""
    if not fixit.IS_WINDOWS:
        return []
    out, found = fixit._run(["ipconfig"]).splitlines(), []
    for i, line in enumerate(out):
        if "gateway" not in line.lower():
            continue
        rest = [line] + [ln for ln in out[i + 1:i + 3] if ln.startswith(" " * 20) and ":" not in ln.split("%")[0][:30]]
        for chunk in rest:
            for ip in re.findall(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", chunk):
                if ip != "0.0.0.0":
                    found.append(ip)
    return sorted(set(found))


def wifi_details() -> dict:
    """What Windows says about the Wi-Fi: {"present", "radio_on", "hardware_off", "connected", "ssid", "signal"}."""
    if not fixit.IS_WINDOWS:
        return {"present": False}
    out = fixit._run(["netsh", "wlan", "show", "interfaces"])
    if not re.search(r"^\s*(?:Name|Nome)\s*:", out, re.M):
        return {"present": False}  # no Wi-Fi card, or the WLAN service is off
    low = out.lower()
    software_off = bool(re.search(r"software\s*(?:off|disattivat\w*|spent\w*|disabilitat\w*)", low))
    hardware_off = bool(re.search(r"hardware\s*(?:off|disattivat\w*|spent\w*|disabilitat\w*)", low))
    ssid = re.search(r"^\s*SSID\s*:\s*(.+)$", out, re.M)
    signal = re.search(r"(\d{1,3})\s*%", out)
    return {"present": True, "radio_on": not (software_off or hardware_off), "hardware_off": hardware_off,
            "connected": bool(ssid), "ssid": ssid.group(1).strip() if ssid else "",
            "signal": int(signal.group(1)) if signal and ssid else None}


def airplane_mode() -> bool:
    if not fixit.IS_WINDOWS:
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\RadioManagement\SystemRadioState") as k:
            return int(winreg.QueryValueEx(k, "")[0]) == 1
    except OSError:
        return False


def turn_wifi_on() -> bool:
    return bool(fixit.set_radio("wifi", True))


def known_networks_in_range() -> list[str]:
    """Wi-Fi networks this PC has used before and can see now (it can join them without a password)."""
    if not fixit.IS_WINDOWS:
        return []
    profiles = set(re.findall(r"^\s+[^:\n]*(?:Profile|Profilo)[^:\n]*:\s*(.+?)\s*$", fixit._run(["netsh", "wlan", "show", "profiles"]), re.M))
    visible = re.findall(r"^SSID\s+\d+\s*:\s*(.+?)\s*$", fixit._run(["netsh", "wlan", "show", "networks"]), re.M)
    return [s for s in visible if s in profiles]


def connect_wifi(name: str) -> bool:
    return fixit.IS_WINDOWS and bool(fixit._run(["netsh", "wlan", "connect", f"name={name}"]))


def wait_for_network(seconds: float = 12.0) -> bool:
    import time as _time

    end = _time.time() + seconds
    while _time.time() < end:
        if gateways():
            return True
        _time.sleep(1)
    return False


def adapters() -> list[dict]:
    """The real network cards (no virtual ones): [{"name", "status", "wifi", "wired"}]. Status is Windows' own
    word in English whatever the language: Up, Disconnected, Disabled, Not Present."""
    if not fixit.IS_WINDOWS:
        return []
    import json

    out = fixit._ps("Get-NetAdapter -Physical | Select-Object Name,Status,PhysicalMediaType,InterfaceDescription | "
              "ConvertTo-Json -Compress")
    try:
        rows = json.loads(out) if out.strip() else []
    except ValueError:
        return []
    found = []
    for r in rows if isinstance(rows, list) else [rows]:
        kind = f"{r.get('PhysicalMediaType') or ''} {r.get('InterfaceDescription') or ''}"
        if re.search(r"bluetooth", kind, re.I):
            continue
        wifi = bool(re.search(r"802\.11|wireless|wi-?fi|wlan", kind, re.I))
        found.append({"name": r.get("Name") or "", "status": str(r.get("Status") or ""), "wifi": wifi,
                      "wired": not wifi and bool(re.search(r"802\.3|ethernet|gbe|lan", kind, re.I))})
    return found


def enable_adapter(name: str) -> bool:
    """Switch a disabled network card back on. It needs the administrator: Windows asks the person for it."""
    if not fixit.IS_WINDOWS or not re.fullmatch(r"[\w\- .()#]+", name):
        return False
    cmd = f"Enable-NetAdapter -Name '{name}' -Confirm:$false"
    fixit._ps(cmd)
    if any(a["name"] == name and a["status"] != "Disabled" for a in adapters()):
        return True
    fixit._ps(f"Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList '-NoProfile','-Command',\"{cmd}\"",
        timeout=90)
    return any(a["name"] == name and a["status"] != "Disabled" for a in adapters())


def cable_plugged(cards: list[dict] | None = None) -> bool | None:
    """Is a network cable in? None when the PC has no cable port, or none of them is switched on."""
    wired = [a for a in (adapters() if cards is None else cards) if a["wired"] and a["status"] != "Disabled"]
    if not wired:
        return None
    return any(a["status"] == "Up" for a in wired)


def ping(host: str) -> bool:
    if not fixit.IS_WINDOWS or not re.fullmatch(r"[\d.]+", host):
        return False
    try:
        return subprocess.run(["ping", "-n", "2", "-w", "1000", host], capture_output=True, timeout=8,
                              creationflags=fixit.NO_WINDOW).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def can_reach(host: str = "1.1.1.1", port: int = 443, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def names_work() -> bool:
    """Do site names turn into addresses (DNS)?"""
    try:
        socket.getaddrinfo("www.msftconnecttest.com", 80)
        return True
    except OSError:
        return False


def internet_works(timeout: float = 4.0) -> bool:
    """The page Windows itself uses to know if it is online."""
    try:
        with urllib.request.urlopen("http://www.msftconnecttest.com/connecttest.txt", timeout=timeout) as r:
            return b"Microsoft Connect Test" in r.read(200)
    except Exception:
        return False


def flush_dns() -> bool:
    return fixit.IS_WINDOWS and bool(fixit._run(["ipconfig", "/flushdns"]))


def renew_address() -> None:
    if fixit.IS_WINDOWS:
        fixit._run(["ipconfig", "/renew"], timeout=30)
