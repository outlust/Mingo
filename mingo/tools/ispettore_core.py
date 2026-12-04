"""Modulo di Packet Inspection per file e documenti (Python puro, zero dipendenze esterne).

Funziona su qualsiasi sistema operativo (Windows, Linux, macOS) senza richiedere
il comando unix `file`, `libmagic`, `pdftotext` o `tesseract`.

Funzionalità:
1. Sniffing dei Magic Bytes e signature binarie (PDF, PNG, JPG, ZIP, PE/EXE, ecc.)
2. Ispezione dei container incapsulati (DOCX, XLSX, PPTX, ODT, ODS, ODP, JAR, APK, EPUB dentro ZIP)
3. Ispezione PE Windows (EXE, DLL, SYS) e rilevamento masquerading / estensione incoerente
4. Sniffing del testo, encoding (UTF-8, UTF-16, Latin-1) e formati strutturati (XML, JSON, HTML, CSV)
5. Estrazione sicura del testo in Python standard (PDF con zlib stream parser, Office OpenXML, FatturePA)
6. Deep Content Inspection: identifica Fatture, Bollette, Ricevute, Cedolini anche se il file ha un nome generico
   o ingannevole (es. 'download.tmp', 'scan_123.pdf', 'allegato.dat')
7. Generazione di nomi file ordinati e puliti ('Fattura_Enel_2024-03-15_12345.pdf') e destinazione ideale.
"""
import io
import os
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---- TABELLA FIRME MAGIC BYTES (PACKET INSPECTION LAYER 1) ----

MAGIC_SIGNATURES: List[Tuple[bytes, int, str, str, str, str]] = [
    # (bytes_firme, offset, mime, estensione, categoria, descrizione)
    (b"%PDF-", 0, "application/pdf", "pdf", "Documenti", "Documento PDF"),
    (b"\x89PNG\r\n\x1a\n", 0, "image/png", "png", "Immagini", "Immagine PNG"),
    (b"\xff\xd8\xff", 0, "image/jpeg", "jpg", "Immagini", "Immagine JPEG"),
    (b"GIF87a", 0, "image/gif", "gif", "Immagini", "Immagine GIF (87a)"),
    (b"GIF89a", 0, "image/gif", "gif", "Immagini", "Immagine GIF (89a)"),
    (b"BM", 0, "image/bmp", "bmp", "Immagini", "Immagine BMP"),
    (b"\x00\x00\x01\x00", 0, "image/x-icon", "ico", "Immagini", "Icona Windows (ICO)"),
    (b"II*\x00", 0, "image/tiff", "tif", "Immagini", "Immagine TIFF (Intel)"),
    (b"MM\x00*", 0, "image/tiff", "tif", "Immagini", "Immagine TIFF (Motorola)"),
    (b"7z\xbc\xaf\x27\x1c", 0, "application/x-7z-compressed", "7z", "Archivi compressi", "Archivio 7-Zip"),
    (b"Rar!\x1a\x07\x00", 0, "application/x-rar-compressed", "rar", "Archivi compressi", "Archivio RAR (v4)"),
    (b"Rar!\x1a\x07\x01\x00", 0, "application/x-rar-compressed", "rar", "Archivi compressi", "Archivio RAR (v5)"),
    (b"\x1f\x8b", 0, "application/gzip", "gz", "Archivi compressi", "Archivio Gzip"),
    (b"BZh", 0, "application/x-bzip2", "bz2", "Archivi compressi", "Archivio Bzip2"),
    (b"\xfd7zXZ\x00", 0, "application/x-xz", "xz", "Archivi compressi", "Archivio XZ"),
    (b"SQLite format 3\x00", 0, "application/vnd.sqlite3", "sqlite", "Dati/Database", "Database SQLite 3"),
    (b"fLaC", 0, "audio/flac", "flac", "Musica", "Audio FLAC"),
    (b"OggS", 0, "audio/ogg", "ogg", "Musica", "Contenitore Ogg"),
    (b"ID3", 0, "audio/mpeg", "mp3", "Musica", "Audio MP3 con ID3v2"),
    (b"\x1a\x45\xdf\xa3", 0, "video/x-matroska", "mkv", "Video", "Video Matroska / WebM"),
    (b"\x7fELF", 0, "application/x-executable", "elf", "Eseguibili", "Eseguibile Linux ELF"),
    (b"\xca\xfe\xba\xbe", 0, "application/java-vm", "class", "Eseguibili", "Java Class bytecode"),
    (b"L\x00\x00\x00\x01\x14\x02\x00", 0, "application/x-ms-shortcut", "lnk", "Collegamenti", "Collegamento Windows (LNK)"),
]

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]

