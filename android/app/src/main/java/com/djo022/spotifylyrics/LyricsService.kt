package com.djo022.spotifylyrics

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.SystemClock
import android.util.Log
import kotlinx.coroutines.flow.MutableStateFlow
import java.util.concurrent.Executors
import kotlin.math.abs

/** The song on screen, with its lyrics and album art once loaded. */
data class Track(
    val title: String,
    val artist: String,
    val album: String,
    val duration: Double,
    val lyrics: List<LyricLine> = emptyList(),
    val artwork: Bitmap? = null,
    val loading: Boolean = true,
)

/** What friends see on Discord, for the in-app preview. */
data class Presence(val details: String, val state: String, val largeText: String?, val hasArt: Boolean)

/** Live state the screens draw from. Written by [LyricsService]. */
object AppState {
    val running = MutableStateFlow(false)
    val spotify = MutableStateFlow("none")        // no_access | none | rejected | paused | playing
    val discord = MutableStateFlow("off")         // off | connecting | connected | offline
    val track = MutableStateFlow<Track?>(null)
    val position = MutableStateFlow(0.0)
    val playing = MutableStateFlow(false)
    val presence = MutableStateFlow<Presence?>(null)
}

/**
 * Port of the desktop Engine (lyricsrpc/core.py): watches Spotify, fetches synced lyrics and
 * keeps the Discord status in step with the music. Runs as a foreground service so Android
 * keeps it alive in the background, and shows the current lyric in its notification.
 */
class LyricsService : Service() {
    private lateinit var thread: HandlerThread
    private lateinit var handler: Handler
    private val io = Executors.newFixedThreadPool(2)

    private var appId = 0L
    private val limiter = RateLimiter()
    private var trackKey: Pair<String, String>? = null
    private var lyrics = emptyList<LyricLine>()
    private var artUrl: String? = null
    private var shown: Shown? = null
    private var cleared = true
    private var lastProbe = 0L
    private var notifiedLine = Int.MIN_VALUE
    private var notifiedKey: Any? = null

