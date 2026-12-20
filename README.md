<h1 align="center">
  <img src="assets/readme/wordmark.svg" width="510" alt="LeakedZone Downloader">
</h1>

<p align="center">
  Save photos, videos and shorts from a single post or a creator’s profile.<br>
  <strong>Free and open source for Android, iOS, Windows, macOS and Linux.</strong>
</p>

<p align="center">
  <a href="#installation"><img src="https://img.shields.io/badge/Android-9%2B-26734a?logo=android&amp;logoColor=white" alt="Android 9 and later"></a>
  <a href="#installation"><img src="https://img.shields.io/badge/iOS-15%2B-545568?logo=apple&amp;logoColor=white" alt="iOS 15 and later"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0-ad4056" alt="AGPL v3 license"></a>
</p>

<p align="center">
  <a href="https://leakedzone.echteralsfake.me/#download"><img src="assets/readme/download.svg" alt="Download Stable"></a>
  &nbsp;
  <a href="https://github.com/EchterAlsFake/leakedzone_downloader/releases"><img src="assets/readme/releases.svg" alt="GitHub Releases"></a>
</p>

<p align="center">
  <a href="docs/android.png"><img src="docs/android.png" width="26%" align="middle" alt="Android app with a link field, download queue and folder picker"></a>
  &nbsp;
  <a href="docs/queue.png"><img src="docs/queue.png" width="70%" align="middle" alt="Desktop queue showing download speeds, time remaining and an automatic retry"></a>
</p>

> [!IMPORTANT]
> **For personal, local archiving only.** This app is unofficial. Save only lawful material you own or have permission to keep. A public link alone does not grant permission. Respect consent, site terms and access restrictions.

## Installation

Choose your device on the [download page](https://leakedzone.echteralsfake.me/#download) or browse [GitHub Releases](https://github.com/EchterAlsFake/leakedzone_downloader/releases).

| Device | Which download should I choose? |
| --- | --- |
| **Android** | Most phones use the **arm64-v8a APK**. Open the file and follow Android’s installation prompts. |
| **Windows** | Run the **x64** installer (`.exe`). On ARM64, extract the portable ZIP. |
| **macOS** | Open the **DMG** for Apple silicon or Intel and run the installer. |
| **Linux** | Make the **x64** installer (`.run`) executable and run it. On ARM64, extract the portable archive. |
| **iPhone & iPad** | Re-sign and sideload the **IPA** with iLoader or a similar tool using your own provisioning. |

For **MP4** on desktop, install [FFmpeg](https://ffmpeg.org/download.html) and restart the app. Mobile builds include it. Photos and MPEG-TS videos work without FFmpeg.

## Your first download

1. Paste a post or creator link and tap **Add link**. For a profile, select the posts you want.
2. Choose a folder with the **folder icon** and pick **MP4** or **MPEG-TS** for videos.
3. Tap **Start** on mobile or **Start queue** on desktop. On iOS, keep the app open. Find saved posts in **History**.

## Download features

- **Background downloads on Android.** Switch apps or lock your screen while the queue runs.
- **Parallel downloads.** Run up to four at once and see the speed and estimated time left for each one.
- **Automatic retries.** The app retries temporary network failures and keeps completed video segments.
- **Duplicate detection.** The queue skips posts in History while their files are still available.

## Updates

Open **Settings → Updates** to check for a new Stable version or turn off startup checks. Desktop installers and Android support in-app updates. Replace portable builds manually and re-sign each new iOS build.

---

[User guide](docs/USAGE.md) · [Privacy](https://leakedzone.echteralsfake.me/privacy/) · [Report an issue](https://github.com/EchterAlsFake/leakedzone_downloader/issues) · [Build from source](docs/DEVELOPMENT.md) · [Release guide](docs/RELEASING.md) · [Website source](https://github.com/EchterAlsFake/leakedzone-website)

[GNU AGPL v3](LICENSE). Third-party libraries retain their own licenses.
