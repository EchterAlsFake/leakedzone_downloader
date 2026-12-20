import asyncio
import base64
import json
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from leakedzone_api import Client
from leakedzone_api.modules import downloads

from downloader import media, storage

PROFILE = media.ORIGIN + "/demo"


@pytest.mark.parametrize(
    "text",
    [
        "demo",
        "@demo",
        "http://leakedzone.com/demo",
        "//leakedzone.com/demo",
        PROFILE + "/video",
        PROFILE + "/photo/1/extra",
        "https://leakedzone.com.evil/demo",
        "https://fake@leakedzone.com/demo",
        media.ORIGIN + "/search?q=foo",
        media.ORIGIN + "/creators",
        PROFILE + "\n" + PROFILE,
        PROFILE + "/short/abc",
        media.ORIGIN + "/..",
        PROFILE + "%2fvideo%2f1",
        "https://leakedzone.com:444/demo",
    ],
)
def test_url_only(text):
    with pytest.raises(ValueError):
        media.parse_link(text)


def test_canonical():
    assert (
        media.parse_link("  " + PROFILE + "/video/12/?ref=tracking#foo ").url
        == PROFILE + "/video/12"
    )
    assert media.parse_link(PROFILE + "/").handle == "demo"


async def test_profile(monkeypatch):
    async with Client() as client:

        async def html(url, **kwargs):
            assert url.startswith(PROFILE + "/video")
            return '<main id="content"><a href="/demo/video/12"><span>1:03</span> 23 views</a><a href="/else/video/13"></a></main>'

        monkeypatch.setattr(client, "_get_text", html)
        posts = await media.browse(client, media.parse_link(PROFILE), "video", 1, "views")
        assert posts == [
            dict(url=PROFILE + "/video/12", title="Video #12", detail="1:03   ·   23 views")
        ]


@pytest.fixture
def clip(tmp_path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Needs FFmpeg and ffprobe")
    output = tmp_path / "fixture.ts"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=128x72:rate=20",
            "-t",
            "1",
            "-c:v",
            "mpeg2video",
            "-f",
            "mpegts",
            str(output),
        ],
        check=True,
    )
    return output.read_bytes()


async def transfer(monkeypatch, folder, kind, payload, mp4, progress=lambda *_: None):
    # Exercise the published client, replacing just the HTTP responses.
    link = media.parse_link(f"{PROFILE}/{kind}/12")
    parts = payload if isinstance(payload, list) else [payload]
    playlist = media.ORIGIN + "/m3u8/demo.m3u8"
    source = "x" * 16 + base64.b64encode(playlist.encode()).decode()[::-1] + "y" * 16

    async def html(url, **kwargs):
        if url == playlist:
            entries = "".join(
                f"#EXTINF:1,\nhttps://stream-1-cdn.b-cdn.net/{index}.ts\n"
                for index in range(len(parts))
            )
            return "#EXTM3U\n" + entries + "#EXT-X-ENDLIST"
        assert url == link.url
        return f'''<main id="content"><h1>Synthetic</h1><div id="media-player" data-bookmark-id="12"></div>
        <a data-fancybox href="/storage/images/test.png"><img></a>
        <div class="short-item" data-post-url="{url}"><video data-src="{source}"></video></div>
        </main><script>/* media-player */ file: f("{source}");</script>'''

    @asynccontextmanager
    async def stream(self, method, url, **kwargs):
        part = parts[0] if kind == "photo" else parts[int(Path(url).stem)]

        async def chunks():
            yield part[:9]
            yield part[9:]

        headers = {
            "content-type": "image/png" if kind == "photo" else "video/mp2t",
            "content-length": str(len(part)),
        }
        yield SimpleNamespace(headers=headers, status_code=200, aiter_content=chunks)

    monkeypatch.setattr(downloads.AsyncSession, "stream", stream)
    async with Client() as client:
        monkeypatch.setattr(client, "_get_text", html)
        return await media.save(client, link, folder, mp4, progress)


@pytest.mark.parametrize("kind", ["video", "short"])
async def test_remux(tmp_path, monkeypatch, clip, kind):
    result = await transfer(monkeypatch, tmp_path, kind, clip, True)
    tags = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format_tags=title,artist,comment",
                "-of",
                "json",
                result["path"],
            ]
        )
    )["format"]["tags"]
    assert tags == {
        "artist": "demo",
        "title": "Synthetic" if kind == "video" else "Short #12",
        "comment": f"{PROFILE}/{kind}/12",
    }
    with pytest.raises(FileExistsError):
        await transfer(monkeypatch, tmp_path, kind, clip, True)


async def test_photo_and_raw_stream(tmp_path, monkeypatch):
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )
    for kind, body in [("photo", png), ("short", b"G" + bytes(187))]:
        result = await transfer(monkeypatch, tmp_path, kind, body, False)
        assert Path(result["path"]).read_bytes() == body
        with pytest.raises(FileExistsError):
            await transfer(monkeypatch, tmp_path, kind, body, False)


