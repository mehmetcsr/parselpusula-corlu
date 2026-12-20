"""30 m izgarada arazi degeri tahmini, fiyat endeksi (medyan = 100) ve harita ciktilari."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import shapely
import matplotlib
from matplotlib import colors

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src.geo import FeatureEngine, listing_features, xy_to_lonlat  # noqa: E402
from src.modeling import predict_unit  # noqa: E402


def parcel_frame(n: int, area_m2: float, imar: str, emsal: float, gabari: float, tapu_must: int = 1) -> pd.DataFrame:
    """Tek bir parsel tanimini n satira cogaltir (modelin ilan ozellikleri)."""
    raw = pd.DataFrame({"m2": [area_m2], "kaks_emsal": [emsal], "gabari": [gabari],
                        "tapu_durumu": ["Müstakil Parsel" if tapu_must else "Hisseli Tapu"], "imar_durumu": [imar]})
    lf = listing_features(raw)
    return pd.concat([lf] * n, ignore_index=True)


def predict_points(bundle, eng: FeatureEngine, lon, lat, parcels: pd.DataFrame, extra_lonlat=None) -> np.ndarray:
    """parcels: listing_features() cikisi (satir sayisi = nokta sayisi)."""
    geo = eng.geo_features(lon, lat, extra_lonlat)
    geo = geo.fillna(geo.median(numeric_only=True)).fillna(0)
    X = pd.concat([parcels.reset_index(drop=True), geo.reset_index(drop=True)], axis=1)
    return predict_unit(bundle, X)


class Grid:
    def __init__(self, eng: FeatureEngine):
        self.eng = eng
        rs = eng.rs
        xs, ys = rs.cell_centers()
        XX, YY = np.meshgrid(xs, ys)
        if eng.area is not None:
            mask = shapely.contains_xy(eng.area, XX.ravel(), YY.ravel()).reshape(XX.shape)
        else:
            mask = np.ones(XX.shape, bool)
        # ham raster tamamen bossa maskeleme
        mask &= np.isfinite(rs.smooth[0])
        self.mask = mask
        self.rows, self.cols = np.nonzero(mask)
        self.x = XX[mask]
        self.y = YY[mask]
        self.shape = mask.shape

    def predict(self, bundle, ref: dict, extra_lonlat=None, window=None) -> np.ndarray:
        """Tum izgara icin tahmin (h,w), maske disi NaN. window=(xmin,ymin,xmax,ymax) ile kisitlanabilir."""
        sel = np.ones(len(self.x), bool)
        if window is not None:
            sel = (self.x >= window[0]) & (self.x <= window[2]) & (self.y >= window[1]) & (self.y <= window[3])
        x, y = self.x[sel], self.y[sel]
        geo = self.eng.geo_features_xy(x, y, extra_lonlat)
        geo = geo.fillna(geo.median(numeric_only=True)).fillna(0)
        par = parcel_frame(len(x), ref["area_m2"], ref["imar"], ref["emsal"], ref["gabari"], ref.get("tapu_must", 1))
        X = pd.concat([par, geo.reset_index(drop=True)], axis=1)
        pred = predict_unit(bundle, X)
        out = np.full(self.shape, np.nan, dtype="float32")
        out[self.rows[sel], self.cols[sel]] = pred.astype("float32")
        return out


def _write_tif(path: Path, arr: np.ndarray, eng: FeatureEngine):
    rs = eng.rs
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1, dtype="float32",
                       crs=rs.crs, transform=rs.transform, nodata=np.nan, compress="deflate", predictor=3, tiled=True) as dst:
        dst.write(arr.astype("float32"), 1)


def _png(path: Path, arr: np.ndarray, cmap: str, vmin: float, vmax: float):
    from PIL import Image
    norm = colors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    rgba = matplotlib.colormaps[cmap](norm(np.nan_to_num(arr, nan=vmin)))
    rgba[..., 3] = np.where(np.isfinite(arr), 0.78, 0.0)
    Image.fromarray((rgba * 255).astype("uint8")).save(path, optimize=True)


def generate_all(bundle: dict, eng: FeatureEngine, out_dir: Path, grid: Grid | None = None, log=print) -> dict:
    """Tahmin rasteri, endeks rasteri, PNG katmanlari, bolge endeksi ve metadata uretir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    grid = grid or Grid(eng)
    ref = bundle["reference"]
    log(f"Izgara hucresi: {len(grid.x):,}; referans parsel: {ref}")
    pred = grid.predict(bundle, ref)
    med = float(np.nanmedian(pred))
    index = (pred / med * 100.0).astype("float32")
    _write_tif(out_dir / "pred_tl_m2.tif", pred, eng)
    _write_tif(out_dir / "price_index.tif", index, eng)

    vmin, vmax = [float(v) for v in np.nanpercentile(pred, [2, 98])]
    ivmin, ivmax = [float(v) for v in np.nanpercentile(index, [2, 98])]
    _png(out_dir / "pred_overlay.png", pred, "YlOrRd", vmin, vmax)
    ivmax_c = max(ivmax, 101.0)
    _png(out_dir / "index_overlay.png", index, "RdYlBu_r", ivmin, ivmax_c)

    # bolge (1 km hucre) endeksi
    z = pd.DataFrame({"zx": np.floor(grid.x / C.INDEX_CELL_M).astype(int), "zy": np.floor(grid.y / C.INDEX_CELL_M).astype(int),
                      "v": pred[grid.rows, grid.cols]})
    g = z.groupby(["zx", "zy"])["v"].agg(["median", "count"]).reset_index()
    g = g[g["count"] >= 30]
    geoms = [shapely.box(r.zx * C.INDEX_CELL_M, r.zy * C.INDEX_CELL_M, (r.zx + 1) * C.INDEX_CELL_M, (r.zy + 1) * C.INDEX_CELL_M)
             for r in g.itertuples()]
    zones = gpd.GeoDataFrame({"bolge": [f"Z{r.zx}_{r.zy}" for r in g.itertuples()],
                              "medyan_tl_m2": g["median"].round(0).values,
                              "endeks": (g["median"].values / med * 100).round(1)}, geometry=geoms, crs=C.CRS_PROJ).to_crs(C.CRS_GEO)
    zones.to_file(out_dir / "index_zones.geojson", driver="GeoJSON")

    xmin, ymin, xmax, ymax = eng.rs.bounds_xy
    lons, lats = xy_to_lonlat([xmin, xmax], [ymin, ymax])
    q = [float(v) for v in np.nanpercentile(pred, [20, 40, 60, 80])]
    meta = {
        "model_surumu": bundle.get("version", "?"), "model": bundle["name"], "tarih": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "referans_parsel": ref, "alan_medyan_tl_m2": med, "hucre_sayisi": int(len(grid.x)), "cozunurluk_m": C.GRID_RES,
        "vmin": vmin, "vmax": vmax, "index_vmin": ivmin, "index_vmax": ivmax_c,
        "bounds_latlon": [[float(lats[0]), float(lons[0])], [float(lats[1]), float(lons[1])]],
        "deger_sinifi_esikleri": q,
        "deger_siniflari": ["Çok düşük", "Düşük", "Orta", "Yüksek", "Çok yüksek"],
    }
    (out_dir / "map_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"Harita ciktilari yazildi: {out_dir} (medyan {med:,.0f} TL/m2)")
    return meta


def value_class(v, meta) -> str:
    q = meta["deger_sinifi_esikleri"]
    return meta["deger_siniflari"][int(np.searchsorted(q, v, side="right"))]
