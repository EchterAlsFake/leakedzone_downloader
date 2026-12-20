# Developing LeakedZone Downloader

For ready-to-install packages, see the [download page](https://leakedzone.echteralsfake.me/#download). For signing and publication, see the [Stable release guide](RELEASING.md).

## Run from source

Install [uv](https://docs.astral.sh/uv/), then run the following in a terminal.

```sh
git clone https://github.com/EchterAlsFake/leakedzone_downloader.git
cd leakedzone_downloader
uv sync --locked
uv run --locked python main.py
```

The UI uses PySide6 and QML. [unofficial-api-for-leakedzone](https://github.com/EchterAlsFake/unofficial-api-for-leakedzone) handles post and creator pages, with [eaf-base-api](https://pypi.org/project/eaf-base-api/) providing the network session. The app only asks for posts from a profile you submit.

## Build for a device

**Desktop** · Run the [Desktop workflow](https://github.com/EchterAlsFake/leakedzone_downloader/actions/workflows/desktop.yml) for Linux, Windows and macOS, or build for your computer with `uv run --locked --group bundle python tools/desktop.py`. The script starts the packaged app offscreen before archiving it in `dist/`. These are unsigned development builds.

**iOS** · Run the [iOS device workflow](https://github.com/EchterAlsFake/leakedzone_downloader/actions/workflows/ios.yml) on GitHub. Download the `stable-ios` artifact and extract it. Re-sign and provision `files/LeakedZone-ios-arm64.ipa` with your sideloading tool. The IPA targets physical ARM64 devices running iOS 15 or later. It uses [PySide6-to-iOS](https://github.com/EchterAlsFake/PySide6-to-iOS) and a pinned revision of [Porn Fetch](https://github.com/EchterAlsFake/Porn_Fetch) for the native build scripts.

**Android** · The local build uses a Python 3.15 and Qt runtime from Porn Fetch. On Linux, build that project for ARM64 first and keep its `.buildozer/android/platform/build-arm64-v8a` directory. For another ABI, set `ANDROID_ABI` to `armeabi-v7a`, `x86` or `x86_64` and use the matching runtime in a fresh build directory. Put the checkout at `../Porn_Fetch` or set `PORN_FETCH` to its path. The scripts use the Android SDK, platform 36, NDK r28c and JDK 21. Set `ANDROID_HOME` and `ANDROID_NDK_HOME` for custom locations.

```sh
uv sync --locked
bash tools/android-native.sh
uv run --locked python tools/android.py
adb install -r build/LeakedZone-debug.apk
```

The app ID is `me.echteralsfake.leakedzone`. It can be installed alongside Porn Fetch.

## Tests

<a href="https://github.com/EchterAlsFake/leakedzone_downloader/actions/workflows/test.yml"><img src="https://github.com/EchterAlsFake/leakedzone_downloader/actions/workflows/test.yml/badge.svg?branch=main" alt="Tests on main"></a>

```sh
uv run --locked python -m pytest -q
uv run --locked ruff check .
uv run --locked python main.py --smoke-test
```

The tests use synthetic pages and media. Install FFmpeg and ffprobe to run the MP4 checks. The smoke test opens the app briefly and exits.
