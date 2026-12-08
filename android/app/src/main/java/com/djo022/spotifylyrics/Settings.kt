package com.djo022.spotifylyrics

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/** Same settings as the desktop app (lyricsrpc/settings.py), kept in SharedPreferences. */
data class SettingsData(
    val clientId: String = "",
    val appName: String = "",           // Discord app's public name, shown in the preview
    val offsetMs: Int = 1200,           // send lines this early, -1000..3000
    val secondLine: String = "next",    // "next" = upcoming lyric, "song" = title • artist
    val verifySpotify: Boolean = true,  // only the real Spotify app (checked by signature)
    val presenceEnabled: Boolean = true,
    val startOnBoot: Boolean = true,
)

object Settings {
    private lateinit var prefs: SharedPreferences
    private val _state = MutableStateFlow(SettingsData())
    val state: StateFlow<SettingsData> = _state
    val current: SettingsData get() = _state.value

    fun init(context: Context) {
        if (::prefs.isInitialized) return
        prefs = context.applicationContext.getSharedPreferences("settings", Context.MODE_PRIVATE)
        val d = SettingsData()
        _state.value = SettingsData(
            clientId = prefs.getString("client_id", d.clientId)!!,
            appName = prefs.getString("app_name", d.appName)!!,
            offsetMs = prefs.getInt("offset_ms", d.offsetMs),
            secondLine = prefs.getString("second_line", d.secondLine)!!,
            verifySpotify = prefs.getBoolean("verify_spotify", d.verifySpotify),
            presenceEnabled = prefs.getBoolean("presence_enabled", d.presenceEnabled),
            startOnBoot = prefs.getBoolean("start_on_boot", d.startOnBoot),
        )
    }

    fun update(change: (SettingsData) -> SettingsData) {
        val s = change(_state.value)
        _state.value = s
        prefs.edit()
            .putString("client_id", s.clientId)
            .putString("app_name", s.appName)
            .putInt("offset_ms", s.offsetMs)
            .putString("second_line", s.secondLine)
            .putBoolean("verify_spotify", s.verifySpotify)
            .putBoolean("presence_enabled", s.presenceEnabled)
            .putBoolean("start_on_boot", s.startOnBoot)
            .apply()
    }
}
