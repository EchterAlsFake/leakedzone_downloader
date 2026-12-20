#!/usr/bin/env bash
# Build the two modules that differ from the existing p4a Qt runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
ref=$(realpath "${PORN_FETCH:-../Porn_Fetch}")
abi=${ANDROID_ABI:-arm64-v8a}
case "$abi" in
    arm64-v8a) machine=aarch64; cpu=aarch64; triplet=aarch64-linux-android; bits=64 ;;
    armeabi-v7a) machine=armv7l; cpu=arm; triplet=armv7a-linux-androideabi; bits=32 ;;
    x86_64) machine=x86_64; cpu=x86_64; triplet=x86_64-linux-android; bits=64 ;;
    x86) machine=i686; cpu=x86; triplet=i686-linux-android; bits=32 ;;
    *) exit 2 ;;
esac
runtime="$ref/.buildozer/android/platform/build-$abi"
other="$runtime/build/other_builds"
ndk=${ANDROID_NDK_HOME:-$HOME/.pyside6_android_deploy/android-ndk/android-ndk-r28c}
bin="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
cc="$bin/${triplet}28-clang"
inc=("$other"/python3/"$abi"__*/python3/android-build/android-root/include/python3.15)
libs="$runtime/dists/app/libs/$abi"
link=(-shared -fPIC -O2 -Wl,-z,max-page-size=16384 -Wl,-z,defs -Wl,--exclude-libs,ALL -I"$inc" -L"$libs")
mkdir -p build
cd build
fetch() {
    if [ ! -f "$1" ]; then curl -fLSs "$2" -o "$1"; fi
    echo "$3  $1" | sha256sum --check
    tar xf "$1"
}
fetch curl.tar.gz https://files.pythonhosted.org/packages/f9/9f/6768cb0e1d4925ae3e6414d55bbe0292d8bdbf48168f49da79c8a0b36d83/curl_cffi-0.17.1.tar.gz ff04c638ce020e3b2925184f83aa7ef8039557b94c0e3dacf39cc6040a59f254
fetch ffmpeg.tar.xz https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz 8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e
cd curl_cffi-0.17.1
curl_lib=("$other"/libcurl_impersonate/"$abi"__*/libcurl_impersonate)
test -f "$curl_lib/libcurl-impersonate.a"
CIBW_PLATFORM=android CURL_CFFI_TARGET_MACHINE="$machine" CURL_CFFI_TARGET_POINTER_SIZE="$bits" IMPERSONATE_BUILD_DIR="$curl_lib" \
    IMPERSONATE_LINK_TYPE=static "$root/.venv/bin/python" -c 'from scripts.build import ffibuilder; ffibuilder.emit_c_code("wrapper.c")'
"$cc" "${link[@]}" -Iinclude -Iffi -I"$curl_lib/include" wrapper.c ffi/shim.c \
    "$curl_lib/libcurl-impersonate.a" -lc++ -lm -ldl -llog -lpython3.15 -o curl_cffi/_wrapper.so
"$bin/llvm-strip" curl_cffi/_wrapper.so
cd ../ffmpeg-9.0.2
./configure --arch="$cpu" --disable-x86asm --target-os=android --enable-cross-compile --enable-pic \
    --cc="$cc" --ar="$bin/llvm-ar" --ranlib="$bin/llvm-ranlib" --nm="$bin/llvm-nm" \
    --strip="$bin/llvm-strip" --disable-autodetect --disable-network --disable-everything \
    --disable-programs --disable-debug --disable-doc --disable-swscale --disable-avfilter \
    --disable-avdevice --disable-swresample --enable-small --enable-protocol=file \
    --enable-demuxer=mpegts --enable-muxer=mp4 --enable-parser=h264,hevc,aac,aac_latm,mpegaudio \
    --enable-decoder=aac --enable-bsf=aac_adtstoasc,extract_extradata
make -j"${JOBS:-6}"
# Share the mobile FFmpeg bridge without the Apple-only playback probe.
sed '/extern PyObject \*ios_media_probe/d; /{"apple_probe"/c\    {NULL}};' \
    "$ref/ios-lab/device/ffmpeg/bridge.c" > android-bridge.c
"$cc" "${link[@]}" -I. android-bridge.c libavformat/libavformat.a libavcodec/libavcodec.a \
    libavutil/libavutil.a -lpython3.15 -lm -ldl -llog -o ../_ios_ffmpeg.so
"$bin/llvm-strip" ../_ios_ffmpeg.so
