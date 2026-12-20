# İlan Toplama Rehberi (elle, 3 kişi)

Hoca kuralları: **elle topla, bot/otomatik araç YOK**, sitenin kullanım koşullarına uy, satıcı adı ve telefon KAYDETME, her ilanın URL'sini sakla.

## Hedef
- Çalışma alanı: **Çorlu** ilçesi (Tekirdağ).
- En az **300** "Satılık Arsa/Tarla" ilanı, kısa sürede (örn. 2 ay içinde) yayımlanmış.
- Üç kişi: her biri ~100 ilan (mahalle/bölge paylaşın, aynı ilanı iki kez girmeyin).

## Dosya
`data/templates/listings_template.csv` şablonunu **`data/raw/listings.csv`** olarak kopyalayıp doldurun (Excel'de açıp "CSV UTF-8" kaydedin). Örnek 2 satırı silin.

| Sütun | Ne yazılır |
|---|---|
| ilan_no | İlanın numarası (sitedeki) |
| ilan_tarihi | İlan yayın tarihi (yyyy-aa-gg) |
| url | İlan bağlantısı |
| toplama_tarihi | Sizin kaydettiğiniz gün |
| mahalle | Mahalle/köy (isteğe bağlı bilgi) |
| imar_durumu | Konut, Ticari, Sanayi, Turizm, Tarım (tarla, bağ-bahçe, imarsız), Diğer. Serbest metin de olur (ör. "Konut İmarlı") |
| m2 | Alan |
| fiyat_tl | Toplam fiyat (TL) |
| kaks_emsal | Emsal; yoksa boş |
| gabari | Kat sınırı; yoksa boş |
| tapu_durumu | Müstakil Parsel / Hisseli Tapu / Diğer |
| kimden | Sahibinden / Emlak Ofisinden / Banka/Kurum |
| latitude, longitude | Parselin merkez koordinatı (aşağıya bakın) |

## Koordinat nasıl bulunur?
1. İlan sayfasındaki harita konumuna bakın; Google Maps/Haritalar'da o noktaya sağ tıklayın, çıkan "41.1590, 27.8000" değerini kopyalayın (önce enlem, sonra boylam).
2. Konum yalnızca mahalle düzeyinde veriliyorsa ilan fotoğraf/tarif üzerinden en iyi tahmini yapın; emin olmadığınız ilanı **eklemeyin**.
3. Koordinat ondalık nokta ile yazılır (41.1590). Enlem 41 civarı, boylam 27-28 civarı olmalıdır (ters yazmayın).

## Kalite kontrol
- Aynı ilan tekrar girilmesin (ilan_no benzersiz).
- Fiyat ve m² doğru sütunda mı? Birim fiyat (fiyat/m²) saçma çıkıyorsa kontrol edin.
- Toplanan ilanlar tek bir kısa dönemde yayımlanmış olsun; tarihleri raporda belirtilecek.
- `python scripts/03_build_dataset.py` hatalı satırları ve aşırı uç fiyatları raporlar.
