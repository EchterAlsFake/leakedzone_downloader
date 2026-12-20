"""URL-only input, catalogue reads and local file production. No Qt dependency."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import re
import shutil
import sys
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from base_api import BaseCore, MediaLoadError
from base_api.modules.config import RuntimeConfig
from curl_cffi.requests.exceptions import SSLError
from leakedzone_api import Client, MediaKind, MediaSort, errors
from leakedzone_api.modules import downloads, parsing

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


RETRY_DELAYS = (1, 2, 4)


def transient(exc):
    if isinstance(exc, MediaLoadError):
        return transient(exc.original_error)
    if isinstance(exc, errors.NetworkError):
        # The pinned client maps HTTP errors to text and suppresses curl's exception.
        if isinstance(exc.__context__, SSLError):
            return False
        status = re.search(r"HTTP (\d{3})", str(exc))
        return not status or int(status[1]) in {408, 500, 502, 503, 504}
    if isinstance(exc, errors.DownloadError):
        return str(exc) == "Empty or incomplete media response."
    return isinstance(exc, (TimeoutError, ConnectionError))


async def retry_network(operation, on_retry=None):
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            return await operation()
        except Exception as exc:
            if attempt == len(RETRY_DELAYS) or not transient(exc):
                raise
            delay = RETRY_DELAYS[attempt]
            if on_retry:
                on_retry(f"Retry {attempt + 1} of {len(RETRY_DELAYS)} in {delay}s")
            await asyncio.sleep(delay)


async def browse(client, profile, kind, pages, sort):
    return await retry_network(lambda: _browse(client, profile, kind, pages, sort))


async def _browse(client: Client, profile: Link, kind: str, pages: int, sort: str):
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
    if isinstance(exc, (errors.NetworkError, TimeoutError, ConnectionError)):
        return "Connection failed. Check your network and try again."
    if isinstance(exc, OSError):
        return exc.strerror or "Check available space and folder permissions."
    if isinstance(exc, errors.DownloadError):
        return str(exc)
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


class MediaSession(downloads.AsyncSession):
    """Observe the response length without bypassing the client's media validation."""

    length = 0

    @asynccontextmanager
    async def stream(self, *args, **kwargs):
        self.length = 0
        async with super().stream(*args, **kwargs) as response:
            length = response.headers.get("content-length", "")
            if not response.headers.get("content-encoding") and length.isdecimal():
                self.length = int(length)
            yield response


async def transfer_part(cdn, url, mime, output, progress, done, total):
    offset = output.tell()

    async def monitor():
        while True:
            await asyncio.sleep(0.5)
            # Only validated segments count. Bytes within this request
            # are useful for live speed even before the first one ends.
            estimate = offset * total / done if done else cdn.length * max(total, 1)
            progress("Downloading", output.tell(), done, total, estimate)

    async def attempt():
        if retrying:
            progress("Downloading", offset, done, total)
        monitor_task = asyncio.create_task(monitor())
        try:
            await downloads._transfer(cdn, url, mime, output)
        finally:
            monitor_task.cancel()
            await asyncio.gather(monitor_task, return_exceptions=True)

    retrying = False

    def retry(label):
        nonlocal retrying
        retrying = True
        output.seek(offset)
        output.truncate()
        progress(label, offset, done, total)

    await retry_network(attempt, retry)


async def transfer(cdn, urls, mime, target, progress):
    photo = mime != "video/mp2t"
    total = 0 if photo else len(urls)
    with target.open("wb") as output:
        progress("Downloading", 0, 0, total)
        for done, url in enumerate(urls):
            await transfer_part(cdn, url, mime, output, progress, done, total)
            if not photo:
                progress("Downloading", output.tell(), done + 1, total)


async def download(client: Client, link: Link, stage: Path, progress):
    # Reuse the pinned client's URL, playlist, MIME and integrity checks.
    photo = link.kind == "photo"

    def status(phase):
        progress(phase, 0)

    status("Reading post" if photo else "Reading playlist")
    main = parsing.content(await retry_network(lambda: client._html(link.url), status))
    title = link.label
    if photo:
        source = downloads._photo(main, link.post_id)
        suffix = Path(urlsplit(source).path).suffix.lower()
        mime = downloads._IMAGE_TYPES[suffix]
        urls = [source]
    else:
        kind = MediaKind(link.kind)
        playlist = downloads._playlist_url(main, link.url, kind)
        if kind == MediaKind.VIDEO:
            title = parsing.video(main, link.url).title
        text = await retry_network(
            lambda: client._get_text(playlist, playlist_for=link.url), status
        )
        urls = downloads._segments(text)
        mime, suffix = "video/mp2t", ".ts"

    # Keep catalogue cookies and credentials out of the CDN session.
    target = stage / ("media" + suffix)
    config = client.core.configuration
    async with MediaSession(
        proxy=config.proxy,
        proxy_auth=config.proxy_auth,
        trust_env=config.trust_env,
        verify=config.verify_ssl,
        timeout=config.timeout,
        discard_cookies=True,
    ) as cdn:
        await transfer(cdn, urls, mime, target, progress)
    return target, title


def basename(link):
    return f"{link.handle}-{link.kind}-{link.post_id}"


def output_names(link, mp4):
    suffixes = downloads._IMAGE_TYPES if link.kind == "photo" else [".mp4" if mp4 else ".ts"]
    return [basename(link) + suffix for suffix in suffixes]


async def save(client: Client, link: Link, folder: Path, mp4: bool, progress):
    if not link.kind:
        raise ValueError("Select a post first.")
    folder.mkdir(parents=True, exist_ok=True)
    if any((folder / name).exists() for name in output_names(link, mp4)):
        raise FileExistsError()
    if link.kind != "photo" and mp4 and not ffmpeg():
        raise errors.DownloadError("Install FFmpeg or choose MPEG-TS in Settings.")
    with TemporaryDirectory(prefix=".lz-", dir=folder) as temp:
        stage = Path(temp)
        local, title = await download(client, link, stage, progress)
        if link.kind != "photo" and mp4:
            progress("Writing MP4", local.stat().st_size)
            await mux(local, stage / "output.mp4", link, title)
            local = stage / "output.mp4"
        target = folder / (basename(link) + local.suffix)
        size = local.stat().st_size
        publish(local, target)
        return {"path": str(target), "title": title, "size": size}
