"""Generate native icons from the same vector mark used by Qt Quick."""

import json
from pathlib import Path

from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

root = Path(__file__).resolve().parents[1]
svg = QSvgRenderer(str(root / "downloader/qml/logo.svg"))
icons = root / "build/Assets.xcassets/AppIcon.appiconset"
icons.mkdir(parents=True, exist_ok=True)
images = []
for idiom, sizes, scales in [
    ("iphone", [20, 29, 40, 60], [2, 3]),
    ("ipad", [20, 29, 40, 76], [1, 2]),
    ("ipad", [83.5], [2]),
    ("ios-marketing", [1024], [1]),
]:
    for size in sizes:
        for scale in scales:
            px = int(size * scale)
            image = QImage(px, px, QImage.Format_RGB32)
            image.fill("#17181f")
            painter = QPainter(image)
            svg.render(painter)
            painter.end()
            file = f"icon-{px}.png"
            assert image.save(str(icons / file))
            images.append(
                dict(idiom=idiom, size=f"{size}x{size}", scale=f"{scale}x", filename=file)
            )
info = dict(author="xcode", version=1)
(icons / "Contents.json").write_text(json.dumps(dict(images=images, info=info)))
(icons.parent / "Contents.json").write_text(json.dumps(dict(info=info)))
