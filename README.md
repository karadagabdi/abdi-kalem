# Abdi Kalem

KDE Plasma (Wayland) için ekran üzerine çizim aracı. Bir tuşla çizim moduna geçersiniz.
Tekrar basınca çizimler ekranda kalır ve bilgisayarı normal kullanırsınız (tıklama, kaydırma).

## Kurulum

```sh
./install.sh              # F8 kısayolu ile kurar (açılışta kendiliğinden başlamaz)
./install.sh F10          # başka bir tuşla kurar
./install.sh --acilista   # ayrıca oturum açılışında arka planda başlatır
./uninstall.sh      # kaldırır (çizimler kalır; --hepsi ile onlar da silinir)
```

Gerekenler: `python3-pyqt6`, `python3-pyqt6.qtsvg`, `layer-shell-qt` (Debian/MX'te kurulu geliyor).
F8 kısayolu oturumu kapatıp açınca etkinleşir.

## Modlar

| | |
|---|---|
| **Çiz** | Ekranın tamamı çizim yüzeyidir, kenarda ince mavi çerçeve görünür |
| **Fare** | Çizimler ekranda kalır, tıklamalar alttaki pencerelere geçer. Sadece araç çubuğu tıklanabilir |

Geçiş için F8'e basın, araç çubuğundaki **Çiz / Fare** anahtarını kullanın ya da çizim modunda **Esc**'ye basın.
Fare modundayken bir kalem seçerseniz otomatik olarak çizim moduna geçilir.

## Araçlar

- **Kalem**, **Fosforlu kalem**
- **Akıllı kalem:** Kabaca çizdiğiniz kare, dikdörtgen, daire, elips, üçgen ve çizgiyi düzgün şekle çevirir.
  Normal kalemde de çizginin sonunda yarım saniye bekleyip bırakırsanız aynı şey olur.
- **Kaybolan kalem:** Çizgi 1–15 sn sonra kendiliğinden söner.
- **Lazer işaretçi:** Kırmızı, sönen iz bırakır.
- **Şekiller:** Çizgi, ok, dikdörtgen, elips, üçgen. Dolgulu seçeneği var. Shift ile kare, daire ya da 45° çizilir.
- **Yazı:** Enter bitirir, Shift+Enter yeni satır açar.
- **Silgi:** Parça silgi ya da nesne silgisi. Sağ tıkla sürüklemek her araçta siler.
- **Tahtalar:** Şeffaf, beyaz, kara, kareli, çizgili. Her tahtanın kendi sayfaları vardır.
- **Sunum:** Spot ışığı (boyutu tekerlekle değişir) ve sürüklenebilir perde.
- Geri al / ileri al, sayfayı temizle, çizimleri gizle / göster.
- Ekran görüntüsü (Ctrl+S) ve çizimi PNG olarak kaydetme. Dosyalar `~/Resimler/Abdi Kalem` klasörüne gider.
- Araç çubuğu tutamağından sürüklenir, ⌄ ile küçük kalem balonuna dönüşür.

Tüm kısayollar için çizim modunda **F1**'e basın.

## Dosyalar

- Ayarlar: `~/.config/abdi-kalem/ayarlar.json`
- Çizimler (otomatik kaydedilir, açılışta geri yüklenir): `~/.local/share/abdi-kalem/oturum.json`
- Hata günlüğü: `~/.local/share/abdi-kalem/hata.log`

## Komut satırı

`abdi-kalem [--gecis | --ciz | --fare | --goster | --arka-plan | --kapat]`

Bozuk bir oturum dosyası uygulamayı çökertmez. Okunamayan öğeler atlanır ve dosyanın bir kopyası
`oturum.bozuk-<tarih>.json` adıyla saklanır.

## Proje yapısı

| Dosya | Görevi |
|---|---|
| `abdi_kalem/app.py` | Komut satırı, tek örnek kilidi (`flock`), komut soketi |
| `abdi_kalem/canvas.py` | Tam ekran katman: çizim/fare modu, araç olayları, belge komutları |
| `abdi_kalem/tools.py` | Araç tablosu: kısayol, simge, kalınlık, imleç (tek kaynak) |
| `abdi_kalem/model.py` | Çizim öğeleri, sayfalar, geri al, oturum kaydı ve doğrulama |
| `abdi_kalem/render.py` | Öğeleri ve tahtaları çizme, silgi isabet testi |
| `abdi_kalem/overlays.py` | Lazer izi, spot ışığı, perde, bildirimler |
| `abdi_kalem/capture.py` | Ekran görüntüsü (spectacle) ve PNG kaydı |
| `abdi_kalem/toolbar.py` / `panels.py` / `widgets.py` | Araç çubuğu, açılır paneller, ortak düğmeler |
| `abdi_kalem/recognize.py` | Akıllı kalem şekil tanıma (Qt'siz) |
| `abdi_kalem/geometry.py` | Parça silgi ve şekil hesapları (Qt'siz) |
| `abdi_kalem/layershell.py` | KDE layer-shell-qt için ctypes köprüsü |
| `abdi_kalem/settings.py` / `theme.py` | Doğrulanan ayarlar, renkler ve stil |

Yeni bir araç eklemek için `tools.py`'ye bir satır ve `icons.py`'ye bir simge ekleyin; çizim
davranışını da `canvas.py` içinde yazın. Araç çubuğu, klavye kısayolu ve yardım metni tablodan üretilir.

## Testler

Testler Qt'nin ekransız modunda ve geçici klasörlerde çalışır. Ekranınıza, ayarlarınıza ve
çizimlerinize dokunmazlar.

```sh
python3 -m unittest discover -s tests -t .
```

## Lisans

MIT – ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.
