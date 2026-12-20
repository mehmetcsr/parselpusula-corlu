# Veri Sozlugu

Calisma alani: Çorlu (Tekirdağ). Koordinat sistemi: EPSG:4326 (enlem/boylam), EPSG:32635 (x, y).
Toplam parsel: 300. Modelde kullanilan oznitelik sayisi: 27.

Uzaktan algilama oznitelikleri her nokta icin yaricapi 300 m olan dairenin ortalamasidir.
Mesafeler EPSG:32635'da, en yakin objeye (cizgi/poligonlarda 25 m araliklarla yogunlastirilmis kose noktalarina) hesaplanir.

| Sutun | Aciklama | Birim | Kaynak / Tarih / Cozunurluk |
|---|---|---|---|
| parsel_id | Parsel/ilan kimligi (anonim; gercek Ilan No ozel ekte) | - | Proje |
| ilan_tarihi | Ilanin yayim tarihi | yyyy-aa-gg | Elle toplanan ilan |
| latitude / longitude | Parsel merkez noktasi | derece (EPSG:4326) | Ilan haritasi, elle isaretlendi |
| x / y | Projeksiyonlu koordinat | m (EPSG:32635) | latitude/longitude'dan donusturuldu |
| imar_durumu | Imar sinifi: Konut, Ticari, Sanayi, Turizm, Tarım, Diğer | kategori | Ilan |
| fiyat_tl | Ilandaki istenen fiyat | TL | Ilan |
| unit_tl_m2 | HEDEF (etiket): fiyat_tl / m2 | TL/m2 | Hesaplandi |
| area_m2 | Parsel alani | m2 | Ilan |
| emsal | KAKS (emsal); bos ise 0 | oran | Ilan |
| gabari | Yapi yuksekligi siniri (kat); bos ise 0 | kat | Ilan |
| tapu_must | Tapu durumu mustakil parsel ise 1, hisseli/diger ise 0 | 0/1 | Ilan |
| imar_konut ... imar_diger | Imar sinifi icin 0/1 gostergeler (6 sutun: konut, tic, san, tur, tarim, diger) | 0/1 | Ilan |
| ndvi | Bitki ortu indeksi, nokta cevresi 300 m yaricapli daire ortalamasi | -1..1 | Sentinel-2 SR Harmonized (GEE), 10 m, 2026-05-01 / 2026-09-30 medyan bilesik (32 goruntu) |
| ndbi | Yapilasma indeksi (SWIR-NIR)/(SWIR+NIR) | -1..1 | Sentinel-2 SR Harmonized, 10-20 m, 2026-05-01 / 2026-09-30 medyan bilesik (32 goruntu) |
| mndwi | Degistirilmis su indeksi (Yesil-SWIR)/(Yesil+SWIR) | -1..1 | Sentinel-2 SR Harmonized, 10-20 m, 2026-05-01 / 2026-09-30 medyan bilesik (32 goruntu) |
| viirs | Gece isiklari (ortalama radyans) | nW/cm2/sr | NOAA VIIRS DNB aylik, ~500 m, 2025-01-01 / 2025-12-31 medyan |
| elev_m | Yukseklik | m | USGS SRTM GL1 v003, 30 m, 2000 |
| slope_deg | Egim | derece | SRTM'den turetildi, 30 m |
| built_shr | ESA WorldCover yapilasmis alan payi | 0..1 | ESA WorldCover v200 (10 m, 2021), 30 m'ye ortalandi |
| crop_shr | ESA WorldCover tarim alani payi | 0..1 | ESA WorldCover v200 (10 m, 2021), 30 m'ye ortalandi |
| built_chg | Yapilasma degisimi (yakin donem - 2018 'built' olasiligi) | olasilik farki | Google Dynamic World v1 (10 m), 30 m'ye ortalandi |
| d_center | Ilce merkezine en kisa mesafe | m | OpenStreetMap (place=town), indirme: 2026-12-18 |
| d_mainroad | Ana yola (otoyol/trunk/primary/secondary) mesafe | m | OpenStreetMap, 2026-12-18 |
| d_transit | En yakin toplu tasima duragi/istasyonu | m | OpenStreetMap, 2026-12-18 |
| d_school | En yakin okul/universite | m | OpenStreetMap, 2026-12-18 |
| d_hospital | En yakin hastane/klinik | m | OpenStreetMap, 2026-12-18 |
| d_park | En yakin park/bahce | m | OpenStreetMap, 2026-12-18 |
| d_river | En yakin nehir/dere/kanal | m | OpenStreetMap, 2026-12-18 |
| d_industry | En yakin sanayi alanina / OSB'ye mesafe | m | OpenStreetMap, 2026-12-18 |

Ham ilan metinleri, URL'ler, Ilan No, satici bilgisi bu depoda YOKTUR (kurs kurali).
SHP dosyasinda sutun adlari 10 karakterle sinirlidir: ilan_tarihi -> ilan_tar, imar_durumu -> imar_dur.
