import asyncio
import base64
import hashlib
import http.client
import shutil
import sys
from datetime import UTC, datetime, timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from securesystemslib.signer import CryptoSigner
from tuf.api.exceptions import LengthOrHashMismatchError, UnsignedMetadataError
from tuf.api.metadata import Metadata, Root

from downloader import media, release, updates
from downloader.version import build_number
from server.app import application
from tools import publish

INFO = dict(
    package=release.COMPONENT,
    channel="stable",
    version="2.0.0",
    timestamp=1704067200,
    notes="Update",
)
HEADERS = {"Authorization": "Bearer testing"}
FEED = "/repo/stable/release.json"


@pytest.fixture
def signed(tmp_path, monkeypatch):
    private = Ed25519PrivateKey.generate()
    signer = CryptoSigner(private)
    root = Metadata(Root(expires=datetime.now(UTC) + timedelta(days=5)))
    root.signed.add_key(signer.public_key, "targets")
    root.signed.add_key(signer.public_key, "root")
    root.sign(signer)
    path = tmp_path / "root.json"
    path.write_bytes(root.to_bytes())
    monkeypatch.setattr(release, "ROOT", path)
    folder = tmp_path / "release"
    repo = folder / "repo/linux-x64"
    component = repo / release.COMPONENT
    component.mkdir(parents=True)
    (component / "2.0.0data.7z").write_bytes(b"test data")
    (repo / "Updates.xml").write_text(f"""<Updates><PackageUpdate>
        <Name>{release.COMPONENT}</Name><Version>2.0.0</Version>
        <ReleaseDate>2024-01-01</ReleaseDate><DownloadableArchives>data.7z</DownloadableArchives>
        </PackageUpdate></Updates>""")
    (folder / "files").mkdir()
    (folder / "files/LeakedZone-android-arm64-v8a.apk").write_bytes(b"APK")
    (folder / "files/LeakedZone-ios-arm64.ipa").write_bytes(b"IPA")
    meta = publish.inventory(folder, INFO.copy())
    key = base64.b64encode(private.private_bytes_raw()).decode()
    return meta, key, signer


@pytest.fixture
async def origin(tmp_path, monkeypatch):
    digest = hashlib.sha256(b"testing").hexdigest()
    async with TestClient(TestServer(application(tmp_path / "data", digest))) as client:
        site = str(client.make_url("/")).rstrip("/")
        monkeypatch.setattr(updates, "SITE", site)
        monkeypatch.setattr(updates, "FEED", site + FEED)
        monkeypatch.setattr(updates, "CATALOG", site + "/api/releases/stable")
        yield client


async def upload(client, tmp_path, meta):
    for name, target in meta.signed.targets.items():
        path = "/ci/objects/" + target.hashes["sha256"]
        data = (tmp_path / "release" / name).read_bytes()
        assert (await client.put(path, data=b"corruption", headers=HEADERS)).status == 400
        assert (await client.put(path, data=data, headers=HEADERS)).status == 204


async def test_publication_install_and_replay(origin, tmp_path, monkeypatch, signed):
    monkeypatch.setattr(updates, "platform_id", lambda: "linux-x64")
    meta, key, _ = signed
    blob = publish.sign(meta, key)
    cache = tmp_path / "cache"
    assert await updates.check(None, cache) is None
    assert (await origin.put("/ci/stable", data=blob)).status == 401
    assert (await origin.put("/ci/stable", data=b"{}", headers=HEADERS)).status == 400
    assert (await origin.put("/ci/stable", data=blob, headers=HEADERS)).status == 409
    await upload(origin, tmp_path, meta)
    assert (await origin.put("/ci/stable", data=blob, headers=HEADERS)).status == 204
    assert (await origin.put("/ci/stable", data=blob, headers=HEADERS)).status == 409
    assert await (await origin.get(FEED)).read() == blob
    offer = await updates.check(None, cache)
    assert offer["version"] == "2.0.0"
    progress = []
    staged = await updates.stage(None, cache, offer, progress.append)
    assert (staged / release.COMPONENT / "2.0.0data.7z").read_bytes() == b"test data"
    assert progress[-1] == 100
    meta.signed.version += 1
    refreshed = publish.sign(meta, key)
    assert (await origin.put("/ci/stable", data=refreshed, headers=HEADERS)).status == 204
    assert await updates.check(None, cache) == offer
    meta.signed.version += 1
    release.info_of(meta)["notes"] = "changed"
    assert (
        await origin.put("/ci/stable", data=publish.sign(meta, key), headers=HEADERS)
    ).status == 409
    (tmp_path / "data/stable.json").write_bytes(blob)
    with pytest.raises(ValueError, match="rollback"):
        await updates.check(None, cache)


