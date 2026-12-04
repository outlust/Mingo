import ipaddress
import logging
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from mingo.core.config import IS_WINDOWS

log = logging.getLogger(__name__)

BRANDS = {
    "poste": {"poste.it", "posteitaliane.it", "postepay.it"},
    "posteitaliane": {"poste.it", "posteitaliane.it"},
    "postepay": {"postepay.it", "poste.it"},
    "intesasanpaolo": {"intesasanpaolo.com", "intesasanpaolo.it"},
    "unicredit": {"unicredit.it", "unicredit.eu", "unicreditgroup.eu"},
    "bancobpm": {"bancobpm.it"},
    "bper": {"bper.it"},
    "fineco": {"finecobank.com", "fineco.it"},
    "mediolanum": {"bancamediolanum.it"},
    "nexi": {"nexi.it"},
    "satispay": {"satispay.com"},
    "revolut": {"revolut.com"},
    "inps": {"inps.it"},
    "agenziaentrate": {"agenziaentrate.gov.it", "agenziaentrateriscossione.gov.it"},
    "spid": {"spid.gov.it"},
    "amazon": {"amazon.it", "amazon.com", "amazon.de", "amazon.fr", "amazon.es", "amazon.co.uk", "amazonaws.com"},
    "paypal": {"paypal.com", "paypal.it", "paypal.me"},
    "apple": {"apple.com", "icloud.com"},
    "icloud": {"icloud.com", "apple.com"},
    "microsoft": {"microsoft.com", "live.com", "office.com", "microsoftonline.com", "outlook.com"},
    "outlook": {"outlook.com", "live.com", "office.com"},
    "office": {"office.com", "microsoft.com"},
    "google": {"google.com", "google.it", "gmail.com", "youtube.com"},
    "gmail": {"gmail.com", "google.com"},
    "netflix": {"netflix.com"},
    "spotify": {"spotify.com"},
    "facebook": {"facebook.com", "fb.com"},
    "instagram": {"instagram.com"},
    "whatsapp": {"whatsapp.com", "whatsapp.net"},
    "dhl": {"dhl.com", "dhl.it"},
    "bartolini": {"brt.it"},
    "brt": {"brt.it"},
    "gls": {"gls-italy.com", "gls-group.eu", "gls-group.com"},
    "sda": {"sda.it"},
    "fedex": {"fedex.com"},
    "ups": {"ups.com"},
    "enel": {"enel.it", "enel.com"},
    "tim": {"tim.it", "telecomitalia.it"},
    "vodafone": {"vodafone.it", "vodafone.com"},
    "windtre": {"windtre.it"},
    "iliad": {"iliad.it"},
    "aruba": {"aruba.it"},
    "libero": {"libero.it"},
    "ebay": {"ebay.it", "ebay.com"},
}

SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "cutt.ly", "is.gd", "rb.gy", "shorturl.at", "ow.ly", "tiny.cc", "s.id", "rebrand.ly"}
RISKY_TLDS = {"zip", "mov", "top", "xyz", "click", "country", "kim", "work", "rest", "cam", "gq", "tk", "ml", "cf", "ga", "buzz", "lol"}
MULTI_SUFFIXES = {"gov.it", "co.uk", "com.au", "co.jp", "com.br", "org.uk", "ac.uk", "edu.it"}

RISKY_EXT = {
    ".exe", ".msi", ".scr", ".bat", ".cmd", ".com", ".pif", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
    ".ps1", ".hta", ".jar", ".lnk", ".iso", ".img", ".vhd", ".cpl", ".reg", ".msix", ".appx",
    ".url", ".chm", ".one", ".xll", ".scf", ".msc", ".settingcontent-ms", ".appref-ms", ".vhdx", ".inf", ".sct",
    ".wsc", ".py", ".pyw",
}
MACRO_EXT = {".docm", ".xlsm", ".pptm"}
DOC_LOOKING = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".jpg", ".jpeg", ".png", ".txt", ".mp4", ".mp3", ".zip"}
# Formats people open without thinking: if the bytes are something else, it matters (mingo/tools/inspector.py)
BYTES_CHECKED = DOC_LOOKING | {".pptx", ".odt", ".ods", ".odp", ".rtf", ".gif", ".bmp", ".webp", ".heic", ".rar",
                               ".7z", ".wav", ".mov", ".avi", ".csv"}

HOMOGLYPHS = str.maketrans({
    "0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "|": "l", "!": "i",
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j",
    "ԁ": "d", "һ": "h", "ӏ": "l", "ѕ": "s", "ɡ": "g", "ν": "v", "ο": "o", "α": "a",
})


def skeleton(label: str) -> str:
    s = label.lower().translate(HOMOGLYPHS)
    for a, b in (("rn", "m"), ("vv", "w"), ("cl", "d")):
        s = s.replace(a, b)
    return s.replace("-", "").replace("_", "")


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


