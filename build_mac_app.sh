#!/bin/bash
set -e

APP_NAME="Behavior Annotator"
SCRIPT_NAME="behavior_annotator.py"
ICON_FILE="app_icon.icns"

cd "$(dirname "$0")"

echo "Creating Python virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

echo "Installing dependencies..."
python -m pip install --upgrade pip
pip install -r requirements.txt

echo "Cleaning old build files..."
rm -rf build dist "$APP_NAME.spec"

ICON_ARG=""
if [ -f "$ICON_FILE" ]; then
  ICON_ARG="--icon $ICON_FILE"
  echo "Using icon: $ICON_FILE"
else
  echo "No app_icon.icns found. Building with default icon."
fi

echo "Building macOS app..."
# universal2 makes one app intended for both Apple Silicon and Intel Macs.
# It requires a universal2 Python and compatible dependency wheels.
if pyinstaller --clean --windowed --name "$APP_NAME" --target-arch universal2 $ICON_ARG "$SCRIPT_NAME"; then
  ZIP_NAME="$APP_NAME-mac-universal2.zip"
else
  echo ""
  echo "Universal2 build failed. Falling back to current Mac architecture..."
  rm -rf build dist "$APP_NAME.spec"
  pyinstaller --clean --windowed --name "$APP_NAME" $ICON_ARG "$SCRIPT_NAME"
  ZIP_NAME="$APP_NAME-mac-current-arch.zip"
fi

echo "Creating zip for GitHub release..."
cd dist
ditto -c -k --sequesterRsrc --keepParent "$APP_NAME.app" "$ZIP_NAME"

echo ""
echo "Done."
echo "App bundle: $(pwd)/$APP_NAME.app"
echo "Zip file:   $(pwd)/$ZIP_NAME"
