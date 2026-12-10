"""Abdi Kalem – giriş noktası, tek örnek (IPC) ve komut satırı."""
from __future__ import annotations

import fcntl
import os
import signal
import socket
import sys
import time
import traceback

from .settings import DATA_DIR, LOG_FILE, SESSION_FILE, Settings, runtime_dir

USAGE = """Abdi Kalem – ekran üzerine çizim aracı

Kullanım: abdi-kalem [SEÇENEK]

  (seçeneksiz)        Çalışmıyorsa çizim modunda başlatır, çalışıyorsa Çiz/Fare geçişi yapar
  --gecis, --toggle   Çizim ⇄ Fare modu (çalışmıyorsa başlatır)
  --ciz, --draw       Çizim moduna geç
  --fare, --pass      Fare moduna geç
  --goster, --show    Araç çubuğunu aç
  --arka-plan         Fare modunda, küçültülmüş başlat
  --kapat, --quit     Çalışan Abdi Kalem'i kapat
  -h, --help          Bu yardım
"""

ALIASES = {
    "--gecis": "toggle", "--toggle": "toggle", "--ciz": "draw", "--draw": "draw",
    "--fare": "pass", "--pass": "pass", "--goster": "show", "--show": "show",
    "--kapat": "quit", "--quit": "quit", "--arka-plan": "background", "--background": "background",
}
HELP_FLAGS = ("-h", "--help", "--yardim")
NOOP = "noop"                      # yalnızca "çalışıyor musun?" sorusu
LOG_MAX_BYTES = 512 * 1024
LOG_REPEAT_WINDOW = 5.0            # aynı hata bu süre içinde tekrar yazılmaz (sn)
STARTUP_WAIT = 3.0                 # başka bir örnek açılıyorsa onu bekleme süresi (sn)
IPC_IDLE_TIMEOUT_MS = 2000


class UsageError(ValueError):
    pass


def parse_args(argv: list[str]) -> str | None:
    """Komut satırını ayrıştırır: None (seçeneksiz), 'help' ya da bir komut adı."""
    if any(a in HELP_FLAGS for a in argv):
        return "help"
    cmd = None
    for a in argv:
        if a not in ALIASES:
            raise UsageError(a)
        cmd = ALIASES[a]
    return cmd


# ----------------------------------------------------------------- günlük
_last_logged = ("", 0.0)


def log(msg: str):
    global _last_logged
    now = time.monotonic()
    if msg == _last_logged[0] and now - _last_logged[1] < LOG_REPEAT_WINDOW:
        return
    _last_logged = (msg, now)
    print(msg, file=sys.stderr)
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > LOG_MAX_BYTES:
            os.replace(LOG_FILE, LOG_FILE.with_suffix(".log.1"))
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg.rstrip() + "\n")
    except OSError:
        pass


# ------------------------------------------------------------ tek örnek
def socket_path():
    return runtime_dir() / "abdi-kalem.sock"


def send(cmd: str) -> bool:
    """Çalışan örneğe komut gönderir; çalışan örnek yoksa False."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            s.connect(str(socket_path()))
            s.sendall(cmd.encode() + b"\n")
        return True
    except OSError:
        return False


def acquire_single_instance():
    """Kilit dosyasını alır; başka bir örnek tutuyorsa None.

    Kilit süreç bitene kadar açık kalan dosya tanıtıcısıyla tutulur.
    """
    fd = os.open(runtime_dir() / "abdi-kalem.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return None
    return fd


def forward_to_running(cmd: str | None) -> bool:
    """Komutu çalışan örneğe iletmeyi dener."""
    return send(NOOP if cmd == "background" else (cmd or "toggle"))


def wait_for_starting_instance(cmd: str | None) -> bool:
    """Kilit başka bir örnekteyse o örnek açılırken komutu iletmeyi bekler."""
    deadline = time.monotonic() + STARTUP_WAIT
    while time.monotonic() < deadline:
        time.sleep(0.1)
        if forward_to_running(cmd):
            return True
    return False


# ------------------------------------------------------------------ ana
def main(argv=None) -> int:
    try:
        cmd = parse_args(list(sys.argv[1:] if argv is None else argv))
    except UsageError as e:
        print(f"Bilinmeyen seçenek: {e}\n\n{USAGE}", file=sys.stderr)
        return 2
    if cmd == "help":
        print(USAGE)
        return 0
    if forward_to_running(cmd):
        return 0
    if cmd == "quit":
        return 0
    lock = acquire_single_instance()
    if lock is None:
        return 0 if wait_for_starting_instance(cmd) else 1
    return run_app(cmd)


def run_app(cmd: str | None) -> int:
    from PyQt6.QtCore import QTimer
    from PyQt6.QtNetwork import QLocalServer
    from PyQt6.QtWidgets import QApplication

    from . import icons
    from .canvas import Canvas
    from .model import Document
    from .toolbar import STYLE

    def excepthook(t, v, tb):  # PyQt varsayılanı uygulamayı sonlandırır; kaydet ve devam et
        log("Beklenmeyen hata:\n" + "".join(traceback.format_exception(t, v, tb)))
    sys.excepthook = excepthook

    app = QApplication(sys.argv[:1])
    app.setApplicationName("abdi-kalem")
    app.setApplicationDisplayName("Abdi Kalem")
    app.setDesktopFileName("abdi-kalem")
    app.setWindowIcon(icons.app_icon())
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)

    canvas = Canvas(Settings.load(), Document.load(SESSION_FILE), log)
    server = start_command_server(QLocalServer, canvas)

    background = cmd == "background"
    canvas.start("pass" if background or cmd == "pass" else "draw", collapsed=background)

    def on_signal(*_):
        QTimer.singleShot(0, canvas.quit_app)
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)
    pulse = QTimer()  # Python sinyal işleyicileri ancak Python kodu çalışırken tetiklenir
    pulse.timeout.connect(lambda: None)
    pulse.start(400)

    app.aboutToQuit.connect(canvas.save_session)
    rc = app.exec()
    server.close()  # kilit bizde olduğu için soket de bizim; QLocalServer siler
    return rc


def start_command_server(server_cls, canvas):
    """Diğer ``abdi-kalem`` çağrılarından gelen komutları dinler."""
    from PyQt6.QtCore import QTimer

    path = str(socket_path())
    server_cls.removeServer(path)  # kilit bizde: varsa eski soket ölüdür
    server = server_cls()
    if not server.listen(path):
        log(f"Komut soketi açılamadı: {server.errorString()}")

    def on_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            buf = bytearray()

            def read(conn=conn, buf=buf):
                buf.extend(bytes(conn.readAll()))
                while b"\n" in buf:
                    line, _, rest = bytes(buf).partition(b"\n")
                    buf[:] = rest
                    command = line.decode(errors="ignore").strip()
                    if command and command != NOOP:
                        canvas.handle_command(command)
            conn.readyRead.connect(read)
            conn.disconnected.connect(conn.deleteLater)
            idle = QTimer(conn)  # bağlantıyla birlikte silinir
            idle.setSingleShot(True)
            idle.timeout.connect(conn.abort)
            idle.start(IPC_IDLE_TIMEOUT_MS)
    server.newConnection.connect(on_connection)
    return server
