package com.djo022.spotifylyrics

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings as SystemSettings
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

// Same palette as the desktop app (lyricsrpc/ui.py)
private val BG = Color(0xFF0D0D11)
private val CARD = Color(0xFF17171E)
private val CARD_HI = Color(0xFF1E1E27)
private val LINE = Color(0xFF262631)
private val TEXT = Color(0xFFF3F3F6)
private val MUTED = Color(0xFF8C8C9B)
private val DIM = Color(0xFF5C5C6A)
private val ACCENT = Color(0xFFFF4F9A)
private val ACCENT_2 = Color(0xFF8B5CF6)
private val GOOD = Color(0xFF3DDC84)
private val WARN = Color(0xFFFFB020)
private val BAD = Color(0xFFFF5A5A)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Settings.init(this)
        Lyrics.cacheDir = cacheDir
        com.discord.socialsdk.DiscordSocialSdkInit.setEngineActivity(this)
        val bars = androidx.activity.SystemBarStyle.dark(android.graphics.Color.TRANSPARENT)
        enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = ACCENT, secondary = ACCENT_2, background = BG, surface = CARD,
                    onPrimary = Color.White, onBackground = TEXT, onSurface = TEXT,
                ),
            ) {
                Surface(color = BG, modifier = Modifier.fillMaxSize()) { App() }
            }
        }
    }
}

/** Things the app needs from the phone, re-checked whenever the app comes back to the front. */
private data class Checks(
    val listenerAccess: Boolean,
    val notifications: Boolean,
    val battery: Boolean,
    val spotifyInstalled: Boolean,
    val discordInstalled: Boolean,
)

@Composable
private fun App() {
    val context = LocalContext.current
    var checks by remember { mutableStateOf(readChecks(context)) }
    var showSettings by remember { mutableStateOf(false) }
    val settings by Settings.state.collectAsStateWithLifecycle()

    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) {
        checks = readChecks(context)
        if (settings.clientId.isNotBlank() && checks.listenerAccess) LyricsService.start(context)
    }
    val notifPermission = rememberNotificationPermission { checks = readChecks(context) }

    val ready = settings.clientId.isNotBlank() && checks.listenerAccess
    LaunchedEffect(ready) { if (ready) LyricsService.start(context) }

    Column(Modifier.fillMaxSize().safeDrawingPadding()) {
        if (showSettings) {
            BackHandler { showSettings = false }
            SettingsScreen(settings, checks, onBack = { showSettings = false }, askNotifications = notifPermission)
        } else if (!ready || !checks.notifications) {
            SetupScreen(settings, checks, askNotifications = notifPermission, onDone = { checks = readChecks(context) })
        } else {
            HomeScreen(settings, checks, onSettings = { showSettings = true })
        }
    }
}

private fun readChecks(context: android.content.Context): Checks {
    val pm = context.getSystemService(PowerManager::class.java)
    return Checks(
        listenerAccess = Spotify.hasAccess(context),
        notifications = Build.VERSION.SDK_INT < 33 ||
            context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED,
        battery = pm.isIgnoringBatteryOptimizations(context.packageName),
        spotifyInstalled = Spotify.isInstalled(context),
        discordInstalled = runCatching { context.packageManager.getPackageInfo("com.discord", 0); true }.getOrDefault(false),
    )
}

@Composable
private fun rememberNotificationPermission(onResult: () -> Unit): () -> Unit {
    val launcher = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.RequestPermission(),
    ) { onResult() }
    return {
        if (Build.VERSION.SDK_INT >= 33) launcher.launch(Manifest.permission.POST_NOTIFICATIONS)
    }
}