async def test_partial_and_cancel(tmp_path, monkeypatch):
    with pytest.raises(media.errors.DownloadError):
        await transfer(monkeypatch, tmp_path, "short", b"G" + bytes(186), False)
    started = asyncio.Event()

    async def stalled_segment(cdn, url, mime, output):
        output.write(b"partial")
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(downloads, "_transfer", stalled_segment)
    task = asyncio.create_task(transfer(monkeypatch, tmp_path, "short", b"", False))
    await asyncio.wait_for(started.wait(), timeout=2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not list(tmp_path.iterdir())


async def test_document_copy(tmp_path):
    source, dest = tmp_path / "in", tmp_path / "out"
    source.write_bytes(b"123" * 500000)
    await storage.copy_document(source, str(dest), exclusive=True)
    assert source.read_bytes() == dest.read_bytes()
    with pytest.raises(FileExistsError):
        await storage.copy_document(source, str(dest), exclusive=True)


@pytest.mark.parametrize("kind", ["video", "short"])
async def test_progress_counts_whole_segments(tmp_path, monkeypatch, kind):
    packet = b"G" + bytes(187)
    parts = [packet, packet * 4, packet * 2]
    events = []
    result = await transfer(
        monkeypatch, tmp_path, kind, parts, False, lambda *args: events.append(args)
    )
    assert events == [
        ("Reading playlist", 0),
        ("Downloading", 0, 0, 3),
        ("Downloading", 188, 1, 3),
        ("Downloading", 940, 2, 3),
        ("Downloading", 1316, 3, 3),
    ]
    assert Path(result["path"]).read_bytes() == b"".join(parts)


async def test_incomplete_segment_never_counts(tmp_path, monkeypatch):
    events = []
    parts = [b"G" + bytes(187), b"G" + bytes(25)]
    with pytest.raises(media.errors.DownloadError):
        await transfer(
            monkeypatch, tmp_path, "video", parts, False, lambda *args: events.append(args)
        )
    assert events[-1] == ("Downloading", 188, 1, 2)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["photo", "video"])
async def test_retry_rewinds_only_failed_request(tmp_path, monkeypatch, kind):
    packet = b"G" + bytes(187)
    original = downloads._transfer
    calls, events = [], []
    fail_at = 1 if kind == "photo" else 2

    async def interrupted(cdn, url, mime, output):
        calls.append(url)
        if len(calls) == fail_at:
            output.write(b"partial")
            raise media.errors.NetworkError("Unexpected HTTP 503.")
        await original(cdn, url, mime, output)

    monkeypatch.setattr(media, "RETRY_DELAYS", (0,))
    monkeypatch.setattr(downloads, "_transfer", interrupted)
    result = await transfer(
        monkeypatch,
        tmp_path,
        kind,
        [packet, packet * 2],
        False,
        lambda *args: events.append(args),
    )
    assert calls[-1] == calls[-2] and len(calls) == fail_at + 1
    assert Path(result["path"]).read_bytes() == packet * (1 if kind == "photo" else 3)
    assert any(event[0].startswith("Retry 1") for event in events)


@pytest.mark.parametrize(
    "error",
    [
        media.errors.AccessDenied("HTTP 429"),
        media.errors.BotDetection(),
        media.errors.NotFound(),
        media.errors.NetworkError("Unexpected HTTP 400."),
        media.errors.LayoutError(),
        media.errors.DownloadError("Invalid MPEG-TS segment."),
        PermissionError(),
        FileExistsError(),
    ],
)
async def test_no_retry_permanent_errors(error):
    calls = []

    async def fail():
        calls.append(1)
        raise error

    with pytest.raises(type(error)):
        await media.retry_network(fail)
    assert len(calls) == 1


async def test_retry_limit_and_cancellation(monkeypatch):
    waits = []

    async def fail():
        raise TimeoutError()

    async def wait(seconds):
        waits.append(seconds)

    monkeypatch.setattr(asyncio, "sleep", wait)
    with pytest.raises(TimeoutError):
        await media.retry_network(fail)
    assert waits == [1, 2, 4]
    started = asyncio.Event()
    monkeypatch.setattr(asyncio, "sleep", lambda _: asyncio.Event().wait())
    task = asyncio.create_task(media.retry_network(fail, lambda _: started.set()))
    await asyncio.wait_for(started.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.parametrize("kind,ext", [("photo", "png"), ("short", "ts"), ("video", "ts")])
async def test_existing_destination_skips_without_network(tmp_path, kind, ext):
    link = media.parse_link(f"{PROFILE}/{kind}/12")
    path = tmp_path / f"demo-{kind}-12.{ext}"
    path.write_bytes(b"already here")
    assert await storage.save_new(None, link, tmp_path, False, None) is None
    assert path.read_bytes() == b"already here"
