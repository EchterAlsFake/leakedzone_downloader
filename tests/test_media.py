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


async def transfer(monkeypatch, folder, kind, payload, mp4):
    # Exercise the published client, replacing just the HTTP responses.
    link = media.parse_link(f"{PROFILE}/{kind}/12")
    playlist = media.ORIGIN + "/m3u8/demo.m3u8"
    source = "x" * 16 + base64.b64encode(playlist.encode()).decode()[::-1] + "y" * 16

    async def html(url, **kwargs):
        if url == playlist:
            return "#EXTM3U\n#EXTINF:1,\nhttps://stream-1-cdn.b-cdn.net/fixture.ts\n#EXT-X-ENDLIST"
        assert url == link.url
        return f'''<main id="content"><h1>Synthetic</h1><div id="media-player" data-bookmark-id="12"></div>
        <a data-fancybox href="/storage/images/test.png"><img></a>
        <div class="short-item" data-post-url="{url}"><video data-src="{source}"></video></div>
        </main><script>/* media-player */ file: f("{source}");</script>'''

    @asynccontextmanager
    async def stream(self, method, url, **kwargs):
        async def chunks():
            yield payload[:9]
            yield payload[9:]

        headers = {
            "content-type": "image/png" if kind == "photo" else "video/mp2t",
            "content-length": str(len(payload)),
        }
        yield SimpleNamespace(headers=headers, status_code=200, aiter_content=chunks)

    monkeypatch.setattr(downloads.AsyncSession, "stream", stream)
    async with Client() as client:
        monkeypatch.setattr(client, "_get_text", html)
        return await media.save(client, link, folder, mp4, lambda *_: None)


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

    async def download(url, dest, **kwargs):
        dest.write_bytes(b"partial")
        started.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(
        media.save(
            SimpleNamespace(download=download),
            media.Link("demo", "short", "1"),
            tmp_path,
            False,
            lambda *_: None,
        )
    )
    await started.wait()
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
