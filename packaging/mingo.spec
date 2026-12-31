# PyInstaller spec: one-folder build (starts faster and triggers fewer antivirus false positives than one-file).
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
bin_dir = ROOT / "build" / "bin"
# llama.cpp in bin/, whisper.cpp in bin/whisper/: both ship ggml*.dll in different versions.
binaries = [
    (str(p), str(Path("bin") / p.parent.relative_to(bin_dir)))
    for p in bin_dir.rglob("*") if p.is_file()
] if bin_dir.exists() else []

# The Italian word list for typos (mingo/tools/italian.py): only Italian, not the other ten languages.
import spellchecker  # noqa: E402

words_it = Path(spellchecker.__file__).parent / "resources" / "it.json.gz"

# Silero VAD (mingo/audio/voice.py Speech): its DLL and 2 MB model sit in the package's data folder, found by path.
from PyInstaller.utils.hooks import collect_data_files  # noqa: E402

silero = collect_data_files("silero_vad_lite", includes=["data/*"])

# The microphone's recogniser (mingo/audio/voice.py Parakeet): onnx-asr reads its sound filters from its data folder
# and, when imported, its own version from the package's metadata (without it: PackageNotFoundError).
from PyInstaller.utils.hooks import copy_metadata  # noqa: E402

onnx_asr = collect_data_files("onnx_asr", includes=["preprocessors/data/*"]) + copy_metadata("onnx-asr")

a = Analysis(
    [str(ROOT / "mingo" / "__main__.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=[(str(ROOT / "mingo" / "ui"), "mingo/ui"), (str(words_it), "spellchecker/resources"),
           (str(ROOT / "mingo" / "tools" / "hunspell"), "mingo/tools/hunspell"),
           (str(ROOT / "mingo" / "data" / "classifier"), "mingo/data/classifier"),
           (str(ROOT / "mingo" / "addons"), "mingo/addons"),
           (str(ROOT / "mingo" / "audio" / "ehi_mingo.wav"), "mingo/audio"),
           (str(ROOT / "mingo" / "packages" / "documents" / "word"), "mingo/packages/documents/word")] + silero + onnx_asr
    + ([(str(ROOT / "mingo" / "tools" / "omofoni.json.gz"), "mingo/tools")]
       if (ROOT / "mingo" / "tools" / "omofoni.json.gz").exists() else [])
    + ([(str(ROOT / "mingo" / "google_client.json"), "mingo")] if (ROOT / "mingo" / "google_client.json").exists() else [])
    + ([(str(ROOT / "mingo" / "microsoft_client.json"), "mingo")] if (ROOT / "mingo" / "microsoft_client.json").exists() else []),
    hiddenimports=["webview.platforms.edgechromium", "webview.platforms.winforms", "pystray._win32",
                   "win32com.client", "pythoncom", "pywintypes", "silero_vad_lite", "onnx_asr",
                   "spylls.hunspell", "winrt.windows.media.ocr", "winrt.windows.globalization",
                   "winrt.windows.graphics.imaging", "winrt.windows.storage", "winrt.windows.storage.streams",
                   "winrt.windows.foundation", "winrt.windows.foundation.collections"],
    excludes=["tkinter", "unittest", "pydoc", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)

# Who made the program, in its Windows properties: a program that says nothing about itself looks suspicious to
# antivirus programs.
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                VarFileInfo, VarStruct, VSVersionInfo)

sys.path.insert(0, str(ROOT))
import mingo  # noqa: E402

_v = tuple(int(x) for x in (mingo.__version__.split(".") + ["0", "0", "0"])[:4])
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_v, prodvers=_v),
    kids=[
        StringFileInfo([StringTable("041004B0", [
            StringStruct("CompanyName", "Mingo"),
            StringStruct("FileDescription", "Mingo - assistente locale per Windows"),
            StringStruct("FileVersion", mingo.__version__),
            StringStruct("InternalName", "Mingo"),
            StringStruct("OriginalFilename", "Mingo.exe"),
            StringStruct("ProductName", "Mingo"),
            StringStruct("ProductVersion", mingo.__version__),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x0410, 1200])]),
    ],
)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Mingo",
    icon=str(ROOT / "packaging" / "mingo.ico"),
    console=False,
    upx=False,
    version=version_info,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Mingo", upx=False)
