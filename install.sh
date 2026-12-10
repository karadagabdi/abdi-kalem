#!/bin/sh
# Abdi Kalem kurulumu (yalnızca kullanıcı dizinine; sudo gerekmez)
#   ./install.sh              → F8 kısayolu ile kurar (açılışta kendiliğinden başlamaz)
#   ./install.sh F10          → başka bir tuşla kurar
#   ./install.sh --acilista   → ayrıca oturum açılışında arka planda başlatır
set -eu

KEY="F8"
ACILISTA=0
for a in "$@"; do
    case "$a" in
        --acilista) ACILISTA=1 ;;
        -*) echo "Bilinmeyen seçenek: $a"; exit 2 ;;
        *) KEY="$a" ;;
    esac
done
DIR="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
AUTOSTART="$HOME/.config/autostart"
mkdir -p "$BIN" "$APPS" "$ICONS" "$AUTOSTART"

python3 -c "import PyQt6.QtWidgets, PyQt6.QtSvg, PyQt6.QtNetwork" 2>/dev/null || {
    echo "PyQt6 eksik. Kurun:  sudo apt install python3-pyqt6 python3-pyqt6.qtsvg"; exit 1; }
[ -e /usr/lib/x86_64-linux-gnu/libLayerShellQtInterface.so.6 ] || [ -n "$(ldconfig -p 2>/dev/null | grep LayerShellQtInterface)" ] || \
    echo "UYARI: layer-shell-qt bulunamadı (sudo apt install layer-shell-qt). Uygulama yine de normal pencereyle çalışır."

# 1) Başlatıcı
cat > "$BIN/abdi-kalem" <<EOF
#!/bin/sh
PYTHONPATH="$DIR\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m abdi_kalem "\$@"
EOF
chmod +x "$BIN/abdi-kalem"

# 2) Simge
python3 - "$DIR" "$ICONS/abdi-kalem.svg" <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
src = open(sys.argv[1] + "/abdi_kalem/icons.py", encoding="utf-8").read()
start = src.index('APP_ICON_SVG = """') + len('APP_ICON_SVG = """')
open(sys.argv[2], "w", encoding="utf-8").write(src[start:src.index('"""', start)])
EOF

# 3) Menü girişi
cat > "$APPS/abdi-kalem.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Abdi Kalem
GenericName=Ekran üzerine çizim
Comment=Ekranın üstüne çizin; $KEY ile çizim ve fare modu arasında geçin
Exec=$BIN/abdi-kalem
Icon=abdi-kalem
Terminal=false
Categories=Graphics;
Keywords=kalem;çizim;tahta;sunum;pen;draw;annotate;
StartupNotify=false
Actions=Gecis;Kapat;

[Desktop Action Gecis]
Name=Çiz / Fare geçişi
Exec=$BIN/abdi-kalem --gecis

[Desktop Action Kapat]
Name=Kapat
Exec=$BIN/abdi-kalem --kapat
EOF

# 4) Kısayolun çalıştıracağı gizli giriş
cat > "$APPS/abdi-kalem-gecis.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Abdi Kalem: Çiz / Fare
Exec=$BIN/abdi-kalem --gecis
Icon=abdi-kalem
NoDisplay=true
StartupNotify=false
X-KDE-Shortcuts=$KEY
EOF

# 5) Oturum açılışında başlatma: yalnızca --acilista ile
if [ "$ACILISTA" = 1 ]; then
cat > "$AUTOSTART/abdi-kalem.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Abdi Kalem
Exec=$BIN/abdi-kalem --arka-plan
Icon=abdi-kalem
X-KDE-autostart-phase=2
StartupNotify=false
EOF
else
    rm -f "$AUTOSTART/abdi-kalem.desktop"
fi

# 6) KDE genel kısayolu (bir sonraki oturum açılışında etkinleşir)
if command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kglobalshortcutsrc --group services --group abdi-kalem-gecis.desktop --key _launch "$KEY"
fi
command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && \
    gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

echo "Abdi Kalem kuruldu."
echo "  Başlat      : menüden 'Abdi Kalem' ya da 'abdi-kalem'"
echo "  Kısayol     : $KEY (oturumu kapatıp açınca etkinleşir; hemen istiyorsanız"
echo "                Sistem Ayarları → Klavye → Kısayollar → 'Abdi Kalem: Çiz / Fare')"
if [ "$ACILISTA" = 1 ]; then
    echo "  Açılışta    : otomatik başlar (fare modunda, küçük kalem simgesi olarak)"
else
    echo "  Açılışta    : başlamaz; siz menüden ya da $KEY ile açarsınız"
fi
