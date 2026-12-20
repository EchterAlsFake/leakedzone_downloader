"""One GUI-owned queue and one asyncio thread owning the HTTP sessions."""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from threading import Event, Thread

from leakedzone_api import Client
from PySide6.QtCore import Property, QFile, QIODevice, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from . import media


def amount(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} B"
        size /= 1024


class Worker:
    def __init__(self, emit):
        self.emit = emit
        self.ready = Event()
        self.thread = Thread(target=self.run, name="LeakedZone I/O")
        self.thread.start()
        self.ready.wait()

    def run(self):
        asyncio.run(self.serve())

    async def serve(self):
        self.loop = asyncio.get_running_loop()
        self.stop = asyncio.Event()
        self.tasks = {}
        # BaseCore creates its HTTP session lazily. No catalogue read on launch.
        async with media.new_core() as core, Client(core=core) as client:
            self.client = client
            self.ready.set()
            await self.stop.wait()
            for task in self.tasks.values():
                task.cancel()
            await asyncio.gather(*self.tasks.values(), return_exceptions=True)

    def start(self, key, func, *args):
        def launch():
            task = self.loop.create_task(func(self.client, *args))
            self.tasks[key] = task

            def done(task):
                self.tasks.pop(key, None)
                if task.cancelled():
                    self.emit(key, None, "Cancelled")
                elif exc := task.exception():
                    self.emit(key, None, media.describe_error(exc))
                else:
                    self.emit(key, task.result(), "")

            task.add_done_callback(done)

        self.loop.call_soon_threadsafe(launch)

    def cancel(self, key):
        def cancel():
            if key in self.tasks:
                self.tasks[key].cancel()

        self.loop.call_soon_threadsafe(cancel)

    def close(self):
        if self.thread.is_alive():
            self.loop.call_soon_threadsafe(self.stop.set)
            self.thread.join()


