"""
Engine: watches the genuine Spotify app, fetches synced lyrics and drives
Discord Rich Presence. Runs on its own thread with its own asyncio loop and
reports to the UI through a listener object.
"""

import asyncio
import datetime as dt
import hashlib
import json
import logging
import os
import re
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import deque

import psutil

from . import APP_AUTHOR, APP_NAME, VERSION
from .settings import CACHE_DIR

log = logging.getLogger("engine")
USER_AGENT = f"spotify-lyrics-rpc/{VERSION}"
PLAYING = 4  # GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING


# ----------------------------------------------------------------------------
# Genuine Spotify check
# ----------------------------------------------------------------------------

def is_spotify_source(app_id):
    app_id = (app_id or "").lower()
    # Installer build reports "Spotify.exe"; Microsoft Store build reports
    # "SpotifyAB.SpotifyMusic_<publisher>!Spotify".
    return app_id == "spotify.exe" or app_id.startswith("spotifyab.spotifymusic_")


class SpotifyVerifier:
    def __init__(self):
        self._sig_cache = {}           # exe path -> bool
        self._scan = (0.0, False)      # (time, result)

    def _signed_by_spotify(self, path):
        if path in self._sig_cache:
            return self._sig_cache[path]
        ps = (
            "$s = Get-AuthenticodeSignature -LiteralPath $env:SPOTIFY_EXE;"
            "\"$($s.Status)|$($s.SignerCertificate.Subject)\""
        )
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                capture_output=True, text=True, timeout=20,
                env={**os.environ, "SPOTIFY_EXE": path},
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.strip()
        except Exception:
            log.exception("Signature check failed to run")
            return False
        status, _, subject = out.partition("|")
        ok = status == "Valid" and "O=Spotify" in subject
        log.info("Spotify.exe signature: %s (%s) -> %s", status, subject or "no signer",
                 "genuine" if ok else "rejected")
        self._sig_cache[path] = ok
        return ok

    def is_genuine(self, app_id, check_signature):
        if not is_spotify_source(app_id):
            return False
        if not check_signature or app_id.lower().startswith("spotifyab.spotifymusic_"):
            return True  # Windows verifies Store packages itself
        if time.monotonic() - self._scan[0] < 10:
            return self._scan[1]
        paths = {p.info["exe"] for p in psutil.process_iter(["name", "exe"])
                 if (p.info["name"] or "").lower() == "spotify.exe" and p.info["exe"]}
        ok = bool(paths) and all(self._signed_by_spotify(p) for p in paths)
        self._scan = (time.monotonic(), ok)
        return ok


async def read_spotify(manager, verifier, check_signature):
    """Returns (status, track). status: 'none' | 'rejected' | 'ok'."""
    rejected = False
    for session in manager.get_sessions():
        app_id = session.source_app_user_model_id
        if not is_spotify_source(app_id):
            continue
        if not verifier.is_genuine(app_id, check_signature):
            rejected = True
            continue
        props = await session.try_get_media_properties_async()
        if not props or not props.title:
            return "ok", None
        timeline = session.get_timeline_properties()
        playing = session.get_playback_info().playback_status == PLAYING
        pos = timeline.position.total_seconds()
        if playing and timeline.last_updated_time:
            last = timeline.last_updated_time
            if last.tzinfo is None:
                last = last.replace(tzinfo=dt.timezone.utc)
            pos += (dt.datetime.now(dt.timezone.utc) - last).total_seconds()
        duration = timeline.end_time.total_seconds()
        if duration > 0:
            pos = min(max(pos, 0.0), duration)
        return "ok", {
            "title": props.title, "artist": props.artist, "album": props.album_title,
            "duration": duration, "position": pos, "playing": playing,
        }
    return ("rejected" if rejected else "none"), None


# ----------------------------------------------------------------------------
# Lyrics, artwork (with disk cache)
# ----------------------------------------------------------------------------

def http_get(url, as_json=True):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=10) as r:
        data = r.read()
    return json.loads(data.decode("utf-8")) if as_json else data


LRC_LINE = re.compile(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)")


def parse_lrc(text):
    lines = []
    for raw in text.splitlines():
        m = LRC_LINE.match(raw.strip())
        if m:
            lines.append((int(m.group(1)) * 60 + float(m.group(2)), m.group(3).strip()))
    lines.sort(key=lambda x: x[0])
    return lines


