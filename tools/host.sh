# host.sh -- what differs between the PCs the build runs on: Windows (Git Bash), macOS, Linux.
# Sourced by the build scripts after ROOT is set. Defines:
#
#   HOST          windows | mac | linux
#   EXE, BAT      ".exe", ".bat" on Windows; empty elsewhere (javac.exe, d8.bat, clang.exe...)
#   CPSEP         the Java class path separator: ";" on Windows, ":" elsewhere
#   win, mix      a path as native Windows tools want it (C:\x\y, C:/x/y); unchanged elsewhere
#   unix          a path for this shell (cygpath -u on Windows); unchanged elsewhere
#   SDK           the Android SDK: on Windows %LOCALAPPDATA%\Android\Sdk; elsewhere $ANDROID_HOME,
#                 else .cache/android-sdk, else the OS default
#   NDK, NDK_BIN  NDK 27.2.12479018 and its LLVM tools for this host
#   CMAKE_BIN     the SDK's CMake 3.22.1 (with its ninja)
#   JDK           a JDK 17's bin: on Windows ~/.cache/silksong/jdk17; elsewhere $JAVA_HOME,
#                 else .cache/jdk17
#   PYTHON        the venv's python (.cache/venv), unless PY or PYTHON is set
#   sha256        sha256 of a file or stdin, as sha256sum prints it
#   size_mtime    "<bytes> <mtime seconds>" of a file
case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) HOST=windows ;;
    Darwin) HOST=mac ;;
    *) HOST=linux ;;
esac

if [ "$HOST" = windows ]; then
    EXE=.exe; BAT=.bat; CPSEP=';'
    win() { cygpath -w "$1"; }
    mix() { cygpath -m "$1"; }
    unix() { cygpath -u "$1"; }
    NDK_HOST=windows-x86_64
    SDK_DEFAULT=$(cygpath -u "$LOCALAPPDATA/Android/Sdk")
else
    EXE=; BAT=; CPSEP=':'
    win() { printf '%s\n' "$1"; }
    mix() { printf '%s\n' "$1"; }
    unix() { printf '%s\n' "$1"; }
    if [ "$HOST" = mac ]; then NDK_HOST=darwin-x86_64; SDK_DEFAULT="$HOME/Library/Android/sdk"
    else NDK_HOST=linux-x86_64; SDK_DEFAULT="$HOME/Android/Sdk"; fi
fi

# Windows keeps the paths it always had; elsewhere the environment, then this checkout's .cache.
if [ "$HOST" = windows ]; then SDK=$SDK_DEFAULT
elif [ -n "${ANDROID_HOME:-}" ]; then SDK=$ANDROID_HOME
elif [ -d "$ROOT/.cache/android-sdk/build-tools" ]; then SDK="$ROOT/.cache/android-sdk"
else SDK=$SDK_DEFAULT; fi
NDK="$SDK/ndk/27.2.12479018"
NDK_BIN="$NDK/toolchains/llvm/prebuilt/$NDK_HOST/bin"
CMAKE_BIN="$SDK/cmake/3.22.1/bin"

if [ "$HOST" = windows ]; then JDK=$(ls -d "$HOME"/.cache/silksong/jdk17/*/bin | head -1)
elif [ -n "${JAVA_HOME:-}" ]; then JDK="$JAVA_HOME/bin"
else JDK=$( { ls -d "$ROOT"/.cache/jdk17/*/Contents/Home/bin "$ROOT"/.cache/jdk17/*/bin 2>/dev/null || true; } | head -1); fi
# The SDK's d8 and apksigner are scripts that look for java through JAVA_HOME.
[ "$HOST" = windows ] || [ -z "$JDK" ] || export JAVA_HOME="${JDK%/bin}"

if [ "$HOST" = windows ]; then PYTHON=${PY:-${PYTHON:-"$ROOT/.cache/venv/Scripts/python"}}
else PYTHON=${PY:-${PYTHON:-"$ROOT/.cache/venv/bin/python"}}; fi

sha256() {
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi
}
size_mtime() {
    if stat -c '%s %Y' "$1" >/dev/null 2>&1; then stat -c '%s %Y' "$1"; else stat -f '%z %m' "$1"; fi
}

# For the Python tools that run the NDK's clang (tools/stubs, tools/il2cpp-build): its bin, as a
# path this OS's Python can open.
export MOUSE_NDK_BIN=$(mix "$NDK_BIN")