async def test_mobile_staging(origin, tmp_path, monkeypatch, signed):
    meta, key, _ = signed
    await upload(origin, tmp_path, meta)
    assert (
        await origin.put("/ci/stable", data=publish.sign(meta, key), headers=HEADERS)
    ).status == 204
    cache = tmp_path / "cache"
    monkeypatch.setattr(media, "IOS", True)
    assert (await updates.check(None, cache))["version"] == "2.0.0"
    monkeypatch.setattr(media, "IOS", False)
    monkeypatch.setattr(media, "ANDROID", True)
    monkeypatch.setenv("LZ_ABI", "arm64-v8a")
    monkeypatch.setenv("ANDROID_PRIVATE", str(tmp_path))
    offer = await updates.check(None, cache)
    path = await updates.stage(None, cache, offer, lambda percent: None)
    assert path.read_bytes() == b"APK"
    path.unlink()
    target = next(iter(offer["targets"].values()))
    (tmp_path / "data/objects" / target.hashes["sha256"]).write_bytes(b"BAD")
    with pytest.raises(LengthOrHashMismatchError):
        await updates.stage(None, cache, offer, lambda percent: None)
    assert not path.exists() and not list(cache.glob("install-*"))
    stale = dict(offer, version="3.0.0")
    with pytest.raises(ValueError, match="changed"):
        await updates.stage(None, cache, stale, lambda percent: None)
    monkeypatch.setattr(updates, "VERSION", "2.0.0")
    assert await updates.check(None, cache) is None


def test_bad_signature_and_expiry(signed):
    meta, key, signer = signed
    blob = publish.sign(meta, key)
    with pytest.raises(UnsignedMetadataError):
        release.verify(blob.replace(b"Update", b"edited"))
    meta.signed.expires = datetime.now(UTC) - timedelta(hours=1)
    meta.sign(signer)
    with pytest.raises(ValueError, match="Expired"):
        release.verify(meta.to_bytes())
    release.info_of(meta)["channel"] = "other"
    with pytest.raises(ValueError, match="identity"):
        publish.sign(meta, key)


def test_wrong_ifw(signed, tmp_path):
    repo = tmp_path / "release/repo/linux-x64"
    with pytest.raises(ValueError, match="repository"):
        updates.validate_ifw(repo, dict(INFO, version="1.0.0"))
    xml = repo / "Updates.xml"
    xml.write_text(xml.read_text().replace("data.7z", "../data.7z"))
    with pytest.raises(ValueError, match="path"):
        updates.validate_ifw(repo, INFO)


@pytest.mark.parametrize("name", ["../x", "/x", "a//b", "a/./b", "a\\b", "pkg:foo", "a/%2e", "a/."])
def test_paths(name):
    with pytest.raises(ValueError):
        release.safe_name(name)


def test_version_numbers():
    assert build_number("1.2.999") < build_number("1.3.0") < build_number("2.0.0")
    for value in ["v2.0.0", "1.02.3", "1.0", "0.0.1000", "2.0.0-rc", "1.2.3\n"]:
        with pytest.raises(ValueError):
            build_number(value)


@pytest.fixture
def complete_release(tmp_path, signed):
    folder = tmp_path / "release"
    files = folder / "files"
    for tag in ("windows-x64", "macos-x64", "macos-arm64"):
        shutil.copytree(folder / "repo/linux-x64", folder / "repo" / tag)
    for tag in (
        "linux-x64",
        "windows-x64",
        "macos-x64",
        "macos-arm64",
        "windows-arm64",
        "linux-arm64",
    ):
        ext = "tar.gz" if tag.startswith("linux") else "zip"
        (files / f"LeakedZone-{tag}-Portable.{ext}").write_bytes(tag.encode())
    for setup in (
        "linux-x64-Setup.run",
        "windows-x64-Setup.exe",
        "macos-x64-Setup.dmg",
        "macos-arm64-Setup.dmg",
    ):
        (files / ("LeakedZone-" + setup)).write_bytes(setup.encode())
    with pytest.raises(ValueError, match="missing release files"):
        publish.validate_files(folder, INFO)
    for abi in ("x86", "x86_64", "armeabi-v7a"):
        (files / f"LeakedZone-android-{abi}.apk").write_bytes(abi.encode())

    return folder