def _cache_path(title, artist):
    h = hashlib.sha1(f"{artist}\n{title}".lower().encode("utf-8")).hexdigest()[:20]
    return CACHE_DIR / "lyrics" / f"{h}.json"


def fetch_lyrics(title, artist, album, duration):
    path = _cache_path(title, artist)
    if path.exists():
        try:
            return [tuple(x) for x in json.loads(path.read_text(encoding="utf-8"))]
        except (OSError, ValueError):
            pass
    lyrics = []
    q = {"track_name": title, "artist_name": artist}
    if album:
        q["album_name"] = album
    if duration > 0:
        q["duration"] = round(duration)
    try:
        data = http_get("https://lrclib.net/api/get?" + urllib.parse.urlencode(q))
        if data.get("syncedLyrics"):
            lyrics = parse_lrc(data["syncedLyrics"])
    except Exception:
        pass
    if not lyrics:
        try:
            results = http_get("https://lrclib.net/api/search?" + urllib.parse.urlencode(
                {"track_name": title, "artist_name": artist}))
            results = [r for r in results if r.get("syncedLyrics")]
            if duration > 0:
                results.sort(key=lambda r: abs((r.get("duration") or 0) - duration))
            if results:
                lyrics = parse_lrc(results[0]["syncedLyrics"])
        except Exception as e:
            log.warning("Lyrics lookup failed: %s", e)
            return []  # don't cache network failures
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(lyrics), encoding="utf-8")
    except OSError:
        pass
    return lyrics


def fetch_artwork(title, artist):
    """Returns (url, image bytes) or (None, None)."""
    try:
        data = http_get("https://itunes.apple.com/search?" + urllib.parse.urlencode(
            {"term": f"{artist} {title}", "entity": "song", "limit": 1}))
        if data.get("results"):
            url = data["results"][0]["artworkUrl100"].replace("100x100", "512x512")
            return url, http_get(url, as_json=False)
    except Exception:
        pass
    return None, None


def fetch_app_name(client_id):
    """Look up a Discord application's public name. Returns name, or None if the ID doesn't exist.
    Raises OSError when Discord can't be reached."""
    try:
        data = http_get(f"https://discord.com/api/v10/applications/{client_id}/rpc")
        return data.get("name")
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            return None
        raise


def clear_cache():
    import shutil
    shutil.rmtree(CACHE_DIR, ignore_errors=True)


def line_at(lyrics, t):
    idx = -1
    for i, (start, _) in enumerate(lyrics):
        if start <= t:
            idx = i
        else:
            break
    return idx


def pick_line(lyrics, t, almost_over_s):
    """Line to put on top. If the active line is about to end, jump to the next one."""
    i = line_at(lyrics, t)
    if i + 1 < len(lyrics) and lyrics[i + 1][0] - t < almost_over_s:
        i += 1
    return i


def lyric_text(lyrics, i):
    if i < 0:
        return "♪ intro ♪"
    if i >= len(lyrics):
        return ""
    return lyrics[i][1] or "♪"


def clip(text, fallback="♪"):
    """Discord requires 2-128 characters."""
    text = (text or "").strip() or fallback
    if len(text) < 2:
        text += " "
    return text[:128]


# ----------------------------------------------------------------------------
# Discord IPC
# ----------------------------------------------------------------------------

class BadClientId(ConnectionError):
    pass


class DiscordIPC:
    def __init__(self, client_id):
        self.client_id = str(client_id)
        self.pipe = None
        self.user = None

    def connect(self):
        for i in range(10):
            try:
                self.pipe = open(rf"\\.\pipe\discord-ipc-{i}", "r+b", buffering=0)
                break
            except OSError:
                continue
        else:
            raise ConnectionError("Discord is not running")
        self._send(0, {"v": 1, "client_id": self.client_id})
        op, data = self._recv()
        if op == 2 or data.get("evt") != "READY":
            self.close()
            msg = data.get("message") or str(data)
            if data.get("code") == 4000 or "client id" in msg.lower():
                raise BadClientId(msg)
            raise ConnectionError(msg)
        u = data["data"]["user"]
        self.user = u.get("global_name") or u.get("username")

    def _send(self, op, payload):
        body = json.dumps(payload).encode("utf-8")
        self.pipe.write(struct.pack("<II", op, len(body)) + body)

    def _recv(self):
        op, length = struct.unpack("<II", self.pipe.read(8))
        return op, json.loads(self.pipe.read(length).decode("utf-8"))

    def set_activity(self, activity):
        self._send(1, {"cmd": "SET_ACTIVITY",
                       "args": {"pid": os.getpid(), "activity": activity},
                       "nonce": str(uuid.uuid4())})
        _, data = self._recv()
        if data.get("evt") == "ERROR":
            raise ValueError(data.get("data"))

    def close(self):
        if self.pipe:
            try:
                self.pipe.close()
            except OSError:
                pass
        self.pipe = None


