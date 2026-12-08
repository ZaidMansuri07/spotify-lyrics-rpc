"""Desktop UI (PySide6)."""

import ctypes
import os
import sys
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QObject, QPropertyAnimation, QRectF, QSize, Qt,
                            QTimer, Signal, Property)
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetrics, QIcon, QLinearGradient,
                           QPainter, QPainterPath, QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QSlider, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from . import APP_AUTHOR, APP_NAME, VERSION
from . import core
from .settings import DATA_DIR, set_autostart, valid_client_id

# ----------------------------------------------------------------------------
# Theme
# ----------------------------------------------------------------------------

BG = "#0d0d11"
SIDE = "#111117"
CARD = "#17171e"
CARD_HI = "#1e1e27"
LINE = "#262631"
TEXT = "#f3f3f6"
MUTED = "#8c8c9b"
DIM = "#5c5c6a"
ACCENT = "#ff4f9a"
ACCENT_2 = "#8b5cf6"
GOOD = "#3ddc84"
WARN = "#ffb020"
BAD = "#ff5a5a"

QSS = f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI'; color: {TEXT}; }}
QMainWindow, #root {{ background: {BG}; }}
QDialog {{ background: {BG}; }}
#sidebar {{ background: {SIDE}; border-right: 1px solid {LINE}; }}
#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }}
#banner {{ background: #221a12; border: 1px solid #4a3516; border-radius: 12px; }}
#bannerBad {{ background: #2a1416; border: 1px solid #5a2328; border-radius: 12px; }}
QLabel#h1 {{ font-size: 24px; font-weight: 700; }}
QLabel#h2 {{ font-size: 15px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#small {{ color: {MUTED}; font-size: 12px; }}
QLabel#section {{ color: {MUTED}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QPushButton {{ background: {CARD_HI}; border: 1px solid {LINE}; border-radius: 9px;
               padding: 8px 14px; font-weight: 600; }}