# Fornitori comuni per bollette e fatture in Italia
FORNITORI_NOTI = [
    # Energia & Gas
    ("Enel Energia", [r"\benel\b", r"\benel energia\b", r"\bservizio elettrico nazionale\b"]),
    ("Eni Plenitude", [r"\bplenitude\b", r"\beni plenitude\b", r"\beni gas e luce\b"]),
    ("A2A", [r"\ba2a\b", r"\ba2a energia\b"]),
    ("Hera", [r"\bhera comm\b", r"\bgruppo hera\b", r"\bhera\b"]),
    ("Iren", [r"\biren\b", r"\biren luce gas\b", r"\biren mercato\b"]),
    ("Edison", [r"\bedison\b", r"\bedison energia\b"]),
    ("Sorgenia", [r"\bsorgenia\b"]),
    ("Acea", [r"\bacea\b", r"\bacea energia\b"]),
    ("Illumia", [r"\billumia\b"]),
    ("NeN", [r"\bnen\b", r"\byada energia\b"]),
    # TLC & Internet
    ("TIM", [r"\btim\b", r"\btim s\.p\.a\b", r"\btelecom italia\b"]),
    ("Vodafone", [r"\bvodafone\b"]),
    ("WindTre", [r"\bwindtre\b", r"\bwind tre\b", r"\bwind\b"]),
    ("Iliad", [r"\biliad\b"]),
    ("Fastweb", [r"\bfastweb\b"]),
    ("PosteMobile", [r"\bpostemobile\b"]),
    ("Eolo", [r"\beolo\b"]),
    # Servizi & E-commerce
    ("Amazon", [r"\bamazon\b", r"\bamazon eu\b"]),
    ("Aruba", [r"\baruba\b", r"\baruba s\.p\.a\b", r"\baruba pec\b"]),
    ("Google", [r"\bgoogle\b", r"\bgoogle ireland\b", r"\bgoogle cloud\b"]),
    ("Microsoft", [r"\bmicrosoft\b", r"\bmicrosoft ireland\b"]),
    ("Apple", [r"\bapple\b", r"\bapple distribution\b"]),
    ("PayPal", [r"\bpaypal\b"]),
    ("Poste Italiane", [r"\bposte italiane\b", r"\bpostepay\b"]),
    ("Telepass", [r"\btelepass\b", r"\btelepass pay\b"]),
    ("Trenitalia", [r"\btrenitalia\b"]),
    ("Italo", [r"\bitalo\b", r"\bntv\b"]),
    ("Ryanair", [r"\bryanair\b"]),
    ("EasyJet", [r"\beasyjet\b"]),
    ("Lillapois", [r"\blillapois\b"]),
    ("Zalando", [r"\bzalando\b"]),
    ("MediaWorld", [r"\bmediaworld\b", r"\bmediamarket\b"]),
    ("Unieuro", [r"\bunieuro\b"]),
    ("Leroy Merlin", [r"\bleroy merlin\b"]),
    ("IKEA", [r"\bikea\b"]),
]


class FileInfo:
    """Risultato dell'ispezione binaria e a pacchetti del file."""

    def __init__(
        self,
        mime: str,
        estensione: str,
        categoria: str,
        descrizione: str,
        estensione_incoerente: bool = False,
        pericoloso: bool = False,
        dettagli: Optional[Dict[str, Any]] = None,
    ):
        self.mime = mime
        self.estensione = estensione
        self.categoria = categoria
        self.descrizione = descrizione
        self.estensione_incoerente = estensione_incoerente
        self.pericoloso = pericoloso
        self.dettagli = dettagli or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mime": self.mime,
            "estensione": self.estensione,
            "categoria": self.categoria,
            "descrizione": self.descrizione,
            "estensione_incoerente": self.estensione_incoerente,
            "pericoloso": self.pericoloso,
            "dettagli": self.dettagli,
        }


def is_probably_text(b: bytes) -> bool:
    """Verifica euristica packet inspection: se nei primi byte ci sono byte nulli è binario."""
    if not b:
        return True
    if b"\x00" in b:
        return False
    # Percentuale caratteri stampabili/spazi
    printable = sum(1 for byte in b if byte in (9, 10, 13) or 32 <= byte <= 126 or byte >= 160)
    return (printable / len(b)) >= 0.85


def inspect_riff(header: bytes) -> Optional[Tuple[str, str, str, str]]:
    """Ispezione del contenitore RIFF (WebP, WAV, AVI)."""
    if len(header) >= 12 and header[:4] == b"RIFF":
        tag = header[8:12]
        if tag == b"WEBP":
            return ("image/webp", "webp", "Immagini", "Immagine Google WebP")
        if tag == b"WAVE":
            return ("audio/wav", "wav", "Musica", "Audio WAV (PCM)")
        if tag == b"AVI ":
            return ("video/x-msvideo", "avi", "Video", "Video AVI")
    return None


