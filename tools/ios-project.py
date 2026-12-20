"""Generate an arm64 QML Xcode app and install device-only native packages."""

import configparser
import json
import os
import plistlib
import re
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

root = Path.cwd()
identity = runpy.run_path(str(root / "downloader/version.py"))
kit = root / "build/ios"
device = Path(os.environ["PORN_FETCH_SOURCE"]) / "ios-lab/device"
app = kit / "app"
app.mkdir()
shutil.copy2(root / "main.py", app)
shutil.copytree(
    root / "downloader", app / "downloader", ignore=shutil.ignore_patterns("__pycache__")
)
vendor = device / "vendor"
subprocess.run(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--python-version",
        "3.13",
        "--only-binary=:all:",
        "--no-deps",
        "--no-compile",
        "--target",
        str(vendor),
        "unofficial-api-for-leakedzone==1.0.0",
        "eaf-base-api==5.0.0",
        "cachetools==8.0.5",
        "tenacity==9.2.1",
        "cffi==2.1.1",
        "certifi",
        "pycparser",
        "curl-cffi==0.17.1",
        "selectolax==0.4.13",
    ],
    check=True,
)
# Only pure modules from host wheels go on-device. Preserve distribution metadata.
for path in vendor.rglob("*"):
    if path.suffix in {".so", ".dylib", ".a", ".pyc"}:
        path.unlink()
shutil.rmtree(vendor / "bin", ignore_errors=True)
shutil.copytree(
    device / "native/packages",
    vendor,
    dirs_exist_ok=True,
    ignore=shutil.ignore_patterns("ios_remux_check.py"),
)
for name in ["_ios_ffmpeg", "_cffi_backend", "curl_cffi/_wrapper", "selectolax/lexbor"]:
    assert (vendor / (name + ".cpython-315-iphoneos.so")).is_file(), name
headers = Path(os.environ["IOS_PYTHON_XCFRAMEWORK"]) / "ios-arm64/Python.framework/Headers"
subprocess.run(
    [
        "xcrun",
        "--sdk",
        "iphoneos",
        "clang",
        "-target",
        "arm64-apple-ios15.0",
        "-fobjc-arc",
        "-dynamiclib",
        "-undefined",
        "dynamic_lookup",
        "-O2",
        "-I",
        str(headers),
        "tools/ios-folder.m",
        "-framework",
        "UIKit",
        "-framework",
        "Foundation",
        "-framework",
        "UniformTypeIdentifiers",
        "-o",
        str(vendor / "_ios_folder.cpython-315-iphoneos.so"),
    ],
    check=True,
)
config = configparser.ConfigParser()
config.read(device / "python-qt-hello/pysidedeploy.spec")
config["app"].update(
    title="LeakedZone", project_dir=str(app), input_file=str(app / "main.py"), icon=""
)
config["qt"].update(
    modules="Core,Gui,Network,Qml,Quick,QuickControls2,OpenGL,Svg",
    qml_files=",".join(str(p.relative_to(app)) for p in app.rglob("*.qml")),
)
config["ios"].update(
    bundle_id="me.echteralsfake.leakedzone",
    version=identity["VERSION"],
    deployment_target="15.0",
    xcframework_path=os.environ["IOS_PYTHON_XCFRAMEWORK"],
    wheel_pyside=str(next(kit.glob("pyside6-*.whl"))),
    wheel_shiboken=str(next(kit.glob("shiboken6-*.whl"))),
)
spec = app / "pysidedeploy.spec"
with spec.open("w") as stream:
    config.write(stream)
subprocess.run(["pyside6-ios-deploy", "-c", str(spec)], cwd=app, check=True)
output = app / "deployment/ios_arm64"
plist = output / "Info.plist"
info = plistlib.loads(plist.read_bytes())
info.update(
    CFBundleShortVersionString=identity["VERSION"],
    CFBundleVersion=str(identity["BUILD"]),
    UIFileSharingEnabled=True,
    LSSupportsOpeningDocumentsInPlace=True,
)
plist.write_bytes(plistlib.dumps(info))
project = output / "LeakedZone.xcodeproj/project.pbxproj"
text = project.read_text()
# Qt's default package phase flattens subdirectories. Keep relative QML URLs intact.
script = f"""set -eu
rsync -a "{app}/downloader/" "$CODESIGNING_FOLDER_PATH/downloader/"
cp "{app}/main.py" "$CODESIGNING_FOLDER_PATH/main.py"
/bin/bash "{device}/bundle-vendor.sh"
"""
match = re.search(
    r'(/\* Copy Python Packages \*/ = \{.*?shellScript = )("(?:\\.|[^"\\])*");', text, re.S
)
assert match, "Missing Python package build phase"
text = text[: match.start(2)] + json.dumps(script) + text[match.end(2) :]
shutil.copytree(root / "build/Assets.xcassets", output / "Assets.xcassets", dirs_exist_ok=True)
for section, entry in [
    (
        "PBXFileReference",
        "ACED10000000000000000001 = {isa = PBXFileReference; lastKnownFileType = folder.assetcatalog; path = Assets.xcassets; sourceTree = SOURCE_ROOT; };",
    ),
    (
        "PBXBuildFile",
        "ACED10000000000000000002 = {isa = PBXBuildFile; fileRef = ACED10000000000000000001; };",
    ),
]:
    marker = f"/* End {section} section */"
    assert marker in text
    text = text.replace(marker, entry + "\n" + marker)
text, count = re.subn(
    r"(isa = PBXResourcesBuildPhase;.*?files = \()",
    r"\g<1>\n ACED10000000000000000002,",
    text,
    flags=re.S,
)
assert count == 1
project.write_text(text)