private fun openListenerSettings(context: android.content.Context) {
    context.startActivity(Intent(SystemSettings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
}

@SuppressLint("BatteryLife")
private fun askBattery(context: android.content.Context) {
    val i = Intent(SystemSettings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:${context.packageName}"))
    runCatching { context.startActivity(i) }.onFailure {
        context.startActivity(Intent(SystemSettings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
    }
}

// ---------------------------------------------------------------------------------- pieces

@Composable
private fun Header(onSettings: (() -> Unit)? = null, onBack: (() -> Unit)? = null, title: String = "Spotify Lyrics") {
    Row(Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) {
            IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back", tint = TEXT) }
            Spacer(Modifier.width(4.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(title, color = TEXT, fontSize = 22.sp, fontWeight = FontWeight.Bold)
            if (onBack == null) Text("by ${BuildInfo.AUTHOR}", color = ACCENT, fontSize = 13.sp)
        }
        if (onSettings != null) {
            IconButton(onClick = onSettings) { Icon(Icons.Filled.Settings, "Settings", tint = MUTED) }
        }
    }
}

@Composable
private fun Card(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(CARD)
            .border(1.dp, LINE, RoundedCornerShape(16.dp)).padding(16.dp),
        content = content,
    )
}

@Composable
private fun PrimaryButton(text: String, onClick: () -> Unit, enabled: Boolean = true, modifier: Modifier = Modifier) {
    val brush = if (enabled) Brush.linearGradient(listOf(ACCENT, ACCENT_2)) else Brush.linearGradient(listOf(LINE, LINE))
    Box(
        modifier.clip(RoundedCornerShape(12.dp)).background(brush)
            .clickable(enabled = enabled, onClick = onClick).padding(horizontal = 18.dp, vertical = 11.dp),
        contentAlignment = Alignment.Center,
    ) { Text(text, color = if (enabled) Color.White else MUTED, fontWeight = FontWeight.SemiBold) }
}

@Composable
private fun Dot(color: Color) = Box(Modifier.size(9.dp).clip(CircleShape).background(color))

@Composable
private fun StatusPill(label: String, value: String, color: Color, modifier: Modifier = Modifier) {
    Row(
        modifier.clip(RoundedCornerShape(12.dp)).background(CARD).border(1.dp, LINE, RoundedCornerShape(12.dp))
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Dot(color)
        Spacer(Modifier.width(8.dp))
        Column {
            Text(label, color = DIM, fontSize = 11.sp)
            Text(value, color = TEXT, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

// ---------------------------------------------------------------------------------- setup

@Composable
private fun SetupScreen(settings: SettingsData, checks: Checks, askNotifications: () -> Unit, onDone: () -> Unit) {
    val context = LocalContext.current
    Header()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp)) {
        Text(
            "Shows the line you're hearing in Spotify as your Discord status. Three quick steps.",
            color = MUTED, fontSize = 15.sp,
        )
        Spacer(Modifier.height(16.dp))

        Step(1, "Your Discord app", done = settings.clientId.isNotBlank()) {
            AppIdEditor(settings)
        }
        Step(2, "Let the app see Spotify", done = checks.listenerAccess) {
            Text(
                "Android only shares what's playing with apps that have notification access. " +
                    "Turn it on for Spotify Lyrics on the next screen. The app never reads your notifications.",
                color = MUTED, fontSize = 14.sp,
            )
            Spacer(Modifier.height(12.dp))
            PrimaryButton("Open notification access", { openListenerSettings(context) })
        }
        Step(3, "Show the lyric in your notifications", done = checks.notifications) {
            Text("Keeps the app running in the background and shows the current line.", color = MUTED, fontSize = 14.sp)
            Spacer(Modifier.height(12.dp))
            PrimaryButton("Allow notifications", askNotifications)
        }
        if (!checks.battery) {
            Card {
                Text("Recommended: keep it running", color = TEXT, fontWeight = FontWeight.SemiBold)
                Spacer(Modifier.height(6.dp))
                Text(
                    "Some phones stop background apps to save battery, which freezes your status. " +
                        "Let Spotify Lyrics run without battery limits.",
                    color = MUTED, fontSize = 14.sp,
                )
                Spacer(Modifier.height(12.dp))
                PrimaryButton("Allow background use", { askBattery(context) })
            }
            Spacer(Modifier.height(12.dp))
        }
        MissingApps(checks)
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun Step(n: Int, title: String, done: Boolean, content: @Composable ColumnScope.() -> Unit) {
    Card {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(26.dp).clip(CircleShape).background(if (done) GOOD else CARD_HI),
                contentAlignment = Alignment.Center,
            ) { Text(if (done) "✓" else "$n", color = if (done) BG else TEXT, fontSize = 13.sp, fontWeight = FontWeight.Bold) }
            Spacer(Modifier.width(10.dp))
            Text(title, color = TEXT, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
        }
        if (!done) {
            Spacer(Modifier.height(12.dp))
            content()
        }
    }
    Spacer(Modifier.height(12.dp))
}

@Composable
private fun MissingApps(checks: Checks) {
    if (checks.spotifyInstalled && checks.discordInstalled) return
    Card {
        Text("Missing apps", color = WARN, fontWeight = FontWeight.SemiBold)
        Spacer(Modifier.height(6.dp))
        if (!checks.spotifyInstalled) Text("• Install Spotify from the Play Store.", color = MUTED, fontSize = 14.sp)
        if (!checks.discordInstalled) Text("• Install Discord and sign in. The app talks to it to set your status.", color = MUTED, fontSize = 14.sp)
    }
    Spacer(Modifier.height(12.dp))
}

@Composable
private fun AppIdEditor(settings: SettingsData) {
    val scope = rememberCoroutineScope()
    var text by remember { mutableStateOf(settings.clientId) }
    var checking by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    Text(
        "Make an app at discord.com/developers/applications (New Application), then paste its Application ID. " +
            "Discord shows the app's name after \"Listening to\".",
        color = MUTED, fontSize = 14.sp,
    )
    Spacer(Modifier.height(12.dp))
    OutlinedTextField(
        value = text,
        onValueChange = { v -> text = v.filter(Char::isDigit); error = null },
        label = { Text("Application ID") },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
        modifier = Modifier.fillMaxWidth(),
        isError = error != null,
        supportingText = error?.let { { Text(it) } },
    )
    Spacer(Modifier.height(8.dp))
    PrimaryButton(if (checking) "Checking…" else "Save", enabled = text.length >= 15 && !checking, onClick = {
        checking = true
        scope.launch {
            val result = withContext(Dispatchers.IO) { runCatching { Lyrics.fetchAppName(text) } }
            checking = false
            result.onSuccess { name ->
                if (name == null) error = "Discord doesn't know this ID. Copy it from General Information."
                else Settings.update { it.copy(clientId = text, appName = name) }
            }.onFailure {
                // Offline: save anyway, the name shows up later
                Settings.update { it.copy(clientId = text) }
            }
        }
    })
}

// ---------------------------------------------------------------------------------- home

@Composable
private fun HomeScreen(settings: SettingsData, checks: Checks, onSettings: () -> Unit) {
    val spotify by AppState.spotify.collectAsStateWithLifecycle()
    val discord by AppState.discord.collectAsStateWithLifecycle()
    val track by AppState.track.collectAsStateWithLifecycle()
    val position by AppState.position.collectAsStateWithLifecycle()
    val playing by AppState.playing.collectAsStateWithLifecycle()
    val presence by AppState.presence.collectAsStateWithLifecycle()

    Header(onSettings = onSettings)
    Column(Modifier.fillMaxSize().padding(horizontal = 20.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            val (sText, sColor) = when (spotify) {
                "playing" -> "Playing" to GOOD
                "paused" -> "Paused" to WARN
                "rejected" -> "Not official" to BAD
                "no_access" -> "No access" to BAD
                else -> "Not playing" to DIM
            }
            StatusPill("Spotify", sText, sColor, Modifier.weight(1f))
            val (dText, dColor) = when {
                !settings.presenceEnabled -> "Hidden" to DIM
                discord == "connected" -> "Connected" to GOOD
                discord == "offline" -> "Can't reach" to BAD
                discord == "connecting" -> "Waiting" to WARN
                else -> "Off" to DIM
            }
            StatusPill("Discord", dText, dColor, Modifier.weight(1f))
        }
        Spacer(Modifier.height(10.dp))
        Row(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(CARD)
                .border(1.dp, LINE, RoundedCornerShape(12.dp)).padding(horizontal = 14.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Show lyrics on Discord", color = TEXT, modifier = Modifier.weight(1f))
            Switch(
                checked = settings.presenceEnabled,
                onCheckedChange = { v -> Settings.update { it.copy(presenceEnabled = v) } },
                colors = SwitchDefaults.colors(checkedTrackColor = ACCENT),
            )
        }
        if (discord == "offline" && settings.presenceEnabled) {
            Spacer(Modifier.height(8.dp))
            Text(
                if (checks.discordInstalled) "Open Discord once and make sure you're signed in."
                else "Install Discord and sign in.",
                color = WARN, fontSize = 13.sp,
            )
        }
        if (!checks.battery) {
            Spacer(Modifier.height(8.dp))
            val context = LocalContext.current
            Text(
                "Tap here to let the app run without battery limits, so your status doesn't freeze.",
                color = WARN, fontSize = 13.sp, modifier = Modifier.clickable { askBattery(context) },
            )
        }
        Spacer(Modifier.height(14.dp))

        val t = track
        if (t == null) {
            Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                Text(
                    when (spotify) {
                        "rejected" -> "This Spotify app isn't signed by Spotify AB.\nTurn off the check in Settings if you trust it."
                        "no_access" -> "Notification access is off."
                        else -> "Play something in Spotify ♪"
                    },
                    color = MUTED, textAlign = TextAlign.Center,
                )
            }
        } else {
            NowPlayingRow(t, position, playing)
            Spacer(Modifier.height(10.dp))
            LyricsView(t, position, Modifier.weight(1f))
            Spacer(Modifier.height(10.dp))
            PreviewCard(settings, presence, t)
            Spacer(Modifier.height(12.dp))
        }
    }
}

@Composable
private fun Artwork(t: Track, size: Int) {
    val bmp = t.artwork
    if (bmp != null) {
        Image(
            bmp.asImageBitmap(), null, contentScale = ContentScale.Crop,
            modifier = Modifier.size(size.dp).clip(RoundedCornerShape(10.dp)),
        )
    } else {
        Box(
            Modifier.size(size.dp).clip(RoundedCornerShape(10.dp)).background(CARD_HI),
            contentAlignment = Alignment.Center,
        ) { Text("♪", color = DIM, fontSize = (size / 2.5).sp) }
    }
}

@Composable
private fun NowPlayingRow(t: Track, position: Double, playing: Boolean) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Artwork(t, 56)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(t.title, color = TEXT, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(t.artist, color = MUTED, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.height(6.dp))
            LinearProgressIndicator(
                progress = { if (t.duration > 0) (position / t.duration).toFloat().coerceIn(0f, 1f) else 0f },
                modifier = Modifier.fillMaxWidth().height(3.dp).clip(RoundedCornerShape(2.dp)),
                color = if (playing) ACCENT else DIM,
                trackColor = LINE,
                drawStopIndicator = {},
            )
        }
        Spacer(Modifier.width(10.dp))
        Text(fmt(position), color = DIM, fontSize = 12.sp)
    }
}

private fun fmt(s: Double): String {
    val total = s.toInt().coerceAtLeast(0)
    return "%d:%02d".format(total / 60, total % 60)
}

@Composable
private fun LyricsView(t: Track, time: Double, modifier: Modifier) {
    Box(
        modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(CARD)
            .border(1.dp, LINE, RoundedCornerShape(16.dp)),
        contentAlignment = Alignment.Center,
    ) {
        when {
            t.loading -> Text("Looking for lyrics…", color = MUTED)
            t.lyrics.isEmpty() -> Text("No synced lyrics for this song.\nYour status shows the song name.", color = MUTED, textAlign = TextAlign.Center)
            else -> {
                val current = Lyrics.lineAt(t.lyrics, time)
                val state = rememberLazyListState()
                LaunchedEffect(current, t.title) {
                    state.animateScrollToItem((current - 2).coerceAtLeast(0))
                }
                LazyColumn(state = state, modifier = Modifier.fillMaxSize(), contentPadding = PaddingValues(vertical = 16.dp)) {
                    itemsIndexed(t.lyrics) { i, line ->
                        val active = i == current
                        Text(
                            line.text.ifBlank { "♪" },
                            color = when {
                                active -> TEXT
                                i < current -> DIM
                                else -> MUTED
                            },
                            fontSize = if (active) 21.sp else 17.sp,
                            fontWeight = if (active) FontWeight.Bold else FontWeight.Normal,
                            modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 6.dp),
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun PreviewCard(settings: SettingsData, presence: Presence?, t: Track) {
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Color(0xFF232428)).padding(12.dp),
    ) {
        Text(
            "WHAT FRIENDS SEE",
            color = DIM, fontSize = 11.sp, fontWeight = FontWeight.Bold,
        )
        Spacer(Modifier.height(6.dp))
        if (presence == null) {
            Text(
                if (settings.presenceEnabled) "Nothing yet" else "Hidden from Discord",
                color = MUTED, fontSize = 14.sp,
            )
            return@Column
        }
        Text(
            "Listening to ${settings.appName.ifBlank { "your app" }}",
            color = TEXT, fontSize = 13.sp, fontWeight = FontWeight.SemiBold,
        )
        Spacer(Modifier.height(8.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box {
                Artwork(t, 60)
                Box(
                    Modifier.align(Alignment.BottomEnd).offset(4.dp, 4.dp).size(20.dp).clip(CircleShape)
                        .background(Brush.linearGradient(listOf(ACCENT, ACCENT_2))),
                )
            }
            Spacer(Modifier.width(12.dp))
            Column {
                Text(presence.details, color = TEXT, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(presence.state, color = MUTED, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                presence.largeText?.let { Text(it, color = MUTED, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
            }
        }
    }
}

// ---------------------------------------------------------------------------------- settings

@Composable
private fun SettingsScreen(settings: SettingsData, checks: Checks, onBack: () -> Unit, askNotifications: () -> Unit) {
    val context = LocalContext.current
    var cacheCleared by remember { mutableStateOf(false) }
    Header(onBack = onBack, title = "Settings")
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp)) {
        Section("DISCORD")
        Card {
            Text("Application ID", color = TEXT, fontWeight = FontWeight.SemiBold)
            Text(
                if (settings.appName.isNotBlank()) "${settings.clientId} · ${settings.appName}" else settings.clientId,
                color = MUTED, fontSize = 13.sp,
            )
            Spacer(Modifier.height(12.dp))
            AppIdEditor(settings)
        }

        Section("LYRICS")
        Card {
            Text("Send lines early", color = TEXT, fontWeight = FontWeight.SemiBold)
            Text(
                "Friends see updates about a second late. Raise this if lines land late, lower it if they land early.",
                color = MUTED, fontSize = 13.sp,
            )
            Row(verticalAlignment = Alignment.CenterVertically) {
                Slider(
                    value = settings.offsetMs / 100f,
                    onValueChange = { v -> Settings.update { it.copy(offsetMs = Math.round(v) * 100) } },
                    valueRange = -10f..30f,
                    modifier = Modifier.weight(1f),
                    colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = ACCENT),
                )
                Spacer(Modifier.width(10.dp))
                Text("%.1f s".format(settings.offsetMs / 1000f), color = MUTED, modifier = Modifier.width(52.dp))
            }
            Spacer(Modifier.height(8.dp))
            Text("Second line", color = TEXT, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Choice("Next lyric", settings.secondLine == "next") { Settings.update { it.copy(secondLine = "next") } }
                Choice("Song name", settings.secondLine == "song") { Settings.update { it.copy(secondLine = "song") } }
            }
        }

        Section("APP")
        Card {
            ToggleRow("Start when the phone starts", settings.startOnBoot) { v -> Settings.update { it.copy(startOnBoot = v) } }
            ToggleRow(
                "Official Spotify only",
                settings.verifySpotify,
                sub = "Checks that Spotify is signed by Spotify AB",
            ) { v -> Settings.update { it.copy(verifySpotify = v) } }
        }
        Spacer(Modifier.height(12.dp))
        Card {
            LinkRow("Notification access", if (checks.listenerAccess) "On" else "Off") { openListenerSettings(context) }
            LinkRow("Notifications", if (checks.notifications) "On" else "Off") { askNotifications() }
            LinkRow("Battery limits", if (checks.battery) "None" else "Limited") { askBattery(context) }
            LinkRow("Saved lyrics", if (cacheCleared) "Cleared" else "Clear") {
                Lyrics.clearCache(); cacheCleared = true
            }
        }
        Spacer(Modifier.height(12.dp))
        Card {
            LinkRow("Quit", "Stops the app and clears your status") {
                LyricsService.stop(context)
                (context as? android.app.Activity)?.finishAndRemoveTask()
            }
        }
        Spacer(Modifier.height(16.dp))
        Text(
            "Spotify Lyrics ${BuildInfo.VERSION} by ${BuildInfo.AUTHOR}. Lyrics from LRCLIB, album art from iTunes. " +
                "Not affiliated with Spotify or Discord.",
            color = DIM, fontSize = 12.sp,
        )
        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun Section(text: String) {
    Spacer(Modifier.height(18.dp))
    Text(text, color = DIM, fontSize = 12.sp, fontWeight = FontWeight.Bold, modifier = Modifier.padding(bottom = 8.dp))
}

@Composable
private fun Choice(text: String, selected: Boolean, onClick: () -> Unit) {
    Box(
        Modifier.clip(RoundedCornerShape(10.dp))
            .background(if (selected) ACCENT.copy(alpha = 0.18f) else CARD_HI)
            .border(1.dp, if (selected) ACCENT else LINE, RoundedCornerShape(10.dp))
            .clickable(onClick = onClick).padding(horizontal = 14.dp, vertical = 9.dp),
    ) { Text(text, color = if (selected) TEXT else MUTED, fontSize = 14.sp) }
}

@Composable
private fun ToggleRow(title: String, checked: Boolean, sub: String? = null, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(title, color = TEXT)
            sub?.let { Text(it, color = MUTED, fontSize = 13.sp) }
        }
        Switch(checked = checked, onCheckedChange = onChange, colors = SwitchDefaults.colors(checkedTrackColor = ACCENT))
    }
}

@Composable
private fun LinkRow(title: String, value: String, onClick: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().clickable(onClick = onClick).padding(vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(title, color = TEXT, modifier = Modifier.weight(1f))
        Text(value, color = MUTED, fontSize = 14.sp)
    }
}
