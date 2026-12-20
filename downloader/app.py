import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLockFile, QStandardPaths, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle

from . import media
from .controller import Controller

QML = Path(__file__).parent / "qml"


def main():
    QCoreApplication.setOrganizationName("EchterAlsFake")
    QCoreApplication.setApplicationName("LeakedZone Downloader")
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    app.setWindowIcon(QIcon(str(QML / "logo.svg")))
    app.setApplicationVersion("0.1.0")
    data = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    if media.ANDROID:
        data = Path(os.environ["ANDROID_PRIVATE"]) / "state"
        folder = data / "Downloads"
    elif media.IOS:
        folder = Path.home() / "Documents" / "LeakedZone"
    else:
        folder = (
            Path(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)) / "LeakedZone"
        )
    data.mkdir(exist_ok=True, parents=True)
    lock = QLockFile(str(data / "session.lock"))
    if not lock.tryLock(0):
        return 2
    bridge = Controller(data / "state.json", folder)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"backend": bridge})
    engine.load(QUrl.fromLocalFile(str(QML / "Main.qml")))
    try:
        if not engine.rootObjects():
            return 1
        window = engine.rootObjects()[0]
        if not isinstance(window, QQuickWindow):
            return 1
        if "--smoke-test" in sys.argv:
            QTimer.singleShot(800, app.quit)
        return app.exec()
    finally:
        bridge.close()
        lock.unlock()
