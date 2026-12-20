"""6. adim: En iyi modelle butun calisma alani icin 30 m izgarada TL/m2 tahmini ve fiyat endeksi haritasi."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src import modeling as M  # noqa: E402
from src.geo import FeatureEngine  # noqa: E402
from src.gridmap import generate_all  # noqa: E402

C.utf8_stdout()
C.ensure_dirs()


def main():
    bundle, entry = M.load_bundle(C.MODEL_DIR)
    eng = FeatureEngine()
    meta = generate_all(bundle, eng, C.MAP_DIR)

    area = gpd.read_file(C.STUDY_AREA_GPKG, layer="boundary").to_crs(C.CRS_PROJ)
    pts = pd.read_csv(C.PUBLIC_DIR / "regression_dataset.csv")
    for fname, title, cmap, vmin, vmax, label in [
        ("pred_tl_m2.tif", "Tahmini arazi değeri (referans parsel)", "YlOrRd", meta["vmin"], meta["vmax"], "TL/m²"),
        ("price_index.tif", "Arazi fiyat endeksi (çalışma alanı medyanı = 100)", "RdYlBu_r", meta["index_vmin"], meta["index_vmax"], "Endeks"),
    ]:
        with rasterio.open(C.MAP_DIR / fname) as ds:
            arr = ds.read(1)
            b = ds.bounds
        fig, ax = plt.subplots(figsize=(9, 7.5))
        im = ax.imshow(arr, extent=(b.left, b.right, b.bottom, b.top), cmap=cmap, vmin=vmin, vmax=vmax)
        area.boundary.plot(ax=ax, color="k", linewidth=0.6)
        ax.scatter(pts.x, pts.y, s=3, c="k", alpha=0.35, label="İlan noktaları")
        ax.set_title(title + (" - ÖRNEK VERİ" if C.DEMO_FLAG.exists() else ""))
        ax.set_xlabel("x (m, EPSG:32636)")
        ax.set_ylabel("y (m)")
        fig.colorbar(im, ax=ax, shrink=0.75, label=label)
        ax.legend(loc="lower left")
        fig.tight_layout()
        fig.savefig(C.FIG_DIR / fname.replace(".tif", "_map.png"), dpi=150)
        plt.close(fig)
    print("Statik haritalar: outputs/figures/*_map.png")


if __name__ == "__main__":
    main()
