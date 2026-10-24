# PyInstaller spec: one-folder build (starts faster and triggers fewer antivirus false positives than one-file).
from pathlib import Path

ROOT = Path(SPECPATH).parent
bin_dir = ROOT / "build" / "bin"
binaries = [(str(p), "bin") for p in bin_dir.glob("*")] if bin_dir.exists() else []

a = Analysis(
    [str(ROOT / "mingo" / "__main__.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=[(str(ROOT / "mingo" / "ui"), "mingo/ui")],
    hiddenimports=["webview.platforms.edgechromium", "webview.platforms.winforms"],
    excludes=["tkinter", "unittest", "pydoc", "test"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Mingo",
    icon=str(ROOT / "packaging" / "mingo.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Mingo", upx=False)
