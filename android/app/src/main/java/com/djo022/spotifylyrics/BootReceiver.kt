package com.djo022.spotifylyrics

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/** Starts the lyrics service when the phone boots or the app is updated, if the user wants that. */
class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        Settings.init(context)
        val s = Settings.current
        if (s.startOnBoot && s.clientId.isNotBlank()) LyricsService.start(context, fromBackground = true)
    }
}
