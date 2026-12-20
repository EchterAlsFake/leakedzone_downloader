"""Write completed downloads to a folder granted by the Android system picker."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QFile, QIODevice, QUrl

from . import media


def encoded(url: QUrl):
    return url.toString(QUrl.ComponentFormattingOption.FullyEncoded)


async def copy_document(source: Path, uri: str, *, exclusive=False):
    target = QFile(uri)
    with source.open("rb") as stream:
        if exclusive and target.exists():
            raise FileExistsError()
        if not target.open(QIODevice.WriteOnly | QIODevice.Truncate):
            raise PermissionError()
        try:
            while chunk := stream.read(1024 * 1024):
                offset = 0
                while offset < len(chunk):
                    count = target.write(chunk[offset:])
                    if count <= 0:
                        raise OSError()
                    offset += count
                await asyncio.sleep(0)
            if not target.flush():
                raise OSError()
        except BaseException:
            target.close()
            if exclusive:
                target.remove()
            raise
        finally:
            target.close()


async def save_document(client, link, folder, mp4, progress, tree):
    # FFmpeg requires seekable local files. Some Android providers expose pipes.
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder, prefix=".export-") as stage:
        result = await media.save(client, link, Path(stage), mp4, progress)
        source = Path(result["path"])
        uri = document_uri(tree, source.name)
        progress("Saving to folder", result["size"])
        await copy_document(source, uri, exclusive=True)
        return {**result, "path": uri}


def document_uri(tree, name):
    return tree.rstrip("/") + "/" + bytes(QUrl.toPercentEncoding(name)).decode()


def saved_file(path):
    if path.startswith("content://"):
        return QFile(path).exists()
    try:
        file = Path(path)
        return file.is_file() and file.stat().st_size > 0
    except OSError:
        return False


async def save_new(client, link, folder, mp4, progress, tree=""):
    # History may have been cleared, or the app may have exited after publishing.
    # Check provider paths on the I/O thread before making any network request.
    if tree:
        if any(saved_file(document_uri(tree, name)) for name in media.output_names(link, mp4)):
            return None
        return await save_document(client, link, folder, mp4, progress, tree)
    try:
        return await media.save(client, link, folder, mp4, progress)
    except FileExistsError:
        if any(saved_file(str(folder / name)) for name in media.output_names(link, mp4)):
            return None
        raise
