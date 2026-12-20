"""Stable update discovery and verified, local-only Qt IFW and Android staging."""

import asyncio
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from curl_cffi.requests import AsyncSession

from . import media
from .version import SITE, VERSION

FEED = SITE + "/repo/stable/release.json"
CATALOG = SITE + "/api/releases/stable"


def platform_id():
    if media.ANDROID:
        return "android-" + os.environ["LZ_ABI"]
    if media.IOS:
        return "ios-arm64"
    arch = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(arch, arch)
    return {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform) + "-" + arch


def maintenance_tool():
    if not getattr(sys, "frozen", False) or media.MOBILE:
        return None
    directory = Path(sys.executable).resolve().parent
    if sys.platform == "darwin":
        tool = directory.parents[2] / "maintenancetool.app/Contents/MacOS/maintenancetool"
    else:
        tool = directory / ("maintenancetool.exe" if os.name == "nt" else "maintenancetool")
    return tool if tool.is_file() and os.access(tool, os.X_OK) else None


async def metadata(session, url):
    async with session.stream("GET", url, allow_redirects=False) as response:
        if response.status_code == 404:
            return None
        if response.status_code != 200:
            raise ValueError("Update service unavailable")
        body = bytearray()
        async for part in response.aiter_content():
            if len(body) + len(part) > 1024**2:
                raise ValueError("Oversized metadata")
            body.extend(part)
        return bytes(body)


async def discover(session, cache):
    # iOS follows the website catalog. It only ever opens a fixed HTTPS page.
    if media.IOS:
        blob = await metadata(session, CATALOG)
        data = json.loads(blob) if blob else {}
        if data.get("channel") != "stable" or not any(
            item["name"].endswith(".ipa") for item in data.get("files", [])
        ):
            return None
        from .version import version

        return data if version(data["version"]) > version(VERSION) else None

    from . import release

    blob = await metadata(session, FEED)
    if not blob:
        return None
    meta = release.verify(blob)
    info = release.info_of(meta)
    trusted = cache / "release.json"
    if trusted.exists():
        old = release.verify(trusted.read_bytes(), allow_expired=True)
        if (
            meta.signed.version < old.signed.version
            or (meta.signed.version == old.signed.version and meta.signed_bytes != old.signed_bytes)
            or release.version(info["version"]) < release.version(release.info_of(old)["version"])
        ):
            raise ValueError("Update rollback")
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = trusted.with_suffix(".tmp")
    tmp.write_bytes(blob)
    tmp.replace(trusted)
    # Remove the staging copy only after the installed version catches up.
    for marker in cache.glob("install-*/.version"):
        try:
            if release.version(marker.read_text()) <= release.version(VERSION):
                shutil.rmtree(marker.parent, ignore_errors=True)
        except (OSError, ValueError):
            continue
    if release.version(info["version"]) <= release.version(VERSION):
        return None
    tag = platform_id()
    if media.ANDROID:
        name = f"files/LeakedZone-{tag}.apk"
        targets = {name: meta.signed.targets[name]} if name in meta.signed.targets else {}
    else:
        targets = {n: t for n, t in meta.signed.targets.items() if n.startswith(f"repo/{tag}/")}
    if not targets and not any(
        n.startswith(f"files/LeakedZone-{tag}-") for n in meta.signed.targets
    ):
        return None
    return {**info, "targets": targets, "size": sum(t.length for t in targets.values())}


async def check(client, cache):
    async with AsyncSession(timeout=15, discard_cookies=True) as session:
        return await discover(session, cache)


def validate_ifw(folder, offer):
    from datetime import UTC, datetime

    from . import release

    tree = ET.parse(folder / "Updates.xml")
    date = datetime.fromtimestamp(offer["timestamp"], UTC).date().isoformat()
    packages = tree.findall("PackageUpdate")
    names = [p.findtext("Name") for p in packages]
    if (
        release.COMPONENT not in names
        or len(set(names)) != len(names)
        or set(names) - {release.COMPONENT, release.COMPONENT + ".maintenance"}
        or tree.find(".//RepositoryUpdate") is not None
        or any(
            p.findtext("Version") != offer["version"] or p.findtext("ReleaseDate") != date
            for p in packages
        )
    ):
        raise ValueError("Invalid installer repository")
    for package in packages:
        archives = package.findtext("DownloadableArchives") or ""
        for archive in archives.split(","):
            name = release.safe_name(archive.strip())
            path = folder / package.findtext("Name") / (offer["version"] + name)
            if "/" in name or not path.is_file():
                raise ValueError("Missing or invalid installer archive")
    if metadata_name := tree.findtext("MetadataName"):
        if not (folder / release.safe_name(metadata_name)).is_file():
            raise ValueError("Missing installer metadata")


async def stage(client, cache, offered, report):
    async with AsyncSession(timeout=600, discard_cookies=True) as session:
        current = await discover(session, cache)
        if not current or current != offered or not current["targets"]:
            raise ValueError("The published update changed. Check again.")
        stage_dir = Path(tempfile.mkdtemp(dir=cache, prefix="install-"))
        done = 0
        last_percent = 0
        try:
            for name, target in current["targets"].items():
                file = stage_dir / name.removeprefix(f"repo/{platform_id()}/")
                file.parent.mkdir(parents=True, exist_ok=True)
                url = f"{SITE}/downloads/{current['version']}/{name}"
                async with session.stream("GET", url, allow_redirects=False) as response:
                    if response.status_code != 200:
                        raise ValueError("Update file unavailable")
                    with file.open("xb") as stream:
                        async for part in response.aiter_content():
                            if stream.tell() + len(part) > target.length:
                                raise ValueError("Oversized file")
                            stream.write(part)
                            done += len(part)
                            percent = done * 100 // current["size"]
                            if percent != last_percent:
                                last_percent = percent
                                report(percent)
                with file.open("rb") as stream:
                    await asyncio.to_thread(target.verify_length_and_hashes, stream)
            if media.ANDROID:
                apk = Path(os.environ["ANDROID_PRIVATE"]) / "update.apk"
                file.replace(apk)
                shutil.rmtree(stage_dir)
                return apk
            validate_ifw(stage_dir, current)
            (stage_dir / ".version").write_text(current["version"])
            return stage_dir
        except BaseException:
            shutil.rmtree(stage_dir, ignore_errors=True)
            raise


def install(path, new_version):
    if media.ANDROID:
        from ctypes import CDLL

        from .version import build_number

        if not CDLL("liblzqueue.so").lz_install(build_number(new_version)):
            raise OSError("Android installer unavailable")
        return
    tool = maintenance_tool()
    if not tool:
        raise FileNotFoundError()
    # PyInstaller redirects the library search path into its own Qt bundle.
    env = os.environ.copy()
    if sys.platform == "linux":
        if "LD_LIBRARY_PATH_ORIG" in env:
            env["LD_LIBRARY_PATH"] = env["LD_LIBRARY_PATH_ORIG"]
        else:
            env.pop("LD_LIBRARY_PATH", None)
    subprocess.Popen(
        [str(tool), "--updater", "--set-temp-repository", path.as_uri(), "--no-proxy"],
        cwd=tool.parent,
        env=env,
        start_new_session=os.name != "nt",
        creationflags=subprocess.DETACHED_PROCESS if os.name == "nt" else 0,
    )