def inspect_ftyp(header: bytes) -> Optional[Tuple[str, str, str, str]]:
    """Ispezione box ftyp ISO/IEC 14496-12 (MP4, MOV, HEIC, M4A)."""
    if len(header) >= 12 and header[4:8] == b"ftyp":
        major_brand = header[8:12]
        if major_brand in (b"heic", b"heix", b"mif1", b"msf1"):
            return ("image/heic", "heic", "Immagini", "Immagine HEIC/HEIF")
        if major_brand in (b"M4A ", b"M4B "):
            return ("audio/mp4", "m4a", "Musica", "Audio MPEG-4 (M4A)")
        if major_brand == b"qt  ":
            return ("video/quicktime", "mov", "Video", "Video Apple QuickTime (MOV)")
        return ("video/mp4", "mp4", "Video", f"Video MP4 (brand {major_brand.decode('ascii', errors='ignore')})")
    return None


def inspect_pe_executable(header: bytes, file_path: Optional[Path] = None) -> Optional[Tuple[str, str, str, str]]:
    """Deep inspection eseguibili Windows PE (MZ -> PE header offset)."""
    if len(header) < 64 or header[:2] != b"MZ":
        return None
    try:
        e_lfanew = struct.unpack_from("<I", header, 0x3C)[0]
    except struct.error:
        return None

    # Se abbiamo già abbastanza byte nel buffer iniziale
    pe_sig = b""
    if len(header) >= e_lfanew + 4:
        pe_sig = header[e_lfanew : e_lfanew + 4]
    elif file_path and file_path.exists():
        try:
            with open(file_path, "rb") as f:
                f.seek(e_lfanew)
                pe_sig = f.read(4)
        except OSError:
            pass

    if pe_sig == b"PE\x00\x00":
        # Verifichiamo se è DLL o EXE dai characteristics (offset e_lfanew + 22)
        is_dll = False
        try:
            if file_path and file_path.exists():
                with open(file_path, "rb") as f:
                    f.seek(e_lfanew + 22)
                    chars = struct.unpack("<H", f.read(2))[0]
                    is_dll = bool(chars & 0x2000)
        except Exception:
            pass

        if is_dll:
            return ("application/x-msdownload", "dll", "Eseguibili", "Libreria dinamica Windows PE (DLL)")
        return ("application/x-msdownload", "exe", "Programmi di installazione", "Eseguibile Windows PE (EXE)")
    return ("application/x-dosexec", "exe", "Programmi di installazione", "Eseguibile DOS MZ")


def inspect_zip_container(file_path_or_bytes: Any) -> Tuple[str, str, str, str, Dict[str, Any]]:
    """Encapsulation inspection: legge la tabella dei membri dello ZIP senza estrarre i file su disco."""
    try:
        z = zipfile.ZipFile(file_path_or_bytes)
    except Exception:
        return ("application/zip", "zip", "Archivi compressi", "Archivio ZIP danneggiato o incompleto", {})

    with z:
        names = set(z.namelist())
        num_items = len(names)
        details = {"membri": len(names), "cifrato": any(info.flag_bits & 1 for info in z.infolist())}

        # Controllo Formati Microsoft Office OpenXML
        if "[Content_Types].xml" in names:
            if any(n.startswith("word/") for n in names):
                return (
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "docx",
                    "Documenti",
                    "Documento Microsoft Word (DOCX)",
                    details,
                )
            if any(n.startswith("xl/") for n in names):
                return (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "xlsx",
                    "Fogli di calcolo",
                    "Foglio di calcolo Microsoft Excel (XLSX)",
                    details,
                )
            if any(n.startswith("ppt/") for n in names):
                return (
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                    "pptx",
                    "Presentazioni",
                    "Presentazione Microsoft PowerPoint (PPTX)",
                    details,
                )

        # Controllo Formati OpenDocument (LibreOffice / OpenOffice)
        if "mimetype" in names:
            try:
                mime_content = z.read("mimetype").decode("ascii", errors="ignore").strip()
                if "opendocument.text" in mime_content:
                    return ("application/vnd.oasis.opendocument.text", "odt", "Documenti", "Documento OpenDocument (ODT)", details)
                if "opendocument.spreadsheet" in mime_content:
                    return ("application/vnd.oasis.opendocument.spreadsheet", "ods", "Fogli di calcolo", "Foglio OpenDocument (ODS)", details)
                if "opendocument.presentation" in mime_content:
                    return ("application/vnd.oasis.opendocument.presentation", "odp", "Presentazioni", "Presentazione OpenDocument (ODP)", details)
                if "epub+zip" in mime_content:
                    return ("application/epub+zip", "epub", "Documenti", "Libro digitale EPUB", details)
            except Exception:
                pass

        # Controllo Java JAR / Android APK
        if "META-INF/MANIFEST.MF" in names:
            if "classes.dex" in names or "AndroidManifest.xml" in names:
                return ("application/vnd.android.package-archive", "apk", "Programmi di installazione", "Pacchetto Android (APK)", details)
            return ("application/java-archive", "jar", "Eseguibili", "Archivio Java (JAR)", details)

        return ("application/zip", "zip", "Archivi compressi", f"Archivio ZIP ({num_items} elementi)", details)


