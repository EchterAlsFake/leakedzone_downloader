"""Android foreground service lifetime follows active work, including a draining pause."""

from ctypes import CDLL, c_int

from PySide6.QtCore import QTimer


class BackgroundDownloads:
    def __init__(self, controller):
        self.controller = controller
        self.update = CDLL("liblzqueue.so").lz_queue
        self.update.argtypes = [c_int]
        self.update.restype = c_int
        self.watch = QTimer(controller, interval=2000)
        self.watch.timeout.connect(self.check)
        self.active = False
        controller.changed.connect(self.sync)

    def sync(self):
        active = bool(self.controller.transfers)
        if active == self.active:
            return
        self.active = active
        if not active:
            self.close()
        elif self.update(1):
            self.watch.start()
        else:
            self.controller.message.emit("Keep the app open. Background downloads unavailable.")

    def check(self):
        if not self.update(-1):
            self.watch.stop()
            self.controller.stopBackground()

    def close(self):
        self.watch.stop()
        self.update(0)
        self.active = False