    private data class Shown(val key: Pair<String, String>, val top: Int, val startMs: Long, val second: String)

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        Settings.init(this)
        Lyrics.cacheDir = cacheDir
        startInForeground(notification("Starting…", "Waiting for Spotify"))
        thread = HandlerThread("lyrics-engine").also { it.start() }
        handler = Handler(thread.looper)
        AppState.running.value = true
        handler.post(::tick)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_TOGGLE -> Settings.update { it.copy(presenceEnabled = !it.presenceEnabled) }
            ACTION_QUIT -> {
                handler.post { clearPresence(force = true); Bridge.runCallbacks() }
                stopSelf()
            }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        AppState.running.value = false
        AppState.discord.value = "off"
        AppState.presence.value = null
        handler.removeCallbacksAndMessages(null)
        handler.post {
            if (appId != 0L) Bridge.clear()
            Bridge.runCallbacks()
            thread.quitSafely()
        }
        io.shutdownNow()
        super.onDestroy()
    }

    // ------------------------------------------------------------------ engine loop

    private fun tick() {
        try {
            step()
        } catch (e: Exception) {
            Log.e(TAG, "engine error", e)
        }
        handler.postDelayed(::tick, 100)
    }

    private fun step() {
        val s = Settings.current

        // ---- Discord ----
        val id = s.clientId.toLongOrNull() ?: 0L
        if (id != appId) {
            if (appId != 0L) Bridge.clear()
            appId = id
            shown = null; cleared = true
            if (id != 0L) {
                Bridge.init(id)
                AppState.discord.value = "connecting"
            } else {
                AppState.discord.value = "off"
            }
        }
        if (appId != 0L) Bridge.runCallbacks()
        drainEvents()

        // ---- Spotify ----
        val (status, np) = Spotify.read(this, s.verifySpotify)
        if (np == null || !np.playing) {
            AppState.spotify.value = if (np != null) "paused" else status
            AppState.playing.value = false
            if (np != null) AppState.position.value = np.position
            clearPresence()
            updateNotification(np, -1)
            return
        }
        AppState.spotify.value = "playing"
        AppState.playing.value = true
        AppState.position.value = np.position

        val key = np.title to np.artist
        if (key != trackKey) {
            trackKey = key
            lyrics = emptyList(); artUrl = null
            AppState.track.value = Track(np.title, np.artist, np.album, np.duration)
            loadTrack(np, key)
        }
        val t = np.position + s.offsetMs / 1000.0
        updateNotification(np, Lyrics.lineAt(lyrics, t))

        // ---- Presence ----
        if (appId == 0L || !s.presenceEnabled) {
            clearPresence()
            return
        }
        val offline = AppState.discord.value == "offline"
        if (offline && SystemClock.elapsedRealtime() - lastProbe < 10_000) return

        val second = s.secondLine
        val startMs = System.currentTimeMillis() - (np.position * 1000).toLong()
        val sh = shown
        val seeked = sh != null && abs(startMs - sh.startMs) > 2000
        var urgent: Boolean
        var optional = false
        if (sh == null || sh.key != key || seeked || cleared || sh.second != second) {
            urgent = true
        } else if (lyrics.isEmpty()) {
            urgent = false
        } else {
            val active = Lyrics.lineAt(lyrics, t)
            if (active == sh.top) {
                urgent = false
            } else if (second == "next" && active == sh.top + 1) {
                urgent = false
                optional = limiter.remaining() >= 3
            } else {
                urgent = true
            }
        }
        if ((urgent || optional || offline) && limiter.canSend()) {
            val almostOver = if (limiter.remaining() <= 2) 1.5 else 0.6
            val top = if (lyrics.isNotEmpty()) Lyrics.pickLine(lyrics, t, almostOver) else -1
            sendActivity(np, top, second)
            limiter.record()
            lastProbe = SystemClock.elapsedRealtime()
            shown = Shown(key, top, startMs, second)
            cleared = false
        }
    }

    private fun drainEvents() {
        while (true) {
            val e = Bridge.pollEvent() ?: break
            when {
                e == "OK" -> AppState.discord.value = "connected"
                e.startsWith("FAIL") -> {
                    Log.w(TAG, e)
                    AppState.discord.value = "offline"
                    shown = null  // resend once Discord is back
                }
            }
        }
    }

    private fun loadTrack(np: NowPlaying, key: Pair<String, String>) {
        io.execute {
            val art = Lyrics.fetchArtwork(np.title, np.artist)
            val bmp = art.second?.let { runCatching { BitmapFactory.decodeByteArray(it, 0, it.size) }.getOrNull() }
            handler.post {
                if (trackKey != key) return@post
                artUrl = art.first
                AppState.track.value = AppState.track.value?.copy(artwork = bmp)
                shown = null  // resend with the album art
            }
        }
        io.execute {
            val l = Lyrics.fetch(np.title, np.artist, np.album, np.duration)
            handler.post {
                if (trackKey != key) return@post
                lyrics = l
                AppState.track.value = AppState.track.value?.copy(lyrics = l, loading = false)
            }
        }
    }

    /** Same layout as build_activity() on desktop. */
    private fun sendActivity(np: NowPlaying, top: Int, second: String) {
        val songLine = "${np.title} • ${np.artist}"
        val details: String
        val state: String
        if (lyrics.isNotEmpty()) {
            details = Lyrics.lyricText(lyrics, top)
            val next = Lyrics.lyricText(lyrics, top + 1)
            state = if (second == "next" && next.isNotEmpty()) "→ $next" else songLine
        } else {
            details = np.title
            state = np.artist
        }
        // Discord prints large text as a third line. Never repeat the title.
        val album = np.album.trim()
        val largeText = when {
            state != songLine && details != np.title -> Lyrics.clip(songLine)
            album.isNotEmpty() && !album.equals(np.title, ignoreCase = true) -> Lyrics.clip(album)
            else -> null
        }
        var startMs = 0L
        var endMs = 0L
        if (np.duration > 0) {
            startMs = System.currentTimeMillis() - (np.position * 1000).toLong()
            endMs = startMs + (np.duration * 1000).toLong()
        }
        Bridge.setActivity(
            type = Bridge.LISTENING,
            display = Bridge.SHOW_DETAILS,
            details = Lyrics.clip(details),
            state = Lyrics.clip(state),
            largeImage = artUrl ?: "spotify",
            largeText = largeText.orEmpty(),
            smallImage = "djo022",
            smallText = "by ${BuildInfo.AUTHOR}",
            startMs = startMs,
            endMs = endMs,
        )
        AppState.presence.value = Presence(Lyrics.clip(details), Lyrics.clip(state), largeText, artUrl != null)
    }

    private fun clearPresence(force: Boolean = false) {
        if (appId == 0L || cleared) return
        if (!force && !limiter.canSend()) return
        Bridge.clear()
        limiter.record()
        cleared = true
        shown = null
        AppState.presence.value = null
    }

    // ------------------------------------------------------------------ notification

    private fun updateNotification(np: NowPlaying?, line: Int) {
        val key: Any? = np?.let { Triple(it.title, it.artist, it.playing) }
        if (key == notifiedKey && line == notifiedLine) return
        notifiedKey = key
        notifiedLine = line
        val (title, text) = when {
            np == null -> "Spotify Lyrics" to when (AppState.spotify.value) {
                "no_access" -> "Open the app to finish setup"
                "rejected" -> "This Spotify app isn't the official one"
                else -> "Waiting for Spotify"
            }
            !np.playing -> "Paused" to "${np.title} • ${np.artist}"
            lyrics.isEmpty() -> np.title to np.artist
            else -> Lyrics.lyricText(lyrics, line) to "${np.title} • ${np.artist}"
        }
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, notification(title, text))
    }

    private fun notification(title: String, text: String): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CHANNEL) == null) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "Current lyric", NotificationManager.IMPORTANCE_LOW).apply {
                    setShowBadge(false)
                }
            )
        }
        val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), flags)
        val toggle = PendingIntent.getService(this, 1, Intent(this, LyricsService::class.java).setAction(ACTION_TOGGLE), flags)
        val quit = PendingIntent.getService(this, 2, Intent(this, LyricsService::class.java).setAction(ACTION_QUIT), flags)
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CHANNEL)
                else @Suppress("DEPRECATION") Notification.Builder(this)
        val on = Settings.current.presenceEnabled
        return b.setSmallIcon(R.drawable.ic_stat_lyrics)
            .setContentTitle(title)
            .setContentText(text)
            .setContentIntent(open)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setShowWhen(false)
            .addAction(Notification.Action.Builder(null, if (on) "Hide from Discord" else "Show on Discord", toggle).build())
            .addAction(Notification.Action.Builder(null, "Quit", quit).build())
            .build()
    }

    private fun startInForeground(n: Notification) {
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(NOTIFICATION_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
        } else {
            startForeground(NOTIFICATION_ID, n)
        }
    }

    companion object {
        private const val TAG = "LyricsService"
        private const val CHANNEL = "lyric"
        private const val NOTIFICATION_ID = 1
        private const val ACTION_TOGGLE = "toggle"
        private const val ACTION_QUIT = "quit"

        /** Starts the service. From the background Android may refuse; that's fine, the app starts it when opened. */
        fun start(context: Context, fromBackground: Boolean = false) {
            val i = Intent(context, LyricsService::class.java)
            try {
                if (Build.VERSION.SDK_INT >= 26) context.startForegroundService(i) else context.startService(i)
            } catch (e: Exception) {
                if (!fromBackground) throw e
                Log.w(TAG, "Android didn't allow starting from the background: $e")
            }
        }

        fun stop(context: Context) {
            context.startService(Intent(context, LyricsService::class.java).setAction(ACTION_QUIT))
        }
    }
}
