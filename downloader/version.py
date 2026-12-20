"""Release identity stamped by the packaging workflow."""

import re

VERSION = "0.1.0"
BUILD = 1
SITE = "https://leakedzone.echteralsfake.me"
CHANNEL = "stable"


def version(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"(?:0|[1-9][0-9]{0,2})(?:\.(?:0|[1-9][0-9]{0,2})){2}", value
    ):
        raise ValueError("Expected major.minor.patch with each part between 0 and 999")
    return tuple(map(int, value.split(".")))


def build_number(value):
    major, minor, patch = version(value)
    return 1 + major * 1000000 + minor * 1000 + patch
