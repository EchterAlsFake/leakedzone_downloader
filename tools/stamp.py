"""Stamp the same validated identity in every disposable CI checkout."""

import os
import re
import runpy
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "downloader/version.py"
identity = runpy.run_path(str(path))
value = os.environ.get("RELEASE_VERSION") or identity["VERSION"]
build = identity["build_number"](value)
source = path.read_text()
for name, literal in (("VERSION", f'"{value}"'), ("BUILD", str(build))):
    source, count = re.subn(rf"^{name} = .+$", f"{name} = {literal}", source, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Missing version field {name}")
path.write_text(source)
