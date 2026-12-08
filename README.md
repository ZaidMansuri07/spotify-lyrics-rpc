# Spotify Lyrics by djo022

Shows the line you're hearing in Spotify as your Discord status, timed to the music.

![Spotify Lyrics app](docs/screenshot.png)

## Get started

You need Windows 10 or 11 with the Spotify and Discord desktop apps.

1. Download `SpotifyLyrics.exe` from [Releases](../../releases), or from the latest [Build](../../actions/workflows/build.yml) run.
2. Make a Discord app at https://discord.com/developers/applications (New Application) and copy its Application ID.
3. Open `SpotifyLyrics.exe` and paste the ID when it asks. You do this once. After that the app runs from the tray.

## Make your Discord app look right (once, in the Developer Portal)

Open https://discord.com/developers/applications and pick your app.

- **Name:** General Information → Name. Discord shows it after "Listening to". Example: `Spotify Lyrics by djo022`.
- **djo022 badge:** Rich Presence → Art Assets → Add Image. Upload `assets\stamp.png` and name it `djo022`. It shows as a round badge on the corner of the album art, with "by djo022" on hover.

## Put lyrics above Spotify's own status

Discord lists Spotify's built-in status first. In Discord, go to Settings → Connections → Spotify and turn off "Display Spotify as your status". The app has no way to change Discord's order itself.

## Features

- Live lyrics view, with the current line highlighted and scrolling
- Preview of what friends see on your profile
- Turn presence on or off from the window or the tray
- Start with Windows, start in the tray, keep running when closed
- Timing slider, plus a choice of what shows on the second line (next lyric or song name)
- Official Spotify only: checks that Spotify.exe carries Spotify AB's code signature
- Saves lyrics so repeat plays load instantly
- Opens only one copy at a time. Launching it again brings the window back.

Settings and logs live in `%APPDATA%\SpotifyLyricsRPC`.

## Build from source

See [CONTRIBUTING.md](CONTRIBUTING.md). Short version: Python 3.12, `pip install -r requirements.txt`, then `python app.py` to run or `build.bat` to make the exe.

## Android

Yes, in early testing. The Android app uses Discord's official Social SDK, which sets your status through the Discord app on your phone, with no login inside this app. You need Android 7 or newer, Spotify, and Discord signed in.

1. Install the APK from [Releases](../../releases).
2. Open it, paste your Discord Application ID, and turn on notification access when it asks. That's how Android lets it see what Spotify is playing. It never reads your notifications.
3. Allow it to run without battery limits, so your status keeps updating with the screen off.

The current lyric also shows in your notifications. To build it yourself, see [android/README.md](android/README.md). Apps that log in with your account token break Discord's rules, and this project won't use them.

## Timing

Discord accepts only 5 status updates every 20 seconds, so the app can't send every line. It sends each line early to make up for Discord's delay, and it shows the next lyric under the current one. When lines go by fast, it skips ones that are about to end.

Lyrics come from LRCLIB and album art from the iTunes Search API. This app isn't affiliated with Spotify or Discord.

## License

MIT. See [LICENSE](LICENSE).
