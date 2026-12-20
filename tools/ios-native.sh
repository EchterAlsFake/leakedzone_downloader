#!/bin/bash
# Cross-compile the network/parser extensions and FFmpeg for the iOS device ABI.
set -euo pipefail
device="$PORN_FETCH_SOURCE/ios-lab/device"
src="$PORN_FETCH_SOURCE/ios-lab/pornfetch/native"
mkdir -p "$src" "$device/native/packages" "$device/artifacts"
cd "$src"
fetch() {
    curl -fsSL --retry 3 "$1" -o source.tar.gz
    echo "$2  source.tar.gz" | shasum -a 256 -c -
    mkdir -p "$3"
    tar -xzf source.tar.gz -C "$3"
}
fetch https://github.com/libffi/libffi/releases/download/v3.8.0/libffi-3.8.0.tar.gz \
    7da3e2d9a171eb0a038f592ecad3ff2bb2550f3496d87b3b29ad0cf4430c0db4 .
fetch https://github.com/lexiforest/curl-impersonate/releases/download/v2.4.2/libcurl-impersonate-v2.4.2.arm64-apple-ios.tar.gz \
    c681c3f9e5a77978fe55bfcec26e601515eec047599e21ba85b23d6c14a5c9e8 "$device/native/libcurl-ios"
fetch https://files.pythonhosted.org/packages/9e/ef/008a1939e372c06329a3fce4279c02f328488f3526744906eeec3da7ad5f/cffi-2.1.1.tar.gz \
    dd31f52ea1086513bb9df30f8fcee9b8918323ae067a3d5b78bc826a000712be cffi-src
fetch https://files.pythonhosted.org/packages/f9/9f/6768cb0e1d4925ae3e6414d55bbe0292d8bdbf48168f49da79c8a0b36d83/curl_cffi-0.17.1.tar.gz \
    ff04c638ce020e3b2925184f83aa7ef8039557b94c0e3dacf39cc6040a59f254 curl-cffi-src
fetch https://files.pythonhosted.org/packages/49/3a/3c56859df452fddb6d94d30ff8b6b19088a09b542a01f211cd147ccca39a/selectolax-0.4.13.tar.gz \
    261116b1b13efbec5cc0252baeca3a85098e96ef5c088bf3ef8cfbe15d3a8ea3 selectolax-src
bash "$device/build-libffi.sh"
cd "$device"
# Adapt the pinned reference builder to the published API's extension versions.
python - <<'PY'
from pathlib import Path
src = Path("build-native-python.py").read_text()
src = src[:src.index("chomp =")] + src[src.index("ffi_prefix ="):]
src = src.replace("curl_cffi-0.17.0", "curl_cffi-0.17.1").replace("selectolax-1.0.2", "selectolax-0.4.13")
src = src[:src.index("headers =")] + """headers = Path(os.environ["IOS_PYTHON_XCFRAMEWORK"]) / "ios-arm64/Python.framework/Headers"
""" + src[src.index("flags ="):]
Path("build-downloader.py").write_text(src)
PY
python build-downloader.py
curl -fsSL --retry 3 https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz -o artifacts/ffmpeg-9.0.2.tar.xz
python build-ffmpeg.py
mkdir -p native/packages/notices
cp native/libcurl-ios/LICENSE* native/packages/notices/ || true
