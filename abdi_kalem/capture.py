"""Abdi Kalem – ekran görüntüsü ve çizimi resim olarak kaydetme."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, QStandardPaths, QTimer

SHOT_DELAY_MS = 220          # araç çubuğu gizlendikten sonra ekranın yenilenmesi için
SHOT_TIMEOUT_MS = 10_000     # spectacle bu sürede bitmezse vazgeç
KILL_WAIT_MS = 500           # zaman aşımında süreci öldürüp bu kadar bekle
SAVED_TOAST_LIFE = 2.6       # "kaydedildi" bildirimi biraz daha uzun kalır (sn)
FOLDER_NAME = "Abdi Kalem"


def pictures_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
    d = Path(base or Path.home()) / FOLDER_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def _shown_path(path: Path) -> str:
    return f"Resimler/{FOLDER_NAME}/{path.name}"


class ScreenCapture(QObject):
    """Arayüzü gizleyip spectacle ile tüm ekranın görüntüsünü alır.

    ``canvas`` şu üç şeyi sağlamalı: ``set_capture_hidden(bool)``,
    ``render_image()`` ve ``toast(metin, life=...)``.
    """

    def __init__(self, canvas):
        super().__init__(canvas)
        self.canvas = canvas
        self.busy = False
        self._proc: QProcess | None = None
        self._path: Path | None = None
        # Tek zamanlayıcı: her bitişte durdurulur, böylece önceki çekimin zaman aşımı
        # sonraki çekimin sürecini öldüremez.
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.setInterval(SHOT_TIMEOUT_MS)
        self._timeout.timeout.connect(lambda: self._finish(False))

    def screenshot(self):
        if self.busy:  # önceki çekim bitmeden gelen çağrı yok sayılır
            return
        self.busy = True
        self._path = pictures_dir() / time.strftime("ekran_%Y-%m-%d_%H-%M-%S.png")
        self.canvas.set_capture_hidden(True)
        spectacle = shutil.which("spectacle")
        if spectacle:
            QTimer.singleShot(SHOT_DELAY_MS, lambda: self._start(spectacle))
        else:
            QTimer.singleShot(SHOT_DELAY_MS, lambda: self._finish(False))

    def export_png(self):
        path = pictures_dir() / time.strftime("cizim_%Y-%m-%d_%H-%M-%S.png")
        self.canvas.render_image().save(str(path))
        self.canvas.toast(f"Kaydedildi: {_shown_path(path)}", life=SAVED_TOAST_LIFE)

    def _start(self, program: str):
        proc = QProcess(self)
        proc.finished.connect(lambda code, _status: self._finish(code == 0 and self._path.exists()))
        proc.errorOccurred.connect(lambda _err: self._finish(False))
        self._proc = proc
        proc.start(program, ["-b", "-n", "-f", "-o", str(self._path)])
        self._timeout.start()

    def _finish(self, ok: bool):
        if not self.busy:  # bitiş, hata ve zaman aşımından yalnızca ilki işlenir
            return
        self.busy = False
        self._timeout.stop()
        proc, self._proc = self._proc, None
        if proc is not None:
            if proc.state() != QProcess.ProcessState.NotRunning:
                proc.kill()
                proc.waitForFinished(KILL_WAIT_MS)
            proc.deleteLater()
        self.canvas.set_capture_hidden(False)
        if ok:
            self.canvas.toast(f"Ekran görüntüsü kaydedildi: {_shown_path(self._path)}", life=SAVED_TOAST_LIFE)
        else:  # yedek: yalnızca çizimleri kaydet
            self.canvas.render_image().save(str(self._path))
            self.canvas.toast(f"Çizim kaydedildi: {_shown_path(self._path)}", life=SAVED_TOAST_LIFE)
