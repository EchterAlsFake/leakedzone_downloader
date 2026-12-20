"""Build and smoke-test the desktop app on the current host."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
os.chdir(root)
name = "LeakedZone"
subprocess.run(
    [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--osx-bundle-identifier",
        "me.echteralsfake.leakedzone",
        "--onedir",
        "--name",
        name,
        "--add-data",
        "downloader/qml:downloader/qml",
        "--add-data",
        "downloader/update_root.json:downloader",
        "--hidden-import",
        "PySide6.QtSvg",
        "--hidden-import",
        "selectolax.lexbor",
        "--copy-metadata",
        "curl_cffi",
        "--copy-metadata",
        "unofficial-api-for-leakedzone",
        "--copy-metadata",
        "eaf-base-api",
        "--add-data",
        "LICENSE:.",
        "main.py",
    ],
    check=True,
)
bundle = Path("dist") / name
exe = bundle / (name + (".exe" if os.name == "nt" else ""))
if sys.platform == "darwin":
    bundle = bundle.with_suffix(".app")
    exe = bundle / "Contents/MacOS" / name
subprocess.run(
    [str(exe), "--smoke-test"],
    env=dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software"),
    timeout=45,
    check=True,
)
if "--stage" not in sys.argv:
    archive = f"dist/{name}-{sys.platform}"
    if sys.platform == "darwin":
        subprocess.run(["ditto", "-c", "-k", "--keepParent", bundle, archive + ".zip"], check=True)
    else:
        shutil.make_archive(archive, "zip" if os.name == "nt" else "gztar", "dist", name)
