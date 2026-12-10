#!/bin/sh
# Abdi Kalem'i kaldırır. Çizimler ve ayarlar silinmez (--hepsi ile silinir).
set -u
"$HOME/.local/bin/abdi-kalem" --kapat 2>/dev/null || true
rm -f "$HOME/.local/bin/abdi-kalem" \
      "$HOME/.local/share/applications/abdi-kalem.desktop" \
      "$HOME/.local/share/applications/abdi-kalem-gecis.desktop" \
      "$HOME/.config/autostart/abdi-kalem.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/abdi-kalem.svg"
if command -v kwriteconfig6 >/dev/null 2>&1; then
    kwriteconfig6 --file kglobalshortcutsrc --group services --group abdi-kalem-gecis.desktop --key _launch --delete
fi
command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 >/dev/null 2>&1 || true
if [ "${1:-}" = "--hepsi" ]; then
    rm -rf "$HOME/.config/abdi-kalem" "$HOME/.local/share/abdi-kalem"
    echo "Ayarlar ve kayıtlı çizimler de silindi."
fi
echo "Abdi Kalem kaldırıldı."
