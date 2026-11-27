#!/bin/bash
# Run with a universal2 python.org Python, PyInstaller 6.22.0 and the pure Python fontTools 4.69.1 wheel.
set -euo pipefail
cd "$(dirname "$0")/../.."
root="$PWD"
output_dir="${COUNTERFRAME_RELEASE_DIR:-$root/release/3.3.4}"
python_bin="${PYTHON:-python3}"
"$python_bin" - <<'PY'
from importlib.metadata import distribution
fonttools = distribution("fonttools")
if fonttools.version != "4.69.1" or "Tag: py3-none-any" not in fonttools.read_text("WHEEL"):
    raise SystemExit("Install fonttools-4.69.1-py3-none-any.whl in the build environment.")
PY
mkdir -p "$output_dir"
tmp="$(mktemp -d "$output_dir/.build-mac.XXXXXXXX")"
trap 'rm -rf "$tmp"' EXIT
stage="$tmp/package"
app="$stage/Counterframe.app"
background="$stage/Counterframe 背景啟動.app"
mac="$app/Contents/MacOS"
resources="$app/Contents/Resources"
mkdir -p "$mac" "$resources" "$tmp/Counterframe.iconset" "$background/Contents/MacOS" "$background/Contents/Resources"
cp desktop/macos/Info.plist "$app/Contents/"
plist="$background/Contents/Info.plist"
cp "$app/Contents/Info.plist" "$plist"
plutil -replace CFBundleIdentifier -string org.counterframe.desktop.background "$plist"
plutil -replace CFBundleName -string "Counterframe 背景啟動" "$plist"
plutil -replace CFBundleExecutable -string CounterframeBackground "$plist"
plutil -insert LSUIElement -bool YES "$plist"
export MACOSX_DEPLOYMENT_TARGET=13.0
for cpu in arm64 x86_64; do
    for name in Counterframe CounterframeReader CounterframeBackground; do
        src="desktop/macos/main.swift"
        if [[ "$name" == CounterframeReader ]]; then src="Reader.swift"; fi
        if [[ "$name" == CounterframeBackground ]]; then src="desktop/macos/background.swift"; fi
        sources=("$src")
        if [[ "$name" != CounterframeReader ]]; then sources+=(desktop/macos/Interface.swift); fi
        xcrun swiftc -O -module-cache-path "$tmp/modules" -target "$cpu-apple-macos13.0" "${sources[@]}" -o "$tmp/$name-$cpu"
    done
done
lipo -create "$tmp/CounterframeBackground-arm64" "$tmp/CounterframeBackground-x86_64" -output "$background/Contents/MacOS/CounterframeBackground"
for name in Counterframe CounterframeReader; do
    lipo -create "$tmp/$name-arm64" "$tmp/$name-x86_64" -output "$mac/$name"
done
for size in 16 32 64 128 256 512 1024; do
    sips -z "$size" "$size" desktop/counterframe.png --out "$tmp/Counterframe.iconset/$size.png" >/dev/null
done
"$python_bin" - "$tmp/Counterframe.iconset" "$resources/Counterframe.icns" <<'PY'
from pathlib import Path
import struct, sys
def chunk(kind, data):
    return struct.pack(">4sI", kind, len(data) + 8) + data
types = {16:b"icp4",32:b"icp5",64:b"icp6",128:b"ic07",256:b"ic08",512:b"ic09",1024:b"ic10"}
images = (chunk(kind, (Path(sys.argv[1])/f"{size}.png").read_bytes()) for size, kind in types.items())
Path(sys.argv[2]).write_bytes(chunk(b"icns", b"".join(images)))
PY
"$python_bin" -m PyInstaller --clean --noconfirm --log-level WARN --onedir --name CounterframeService \
    --target-architecture universal2 --workpath "$tmp/work" --specpath "$tmp" --distpath "$tmp/dist" \
    --collect-submodules fontTools.ttLib.tables --collect-submodules fontTools.cffLib \
    --collect-submodules fontTools.encodings --hidden-import fontTools.subset \
    --exclude-module windows_reader --exclude-module tkinter counter.py
mv "$tmp/dist/CounterframeService" "$resources/Service"
"$python_bin" -B -c 'import counter; print("\n".join(counter.ASSETS.values()))' | while read -r name; do cp "$name" "$resources/"; done
cp LICENSE "$resources/Counterframe-LICENSE"
cp desktop/macos/ThirdPartyNotices.txt "$resources/ThirdPartyNotices.txt"
"$python_bin" - "$resources" <<'PY'
import importlib.metadata, pathlib, shutil, sys
for entry in importlib.metadata.files("fonttools"):
    if entry.name in ("LICENSE", "LICENSE.external"):
        shutil.copyfile(entry.locate(), pathlib.Path(sys.argv[1], "fontTools-" + entry.name + ".txt"))
PY
"$python_bin" -c 'import pathlib, sysconfig, shutil, sys; shutil.copy(pathlib.Path(sysconfig.get_path("stdlib"))/"LICENSE.txt", sys.argv[1])' "$resources/Python-LICENSE.txt"
"$python_bin" -c 'import importlib.metadata as m, shutil, sys; license_file=next(p for p in m.files("pyinstaller") if p.name=="COPYING.txt"); shutil.copy(license_file.locate(), sys.argv[1])' "$resources/PyInstaller-LICENSE.txt"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
cp "$resources/Counterframe.icns" "$background/Contents/Resources/"
codesign --force --sign - "$background"
codesign --verify --deep --strict "$background"
ditto -c -k --sequesterRsrc "$stage" "$tmp/Counterframe-macOS.zip"
for item in "$app" "$background"; do
    name="${item##*/}"
    if [[ -e "$output_dir/$name" ]]; then mv "$output_dir/$name" "$tmp/previous-$name"; fi
    if ! mv "$item" "$output_dir/$name"; then
        if [[ -e "$tmp/previous-$name" ]]; then mv "$tmp/previous-$name" "$output_dir/$name"; fi
        exit 1
    fi
done
mv -f "$tmp/Counterframe-macOS.zip" "$output_dir/Counterframe-macOS.zip"
