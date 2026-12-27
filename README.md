# Candy Crush Saga Karar Destek ve Hamle Tavsiye Uygulaması

Windows masaüstünde (tarayıcı veya emülatör penceresi üzerinde) çalışan, **hile, bellek müdahalesi veya otomatik tıklama içermeyen**, tamamen yerel görsel analize dayalı gerçek zamanlı **Candy Crush Saga** karar destek uygulaması.

## Özellikler
- **Görsel Analiz (`vision/`):**
  - `mss` ile düşük CPU maliyetli ROI ekran yakalama.
  - Histerezisli kare-fark stabilite kapısı (`StabilityGate`): şekerler düşerken veya patlarken asla hatalı okuma yapmaz.
  - Esnek `N×M` ızgara ve boşluk/delik tespiti (sadece 9×9 değil, düzensiz şekilli tahtaları destekler).
  - 3 katmanlı hibrit sınıflandırıcı: **TemplateBank** (asla min-max normalize edilmeyen ham `TM_CCOEFF_NORMED`) + **Lab/HSV** + **Sobel çizgi yön enerjisi**.
  - **Canlı Kalibrasyon:** Mini tahta önizlemesinde hatalı/düşük güvenli hücreye tıklayıp tek tıkla referans şablon kaydetme (`assets/user_templates/`).
- **Fizik ve Kombo Simülatörü (`engine/`):**
  - Yasal hamle üretimi (kilitli taş, krema, çikolata ve delik kurallarına %100 sadık).
  - Özel şeker oluşum önceliği (`COLOR_BOMB > WRAPPED > STRIPED`, 4'lüde takas eksenine göre yatay/dikey çizgili).
  - Özel + Özel kombolar: `S+S`, `S+W`, `W+W` (5×5 çift patlama), `C+N`, `C+S`, `C+W`, `C+C` ve Balık komboları.
  - Jöle, Krema, Çikolata (yayılma riski), Meyankökü Girdabı (ışın soğurma), Meyankökü Kilidi, Geri Sayımlı Bomba ve Malzeme indirme.
  - **Halüsinasyonsuz Yerçekimi:** Tahta dışından giren bilinmeyen taşlar rastgele renk uydurulmadan `UNKNOWN` olarak işaretlenir.
- **Stratejik Arama (`solver/`):**
  - 2–3 hamle ileriye bakan **Beam Search** (`beam_width=14`, `<150 ms` zaman bütçesi).
  - Normalize `[0, 1]` 5 alt skor bileşeni (Hedef, Kombo/Özel, Şelale, Engel, Kurulum).
  - Bölüm hedefi profilleri: Jöle, Malzeme, Şeker Siparişi, Engel/Çikolata, Genel Mod.
  - **Acil Bomba Önceliği** ve **Kombo Koruma Kuralı**.
  - Kısa, tek satırlık Türkçe taktik açıklama.
- **Titremesiz Overlay ve Kontrol Paneli (`ui/`):**
  - Click-through şeffaf katman (`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE`), tıklamalar tamamen oyuna geçer.
  - `#1` en iyi hamle + isteğe bağlı `#2`/`#3` alternatif oklar.
  - Global kısayollar: `F8` (Duraklat/Devam Et), `F9` (Tek Seferlik Analiz), `F10` (Overlay Göster/Gizle).
  - Performans kilidi: tahta hash'i ve hedef değişmedikçe çözücü tekrar çalıştırılmaz (boşta CPU neredeyse %0).

> Mimari analiz ve referans depo değerlendirmesi için [ARCHITECTURE_AND_ANALYSIS.md](ARCHITECTURE_AND_ANALYSIS.md) dosyasına bakın.

## Kurulum ve Çalıştırma (Windows)
En kolay yöntem olarak **`run.bat`** dosyasına çift tıklayın; ilk çalıştırmada `.venv` sanal ortamını otomatik oluşturup `requirements.txt` paketlerini kurar ve uygulamayı başlatır.

Manuel kurulum yapmak isterseniz:
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Tek bir ekran görüntüsünü çevrimdışı analiz edip debug çıktısı almak için:
```powershell
python app.py --image ekran.png --goal jelly --out debug_out.png
```

## İsteğe Bağlı Wiki Şablon Aktarımı (`wiki_export/`)
Cloudflare koruması nedeniyle Fandom verileri bulut ortamında indirilmemiştir. İsterseniz yerel bilgisayarınızda aşağıdaki betiği çalıştırıp güncel ikonları `wiki_export/images/` klasörüne aktarabilirsiniz (uygulama otomatik olarak algılar):
```powershell
pip install requests beautifulsoup4
python scripts/export_wiki_templates.py
```

## Testler
```powershell
pytest -v
```
*(Linux headless ortamda: `QT_QPA_PLATFORM=offscreen pytest -v`)*

## Güvenlik ve Adil Kullanım
Bu uygulama **salt danışma (advisory-only)** modunda çalışır; oyun belleğini okumaz, enjeksiyon yapmaz ve fare/klavye tıklaması göndermez.
