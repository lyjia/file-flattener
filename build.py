"""Build flatten_files.exe with Nuitka, then the NSIS installer: python build.py"""
import shutil
import subprocess
import sys
from pathlib import Path

CMD = [
    sys.executable, "-m", "nuitka",
    "--onefile",
    "--enable-plugin=pyside6",
    "--windows-console-mode=disable",
    "--assume-yes-for-downloads",
    "--output-dir=build",
    # lto=auto turns on MSVC /LTCG, which ICEs (C1001) on the huge generated
    # module.PySide6.c with cl 14.3
    "--lto=no",
    # size tweaks: drop Mesa software-GL fallback and non-essential Qt plugins;
    # restore imageformats/iconengines if the app ever loads icons/images from disk
    "--noinclude-dlls=opengl32sw.dll",
    # one flag per plugin: nuitka 4.1.3 does not split this option on commas
    "--noinclude-qt-plugins=iconengines",
    "--noinclude-qt-plugins=imageformats",
    "--noinclude-qt-plugins=tls",
    # PySide6/__init__.py imports QtNetwork inside a guarded openssl-dir check
    # (try/except ImportError, and the dir never exists in standard wheels);
    # following it costs ~8 MB of qt6network + OpenSSL DLLs
    "--nofollow-import-to=PySide6.QtNetwork",
    "--python-flag=no_docstrings",
    "--windows-icon-from-ico=icon/file-flattener.png",
    "--include-data-files=icon/file-flattener.png=icon/file-flattener.png",
    "flatten_files.pyw",
]

HERE = Path(__file__).parent

rc = subprocess.call(CMD, cwd=HERE)
if rc:
    sys.exit(rc)

makensis = shutil.which("makensis") or r"C:\Program Files (x86)\NSIS\makensis.exe"
if Path(makensis).exists():
    sys.exit(subprocess.call([makensis, "installer.nsi"], cwd=HERE))
print("makensis not found; skipping installer (install NSIS to build it)")
