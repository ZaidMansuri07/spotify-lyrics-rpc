package com.djo022.spotifylyrics

/** Kotlin side of the C++ bridge (cpp/bridge.cpp). Call everything from the engine thread. */
object Bridge {
    init {
        System.loadLibrary("discord_partner_sdk")
        System.loadLibrary("lyricsbridge")
    }

    const val PLAYING = 0
    const val LISTENING = 2

    const val SHOW_NAME = 0
    const val SHOW_STATE = 1
    const val SHOW_DETAILS = 2

    @JvmStatic external fun init(appId: Long)
    @JvmStatic external fun setActivity(
        type: Int, display: Int, details: String, state: String,
        largeImage: String, largeText: String, smallImage: String, smallText: String,
        startMs: Long, endMs: Long,
    )
    @JvmStatic external fun clear()
    @JvmStatic external fun runCallbacks()

    /** Next event from the SDK: "OK", "FAIL <reason>" or "LOG <text>", or null when none. */
    @JvmStatic external fun pollEvent(): String?
}
