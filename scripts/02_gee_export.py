"""2. adim: Google Earth Engine'den uzaktan algilama rasterlarini indir (HAZIRLIK ASAMASI; uygulama GEE'ye baglanmaz).

Onkosul (bir kez):
  1) https://earthengine.google.com adresinde GEE'ye kayit (egitim/akademik kullanim ucretsiz) ve bir Google Cloud projesi
  2) .venv\\Scripts\\python -c "import ee; ee.Authenticate()"   (tarayicida giris)
Calistirma:
  .venv\\Scripts\\python scripts\\02_gee_export.py --project PROJE_ID
Ciktilar:
  data/layers/rasters/gee_stack.tif       (9 bant, 30 m, EPSG:32636; sira: config.RASTER_BANDS)
  data/layers/rasters/gee_metadata.json   (tarih araliklari)
  outputs/figures/sentinel2_rgb.png + sentinel2_info.json (RGB gorsel ve goruntu TARIHI)
GEE kullanilamiyorsa alternatif: gee/gee_code_editor.js (Code Editor'de calistirip Drive'dan indirin).
"""
import argparse
import io
import json
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import requests
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src.geo import grid_spec  # noqa: E402

C.utf8_stdout()
C.ensure_dirs()
NODATA = -9999.0
TILE = 600  # piksel; 600x600x9x4 B = ~13 MB (< 32 MB limit)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True, help="Google Cloud proje kimligi (GEE etkin)")
    ap.add_argument("--start", default="2026-05-01", help="Sentinel-2 baslangic")
    ap.add_argument("--end", default="2026-09-30", help="Sentinel-2 bitis (bitki ortusu icin yaz donemi)")
    ap.add_argument("--viirs-start", default="2025-01-01")
    ap.add_argument("--viirs-end", default="2025-12-31")
    ap.add_argument("--baseline-year", default="2018", help="yapilasma degisimi icin eski donem yili")
    a = ap.parse_args()

    import ee
    try:
        ee.Initialize(project=a.project)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=a.project)

    g = grid_spec()
    x0, y1, w, h, res, crs = g["x0"], g["y1"], g["w"], g["h"], g["res"], g["crs"]
    transform_all = [res, 0, x0, 0, -res, y1]
    import geopandas as gpd
    bnd = gpd.read_file(C.STUDY_AREA_GPKG, layer="boundary").to_crs(C.CRS_GEO)
    minx, miny, maxx, maxy = bnd.total_bounds
    region = ee.Geometry.Rectangle([minx - 0.01, miny - 0.01, maxx + 0.01, maxy + 0.01])

    # ---------------- Sentinel-2 (indeksler)
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region)
          .filterDate(a.start, a.end).filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 30)))
    n_s2 = s2.size().getInfo()
    if n_s2 == 0:
        sys.exit("Sentinel-2 goruntusu bulunamadi; tarih araligini degistirin.")
    print("Sentinel-2 goruntu sayisi:", n_s2)

    def mask(img):
        scl = img.select("SCL")
        ok = scl.neq(3).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10)).And(scl.neq(11))
        return img.updateMask(ok)

    proj10 = s2.first().select("B8").projection()
    comp = s2.map(mask).median().setDefaultProjection(proj10)
    ndvi = comp.normalizedDifference(["B8", "B4"]).rename("ndvi")
    ndbi = comp.normalizedDifference(["B11", "B8"]).rename("ndbi")
    mndwi = comp.normalizedDifference(["B3", "B11"]).rename("mndwi")

    def to30(img, proj):
        """10 m veriyi 30 m'ye ortalama ile indirger."""
        return (img.setDefaultProjection(proj).reduceResolution(ee.Reducer.mean(), bestEffort=True, maxPixels=1024)
                .reproject(crs=crs, crsTransform=transform_all))

    s2_30 = to30(ee.Image.cat([ndvi, ndbi, mndwi]), proj10)

    # ---------------- VIIRS gece isiklari
    viirs_c = (ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG").filterDate(a.viirs_start, a.viirs_end).select("avg_rad"))
    viirs = viirs_c.median().setDefaultProjection(viirs_c.first().projection()).resample("bilinear").rename("viirs")

    # ---------------- Yukseklik ve egim (SRTM 30 m)
    srtm = ee.Image("USGS/SRTMGL1_003")
    elev = srtm.select("elevation").rename("elev")
    slope = ee.Terrain.slope(srtm).rename("slope")

    # ---------------- ESA WorldCover (yapilasma ve tarim payi)
    wc = ee.ImageCollection("ESA/WorldCover/v200").first().select("Map")
    wproj = wc.projection()
    built = to30(wc.eq(50).toFloat().rename("built"), wproj)
    crop = to30(wc.eq(40).toFloat().rename("crop"), wproj)

    # ---------------- Yapilasma degisimi (Dynamic World 'built' olasiligi: yakin donem - eski donem)
    dw = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterBounds(region).select("built")
    mm_a, mm_b = a.start[5:], a.end[5:]
    y_new = a.start[:4]
    recent = dw.filterDate(a.start, a.end).mean()
    base = dw.filterDate(f"{a.baseline_year}-{mm_a}", f"{a.baseline_year}-{mm_b}").mean()
    dproj = dw.first().projection()
    chg = to30((recent.subtract(base)).rename("builtchg"), dproj)

    stack = (ee.Image.cat([s2_30, viirs, elev, slope, built, crop, chg])
             .select(C.RASTER_BANDS).toFloat().unmask(NODATA))

    # ---------------- Parcali indirme
    out = np.full((len(C.RASTER_BANDS), h, w), NODATA, dtype="float32")
    tiles = [(r, c) for r in range(0, h, TILE) for c in range(0, w, TILE)]
    for i, (r, c) in enumerate(tiles, 1):
        th, tw = min(TILE, h - r), min(TILE, w - c)
        tf = [res, 0, x0 + c * res, 0, -res, y1 - r * res]
        for attempt in range(4):
            try:
                url = stack.getDownloadURL({"format": "GEO_TIFF", "crs": crs, "crs_transform": tf, "dimensions": [tw, th]})
                data = requests.get(url, timeout=600)
                data.raise_for_status()
                with MemoryFile(data.content) as mf, mf.open() as ds:
                    out[:, r:r + th, c:c + tw] = ds.read().astype("float32")
                break
            except Exception as e:  # noqa: BLE001
                print(f"  parca {i}/{len(tiles)} hata ({e}); yeniden deneniyor")
                time.sleep(10 * (attempt + 1))
        else:
            sys.exit(f"Parca {i} indirilemedi.")
        print(f"parca {i}/{len(tiles)} tamam")

    with rasterio.open(C.STACK_TIF, "w", driver="GTiff", height=h, width=w, count=len(C.RASTER_BANDS), dtype="float32",
                       crs=crs, transform=from_origin(x0, y1, res, res), nodata=NODATA, compress="deflate", predictor=3, tiled=True) as dst:
        dst.write(out)
        for k, b in enumerate(C.RASTER_BANDS, 1):
            dst.set_band_description(k, b)
    print("Yazildi:", C.STACK_TIF)

    # ---------------- Sentinel-2 RGB (tek tarihli en az bulutlu gorsel) ve tarihleri belgele
    times = s2.aggregate_array("system:time_start").getInfo()
    clouds = s2.aggregate_array("CLOUDY_PIXEL_PERCENTAGE").getInfo()
    by_day = defaultdict(list)
    for t, cl in zip(times, clouds):
        by_day[datetime.utcfromtimestamp(t / 1000).strftime("%Y-%m-%d")].append(cl)
    maxn = max(len(v) for v in by_day.values())
    best = min((d for d, v in by_day.items() if len(v) == maxn), key=lambda d: np.mean(by_day[d]))
    d0 = datetime.strptime(best, "%Y-%m-%d")
    day = s2.filterDate(best, (d0 + timedelta(days=1)).strftime("%Y-%m-%d")).mosaic()
    url = day.select(["B4", "B3", "B2"]).visualize(min=0, max=3000).getThumbURL(
        {"region": region, "dimensions": 1600, "format": "png"})
    (C.FIG_DIR / "sentinel2_rgb.png").write_bytes(requests.get(url, timeout=300).content)
    info = {"goruntu_tarihi": best, "ortalama_bulut_yuzdesi": float(np.mean(by_day[best])), "kaynak": "COPERNICUS/S2_SR_HARMONIZED",
            "bounds_lonlat": [float(minx), float(miny), float(maxx), float(maxy)]}
    (C.FIG_DIR / "sentinel2_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    meta = {"sentinel2_tarih_araligi": f"{a.start} / {a.end} medyan bilesik ({n_s2} goruntu)",
            "viirs_tarih_araligi": f"{a.viirs_start} / {a.viirs_end} medyan",
            "yapilasma_degisimi": f"Dynamic World built: {a.start[:4]} yaz donemi - {a.baseline_year} yaz donemi",
            "rgb_goruntu_tarihi": best, "indirme_tarihi": str(date.today())}
    (C.RASTER_DIR / "gee_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("RGB goruntu tarihi:", best, "-> outputs/figures/sentinel2_rgb.png")
    if C.DEMO_FLAG.exists():
        print("\nGercek raster hazir. Gercek ilanlar da hazirsa data/DEMO_MODE dosyasini silin.")


if __name__ == "__main__":
    main()
