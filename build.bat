@echo off
rem Builds dist\SpotifyLyrics.exe
cd /d "%~dp0"
if not exist .venv (
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
)
.venv\Scripts\pyinstaller --noconfirm --clean --onefile --windowed ^
  --name SpotifyLyrics --icon assets\icon.ico --add-data "assets;assets" ^
  --collect-submodules winrt ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtMultimedia --exclude-module PySide6.QtCharts --exclude-module PySide6.QtPdf ^
  --exclude-module tkinter ^
  app.py