def inspect_text_payload(sample_bytes: bytes) -> Tuple[str, str, str, str]:
    """Ispezione del testo: XML, HTML, JSON, CSV, Python, Shell, ecc."""
    sample = ""
    for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
        try:
            sample = sample_bytes.decode(enc)
            break
        except UnicodeDecodeError:
            continue

    stripped = sample.strip()
    low = stripped.lower()

    # XML / FatturaPA
    if low.startswith("<?xml") or low.startswith("<") and ">" in low:
        if "fatturaelettronica" in low:
            return ("text/xml", "xml", "Documenti", "Fattura Elettronica XML (FatturaPA)")
        if "<!doctype html" in low or "<html" in low:
            return ("text/html", "html", "Documenti", "Pagina Web HTML")
        return ("text/xml", "xml", "Documenti", "Documento strutturato XML")

    # JSON
    if (stripped.startswith("{") and stripped.endswith("}")) or (stripped.startswith("[") and stripped.endswith("]")):
        return ("application/json", "json", "Documenti", "Dati strutturati JSON")

    # Script
    if stripped.startswith("#!"):
        if "python" in stripped.splitlines()[0]:
            return ("text/x-python", "py", "Codice", "Script Python")
        return ("text/x-shellscript", "sh", "Codice", "Script di shell")

    if re.search(r"\b(import sys|import os|def |class )\b", sample):
        return ("text/x-python", "py", "Codice", "Codice sorgente Python")

    # CSV / TSV
    lines = [l for l in stripped.splitlines()[:5] if l.strip()]
    if len(lines) >= 2:
        for sep in (",", ";", "\t"):
            counts = [l.count(sep) for l in lines]
            if counts[0] >= 2 and all(c == counts[0] for c in counts):
                ext = "tsv" if sep == "\t" else "csv"
                return (f"text/{ext}", ext, "Fogli di calcolo", f"Dati tabellari separati da '{sep}' ({ext.upper()})")

    # Markdown vs Plain text
    if re.search(r"^#{1,6}\s+|^\s*[-*]\s+|\*\*|\b\[.*?\]\(.*?\)", sample, re.M):
        return ("text/markdown", "md", "Documenti", "Documento Markdown")

    return ("text/plain", "txt", "Documenti", "File di testo semplice")


def inspect_packet(file_path: Path) -> FileInfo:
    """Esegue la packet inspection completa di un file:
    1. Legge l'header iniziale
    2. Riconosce i magic bytes
    3. Ispeziona container (ZIP/Office) o eseguibili PE
    4. Analizza l'eventuale payload testuale
    5. Confronta il formato reale con l'estensione dichiarata sul disco
    """
    path = Path(file_path)
    nome = path.name
    ext_disco = path.suffix.lstrip(".").lower()

    if not path.exists():
        return FileInfo("inode/unknown", ext_disco, "Sconosciuti", "File non trovato")

    try:
        size = path.stat().st_size
    except OSError as e:
        return FileInfo("inode/unknown", ext_disco, "Sconosciuti", f"Errore lettura: {e}")

    if size == 0:
        return FileInfo("application/x-empty", ext_disco, "Documenti", "File vuoto (0 byte)")

    # Legge i primi 8192 byte (la finestra di ispezione del pacchetto)
    header = b""
    try:
        with open(path, "rb") as f:
            header = f.read(8192)
    except OSError as e:
        return FileInfo("inode/unknown", ext_disco, "Sconosciuti", f"Non leggibile: {e}")

    # 1. Controllo Magic Signatures fisse
    for sig, offset, mime, ext, cat, desc in MAGIC_SIGNATURES:
        if len(header) >= offset + len(sig) and header[offset : offset + len(sig)] == sig:
            incoerente = bool(ext_disco and ext_disco != ext and not (ext_disco in ("jpeg", "jpg") and ext in ("jpeg", "jpg")))
            return FileInfo(mime, ext, cat, desc, incoerente, pericoloso=(cat == "Eseguibili"))

    # 2. Controllo RIFF (WebP, WAV, AVI)
    riff_res = inspect_riff(header)
    if riff_res:
        mime, ext, cat, desc = riff_res
        return FileInfo(mime, ext, cat, desc, estensione_incoerente=bool(ext_disco and ext_disco != ext))

    # 3. Controllo ftyp (MP4, MOV, HEIC, M4A)
    ftyp_res = inspect_ftyp(header)
    if ftyp_res:
        mime, ext, cat, desc = ftyp_res
        return FileInfo(mime, ext, cat, desc, estensione_incoerente=bool(ext_disco and ext_disco != ext))

    # 4. Controllo PE Windows (EXE / DLL)
    pe_res = inspect_pe_executable(header, path)
    if pe_res:
        mime, ext, cat, desc = pe_res
        incoerente = bool(ext_disco and ext_disco not in ("exe", "dll", "msi", "sys", "scr", "com"))
        return FileInfo(mime, ext, cat, desc, estensione_incoerente=incoerente, pericoloso=True)

    # 5. Controllo ISO 9660 (offset 32768)
    if size >= 32768 + 6:
        try:
            with open(path, "rb") as f:
                f.seek(32768)
                iso_id = f.read(6)
                if iso_id == b"\x01CD001" or iso_id == b"CD001\x01":
                    return FileInfo(
                        "application/x-iso9660-image", "iso", "Immagini disco", "Immagine disco ISO 9660",
                        estensione_incoerente=bool(ext_disco and ext_disco not in ("iso", "img"))
                    )
        except OSError:
            pass

    # 6. Controllo ZIP / Office OpenXML / OpenDocument
    if header.startswith(b"PK\x03\x04") or header.startswith(b"PK\x05\x06"):
        mime, ext, cat, desc, dett = inspect_zip_container(path)
        incoerente = bool(ext_disco and ext_disco != ext)
        return FileInfo(mime, ext, cat, desc, estensione_incoerente=incoerente, dettagli=dett)

    # 7. Ispezione Testo & Documenti strutturati
    if is_probably_text(header):
        mime, ext, cat, desc = inspect_text_payload(header)
        incoerente = bool(ext_disco and ext_disco != ext and ext_disco not in ("txt", "log", "ini", "conf", "csv", "tsv", "json", "xml", "html", "md"))
        return FileInfo(mime, ext, cat, desc, estensione_incoerente=incoerente)

    # 8. Binario generico sconosciuto
    return FileInfo("application/octet-stream", ext_disco or "bin", "Altro", "File binario generico")