class Controller(QObject):
    changed = Signal()
    progressChanged = Signal()
    message = Signal(str)
    added = Signal()
    showProfile = Signal()
    _result = Signal(str, object, str)
    _bytes = Signal(str, str)

    def __init__(self, state_path: Path, folder: Path, worker=Worker):
        super().__init__()
        self.state_path = state_path
        self._folder = folder
        self._mp4 = bool(media.ffmpeg())
        self.jobs = []
        self.completed = []
        self._active = ""
        self._running = False
        self._progress = ""
        self.profile = None
        self._posts = []
        self._busy = False
        self._more = False
        self._error = ""
        self.request = 0
        self._restore()
        self._result.connect(self.finish)
        self._bytes.connect(self.update_progress)
        self.worker = worker(self._result.emit)

    def _restore(self):
        if not self.state_path.exists():
            return
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            if not media.MOBILE:
                self._folder = Path(state["folder"])
            self._mp4 = bool(state["mp4"]) and bool(media.ffmpeg())
            for url in state["queue"]:
                self._enqueue(media.parse_link(url))
            for item in state["history"]:
                link = media.parse_link(item["url"])
                path = Path(item["path"])
                if media.MOBILE:
                    path = self._folder / path.name
                if (
                    link.kind
                    and path.is_absolute()
                    and path.suffix.lower()
                    in {".jpg", ".jpeg", ".webp", ".gif", ".png", ".ts", ".mp4"}
                ):
                    self.completed.append({**item, "path": str(path)})
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self._error = "Could not read the previous session."

    def persist(self):
        self.changed.emit()
        try:
            self.state_path.parent.mkdir(exist_ok=True, parents=True)
            data = {
                "folder": str(self._folder),
                "mp4": self._mp4,
                "queue": [item["url"] for item in self.jobs],
                "history": self.completed,
            }
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            tmp.replace(self.state_path)
        except OSError:
            self.message.emit("Cannot save the queue. Check available disk space.")

    def _enqueue(self, link):
        if not link.kind or any(item["url"] == link.url for item in self.jobs):
            return False
        self.jobs.append(
            {
                "url": link.url,
                "handle": link.handle,
                "kind": link.kind,
                "title": link.label,
                "error": "",
            }
        )
        return True

    queue = Property("QVariantList", lambda self: self.jobs, notify=changed)
    history = Property("QVariantList", lambda self: self.completed, notify=changed)
    active = Property(str, lambda self: self._active, notify=changed)
    running = Property(bool, lambda self: self._running, notify=changed)
    progress = Property(str, lambda self: self._progress, notify=progressChanged)
    folder = Property(str, lambda self: str(self._folder), notify=changed)
    mp4 = Property(bool, lambda self: self._mp4, notify=changed)
    hasFFmpeg = Property(bool, lambda self: bool(media.ffmpeg()), constant=True)
    mobile = Property(bool, lambda self: media.MOBILE, constant=True)
    android = Property(bool, lambda self: media.ANDROID, constant=True)
    handle = Property(str, lambda self: self.profile.handle if self.profile else "", notify=changed)
    posts = Property("QVariantList", lambda self: self._posts, notify=changed)
    busy = Property(bool, lambda self: self._busy, notify=changed)
    more = Property(bool, lambda self: self._more, notify=changed)
    error = Property(str, lambda self: self._error, notify=changed)

    @Slot(result=str)
    def paste(self):
        return QGuiApplication.clipboard().text().strip()

    @Slot(str)
    def submit(self, value):
        try:
            link = media.parse_link(value)
        except ValueError:
            self.message.emit("Enter a full HTTPS URL for a LeakedZone post or creator.")
            return
        if not link.kind:
            self.profile = link
            self.showProfile.emit()
            self.listPosts("video", "", False)
        elif self._enqueue(link):
            self.persist()
            self.added.emit()
        else:
            self.message.emit("This post is already in your queue.")

    @Slot(str, str, bool)
    def listPosts(self, kind, sort, more):
        if not self.profile:
            return
        self.stopBrowse()
        self.pages = self.pages + 1 if more else 1
        self._busy = True
        self._error = ""
        if not more:
            self._posts = []
        self.changed.emit()
        self.worker.start(
            f"browse{self.request}", media.browse, self.profile, kind, self.pages, sort
        )

    @Slot()
    def stopBrowse(self):
        if self._busy:
            self.worker.cancel(f"browse{self.request}")
        self.request += 1
        self._busy = False

    @Slot("QVariantList")
    def selectPosts(self, urls):
        chosen = set(urls)
        count = sum(
            self._enqueue(media.parse_link(p["url"])) for p in self._posts if p["url"] in chosen
        )
        self.persist()
        self.added.emit()
        self.message.emit(f"Added {count} to the queue." if count else "Already in the queue.")

    @Slot()
    def toggle(self):
        self._running = not self._running
        self.advance()

    def advance(self):
        if self._running and not self._active:
            row = next((x for x in self.jobs if not x["error"]), None)
            if row:
                url = self._active = row["url"]
                self.update_progress(url, "Preparing")

                def progress(phase, size):
                    self._bytes.emit(url, phase + ("  ·  " + amount(size) if size else ""))

                self.worker.start(
                    url, media.save, media.parse_link(url), self._folder, self._mp4, progress
                )
            else:
                self._running = False
                if self.jobs:
                    self.message.emit("Retry or remove the remaining items.")
        self.changed.emit()

    @Slot(str, str)
    def update_progress(self, url, text):
        if url == self._active:
            self._progress = text
            self.progressChanged.emit()

    @Slot(str, object, str)
    def finish(self, key, result, error):
        if key == "export":
            self.message.emit(
                "Export failed. Choose another location." if error else "File exported."
            )
            return
        if key.startswith("browse"):
            if key != f"browse{self.request}":
                return
            self._busy = False
            self._error = error
            if not error:
                self._more = len(result) > len(self._posts)
                self._posts = result
            elif self.pages > 1:
                self.pages -= 1
            self.changed.emit()
            return
        if key != self._active:
            return
        row = next(x for x in self.jobs if x["url"] == key)
        self._active = ""
        if error:
            row["error"] = error
            if error != "Cancelled":
                self._running = False
                self.message.emit(error)
        else:
            self.jobs.remove(row)
            self.completed.insert(
                0,
                {
                    **row,
                    **result,
                    "detail": amount(result["size"])
                    + "  ·  "
                    + datetime.now().strftime("%d %b %Y, %H:%M"),
                },
            )
            self.message.emit("Saved " + Path(result["path"]).name)
        self.persist()
        self.advance()

    @Slot(str)
    def remove(self, url):
        if self._active == url:
            self.worker.cancel(url)
        else:
            self.jobs = [x for x in self.jobs if x["url"] != url]
            self.persist()

    @Slot(str)
    def retry(self, url):
        for row in self.jobs:
            if row["url"] == url:
                row["error"] = ""
                self._running = True
                self.advance()
                return

    @Slot()
    def clearHistory(self):
        self.completed.clear()
        self.persist()

    @Slot(str)
    def openFile(self, path):
        target = Path(path) if path else self._folder
        if not path:
            try:
                target.mkdir(parents=True, exist_ok=True)
            except OSError:
                self.message.emit("Cannot access the download folder.")
                return
        if not target.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
            self.message.emit("Cannot open this file or folder.")

    @Slot(str, QUrl)
    def exportFile(self, path, url):
        if (
            not media.ANDROID
            or url.scheme() != "content"
            or not any(x["path"] == path for x in self.completed)
        ):
            self.message.emit("Choose an Android document destination.")
            return

        async def export(client):
            target = QFile(url.toString())
            with Path(path).open("rb") as source:
                if not target.open(QIODevice.WriteOnly):
                    raise OSError()
                try:
                    while chunk := source.read(1024 * 1024):
                        if target.write(chunk) != len(chunk):
                            raise OSError()
                        await asyncio.sleep(0)
                    if not target.flush():
                        raise OSError()
                finally:
                    target.close()

        self.worker.start("export", export)

    @Slot(QUrl)
    def setFolder(self, url):
        if not media.MOBILE and url.isLocalFile() and Path(url.toLocalFile()).is_dir():
            self._folder = Path(url.toLocalFile())
            self.persist()

    @Slot(bool)
    def setMp4(self, enabled):
        self._mp4 = enabled and bool(media.ffmpeg())
        self.persist()

    @Slot()
    def close(self):
        self.worker.close()
