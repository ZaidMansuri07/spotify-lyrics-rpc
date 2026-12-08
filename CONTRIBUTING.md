# Contributing

Thanks for helping out. This guide gets you from a fresh clone to a running app in a few minutes.

## Run it from source

You need Windows 10 or 11, Python 3.12, Spotify (desktop app) and Discord (desktop app).

```powershell
git clone https://github.com/<you>/spotify-lyrics-rpc.git
cd spotify-lyrics-rpc
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app.py
```

The first launch asks for a Discord Application ID. Make your own test app at
https://discord.com/developers/applications so you don't touch anyone else's.

To build the exe, run `build.bat`. The result lands in `dist\SpotifyLyrics.exe`.

## Where things live

| File | What it does |
|---|---|
| `app.py` | Entry point: single-instance check, first-run setup, starts the window |
| `lyricsrpc/core.py` | The engine. Reads Spotify, fetches lyrics, decides when to update Discord |
| `lyricsrpc/ui.py` | Every window, page and widget (PySide6) |
| `lyricsrpc/settings.py` | Settings file, logging, start-with-Windows |
| `tools/` | Scripts that draw the icon and the djo022 badge |
| `assets/` | Icon and badge images bundled into the exe |

### How the engine works

1. **Spotify:** Windows' media controls report the song and position. The engine accepts only sessions from `Spotify.exe` (or the Store app), and it checks that the exe carries Spotify AB's code signature.
2. **Lyrics:** LRCLIB supplies lyrics with a timestamp per line. The engine saves them under `%APPDATA%\SpotifyLyricsRPC\cache`.
3. **Discord:** the engine talks to the Discord desktop app over its local named pipe (`\.\pipe\discord-ipc-0`), with no library in between.
4. **Timing:** Discord allows 5 presence updates per 20 seconds. `RateLimiter` enforces that. The main loop sends an update when the line being sung isn't on the card, plans `offset_ms` ahead to cover Discord's delay, and skips lines that are about to end when it's short on updates.

The engine runs on its own thread. It reports to the UI through `core.Listener`, which `ui.EngineListener` turns into Qt signals.

## Making changes

- Keep a pull request to one change. Say what you changed and how you tested it.
- Test against the real apps: play a song, watch the lyrics view, and check your Discord profile from a second account or a friend's.
- Never raise the update rate above Discord's limit. Discord drops updates past it, and repeat offenders can get rate limited.
- UI text: short, direct, no jargon. Say what happens ("Friends see each line as you hear it"), not how the code does it.

## Good first issues

- Show plain (untimed) lyrics when a song has no synced lyrics
- Let users nudge timing per song
- Translate the UI
- Android version (see the Android notes in the README)

## Reporting bugs

Open an issue with the bug template. Attach `%APPDATA%\SpotifyLyricsRPC\app.log`.
