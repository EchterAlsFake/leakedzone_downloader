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
    window.close()
    assert not errors
