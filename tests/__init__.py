"""Testler gerçek ayarlara, çizimlere ve ekrana asla dokunmasın.

Bu dosya, test modülleri ``abdi_kalem`` paketini içe aktarmadan önce çalışır.
Çalıştırma:  python3 -m unittest discover -s tests -t .
"""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="abdi-kalem-test-")
for _name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR"):
    os.environ[_name] = os.path.join(_TMP, _name.lower())
    os.makedirs(os.environ[_name], mode=0o700, exist_ok=True)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.*=false")

from PyQt6.QtCore import qInstallMessageHandler  # noqa: E402

def _quiet_offscreen(mode, context, message):
    """Ekransız eklentinin 'desteklemiyorum' uyarıları test çıktısını kirletmesin."""
    if "This plugin does not support" in message:
        return
    print(message)


qInstallMessageHandler(_quiet_offscreen)
