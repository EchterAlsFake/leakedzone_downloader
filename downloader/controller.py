"""One GUI-owned queue and one asyncio thread owning the HTTP sessions."""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from threading import Event, Thread

from leakedzone_api import Client
from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from . import media, storage
from .progress import Progress, amount
from .update_ui import UpdateUI

MAX_DOWNLOADS = 4


class Worker:
    def __init__(self, emit):
        self.emit = emit
        self.ready = Event()
        self.error = None
        self.thread = Thread(target=self.run, name="LeakedZone I/O")
        self.thread.start()
        self.ready.wait()
        if self.error:
            raise self.error

    def run(self):
        try:
            asyncio.run(self.serve())
        except Exception as exc:
            if self.ready.is_set():
                raise
            self.error = exc
        finally:
            self.ready.set()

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
    _transfer_progress = Signal(str, object)

    def __init__(self, state_path: Path, folder: Path, worker=Worker):
        super().__init__()
        self.state_path = state_path
        self._default = self._folder = folder
        self._tree = ""
        self._mp4 = bool(media.ffmpeg())
        self.jobs = []
        self.completed = []
        self._active = {}
        self._limit = 1
        self._running = False
        self.profile = None
        self._posts = []
        self._busy = False
        self._more = False
        self._error = ""
        self.request = 0
        self._auto = True
        self._updates = UpdateUI(self)
        if media.IOS:
            import _ios_folder

            self._ios_picker = _ios_folder
            location = _ios_folder.restore()
            if location.startswith("/"):
                self._folder = Path(location)
            elif location:
                QTimer.singleShot(
                    500, lambda: self.message.emit("Folder access expired. Using app storage.")
                )
        self._restore()
        self._result.connect(self.finish)
        self._transfer_progress.connect(self.update_progress)
        self.worker = worker(self._result.emit)

    def _restore(self):
        if not self.state_path.exists():
            return
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            if media.ANDROID and str(state.get("tree", "")).startswith("content://"):
                self._tree = state["tree"]
            elif not media.MOBILE:
                self._folder = Path(state["folder"])
            self._mp4 = bool(state["mp4"]) and bool(media.ffmpeg())
            self._auto = state.get("autoUpdates", True) is True
            limit = state.get("concurrency")
            if type(limit) is int and 1 <= limit <= MAX_DOWNLOADS:
                self._limit = limit
            for item in state["history"]:
                link = media.parse_link(item["url"])
                path = Path(item["path"])
                document = media.ANDROID and item["path"].startswith("content://")
                if media.ANDROID and not document or media.IOS and item.get("in_app", True):
                    path = self._default / path.name
                if (
                    link.kind
                    and (document or path.is_absolute())
                    and path.suffix.lower()
                    in {".jpg", ".jpeg", ".webp", ".gif", ".png", ".ts", ".mp4"}
                ):
                    self.completed.append({**item, "path": item["path"] if document else str(path)})
            for url in state["queue"]:
                self._enqueue(media.parse_link(url))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            self._error = "Could not read the previous session."

    def persist(self):
        self.changed.emit()
        try:
            self.state_path.parent.mkdir(exist_ok=True, parents=True)
            data = {
                "folder": str(self._folder),
                "tree": self._tree,
                "mp4": self._mp4,
                "autoUpdates": self._auto,
                "concurrency": self._limit,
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
            return "Already queued"
        if any(
            item["url"] == link.url and storage.saved_file(item["path"]) for item in self.completed
        ):
            return "Already downloaded"
        self.jobs.append(
            {
                "url": link.url,
                "handle": link.handle,
                "kind": link.kind,
                "title": link.label,
                "error": "",
            }
        )
        return ""

    updater = Property(QObject, lambda self: self._updates, constant=True)
    autoUpdates = Property(bool, lambda self: self._auto, notify=changed)

    @Slot(bool)
    def setAutoUpdates(self, enabled):
        self._auto = enabled
        self.persist()

    queue = Property("QVariantList", lambda self: self.jobs, notify=changed)
    history = Property("QVariantList", lambda self: self.completed, notify=changed)
    running = Property(bool, lambda self: self._running, notify=changed)
    concurrency = Property(int, lambda self: self._limit, notify=changed)
    maxConcurrency = Property(int, lambda self: MAX_DOWNLOADS, constant=True)
    transfers = Property("QVariantMap", lambda self: self._active, notify=progressChanged)

    @property
    def active(self):
        return next(iter(self._active), "")

    @property
    def progress(self):
        return self._active[self.active]["label"] if self._active else ""

    @property
    def segmentsDone(self):
        return self._active[self.active]["done"] if self._active else 0

    @property
    def segmentsTotal(self):
        return self._active[self.active]["total"] if self._active else 0

    @Property(str, notify=changed)
    def folder(self):
        if self._tree:
            return QUrl(self._tree).path().split("/tree/")[-1].replace("primary:", "")
        if media.MOBILE and self._folder == self._default:
            return (
                "App storage"
                if media.ANDROID
                else "On My iPhone / LeakedZone Downloader / LeakedZone"
            )
        return str(self._folder)

    customFolder = Property(
        bool, lambda self: bool(self._tree) or self._folder != self._default, notify=changed
    )
    mp4 = Property(bool, lambda self: self._mp4, notify=changed)
    hasFFmpeg = Property(bool, lambda self: bool(media.ffmpeg()), constant=True)
    mobile = Property(bool, lambda self: media.MOBILE, constant=True)
    ios = Property(bool, lambda self: media.IOS, constant=True)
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
        elif reason := self._enqueue(link):
            self.message.emit(reason + ".")
        else:
            self.advance(save=True)
            self.added.emit()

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
        reasons = [
            self._enqueue(media.parse_link(p["url"])) for p in self._posts if p["url"] in chosen
        ]
        self.advance(save=True)
        self.added.emit()
        summary = [f"Added {reasons.count('')}"]
        for reason in ("Already downloaded", "Already queued"):
            if count := reasons.count(reason):
                summary.append(f"{count} {reason.lower()}")
        self.message.emit("  ·  ".join(summary))

    @Slot(int)
    def setConcurrency(self, limit):
        if 1 <= limit <= MAX_DOWNLOADS and limit != self._limit:
            self._limit = limit
            self.advance(save=True)

    @Slot()
    def toggle(self):
        self._running = not self._running
        self.advance()

    def advance(self, *, save=False):
        if self._updates.installing:
            self._running = False
            self.message.emit("Wait for the app update to finish.")
        if self._running:
            for row in self.jobs:
                if len(self._active) >= self._limit:
                    break
                url = row["url"]
                if row["error"] or url in self._active:
                    continue
                self._active[url] = {}
                progress = Progress(url, self._transfer_progress.emit)
                progress("Preparing", 0)
                args = (media.parse_link(url), self._folder, self._mp4, progress)
                if self._tree:
                    args += (self._tree,)
                self.worker.start(url, storage.save_new, *args)
            if not self._active:
                self._running = False
                if self.jobs:
                    self.message.emit("Retry or remove the remaining items.")
        # Notify platform services after refilling the queue. An intermediate
        # empty active set would require restarting a service from the background.
        if save:
            self.persist()
        else:
            self.changed.emit()

    @Slot(str, object)
    def update_progress(self, url, snapshot):
        if url in self._active:
            self._active[url] = snapshot
            self.progressChanged.emit()

    @Slot(str, object, str)
    def finish(self, key, result, error):
        if key in ("check", "install"):
            self._updates.finish(key, result, error)
            return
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
        if key not in self._active:
            return
        row = next(x for x in self.jobs if x["url"] == key)
        del self._active[key]
        self.progressChanged.emit()
        if error:
            row["error"] = error
            if error != "Cancelled":
                self._running = False
                self.message.emit(error)
        elif result is None:
            self.jobs.remove(row)
            self.message.emit("Skipped " + row["title"] + ". File already exists.")
        else:
            self.jobs.remove(row)
            self.completed.insert(
                0,
                {
                    **row,
                    **result,
                    "in_app": Path(result["path"]).parent == self._default,
                    "detail": amount(result["size"])
                    + "  ·  "
                    + datetime.now().strftime("%d %b %Y, %H:%M"),
                },
            )
            self.message.emit("Saved " + Path(result["path"]).name)
        self.advance(save=True)

    @Slot(str)
    def remove(self, url):
        if url in self._active:
            self.worker.cancel(url)
        else:
            self.jobs = [x for x in self.jobs if x["url"] != url]
            self.persist()

    @Slot(str)
    def retry(self, url):
        for row in self.jobs:
            if row["url"] == url and row["error"]:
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
        if media.ANDROID and path.startswith("content://"):
            if not QDesktopServices.openUrl(QUrl(path)):
                self.message.emit("Open the saved file in your file manager.")
            return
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
            await storage.copy_document(Path(path), storage.encoded(url))

        self.worker.start("export", export)

    @Slot()
    def chooseIOSFolder(self):
        if not media.IOS or self._active:
            self.message.emit("Wait for the current download before changing folders.")
            return
        self._ios_picker.pick()
        self._poll_folder()

    def _poll_folder(self):
        path = self._ios_picker.poll()
        if path is None:
            QTimer.singleShot(200, self._poll_folder)
        elif path == "!":
            self.message.emit("Unable to access this folder.")
        elif path:
            self._folder = Path(path)
            self.persist()

    @Slot(QUrl)
    def setFolder(self, url):
        if media.ANDROID and url.scheme() == "content" and "/tree/" in url.path():
            self._tree = storage.encoded(url)
        elif not media.MOBILE and url.isLocalFile() and Path(url.toLocalFile()).is_dir():
            self._folder = Path(url.toLocalFile())
        else:
            self.message.emit("Choose a writable folder in the system picker.")
            return
        self.persist()

    @Slot()
    def resetFolder(self):
        if media.IOS:
            if self._active:
                self.message.emit("Wait for the current download before changing folders.")
                return
            self._ios_picker.reset()
        self._tree = ""
        self._folder = self._default
        self.persist()

    @Slot(bool)
    def setMp4(self, enabled):
        self._mp4 = enabled and bool(media.ffmpeg())
        self.persist()

    def stopBackground(self):
        self._running = False
        for url in self._active:
            self.worker.cancel(url)
        self.changed.emit()
        self.message.emit("Android stopped background downloads. Retry when ready.")

    @Slot()
    def close(self):
        self.worker.close()
