#!/bin/bash
# Builds dist/Skaz.app and dist/Skaz-<version>.dmg for Apple Silicon.
# Sign them with your own certificate: run mac/make-certificate.sh once.
set -euo pipefail
cd "$(dirname "$0")/.."

# MLX comes in one build per macOS version, and the oldest one runs on all
# later ones. A separate environment keeps .venv as it is.
export MACOSX_DEPLOYMENT_TARGET=15.0
export UV_PROJECT_ENVIRONMENT=build/venv
uv sync --locked --no-default-groups --group mac --no-editable \
    --python-platform aarch64-apple-darwin
python=build/venv/bin/python

"$python" mac/icon.py build/Skaz.icns
"$python" -m PyInstaller --noconfirm --log-level WARN mac/Skaz.spec
app=dist/Skaz.app

# The same certificate every time makes a new version the same app for macOS,
# so it keeps the microphone permission.
certificate=$(security find-certificate -c "Skaz self-signed" -Z 2>/dev/null |
    awk '/^SHA-1/ {print $3}' || true)
if [ -z "$certificate" ]; then
    echo "No certificate: macOS will ask for the microphone in every version."
fi
codesign --force --deep --sign "${certificate:--}" --timestamp=none "$app"
codesign --verify --deep --strict "$app"
"$app/Contents/MacOS/Skaz" --help >/dev/null  # it starts at all

version=$("$python" -c 'from importlib.metadata import version as v; print(v("skaz"))')
rm -rf build/dmg
mkdir build/dmg
mv "$app" build/dmg/
ln -s /Applications build/dmg/Applications
hdiutil create -quiet -ov -srcfolder build/dmg -volname Skaz -format ULMO \
    "dist/Skaz-$version.dmg"
mv build/dmg/Skaz.app "$app"
du -sh "$app" "dist/Skaz-$version.dmg"