OFFICIAL_DOMAINS = {d for doms in BRANDS.values() for d in doms} | {
    "googleusercontent.com", "gstatic.com", "googleapis.com", "ggpht.com", "youtu.be", "googledrive.com",
    "windows.net", "windows.com", "bing.com", "msn.com", "sharepoint.com", "skype.com", "azure.com",
    "fbcdn.net", "cdninstagram.com", "apple-cloudkit.com", "mzstatic.com", "paypalobjects.com",
    "media-amazon.com", "ssl-images-amazon.com", "amazon.eu", "primevideo.com", "nflxext.com", "scdn.co",
}
SCAM_WORDS = (
    "login", "secure", "sicur", "verifica", "verify", "account", "support", "assistenza", "servizi",
    "conto", "aggiorna", "update", "rimborso", "refund", "pagament", "consegna", "pacco", "track",
    "help", "bonus", "premio", "sblocca", "unlock", "notifica", "avviso", "clienti", "accesso", "web",
)


def imitated_brand(domain: str, full_host: str) -> str | None:
    main_label = domain.split(".")[0]
    tokens = [t for t in re.split(r"[-_]", main_label) if t]
    sk = skeleton(main_label)
    sub_labels = full_host[: -len(domain)].strip(".").split(".") if full_host != domain else []
    for brand in BRANDS:
        if sk == brand or any(skeleton(t) == brand for t in tokens):
            return brand
        if len(brand) >= 6 and (levenshtein(sk, brand) <= 1 or any(levenshtein(skeleton(t), brand) <= 1 for t in tokens if len(t) >= 5)):
            return brand
        if len(brand) >= 4 and brand in sk and any(w in sk for w in SCAM_WORDS):
            return brand
        if len(brand) >= 4 and any(skeleton(s) == brand for s in sub_labels):
            return brand
    return None


def registrable_domain(host: str) -> str:
    parts = host.strip(".").split(".")
    if len(parts) >= 3 and ".".join(parts[-2:]) in MULTI_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def _decode_host(host: str) -> tuple[str, bool]:
    if "xn--" in host:
        try:
            return host.encode("ascii").decode("idna"), True
        except UnicodeError:
            return host, True
    return host, any(ord(c) > 127 for c in host)


def check_url(url: str) -> dict:
    raw = url.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", raw, re.I):
        raw = "http://" + raw
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower()
    reasons: list[tuple[int, str]] = []
    brand_match = None

    if not host:
        return {"url": url, "level": "pericolo", "score": 100, "host": "", "reasons": ["Questo indirizzo non è valido."]}

    decoded, exotic = _decode_host(host)
    if exotic:
        reasons.append((40, "L'indirizzo usa lettere di alfabeti diversi che sembrano normali: trucco tipico dei siti falsi."))

    try:
        ipaddress.ip_address(host)
        reasons.append((35, "Il sito è un numero (indirizzo IP) invece di un nome: i siti seri non lo fanno."))
        is_ip = True
    except ValueError:
        is_ip = False

    if "@" in parts.netloc:
        reasons.append((40, "L'indirizzo contiene «@»: serve a nascondere il vero sito dietro un nome finto."))

    domain = registrable_domain(decoded) if not is_ip else host
    if domain in SHORTENERS:
        reasons.append((15, "È un link accorciato: non si vede dove porta davvero."))

    tld = domain.rsplit(".", 1)[-1] if "." in domain else ""
    if tld in RISKY_TLDS:
        reasons.append((20, f"Il sito finisce con «.{tld}», un'estensione molto usata dalle truffe."))

    if not is_ip and domain not in OFFICIAL_DOMAINS:
        brand_match = imitated_brand(domain, decoded)
        if brand_match:
            real = sorted(BRANDS[brand_match])[0]
            reasons.append((70, f"Sembra il sito di {brand_match.capitalize()}, ma non lo è: quello vero è {real}, questo è {domain}."))

    if decoded.count(".") >= 4:
        reasons.append((10, "L'indirizzo ha tantissimi pezzi separati da punti: spesso serve a confondere."))
    if len(host) > 50:
        reasons.append((10, "Il nome del sito è lunghissimo: sospetto."))
    if parts.scheme == "http" and re.search(r"login|accedi|password|verifica|conto|pagamento|carta", raw, re.I):
        reasons.append((25, "Chiede dati personali ma la connessione non è protetta (manca https)."))

    path_ext = os.path.splitext(parts.path)[1].lower()
    if path_ext in RISKY_EXT:
        reasons.append((30, f"Il link scarica direttamente un file «{path_ext}» che può installare programmi."))

    score = min(100, sum(s for s, _ in reasons))
    level = "pericolo" if score >= 60 else "attenzione" if score >= 20 else "sicuro"
    texts = [t for _, t in reasons] or ["Non ho trovato segnali di truffa in questo indirizzo."]
    return {"url": url, "host": host, "domain": domain, "level": level, "score": score, "reasons": texts, "brand": brand_match}


