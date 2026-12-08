"""Settings, data folders and Windows autostart."""

import json
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import APP_ID

DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_ID
CACHE_DIR = DATA_DIR / "cache"
LOG_PATH = DATA_DIR / "app.log"
SETTINGS_PATH = DATA_DIR / "settings.json"

DEFAULTS = {
    "client_id": "",
    "offset_ms": 1200,
    "second_line": "next",       # "next" = upcoming lyric, "song" = title • artist
    "verify_signature": True,
    "presence_enabled": True,
    "start_with_windows": False,
    "start_minimized": False,
    "close_to_tray": True,
    "show_spotify_tip": True,
}


def valid_client_id(value):
    value = (value or "").strip()
    return value.isdigit() and 17 <= len(value) <= 20


class Settings:
    """Thread-safe settings store. The engine reads, the UI writes."""

    def __init__(self):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._data = dict(DEFAULTS)
        if SETTINGS_PATH.exists():
            try:
                self._data.update(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                logging.exception("Could not read settings, using defaults")

    def __getitem__(self, key):
        with self._lock:
            return self._data[key]

    def set(self, key, value):
        with self._lock:
            self._data[key] = value
            data = dict(self._data)
        tmp = SETTINGS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_PATH)


def setup_logging():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(LOG_PATH, maxBytes=512_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stdout and not getattr(sys, "frozen", False):
        try:
            sys.stdout.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
        root.addHandler(logging.StreamHandler(sys.stdout))


# ----------------------------------------------------------------------------
# Start with Windows (HKCU Run key, no admin needed)
# ----------------------------------------------------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    script = Path(__file__).resolve().parent.parent / "app.py"
    return f'"{pythonw}" "{script}" --minimized'


def set_autostart(enabled):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(key, APP_ID)
            except FileNotFoundError:
                pass