QPushButton:hover {{ background: #262632; }}
QPushButton:pressed {{ background: #2e2e3b; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {ACCENT}, stop:1 {ACCENT_2});
                       border: none; color: white; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #ff66a8, stop:1 #9b70ff); }}
QPushButton#primary:disabled {{ background: #3a3a46; color: {MUTED}; }}
QPushButton#nav {{ background: transparent; border: none; border-radius: 10px; text-align: left;
                   padding: 10px 14px; font-size: 14px; color: {MUTED}; }}
QPushButton#nav:hover {{ background: {CARD}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: {CARD_HI}; color: {TEXT}; }}
QPushButton#link {{ background: transparent; border: none; color: {ACCENT}; padding: 0; text-align: left; }}
QLineEdit {{ background: {BG}; border: 1px solid {LINE}; border-radius: 9px; padding: 9px 12px;
             font-size: 14px; selection-background-color: {ACCENT}; }}
QLineEdit:focus {{ border: 1px solid {ACCENT}; }}
QComboBox {{ background: {CARD_HI}; border: 1px solid {LINE}; border-radius: 9px; padding: 7px 12px; min-width: 150px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {CARD_HI}; border: 1px solid {LINE}; selection-background-color: {ACCENT}; outline: none; }}
QSlider::groove:horizontal {{ height: 4px; background: #33333f; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: #33333f; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QMenu {{ background: {CARD_HI}; border: 1px solid {LINE}; padding: 6px; border-radius: 8px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 6px; }}
QMenu::item:selected {{ background: {ACCENT}; }}
QToolTip {{ background: {CARD_HI}; color: {TEXT}; border: 1px solid {LINE}; padding: 6px; }}
"""


def resource(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return str(base / "assets" / name)


def dark_title_bar(widget):
    try:
        hwnd = int(widget.winId())
        val = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def label(text, obj=None, wrap=False):
    w = QLabel(text)
    if obj:
        w.setObjectName(obj)
    w.setWordWrap(wrap)
    return w


def fmt_time(s):
    s = max(0, int(s))
    return f"{s // 60}:{s % 60:02d}"


def rounded_pixmap(data, size, radius):
    src = QPixmap()
    if not data or not src.loadFromData(data):
        return None
    src = src.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, src)
    p.end()
    return out


def with_stamp(pix, size):
    """Draw the djo022 badge in the bottom-right corner, like Discord does."""
    out = QPixmap(size + 8, size + 8)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if pix:
        p.drawPixmap(0, 0, pix)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(CARD_HI))
        p.drawRoundedRect(0, 0, size, size, 8, 8)
    b = round(size * 0.38)
    x = y = size + 8 - b - 2
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(CARD))
    p.drawEllipse(x - 3, y - 3, b + 6, b + 6)
    p.drawPixmap(x, y, b, b, QPixmap(resource("stamp.png")))
    p.end()
    return out


# ----------------------------------------------------------------------------
# Small widgets
# ----------------------------------------------------------------------------

class Switch(QAbstractButton):
    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(44, 24)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._animate)

    def _animate(self, on):
        self._anim.stop()
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def get_knob(self):
        return self._pos

    def set_knob(self, v):
        self._pos = v
        self.update()

    knob = Property(float, get_knob, set_knob)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        off, on = QColor("#3a3a46"), QColor(ACCENT)
        c = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
        )
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(0, 0, 44, 24), 12, 12)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(3 + self._pos * 20, 3, 18, 18))


class StatusPill(QWidget):
    def __init__(self, name):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.dot = QLabel()
        self.dot.setFixedSize(9, 9)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(label(name, "small"))
        self.text = label("…")
        self.text.setStyleSheet("font-size: 13px; font-weight: 600;")
        col.addWidget(self.text)
        lay.addWidget(self.dot, 0, Qt.AlignVCenter)
        lay.addLayout(col, 1)
        self.set("Starting", DIM)

    def set(self, text, color):
        self.text.setText(text)
        self.dot.setStyleSheet(f"background: {color}; border-radius: 4px;")


class ProgressBar(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(6)
        self.frac = 0.0

    def set(self, frac):
        self.frac = max(0.0, min(1.0, frac))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2c2c37"))
        p.drawRoundedRect(QRectF(0, 1, self.width(), 4), 2, 2)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, QColor(ACCENT))
        g.setColorAt(1, QColor(ACCENT_2))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 1, self.width() * self.frac, 4), 2, 2)


class Card(QFrame):
    def __init__(self, obj="card"):
        super().__init__()
        self.setObjectName(obj)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(20, 18, 20, 18)
        self.lay.setSpacing(12)


# ----------------------------------------------------------------------------
# Lyrics view
# ----------------------------------------------------------------------------

class LyricsView(QWidget):
    """Scrolling lyrics with the current line centred and highlighted."""

    PAD = 28
    GAP = 14

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(240)
        self.font = QFont("Segoe UI Variable Display", 19)
        self.font.setWeight(QFont.Bold)
        self.lines = []
        self.layout_cache = None
        self.idx = -1
        self.scroll = 0.0
        self.target = 0.0
        self.message = "Play a song in Spotify"
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)

    def set_message(self, text):
        self.lines, self.message, self.idx = [], text, -1
        self.layout_cache = None
        self.update()

    def set_lyrics(self, lines):
        self.lines = [t or "♪" for _, t in lines]
        self.times = [s for s, _ in lines]
        self.message = None if lines else "No synced lyrics for this song"
        self.idx = -1
        self.layout_cache = None
        self._relayout()
        self.scroll = self.target = self._target_for(-1)
        self.update()

    def set_position(self, t):
        if not self.lines:
            return
        i = core.line_at(list(zip(self.times, self.lines)), t)
        if i != self.idx:
            self.idx = i
            self.target = self._target_for(i)
            if not self.timer.isActive():
                self.timer.start()
            self.update()

    def _relayout(self):
        fm = QFontMetrics(self.font)
        w = max(100, self.width() - 2 * self.PAD)
        tops, heights, y = [], [], 0
        for text in self.lines:
            h = fm.boundingRect(0, 0, w, 10000, Qt.TextWordWrap, text).height()
            tops.append(y)
            heights.append(h)
            y += h + self.GAP
        self.layout_cache = (w, tops, heights)

    def _target_for(self, i):
        if not self.layout_cache:
            return 0.0
        _, tops, heights = self.layout_cache
        if i < 0:
            return -40.0
        return tops[i] + heights[i] / 2

    def resizeEvent(self, e):
        if self.lines:
            self._relayout()
            self.scroll = self.target = self._target_for(self.idx)
        super().resizeEvent(e)

    def _tick(self):
        d = self.target - self.scroll
        if abs(d) < 0.5:
            self.scroll = self.target
            self.timer.stop()
        else:
            self.scroll += d * 0.16
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        if not self.lines:
            p.setPen(QColor(MUTED))
            f = QFont(self.font)
            f.setPointSize(13)
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter, self.message or "")
            return
        if not self.layout_cache:
            self._relayout()
        w, tops, heights = self.layout_cache
        p.setFont(self.font)
        y0 = self.height() / 2 - self.scroll
        for i, text in enumerate(self.lines):
            y = y0 + tops[i]
            if y + heights[i] < 0 or y > self.height():
                continue
            dist = abs(i - self.idx)
            if i == self.idx:
                color = QColor(TEXT)
            elif i < self.idx:
                color = QColor(MUTED)
                color.setAlpha(110)
            else:
                color = QColor(MUTED)
                color.setAlpha(max(70, 220 - dist * 35))
            p.setPen(color)
            p.drawText(QRectF(self.PAD, y, w, heights[i]), Qt.TextWordWrap | Qt.AlignLeft, text)
        # fade top and bottom into the card colour
        for top in (True, False):
            g = QLinearGradient(0, 0 if top else self.height(), 0, 70 if top else self.height() - 70)
            c = QColor(CARD)
            g.setColorAt(0, c)
            c.setAlpha(0)
            g.setColorAt(1, c)
            p.fillRect(0, 0 if top else self.height() - 70, self.width(), 70, g)


# ----------------------------------------------------------------------------
# Discord preview card
# ----------------------------------------------------------------------------

class PresencePreview(Card):
    def __init__(self):
        super().__init__()
        self.lay.addWidget(label("WHAT YOUR FRIENDS SEE", "section"))
        self.header = label("Listening to …", "small")
        self.header.setStyleSheet(f"color: {TEXT}; font-size: 12px; font-weight: 700;")
        self.lay.addWidget(self.header)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.art = QLabel()
        self.art.setFixedSize(72, 72)
        self.art.setToolTip(f"by {APP_AUTHOR}")
        row.addWidget(self.art, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.details = label("", wrap=True)
        self.details.setStyleSheet("font-weight: 700; font-size: 13px;")
        self.state = label("", "small", wrap=True)
        self.third = label("", "small", wrap=True)
        for w in (self.details, self.state, self.third):
            col.addWidget(w)
        col.addStretch(1)
        row.addLayout(col, 1)
        self.lay.addLayout(row)
        self.set_art(None)
        self.set_activity(None)

    def set_app_name(self, name):
        self.header.setText(f"Listening to {name}" if name else "Listening to …")

    def set_art(self, pix):
        self.art.setPixmap(with_stamp(pix, 64))

    def set_activity(self, a):
        if not a:
            self.details.setText("Nothing on your profile right now")
            self.state.setText("")
            self.third.setText("")
            return
        self.details.setText(a.get("details", ""))
        self.state.setText(a.get("state", ""))
        self.third.setText(a.get("assets", {}).get("large_text", ""))


# ----------------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------------

class NowPlayingPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.duration = 0.0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 26)
        lay.setSpacing(16)

        # Banners
        self.bad_id = Card("bannerBad")
        self.bad_id.lay.setContentsMargins(16, 12, 16, 12)
        r = QHBoxLayout()
        r.addWidget(label("Discord rejected your Application ID. Check it and paste it again.", wrap=True), 1)
        b = QPushButton("Change ID")
        b.clicked.connect(win.change_client_id)
        r.addWidget(b)
        self.bad_id.lay.addLayout(r)
        self.bad_id.hide()
        lay.addWidget(self.bad_id)

        self.tip = Card("banner")
        self.tip.lay.setContentsMargins(16, 12, 16, 12)
        r = QHBoxLayout()
        r.addWidget(label(
            "Discord lists Spotify's own status above this one. To put your lyrics first, open "
            "Discord Settings → Connections → Spotify and turn off \"Display Spotify as your status\".",
            wrap=True), 1)
        b = QPushButton("Got it")
        b.clicked.connect(self._hide_tip)
        r.addWidget(b, 0, Qt.AlignVCenter)
        self.tip.lay.addLayout(r)
        self.tip.setVisible(win.settings["show_spotify_tip"])
        lay.addWidget(self.tip)

        # Track header
        head = Card()
        h = QHBoxLayout()
        h.setSpacing(20)
        self.art = QLabel()
        self.art.setFixedSize(132, 132)
        self.art.setAlignment(Qt.AlignCenter)
        self._art_placeholder()
        h.addWidget(self.art)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.title = label("Nothing playing", "h1")
        self.artist = label("Open Spotify and press play", "muted")
        self.artist.setStyleSheet(f"color: {MUTED}; font-size: 15px;")
        self.album = label("", "small")
        col.addStretch(1)
        col.addWidget(self.title)
        col.addWidget(self.artist)
        col.addWidget(self.album)
        col.addStretch(1)
        self.bar = ProgressBar()
        col.addWidget(self.bar)
        times = QHBoxLayout()
        self.t_pos = label("0:00", "small")
        self.t_len = label("0:00", "small")
        times.addWidget(self.t_pos)
        times.addStretch(1)
        times.addWidget(self.t_len)
        col.addLayout(times)
        h.addLayout(col, 1)
        head.lay.addLayout(h)
        lay.addWidget(head)

        # Lyrics + side column
        body = QHBoxLayout()
        body.setSpacing(16)
        lyr = Card()
        lyr.lay.setContentsMargins(0, 14, 0, 14)
        self.lyrics = LyricsView()
        lyr.lay.addWidget(self.lyrics)
        body.addWidget(lyr, 1)

        side = QVBoxLayout()
        side.setSpacing(16)
        self.preview = PresencePreview()
        self.preview.setFixedWidth(300)
        side.addWidget(self.preview)

        ctl = Card()
        ctl.setFixedWidth(300)
        ctl.lay.addWidget(label("PRESENCE", "section"))
        r = QHBoxLayout()
        txt = QVBoxLayout()
        txt.setSpacing(0)
        txt.addWidget(label("Show lyrics on Discord", "h2"))
        self.presence_note = label("", "small", wrap=True)
        txt.addWidget(self.presence_note)
        r.addLayout(txt, 1)
        self.presence_switch = Switch(win.settings["presence_enabled"])
        self.presence_switch.toggled.connect(win.set_presence_enabled)
        r.addWidget(self.presence_switch, 0, Qt.AlignVCenter)
        ctl.lay.addLayout(r)
        self._update_presence_note()
        side.addWidget(ctl)
        side.addStretch(1)
        body.addLayout(side)
        lay.addLayout(body, 1)

    def _hide_tip(self):
        self.tip.hide()
        self.win.settings.set("show_spotify_tip", False)

    def _update_presence_note(self):
        on = self.presence_switch.isChecked()
        self.presence_note.setText("On. Friends see each line as you hear it." if on
                                   else "Off. Your profile shows nothing from this app.")

    def _art_placeholder(self):
        pix = QPixmap(132, 132)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(CARD_HI))
        p.drawRoundedRect(0, 0, 132, 132, 12, 12)
        p.setPen(QColor(DIM))
        f = QFont("Segoe UI Symbol", 40)
        p.setFont(f)
        p.drawText(pix.rect(), Qt.AlignCenter, "♪")
        p.end()
        self.art.setPixmap(pix)

    def on_track(self, info):
        self.title.setText(info["title"])
        self.artist.setText(info["artist"])
        album = info.get("album") or ""
        self.album.setText(album if album.lower() != info["title"].lower() else "")
        self.duration = info["duration"]
        self.t_len.setText(fmt_time(self.duration))
        if info.get("loading"):
            self.lyrics.set_message("Finding lyrics…")
            self._art_placeholder()
            self.preview.set_art(None)
            return
        self.lyrics.set_lyrics(info["lyrics"])
        big = rounded_pixmap(info.get("artwork"), 132, 12)
        if big:
            self.art.setPixmap(big)
        self.preview.set_art(rounded_pixmap(info.get("artwork"), 64, 8))

    def on_progress(self, pos, playing):
        self.t_pos.setText(fmt_time(pos))
        if self.duration:
            self.bar.set(pos / self.duration)
        self.lyrics.set_position(pos)

    def on_spotify(self, status):
        if status in ("none", "rejected"):
            self.title.setText("Nothing playing")
            self.artist.setText("Open Spotify and press play" if status == "none"
                                else "This isn't the official Spotify app")
            self.album.setText("")
            self.bar.set(0)
            self.t_pos.setText("0:00")
            self.t_len.setText("0:00")
            self._art_placeholder()
            self.lyrics.set_message("Play a song in Spotify")
            self.preview.set_art(None)


class SettingRow(QWidget):
    def __init__(self, title, desc, control):
        super().__init__()
        r = QHBoxLayout(self)
        r.setContentsMargins(0, 4, 0, 4)
        r.setSpacing(16)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(title, "h2"))
        if desc:
            col.addWidget(label(desc, "small", wrap=True))
        r.addLayout(col, 1)
        r.addWidget(control, 0, Qt.AlignVCenter)


class SettingsPage(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win
        s = win.settings
        self.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("root")
        self.setWidget(inner)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(28, 26, 28, 26)
        lay.setSpacing(16)
        lay.addWidget(label("Settings", "h1"))

        # Discord
        c = Card()
        c.lay.addWidget(label("DISCORD", "section"))
        box = QWidget()
        bl = QHBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        self.id_label = label(s["client_id"], "muted")
        self.id_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bl.addWidget(self.id_label)
        b = QPushButton("Change")
        b.clicked.connect(win.change_client_id)
        bl.addWidget(b)
        c.lay.addWidget(SettingRow("Application ID",
                                   "The Discord app that shows your lyrics. Its name appears after \"Listening to\".",
                                   box))
        lay.addWidget(c)

        # Lyrics
        c = Card()
        c.lay.addWidget(label("LYRICS", "section"))
        wrap = QWidget()
        wl = QHBoxLayout(wrap)
        wl.setContentsMargins(0, 0, 0, 0)
        self.offset = QSlider(Qt.Horizontal)
        self.offset.setRange(-10, 30)       # tenths of a second
        self.offset.setValue(round(s["offset_ms"] / 100))
        self.offset.setFixedWidth(200)
        self.offset_val = label("", "muted")
        self.offset_val.setFixedWidth(48)
        self.offset.valueChanged.connect(self._offset_changed)
        self._offset_changed(self.offset.value(), save=False)
        wl.addWidget(self.offset)
        wl.addWidget(self.offset_val)
        c.lay.addWidget(SettingRow("Send lines early",
                                   "Friends see updates about a second late. Raise this if lines land late, lower it if they land early.",
                                   wrap))
        self.second = QComboBox()
        self.second.addItem("Next lyric", "next")
        self.second.addItem("Song and artist", "song")
        self.second.setCurrentIndex(0 if s["second_line"] == "next" else 1)
        self.second.currentIndexChanged.connect(lambda _: s.set("second_line", self.second.currentData()))
        c.lay.addWidget(SettingRow("Second line", "What shows under the current lyric.", self.second))
        lay.addWidget(c)

        # App
        c = Card()
        c.lay.addWidget(label("APP", "section"))
        sw = Switch(s["start_with_windows"])
        sw.toggled.connect(self._autostart)
        c.lay.addWidget(SettingRow("Start with Windows", "Run in the tray when you sign in.", sw))
        sw = Switch(s["start_minimized"])
        sw.toggled.connect(lambda v: s.set("start_minimized", v))
        c.lay.addWidget(SettingRow("Start in the tray", "Skip the window when the app opens.", sw))
        sw = Switch(s["close_to_tray"])
        sw.toggled.connect(lambda v: s.set("close_to_tray", v))
        c.lay.addWidget(SettingRow("Keep running when closed",
                                   "The close button hides the window. Quit from the tray icon.", sw))
        lay.addWidget(c)

        # Safety
        c = Card()
        c.lay.addWidget(label("SPOTIFY", "section"))
        sw = Switch(s["verify_signature"])
        sw.toggled.connect(lambda v: s.set("verify_signature", v))
        c.lay.addWidget(SettingRow("Official Spotify only",
                                   "Check that Spotify.exe carries Spotify AB's signature. Modified builds get ignored.",
                                   sw))
        lay.addWidget(c)

        # Data
        c = Card()
        c.lay.addWidget(label("DATA", "section"))
        b = QPushButton("Clear")
        b.clicked.connect(self._clear_cache)
        c.lay.addWidget(SettingRow("Saved lyrics", "Lyrics get saved so repeat plays load instantly.", b))
        b = QPushButton("Open folder")
        b.clicked.connect(lambda: os.startfile(DATA_DIR))
        c.lay.addWidget(SettingRow("Logs and settings", str(DATA_DIR), b))
        lay.addWidget(c)
        lay.addStretch(1)

    def _offset_changed(self, v, save=True):
        self.offset_val.setText(f"{v / 10:+.1f} s")
        if save:
            self.win.settings.set("offset_ms", v * 100)

    def _autostart(self, on):
        try:
            set_autostart(on)
            self.win.settings.set("start_with_windows", on)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Couldn't change startup setting: {e}")

    def _clear_cache(self):
        core.clear_cache()
        QMessageBox.information(self, APP_NAME, "Saved lyrics cleared.")

    def refresh_id(self):
        self.id_label.setText(self.win.settings["client_id"])


class AboutPage(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 26, 28, 26)
        lay.setSpacing(16)
        c = Card()
        c.lay.setSpacing(6)
        icons = QHBoxLayout()
        icons.setSpacing(14)
        for name, size in (("icon.png", 88), ("stamp.png", 64)):
            w = QLabel()
            w.setPixmap(QPixmap(resource(name)).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            icons.addWidget(w, 0, Qt.AlignBottom)
        icons.addStretch(1)
        c.lay.addLayout(icons)
        c.lay.addWidget(label(APP_NAME, "h1"))
        c.lay.addWidget(label(f"by {APP_AUTHOR}  ·  version {VERSION}", "muted"))
        c.lay.addSpacing(10)
        c.lay.addWidget(label(
            "Shows the line you're hearing in Spotify as your Discord status, timed to the music.",
            wrap=True))
        c.lay.addSpacing(10)
        c.lay.addWidget(label("CREDITS", "section"))
        c.lay.addWidget(label("Synced lyrics from LRCLIB (lrclib.net)", "small"))
        c.lay.addWidget(label("Album art from the iTunes Search API", "small"))
        c.lay.addWidget(label("Not affiliated with Spotify or Discord.", "small"))
        lay.addWidget(c)
        lay.addStretch(1)


# ----------------------------------------------------------------------------
# Setup dialog (first run, or changing the ID)
# ----------------------------------------------------------------------------

class SetupDialog(QDialog):
    checked = Signal(str, object, str)   # client_id, app name or None, error

    def __init__(self, current="", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} setup")
        self.setWindowIcon(QIcon(resource("icon.ico")))
        self.setFixedWidth(520)
        self.result_id = None
        self.result_name = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(30, 28, 30, 26)
        lay.setSpacing(14)
        icon = QLabel()
        icon.setPixmap(QPixmap(resource("icon.png")).scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        lay.addWidget(icon)
        lay.addWidget(label("Connect to Discord", "h1"))
        lay.addWidget(label("You only do this once.", "muted"))

        steps = Card()
        steps.lay.setSpacing(10)
        for n, text in enumerate([
            "Open the Discord Developer Portal and click New Application.",
            "Name it what friends should see after \"Listening to\", for example "
            "\"Spotify Lyrics by djo022\".",
            "Copy the Application ID from General Information and paste it below.",
        ], 1):
            r = QHBoxLayout()
            num = label(str(n))
            num.setFixedSize(24, 24)
            num.setAlignment(Qt.AlignCenter)
            num.setStyleSheet(f"background: {ACCENT}; border-radius: 12px; font-weight: 700; font-size: 12px;")
            r.addWidget(num, 0, Qt.AlignTop)
            r.addWidget(label(text, wrap=True), 1)
            steps.lay.addLayout(r)
        portal = QPushButton("Open Developer Portal")
        portal.clicked.connect(lambda: webbrowser.open("https://discord.com/developers/applications"))
        steps.lay.addWidget(portal, 0, Qt.AlignLeft)
        lay.addWidget(steps)

        self.field = QLineEdit(current)
        self.field.setPlaceholderText("Application ID, like 1234567890123456789")
        self.field.textChanged.connect(self._validate)
        self.field.returnPressed.connect(self._connect)
        lay.addWidget(self.field)
        self.status = label("", "small", wrap=True)
        lay.addWidget(self.status)

        r = QHBoxLayout()
        r.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        r.addWidget(cancel)
        self.ok = QPushButton("Connect")
        self.ok.setObjectName("primary")
        self.ok.clicked.connect(self._connect)
        r.addWidget(self.ok)
        lay.addLayout(r)
        self.checked.connect(self._on_checked)
        self._validate()
        dark_title_bar(self)

    def _validate(self):
        text = self.field.text().strip()
        ok = valid_client_id(text)
        self.ok.setEnabled(ok)
        if text and not ok:
            self.status.setStyleSheet(f"color: {BAD};")
            self.status.setText("That doesn't look like an Application ID. It's 17 to 20 digits.")
        else:
            self.status.setText("")

    def _connect(self):
        cid = self.field.text().strip()
        if not valid_client_id(cid):
            return
        self.ok.setEnabled(False)
        self.status.setStyleSheet(f"color: {MUTED};")
        self.status.setText("Checking with Discord…")

        def work():
            try:
                self.checked.emit(cid, core.fetch_app_name(cid), "")
            except Exception as e:
                self.checked.emit(cid, None, str(e) or "network error")
        threading.Thread(target=work, daemon=True).start()

    def _on_checked(self, cid, name, error):
        if error:
            # Offline: trust the format and let the engine find out later.
            self.result_id, self.result_name = cid, None
            self.accept()
        elif name is None:
            self.ok.setEnabled(True)
            self.status.setStyleSheet(f"color: {BAD};")
            self.status.setText("Discord has no app with that ID. Copy it again from General Information.")
        else:
            self.result_id, self.result_name = cid, name
            self.accept()


# ----------------------------------------------------------------------------
# Engine bridge and main window
# ----------------------------------------------------------------------------

class Bridge(QObject):
    spotify = Signal(str)
    discord = Signal(str, object)
    track = Signal(object)
    progress = Signal(float, bool)
    presence = Signal(object)


class EngineListener(core.Listener):
    def __init__(self, bridge):
        self.b = bridge

    def spotify_status(self, status):
        self.b.spotify.emit(status)

    def discord_status(self, status, user):
        self.b.discord.emit(status, user)

    def track(self, info):
        self.b.track.emit(info)

    def progress(self, position, playing):
        self.b.progress.emit(position, playing)

    def presence(self, activity):
        self.b.presence.emit(activity)


class MainWindow(QWidget):
    app_name_ready = Signal(object)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.quitting = False
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(resource("icon.ico")))
        self.setObjectName("root")
        self.resize(1080, 700)
        self.setMinimumSize(940, 620)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(230)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 22, 16, 20)
        sl.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(resource("icon.png")).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        n = label(APP_NAME)
        n.setStyleSheet("font-size: 15px; font-weight: 700;")
        names.addWidget(n)
        by = QHBoxLayout()
        by.setSpacing(5)
        stamp = QLabel()
        stamp.setPixmap(QPixmap(resource("stamp.png")).scaled(16, 16, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        by.addWidget(stamp)
        by.addWidget(label(f"by {APP_AUTHOR}", "small"))
        by.addStretch(1)
        names.addLayout(by)
        brand.addLayout(names, 1)
        sl.addLayout(brand)
        sl.addSpacing(22)

        self.stack = QStackedWidget()
        self.now = NowPlayingPage(self)
        self.settings_page = SettingsPage(self)
        self.about = AboutPage()
        self.navs = []
        for text, page in (("♫   Now playing", self.now), ("⚙   Settings", self.settings_page),
                           ("ⓘ   About", self.about)):
            b = QPushButton(text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.stack.addWidget(page)
            b.clicked.connect(lambda _=False, p=page, btn=b: self._go(p, btn))
            sl.addWidget(b)
            self.navs.append(b)
        self.navs[0].setChecked(True)
        sl.addStretch(1)

        st = Card()
        st.lay.setContentsMargins(14, 14, 14, 14)
        self.pill_spotify = StatusPill("Spotify")
        self.pill_discord = StatusPill("Discord")
        st.lay.addWidget(self.pill_spotify)
        st.lay.addWidget(self.pill_discord)
        sl.addWidget(st)

        root.addWidget(side)
        root.addWidget(self.stack, 1)

        # Tray
        self.tray = QSystemTrayIcon(QIcon(resource("icon.ico")), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.addAction("Open", self.show_window)
        self.tray_presence = QAction("Show lyrics on Discord", menu, checkable=True)
        self.tray_presence.setChecked(settings["presence_enabled"])
        self.tray_presence.toggled.connect(self.set_presence_enabled)
        menu.addAction(self.tray_presence)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: self.show_window() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        self.tray.show()

        # Engine
        self.bridge = Bridge()
        self.bridge.spotify.connect(self._on_spotify)
        self.bridge.discord.connect(self._on_discord)
        self.bridge.track.connect(self.now.on_track)
        self.bridge.progress.connect(self.now.on_progress)
        self.bridge.presence.connect(self._on_presence)
        self.app_name_ready.connect(self.now.preview.set_app_name)
        self.engine = core.Engine(settings, EngineListener(self.bridge))
        self.engine.start()
        self._load_app_name()

    # ---- navigation / window ----
    def _go(self, page, btn):
        for b in self.navs:
            b.setChecked(b is btn)
        self.stack.setCurrentWidget(page)

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def showEvent(self, e):
        dark_title_bar(self)
        super().showEvent(e)

    def closeEvent(self, e):
        if self.quitting or not self.settings["close_to_tray"]:
            self._shutdown()
            e.accept()
            QApplication.quit()
            return
        e.ignore()
        self.hide()
        if not self.settings.__dict__.get("_tray_hint_shown"):
            self.settings.__dict__["_tray_hint_shown"] = True
            self.tray.showMessage(APP_NAME, "Still running in the tray. Right-click the icon to quit.",
                                  QIcon(resource("icon.ico")), 3000)

    def quit(self):
        self.quitting = True
        self.close()

    def _shutdown(self):
        self.tray.hide()
        self.engine.stop()
        self.engine.join(timeout=3)

    # ---- actions ----
    def set_presence_enabled(self, on):
        self.settings.set("presence_enabled", on)
        for w in (self.now.presence_switch, self.tray_presence):
            if w.isChecked() != on:
                w.blockSignals(True)
                w.setChecked(on)
                w.blockSignals(False)
        self.now.presence_switch._animate(on)
        self.now._update_presence_note()

    def change_client_id(self):
        dlg = SetupDialog(self.settings["client_id"], self)
        if dlg.exec() == QDialog.Accepted and dlg.result_id:
            self.settings.set("client_id", dlg.result_id)
            self.settings_page.refresh_id()
            self.now.bad_id.hide()
            self.now.preview.set_app_name(dlg.result_name)
            self.engine.reconnect()

    def _load_app_name(self):
        cid = self.settings["client_id"]

        def work():
            try:
                self.app_name_ready.emit(core.fetch_app_name(cid))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    # ---- engine events ----
    def _on_spotify(self, status):
        text, color = {
            "none": ("Not open", DIM),
            "rejected": ("Not official Spotify", BAD),
            "paused": ("Paused", WARN),
            "playing": ("Playing", GOOD),
        }.get(status, (status, DIM))
        self.pill_spotify.set(text, color)
        self.now.on_spotify(status)

    def _on_discord(self, status, user):
        text, color = {
            "connecting": ("Connecting…", WARN),
            "connected": (f"Connected as {user}", GOOD),
            "offline": ("Not open", DIM),
            "bad_id": ("App ID rejected", BAD),
        }.get(status, (status, DIM))
        self.pill_discord.set(text, color)
        self.now.bad_id.setVisible(status == "bad_id")

    def _on_presence(self, activity):
        self.now.preview.set_activity(activity)
        tip = activity["details"] if activity else APP_NAME
        self.tray.setToolTip(tip[:120])
