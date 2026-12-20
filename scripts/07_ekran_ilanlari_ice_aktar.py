"""Ekran goruntusunden elle okunan ilanlari (data/raw/ekran_okuma/*.csv) ilan dosyasina aktarir.

Girdi : data/raw/ekran_okuma/*.csv  (sutunlar: ilan_no, ilan_tarihi, mahalle, imar_durumu, m2, fiyat_tl)
Cikti : data/raw/listings_gercek.csv  (03_build_dataset.py bu dosyayi okur)

Liste gorunumunde parselin tam konumu yoktur; konum olarak MAHALLE MERKEZI kullanilir (OpenStreetMap,
Overpass). Bu kaba bir konumdur: tahminler mahalle duzeyinde dogrulukta olur. Dosyadaki
'konum_kaynagi' sutunu bunu isaretler. Tam konum bilinen ilanlar uygulamadaki "Ilan girisi" sayfasindan
haritaya tiklanarak eklenir; bu satirlar ayni dosyada korunur.
"""
import sys
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

C.utf8_stdout()
C.ensure_dirs()

IN_DIR = C.RAW_DIR / "ekran_okuma"
OUT = C.RAW_DIR / "listings_gercek.csv"
CENTERS = C.VECTOR_DIR / "mahalle_merkezleri.csv"
RAW_BASLIK = C.RAW_DIR / "baslik_bilgi.csv"
UA = {"User-Agent": "arsa-degerleme-ders-projesi/1.0 (akademik ders projesi)"}
ALIAS = {"seyh sinan": "seyhsinan"}


def key(name: str) -> str:
    t = C._ascii(name).replace(" mahallesi", "").replace(" mh.", "").strip()
    return ALIAS.get(t, t)


def fetch_centers():
    q = ('[out:json][timeout:180];rel["boundary"="administrative"]["name"="Çorlu"]["admin_level"="6"];map_to_area->.a;'
         'rel(area.a)["boundary"="administrative"]["admin_level"="8"];out center;')
    last = None
    for url in ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]:
        try:
            r = requests.post(url, data={"data": q}, headers=UA, timeout=240)
            if r.status_code == 200:
                rows = [{"mahalle": e["tags"]["name"], "latitude": e["center"]["lat"], "longitude": e["center"]["lon"]}
                        for e in r.json()["elements"] if "center" in e]
                return pd.DataFrame(rows)
            last = r.status_code
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"Mahalle merkezleri indirilemedi: {last}")


def main():
    if CENTERS.exists():
        cen = pd.read_csv(CENTERS)
    else:
        cen = fetch_centers()
        cen.to_csv(CENTERS, index=False, encoding="utf-8")
    cen["k"] = cen["mahalle"].map(key)
    lookup = cen.set_index("k")[["latitude", "longitude"]]

    files = sorted(IN_DIR.glob("*.csv"))
    if not files:
        sys.exit(f"{IN_DIR} icinde csv yok.")
    df = pd.concat([pd.read_csv(f, encoding="utf-8-sig") for f in files], ignore_index=True)
    df["ilan_no"] = df["ilan_no"].astype(str)
    n0 = len(df)
    df = df.drop_duplicates(subset=["ilan_no"]).copy()
    df["k"] = df["mahalle"].map(key)
    bilinmeyen = sorted(set(df["k"]) - set(lookup.index))
    if bilinmeyen:
        print("UYARI: konumu bulunamayan mahalleler (satirlar atlandi):", bilinmeyen)
    df = df[df["k"].isin(lookup.index)].copy()
    df["latitude"] = df["k"].map(lookup["latitude"]).round(6)
    df["longitude"] = df["k"].map(lookup["longitude"]).round(6)
    df["url"] = "https://www.sahibinden.com/ilan/emlak-arsa-satilik-" + df["ilan_no"].astype(str) + "/detay"
    df["toplama_tarihi"] = str(pd.Timestamp.today().date())
    # --- KAKS / gabari / tapu / kimden: once ilan basligindan okunanlar (data/raw/baslik_bilgi.csv)
    bi = pd.read_csv(RAW_BASLIK, encoding="utf-8-sig", dtype={"ilan_no": str}).drop_duplicates("ilan_no").set_index("ilan_no") \
        if RAW_BASLIK.exists() else pd.DataFrame(columns=["kaks_emsal", "gabari", "tapu_durumu", "kimden"])
    DETAY = C.RAW_DIR / "detay_bilgi.csv"
    dt = pd.read_csv(DETAY, encoding="utf-8-sig", dtype=str).drop_duplicates("ilan_no").set_index("ilan_no") if DETAY.exists() else pd.DataFrame()
    for c in ("kaks_emsal", "gabari", "tapu_durumu", "kimden"):
        v = df["ilan_no"].map(bi[c]) if c in bi.columns else pd.Series(index=df.index, dtype=object)
        has = v.notna() & (v.astype(str).str.strip() != "")
        kay = pd.Series("varsayilan", index=df.index)
        kay[has] = "baslik"
        if c in ("kaks_emsal", "gabari"):
            df[c] = v.where(has, "Belirtilmemiş")
            kay[~has] = "belirtilmemis"
        elif c == "tapu_durumu":
            df[c] = v.where(has, "Müstakil Parsel")   # GECICI TAHMIN: elle dogrulanana kadar
            kay[~has] = "tahmin"
        else:
            df[c] = v.where(has, "Sahibinden")        # GECICI VARSAYILAN: elle dogrulanana kadar
        if c in dt.columns:  # ilan detay sayfasindan dogrulananlar onceliklidir
            dv = df["ilan_no"].map(dt[c])
            isd = dv.notna() & (dv.astype(str).str.strip() != "")
            df[c] = dv.where(isd, df[c])
            kay[isd] = "detay"
        df[c + "_kaynak"] = kay
    df["konum_kaynagi"] = "mahalle_merkezi"
    cols = ["ilan_no", "ilan_tarihi", "url", "toplama_tarihi", "mahalle", "imar_durumu", "m2", "fiyat_tl",
            "kaks_emsal", "gabari", "tapu_durumu", "kimden", "latitude", "longitude", "konum_kaynagi"]
    new = df[cols]
    # doldurma kaynagi teslim CSV'sine yazilmaz; yalnizca kisisel kontrol icin ayri (gitignore'lu) dosya
    df[["ilan_no"] + [c + "_kaynak" for c in ("kaks_emsal", "gabari", "tapu_durumu", "kimden")]].to_csv(
        C.RAW_DIR / "doldurma_kaynak.csv", index=False, encoding="utf-8-sig")

    if OUT.exists():  # uygulamadan elle girilen (tam konumlu) satirlari koru
        old = pd.read_csv(OUT, encoding="utf-8-sig", dtype={"ilan_no": str})
        if "konum_kaynagi" not in old.columns:
            old["konum_kaynagi"] = "haritadan_tiklama"
        old = old[old["konum_kaynagi"] != "mahalle_merkezi"]
        new = new[~new["ilan_no"].isin(old["ilan_no"])]
        out = pd.concat([old.reindex(columns=cols), new], ignore_index=True)
    else:
        out = new
    out.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"Okunan satir: {n0}, tekrar silinen: {n0 - len(pd.concat([pd.read_csv(f, encoding='utf-8-sig') for f in files]).drop_duplicates('ilan_no'))}")
    print(f"Yazilan toplam ilan: {len(out)}  ->  {OUT}")
    print(out["imar_durumu"].value_counts().to_string())


if __name__ == "__main__":
    main()
