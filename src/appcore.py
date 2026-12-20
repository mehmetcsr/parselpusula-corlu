"""Uygulamanin arayuzden bagimsiz mantigi: veri dogrulama, yeniden egitim, etiketleme.
Hicbir harici API cagrilmaz; her sey yerel katmanlar ve modelle calisir."""
from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src import modeling as M  # noqa: E402
from src.geo import FeatureEngine, listing_features, lonlat_to_xy  # noqa: E402
from src.gridmap import Grid, generate_all  # noqa: E402


# ------------------------------------------------------------------ yollar
def active_dir() -> Path:
    return C.RUNTIME_DIR if (C.RUNTIME_DIR / "registry.json").exists() else C.MODEL_DIR


def maps_dir() -> Path:
    d = C.RUNTIME_DIR / "maps"
    return d if (C.RUNTIME_DIR / "registry.json").exists() and (d / "map_metadata.json").exists() else C.MAP_DIR


def current_dataset() -> pd.DataFrame:
    p = C.RUNTIME_DIR / "regression_dataset.csv"
    if (C.RUNTIME_DIR / "registry.json").exists() and p.exists():
        return pd.read_csv(p)
    return pd.read_csv(C.PUBLIC_DIR / "regression_dataset.csv")


def reset_runtime():
    if C.RUNTIME_DIR.exists():
        for p in C.RUNTIME_DIR.iterdir():
            shutil.rmtree(p) if p.is_dir() else p.unlink()


# ------------------------------------------------------------------ etiket
def price_label(asked_unit: float, pred_unit: float, tol: float = C.PRICE_TOLERANCE):
    """Istenen birim fiyati tahminle karsilastirir. Donus: (etiket, fark_orani)."""
    diff = asked_unit / pred_unit - 1.0
    if diff < -tol:
        return "Ucuz", diff
    if diff > tol:
        return "Pahalı", diff
    return "Makul", diff


# ------------------------------------------------------------------ sablon
def template_csv() -> bytes:
    ex = pd.DataFrame([
        [41.1600, 27.8100, 850, 1275000, "Konut", 0.40, 2, "Müstakil Parsel", "2026-12-01"],
        [41.1900, 27.8600, 3200, 480000, "Tarım", 0.05, 0, "Hisseli Tapu", "2026-12-03"],
    ], columns=C.UPLOAD_COLUMNS)
    return ex.to_csv(index=False).encode("utf-8-sig")


# ------------------------------------------------------------------ dogrulama
def read_upload(name: str, data: bytes) -> pd.DataFrame:
    lname = name.lower()
    if lname.endswith((".geojson", ".json")):
        gdf = gpd.read_file(io.BytesIO(data))
        if gdf.crs is not None and gdf.crs.to_string() != C.CRS_GEO:
            gdf = gdf.to_crs(C.CRS_GEO)
        gdf = gdf[gdf.geometry.notna() & (gdf.geometry.geom_type == "Point")].copy()
        gdf["longitude"] = gdf.geometry.x
        gdf["latitude"] = gdf.geometry.y
        return pd.DataFrame(gdf.drop(columns="geometry"))
    text = data.decode("utf-8-sig", errors="replace")
    sep = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
    return pd.read_csv(io.StringIO(text), sep=sep)


def validate_upload(df: pd.DataFrame, eng: FeatureEngine):
    """Donus: (temiz_df, hatalar[list[str]], uyarilar[list[str]])."""
    errors, warns = [], []
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    miss = [c for c in C.UPLOAD_REQUIRED if c not in df.columns]
    if miss:
        errors.append(f"Zorunlu sütun(lar) eksik: {', '.join(miss)}. Şablon sütunları: {', '.join(C.UPLOAD_COLUMNS)}")
        return df.iloc[0:0], errors, warns
    if len(df) == 0:
        return df, ["Dosyada hiç satır yok."], warns
    if len(df) > 5000:
        return df.iloc[0:0], ["En fazla 5000 satır yüklenebilir."], warns
    for c in ("latitude", "longitude", "m2", "fiyat_tl", "kaks_emsal", "gabari"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ".", regex=False).str.strip(), errors="coerce")
    ok = pd.Series(True, index=df.index)
    line = lambda i: int(i) + 2  # excel satir no (baslik=1)

    def flag(mask, msg):
        nonlocal ok
        for i in df.index[mask & ok]:
            errors.append(f"Satır {line(i)}: {msg}")
        ok &= ~mask

    flag(df["latitude"].isna() | df["longitude"].isna(), "latitude/longitude sayısal değil veya boş.")
    flag((df["latitude"] < 35) | (df["latitude"] > 43) | (df["longitude"] < 25) | (df["longitude"] > 45),
         "koordinat Türkiye sınırları dışında (enlem 35-43, boylam 25-45; enlem/boylamı ters yazmış olabilirsiniz).")
    flag(df["m2"].isna() | (df["m2"] <= 0), "m2 sayısal ve > 0 olmalı.")
    flag(df["fiyat_tl"].isna() | (df["fiyat_tl"] <= 0), "fiyat_tl sayısal ve > 0 olmalı.")
    flag(df["imar_durumu"].isna() | (df["imar_durumu"].astype(str).str.strip() == ""), "imar_durumu boş.")
    sane = ok & (df["fiyat_tl"] / df["m2"]).between(1, 2_000_000)
    flag(ok & ~sane, "birim fiyat (fiyat_tl/m2) 1 - 2.000.000 TL/m² aralığı dışında; birimleri kontrol edin.")
    if ok.any():
        inside = pd.Series(False, index=df.index)
        inside[ok] = eng.inside_area(df.loc[ok, "longitude"].values, df.loc[ok, "latitude"].values)
        flag(ok & ~inside, f"nokta çalışma alanı ({C.STUDY_AREA_NAME}) dışında; model yalnızca bu alan için eğitildi.")
    errors.sort(key=lambda e: int(e.split(":")[0].split()[1]) if e.startswith("Satır") else 0)
    clean = df[ok].copy()
    if len(clean):
        unrec = clean["imar_durumu"].astype(str).map(lambda v: C.normalize_imar(v) == "Diğer" and "diger" not in C._ascii(v))
        if unrec.any():
            warns.append(f"{int(unrec.sum())} satırda imar durumu tanınmadı, 'Diğer' sayıldı. Tanınan sınıflar: " + ", ".join(C.IMAR_CLASSES))
        if "ilan_tarihi" not in clean.columns:
            clean["ilan_tarihi"] = ""
    return clean, errors, warns