# ---- ESTRAZIONE DEL TESTO NATIVA IN PYTHON STANDARD ----

def extract_text_from_pdf_stream(pdf_path: Path, max_chars: int = 4000) -> str:
    """Estrae testo da PDF in Python puro decodificando gli stream FlateDecode con zlib.
    Funziona con le fatture, bollette e documenti testuali standard senza pdftotext.
    """
    extracted_chunks: List[str] = []
    total_len = 0

    try:
        with open(pdf_path, "rb") as f:
            content = f.read(3 * 1024 * 1024)  # legge fino a 3MB
    except OSError:
        return ""

    # Cerca blocchi stream ... endstream
    stream_pattern = re.compile(rb"stream[\r\n]+(.*?)[\r\n]+endstream", re.DOTALL)
    for match in stream_pattern.finditer(content):
        raw_stream = match.group(1)
        data = None
        # Prova decompressione Flate (zlib)
        try:
            data = zlib.decompress(raw_stream)
        except Exception:
            try:
                # Alcuni PDF hanno header zlib leggermente diversi o raw deflate
                data = zlib.decompress(raw_stream, -15)
            except Exception:
                data = None

        if not data:
            data = raw_stream

        # Cerca blocchi di testo BT ... ET e operatori Tj, TJ, '
        text_ops = re.findall(rb"\((.*?)\)\s*Tj|\[(.*?)\]\s*TJ", data, re.DOTALL)
        if text_ops:
            for tj, t_arr in text_ops:
                if tj:
                    txt = tj.decode("latin-1", errors="ignore")
                    extracted_chunks.append(txt)
                    total_len += len(txt)
                elif t_arr:
                    pieces = re.findall(rb"\((.*?)\)", t_arr)
                    line = "".join(p.decode("latin-1", errors="ignore") for p in pieces)
                    extracted_chunks.append(line)
                    total_len += len(line)
                if total_len >= max_chars * 2:
                    break
        else:
            # Fallback: stream in chiaro / uncompressed
            matches = re.findall(rb"[a-zA-Z0-9\s.,:/\-_]{4,}", data)
            for m in matches:
                txt = m.decode("latin-1", errors="ignore").strip()
                if txt:
                    extracted_chunks.append(txt)
                    total_len += len(txt)
                if total_len >= max_chars * 2:
                    break

    # Pulisce e ricompone
    full_text = " ".join(extracted_chunks)
    # Pulizia caratteri di escape PDF comuni
    full_text = full_text.replace(r"\)", ")").replace(r"\(", "(").replace(r"\\", "\\")
    full_text = re.sub(r"\s+", " ", full_text).strip()
    return full_text[:max_chars]


