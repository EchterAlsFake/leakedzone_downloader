"""One authenticated Stable target inventory shared by CI, the origin and clients."""

import re
from pathlib import Path, PurePosixPath

from tuf.api.metadata import Metadata, Root, Targets

from .version import CHANNEL, version

ROOT = Path(__file__).with_name("update_root.json")
LIMIT = 2 * 1024**3
MANIFEST_LIMIT = 1024**2
COMPONENT = "me.echteralsfake.leakedzone"
DESKTOP = ("linux-x64", "windows-x64", "macos-x64", "macos-arm64")
ANDROID = ("arm64-v8a", "armeabi-v7a", "x86", "x86_64")


def safe_name(name):
    parts = PurePosixPath(name).parts
    if (
        not parts
        or str(PurePosixPath(name)) != name
        or len(name) > 256
        or any(
            not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]*", part) or part.endswith(".")
            for part in parts
        )
    ):
        raise ValueError("Invalid target path")
    return name


def trusted_root():
    root = Metadata[Root].from_bytes(ROOT.read_bytes())
    root.signed.verify_delegate("root", root.signed_bytes, root.signatures)
    if root.signed.is_expired():
        raise ValueError("Expired update root")
    return root


def verify(blob, *, allow_expired=False):
    if len(blob) > MANIFEST_LIMIT:
        raise ValueError("Oversized metadata")
    root = trusted_root()
    meta = Metadata[Targets].from_bytes(blob)
    root.signed.verify_delegate("targets", meta.signed_bytes, meta.signatures)
    signed = meta.signed
    if not isinstance(signed, Targets) or (not allow_expired and signed.is_expired()):
        raise ValueError("Expired or invalid release metadata")
    info = signed.unrecognized_fields["release"]
    version(info["version"])
    if (
        info["channel"] != CHANNEL
        or info["package"] != COMPONENT
        or type(info["timestamp"]) is not int
        or info["timestamp"] <= 0
        or not isinstance(info["notes"], str)
        or len(info["notes"]) > 8192
        or not signed.targets
    ):
        raise ValueError("Wrong release identity")
    for name, target in signed.targets.items():
        safe_name(name)
        if not (name.startswith("files/") or name.startswith("repo/")) or not (
            0 < target.length <= LIMIT and re.fullmatch("[0-9a-f]{64}", target.hashes["sha256"])
        ):
            raise ValueError("Invalid release target")
    return meta


def info_of(meta):
    return meta.signed.unrecognized_fields["release"]


def catalog(meta):
    return {
        **info_of(meta),
        "files": [
            {
                "name": name.removeprefix("files/"),
                "size": target.length,
                "sha256": target.hashes["sha256"],
            }
            for name, target in sorted(meta.signed.targets.items())
            if name.startswith("files/")
        ],
    }
