"""5. adim: 3+ modeli egit, ayarla, mekansal blok capraz dogrulama ile karsilastir, en iyiyi SHAP ile acikla."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import shap

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src import modeling as M  # noqa: E402

C.utf8_stdout()
C.ensure_dirs()
FAST = "--hizli" in sys.argv   # deneme: daha az ayar denemesi


def main():
    df = pd.read_csv(C.PUBLIC_DIR / "regression_dataset.csv")
    res = M.run_experiment(df, tune_models=True, n_iter=8 if FAST else C.TUNE_ITER)
    table, best = res["table"], res["best_name"]

    table.round(4).to_csv(C.TABLE_DIR / "model_comparison.csv", index=False, encoding="utf-8-sig")
    (C.TABLE_DIR / "model_comparison.md").write_text(table.round(3).to_markdown(index=False)
                                                     if _has_tabulate() else table.round(3).to_string(index=False), encoding="utf-8")
    (C.MODEL_DIR / "best_params.json").write_text(json.dumps(res["best_params"], ensure_ascii=False, indent=2, default=_j), encoding="utf-8")

    # ---- gozlenen / tahmin
    y = res["y"][res["train_mask"]]
    pred = res["oof"][best]
    fig, ax = plt.subplots(figsize=(5.5, 5.5))
    ax.scatter(y, pred, s=14, alpha=0.7)
    lim = [0, max(y.max(), pred.max()) * 1.05]
    ax.plot(lim, lim, "r--", lw=1)
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.set_xlabel("Gozlenen (TL/m2)")
    ax.set_ylabel("Mekansal CV tahmini (TL/m2)")
    row = table[table.Model == best].iloc[0]
    ax.set_title(f"{best}: CV R2={row['CV R2 (ayarli)']:.2f}, RMSE={row['CV RMSE (ayarli)']:.0f}")
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / "observed_vs_predicted.png", dpi=150)
    plt.close(fig)

    # ---- model karsilastirma cubugu
    fig, ax = plt.subplots(figsize=(7, 4))
    xs = np.arange(len(table))
    ax.bar(xs - 0.2, table["CV RMSE (varsayilan)"], 0.4, label="Varsayilan")
    ax.bar(xs + 0.2, table["CV RMSE (ayarli)"], 0.4, label="Ayarli")
    ax.set_xticks(xs)
    ax.set_xticklabels(table["Model"], rotation=15, ha="right")
    ax.set_ylabel("Mekansal CV RMSE (TL/m2)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / "model_comparison.png", dpi=150)
    plt.close(fig)

    # ---- SHAP
    X = res["X"]
    expl = shap.TreeExplainer(res["final"])
    sv = expl.shap_values(X)
    imp = pd.DataFrame({"oznitelik": X.columns, "ort_mutlak_shap": np.abs(sv).mean(0)}).sort_values("ort_mutlak_shap", ascending=False)
    imp.to_csv(C.TABLE_DIR / "shap_importance.csv", index=False, encoding="utf-8-sig")
    plt.figure()
    shap.summary_plot(sv, X, show=False, max_display=15)
    plt.title(f"SHAP ozet grafigi - {best} (log TL/m2 uzerinde etki)")
    plt.tight_layout()
    plt.savefig(C.FIG_DIR / "shap_summary.png", dpi=150, bbox_inches="tight")
    plt.close()
    plt.figure()
    shap.summary_plot(sv, X, plot_type="bar", show=False, max_display=15)
    plt.tight_layout()
    plt.savefig(C.FIG_DIR / "shap_bar.png", dpi=150, bbox_inches="tight")
    plt.close()

    # ---- kaydet (v001)
    bundle = M.make_bundle(res, df)
    entry = {"model": best, "n": int(len(df)), "cv_r2": float(row["CV R2 (ayarli)"]), "cv_rmse": float(row["CV RMSE (ayarli)"]),
             "test_r2": float(row["Test R2"]), "test_rmse": float(row["Test RMSE"]),
             "veri": "ilk egitim", "demo": C.DEMO_FLAG.exists()}
    for old in C.MODEL_DIR.glob("model_v*.joblib"):
        old.unlink()
    if (C.MODEL_DIR / "registry.json").exists():
        (C.MODEL_DIR / "registry.json").unlink()
    v, _ = M.save_version(bundle, entry, C.MODEL_DIR)
    print("\n", table.round(3).to_string(index=False))
    print(f"\nEn iyi model: {best}  -> kaydedildi: models/model_{v}.joblib")
    print("En onemli 5 oznitelik:\n", imp.head(5).to_string(index=False))


def _has_tabulate():
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False


def _j(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    return str(o)


if __name__ == "__main__":
    main()
