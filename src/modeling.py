"""Model gelistirme: mekansal blok capraz dogrulama, hiperparametre ayari, surum kaydi.

Hedef: log(unit_tl_m2) ile egitilir (fiyatlar carpiktir); tum basari olcutleri TL/m2 cinsinden verilir.
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, RandomizedSearchCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

warnings.filterwarnings("ignore")


# ------------------------------------------------------------------ yardimcilar
def block_ids(x, y, size=C.BLOCK_SIZE_M):
    """Her noktayi size x size metrelik kare bloga atar (mekansal capraz dogrulama icin)."""
    bx = np.floor(np.asarray(x) / size).astype(int)
    by = np.floor(np.asarray(y) / size).astype(int)
    return pd.factorize(pd.Series(bx.astype(str)) + "_" + pd.Series(by.astype(str)))[0]


def holdout_blocks(groups, frac=C.TEST_BLOCK_FRACTION, seed=C.RANDOM_STATE):
    """Bloklarin ~%frac'ini tamamen test icin ayirir (egitim ve test mekanda ayri)."""
    rng = np.random.default_rng(seed)
    ug = rng.permutation(np.unique(groups))
    n_target = frac * len(groups)
    test_g, n = [], 0
    counts = pd.Series(groups).value_counts()
    for g in ug:
        if n >= n_target:
            break
        test_g.append(g)
        n += counts[g]
    return np.isin(groups, test_g)


def metrics(y_true, y_pred):
    return {"r2": float(r2_score(y_true, y_pred)),
            "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
            "mae": float(mean_absolute_error(y_true, y_pred))}


def estimators():
    rs = C.RANDOM_STATE
    return {
        "Rastgele Orman (RF)": (
            RandomForestRegressor(n_estimators=300, random_state=rs, n_jobs=-1),
            {"n_estimators": [200, 400, 600], "max_depth": [None, 6, 10, 16],
             "min_samples_leaf": [1, 2, 4, 8], "max_features": [0.4, 0.6, 0.8, 1.0]}),
        "XGBoost": (
            XGBRegressor(n_estimators=300, learning_rate=0.05, max_depth=4, random_state=rs, n_jobs=4,
                         tree_method="hist", verbosity=0),
            {"n_estimators": [200, 400, 600, 800], "learning_rate": [0.02, 0.05, 0.1], "max_depth": [2, 3, 4, 6],
             "subsample": [0.6, 0.8, 1.0], "colsample_bytree": [0.5, 0.7, 1.0],
             "min_child_weight": [1, 3, 5], "reg_lambda": [0.5, 1, 5]}),
        "LightGBM": (
            LGBMRegressor(n_estimators=300, learning_rate=0.05, random_state=rs, n_jobs=4, verbose=-1,
                          subsample_freq=1),
            {"n_estimators": [200, 400, 600, 800], "learning_rate": [0.02, 0.05, 0.1], "num_leaves": [8, 16, 31, 48],
             "min_child_samples": [5, 10, 20], "subsample": [0.6, 0.8, 1.0],
             "colsample_bytree": [0.5, 0.7, 1.0], "reg_lambda": [0.0, 1.0, 5.0]}),
    }


def baseline():
    return make_pipeline(StandardScaler(), Ridge(alpha=10.0))


def oof_predict(est, X, y_log, groups, n_splits=C.CV_FOLDS):
    """Mekansal blok capraz dogrulama ile out-of-fold tahmin (TL/m2)."""
    n_splits = max(2, min(n_splits, len(np.unique(groups))))
    pred = np.zeros(len(y_log))
    for tr, te in GroupKFold(n_splits=n_splits).split(X, y_log, groups):
        m = _clone(est)
        m.fit(X.iloc[tr], y_log[tr])
        pred[te] = m.predict(X.iloc[te])
    return np.exp(pred)


def _clone(est):
    from sklearn.base import clone
    return clone(est)


def tune(est, dist, X, y_log, groups, n_iter=C.TUNE_ITER):
    n_splits = max(2, min(C.CV_FOLDS, len(np.unique(groups))))
    search = RandomizedSearchCV(est, dist, n_iter=n_iter, cv=GroupKFold(n_splits=n_splits),
                                scoring="neg_root_mean_squared_error", random_state=C.RANDOM_STATE, n_jobs=1, refit=False)
    search.fit(X, y_log, groups=groups)
    return search.best_params_


