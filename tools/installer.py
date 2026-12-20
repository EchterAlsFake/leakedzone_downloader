"""Generate offline installers and local-only, versioned Qt IFW repositories."""

import os
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from downloader.release import COMPONENT, DESKTOP
from downloader.version import VERSION

ROOT = Path.cwd()
reference = Path(os.environ.get("PORN_FETCH", ROOT.parent / "Porn_Fetch")).resolve()
tag = sys.argv[1]
release = ROOT / "build/release"
files = release / "files"
files.mkdir(exist_ok=True, parents=True)
platform, arch = tag.split("-")
mac = platform == "macos"
win = platform == "windows"
name = "LeakedZone-" + tag
bundle = ROOT / "dist" / ("LeakedZone.app" if mac else "LeakedZone")
date = datetime.fromtimestamp(int(os.environ["RELEASE_TIMESTAMP"]), UTC).date().isoformat()
signer = reference / "packaging/sign_macos.py"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def apple(*args):
    run(sys.executable, signer, *args)


def package(folder, maintenance=False):
    key = COMPONENT + (".maintenance" if maintenance else "")
    target = folder / key
    meta = target / "meta"
    meta.mkdir(parents=True)
    data = target / "data"
    data.mkdir()
    extra = ""
    if maintenance:
        extra = "<Virtual>true</Virtual>"
    elif win or mac:
        extra = f"<Dependencies>{COMPONENT}.maintenance</Dependencies>"
    title = "Maintenance Tool" if maintenance else "Downloader"
    (meta / "package.xml").write_text(f"""<Package>
    <DisplayName>LeakedZone {title}</DisplayName>
    <Description>LeakedZone {title} for personal archiving</Description>
    <Version>{VERSION}</Version><ReleaseDate>{date}</ReleaseDate>
    <ForcedInstallation>true</ForcedInstallation><Script>installscript.qs</Script>
    {extra}</Package>""")
    if maintenance:
        src = reference / "packaging/installer/maintenance"
        script = (src / ("installscript-macos.qs" if mac else "meta/installscript.qs")).read_text()
    else:
        script = (
            reference
            / "packaging/installer/packages/to.pornfetch.echteralsfake/meta/installscript.qs"
        ).read_text()
        script = (
            script.replace("Porn Fetch", "LeakedZone")
            .replace("pornfetch.desktop", "leakedzone.desktop")
            .replace("logo_transparent.png", "logo.svg")
        )
    (meta / "installscript.qs").write_text(script)
    return data


def build(work):
    config = work / "config.xml"
    config.write_text(f"""<Installer>
    <Name>LeakedZone Downloader</Name><Version>{VERSION}</Version>
    <Title>LeakedZone Downloader Setup</Title><Publisher>Johannes Habel</Publisher>
    <ProductUrl>https://leakedzone.echteralsfake.me</ProductUrl>
    <TargetDir>@HomeDir@/LeakedZone Downloader</TargetDir>
    <StartMenuDir>LeakedZone Downloader</StartMenuDir>
    <WizardStyle>Modern</WizardStyle></Installer>""")
    packages = work / "packages"
    data = package(packages)
    if mac:
        run("ditto", bundle, data / bundle.name)
    else:
        shutil.copytree(bundle, data, dirs_exist_ok=True, symlinks=True)
        shutil.copy2(ROOT / "downloader/qml/logo.svg", data)
    if mac or win:
        mt = package(packages, True)
        if win:
            shutil.copy2(Path(os.environ["RUNNER_TEMP"]) / "installerbase.exe", mt)
        else:
            run("binarycreator", "-c", config, "--mt", cwd=mt)
            updater = mt / "maintenanceToolUpdater"
            app = mt / "maintenancetool.app"
            shutil.copy2(Path(shutil.which("binarycreator")).parent / updater.name, updater)
            apple("sign", app, "--runtime", "qt")
            apple("sign", updater)
            apple("notarize-files", app, updater)
    repo = release / "repo" / tag
    repo.parent.mkdir(exist_ok=True)
    run("repogen", "-p", packages, repo)
    extension = ".dmg" if mac else ".exe" if win else ".run"
    installer = files / (name + "-Setup" + extension)
    output = work / "LeakedZone.app" if mac else installer
    run("binarycreator", "--hybrid", "-c", config, "-p", packages, output)
    if mac:
        apple("sign-installer", installer, "--app", output)


if mac:
    run("ditto", "-c", "-k", "--keepParent", bundle, files / (name + "-Portable.zip"))
else:
    shutil.make_archive(
        str(files / (name + "-Portable")), "zip" if win else "gztar", bundle.parent, bundle.name
    )
if tag in DESKTOP:
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp))
