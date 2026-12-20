"""Per-transfer speed and estimated download time, independent of the GUI clock."""

import math
from collections import deque
from time import monotonic


def amount(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} B"
        size /= 1024


def duration(seconds):
    minutes, seconds = divmod(math.ceil(seconds), 60)
    if minutes >= 60:
        return f"{minutes // 60}h {minutes % 60}m"
    if minutes:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


class Progress:
    def __init__(self, url, emit):
        self.url = url
        self.emit = emit
        self.samples = deque()

    def __call__(self, phase, size, completed=0, total=0, estimated_bytes=0):
        label = phase
        stats = ""
        if phase == "Downloading":
            if total:
                unit = "segment" if total == 1 else "segments"
                label = f"{completed} / {total} {unit}"
                if completed and not estimated_bytes:
                    estimated_bytes = size * total / completed
            stats = self.measure(size, estimated_bytes)
        else:
            self.samples.clear()
        if size:
            label += "  ·  " + amount(size)
        self.emit(self.url, dict(label=label, stats=stats, done=completed, total=total))

    def measure(self, size, estimated_bytes):
        now = monotonic()
        samples = self.samples
        samples.append((now, size))
        while len(samples) > 2 and samples[1][0] <= now - 8:
            samples.popleft()
        elapsed = now - samples[0][0]
        if elapsed < 0.25:
            return "Measuring speed…"
        rate = round((size - samples[0][1]) / elapsed)
        stats = amount(rate) + "/s"
        if rate and estimated_bytes > size:
            stats += "  ·  ~" + duration((estimated_bytes - size) / rate) + " left"
        return stats
