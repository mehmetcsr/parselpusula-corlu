"""Veri hazirlandiktan sonra 3-6. adimlari sirayla calistirir:
   python scripts/run_all.py            (tam ayar, ~5-10 dk)
   python scripts/run_all.py --hizli    (deneme)
On kosul: data/raw/listings.csv ve data/layers/rasters/gee_stack.tif (+ OSM katmanlari) hazir olmali."""
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
extra = ["--hizli"] if "--hizli" in sys.argv else []
for s in ["03_build_dataset.py", "04_spatial_autocorr.py", "05_train_models.py", "06_predict_map.py"]:
    print(f"\n===== {s} =====")
    args = [sys.executable, "-W", "ignore", str(root / "scripts" / s)] + (extra if s.startswith("05") else [])
    if subprocess.call(args, cwd=root) != 0:
        sys.exit(f"{s} basarisiz oldu.")
print("\nTamam. Uygulamayi calistirmak icin: streamlit run app.py")
