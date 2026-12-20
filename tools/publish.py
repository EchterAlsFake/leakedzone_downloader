"""Publish a complete Stable run, or renew only an authenticated inventory."""

import argparse
import base64
import hashlib
import http.client
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from securesystemslib.signer import CryptoSigner
from tuf.api.metadata import Metadata, TargetFile, Targets

from downloader import release
from downloader.updates import validate_ifw
from downloader.version import CHANNEL, SITE


def request(path, payload=None):
    connection = http.client.HTTPSConnection(urlsplit(SITE).hostname, timeout=900)
    try:
        if payload is None:
            connection.request("GET", path)
        else:
            size = (
                len(payload) if isinstance(payload, bytes) else os.fstat(payload.fileno()).st_size
            )
            connection.request(
                "PUT",
                path,
                payload,
                {
                    "Authorization": "Bearer " + os.environ["WEBSITE_RELEASE_TOKEN"],
                    "Content-Length": str(size),
                },
            )
        response = connection.getresponse()
        if response.status == 404 and payload is None:
            return None
        if response.status != (200 if payload is None else 204):
            raise RuntimeError(f"Release server returned HTTP {response.status}")
        return response.read(release.MANIFEST_LIMIT + 1)
    finally:
        connection.close()


def sign(meta, key):
    signer = CryptoSigner(
        Ed25519PrivateKey.from_private_bytes(base64.b64decode(key, validate=True))
    )
    meta.signed.expires = datetime.now(UTC) + timedelta(days=14)
    meta.sign(signer)
    blob = meta.to_bytes()
    release.verify(blob)
    return blob


def inventory(folder, info):
    targets = {}
    for file in sorted(folder.rglob("*")):
        if file.is_symlink():
            raise ValueError("Unexpected symlink in release")
        if file.is_file():
            name = release.safe_name(file.relative_to(folder).as_posix())
            targets[name] = TargetFile.from_file(name, str(file), ["sha256"])
    return Metadata(Targets(targets=targets, unrecognized_fields={"release": info}))


def validate_files(folder, info):
    for tag in release.DESKTOP:
        validate_ifw(folder / "repo" / tag, info)
    names = {path.name for path in (folder / "files").iterdir() if path.is_file()}
    required = {"LeakedZone-ios-arm64.ipa"}
    required.update(f"LeakedZone-android-{abi}.apk" for abi in release.ANDROID)
    for tag in (*release.DESKTOP, "linux-arm64", "windows-arm64"):
        ext = "tar.gz" if tag.startswith("linux") else "zip"
        required.add(f"LeakedZone-{tag}-Portable.{ext}")
        if tag in release.DESKTOP:
            ext = {"linux": "run", "macos": "dmg", "windows": "exe"}[tag.split("-")[0]]
            required.add(f"LeakedZone-{tag}-Setup.{ext}")
    if names != required:
        raise ValueError(f"Unexpected or missing release files: {names ^ required}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--folder", type=Path, default=Path("build/release"))
    args = parser.parse_args()
    current = request("/repo/stable/release.json")
    old = release.verify(current, allow_expired=True) if current else None
    counter = old.signed.version + 1 if old else 1
    if args.refresh:
        if not old:
            print("No release to refresh")
            return
        meta = old
    else:
        info = dict(
            package=release.COMPONENT,
            channel=CHANNEL,
            version=os.environ["RELEASE_VERSION"],
            timestamp=int(os.environ["RELEASE_TIMESTAMP"]),
            notes=os.environ.get("RELEASE_NOTES", ""),
        )
        if old and release.version(info["version"]) <= release.version(
            release.info_of(old)["version"]
        ):
            raise ValueError("Stable requires a newer release")
        validate_files(args.folder, info)
        meta = inventory(args.folder, info)
    meta.signed.version = counter
    blob = sign(meta, os.environ["CLI_UPDATE_SIGNING_KEY"])
    if not args.refresh:
        for name, target in meta.signed.targets.items():
            path = args.folder / name
            with path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != target.hashes["sha256"]:
                    raise ValueError("Artifact changed after signing")
                for attempt in range(3):
                    stream.seek(0)
                    try:
                        request("/ci/objects/" + target.hashes["sha256"], stream)
                        break
                    except (OSError, http.client.HTTPException):
                        if attempt == 2:
                            raise
                        time.sleep(2**attempt)
    request("/ci/stable", blob)
    if request("/repo/stable/release.json") != blob:
        raise RuntimeError("Published inventory differs from the signed bytes")
    print("Verified Stable", release.info_of(meta)["version"], "metadata revision", counter)


if __name__ == "__main__":
    main()
