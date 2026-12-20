"""Install the pinned framework, including Qt's replacement macOS archive."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(os.environ["PORN_FETCH"]) / "packaging"))
import install_ifw  # noqa: E402

# The pinned reference predates Qt's December 16 rebuild of the universal binaries.
install_ifw.IFW_ARCHIVES["macos"] = (
    "https://download.qt.io/online/qtsdkrepository/mac_x64/ifw/tools_ifw_411/"
    "qt.tools.ifw.411/4.11.1-0-202612161302ifw-mac-universal.7z",
    "620966823f0bc4bdb657b906b75d4c6e1991161d17ff57d3e95fe31d2bc18fe0",
)
print(install_ifw.install(sys.argv[1], Path("build/ifw")))
