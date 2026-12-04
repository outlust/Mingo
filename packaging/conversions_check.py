"""Check on Windows with Office: real conversions through Word, Excel and PowerPoint (the tests fake Office).

Usage: python packaging/conversions_check.py
Makes a Word file, a CSV, a PowerPoint and an image in a temporary folder, converts them in every useful way, and
checks that each result exists, opens as its format, and that no hidden Office is left running afterwards.
"""
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psutil  # noqa: E402

from mingo.packages.conversions import engine  # noqa: E402
from mingo.tools import docfix  # noqa: E402

OFFICE = {"WINWORD.EXE", "EXCEL.EXE", "POWERPNT.EXE"}


def office_pids() -> set[int]:
    return {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").upper() in OFFICE}


def looks_like(path: Path) -> bool:
    head = path.read_bytes()[:8]
    ext = path.suffix.lower()
    if ext == ".pdf":
        return head.startswith(b"%PDF")
    if ext in (".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"):
        return zipfile.is_zipfile(path)
    if ext in (".doc", ".xls", ".ppt"):
        return head.startswith(b"\xd0\xcf\x11\xe0")
    return path.stat().st_size > 0


def main() -> int:
    have = engine.available_engines()
    print("programmi:", ", ".join(sorted(have)))
    before = office_pids()
    failures = 0
    with tempfile.TemporaryDirectory(prefix="mingo-check-") as tmp:
        work = Path(tmp)
        (work / "lettera.docx").write_bytes(docfix.minimal_docx(
            ["Gentile cliente,", "le inviamo il preventivo richiesto. Perché è importante: tutto è pronto.", "Saluti"]))
        (work / "clienti.csv").write_bytes("Nome;Città;Importo\nRossi;Verona;1200,50\nBianchi;Milano;300\n".encode("utf-8-sig"))
        from PIL import Image
        Image.new("RGBA", (120, 80), (200, 30, 30, 128)).save(work / "logo.png")
        cases = [("lettera.docx", ".pdf"), ("lettera.docx", ".odt"), ("lettera.docx", ".doc"), ("lettera.docx", ".rtf"),
                 ("clienti.csv", ".xlsx"), ("clienti.csv", ".xml"), ("logo.png", ".pdf"),
                 ("lettera.pdf", ".docx"), ("clienti.xlsx", ".pdf"), ("clienti.xlsx", ".csv"), ("clienti.xlsx", ".xml"),
                 ("lettera.doc", ".pdf")]
        if "powerpoint" in have:
            cases.append(("lettera.docx", ".pptx"))  # no route: a deck is not made from a letter
        for name, to in cases:
            src = work / name
            t = time.time()
            steps = engine.route(src.suffix, to, have)
            try:
                out = engine.convert(src, to, have)
                ok = looks_like(out)
                failures += not ok
                print(f"{'OK ' if ok else 'BAD'} {name:14} → {out.name:22} {time.time() - t:4.1f} s  "
                      f"{' + '.join(e.engine for e in steps)}")
            except engine.CannotConvert as exc:
                expected = steps is None
                failures += not expected
                print(f"{'ok ' if expected else 'ERR'} {name:14} → {to:22} {exc}")
    time.sleep(2)
    left = office_pids() - before
    if left:
        failures += 1
        print("Office rimasto aperto:", left)
    print("tutto bene" if not failures else f"{failures} problemi")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
