"""Mekansal ozellik motoru.

Ayni kod hem egitim verisini hem uygulamadaki tiklanan noktayi hesaplar; boylece
egitim ve tahmin ozellikleri birebir ayni yontemle uretilir. Calisirken internet
veya Google Earth Engine'e ihtiyac yoktur: butun katmanlar depoda saklidir.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import shapely
from pyproj import Transformer
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

_TO_PROJ = Transformer.from_crs(C.CRS_GEO, C.CRS_PROJ, always_xy=True)
_TO_GEO = Transformer.from_crs(C.CRS_PROJ, C.CRS_GEO, always_xy=True)


def lonlat_to_xy(lon, lat):
    x, y = _TO_PROJ.transform(np.asarray(lon, dtype="float64"), np.asarray(lat, dtype="float64"))
    return np.asarray(x), np.asarray(y)


def xy_to_lonlat(x, y):
    lon, lat = _TO_GEO.transform(np.asarray(x, dtype="float64"), np.asarray(y, dtype="float64"))
    return np.asarray(lon), np.asarray(lat)


# ------------------------------------------------------------------ Raster
def _disk(radius_px: int) -> np.ndarray:
    r = int(radius_px)
    yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy <= r * r).astype("float32")


class RasterStack:
    """GEE'den indirilen cok bantli GeoTIFF + nokta cevresi (disk) ortalamasi."""

    def __init__(self, path: Path = C.STACK_TIF, buffer_m: float = C.BUFFER_M):
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(
                f"Raster yigini bulunamadi: {path}\n"
                "scripts/02_gee_export.py (veya gee/gee_code_editor.js) ile uretin; "
                "deneme icin scripts/make_demo_data.py calistirin.")
        with rasterio.open(path) as ds:
            self.transform = ds.transform
            self.crs = ds.crs
            self.h, self.w = ds.height, ds.width
            arr = ds.read().astype("float32")
            nod = ds.nodata
            desc = list(ds.descriptions)
        if nod is not None and not np.isnan(nod):
            arr[arr == nod] = np.nan
        if all(d for d in desc) and set(C.RASTER_BANDS).issubset(set(desc)):
            order = [desc.index(b) for b in C.RASTER_BANDS]
            arr = arr[order]
        elif arr.shape[0] == len(C.RASTER_BANDS):
            pass  # bant sirasi config.RASTER_BANDS ile ayni varsayilir
        else:
            raise ValueError(f"Raster {arr.shape[0]} bant iceriyor, beklenen {len(C.RASTER_BANDS)}: {C.RASTER_BANDS}")
        self.res = abs(self.transform.a)
        self.raw = arr
        self.buffer_m = buffer_m
        self.smooth = self._smooth(arr, buffer_m)

    def _smooth(self, arr, buffer_m):
        rad = max(1, int(round(buffer_m / self.res)))
        k = _disk(rad)
        out = np.empty_like(arr)
        for i in range(arr.shape[0]):
            a = arr[i]
            valid = np.isfinite(a).astype("float32")
            num = fftconvolve(np.where(valid > 0, a, 0).astype("float32"), k, mode="same")
            den = fftconvolve(valid, k, mode="same")
            with np.errstate(invalid="ignore", divide="ignore"):
                res = np.where(den >= 1.0, num / den, np.nan)
            out[i] = res.astype("float32")
        return out

    @property
    def bounds_xy(self):
        t = self.transform
        return (t.c, t.f + t.e * self.h, t.c + t.a * self.w, t.f)  # xmin, ymin, xmax, ymax

    def cell_centers(self):
        t = self.transform
        xs = t.c + (np.arange(self.w) + 0.5) * t.a
        ys = t.f + (np.arange(self.h) + 0.5) * t.e
        return xs, ys

    def sample(self, x, y) -> pd.DataFrame:
        x = np.atleast_1d(np.asarray(x, dtype="float64"))
        y = np.atleast_1d(np.asarray(y, dtype="float64"))
        cols, rows = ~self.transform * (x, y)
        r = np.floor(rows).astype(int)
        c = np.floor(cols).astype(int)
        inside = (r >= 0) & (r < self.h) & (c >= 0) & (c < self.w)
        out = np.full((len(x), len(C.RASTER_BANDS)), np.nan, dtype="float32")
        if inside.any():
            out[inside] = self.smooth[:, r[inside], c[inside]].T
        return pd.DataFrame(out, columns=[C.RS_FEATURES[b] for b in C.RASTER_BANDS])


# ------------------------------------------------------------------ Vektor
def _polygon_points(poly, step):
    pts = shapely.get_coordinates(shapely.segmentize(shapely.boundary(poly), step))
    minx, miny, maxx, maxy = poly.bounds
    gx, gy = np.meshgrid(np.arange(minx, maxx + step, step), np.arange(miny, maxy + step, step))
    gx, gy = gx.ravel(), gy.ravel()
    if len(gx) > 400000:  # cok buyuk poligon: ic kafes gereksiz
        return pts
    inside = shapely.contains_xy(poly, gx, gy)
    return np.vstack([pts, np.column_stack([gx[inside], gy[inside]])]) if inside.any() else pts


def geoms_to_points(geoms, step=25.0) -> np.ndarray:
    chunks = []
    for g in geoms:
        if g is None or g.is_empty:
            continue
        t = g.geom_type
        if t == "Point":
            chunks.append(np.array([[g.x, g.y]]))
        elif t == "MultiPoint":
            chunks.append(shapely.get_coordinates(g))
        elif t in ("LineString", "MultiLineString"):
            chunks.append(shapely.get_coordinates(shapely.segmentize(g, step)))
        elif t == "Polygon":
            chunks.append(_polygon_points(g, step))
        elif t == "MultiPolygon":
            for p in g.geoms:
                chunks.append(_polygon_points(p, step))
    return np.vstack(chunks) if chunks else np.empty((0, 2))


