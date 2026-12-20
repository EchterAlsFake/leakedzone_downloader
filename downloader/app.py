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
from .version import VERSION

QML = Path(__file__).parent / "qml"


def main():
    QCoreApplication.setOrganizationName("EchterAlsFake")
    QCoreApplication.setApplicationName("LeakedZone Downloader")
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv)
    app.setWindowIcon(QIcon(str(QML / "logo.svg")))
    app.setApplicationVersion(VERSION)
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
    if media.ANDROID:
        from .background import BackgroundDownloads

        background = BackgroundDownloads(bridge)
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
            if not media.IOS:
                from .release import trusted_root

                trusted_root()
            QTimer.singleShot(800, app.quit)
        elif media.MOBILE or getattr(sys, "frozen", False):
            QTimer.singleShot(2500, lambda: bridge.updater.check() if bridge.autoUpdates else None)
        return app.exec()
    finally:
        if media.ANDROID:
            background.close()
        bridge.close()
        lock.unlock()
