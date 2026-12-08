package com.djo022.spotifylyrics

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.security.MessageDigest
import kotlin.math.abs
import kotlin.math.roundToLong

/** One synced lyric line: start time in seconds and its text. */
data class LyricLine(val start: Double, val text: String)

/** Port of the lyrics/artwork half of lyricsrpc/core.py. */
object Lyrics {
    private const val USER_AGENT = "spotify-lyrics-rpc-android/${BuildInfo.VERSION}"
    private val LRC_LINE = Regex("""\[(\d+):(\d+(?:\.\d+)?)](.*)""")

    lateinit var cacheDir: File

    fun parseLrc(text: String): List<LyricLine> =
        text.lineSequence().mapNotNull { raw ->
            LRC_LINE.matchEntire(raw.trim())?.let { m ->
                LyricLine(m.groupValues[1].toInt() * 60 + m.groupValues[2].toDouble(), m.groupValues[3].trim())
            }
        }.sortedBy { it.start }.toList()

    private fun httpGet(url: String): ByteArray {
        val c = URL(url).openConnection() as HttpURLConnection
        c.setRequestProperty("User-Agent", USER_AGENT)
        c.connectTimeout = 10_000
        c.readTimeout = 10_000
        try {
            if (c.responseCode !in 200..299) throw HttpError(c.responseCode)
            return c.inputStream.use { it.readBytes() }
        } finally {
            c.disconnect()
        }
    }

    class HttpError(val code: Int) : Exception("HTTP $code")

    private fun query(vararg pairs: Pair<String, String>) =
        pairs.joinToString("&") { (k, v) -> "$k=${URLEncoder.encode(v, "UTF-8")}" }

    private fun cacheFile(title: String, artist: String): File {
        val digest = MessageDigest.getInstance("SHA-1").digest("$artist\n$title".lowercase().toByteArray())
        val h = digest.joinToString("") { "%02x".format(it) }.take(20)
        return File(cacheDir, "lyrics/$h.json")
    }

    /** Synced lyrics for a track, from cache or LRCLIB. Empty list when none exist. */
    fun fetch(title: String, artist: String, album: String, duration: Double): List<LyricLine> {
        val file = cacheFile(title, artist)
        if (file.exists()) {
            runCatching {
                val arr = JSONArray(file.readText())
                return List(arr.length()) { i ->
                    val p = arr.getJSONArray(i)
                    LyricLine(p.getDouble(0), p.getString(1))
                }
            }
        }
        var lyrics = emptyList<LyricLine>()
        val q = mutableListOf("track_name" to title, "artist_name" to artist)
        if (album.isNotBlank()) q += "album_name" to album
        if (duration > 0) q += "duration" to duration.roundToLong().toString()
        runCatching {
            val data = JSONObject(String(httpGet("https://lrclib.net/api/get?" + query(*q.toTypedArray()))))
            val synced = data.optString("syncedLyrics", "")
            if (synced.isNotBlank() && synced != "null") lyrics = parseLrc(synced)
        }
        if (lyrics.isEmpty()) {
            try {
                val arr = JSONArray(String(httpGet("https://lrclib.net/api/search?" +
                    query("track_name" to title, "artist_name" to artist))))
                val results = (0 until arr.length()).map { arr.getJSONObject(it) }
                    .filter { it.optString("syncedLyrics", "").let { s -> s.isNotBlank() && s != "null" } }
                    .sortedBy { if (duration > 0) abs(it.optDouble("duration", 0.0) - duration) else 0.0 }
                if (results.isNotEmpty()) lyrics = parseLrc(results[0].getString("syncedLyrics"))
            } catch (e: Exception) {
                return emptyList() // don't cache network failures
            }
        }
        runCatching {
            file.parentFile?.mkdirs()
            val arr = JSONArray()
            lyrics.forEach { arr.put(JSONArray().put(it.start).put(it.text)) }
            file.writeText(arr.toString())
        }
        return lyrics
    }

    /** Album art from the iTunes Search API: (url, image bytes), or nulls. */
    fun fetchArtwork(title: String, artist: String): Pair<String?, ByteArray?> = runCatching {
        val data = JSONObject(String(httpGet("https://itunes.apple.com/search?" +
            query("term" to "$artist $title", "entity" to "song", "limit" to "1"))))
        val results = data.optJSONArray("results")
        if (results == null || results.length() == 0) return null to null
        val url = results.getJSONObject(0).getString("artworkUrl100").replace("100x100", "512x512")
        url to httpGet(url)
    }.getOrElse { null to null }

    /** A Discord application's public name; null if the ID doesn't exist. Throws when offline. */
    fun fetchAppName(clientId: String): String? = try {
        JSONObject(String(httpGet("https://discord.com/api/v10/applications/$clientId/rpc"))).optString("name")
    } catch (e: HttpError) {
        if (e.code == 400 || e.code == 404) null else throw e
    }

    fun clearCache() {
        File(cacheDir, "lyrics").deleteRecursively()
    }

    fun lineAt(lyrics: List<LyricLine>, t: Double): Int {
        var idx = -1
        for ((i, l) in lyrics.withIndex()) {
            if (l.start <= t) idx = i else break
        }
        return idx
    }

    /** Line to put on top. If the active line is about to end, jump to the next one. */
    fun pickLine(lyrics: List<LyricLine>, t: Double, almostOverS: Double): Int {
        var i = lineAt(lyrics, t)
        if (i + 1 < lyrics.size && lyrics[i + 1].start - t < almostOverS) i++
        return i
    }

    fun lyricText(lyrics: List<LyricLine>, i: Int): String = when {
        i < 0 -> "♪ intro ♪"
        i >= lyrics.size -> ""
        else -> lyrics[i].text.ifBlank { "♪" }
    }

    /** Discord requires 2-128 characters. */
    fun clip(text: String?, fallback: String = "♪"): String {
        var t = text?.trim().orEmpty().ifEmpty { fallback }
        if (t.length < 2) t += " "
        return t.take(128)
    }
}

/** Discord allows 5 presence updates per 20 s. Never exceed that window. */
class RateLimiter(private val max: Int = 5, private val windowMs: Long = 20_500, private val minGapMs: Long = 2_000) {
    private val sent = ArrayDeque<Long>()

    private fun prune(): Long {
        val now = android.os.SystemClock.elapsedRealtime()
        while (sent.isNotEmpty() && now - sent.first() >= windowMs) sent.removeFirst()
        return now
    }

    fun remaining(): Int { prune(); return max - sent.size }

    fun canSend(): Boolean {
        val now = prune()
        if (sent.size >= max) return false
        return sent.isEmpty() || now - sent.last() >= minGapMs
    }

    fun record() { sent.addLast(android.os.SystemClock.elapsedRealtime()) }
}
