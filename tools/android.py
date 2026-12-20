"""Assemble a clean Qt bootstrap around an existing p4a runtime for one ABI."""

import hashlib
import os
import runpy
import shutil
import subprocess
import sysconfig
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
ref = Path(os.environ.get("PORN_FETCH", root.parent / "Porn_Fetch")).resolve()
platform = ref / ".buildozer/android/platform"
abi = os.environ.get("ANDROID_ABI", "arm64-v8a")
triplet = {
    "arm64-v8a": "aarch64-linux-android",
    "armeabi-v7a": "armv7a-linux-androideabi",
    "x86": "i686-linux-android",
    "x86_64": "x86_64-linux-android",
}[abi]
runtime = platform / f"build-{abi}/dists/app"
identity = runpy.run_path(str(root / "downloader/version.py"))
mode = "release" if "--release" in os.sys.argv else "debug"
build = root / "build"
project = build / "android"
main = project / "src/main"
native = project / "libs" / abi
bundle = runtime / f"_python_bundle__{abi}/_python_bundle"
site = Path(sysconfig.get_path("purelib"))
app_id = "me.echteralsfake.leakedzone"
sdk = Path(os.environ.get("ANDROID_HOME", Path.home() / ".pyside6_android_deploy/android-sdk"))
assert (bundle / "stdlib.zip").is_file() and (build / "_ios_ffmpeg.so").is_file()
subprocess.run([os.sys.executable, str(root / "tools/icons.py")], check=True)
for path in [main / "assets", main / "res/values", main / "res/mipmap", native]:
    path.mkdir(parents=True, exist_ok=True)
for name in ["gradlew", "gradle.properties"]:
    shutil.copy2(runtime / name, project)
for name in ["gradle", "src/main/libs", "src/main/java"]:
    shutil.copytree(
        runtime / name,
        project / name,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("PornFetch*", "PythonActivity.java"),
    )
service = main / "java" / app_id.replace(".", "/")
service.mkdir(parents=True, exist_ok=True)
for source in (root / "tools/android").glob("*.java"):
    shutil.copy2(source, service)
ndk = Path(
    os.environ.get(
        "ANDROID_NDK_HOME", Path.home() / ".pyside6_android_deploy/android-ndk/android-ndk-r28c"
    )
)
subprocess.run(
    [
        ndk / f"toolchains/llvm/prebuilt/linux-x86_64/bin/{triplet}28-clang",
        "-shared",
        "-fPIC",
        "-Wl,-z,max-page-size=16384",
        root / "tools/android/queue.c",
        "-o",
        native / "liblzqueue.so",
    ],
    check=True,
)
java = Path("src/main/java/org/kivy/android/PythonActivity.java")
shutil.copy2(
    platform / "python-for-android/pythonforandroid/bootstraps/qt/build" / java, project / java
)
# Forward Qt's native picker callbacks before p4a returns for lack of Python listeners.
activity = project / java
signature = "protected void onActivityResult(int requestCode, int resultCode, Intent intent) {"
text = activity.read_text()
assert signature in text and "extends QtActivity {" in text
text = text.replace(
    "extends QtActivity {",
    """extends QtActivity {
    static { System.loadLibrary("lzqueue"); }
    private static native void setNativeEnvironment(String key, String value);""",
).replace("android.system.Os.setenv(key, value, true);", "setNativeEnvironment(key, value);")
text = text.replace(
    'setEnvironmentVariable("ANDROID_ENTRYPOINT"',
    f'setEnvironmentVariable("LZ_ABI", "{abi}");\n        setEnvironmentVariable("ANDROID_ENTRYPOINT"',
)
activity.write_text(
    text.replace(
        signature,
        signature
        + """
        if (resultCode == RESULT_OK && intent != null && intent.getData() != null
                && android.provider.DocumentsContract.isTreeUri(intent.getData())
                && (intent.getFlags() & Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION) != 0) {
            int flags = intent.getFlags() & (Intent.FLAG_GRANT_READ_URI_PERMISSION
                    | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            try {
                getContentResolver().takePersistableUriPermission(intent.getData(), flags);
            } catch (SecurityException e) {
                Log.w(TAG, "Folder access may expire after restart");
            }
        }
        super.onActivityResult(requestCode, resultCode, intent);""",
    )
)
for name in ("libpornfetch_pocketbase.so", "libTor.so"):
    (native / name).unlink(missing_ok=True)
for lib in (runtime / "libs" / abi).glob("*.so"):
    if lib.name not in {"libpybundle.so", "libpornfetch_pocketbase.so", "libTor.so"}:
        shutil.copy2(lib, native)
