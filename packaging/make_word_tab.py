"""Builds mingo/packages/documents/word/Mingo.dotm: the «Mingo» tab of Word (ribbon.xml) with its macros (mingo.bas).

Needs Word on this PC, so it is not part of the CI build: run it after changing ribbon.xml or mingo.bas, and commit
the new Mingo.dotm. Putting the macros in the template needs Word's «trust access to the VBA project object model»:
the script turns it on in a hidden Word of its own and puts it back as it was at the end.

    python packaging/make_word_tab.py
"""
import io
import shutil
import sys
import tempfile
import winreg
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORD = ROOT / "mingo" / "packages" / "documents" / "word"
OUT = WORD / "Mingo.dotm"
SECURITY = r"Software\Microsoft\Office\{}\Word\Security"
TEMPLATE_WITH_MACROS = 15  # wdFormatXMLTemplateMacroEnabled
UI = "http://schemas.microsoft.com/office/2007/relationships/ui/extensibility"
IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"


def _access_vbom(version: str, value: int | None) -> int | None:
    """Sets Word's AccessVBOM (None: removes it); returns what it was."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, SECURITY.format(version)) as key:
        try:
            before = winreg.QueryValueEx(key, "AccessVBOM")[0]
        except OSError:
            before = None
        if value is None:
            try:
                winreg.DeleteValue(key, "AccessVBOM")
            except OSError:
                pass
        else:
            winreg.SetValueEx(key, "AccessVBOM", 0, winreg.REG_DWORD, value)
        return before


def _with_macros(path: Path) -> None:
    """A new template with mingo.bas in it, saved by a hidden Word of its own (your open documents are not touched)."""
    import re

    word, pid = _hidden_word()
    version = str(word.Version)
    _quit(word, pid)  # Word reads the setting when it starts, and writes it back when it closes: so closed first
    before = _access_vbom(version, 1)
    word = pid = None
    try:
        word, pid = _hidden_word()
        doc = word.Documents.Add()
        # the pictures of the buttons must be Word's own: a wrong name would hide them. Their label says the control
        # exists (GetImageMso fails in a hidden Word, even for «FileSave»)
        for name in sorted(set(re.findall(r'imageMso="(\w+)"', (WORD / "ribbon.xml").read_text(encoding="utf-8")))):
            word.CommandBars.GetLabelMso(name)
        bas = Path(tempfile.mkdtemp()) / "mingo.bas"
        bas.write_bytes((WORD / "mingo.bas").read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
                        .encode("cp1252"))  # the VBA editor reads the Windows code page
        doc.VBProject.VBComponents.Import(str(bas))
        doc.SaveAs2(str(path), FileFormat=TEMPLATE_WITH_MACROS)
        doc.Close(False)
    finally:
        if word is not None:
            _quit(word, pid)  # without saving: a template left half done is never written
        # only once that Word is gone: closing, it writes the setting back (measured: it stayed on otherwise)
        _access_vbom(version, before)
        if _access_vbom(version, before) != before:  # the second time it reads what the first one left
            sys.exit("ATTENZIONE: l'opzione «accesso al modello a oggetti VBA» di Word non è tornata com'era: "
                     "spegnila da Word, File > Opzioni > Centro protezione > Impostazioni macro.")


def _hidden_word():
    """A Word of its own, hidden, and its process id (your Word and its documents are another process)."""
    import psutil
    import win32com.client

    running = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "winword.exe"}
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    new = [p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "winword.exe"
           and p.pid not in running]
    return word, (new[0] if len(new) == 1 else None)


def _quit(word, pid) -> None:
    import psutil

    word.Quit(0)
    if pid:
        try:
            psutil.Process(pid).wait(timeout=60)
        except psutil.NoSuchProcess:
            pass
    else:
        import time
        time.sleep(5)  # its process was not told apart from yours: a few seconds to close


def _with_ribbon(path: Path) -> None:
    """Adds the tab (customUI/customUI14.xml) and Mingo's picture to the template's parts."""
    from PIL import Image

    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        parts = {i.filename: z.read(i.filename) for i in infos}
    picture = io.BytesIO()
    Image.open(ROOT / "mingo" / "ui" / "mingo.png").convert("RGBA").resize((64, 64), Image.LANCZOS).save(picture, "PNG")
    parts["customUI/customUI14.xml"] = (WORD / "ribbon.xml").read_bytes()
    parts["customUI/images/mingo.png"] = picture.getvalue()
    parts["customUI/_rels/customUI14.xml.rels"] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="mingo" Type="{IMAGE}" Target="images/mingo.png"/></Relationships>').encode()
    rels = parts["_rels/.rels"].decode("utf-8")
    parts["_rels/.rels"] = rels.replace(
        "</Relationships>", f'<Relationship Id="mingoRibbon" Type="{UI}" Target="customUI/customUI14.xml"/></Relationships>'
    ).encode("utf-8")
    types = parts["[Content_Types].xml"].decode("utf-8")
    if 'Extension="png"' not in types:
        types = types.replace("<Default ", '<Default Extension="png" ContentType="image/png"/><Default ', 1)
    parts["[Content_Types].xml"] = types.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        for name, data in parts.items():
            out.writestr(name, data)


def main() -> None:
    if sys.platform != "win32":
        sys.exit("Serve Windows con Word.")
    built = Path(tempfile.mkdtemp()) / "Mingo.dotm"
    _with_macros(built)
    _with_ribbon(built)
    shutil.copyfile(built, OUT)
    print(f"scritto {OUT.relative_to(ROOT)} ({OUT.stat().st_size} byte)")


if __name__ == "__main__":
    main()