def extract_text_native(file_path: Path, info: Optional[FileInfo] = None) -> str:
    """Estrae testo da qualsiasi file supportato usando solo la libreria standard di Python."""
    path = Path(file_path)
    if not info:
        info = inspect_packet(path)

    mime = info.mime
    ext = info.estensione

    try:
        # PDF
        if ext == "pdf" or mime == "application/pdf":
            # Prova prima pypdf se presente, altrimenti il nostro parser zlib puro
            try:
                import pypdf
                reader = pypdf.PdfReader(str(path))
                if not reader.is_encrypted:
                    t = " ".join(p.extract_text() or "" for p in reader.pages[:3])
                    if len(t.strip()) >= 30:
                        return re.sub(r"\s+", " ", t).strip()[:4000]
            except Exception:
                pass
            return extract_text_from_pdf_stream(path)

        # DOCX / PPTX / XLSX / ODT
        if ext in ("docx", "pptx", "xlsx", "odt", "ods", "odp") or mime.startswith("application/vnd.openxml"):
            chunks = []
            with zipfile.ZipFile(path) as z:
                names = z.namelist()
                target_parts = []
                if ext == "docx":
                    target_parts = ["word/document.xml"]
                elif ext == "xlsx":
                    target_parts = ["xl/sharedStrings.xml"]
                elif ext == "pptx":
                    target_parts = [n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)][:5]
                else:
                    target_parts = ["content.xml"]

                for part in target_parts:
                    if part in names:
                        raw_xml = z.read(part).decode("utf-8", errors="ignore")
                        cleaned = re.sub(r"<[^>]+>", " ", raw_xml)
                        chunks.append(cleaned)
            return re.sub(r"\s+", " ", " ".join(chunks)).strip()[:4000]

        # XML / HTML / Testo
        if mime.startswith("text/") or mime in ("application/json", "application/xml", "text/xml"):
            for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
                try:
                    with open(path, "r", encoding=enc, errors="strict") as f:
                        t = f.read(8000)
                    return re.sub(r"\s+", " ", t).strip()[:4000]
                except (UnicodeDecodeError, OSError):
                    continue
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                return re.sub(r"\s+", " ", f.read(8000)).strip()[:4000]

    except Exception:
        pass

    return ""


# ---- DEEP INSPECTION: RICONOSCIMENTO FATTURE, BOLLETTE E NOME BELLO ----

class SmartDocumentResult:
    """Risultato dell'ispezione semantica di documenti come fatture e bollette."""

    def __init__(
        self,
        tipo_documento: str,
        fornitore: Optional[str] = None,
        data_doc: Optional[str] = None,
        numero_doc: Optional[str] = None,
        totale: Optional[str] = None,
        categoria: str = "amministrazione",
        sottocartella: str = "",
        nome_ordinato: str = "",
        destinazione_proposta: str = "",
        affidabilita: str = "alta",
        motivo: str = "",
    ):
        self.tipo_documento = tipo_documento
        self.fornitore = fornitore
        self.data_doc = data_doc
        self.numero_doc = numero_doc
        self.totale = totale
        self.categoria = categoria
        self.sottocartella = sottocartella
        self.nome_ordinato = nome_ordinato
        self.destinazione_proposta = destinazione_proposta
        self.affidabilita = affidabilita
        self.motivo = motivo

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tipo_documento": self.tipo_documento,
            "fornitore": self.fornitore,
            "data_doc": self.data_doc,
            "numero_doc": self.numero_doc,
            "totale": self.totale,
            "categoria": self.categoria,
            "sottocartella": self.sottocartella,
            "nome_ordinato": self.nome_ordinato,
            "destinazione_proposta": self.destinazione_proposta,
            "affidabilita": self.affidabilita,
            "motivo": self.motivo,
        }


def sanitize_filename(name: str) -> str:
    """Pulisce un nome per renderlo valido e gradevole su Windows e Linux."""
    # Rimuove caratteri vietati Windows: \ / : * ? " < > |
    cleaned = re.sub(r'[\\/*?:"<>|]', "", name)
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned.strip("_.-")


def inspect_fattura_elettronica_xml(xml_content: str, ext: str = "xml") -> Optional[SmartDocumentResult]:
    """Ispezione strutturata di una Fattura Elettronica PA/B2B."""
    if "fatturaelettronica" not in xml_content.lower():
        return None

    fornitore = "Fornitore"
    data_doc = None
    numero_doc = None
    totale = None

    # Estrazione fornitore da CedentePrestatore
    m_den = re.search(r"<CedentePrestatore>.*?<Denominazione>(.*?)</Denominazione>", xml_content, re.DOTALL | re.I)
    if m_den:
        fornitore = m_den.group(1).strip()
    else:
        m_cognome = re.search(r"<CedentePrestatore>.*?<Cognome>(.*?)</Cognome>", xml_content, re.DOTALL | re.I)
        m_nome = re.search(r"<CedentePrestatore>.*?<Nome>(.*?)</Nome>", xml_content, re.DOTALL | re.I)
        if m_cognome:
            fornitore = f"{m_cognome.group(1)} {m_nome.group(1) if m_nome else ''}".strip()

    # Dati generali documento
    m_data = re.search(r"<DatiGeneraliDocumento>.*?<Data>(.*?)</Data>", xml_content, re.DOTALL | re.I)
    if m_data:
        data_doc = m_data.group(1).strip()

    m_num = re.search(r"<DatiGeneraliDocumento>.*?<Numero>(.*?)</Numero>", xml_content, re.DOTALL | re.I)
    if m_num:
        numero_doc = m_num.group(1).strip()

    m_tot = re.search(r"<ImportoTotaleDocumento>(.*?)</ImportoTotaleDocumento>", xml_content, re.I)
    if m_tot:
        totale = m_tot.group(1).strip()

    anno = data_doc[:4] if data_doc and len(data_doc) >= 4 else str(datetime.now().year)
    fornitore_clean = sanitize_filename(fornitore)
    num_clean = sanitize_filename(numero_doc) if numero_doc else ""

    parts = ["Fattura", fornitore_clean]
    if data_doc:
        parts.append(data_doc)
    if num_clean:
        parts.append(f"n{num_clean}")

    nome_bello = "_".join(parts) + f".{ext}"
    dest = f"~/Documents/amministrazione/Fatture/{anno}"

    return SmartDocumentResult(
        tipo_documento="Fattura Elettronica",
        fornitore=fornitore,
        data_doc=data_doc,
        numero_doc=numero_doc,
        totale=totale,
        categoria="amministrazione",
        sottocartella="Fatture",
        nome_ordinato=nome_bello,
        destinazione_proposta=dest,
        affidabilita="alta",
        motivo=f"Fattura elettronica XML emessa da {fornitore} in data {data_doc or 'N/D'}",
    )


