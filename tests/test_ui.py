import os

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")

import pytest
from PySide6.QtCore import QPointF, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from downloader import media
from downloader.app import QML
from downloader.controller import Controller, Worker

PROFILE = media.ORIGIN + "/demo"
POST = PROFILE + "/video/123"


class FakeWorker:
    def __init__(self, emit):
        self.calls = []
        self.cancelled = []
        self.emit = emit

    def start(self, *args):
        self.calls.append(args)

    def cancel(self, key):
        self.cancelled.append(key)

    def close(self):
        pass


@pytest.fixture(scope="module", autouse=True)
def app():
    QQuickStyle.setStyle("Basic")
    return QGuiApplication([])


@pytest.fixture
def controller(tmp_path):
    return Controller(tmp_path / "state.json", tmp_path, FakeWorker)


def test_startup_error(monkeypatch):
    def fail():
        raise RuntimeError("Unavailable")

    monkeypatch.setattr(media, "new_core", fail)
    with pytest.raises(RuntimeError, match="Unavailable"):
        Worker(None)


def test_queue(controller, tmp_path):
    c = controller
    c.submit(POST)
    c.submit(POST + "?ref=test")
    c.submit(PROFILE + "/short/4")
    assert len(c.jobs) == 2 and not c.worker.calls
    c.toggle()
    assert c.active == POST
    report = c.worker.calls[-1][-1]
    report("Downloading", 188, 1, 3)
    assert (c.segmentsDone, c.segmentsTotal) == (1, 3)
    c.toggle()
    assert not c.running and c.active
    c.finish(POST, {}, "failure")
    assert c.queue[0]["error"] == "failure"
    assert c.segmentsTotal == 0
    c.retry(POST)
    assert (c.segmentsDone, c.segmentsTotal) == (0, 0)
    assert c.active == POST
    target = tmp_path / "test.mp4"
    target.write_bytes(b"test")
    c.finish(POST, {"path": str(target), "size": 4, "title": "Test"}, "")
    assert len(c.history) == 1 and c.active.endswith("/short/4")
    report("Downloading", 1024, 3, 3)
    assert c.segmentsTotal == 0 and c.progress == "Preparing"
    c.remove(c.active)
    assert c.worker.cancelled == [c.active]
    c.finish(c.active, None, "Cancelled")
    other = Controller(c.state_path, tmp_path, FakeWorker)
    assert not other.running and not other.worker.calls
    assert len(other.queue) == 1 and other.history == c.history
    other.clearHistory()
    assert target.is_file() and not other.history


def test_creator(controller):
    c = controller
    c.submit(PROFILE)
    assert c.busy and len(c.worker.calls) == 1
    key = c.worker.calls[0][0]
    c.listPosts("short", "views", False)
    c.finish(key, [{"url": POST}], "")
    assert c.busy and not c.posts
    short = PROFILE + "/short/1"
    c.finish(c.worker.calls[-1][0], [{"url": short}], "")
    c.selectPosts([POST, short])
    assert [row["url"] for row in c.queue] == [short]


def test_folders(controller, tmp_path, monkeypatch):
    output = tmp_path / "new"
    output.mkdir()
    c = controller
    c.setFolder(QUrl.fromLocalFile(str(output)))
    assert Controller(c.state_path, tmp_path, FakeWorker).folder == str(output)
    monkeypatch.setattr(media, "ANDROID", True)
    monkeypatch.setattr(media, "MOBILE", True)
    android = Controller(c.state_path, tmp_path, FakeWorker)
    assert android.folder == "App storage"
    uri = "content://com.android.externalstorage.documents/tree/primary%3ADownload%2FMy%20Folder"
    android.setFolder(QUrl(uri))
    restored = Controller(c.state_path, tmp_path, FakeWorker)
    assert restored.folder == "Download/My Folder"
    restored.submit(POST)
    restored.toggle()
    assert restored.worker.calls[0][-1] == uri
    restored.resetFolder()
    assert restored.folder == "App storage"


@pytest.mark.parametrize("size", [(375, 667), (970, 720)])
def test_clicks(controller, size):
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda warnings: errors.extend(w.toString() for w in warnings))
    engine.setInitialProperties({"backend": controller})
    engine.load(QUrl.fromLocalFile(str(QML / "Main.qml")))
    window = engine.rootObjects()[0]
    window.resize(*size)
    QTest.qWait(80)

    def click(name):
        item = window.findChild(QQuickItem, name)
        assert item.isVisible() and item.isEnabled()
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
        QTest.qWait(35)

    field = window.findChild(QQuickItem, "url")
    field.setProperty("text", "demo")
    click("submit")
    assert not controller.jobs and not controller.worker.calls
    field.setProperty("text", POST)
    click("submit")
    assert not field.property("text") and len(controller.jobs) == 1
    click("run")
    assert controller.active == POST

    def visible_item(parent, name):
        if parent.objectName() == name and parent.isVisible():
            return parent
        for child in parent.childItems():
            if match := visible_item(child, name):
                return match
        return None

    bar = visible_item(window.contentItem(), "downloadProgress")
    assert bar and bar.width() > 0 and bar.height() > 0 and bar.property("indeterminate")
    report = controller.worker.calls[-1][-1]
    report("Downloading", 0, 0, 100)
    assert not bar.property("indeterminate") and bar.property("position") == 0
    report("Downloading", 1024, 29, 100)
    assert bar.property("position") == pytest.approx(0.29)
    percent = visible_item(window.contentItem(), "downloadPercent")
    assert percent.property("text") == "29%"
    assert controller.progress == "29 / 100 segments  ·  1.0 KB"
    report("Downloading", 4096, 100, 100)
    assert bar.property("position") == 1 and percent.property("text") == "100%"
    report("Writing MP4", 4096)
    assert bar.property("indeterminate") and not percent.isVisible()
    click("historyTab")
    assert window.property("history")
    assert visible_item(window.contentItem(), "downloadProgress") is None
    click("queueTab")
    assert not window.property("history")
    click("settings")
    assert window.findChild(QQuickItem, "changeFolder").isVisible()
    choice = visible_item(window.contentItem(), "concurrency3")
    assert choice and not choice.property("primary")
    point = choice.mapToScene(QPointF(choice.width() / 2, choice.height() / 2)).toPoint()
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
    assert controller.concurrency == 3 and choice.property("primary")
    click("updates")
    click("automaticChecks")
    assert not controller.autoUpdates
    assert not Controller(
        controller.state_path, controller.state_path.parent, FakeWorker
    ).autoUpdates
    click("checkUpdates")
    assert controller.updater.busy and controller.worker.calls[-1][0] == "check"
    click("checkUpdates")
    assert controller.worker.cancelled == ["check"]
    controller.finish("check", None, "Cancelled")
    assert controller.updater.message == "Cancelled"
    click("checkUpdates")
    controller.finish("check", {"version": "2.0.0", "notes": "Release notes " * 120}, "")
    QTest.qWait(20)
    assert controller.updater.offered == "2.0.0"
    assert window.findChild(QQuickItem, "checkUpdates").property("text") == "Open downloads"
    window.close()
    assert not errors


