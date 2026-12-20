"""Qt state for automatic checks, explicit install consent and cancellation."""

import shutil

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication

from . import media, updates
from .version import SITE, VERSION


class UpdateUI(QObject):
    changed = Signal()
    available = Signal()
    progress = Signal(int)

    def __init__(self, controller):
        super().__init__(controller)
        self.controller = controller
        self.cache = controller.state_path.parent / "updates"
        self.operation = ""
        self.offer = None
        self.status = ""
        self.progress.connect(self.report)

    current = Property(str, lambda self: VERSION, constant=True)
    busy = Property(bool, lambda self: bool(self.operation), notify=changed)
    installing = Property(bool, lambda self: self.operation == "install", notify=changed)
    message = Property(str, lambda self: self.status, notify=changed)
    offered = Property(
        str, lambda self: self.offer["version"] if self.offer else "", notify=changed
    )
    notes = Property(
        str, lambda self: self.offer.get("notes", "") if self.offer else "", notify=changed
    )
    manual = Property(
        bool,
        lambda self: media.IOS or (not media.ANDROID and not updates.maintenance_tool()),
        constant=True,
    )

    @Slot()
    def check(self):
        if self.busy:
            return
        self.offer = None
        self.operation = "check"
        self.status = "Checking Stable…"
        self.changed.emit()
        self.controller.worker.start("check", updates.check, self.cache)

    @Slot()
    def cancel(self):
        if self.busy:
            self.controller.worker.cancel(self.operation)

    @Slot()
    def install(self):
        if self.busy or not self.offer:
            return
        if self.manual:
            if not QDesktopServices.openUrl(QUrl(SITE + "/#download")):
                self.status = "Could not open the download page."
                self.changed.emit()
            return
        if self.controller.transfers:
            self.status = "Wait for active downloads to finish."
            self.changed.emit()
            return
        self.operation = "install"
        self.report(0)
        self.controller.worker.start(
            "install", updates.stage, self.cache, self.offer, self.progress.emit
        )

    @Slot(int)
    def report(self, percent):
        status = f"Downloading and verifying… {percent}%"
        if self.installing and self.status != status:
            self.status = status
            self.changed.emit()

    def finish(self, key, result, error):
        if self.operation != key:
            return
        self.operation = ""
        if error:
            self.offer = None
            self.status = (
                "Cancelled"
                if error == "Cancelled"
                else "Could not retrieve or verify the update. Try again later."
            )
        elif key == "check":
            self.offer = result
            self.status = (
                f"Stable {self.offered} is available." if result else "No newer Stable release."
            )
        else:
            try:
                updates.install(result, self.offered)
                self.status = (
                    "Confirm installation in Android." if media.ANDROID else "Opening updater…"
                )
                if not media.ANDROID:
                    QGuiApplication.quit()
            except OSError:
                if not media.ANDROID:
                    shutil.rmtree(result, ignore_errors=True)
                self.status = "Could not launch the installer."
        self.changed.emit()
        if key == "check" and self.offer:
            self.available.emit()
