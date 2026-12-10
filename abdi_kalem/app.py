"""Abdi Kalem – giriş noktası, tek örnek (IPC) ve komut satırı."""
from __future__ import annotations

import os
import signal
import socket
import sys
import time
import traceback

from .settings import DATA_DIR, LOG_FILE, SESSION_FILE, SOCKET_PATH, Settings

USAGE = """Abdi Kalem – ekran üzerine çizim aracı

Kullanım: abdi-kalem [SEÇENEK]

  (seçeneksiz)        Çalışmıyorsa çizim modunda başlatır, çalışıyorsa Çiz/Fare geçişi yapar
  --gecis, --toggle   Çizim ⇄ Fare modu (çalışmıyorsa başlatır)
  --ciz, --draw       Çizim moduna geç
  --fare, --pass      Fare moduna geç
  --goster, --show    Araç çubuğunu aç
  --arka-plan         Fare modunda, küçültülmüş başlat (oturum açılışı için)
  --kapat, --quit     Çalışan Abdi Kalem'i kapat
  -h, --help          Bu yardım
"""

ALIASES = {
    "--gecis": "toggle", "--toggle": "toggle", "--ciz": "draw", "--draw": "draw",
    "--fare": "pass", "--pass": "pass", "--goster": "show", "--show": "show",
    "--kapat": "quit", "--quit": "quit", "--arka-plan": "background", "--background": "background",
}


def log(msg: str):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg.rstrip() + "\n")
    except OSError:
        pass
    print(msg, file=sys.stderr)


def send(cmd: str) -> bool:
    """Çalışan örneğe komut gönder; örnek yoksa False."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(str(SOCKET_PATH))
            s.sendall(cmd.encode() + b"\n")
        return True
    except OSError:
        return False


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if any(a in ("-h", "--help", "--yardim") for a in argv):
        print(USAGE)
        return 0
    cmd = None
    for a in argv:
        if a not in ALIASES:
            print(f"Bilinmeyen seçenek: {a}\n\n{USAGE}", file=sys.stderr)
            return 2
        cmd = ALIASES[a]

    if cmd != "background" and send(cmd or "toggle"):
        return 0
    if cmd == "background" and send("noop"):
        return 0  # zaten çalışıyor
    if cmd == "quit":
        return 0

    from PyQt6.QtNetwork import QLocalServer
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import QTimer

    from . import icons
    from .canvas import Canvas
    from .model import Document
    from .toolbar import STYLE

    def excepthook(t, v, tb):  # PyQt varsayılanı uygulamayı çökertir; kaydet ve devam et
        log("Beklenmeyen hata:\n" + "".join(traceback.format_exception(t, v, tb)))
    sys.excepthook = excepthook

    app = QApplication(sys.argv[:1])
    app.setApplicationName("abdi-kalem")
    app.setApplicationDisplayName("Abdi Kalem")
    app.setDesktopFileName("abdi-kalem")
    app.setWindowIcon(icons.app_icon())
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)

    SOCKET_PATH.parent.mkdir(parents=True, exist_ok=True)
    QLocalServer.removeServer(str(SOCKET_PATH))  # eski, ölü soket
    server = QLocalServer()
    if not server.listen(str(SOCKET_PATH)):
        log(f"Komut soketi açılamadı: {server.errorString()}")

    settings = Settings.load()
    doc = Document.load(SESSION_FILE)
    canvas = Canvas(settings, doc, log)

    def on_conn():
        while server.hasPendingConnections():
            c = server.nextPendingConnection()

            def read(c=c):
                for line in bytes(c.readAll()).decode(errors="ignore").splitlines():
                    if line.strip() and line.strip() != "noop":
                        canvas.handle_command(line)
                c.disconnectFromServer()
            c.readyRead.connect(read)
            c.disconnected.connect(c.deleteLater)
    server.newConnection.connect(on_conn)

    background = cmd == "background"
    mode = "pass" if background or cmd == "pass" else "draw"
    canvas.start(mode, collapsed=background)

    def on_signal(*_):
        QTimer.singleShot(0, canvas.quit_app)
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    pulse = QTimer()  # Python sinyal işleyicilerinin çalışabilmesi için
    pulse.start(400)
    pulse.timeout.connect(lambda: None)

    app.aboutToQuit.connect(canvas.save_session)
    rc = app.exec()
    server.close()
    try:
        os.unlink(SOCKET_PATH)
    except OSError:
        pass
    return rc