def zone_identifier(path: Path) -> dict:
    """Windows records where every downloaded file came from (Mark of the Web)."""
    if not IS_WINDOWS:
        return {}
    try:
        with open(f"{path}:Zone.Identifier", "r", encoding="utf-8", errors="ignore") as f:
            data = f.read()
    except OSError:
        return {}
    info = {}
    for line in data.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            info[k.strip()] = v.strip()
    return info


def check_file(path: Path) -> dict:
    name = path.name
    lower = name.lower()
    ext = path.suffix.lower()
    reasons: list[tuple[int, str]] = []

    stem_ext = Path(path.stem).suffix.lower()
    if ext in RISKY_EXT and stem_ext in DOC_LOOKING:
        reasons.append((80, f"Il nome finge di essere un «{stem_ext}» ma in realtà è un programma «{ext}». È un trucco classico dei virus."))
    elif ext in RISKY_EXT:
        reasons.append((25, f"È un file «{ext}»: può installare o eseguire programmi. Aprilo solo se sai da dove arriva."))
    if ext in MACRO_EXT:
        reasons.append((30, "È un documento con macro: se ti chiede di «abilitare il contenuto», non farlo."))
    if re.search(r"\s{5,}", name) or "\u202e" in name:
        reasons.append((60, "Il nome del file contiene spazi o caratteri nascosti per ingannare."))
    if re.search(r"crack|keygen|patch|activator|free.?download|kms", lower):
        reasons.append((40, "Il nome fa pensare a programmi «craccati»: sono la fonte più comune di virus."))

    # What the bytes say, only for files that look like a document, a photo or an archive: measured on 3 849 real
    # files, code and settings files (.java, .py, .yml…) are often «text of another kind», and a .tmp that is an
    # installer is normal. Those are not warnings.
    if ext in BYTES_CHECKED:
        try:
            from mingo.tools.inspector import inspect_packet
            pkt = inspect_packet(path)
        except Exception:
            log.warning("the inspector could not read %s", path.name, exc_info=True)
            pkt = None
        if pkt is not None and pkt.estensione_incoerente:
            if pkt.pericoloso:
                reasons.append((90, f"Il file si chiama «{ext}» ma in realtà è un programma ({pkt.descrizione}): "
                                    "è un trucco dei virus, non aprirlo."))
            elif not (pkt.mime or "").startswith(("text/", "application/json")):  # text of another kind: harmless
                reasons.append((35, f"Il file si chiama «{ext}» ma dentro c'è altro ({pkt.descrizione})."))

    origin = zone_identifier(path)
    source = origin.get("HostUrl") or origin.get("ReferrerUrl")
    url_result = None
    if source and source.startswith(("http://", "https://")):
        url_result = check_url(source)
        if url_result["level"] != "sicuro":
            reasons.append((url_result["score"] // 2 + 10, f"Arriva da un sito sospetto ({url_result['domain']}): " + url_result["reasons"][0]))

    score = min(100, sum(s for s, _ in reasons))
    level = "pericolo" if score >= 60 else "attenzione" if score >= 20 else "sicuro"
    return {
        "path": str(path), "name": name, "level": level, "score": score,
        "reasons": [t for _, t in reasons] or ["Non vedo segnali di pericolo in questo file."],
        "source": source, "risky_type": ext in RISKY_EXT or ext in MACRO_EXT,
    }


def defender_path() -> Path | None:
    if not IS_WINDOWS:
        return None
    candidates = [Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"]
    platform = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows Defender" / "Platform"
    if platform.exists():
        candidates = sorted(platform.glob("*/MpCmdRun.exe"), reverse=True) + candidates
    return next((c for c in candidates if c.exists()), None)


def defender_scan(path: Path) -> dict:
    exe = defender_path()
    if not exe:
        return {"ok": False, "text": "Non trovo Windows Defender su questo PC."}
    try:
        proc = subprocess.run(
            [str(exe), "-Scan", "-ScanType", "3", "-File", str(path), "-DisableRemediation"],
            capture_output=True, text=True, timeout=300,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "text": f"Il controllo non è riuscito: {exc}"}
    if proc.returncode == 0:
        return {"ok": True, "threat": False, "text": "Windows Defender non ha trovato virus in questo file."}
    if proc.returncode == 2:
        return {"ok": True, "threat": True, "text": "Windows Defender ha trovato una minaccia in questo file! Non aprirlo."}
    return {"ok": False, "text": "Windows Defender non è riuscito a controllare il file (forse è disattivato o c'è un altro antivirus)."}


# ---- is this PC protected? Windows' own Security Center, asked in one go ----------------------------------

_STATUS_PS = r"""
$o = [ordered]@{}
try { $m = Get-MpComputerStatus -ErrorAction Stop
      $o.defender = @{ on = $m.AntivirusEnabled; realtime = $m.RealTimeProtectionEnabled;
                       days = $m.AntivirusSignatureAge; scan_days = $m.QuickScanAge } } catch { $o.defender = $null }
try { $o.antivirus = @(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct -ErrorAction Stop |
                       ForEach-Object { @{ name = $_.displayName; state = [int]$_.productState } }) } catch { $o.antivirus = @() }
try { $o.firewall = @(Get-NetFirewallProfile -ErrorAction Stop | ForEach-Object { @{ name = "$($_.Name)"; on = [bool]$_.Enabled } }) }
catch { $o.firewall = @() }
try { $o.uac = [int](Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' -ErrorAction Stop).EnableLUA }
catch { $o.uac = $null }
$o | ConvertTo-Json -Depth 4 -Compress
"""


def _product_on(state: int) -> bool:
    """Security Center's productState: the second byte says whether the antivirus is turned on."""
    return ((state >> 8) & 0xFF) in (0x10, 0x11)


def judge_status(data: dict) -> list[dict]:
    """[{"level": "ok"|"attenzione"|"pericolo", "text"}] in plain words, from what Windows says."""
    out = []
    others = [a for a in data.get("antivirus") or [] if "defender" not in str(a.get("name", "")).lower()]
    active_other = [a for a in others if _product_on(int(a.get("state") or 0))]
    d = data.get("defender")
    if active_other:
        out.append({"level": "ok", "text": f"Antivirus attivo: {active_other[0]['name']}."})
    elif d and d.get("on") and d.get("realtime"):
        days = d.get("days")
        if isinstance(days, int) and days > 7:
            out.append({"level": "attenzione", "text": f"Windows Defender è acceso ma non si aggiorna da {days} giorni: "
                                                       "apri Windows Update."})
        else:
            out.append({"level": "ok", "text": "Windows Defender è acceso e aggiornato."})
    elif d is not None:
        out.append({"level": "pericolo", "text": "La protezione antivirus in tempo reale è SPENTA: riaccendila da "
                                                 "Sicurezza di Windows > Protezione da virus e minacce."})
    firewall = data.get("firewall") or []
    off = [f["name"] for f in firewall if not f.get("on")]
    if firewall:
        out.append({"level": "pericolo" if off else "ok",
                    "text": f"Firewall spento per le reti: {', '.join(off)}." if off else "Il firewall è acceso."})
    if data.get("uac") == 0:
        out.append({"level": "attenzione", "text": "Il controllo dell'account utente (UAC) è disattivato: i programmi "
                                                   "possono cambiare il PC senza chiederti niente."})
    return out


def pc_status() -> dict | None:
    """What Windows' Security Center says (antivirus, real-time protection, updates, firewall, UAC); None elsewhere."""
    if not IS_WINDOWS:
        return None
    try:
        proc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _STATUS_PS],
                              capture_output=True, text=True, timeout=40,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        import json

        return json.loads(proc.stdout.strip() or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


class DownloadGuard:
    """Watches the Downloads folder and warns about risky files as soon as they finish downloading."""

    def __init__(self, folder: Path, on_alert):
        self.folder = folder
        self.on_alert = on_alert
        self._observer = None
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def start(self) -> bool:
        if not self.folder.exists():
            return False
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except ImportError:
            return False
        guard = self

        class Handler(FileSystemEventHandler):
            def on_created(self, event):
                if not event.is_directory:
                    guard._schedule(Path(event.src_path))

            def on_moved(self, event):
                if not event.is_directory:
                    guard._schedule(Path(event.dest_path))

        self._observer = Observer()
        self._observer.schedule(Handler(), str(self.folder), recursive=False)
        self._observer.daemon = True
        self._observer.start()
        return True

    def stop(self) -> None:
        if self._observer:
            self._observer.stop()

    def ignore(self, paths: list[Path]) -> None:
        with self._lock:
            now = time.time()
            for p in paths:
                self._seen[str(p)] = now

    def _schedule(self, path: Path) -> None:
        if path.suffix.lower() in {".crdownload", ".part", ".tmp", ".partial", ".download"}:
            return
        with self._lock:
            if time.time() - self._seen.get(str(path), 0) < 30:
                return
            self._seen[str(path)] = time.time()
        threading.Thread(target=self._check_when_ready, args=(path,), daemon=True).start()

    def _check_when_ready(self, path: Path) -> None:
        last = -1
        for _ in range(60):
            try:
                size = path.stat().st_size
            except OSError:
                return
            if size == last:
                break
            last = size
            time.sleep(1)
        result = check_file(path)
        if result["level"] != "sicuro" or result["risky_type"]:
            self.on_alert(result)
