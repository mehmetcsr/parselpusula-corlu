"""3. adim: Ilanlari temizle, ozniteliklerini hesapla, mekansal regresyon veri setini yaz.

Girdi : data/raw/listings.csv  (elle toplanan ilanlar; sablon: data/templates/listings_template.csv)
Cikti : data/private/  -> ilan_no ve URL iceren TAM dosyalar (GitHub'a girmez; ozel rapor eki)
        data/public/   -> GitHub/Zenodo icin guvenli dosyalar (ilan no ve URL yok)
          value_points.gpkg, value_points.shp, value_points.csv, regression_dataset.csv, data_dictionary.md
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src.geo import FeatureEngine, listing_features, lonlat_to_xy  # noqa: E402

C.utf8_stdout()
C.ensure_dirs()
_G = C.RAW_DIR / "listings_gercek.csv"
RAW = _G if _G.exists() else C.RAW_DIR / "listings.csv"
if _G.exists() and C.DEMO_FLAG.exists():
    C.DEMO_FLAG.unlink()  # gercek ilan girildi: ornek veri isareti kalkar


def load_clean():
    if not RAW.exists():
        sys.exit(f"{RAW} yok. Sablonu doldurun (data/templates/listings_template.csv) veya deneme icin make_demo_data.py calistirin.")
    df = pd.read_csv(RAW, encoding="utf-8-sig")
    missing = [c for c in C.LISTING_COLUMNS if c not in df.columns]
    if missing:
        sys.exit(f"Eksik sutunlar: {missing}")
    n0 = len(df)
    log = {"ham_satir": n0}
    for c in ("m2", "fiyat_tl", "latitude", "longitude"):
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ".", regex=False), errors="coerce")
    df = df.dropna(subset=["m2", "fiyat_tl", "latitude", "longitude", "imar_durumu"])
    df = df[(df.m2 > 0) & (df.fiyat_tl > 0)]
    log["eksik_veya_gecersiz_cikarildi"] = n0 - len(df)
    before = len(df)
    df = df.drop_duplicates(subset=["ilan_no"])
    log["tekrar_ilan_cikarildi"] = before - len(df)
    df["unit_tl_m2"] = df["fiyat_tl"] / df["m2"]
    # asiri uc fiyatlar (log-IQR x3) ilan hatasi sayilir
    lg = np.log(df["unit_tl_m2"])
    q1, q3 = lg.quantile([0.25, 0.75])
    lo, hi = q1 - 3 * (q3 - q1), q3 + 3 * (q3 - q1)
    keep = (lg >= lo) & (lg <= hi)
    log["asiri_uc_fiyat_cikarildi"] = int((~keep).sum())
    df = df[keep].reset_index(drop=True)
    # teslim veri seti en fazla MAX_LISTINGS ilan: en az bilgisi olan Konut ilanlari (en kalabalik sinif) cikarilir
    fazla = len(df) - C.MAX_LISTINGS
    if fazla > 0:
        skor = 0
        kp = C.RAW_DIR / "doldurma_kaynak.csv"
        if kp.exists():
            kk = pd.read_csv(kp, encoding="utf-8-sig", dtype={"ilan_no": str}).set_index("ilan_no")
            for c in kk.columns:
                skor = skor + (df["ilan_no"].astype(str).map(kk[c]) .isin(["baslik", "detay"])).astype(int)
        if "konum_kaynagi" in df.columns:
            skor = skor + 5 * (df["konum_kaynagi"] == "haritadan_tiklama").astype(int)
        konut = df["imar_durumu"].map(C.normalize_imar) == "Konut"
        aday = pd.DataFrame({"skor": skor, "r": np.random.RandomState(C.RANDOM_STATE).rand(len(df))}, index=df.index)[konut]
        cik = aday.sort_values(["skor", "r"]).index[:fazla]
        df = df.drop(index=cik).reset_index(drop=True)
        log["bilgi_azligi_nedeniyle_cikarildi"] = int(fazla)
    return df, log


def main():
    df, log = load_clean()
    eng = FeatureEngine()
    inside = eng.inside_area(df["longitude"].values, df["latitude"].values)
    log["calisma_alani_disi_cikarildi"] = int((~inside).sum())
    df = df[inside].reset_index(drop=True)
    if len(df) < 30:
        sys.exit(f"Temizlikten sonra yalnizca {len(df)} ilan kaldi; en az 300 hedeflenir.")

    x, y = lonlat_to_xy(df["longitude"], df["latitude"])
    lf = listing_features(df)
    gf = eng.geo_features_xy(x, y)
    medians = gf.median(numeric_only=True)
    n_nan = int(gf.isna().any(axis=1).sum())
    gf = gf.fillna(medians)
    log["raster_disi_nokta_medyanla_dolduruldu"] = n_nan

    full = pd.concat([
        df[["ilan_no", "ilan_tarihi", "url", "toplama_tarihi", "mahalle", "imar_durumu", "tapu_durumu", "kimden"]]
        .assign(imar_durumu=df["imar_durumu"].map(C.normalize_imar),
                tapu_durumu=df["tapu_durumu"].map(C.normalize_tapu),
                kimden=df["kimden"].map(C.normalize_kimden)),
        df[["latitude", "longitude"]], pd.DataFrame({"x": x.round(2), "y": y.round(2)}),
        df[["fiyat_tl"]], df[[C.TARGET]], lf, gf,
    ], axis=1)
    full.insert(0, "parsel_id", [f"P{i:04d}" for i in range(1, len(full) + 1)])

    (C.PROCESSED_DIR / "feature_medians.json").write_text(json.dumps(medians.to_dict(), indent=2), encoding="utf-8")
    (C.PROCESSED_DIR / "cleaning_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- ozel (tam) dosyalar
    full.to_csv(C.PRIVATE_DIR / "regression_dataset_FULL.csv", index=False, encoding="utf-8-sig")
    save_points(full, C.PRIVATE_DIR, "value_points_FULL", shp_names={"ilan_tarihi": "ilan_tar", "imar_durumu": "imar_dur",
                                                                      "toplama_tarihi": "toplama", "tapu_durumu": "tapu_dur"})
    # ---------------- genel (guvenli) dosyalar
    pub_cols = (["parsel_id", "ilan_tarihi", "latitude", "longitude", "x", "y", "imar_durumu", "fiyat_tl", C.TARGET]
                + C.MODEL_FEATURES)
    pub = full[pub_cols].copy()
    pub.to_csv(C.PUBLIC_DIR / "regression_dataset.csv", index=False, encoding="utf-8-sig")
    pub.to_csv(C.PUBLIC_DIR / "value_points.csv", index=False, encoding="utf-8-sig")
    save_points(pub, C.PUBLIC_DIR, "value_points", shp_names={"ilan_tarihi": "ilan_tar", "imar_durumu": "imar_dur"})
    write_dictionary(pub)
    print("Temizlik ozeti:", json.dumps(log, ensure_ascii=False))
    print(f"Veri seti hazir: {len(pub)} parsel, {len(C.MODEL_FEATURES)} oznitelik.")
    print(pub[[C.TARGET]].describe().round(0).T.to_string())
    if C.DEMO_FLAG.exists():
        print("\nUYARI: DEMO_MODE acik - bu sonuclar SAHTE veriden uretildi.")


def save_points(df, folder, stem, shp_names):
    gdf = gpd.GeoDataFrame(df.copy(), geometry=gpd.points_from_xy(df["longitude"], df["latitude"]), crs=C.CRS_GEO)
    gdf.to_file(folder / f"{stem}.gpkg", layer="value_points", driver="GPKG")
    shp = gdf.rename(columns=shp_names)
    long = [c for c in shp.columns if len(c) > 10 and c != "geometry"]
    if long:
        shp = shp.rename(columns={c: c[:10] for c in long})
    shp.to_file(folder / f"{stem}.shp", encoding="utf-8")


def write_dictionary(pub):
    meta_p = C.RASTER_DIR / "gee_metadata.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
    s2 = meta.get("sentinel2_tarih_araligi", "(GEE betigi calistirilinca otomatik yazilir)")
    vi = meta.get("viirs_tarih_araligi", "(GEE betigi calistirilinca otomatik yazilir)")
    osm = C.VECTOR_DIR / "osm_metadata.json"
    osm_date = json.loads(osm.read_text(encoding="utf-8"))["indirme_tarihi"] if osm.exists() else "(OSM betigi calistirilinca yazilir)"
    b = C.BUFFER_M
    rows = [
        ("parsel_id", "Parsel/ilan kimligi (anonim; gercek Ilan No ozel ekte)", "-", "Proje"),
        ("ilan_tarihi", "Ilanin yayim tarihi", "yyyy-aa-gg", "Elle toplanan ilan"),
        ("latitude / longitude", "Parsel merkez noktasi", "derece (EPSG:4326)", "Ilan haritasi, elle isaretlendi"),
        ("x / y", "Projeksiyonlu koordinat", f"m ({C.CRS_PROJ})", "latitude/longitude'dan donusturuldu"),
        ("imar_durumu", "Imar sinifi: " + ", ".join(C.IMAR_CLASSES), "kategori", "Ilan"),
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
