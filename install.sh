#!/bin/sh
# Abdi Kalem kurulumu (yalnızca kullanıcı dizinine; sudo gerekmez)
#   ./install.sh              → F8 kısayolu ile kurar (açılışta kendiliğinden başlamaz)
#   ./install.sh F10          → başka bir tuşla kurar
#   ./install.sh --acilista   → ayrıca oturum açılışında arka planda başlatır
set -eu

KEY="F8"
START_AT_LOGIN=0
for arg in "$@"; do
    case "$arg" in
        --acilista) START_AT_LOGIN=1 ;;
        -*) echo "Bilinmeyen seçenek: $arg"; exit 2 ;;
        *) KEY="$arg" ;;
    esac
done
case "$KEY" in
    "" | *[!A-Za-z0-9+]*) echo "Geçersiz kısayol: '$KEY' (örnek: F8, Meta+D)"; exit 2 ;;
esac

DIR="$(cd "$(dirname "$0")" && pwd)"
case "$DIR" in
    *[\"\$\`\\]*) echo "Klasör yolunda tırnak, \$, \` ya da \\ olmamalı: $DIR"; exit 1 ;;
esac
BIN="$HOME/.local/bin"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
AUTOSTART="$HOME/.config/autostart"
LAUNCHER="$BIN/abdi-kalem"
mkdir -p "$BIN" "$APPS" "$ICONS" "$AUTOSTART"

# 0) Gereksinimler
python3 -c "import PyQt6.QtWidgets, PyQt6.QtSvg, PyQt6.QtNetwork" 2>/dev/null || {
    echo "PyQt6 eksik. Kurun:  sudo apt install python3-pyqt6 python3-pyqt6.qtsvg"; exit 1; }
python3 -c "import ctypes.util, sys; sys.exit(not ctypes.util.find_library('LayerShellQtInterface'))" || \
    echo "UYARI: layer-shell-qt bulunamadı (sudo apt install layer-shell-qt). Uygulama yine de normal pencereyle çalışır."

# 1) Başlatıcı
cat > "$LAUNCHER" <<EOF
#!/bin/sh
PYTHONPATH="$DIR\${PYTHONPATH:+:\$PYTHONPATH}" exec python3 -m abdi_kalem "\$@"
EOF
chmod +x "$LAUNCHER"

# 2) Simge
cp "$DIR/abdi_kalem/assets/abdi-kalem.svg" "$ICONS/abdi-kalem.svg"

# 3) Menü girişi
cat > "$APPS/abdi-kalem.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Abdi Kalem
GenericName=Ekran üzerine çizim
Comment=Ekranın üstüne çizin; $KEY ile çizim ve fare modu arasında geçin
Exec="$LAUNCHER"
Icon=abdi-kalem
Terminal=false
Categories=Graphics;
Keywords=kalem;çizim;tahta;sunum;pen;draw;annotate;
StartupNotify=false
Actions=Gecis;Kapat;

[Desktop Action Gecis]
Name=Çiz / Fare geçişi
Exec="$LAUNCHER" --gecis

[Desktop Action Kapat]
Name=Kapat
Exec="$LAUNCHER" --kapat
EOF

# 4) Kısayolun çalıştıracağı gizli giriş
cat > "$APPS/abdi-kalem-gecis.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Abdi Kalem: Çiz / Fare
Exec="$LAUNCHER" --gecis
Icon=abdi-kalem
NoDisplay=true
StartupNotify=false
X-KDE-Shortcuts=$KEY
EOF

# 5) Oturum açılışında başlatma: yalnızca --acilista ile
if [ "$START_AT_LOGIN" = 1 ]; then
    cat > "$AUTOSTART/abdi-kalem.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Abdi Kalem
Exec="$LAUNCHER" --arka-plan
Icon=abdi-kalem
X-KDE-autostart-phase=2
StartupNotify=false
EOF
else
    rm -f "$AUTOSTART/abdi-kalem.desktop"
fi

# 6) KDE genel kısayolu – yalnızca ayar dosyasına yazılır, bir sonraki oturumda etkinleşir.
#    (Çalışan KDE kısayol servisine D-Bus ile müdahale etmek KWin'i çökertebilir.)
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
if [ "$START_AT_LOGIN" = 1 ]; then
    echo "  Açılışta    : otomatik başlar (fare modunda, küçük kalem simgesi olarak)"
else
    echo "  Açılışta    : başlamaz; siz menüden ya da $KEY ile açarsınız"
fi