class RateLimiter:
    """Discord allows 5 SET_ACTIVITY calls per 20 s. Never exceed that window."""

    def __init__(self, max_updates=5, window_s=20.5, min_gap_s=2.0):
        self.max, self.window, self.min_gap = max_updates, window_s, min_gap_s
        self.sent = deque()

    def _prune(self):
        now = time.monotonic()
        while self.sent and now - self.sent[0] >= self.window:
            self.sent.popleft()
        return now

    def remaining(self):
        self._prune()
        return self.max - len(self.sent)

    def can_send(self):
        now = self._prune()
        if len(self.sent) >= self.max:
            return False
        return not self.sent or now - self.sent[-1] >= self.min_gap

    def record(self):
        self.sent.append(time.monotonic())


# ----------------------------------------------------------------------------
# Engine
# ----------------------------------------------------------------------------

class Listener:
    """Override in the UI. Called from the engine thread."""
    def spotify_status(self, status): ...        # none | rejected | paused | playing
    def discord_status(self, status, user): ...  # connecting | connected | offline | bad_id
    def track(self, info): ...                   # dict with lyrics, artwork_bytes...
    def progress(self, position, playing): ...
    def presence(self, activity): ...            # dict or None


def build_activity(np, lyrics, top, artwork_url, second_line):
    song_line = f"{np['title']} • {np['artist']}"
    if lyrics:
        details = lyric_text(lyrics, top)
        nxt = lyric_text(lyrics, top + 1)
        state = f"→ {nxt}" if (second_line == "next" and nxt) else song_line
    else:
        details, state = np["title"], np["artist"]
    activity = {
        "type": 2,                 # "Listening to"
        "status_display_type": 2,  # member list shows the lyric line
        "details": clip(details),
        "state": clip(state),
        "assets": {
            "large_image": artwork_url or "spotify",
            # The djo022 badge in the corner of the album art. Upload assets/stamp.png
            # to the Discord app's Rich Presence > Art Assets as "djo022".
            "small_image": "djo022",
            "small_text": f"by {APP_AUTHOR}",
        },
    }
    # Discord prints large_text as a third line. Never repeat the title.
    album = (np["album"] or "").strip()
    if state != song_line and details != np["title"]:
        activity["assets"]["large_text"] = clip(song_line)
    elif album and album.lower() != np["title"].lower():
        activity["assets"]["large_text"] = clip(album)
    if np["duration"] > 0:
        start_ms = int(time.time() * 1000) - int(np["position"] * 1000)
        activity["timestamps"] = {"start": start_ms, "end": start_ms + int(np["duration"] * 1000)}
    return activity