shutil.copy2(runtime / "src/main/res/values/libs.xml", main / "res/values")
shutil.copy2(
    build / "Assets.xcassets/AppIcon.appiconset/icon-180.png", main / "res/mipmap/icon.png"
)
(project / "local.properties").write_text(f"sdk.dir={sdk}\n")
(project / "settings.gradle").write_text('rootProject.name = "LeakedZone"\n')
(project / "build.gradle").write_text(
    """
buildscript {
    repositories { google(); mavenCentral() }
    dependencies { classpath 'com.android.tools.build:gradle:8.11.0' }
}
apply plugin: 'com.android.application'
repositories { google(); mavenCentral() }
android {
    namespace 'me.echteralsfake.leakedzone'
    compileSdk 36
    defaultConfig {
        minSdk 28
        targetSdk 36
        versionCode @CODE@
        versionName '@VERSION@'
    }
    sourceSets.main.jniLibs.srcDir 'libs'
    packagingOptions.jniLibs.useLegacyPackaging = true
}
dependencies { implementation fileTree(dir: 'src/main/libs', include: ['*.jar']) }
""".replace("@CODE@", str(identity["BUILD"])).replace("@VERSION@", identity["VERSION"])
)
(
    main / "AndroidManifest.xml"
).write_text("""<manifest xmlns:android="http://schemas.android.com/apk/res/android">
<uses-permission android:name="android.permission.INTERNET"/>
<uses-permission android:name="android.permission.ACCESS_NETWORK_STATE"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE"/>
<uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"/>
<uses-permission android:name="android.permission.WAKE_LOCK"/>
<uses-permission android:name="android.permission.POST_NOTIFICATIONS"/>
<uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES"/>
<application android:name="org.qtproject.qt.android.bindings.QtApplication"
    android:label="@string/app_name" android:icon="@mipmap/icon" android:allowBackup="false"
    android:hardwareAccelerated="true" android:theme="@android:style/Theme.Material.NoActionBar">
    <meta-data android:name="wakelock" android:value="0"/>
    <provider android:name=".UpdateProvider" android:authorities="me.echteralsfake.leakedzone.updates"
        android:exported="false" android:grantUriPermissions="true"/>
    <service android:name=".DownloadService" android:exported="false"
        android:foregroundServiceType="dataSync" android:stopWithTask="true"/>
    <activity android:name="org.kivy.android.PythonActivity" android:exported="true"
        android:windowSoftInputMode="adjustResize" android:launchMode="singleTask"
        android:configChanges="mcc|mnc|locale|touchscreen|keyboard|keyboardHidden|navigation|orientation|screenLayout|fontScale|uiMode|screenSize|smallestScreenSize|layoutDirection|density">
        <intent-filter>
            <action android:name="android.intent.action.MAIN"/>
            <category android:name="android.intent.category.LAUNCHER"/>
        </intent-filter>
        <meta-data android:name="android.app.background_running" android:value="true"/>
        <meta-data android:name="android.app.lib_name" android:value="main"/>
        <meta-data android:name="android.app.extract_android_style" android:value="minimal"/>
    </activity>
</application></manifest>""")


def clean(info):
    info.uid = info.gid = info.mtime = 0
    info.uname = info.gname = ""
    if "__pycache__" not in info.name:
        return info
    return None


archive = main / "assets/private.tar"
with tarfile.open(
    archive, "w:gz", format=tarfile.USTAR_FORMAT, dereference=True, compresslevel=2
) as out:
    for name in ["main.py", "downloader", "LICENSE"]:
        out.add(root / name, name, filter=clean)
    out.add(build / "ffmpeg-9.0.2", "ffmpeg", recursive=False, filter=clean)
    for name in ["COPYING.LGPLv2.1", "android-bridge.c", "config.h"]:
        out.add(build / "ffmpeg-9.0.2" / name, "ffmpeg/" + name, filter=clean)
    out.add(build / "ffmpeg.tar.xz", "ffmpeg/ffmpeg-9.0.2.tar.xz", filter=clean)
pybundle = native / "libpybundle.so"
with tarfile.open(
    pybundle, "w:gz", format=tarfile.USTAR_FORMAT, dereference=True, compresslevel=2
) as out:
    for name in ("modules", "stdlib.zip"):
        out.add(bundle / name, "_python_bundle/" + name, filter=clean)
    prefix = "_python_bundle/site-packages/"
    for name in ("PySide6", "shiboken6", "_cffi_backend.so", "selectolax", "cryptography"):
        out.add(bundle / "site-packages" / name, prefix + name, filter=clean)
    for name in (
        "cffi",
        "pycparser",
        "certifi",
        "tuf",
        "securesystemslib",
        "urllib3",
        "leakedzone_api",
        "base_api",
        "tenacity",
        "cachetools",
    ):
        out.add(site / name, prefix + name, filter=clean)
    out.add(build / "_ios_ffmpeg.so", prefix + "_ios_ffmpeg.so", filter=clean)
    out.add(build / "curl_cffi-0.17.1/curl_cffi", prefix + "curl_cffi", filter=clean)
    for package in [
        "curl_cffi",
        "tuf",
        "securesystemslib",
        "urllib3",
        "unofficial_api_for_leakedzone",
        "eaf_base_api",
        "certifi",
        "cachetools",
        "tenacity",
        "cffi",
        "pycparser",
    ]:
        info = next(site.glob(package + "-*.dist-info"))
        out.add(info, prefix + info.name, filter=clean)
version = hashlib.sha256()
for path in [archive, pybundle]:
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024**2), b""):
            version.update(chunk)
(main / "res/values/strings.xml").write_text(f"""<resources>
<string name="app_name">LeakedZone Downloader</string>
<string name="private_version">{version.hexdigest()}</string>
<string name="presplash_color">#121319</string>
</resources>""")
subprocess.run(["./gradlew", "assemble" + mode.title(), "--max-workers=3"], cwd=project, check=True)
apk = next((project / "build/outputs/apk" / mode).glob("*.apk"))
shutil.copy2(apk, build / f"LeakedZone-{mode}.apk")
