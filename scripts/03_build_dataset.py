        ("fiyat_tl", "Ilandaki istenen fiyat", "TL", "Ilan"),
        ("unit_tl_m2", "HEDEF (etiket): fiyat_tl / m2", "TL/m2", "Hesaplandi"),
        ("area_m2", "Parsel alani", "m2", "Ilan"),
        ("emsal", "KAKS (emsal); bos ise 0", "oran", "Ilan"),
        ("gabari", "Yapi yuksekligi siniri (kat); bos ise 0", "kat", "Ilan"),
        ("tapu_must", "Tapu durumu mustakil parsel ise 1, hisseli/diger ise 0", "0/1", "Ilan"),
        ("imar_konut ... imar_diger", "Imar sinifi icin 0/1 gostergeler (6 sutun: konut, tic, san, tur, tarim, diger)", "0/1", "Ilan"),
        ("ndvi", f"Bitki ortu indeksi, nokta cevresi {b} m yaricapli daire ortalamasi", "-1..1", f"Sentinel-2 SR Harmonized (GEE), 10 m, {s2}"),
        ("ndbi", "Yapilasma indeksi (SWIR-NIR)/(SWIR+NIR)", "-1..1", f"Sentinel-2 SR Harmonized, 10-20 m, {s2}"),
        ("mndwi", "Degistirilmis su indeksi (Yesil-SWIR)/(Yesil+SWIR)", "-1..1", f"Sentinel-2 SR Harmonized, 10-20 m, {s2}"),
        ("viirs", "Gece isiklari (ortalama radyans)", "nW/cm2/sr", f"NOAA VIIRS DNB aylik, ~500 m, {vi}"),
        ("elev_m", "Yukseklik", "m", "USGS SRTM GL1 v003, 30 m, 2000"),
        ("slope_deg", "Egim", "derece", "SRTM'den turetildi, 30 m"),
        ("built_shr", "ESA WorldCover yapilasmis alan payi", "0..1", "ESA WorldCover v200 (10 m, 2021), 30 m'ye ortalandi"),
        ("crop_shr", "ESA WorldCover tarim alani payi", "0..1", "ESA WorldCover v200 (10 m, 2021), 30 m'ye ortalandi"),
        ("built_chg", "Yapilasma degisimi (yakin donem - 2018 'built' olasiligi)", "olasilik farki", "Google Dynamic World v1 (10 m), 30 m'ye ortalandi"),
        ("d_center", "Ilce merkezine en kisa mesafe", "m", f"OpenStreetMap (place=town), indirme: {osm_date}"),
        ("d_mainroad", "Ana yola (otoyol/trunk/primary/secondary) mesafe", "m", f"OpenStreetMap, {osm_date}"),
        ("d_transit", "En yakin toplu tasima duragi/istasyonu", "m", f"OpenStreetMap, {osm_date}"),
        ("d_school", "En yakin okul/universite", "m", f"OpenStreetMap, {osm_date}"),
        ("d_hospital", "En yakin hastane/klinik", "m", f"OpenStreetMap, {osm_date}"),
        ("d_park", "En yakin park/bahce", "m", f"OpenStreetMap, {osm_date}"),
        ("d_river", "En yakin nehir/dere/kanal", "m", f"OpenStreetMap, {osm_date}"),
        ("d_industry", "En yakin sanayi alanina / OSB'ye mesafe", "m", f"OpenStreetMap, {osm_date}"),
    ]
    md = ["# Veri Sozlugu", "", f"Calisma alani: {C.STUDY_AREA_NAME} ({C.PROVINCE_NAME}). Koordinat sistemi: {C.CRS_GEO} (enlem/boylam), {C.CRS_PROJ} (x, y).",
          f"Toplam parsel: {len(pub)}. Modelde kullanilan oznitelik sayisi: {len(C.MODEL_FEATURES)}.", "",
          "Uzaktan algilama oznitelikleri her nokta icin yaricapi " + str(b) + " m olan dairenin ortalamasidir.",
          f"Mesafeler {C.CRS_PROJ}'da, en yakin objeye (cizgi/poligonlarda 25 m araliklarla yogunlastirilmis kose noktalarina) hesaplanir.", "",
          "| Sutun | Aciklama | Birim | Kaynak / Tarih / Cozunurluk |", "|---|---|---|---|"]
    md += [f"| {a} | {b_} | {c} | {d} |" for a, b_, c, d in rows]
    md += ["", "Ham ilan metinleri, URL'ler, Ilan No, satici bilgisi bu depoda YOKTUR (kurs kurali).",
           "SHP dosyasinda sutun adlari 10 karakterle sinirlidir: ilan_tarihi -> ilan_tar, imar_durumu -> imar_dur."]
    (C.PUBLIC_DIR / "data_dictionary.md").write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
