package com.djo022.spotifylyrics

import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.Build
import android.os.SystemClock
import android.provider.Settings as SystemSettings
import android.service.notification.NotificationListenerService
import java.security.MessageDigest

object BuildInfo {
    const val VERSION = "0.1.0"
    const val AUTHOR = "djo022"
}

/** What Spotify is playing right now. Times in seconds. */
data class NowPlaying(
    val title: String,
    val artist: String,
    val album: String,
    val duration: Double,
    val position: Double,
    val playing: Boolean,
)

/**
 * Reads the Spotify app's media session. Android only shares other apps' media sessions with
 * an app the user has given notification access, which is what [SpotifyListener] is for.
 */
object Spotify {
    const val PACKAGE = "com.spotify.music"

    // SHA-256 of the certificate Spotify AB signs its Android app with (CN=Spotify, O=Spotify, Stockholm).
    private const val SPOTIFY_CERT_SHA256 = "6505b181933344f93893d586e399b94616183f04349cb572a9e81a3335e28ffd"

    private var genuineCache: Pair<Long, Boolean>? = null  // (version code, result)

    fun hasAccess(context: Context): Boolean {
        val flat = SystemSettings.Secure.getString(context.contentResolver, "enabled_notification_listeners") ?: return false
        val me = ComponentName(context, SpotifyListener::class.java)
        return flat.split(':').any { ComponentName.unflattenFromString(it) == me }
    }

    fun isInstalled(context: Context): Boolean = runCatching {
        context.packageManager.getPackageInfo(PACKAGE, 0); true
    }.getOrDefault(false)

    /** True when the installed Spotify app is signed by Spotify AB. */
    @Suppress("DEPRECATION")
    fun isGenuine(context: Context): Boolean {
        val pm = context.packageManager
        return runCatching {
            val info = if (Build.VERSION.SDK_INT >= 28) {
                pm.getPackageInfo(PACKAGE, PackageManager.GET_SIGNING_CERTIFICATES)
            } else {
                pm.getPackageInfo(PACKAGE, PackageManager.GET_SIGNATURES)
            }
            val version = if (Build.VERSION.SDK_INT >= 28) info.longVersionCode else info.versionCode.toLong()
            genuineCache?.let { if (it.first == version) return it.second }
            val sigs = if (Build.VERSION.SDK_INT >= 28) {
                val s = info.signingInfo ?: return false
                if (s.hasMultipleSigners()) s.apkContentsSigners else s.signingCertificateHistory
            } else {
                info.signatures
            }
            val ok = sigs?.any { sha256(it.toByteArray()) == SPOTIFY_CERT_SHA256 } == true
            genuineCache = version to ok
            ok
        }.getOrDefault(false)
    }

    private fun sha256(bytes: ByteArray) =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    /** Spotify's media controller, or null when Spotify has no active session. */
    fun controller(context: Context): MediaController? = runCatching {
        val msm = context.getSystemService(MediaSessionManager::class.java)
        msm.getActiveSessions(ComponentName(context, SpotifyListener::class.java))
            .firstOrNull { it.packageName == PACKAGE }
    }.getOrNull()

    /** Status: "no_access" | "none" | "rejected" | "ok"; track is null unless status is "ok" with a song loaded. */
    fun read(context: Context, verify: Boolean): Pair<String, NowPlaying?> {
        if (!hasAccess(context)) return "no_access" to null
        val c = controller(context) ?: return "none" to null
        if (verify && !isGenuine(context)) return "rejected" to null
        val meta = c.metadata ?: return "ok" to null
        val title = meta.getString(MediaMetadata.METADATA_KEY_TITLE).orEmpty()
        if (title.isBlank()) return "ok" to null
        val artist = meta.getString(MediaMetadata.METADATA_KEY_ARTIST)
            ?: meta.getString(MediaMetadata.METADATA_KEY_ALBUM_ARTIST).orEmpty()
        val album = meta.getString(MediaMetadata.METADATA_KEY_ALBUM).orEmpty()
        val duration = meta.getLong(MediaMetadata.METADATA_KEY_DURATION).coerceAtLeast(0) / 1000.0

        val state = c.playbackState
        val playing = state?.state == PlaybackState.STATE_PLAYING
        var pos = 0.0
        if (state != null && state.position != PlaybackState.PLAYBACK_POSITION_UNKNOWN) {
            pos = state.position / 1000.0
            if (playing) {
                val elapsed = SystemClock.elapsedRealtime() - state.lastPositionUpdateTime
                pos += elapsed / 1000.0 * (if (state.playbackSpeed > 0f) state.playbackSpeed else 1f)
            }
        }
        if (duration > 0) pos = pos.coerceIn(0.0, duration)
        return "ok" to NowPlaying(title, artist, album, duration, pos, playing)
    }
}

/**
 * Exists so the user can grant notification access, which is what lets us read Spotify's
 * media session. It never reads anyone's notifications. When Android connects it (on boot or
 * after an update), it makes sure the lyrics service is running.
 */
class SpotifyListener : NotificationListenerService() {
    override fun onListenerConnected() {
        super.onListenerConnected()
        Settings.init(this)
        if (Settings.current.clientId.isNotBlank()) LyricsService.start(this, fromBackground = true)
    }
}
