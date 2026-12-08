"""Spotify Lyrics for Discord: desktop entry point."""

import ctypes
import logging
import sys

from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDialog

from lyricsrpc import APP_ID, APP_NAME, VERSION
from lyricsrpc.settings import Settings, setup_logging
from lyricsrpc.ui import QSS, MainWindow, SetupDialog, resource


def already_running():
    """If another copy is open, tell it to show its window and return True."""
    sock = QLocalSocket()
    sock.connectToServer(APP_ID)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


def main():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"djo022.{APP_ID}")
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon(resource("icon.ico")))
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(QSS)

    if already_running():
        return 0

    setup_logging()
    logging.info("%s %s starting", APP_NAME, VERSION)
    settings = Settings()

    if not settings["client_id"]:
        dlg = SetupDialog()
        if dlg.exec() != QDialog.Accepted or not dlg.result_id:
            return 0
        settings.set("client_id", dlg.result_id)

    win = MainWindow(settings)

    server = QLocalServer()
    QLocalServer.removeServer(APP_ID)
    server.listen(APP_ID)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), win.show_window()))

    minimized = "--minimized" in sys.argv or settings["start_minimized"]
    if not minimized:
        win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
