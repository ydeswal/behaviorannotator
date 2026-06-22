@echo off
setlocal

set APP_NAME=Behavior Annotator
set SCRIPT_NAME=behavior_annotator.py
set ICON_FILE=app_icon.ico

cd /d "%~dp0"

echo Creating Python virtual environment...
py -3 -m venv .venv
call .venv\Scripts\activate.bat

echo Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt

echo Cleaning old build files...
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul
del "%APP_NAME%.spec" 2>nul

set ICON_ARG=
if exist "%ICON_FILE%" (
    set ICON_ARG=--icon "%ICON_FILE%"
    echo Using icon: %ICON_FILE%
) else (
    echo No app_icon.ico found. Building with default icon.
)

echo Building Windows app...
pyinstaller --clean --onedir --windowed --name "%APP_NAME%" %ICON_ARG% "%SCRIPT_NAME%"

echo.
echo Done.
echo App exe: dist\%APP_NAME%\%APP_NAME%.exe
echo Zip the full dist\%APP_NAME% folder to share it.
pause