# ------------------------------------------------------------------ yeniden egitim
def build_new_rows(clean: pd.DataFrame, eng: FeatureEngine, medians: pd.Series, prefix: str) -> pd.DataFrame:
    for c in ("kaks_emsal", "gabari", "tapu_durumu"):
        if c not in clean.columns:
            clean[c] = np.nan if c != "tapu_durumu" else "Diğer"
    x, y = lonlat_to_xy(clean["longitude"].values, clean["latitude"].values)
    lf = listing_features(clean)
    gf = eng.geo_features_xy(x, y)
    for col in C.GEO_FEATURES:   # kullanici ozniteligi verdiyse onu kullan
        if col in clean.columns:
            v = pd.to_numeric(clean[col], errors="coerce").values
            gf[col] = np.where(np.isfinite(v), v, gf[col].values)
    gf = gf.fillna(medians)
    out = pd.concat([
        pd.DataFrame({"parsel_id": [f"{prefix}{i + 1:03d}" for i in range(len(clean))]}),
        clean[["ilan_tarihi"]].reset_index(drop=True),
        clean[["latitude", "longitude"]].reset_index(drop=True),
        pd.DataFrame({"x": x.round(2), "y": y.round(2)}),
        pd.DataFrame({"imar_durumu": clean["imar_durumu"].map(C.normalize_imar).values}),
        clean[["fiyat_tl"]].reset_index(drop=True),
        pd.DataFrame({C.TARGET: (clean["fiyat_tl"] / clean["m2"]).values}),
        lf.reset_index(drop=True), gf.reset_index(drop=True),
    ], axis=1)
    return out


def retrain(new_rows: pd.DataFrame, eng: FeatureEngine, log=print) -> dict:
    """Yuklenen ilanlarla modeli yeniden egitir, yeni surum kaydeder, haritalari yeniler."""
    bundle_old, entry_old = M.load_bundle(active_dir())
    base = current_dataset()
    # onceki surum ilk kez runtime'a tasiniyorsa gecmisi kopyala
    if not (C.RUNTIME_DIR / "registry.json").exists():
        C.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
        for f in C.MODEL_DIR.glob("*"):
            if f.suffix in (".joblib", ".json"):
                shutil.copy(f, C.RUNTIME_DIR / f.name)

    # 1) eski model yeni ilanlari hic gormeden ne kadar basarili?
    old_on_new = None
    if len(new_rows) >= 3:
        p = M.predict_unit(bundle_old, new_rows)
        old_on_new = M.metrics(new_rows[C.TARGET].values, p)
        old_on_new["n"] = int(len(new_rows))

    combined = pd.concat([base, new_rows], ignore_index=True)
    log(f"Birlesik veri: {len(combined)} ilan ({len(new_rows)} yeni)")
    res = M.run_experiment(combined, tune_models=False, fixed_params=bundle_old.get("all_params"), log=log)
    best = res["best_name"]
    row = res["table"][res["table"].Model == best].iloc[0]
    bundle = M.make_bundle(res, combined)
    entry = {"model": best, "n": int(len(combined)), "cv_r2": float(row["CV R2 (ayarli)"]), "cv_rmse": float(row["CV RMSE (ayarli)"]),
             "test_r2": float(row["Test R2"]), "test_rmse": float(row["Test RMSE"]),
             "veri": f"+{len(new_rows)} yeni ilan (önceki sürüm {entry_old['version']})", "demo": bool(entry_old.get("demo", False))}
    version, entry = M.save_version(bundle, entry, C.RUNTIME_DIR)
    combined.to_csv(C.RUNTIME_DIR / "regression_dataset.csv", index=False, encoding="utf-8-sig")
    combined.to_csv(C.RUNTIME_DIR / f"dataset_{version}.csv", index=False, encoding="utf-8-sig")
    res["table"].round(4).to_csv(C.RUNTIME_DIR / f"comparison_{version}.csv", index=False, encoding="utf-8-sig")
    bundle_new, _ = M.load_bundle(C.RUNTIME_DIR)
    generate_all(bundle_new, eng, C.RUNTIME_DIR / "maps", log=log)
    return {"version": version, "entry": entry, "before": entry_old, "old_on_new": old_on_new, "table": res["table"]}