# ------------------------------------------------------------------ ana egitim akisi
def run_experiment(df: pd.DataFrame, tune_models=True, n_iter=C.TUNE_ITER, fixed_params: dict | None = None, log=print):
    """Tum modelleri egitir/karsilastirir. fixed_params verilirse ayar yapilmaz (hizli yeniden egitim)."""
    X = df[C.MODEL_FEATURES].astype("float64").reset_index(drop=True)
    y = df[C.TARGET].to_numpy(dtype="float64")
    y_log = np.log(y)
    groups = block_ids(df["x"].values, df["y"].values)
    test_mask = holdout_blocks(groups)
    Xtr, Xte = X[~test_mask].reset_index(drop=True), X[test_mask].reset_index(drop=True)
    ytr_log, yte = y_log[~test_mask], y[test_mask]
    gtr = groups[~test_mask]
    log(f"Egitim: {len(Xtr)} ilan, test (ayri bloklar): {len(Xte)} ilan, blok sayisi: {len(np.unique(groups))}")

    rows, best_params, oof_all = [], {}, {}
    models = estimators()
    models["Ridge (taban)"] = (baseline(), None)
    for name, (est, dist) in models.items():
        t0 = time.time()
        default_oof = oof_predict(est, Xtr, ytr_log, gtr)
        m_def = metrics(np.exp(ytr_log), default_oof)
        if dist is None:
            params, tuned_est = {}, est
        else:
            if fixed_params and name in fixed_params:
                params = fixed_params[name]
            elif tune_models:
                params = tune(est, dist, Xtr, ytr_log, gtr, n_iter)
            else:
                params = {}
            tuned_est = _clone(est).set_params(**params)
        tuned_oof = oof_predict(tuned_est, Xtr, ytr_log, gtr)
        m_tun = metrics(np.exp(ytr_log), tuned_oof)
        fitted = _clone(tuned_est).fit(Xtr, ytr_log)
        m_te = metrics(yte, np.exp(fitted.predict(Xte))) if len(Xte) else {"r2": np.nan, "rmse": np.nan, "mae": np.nan}
        best_params[name] = params
        oof_all[name] = tuned_oof
        rows.append({"Model": name,
                     "CV R2 (varsayilan)": m_def["r2"], "CV RMSE (varsayilan)": m_def["rmse"],
                     "CV R2 (ayarli)": m_tun["r2"], "CV RMSE (ayarli)": m_tun["rmse"], "CV MAE (ayarli)": m_tun["mae"],
                     "Test R2": m_te["r2"], "Test RMSE": m_te["rmse"], "Test MAE": m_te["mae"]})
        log(f"{name:22s} CV R2 {m_def['r2']:.3f} -> {m_tun['r2']:.3f} | CV RMSE {m_tun['rmse']:.0f} | "
            f"Test R2 {m_te['r2']:.3f} RMSE {m_te['rmse']:.0f}  ({time.time() - t0:.0f} sn)")
    table = pd.DataFrame(rows)
    cand = table[table["Model"] != "Ridge (taban)"]
    best_name = cand.sort_values("CV RMSE (ayarli)").iloc[0]["Model"]

    # nihai model: tum veriyle, en iyi parametrelerle
    final = _clone(models[best_name][0]).set_params(**best_params[best_name]).fit(X, y_log)
    return {"table": table, "best_name": best_name, "best_params": best_params, "final": final, "X": X, "y": y,
            "groups": groups, "test_mask": test_mask, "oof": oof_all, "train_mask": ~test_mask}


def reference_parcel(df: pd.DataFrame) -> dict:
    """Harita katmani icin 'tipik parsel' (medyan alan, en sik imar sinifi)."""
    imar_counts = df["imar_durumu"].value_counts()
    imar = imar_counts.index[0]
    sub = df[df["imar_durumu"] == imar]
    return {"area_m2": float(df["area_m2"].median()), "imar": imar, "emsal": float(sub["emsal"].median()),
            "gabari": float(sub["gabari"].median()), "tapu_must": 1}


# ------------------------------------------------------------------ surum kaydi
def registry_dir() -> Path:
    """Uygulama yeniden egitimi data/runtime'a yazar; yoksa teslimle gelen models/ kullanilir."""
    return C.RUNTIME_DIR if (C.RUNTIME_DIR / "registry.json").exists() else C.MODEL_DIR


def load_registry(folder: Path | None = None) -> list:
    folder = folder or registry_dir()
    p = folder / "registry.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def load_bundle(folder: Path | None = None, version: str | None = None):
    folder = folder or registry_dir()
    reg = load_registry(folder)
    if not reg:
        raise FileNotFoundError("Kayitli model yok. Once scripts/05_train_models.py calistirin.")
    entry = reg[-1] if version is None else next(r for r in reg if r["version"] == version)
    return joblib.load(folder / entry["file"]), entry


def save_version(bundle: dict, entry: dict, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    reg = load_registry(folder)
    version = f"v{len(reg) + 1:03d}"
    fname = f"model_{version}.joblib"
    bundle["version"] = version
    joblib.dump(bundle, folder / fname)
    entry = {**entry, "version": version, "file": fname, "date": datetime.now().strftime("%Y-%m-%d %H:%M")}
    reg.append(entry)
    (folder / "registry.json").write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
    return version, entry


def make_bundle(res: dict, df: pd.DataFrame) -> dict:
    return {"model": res["final"], "name": res["best_name"], "features": C.MODEL_FEATURES, "log_target": True,
            "params": res["best_params"][res["best_name"]], "all_params": res["best_params"],
            "reference": reference_parcel(df), "n_train": int(len(df))}


def predict_unit(bundle: dict, X: pd.DataFrame) -> np.ndarray:
    p = bundle["model"].predict(X[bundle["features"]].astype("float64"))
    return np.exp(p) if bundle.get("log_target", True) else p
