"""4. adim: Arazi degerinin mekansal oziliskisi - Global Moran's I ve LISA haritasi."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from esda.moran import Moran, Moran_Local
from libpysal.weights import KNN

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

C.utf8_stdout()
C.ensure_dirs()
K = 8
PERM = 999


def main():
    df = pd.read_csv(C.PUBLIC_DIR / "regression_dataset.csv")
    coords = df[["x", "y"]].to_numpy()
    # ayni konumdaki ilanlar icin cok kucuk (<1 m) sapma: KNN agirligi bos kalmasin
    rng = np.random.default_rng(C.RANDOM_STATE)
    coords = coords + rng.uniform(-0.5, 0.5, coords.shape)
    w = KNN.from_array(coords, k=K)
    w.transform = "r"
    y = np.log(df[C.TARGET].to_numpy())

    mi = Moran(y, w, permutations=PERM)
    mi_raw = Moran(df[C.TARGET].to_numpy(), w, permutations=PERM)
    lisa = Moran_Local(y, w, permutations=PERM, seed=C.RANDOM_STATE)

    names = {1: "HH (yuksek-yuksek)", 2: "LH (dusuk-yuksek)", 3: "LL (dusuk-dusuk)", 4: "HL (yuksek-dusuk)"}
    cl = np.where(lisa.p_sim < 0.05, lisa.q, 0)
    label = pd.Series(cl).map({0: "Anlamsiz", **names}).values
    out = pd.DataFrame({"parsel_id": df["parsel_id"], "lisa_I": lisa.Is.round(4), "lisa_p": lisa.p_sim.round(4), "lisa_kume": label})
    out.to_csv(C.TABLE_DIR / "lisa_clusters.csv", index=False, encoding="utf-8-sig")

    res = {
        "n": int(len(df)), "komsuluk": f"En yakin {K} komsu (KNN), satir-standardize", "permutasyon": PERM,
        "global_moran_I_log_unit": round(float(mi.I), 4), "beklenen_I": round(float(mi.EI), 4),
        "z_sim": round(float(mi.z_sim), 3), "p_sim": float(mi.p_sim),
        "global_moran_I_unit": round(float(mi_raw.I), 4), "p_sim_unit": float(mi_raw.p_sim),
        "lisa_kume_sayilari": pd.Series(label).value_counts().to_dict(),
        "yorum": ("Pozitif ve anlamli Moran I: benzer arazi degerleri mekanda kumelenir; bu nedenle model "
                  "degerlendirmesinde rastgele degil MEKANSAL BLOK capraz dogrulama kullanilir."
                  if mi.I > 0 and mi.p_sim < 0.05 else
                  "Moran I anlamli bir kumelenme gostermedi; yine de mekansal blok dogrulama kullanildi."),
    }
    (C.TABLE_DIR / "moran_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- Sekil 1: LISA haritasi
    area = gpd.read_file(C.STUDY_AREA_GPKG, layer="boundary").to_crs(C.CRS_PROJ)
    colors = {"HH (yuksek-yuksek)": "#c0392b", "LL (dusuk-dusuk)": "#2874a6", "LH (dusuk-yuksek)": "#85c1e9",
              "HL (yuksek-dusuk)": "#f1948a", "Anlamsiz": "#bfbfbf"}
    fig, ax = plt.subplots(figsize=(8, 7))
    area.boundary.plot(ax=ax, color="#555", linewidth=0.8)
    for k, c in colors.items():
        m = label == k
        if m.any():
            ax.scatter(df.x[m], df.y[m], s=22 if k != "Anlamsiz" else 12, c=c, label=f"{k} ({m.sum()})",
                       edgecolor="k" if k != "Anlamsiz" else "none", linewidth=0.3)
    ax.set_title(f"LISA kume haritasi (log TL/m2) - Global Moran I = {mi.I:.3f}, p = {mi.p_sim:.3f}")
    ax.legend(loc="lower left", fontsize=8)
    ax.set_aspect("equal")
    ax.set_xlabel(f"x (m, {C.CRS_PROJ})")
    ax.set_ylabel("y (m)")
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / "lisa_map.png", dpi=150)
    plt.close(fig)

    # ---- Sekil 2: Moran dagilim grafigi
    z = (y - y.mean()) / y.std()
    wz = (w.sparse @ z)
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.scatter(z, wz, s=12, alpha=0.7)
    b = np.polyfit(z, wz, 1)
    xs = np.array([z.min(), z.max()])
    ax.plot(xs, b[0] * xs + b[1], color="crimson")
    ax.axhline(0, color="gray", lw=0.6)
    ax.axvline(0, color="gray", lw=0.6)
    ax.set_xlabel("Standartlastirilmis log(TL/m2)")
    ax.set_ylabel("Komsularin ortalamasi")
    ax.set_title(f"Moran dagilim grafigi (I = {mi.I:.3f})")
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / "moran_scatter.png", dpi=150)
    plt.close(fig)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