class Engine(threading.Thread):
    def __init__(self, settings, listener):
        super().__init__(daemon=True, name="engine")
        self.settings = settings
        self.listener = listener
        self._halt = threading.Event()
        self._reconnect = threading.Event()
        self._last_status = {}

    # Called from the UI thread
    def stop(self):
        self._halt.set()

    def reconnect(self):
        self._reconnect.set()

    def run(self):
        try:
            import winrt.runtime
            winrt.runtime.init_apartment(winrt.runtime.ApartmentType.MULTI_THREADED)
        except Exception:
            pass
        asyncio.run(self._main())

    def _emit_status(self, kind, *args):
        if self._last_status.get(kind) != args:
            self._last_status[kind] = args
            getattr(self.listener, kind)(*args)

    async def _main(self):
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as MediaManager,
        )
        manager = await MediaManager.request_async()
        verifier = SpotifyVerifier()
        discord = None
        limiter = RateLimiter()
        track_key, lyrics, art_url = None, [], None
        shown, cleared = None, True
        retry_at = 0.0

        def clear():
            nonlocal shown, cleared
            if discord and discord.pipe and not cleared and limiter.can_send():
                discord.set_activity(None)
                limiter.record()
                cleared, shown = True, None
                self.listener.presence(None)

        while not self._halt.is_set():
            try:
                # ---- Discord connection ----
                if self._reconnect.is_set():
                    self._reconnect.clear()
                    if discord:
                        discord.close()
                    discord, retry_at = None, 0.0
                client_id = self.settings["client_id"]
                if (discord is None or discord.pipe is None) and client_id and time.monotonic() >= retry_at:
                    self._emit_status("discord_status", "connecting", None)
                    discord = DiscordIPC(client_id)
                    try:
                        discord.connect()
                        shown, cleared = None, True
                        log.info("Connected to Discord as %s", discord.user)
                        self._emit_status("discord_status", "connected", discord.user)
                    except BadClientId:
                        log.warning("Discord rejected the Application ID")
                        self._emit_status("discord_status", "bad_id", None)
                        retry_at = time.monotonic() + 30
                    except ConnectionError:
                        self._emit_status("discord_status", "offline", None)
                        retry_at = time.monotonic() + 5

                # ---- Spotify ----
                status, np = await read_spotify(manager, verifier, self.settings["verify_signature"])
                if np is None or not np["playing"]:
                    self._emit_status("spotify_status", "paused" if np else status)
                    if np:
                        self.listener.progress(np["position"], False)
                    clear()
                    await asyncio.sleep(0.4)
                    continue
                self._emit_status("spotify_status", "playing")

                key = (np["title"], np["artist"])
                if key != track_key:
                    track_key = key
                    log.info("Now playing: %s - %s", np["artist"], np["title"])
                    self.listener.track({**np, "lyrics": [], "artwork": None, "loading": True})
                    lyrics, (art_url, art_bytes) = await asyncio.gather(
                        asyncio.to_thread(fetch_lyrics, np["title"], np["artist"], np["album"], np["duration"]),
                        asyncio.to_thread(fetch_artwork, np["title"], np["artist"]),
                    )
                    if key != track_key:
                        continue
                    self.listener.track({**np, "lyrics": lyrics, "artwork": art_bytes, "loading": False})
                self.listener.progress(np["position"], True)

                # ---- Presence ----
                connected = discord is not None and discord.pipe is not None
                if not self.settings["presence_enabled"] or not connected:
                    if connected:
                        clear()
                    await asyncio.sleep(0.1)
                    continue

                lead = self.settings["offset_ms"] / 1000.0
                second = self.settings["second_line"]
                t = np["position"] + lead
                start_ms = int(time.time() * 1000) - int(np["position"] * 1000)
                seeked = shown is not None and abs(start_ms - shown[2]) > 2000
                if shown is None or shown[0] != key or seeked or cleared or shown[3] != second:
                    urgent, optional = True, False
                elif not lyrics:
                    urgent = optional = False
                else:
                    active = line_at(lyrics, t)
                    if active == shown[1]:
                        urgent = optional = False
                    elif second == "next" and active == shown[1] + 1:
                        urgent, optional = False, limiter.remaining() >= 3
                    else:
                        urgent, optional = True, False

                if (urgent or optional) and limiter.can_send():
                    almost_over = 1.5 if limiter.remaining() <= 2 else 0.6
                    top = pick_line(lyrics, t, almost_over) if lyrics else -1
                    activity = build_activity(np, lyrics, top, art_url, second)
                    discord.set_activity(activity)
                    limiter.record()
                    shown, cleared = (key, top, start_ms, second), False
                    self.listener.presence(activity)

                await asyncio.sleep(0.1)

            except (OSError, struct.error) as e:
                log.warning("Lost Discord connection: %s", e)
                if discord:
                    discord.close()
                self._emit_status("discord_status", "offline", None)
                retry_at = time.monotonic() + 3
                await asyncio.sleep(0.5)
            except ValueError as e:
                log.warning("Discord rejected the update: %s", e)
                limiter.record()
                await asyncio.sleep(2)
            except Exception:
                log.exception("Engine error")
                await asyncio.sleep(1)

        if discord and discord.pipe:
            try:
                discord.set_activity(None)
            except Exception:
                pass
            discord.close()