def inspect_deep_document(file_path: Path, info: Optional[FileInfo] = None, text: Optional[str] = None) -> Optional[SmartDocumentResult]:
    """Deep Content Inspection per capire se il file è una fattura, bolletta, ricevuta o cedolino,
    indipendentemente dal nome del file (anche se il nome è 'tmp_39482.pdf' o 'scan.dat').
    """
    path = Path(file_path)
    if not info:
        info = inspect_packet(path)

    if text is None:
        text = extract_text_native(path, info)

    text_low = text.lower()
    name_low = path.name.lower()
    ext = info.estensione or path.suffix.lstrip(".").lower() or "pdf"

    # Se è XML, proviamo la decodifica XML pura
    if info.mime == "text/xml" or ext == "xml":
        res_xml = inspect_fattura_elettronica_xml(text, ext)
        if res_xml:
            return res_xml

    # 1. Rilevamento FORNITORE da lista o regex
    fornitore = None
    for brand, patterns in FORNITORI_NOTI:
        if any(re.search(pat, text_low) for pat in patterns) or any(re.search(pat, name_low) for pat in patterns):
            fornitore = brand
            break

    if not fornitore:
        # Ricerca generica ragione sociale (es. "Azienda XYZ S.r.l.", "Spett.le XYZ")
        m_soc = re.search(r"([A-Z0-9\s.,&-]{3,35})\s*(?:S\.r\.l\.|S\.p\.a\.|S\.n\.c\.|S\.a\.s\.|SRL|SPA)\b", text, re.I)
        if m_soc:
            fornitore = m_soc.group(0).strip()
            # pulisci
            fornitore = re.sub(r"\s+", " ", fornitore)

    # 2. Rilevamento DATA
    data_doc = None
    # Cerca date in formato YYYY-MM-DD o DD/MM/YYYY o DD-MM-YYYY
    m_data = re.search(r"\b(?:del|data|emess[ao]\s+il|data\s+documento)[:\s]*([0-3]?[0-9][/\-.][0-1]?[0-9][/\-.](?:20|19)\d{2})\b", text_low)
    if not m_data:
        m_data = re.search(r"\b([0-3][0-9][/\-.][0-1][0-9][/\-.](?:20|19)\d{2})\b", text)
    if m_data:
        raw_d = m_data.group(1).replace("/", "-").replace(".", "-")
        # normalizza a YYYY-MM-DD se in formato DD-MM-YYYY
        p = raw_d.split("-")
        if len(p) == 3:
            if len(p[0]) == 4:
                data_doc = f"{p[0]}-{p[1].zfill(2)}-{p[2].zfill(2)}"
            elif len(p[2]) == 4:
                data_doc = f"{p[2]}-{p[1].zfill(2)}-{p[0].zfill(2)}"

    # Senza giorno preciso: il mese scritto nel testo («cedolino di marzo 2024» → 2024-03). Mai la data di modifica
    # del file o quella di oggi: è il giorno in cui è stato scaricato o copiato, e nel nome sarebbe una data falsa.
    if not data_doc:
        m_mese = re.search(r"\b(" + "|".join(MESI) + r")\s+((?:20|19)\d{2})\b", text_low)
        if m_mese:
            data_doc = f"{m_mese.group(2)}-{MESI.index(m_mese.group(1)) + 1:02d}"

    anno = data_doc[:4] if data_doc else str(datetime.now().year)

    # 3. Rilevamento NUMERO DOCUMENTO
    numero_doc = None
    m_num = re.search(r"\b(?:fattura\s+n°?|n\.|fatt\.?\s*n°?|numero\s+documento)[:\s]*([a-z0-9/\-_]{1,20})\b", text_low)
    if m_num:
        numero_doc = m_num.group(1).strip()

    # 4. Rilevamento IMPORTO
    totale = None
    m_tot = re.search(r"\b(?:totale\s+(?:fattura|da\s+pagare|documento)|importo\s+totale|netto\s+a\s+pagare)[:\s]*([€\d.,\s]+\d{2})\b", text_low)
    if m_tot:
        totale = m_tot.group(1).strip()

    # Punteggi per tipologia di documento
    punti_fattura = 0
    punti_bolletta = 0
    punti_cedolino = 0
    punti_banca = 0

    # Segnali Fattura
    if re.search(r"\b(fattura|fattura elettronica|invoice|parcella|nota di credito)\b", text_low):
        punti_fattura += 4
    if re.search(r"\b(partita iva|p\.iva|p\. iva|codice fiscale|c\.f\.)\b", text_low):
        punti_fattura += 2
    if re.search(r"\b(imponibile|aliquota iva|imposta|scadenza pagamento)\b", text_low):
        punti_fattura += 3

    # Segnali Bolletta
    if re.search(r"\b(bolletta|fornitura|servizio elettrico|energia elettrica|gas naturale|consumi|pod|pdr|smc|kwh)\b", text_low):
        punti_bolletta += 5

    # Segnali Cedolino / Busta Paga
    if re.search(r"\b(cedolino|busta paga|retribuzione|competenze|trattenute|inps|inail|netto del mese)\b", text_low):
        punti_cedolino += 6

    # Segnali Estratto Conto / Banca
    if re.search(r"\b(estratto conto|saldo contabile|saldo disponibile|conto corrente|bonifico|iban|cro|trn)\b", text_low):
        punti_banca += 5

    # Nome file originale come indizio aggiuntivo
    if "fattura" in name_low or "ft_" in name_low or "invoice" in name_low:
        punti_fattura += 2
    if "bolletta" in name_low:
        punti_bolletta += 2
    if "cedolino" in name_low or "paga" in name_low:
        punti_cedolino += 3

    # DECISIONE E NOME BELLO: solo le parti trovate davvero (niente «Documento» o date inventate)
    fornitore_label = sanitize_filename(fornitore) if fornitore else ""
    num_part = f"n{sanitize_filename(numero_doc)}" if numero_doc else ""

    def nome(*parti: Optional[str]) -> str:
        return "_".join(x for x in parti if x) + f".{ext}"

    # Caso 1: BOLLETTA
    if punti_bolletta >= 4 or (punti_bolletta >= 2 and fornitore in ("Enel Energia", "Eni Plenitude", "A2A", "Hera", "Iren", "Edison", "Sorgenia", "Acea", "TIM", "Vodafone", "WindTre", "Fastweb", "Iliad")):
        nome_bello = nome("Bolletta", fornitore_label, data_doc, num_part)
        return SmartDocumentResult(
            tipo_documento="Bolletta / Utenza",
            fornitore=fornitore,
            data_doc=data_doc,
            numero_doc=numero_doc,
            totale=totale,
            categoria="amministrazione",
            sottocartella="Bollette",
            nome_ordinato=nome_bello,
            destinazione_proposta=f"~/Documents/amministrazione/Bollette/{anno}",
            affidabilita="alta",
            motivo=f"Riconosciuta bolletta {fornitore or ''} ({data_doc}) dal testo interno (consumi/fornitura)",
        )

    # Caso 2: FATTURA
    if punti_fattura >= 4:
        nome_bello = nome("Fattura", fornitore_label, data_doc, num_part)
        return SmartDocumentResult(
            tipo_documento="Fattura",
            fornitore=fornitore,
            data_doc=data_doc,
            numero_doc=numero_doc,
            totale=totale,
            categoria="amministrazione",
            sottocartella="Fatture",
            nome_ordinato=nome_bello,
            destinazione_proposta=f"~/Documents/amministrazione/Fatture/{anno}",
            affidabilita="alta",
            motivo=f"Riconosciuta fattura di {fornitore or 'fornitore'} del {data_doc} dai termini fiscali/contabili interni",
        )

    # Caso 3: CEDOLINO / BUSTA PAGA
    if punti_cedolino >= 4:
        nome_bello = nome("Cedolino", data_doc)
        return SmartDocumentResult(
            tipo_documento="Busta Paga / Cedolino",
            fornitore=fornitore,
            data_doc=data_doc,
            numero_doc=numero_doc,
            totale=totale,
            categoria="amministrazione",
            sottocartella="Cedolini",
            nome_ordinato=nome_bello,
            destinazione_proposta=f"~/Documents/amministrazione/Cedolini/{anno}",
            affidabilita="alta",
            motivo=f"Riconosciuto cedolino/busta paga del {data_doc} dalle voci di retribuzione interne",
        )

    # Caso 4: BANCA / ESTRATTO CONTO
    if punti_banca >= 4:
        nome_bello = nome("Estratto_Conto", fornitore_label, data_doc)
        return SmartDocumentResult(
            tipo_documento="Estratto Conto Bancario",
            fornitore=fornitore,
            data_doc=data_doc,
            numero_doc=numero_doc,
            totale=totale,
            categoria="amministrazione",
            sottocartella="Banca",
            nome_ordinato=nome_bello,
            destinazione_proposta=f"~/Documents/amministrazione/Banca/{anno}",
            affidabilita="alta",
            motivo=f"Riconosciuto estratto conto bancario del {data_doc} dai campi contabili interni",
        )

    return None