def test_concurrency_and_pause(controller, tmp_path):
    c = controller
    urls = [f"{PROFILE}/video/{i}" for i in range(5)]
    for url in urls:
        c.submit(url)
    c.setConcurrency(2)
    c.toggle()
    assert list(c.transfers) == urls[:2]
    c.worker.calls[1][-1]("Downloading", 123, 8, 10)
    assert c.transfers[urls[1]]["done"] == 8
    assert c.transfers[urls[0]]["done"] == 0
    c.finish(urls[1], None, "Cancelled")
    assert list(c.transfers) == [urls[0], urls[2]]
    c.setConcurrency(3)
    assert list(c.transfers) == [urls[0], urls[2], urls[3]]
    c.setConcurrency(1)
    c.finish(urls[0], None, "")
    assert list(c.transfers) == urls[2:4]
    c.toggle()
    c.setConcurrency(4)
    c.setConcurrency(0)
    c.setConcurrency(99)
    c.finish(urls[2], None, "")
    c.finish(urls[3], None, "")
    assert not c.running and not c.transfers and len(c.worker.calls) == 4
    other = Controller(c.state_path, tmp_path, FakeWorker)
    assert other.concurrency == 4 and not other.running


def test_skip_completed_only_while_file_exists(controller, tmp_path):
    c = controller
    c.submit(POST)
    c.toggle()
    target = tmp_path / "post.mp4"
    target.write_bytes(b"test")
    c.finish(POST, {"path": str(target), "size": 4}, "")
    c = Controller(c.state_path, tmp_path, FakeWorker)
    messages = []
    c.message.connect(messages.append)
    c.submit(POST + "?ref=test")
    assert not c.jobs and messages[-1] == "Already downloaded."
    other = PROFILE + "/photo/123"
    c._posts = [{"url": POST}, {"url": other}]
    c.selectPosts([POST, other])
    assert [row["url"] for row in c.jobs] == [other]
    assert "1 already downloaded" in messages[-1]
    target.unlink()
    c.submit(POST)
    assert len(c.jobs) == 2


def test_speed_and_eta(controller, monkeypatch):
    from downloader import progress

    c = controller
    c.submit(POST)
    c.toggle()
    report = c.worker.calls[-1][-1]
    clock = iter([1, 3, 5, 6, 8, 12, 14])
    monkeypatch.setattr(progress, "monotonic", lambda: next(clock))
    report("Downloading", 0, 0, 10)
    report("Downloading", 2048, 2, 10)
    assert c.transfers[POST]["stats"] == "1.0 KB/s  ·  ~8s left"
    report("Downloading", 4096, 4, 10)
    report("Retry 1 of 3 in 1s", 4096, 4, 10)
    assert not c.transfers[POST]["stats"] and c.progress.startswith("Retry")
    report("Downloading", 4096, 4, 10)
    report("Downloading", 5120, 5, 10)
    assert c.transfers[POST]["stats"] == "512 B/s  ·  ~10s left"
    report("Writing MP4", 10240)
    assert not c.transfers[POST]["stats"]
    report("Downloading", 0)
    report("Downloading", 2048, 0, 0, 8192)
    assert c.transfers[POST]["stats"] == "1.0 KB/s  ·  ~6s left"


def test_background_lifetime(controller, monkeypatch):
    from downloader import background

    class Service:
        def __init__(self):
            self.commands = []

        def __call__(self, command):
            self.commands.append(command)
            return command != -1

    service = Service()
    monkeypatch.setattr(background, "CDLL", lambda _: type("Lib", (), {"lz_queue": service}))
    c = controller
    monitor = background.BackgroundDownloads(c)
    c.submit(POST)
    other = PROFILE + "/short/4"
    c.submit(other)
    assert not service.commands
    c.toggle()
    c.finish(POST, None, "")
    assert service.commands == [1] and monitor.watch.isActive()
    c.toggle()
    assert service.commands == [1]
    c.finish(other, None, "Cancelled")
    assert service.commands == [1, 0] and not monitor.watch.isActive()
    c.retry(other)
    monitor.check()
    assert not c.running and c.worker.cancelled == [other]
    c.finish(other, None, "Cancelled")
    assert service.commands == [1, 0, 1, -1, 0]