@pytest.fixture
def local_publisher(origin, monkeypatch, signed):
    _, key, _ = signed
    uploads = []

    class LocalConnection(http.client.HTTPConnection):
        def __init__(self, host, timeout):
            assert host == "127.0.0.1"
            super().__init__("127.0.0.1", origin.port, timeout=timeout)

        def request(self, method, url, *args, **kwargs):
            if method == "PUT" and url.startswith("/ci/objects/"):
                uploads.append(url)
            super().request(method, url, *args, **kwargs)

    monkeypatch.setattr(http.client, "HTTPSConnection", LocalConnection)
    monkeypatch.setattr(publish, "SITE", updates.SITE)
    monkeypatch.setenv("WEBSITE_RELEASE_TOKEN", "testing")
    monkeypatch.setenv("CLI_UPDATE_SIGNING_KEY", key)
    for name in ("notes", "timestamp", "version"):
        monkeypatch.setenv("RELEASE_" + name.upper(), str(INFO[name]))
    return uploads


async def test_complete_release_and_renewal(origin, complete_release, local_publisher, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["publish", "--folder", str(complete_release)])
    await asyncio.to_thread(publish.main)
    first = release.verify(await (await origin.get(FEED)).read())
    assert release.info_of(first) == INFO
    assert len(local_publisher) == len(first.signed.targets) == 23
    with pytest.raises(ValueError, match="newer release"):
        await asyncio.to_thread(publish.main)
    monkeypatch.setattr(sys, "argv", ["publish", "--refresh"])
    await asyncio.to_thread(publish.main)
    assert len(local_publisher) == 23
    second = release.verify(await (await origin.get(FEED)).read())
    assert first.signed.targets == second.signed.targets
    assert (first.signed.version, second.signed.version) == (1, 2)

    catalog = await (await origin.get("/api/releases/stable")).json()
    assert len(catalog["files"]) == 15
    for item in catalog["files"]:
        url = f"/downloads/{catalog['version']}/files/{item['name']}"
        response = await origin.get(url)
        body = await response.read()
        assert response.status == 200 and len(body) == item["size"]
        assert hashlib.sha256(body).hexdigest() == item["sha256"]
        partial = await origin.get(url, headers={"Range": "bytes=1-2"})
        assert partial.status == 206 and await partial.read() == body[1:3]


async def test_all_update_clients(tmp_path, complete_release, local_publisher, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["publish", "--folder", str(complete_release)])
    await asyncio.to_thread(publish.main)
    cache = tmp_path / "cache"
    with monkeypatch.context() as desktop:
        for tag in (*release.DESKTOP, "windows-arm64", "linux-arm64"):
            desktop.setattr(updates, "platform_id", lambda tag=tag: tag)
            offer = await updates.check(None, cache)
            assert offer["version"] == INFO["version"]
            if tag in release.DESKTOP:
                assert set(offer["targets"]) == {
                    f"repo/{tag}/Updates.xml",
                    f"repo/{tag}/{release.COMPONENT}/2.0.0data.7z",
                }
                staged = await updates.stage(None, cache, offer, lambda percent: None)
                assert (staged / ".version").read_text() == INFO["version"]
            else:
                assert not offer["targets"]
    with monkeypatch.context() as android:
        android.setattr(media, "ANDROID", True)
        android.setenv("ANDROID_PRIVATE", str(tmp_path))
        for abi in release.ANDROID:
            android.setenv("LZ_ABI", abi)
            offer = await updates.check(None, cache)
            apk = await updates.stage(None, cache, offer, lambda percent: None)
            assert (
                apk.read_bytes()
                == (complete_release / f"files/LeakedZone-android-{abi}.apk").read_bytes()
            )
    monkeypatch.setattr(media, "IOS", True)
    assert (await updates.check(None, cache))["version"] == INFO["version"]
