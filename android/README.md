# Spotify Lyrics for Android

The Android version of the app: shows the line you're hearing in Spotify as your Discord status, from your phone.

## How it works

| Piece | Desktop | Android |
|---|---|---|
| What's playing | Windows media controls | Spotify's media session, readable once you give the app notification access |
| Official Spotify only | Spotify.exe's code signature | The Spotify app's signing certificate (Spotify AB) |
| Lyrics / album art | LRCLIB / iTunes | Same |
| Discord status | Discord desktop app's local pipe | Discord's Social SDK, which talks to the Discord app on the phone. No login inside this app. |
| Keep running | Tray icon | A notification that shows the current lyric |

You need Android 7 or newer, plus Spotify and Discord installed, with Discord signed in.

## Where things live

| File | What it does |
|---|---|
| `app/src/main/java/.../LyricsService.kt` | The engine, ported from `lyricsrpc/core.py`. Decides when to update Discord and runs the notification |
| `.../Spotify.kt` | Reads Spotify's media session and checks the app's signature |
| `.../Lyrics.kt` | LRCLIB, iTunes, LRC parsing, line picking, the 5-per-20-seconds rate limiter |
| `.../Bridge.kt` + `app/src/main/cpp/bridge.cpp` | Calls into Discord's C++ SDK |
| `.../MainActivity.kt` | Setup, live lyrics, preview and settings screens (Jetpack Compose) |
| `.../Settings.kt` | Settings, same keys as desktop |

## Build it

1. Install Android Studio with the NDK (28.2) and CMake (3.22).
2. Get Discord's SDK: in the [Developer Portal](https://discord.com/developers/applications), open your app, go to Social SDK, fill in the form once, then download `DiscordSocialSdk-<version>.zip` from Downloads.
3. From the zip, copy `discord_social_sdk/lib/release/discord_partner_sdk.aar` to `android/app/libs/`. It's ignored by git, because Discord's terms don't allow sharing it.
4. Build:

```powershell
cd android
.\gradlew.bat assembleDebug
```

The APK lands in `app/build/outputs/apk/debug/app-debug.apk`. Install it with `adb install -r` or copy it to the phone.

To build it on GitHub too, add a repository secret `DISCORD_SDK_AAR_URL` with a private link to the `.aar`. Without it, the Android job skips itself.

## Notes

- The SDK sets your status without any login when the Discord app on the phone is installed and signed in. This needs Social SDK 1.10 or newer.
- Some phones (Oppo, OnePlus, Xiaomi, Samsung) stop background apps. The app asks to run without battery limits; say yes, or your status freezes when the screen is off.
- Update timing works like desktop: at most 5 updates per 20 seconds, each line sent early by the "Send lines early" setting.
