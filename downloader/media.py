"""URL-only input, catalogue reads and local file production. No Qt dependency."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import re
import shutil
import sys
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from base_api import BaseCore, MediaLoadError
from base_api.modules.config import RuntimeConfig
from leakedzone_api import Client, MediaSort, errors

ANDROID = sys.platform == "android" or "ANDROID_ARGUMENT" in os.environ
IOS = sys.platform == "ios"
MOBILE = ANDROID or IOS
ORIGIN = "https://leakedzone.com"
_ROUTE = re.compile(r"/([A-Za-z0-9_-][A-Za-z0-9_.-]*)(?:/(photo|video|short)/([0-9]+))?/?")
_RESERVED = {
    "feed",
    "creators",
    "shorts",
    "videos",
    "search",
    "user",
    "login",
    "logout",
    "register",
    "download",
    "m3u8",
    "discover",
    "settings",
    "premium",
    "support",
}


@dataclass(frozen=True)
class Link:
    handle: str
    kind: str = ""
    post_id: str = ""

    @property
    def url(self):
        suffix = f"/{self.kind}/{self.post_id}" if self.kind else ""
        return f"{ORIGIN}/{self.handle}{suffix}"

    @property
    def label(self):
        return f"{self.kind.title()} #{self.post_id}" if self.kind else self.handle


def parse_link(raw: str) -> Link:
    """Only explicit HTTPS post and profile URLs can enter the queue or browser."""
    raw = raw.strip()
    if any(c.isspace() or ord(c) < 32 or c == "\\" for c in raw):
        raise ValueError("Enter one full LeakedZone URL.")
    parts = urlsplit(raw)
    match = _ROUTE.fullmatch(parts.path)
    if (
        parts.scheme != "https"
        or parts.netloc.lower() != "leakedzone.com"
        or not match
        or match[1].lower() in _RESERVED
    ):
        raise ValueError("Enter a full https://leakedzone.com/ post or creator URL.")
    return Link(*match.groups(""))


def new_core():
    config = RuntimeConfig()
    config.request_delay = 1
    config.impersonation = ""
    return BaseCore(config)


async def browse(client: Client, profile: Link, kind: str, pages: int, sort: str):
    if profile.kind or not 1 <= pages:
        raise ValueError("Expected a creator URL and a positive page number.")
    creator = await client.get_creator(profile.url, load_html=False)
    listing = {
        "photo": creator.get_photos,
        "video": creator.get_videos,
        "short": creator.get_shorts,
    }[kind]
    rows = []
    async for post in listing(pages, sort=MediaSort(sort)):
        link = parse_link(post.url)
        if link.handle != profile.handle or link.kind != kind:
            raise errors.LayoutError("Unexpected post in profile.")
        info = []
        if post.duration_seconds is not None:
            minutes, seconds = divmod(post.duration_seconds, 60)
            info.append(f"{minutes}:{seconds:02}")
        if post.views is not None:
            info.append(f"{post.views:,} views")
        rows.append({"url": link.url, "title": link.label, "detail": "   ·   ".join(info)})
    return rows


def ffmpeg():
    if MOBILE:
        return "native" if importlib.util.find_spec("_ios_ffmpeg") else ""
    return shutil.which("ffmpeg") or ""


def describe_error(exc):
    if isinstance(exc, MediaLoadError) and exc.__cause__:
        return describe_error(exc.__cause__)
    if isinstance(exc, (errors.AccessDenied, errors.BotDetection)):
        return "Access denied or rate limited. Queue stopped."
    if isinstance(exc, errors.NotFound):
        return "Post or creator unavailable."
    if isinstance(exc, errors.LayoutError):
        return "Unrecognized page or unsupported media."
    if isinstance(exc, FileExistsError):
        return "File already exists. Choose another destination."
    if isinstance(exc, PermissionError):
        return "Cannot write to that folder."
    if isinstance(exc, OSError):
        return exc.strerror or "Check available space and folder permissions."
    if isinstance(exc, errors.DownloadError):
        return str(exc)
    if isinstance(exc, errors.NetworkError):
        return "Connection failed. Check your network and try again."
    return "Could not finish this request. Check the URL and try again."


async def mux(source, target, link, title):
    binary = ffmpeg()
    tags = {"title": title, "artist": link.handle, "comment": link.url}
    if not binary:
        raise errors.DownloadError("Install FFmpeg or choose MPEG-TS in Settings.")
    if binary == "native":
        import _ios_ffmpeg

        # The mobile extension releases the GIL but must finish before deleting its input.
        task = asyncio.create_task(
            asyncio.to_thread(_ios_ffmpeg.remux, str(source), str(target), tags, None)
        )
        try:
            if not await asyncio.shield(task):
                raise errors.DownloadError("FFmpeg found no audio or video.")
        except asyncio.CancelledError:
            with suppress(Exception):
                await task
            raise
        return
    metadata = [arg for key, value in tags.items() for arg in ("-metadata", f"{key}={value}")]
    proc = await asyncio.create_subprocess_exec(
        binary,
        "-nostdin",
        "-v",
        "error",
        "-f",
        "mpegts",
        "-i",
        str(source),
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        *metadata,
        str(target),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
        **({"creationflags": 0x08000000} if sys.platform == "win32" else {}),
    )
    try:
        if await proc.wait() or not target.stat().st_size:
            raise errors.DownloadError("FFmpeg could not create the MP4. Try MPEG-TS.")
    except asyncio.CancelledError:
        with suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        raise


def publish(source: Path, target: Path):
    # Reserve the name exclusively, including on volumes without hard links.
    target.touch(exist_ok=False)
    try:
        source.replace(target)
    except OSError:
        target.unlink(missing_ok=True)
        raise


async def save(client: Client, link: Link, folder: Path, mp4: bool, progress):
    if not link.kind:
        raise ValueError("Select a post first.")
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{link.handle}-{link.kind}-{link.post_id}"
    title = link.label
    if link.kind != "photo":
        if (folder / (name + (".mp4" if mp4 else ".ts"))).exists():
            raise FileExistsError()
        if mp4 and not ffmpeg():
            raise errors.DownloadError("Install FFmpeg or choose MPEG-TS in Settings.")
        if link.kind == "video" and mp4:
            progress("Reading title", 0)
            title = (await client.get_video(link.url)).title
    with TemporaryDirectory(prefix=".lz-", dir=folder) as temp:
        stage = Path(temp)

        async def watch():
            while True:
                with suppress(OSError):
                    size = sum(p.stat().st_size for p in stage.rglob("*") if p.is_file())
                    progress("Downloading", size)
                await asyncio.sleep(0.5)

        monitor = asyncio.create_task(watch())
        try:
            dest = stage if link.kind == "photo" else stage / "stream.ts"
            local = await client.download(link.url, dest, overwrite=True)
        finally:
            monitor.cancel()
            with suppress(asyncio.CancelledError):
                await monitor
        if link.kind != "photo" and mp4:
            progress("Writing MP4", local.stat().st_size)
            await mux(local, stage / "output.mp4", link, title)
            local = stage / "output.mp4"
        target = folder / (name + local.suffix)
        size = local.stat().st_size
        publish(local, target)
        return {"path": str(target), "title": title, "size": size}
