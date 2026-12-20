# LeakedZone Downloader

A small Qt app for saving photos, videos and shorts from a link you already have. Paste a post to queue it, or open a creator’s profile and pick the posts you want. There’s no search, feed or automatic clipboard monitoring.

![The desktop queue showing a video at 29% with a photo and a short waiting](docs/queue.png)

## Using the app

1. Paste a full HTTPS URL and press **Add link**. A creator URL opens the **Videos**, **Photos** and **Shorts** tabs. You can sort by views, load more posts and add a selection.
2. Tap the **folder icon** at the bottom left or go to **Settings → Change** to choose an output folder. The app remembers your choice. **Use default** resets it.
3. Pick **MP4** for a tagged video or **MPEG-TS** for the original stream. Photos keep their original format.
4. Press **Start queue**. **Pause** lets the current file finish. The × on an active row cancels that transfer. You can retry failed or cancelled items.

For videos and shorts, the bar shows how many playlist segments have finished downloading. Each segment counts equally, even when the file sizes differ. The app shows a separate status while it writes the MP4 or saves to an Android folder. Photos show the amount downloaded without a percentage.

These are example URL formats. Replace the handle and ID with your own.

```text
https://leakedzone.com/example
https://leakedzone.com/example/photo/1234
https://leakedzone.com/example/video/1234
https://leakedzone.com/example/short/1234
```

The queue and history are saved locally. Reopening the app restores the queue in a stopped state. **Clear history** leaves your files in place. Keep the app in the foreground on mobile during a download.

Only save media you have permission to download. The app is unofficial and has no login screen. If the site requires authentication or returns a challenge, the request stops.

## Where files go

| Platform | Default location | Choosing another folder |
| --- | --- | --- |
| Android | Private app storage | Pick a folder in Android’s document picker and grant access. For earlier private downloads, use the export button in History before uninstalling. |
| iOS | Files → On My iPhone → LeakedZone Downloader → LeakedZone | Choose a folder in Files. If access expires, choose it again. |
| Windows, Linux and macOS | LeakedZone in your Downloads folder | Choose a folder in the system dialog. **Open folder** in Settings opens it in your file manager. |

The mobile builds include FFmpeg. On desktop, install [FFmpeg](https://ffmpeg.org/download.html) and make sure `ffmpeg` is on your PATH before opening the app. MP4 output copies the video and audio without re-encoding and adds a title, creator and post URL. MPEG-TS and photo downloads work without FFmpeg.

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

**Desktop** · Run the [Desktop workflow](../../actions/workflows/desktop.yml) for Linux, Windows and macOS, or build for your computer with `uv run --locked --group bundle python tools/desktop.py`. The script starts the packaged app offscreen before archiving it in `dist/`. These are unsigned development builds.

**iOS** · Run the [iOS device workflow](../../actions/workflows/ios.yml) on GitHub. Download the `LeakedZone-iOS-15-arm64` artifact and extract it. Re-sign and provision `LeakedZone.ipa` with your sideloading tool. The IPA targets physical ARM64 devices running iOS 15 or later. It uses [PySide6-to-iOS](https://github.com/EchterAlsFake/PySide6-to-iOS) and a pinned revision of [Porn Fetch](https://github.com/EchterAlsFake/Porn_Fetch) for the native build scripts.

**Android** · The debug build currently reuses an existing ARM64 Python 3.15 and Qt build from Porn Fetch. On Linux, build that project for ARM64 first and keep its `.buildozer/android/platform/build-arm64-v8a` directory. Put the checkout at `../Porn_Fetch` or set `PORN_FETCH` to its path. The scripts use the Android SDK, platform 36, NDK r28c and JDK 17. Set `ANDROID_HOME` and `ANDROID_NDK_HOME` for custom locations.

```sh
uv sync --locked
bash tools/android-native.sh
uv run --locked python tools/android.py
adb install -r build/LeakedZone-debug.apk
```

The app ID is `me.echteralsfake.leakedzone`. It can be installed alongside Porn Fetch.

## Tests

```sh
uv run --locked python -m pytest -q
uv run --locked ruff check .
uv run --locked python main.py --smoke-test
```

The tests use synthetic pages and media. Install FFmpeg and ffprobe to run the MP4 checks. The smoke test opens the app briefly and exits.

## License

[GNU AGPL v3](LICENSE). Third-party libraries retain their own licenses.
