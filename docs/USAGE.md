# Using LeakedZone Downloader

1. Paste a full HTTPS URL and press **Add link**. A creator URL opens the **Videos**, **Photos** and **Shorts** tabs. You can sort by views, load more posts and add a selection.
2. Tap the **folder icon** at the bottom left or go to **Settings → Change** to choose an output folder. The app remembers your choice. **Use default** resets it.
3. Pick **MP4** for a tagged video or **MPEG-TS** for the original stream. Photos keep their original format.
4. In **Settings → Concurrent downloads**, choose how many posts to download at once (1–4, default 1). The app remembers this limit. Raising it fills free slots immediately. Lowering it lets active downloads finish.
5. Press **Start** on mobile or **Start queue** on desktop. **Pause** lets active files finish and stops new ones from starting. The × on an active row cancels just that transfer. You can retry failed or cancelled items.

## Progress, retries and history

Each active row shows its recent speed and an estimated time left when the total size can be estimated. For videos and shorts, the bar counts validated playlist segments. Segments vary in size, so the estimate can change. Photos show time left when the server reports a file size. Writing an MP4 and saving to an Android folder are separate steps.

After a temporary network failure, the app retries the request up to three times, waiting 1, 2 and 4 seconds. Completed video segments stay in place. Access denials, rate limits and challenges stop the request immediately.

The app skips posts already in History while their files are still available, even if you change the destination or video format. **Clear history** forgets those entries and leaves the files in place. The queue also skips existing files with the expected name in the selected folder, so you can choose a different folder to save another copy.

## Supported links

These are example URL formats. Replace the handle and ID with your own.

```text
https://leakedzone.com/example
https://leakedzone.com/example/photo/1234
https://leakedzone.com/example/video/1234
https://leakedzone.com/example/short/1234
```

## Closing the app and background downloads

The queue and history are saved locally. Reopening the app after it exits restores the queue in a stopped state.

On **Android**, start the queue while the app is open. Downloads can continue when you switch apps or lock the screen. Allow notifications to see the ongoing download and tap it to return to the queue. Closing the app from Recents, force-stopping it or reaching Android’s background service time limit can interrupt work. On **iOS**, keep the app in the foreground.

Only save media you have permission to download. The app is unofficial and has no login screen. If the site requires authentication or returns a challenge, the request stops.

## Stable updates

Packaged apps check for updates at startup. Go to **Settings → Updates** to turn this off, check manually or review the release notes. The check contacts the project website without sending your post links or history. Running from source only checks when requested.

After you choose **Install update**, desktop installations verify the downloaded repository and open the maintenance tool. Finish active downloads first. Android verifies the APK and opens the system installer for confirmation. Android may ask you to allow installations from this app. For portable builds, replace the extracted app manually. On iOS, download the new IPA and re-sign it with iLoader or a similar tool.

## Where files go

| Platform | Default location | Choosing another folder |
| --- | --- | --- |
| Android | Private app storage | Pick a folder in Android’s document picker and grant access. For earlier private downloads, use the export button in History before uninstalling. |
| iOS | Files → On My iPhone → LeakedZone Downloader → LeakedZone | Choose a folder in Files. If access expires, choose it again. |
| Windows, Linux and macOS | LeakedZone in your Downloads folder | Choose a folder in the system dialog. **Open folder** in Settings opens it in your file manager. |

The mobile builds include FFmpeg. On desktop, install [FFmpeg](https://ffmpeg.org/download.html) and make sure `ffmpeg` is on your PATH before opening the app. MP4 output copies the video and audio without re-encoding and adds a title, creator and post URL. MPEG-TS and photo downloads work without FFmpeg.
