# Behavior Annotator

A desktop video behavior-annotation app with optional photometry trace viewing.

## Main features

- Load a video.
- Define behavior keys.
- Annotate duration behaviors: press once to start, press again to stop.
- Annotate single-event behaviors: press once to save the event.
- Save annotations to CSV.
- Reload/edit an existing annotation CSV for the same video.
- Optional bottom photometry viewer:
  - No trace
  - 1 trace
  - 2 traces
- Click or drag on a photometry trace to jump the video to that timestamp.
- Playback speed controls.

## Files in this repository

```text
behavior_annotator.py      Main app source code
requirements.txt           Python dependencies
build_mac_app.sh           Builds a macOS .app and release .zip
build_windows_app.bat      Optional Windows .exe build script
.gitignore                 Prevents committing build artifacts
README.md                  This guide
```

## Run from source on Mac

```bash
cd /path/to/BehaviorAnnotator
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python behavior_annotator.py
```

## Build the Mac app

```bash
cd /path/to/BehaviorAnnotator
chmod +x build_mac_app.sh
./build_mac_app.sh
```

Output:

```text
dist/Behavior Annotator.app
dist/Behavior Annotator-mac-universal2.zip
```

If universal2 is not supported on your Mac/Python setup, the script automatically falls back to a current-architecture build:

```text
dist/Behavior Annotator-mac-current-arch.zip
```

## Optional Mac app icon

Put an icon file in this folder named:

```text
app_icon.icns
```

Then run:

```bash
./build_mac_app.sh
```

## Build the Windows app

On Windows:

```bat
build_windows_app.bat
```

Output:

```text
dist\Behavior Annotator\Behavior Annotator.exe
```

Zip the full `dist\Behavior Annotator` folder to share the Windows app.