class AccessLayers:
    """OSM katmanlarina en yakin mesafe (m, EPSG:32636)."""

    def __init__(self, gpkg: Path = C.OSM_GPKG):
        gpkg = Path(gpkg)
        if not gpkg.exists():
            raise FileNotFoundError(f"OSM katmanlari bulunamadi: {gpkg}\nOnce scripts/01_osm_download.py calistirin.")
        self.points: dict[str, np.ndarray] = {}
        self.trees: dict[str, cKDTree | None] = {}
        self.counts: dict[str, int] = {}
        avail = set(gpd.list_layers(gpkg)["name"])
        for name in C.ACCESS_LAYERS:
            if name in avail:
                gdf = gpd.read_file(gpkg, layer=name).to_crs(C.CRS_PROJ)
                pts = geoms_to_points(gdf.geometry.values)
                self.counts[name] = len(gdf)
            else:
                pts = np.empty((0, 2))
                self.counts[name] = 0
            self.points[name] = pts
            self.trees[name] = cKDTree(pts) if len(pts) else None

    def distances(self, x, y, extra: dict | None = None) -> pd.DataFrame:
        xy = np.column_stack([np.atleast_1d(x), np.atleast_1d(y)]).astype("float64")
        cols = {}
        for name, col in C.ACCESS_LAYERS.items():
            d = np.full(len(xy), C.FALLBACK_DIST_M)
            if self.trees[name] is not None:
                d = self.trees[name].query(xy)[0]
            if extra and name in extra and len(extra[name]):
                ex = np.atleast_2d(np.asarray(extra[name], dtype="float64"))
                d = np.minimum(d, cKDTree(ex).query(xy)[0])
            cols[col] = d.astype("float32")
        return pd.DataFrame(cols)


# ------------------------------------------------------------------ Birlesik motor
class FeatureEngine:
    def __init__(self):
        self.rs = RasterStack()
        self.acc = AccessLayers()
        self.area = None
        if C.STUDY_AREA_GPKG.exists():
            g = gpd.read_file(C.STUDY_AREA_GPKG, layer="boundary").to_crs(C.CRS_PROJ)
            self.area = shapely.union_all(g.geometry.values)
            self.area_geo = shapely.union_all(g.to_crs(C.CRS_GEO).geometry.values)

    def inside_area(self, lon, lat) -> np.ndarray:
        lon = np.atleast_1d(lon)
        lat = np.atleast_1d(lat)
        if self.area is None:
            x, y = lonlat_to_xy(lon, lat)
            xmin, ymin, xmax, ymax = self.rs.bounds_xy
            return (x >= xmin) & (x <= xmax) & (y >= ymin) & (y <= ymax)
        return shapely.contains_xy(self.area_geo, lon, lat)

    def geo_features_xy(self, x, y, extra_lonlat: dict | None = None) -> pd.DataFrame:
        extra = None
        if extra_lonlat:
            extra = {}
            for k, pts in extra_lonlat.items():
                p = np.atleast_2d(np.asarray(pts, dtype="float64"))
                if p.size:
                    ex, ey = lonlat_to_xy(p[:, 0], p[:, 1])
                    extra[k] = np.column_stack([ex, ey])
        rs = self.rs.sample(x, y)
        ac = self.acc.distances(x, y, extra)
        return pd.concat([rs, ac], axis=1)

    def geo_features(self, lon, lat, extra_lonlat: dict | None = None) -> pd.DataFrame:
        x, y = lonlat_to_xy(lon, lat)
        return self.geo_features_xy(x, y, extra_lonlat)


def listing_features(df: pd.DataFrame) -> pd.DataFrame:
    """Ham/duzenlenmis ilan tablosundan modelin ilan-ozniteliklerini uretir.
    Girdi sutunlari: m2, kaks_emsal, gabari, tapu_durumu, imar_durumu."""
    out = pd.DataFrame(index=df.index)
    out["area_m2"] = pd.to_numeric(df["m2"], errors="coerce")
    out["emsal"] = pd.to_numeric(df.get("kaks_emsal"), errors="coerce").fillna(0.0)
    out["gabari"] = pd.to_numeric(df.get("gabari"), errors="coerce").fillna(0.0)
    tapu = df.get("tapu_durumu", pd.Series("Diğer", index=df.index)).map(C.normalize_tapu)
    out["tapu_must"] = (tapu == "Müstakil Parsel").astype(int)
    imar = df["imar_durumu"].map(C.normalize_imar)
    for cls, col in C.IMAR_COLS.items():
        out[col] = (imar == cls).astype(int)
    return out


def grid_spec(res: float = C.GRID_RES):
    """Calisma alani sinirina oturan 30 m'lik izgara (EPSG:32636). GEE ihracati ve demo ayni izgarayi kullanir."""
    g = gpd.read_file(C.STUDY_AREA_GPKG, layer="boundary").to_crs(C.CRS_PROJ)
    xmin, ymin, xmax, ymax = g.total_bounds
    pad = 300.0
    x0 = np.floor((xmin - pad) / res) * res
    y1 = np.ceil((ymax + pad) / res) * res
    w = int(np.ceil((xmax + pad - x0) / res))
    h = int(np.ceil((y1 - (ymin - pad)) / res))
    return {"x0": float(x0), "y1": float(y1), "w": w, "h": h, "res": float(res), "crs": C.CRS_PROJ}
