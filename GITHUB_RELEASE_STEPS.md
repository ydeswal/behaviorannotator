# Step-by-step GitHub upload and release guide

## Part A — Create a new GitHub repository

1. Go to GitHub.
2. Click the `+` button.
3. Choose `New repository`.
4. Repository name: `behavior-annotator`
5. Choose `Public` or `Private`.
6. Do not add a README if you already have this folder's README.
7. Click `Create repository`.

## Part B — Upload the source code from Terminal

From the folder containing `behavior_annotator.py`:

```bash
cd /path/to/BehaviorAnnotator

git init
git add behavior_annotator.py requirements.txt build_mac_app.sh build_windows_app.bat README.md .gitignore
git commit -m "Initial Behavior Annotator app"

git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/behavior-annotator.git
git push -u origin main
```

Replace `YOUR_USERNAME` with your GitHub username.

## Part C — Build the downloadable Mac app

```bash
chmod +x build_mac_app.sh
./build_mac_app.sh
```

This creates one of these:

```text
dist/Behavior Annotator-mac-universal2.zip
dist/Behavior Annotator-mac-current-arch.zip
```

## Part D — Create a GitHub release

Create a version tag:

```bash
git tag v1.0.0
git push origin v1.0.0
```

Then on GitHub:

```text
Repository → Releases → Draft a new release
```

Use:

```text
Tag: v1.0.0
Title: Behavior Annotator v1.0.0
```

Upload the zip file from `dist/`.

Then click:

```text
Publish release
```

## Part E — What users do

Users download the zip from GitHub Releases, unzip it, then open:

```text
Behavior Annotator.app
```

If macOS blocks it, right-click the app and choose:

```text
Open
```

## Important notes

- Do not upload the full `dist/Behavior Annotator.app` folder into normal Git commits.
- Upload the zipped built app to GitHub Releases instead.
- Build Mac apps on a Mac.
- Build Windows apps on Windows.
