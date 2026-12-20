"""Proje genel ayarlari. Tum betikler ve uygulama buradaki degerleri kullanir."""
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parent

# ---------------------------------------------------------------- Kunye
PROJECT_TITLE = "Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi"
COURSE = "CME434 Coğrafi Bilgi Sistemleri (BSM419), Karabük Üniversitesi"
ADVISOR = "Danışman: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab"
STUDENTS = [
    ("Mehmet Ömer Coşar", "2210-2050-04"),
    ("Kezban Gizem Akkaya", "2210-2050-65"),
    ("Rüveyda Bayram", "2210-2050-06"),
]
# Teslimden once doldurun (README ve uygulama otomatik kullanir)
GITHUB_URL = "https://github.com/mehmetcsr/parselpusula-corlu"      # ornek: https://github.com/kullanici/arsa-degerleme
ZENODO_DOI = "10.5281/zenodo.25454326"      # ornek: 10.5281/zenodo.1234567
APP_URL = "https://parselpusula-corlu.streamlit.app"         # ornek: https://arsa-degerleme.streamlit.app

DISCLAIMER = (
    "Bu sonuçlar yalnızca yol göstericidir; lisanslı bir değerleme uzmanının "
    "resmi ekspertizi yerine geçmez."
)

# ---------------------------------------------------------------- Calisma alani
STUDY_AREA_NAME = "Çorlu"
PROVINCE_NAME = "Tekirdağ"
NOMINATIM_QUERY = "Çorlu, Tekirdağ, Türkiye"
CRS_GEO = "EPSG:4326"
CRS_PROJ = "EPSG:32635"   # UTM 35N (24-30 D boylami; Corlu ~27.8 D)
GRID_RES = 30             # m, tahmin izgarasi ve raster cozunurlugu
BUFFER_M = 300            # m, uzaktan algilama ortalama yaricapi
BLOCK_SIZE_M = 3000       # m, mekansal blok capraz dogrulama blok boyu
INDEX_CELL_M = 1000       # m, fiyat endeksi bolge hucresi

# ---------------------------------------------------------------- Klasorler
DATA = ROOT / "data"
RASTER_DIR = DATA / "layers" / "rasters"
VECTOR_DIR = DATA / "layers" / "vectors"
RAW_DIR = DATA / "raw"            # GIT'E GIRMEZ (ham ilan verisi)
PRIVATE_DIR = DATA / "private"    # GIT'E GIRMEZ (URL ve Ilan No iceren dosyalar)
PUBLIC_DIR = DATA / "public"
PROCESSED_DIR = DATA / "processed"
RUNTIME_DIR = DATA / "runtime"    # uygulamanin urettigi surumler (GIT'E GIRMEZ)
TEMPLATE_DIR = DATA / "templates"
MODEL_DIR = ROOT / "models"
FIG_DIR = ROOT / "outputs" / "figures"
TABLE_DIR = ROOT / "outputs" / "tables"
MAP_DIR = ROOT / "outputs" / "maps"

STACK_TIF = RASTER_DIR / "gee_stack.tif"
STUDY_AREA_GPKG = VECTOR_DIR / "study_area.gpkg"
OSM_GPKG = VECTOR_DIR / "osm_layers.gpkg"
DEMO_FLAG = DATA / "DEMO_MODE"    # varsa uygulama "ornek veri" uyarisi gosterir

# ---------------------------------------------------------------- Raster bantlari (sira onemli)
RASTER_BANDS = ["ndvi", "ndbi", "mndwi", "viirs", "elev", "slope", "built", "crop", "builtchg"]
# raster bandi -> veri seti sutun adi (SHP icin <=10 karakter)
RS_FEATURES = {
    "ndvi": "ndvi", "ndbi": "ndbi", "mndwi": "mndwi", "viirs": "viirs",
    "elev": "elev_m", "slope": "slope_deg", "built": "built_shr",
    "crop": "crop_shr", "builtchg": "built_chg",
}

# ---------------------------------------------------------------- Erisilebilirlik katmanlari
ACCESS_LAYERS = {   # katman adi -> sutun adi
    "center": "d_center",
    "mainroad": "d_mainroad",
    "transit": "d_transit",
    "school": "d_school",
    "hospital": "d_hospital",
    "park": "d_park",
    "river": "d_river",
    "industry": "d_industry",
}
FALLBACK_DIST_M = 20000.0   # katmanda hic obje yoksa

# ---------------------------------------------------------------- Ilan ozellikleri
IMAR_CLASSES = ["Konut", "Ticari", "Sanayi", "Turizm", "Tarım", "Diğer"]
IMAR_COLS = {
    "Konut": "imar_konut", "Ticari": "imar_tic", "Sanayi": "imar_san",
    "Turizm": "imar_tur", "Tarım": "imar_tarim", "Diğer": "imar_diger",
}
TAPU_CLASSES = ["Müstakil Parsel", "Hisseli Tapu", "Diğer"]
KIMDEN_CLASSES = ["Sahibinden", "Emlak Ofisinden", "Banka/Kurum", "Diğer"]

LISTING_COLUMNS = [   # ham ilan dosyasinin sutunlari (sirasiyla)
    "ilan_no", "ilan_tarihi", "url", "toplama_tarihi", "mahalle",
    "imar_durumu", "m2", "fiyat_tl", "kaks_emsal", "gabari",
    "tapu_durumu", "kimden", "latitude", "longitude",
]
UPLOAD_COLUMNS = [    # uygulamaya yuklenen sablon
    "latitude", "longitude", "m2", "fiyat_tl", "imar_durumu",
    "kaks_emsal", "gabari", "tapu_durumu", "ilan_tarihi",
]
UPLOAD_REQUIRED = ["latitude", "longitude", "m2", "fiyat_tl", "imar_durumu"]

LISTING_FEATURES = ["area_m2", "emsal", "gabari", "tapu_must"] + list(IMAR_COLS.values())
GEO_FEATURES = list(RS_FEATURES.values()) + list(ACCESS_LAYERS.values())
MODEL_FEATURES = LISTING_FEATURES + GEO_FEATURES      # modele giren tum ozellikler
TARGET = "unit_tl_m2"

# ---------------------------------------------------------------- Model
RANDOM_STATE = 42
TEST_BLOCK_FRACTION = 0.2
CV_FOLDS = 5
TUNE_ITER = 25
MAX_LISTINGS = 300        # teslim veri setindeki en fazla ilan sayisi
PRICE_TOLERANCE = 0.15   # ucuz/makul/pahali esigi (+-%15)


# ---------------------------------------------------------------- Yardimcilar
def _ascii(s: str) -> str:
    s = str(s).replace("İ", "i").replace("I", "ı").lower()
    s = s.replace("ı", "i")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def normalize_imar(value) -> str:
    """Serbest metin imar durumunu 6 siniftan birine cevirir."""
    t = _ascii(value) if value is not None else ""
    if not t or t == "nan":
        return "Diğer"
    if "ticari" in t or "ticaret" in t:
        return "Ticari"
    if "sanayi" in t or "depolama" in t or "sanayı" in t:
        return "Sanayi"
    if "turizm" in t or "otel" in t:
        return "Turizm"
    if "konut" in t or "villa" in t or "konutsal" in t:
        return "Konut"
    if any(k in t for k in ("tarla", "tarim", "bag", "bahce", "zeytin", "findik", "imarsiz", "orman", "mera")):
        return "Tarım"
    return "Diğer"


def normalize_tapu(value) -> str:
    t = _ascii(value) if value is not None else ""
    if "mustakil" in t:
        return "Müstakil Parsel"
    if "hisse" in t:
        return "Hisseli Tapu"
    return "Diğer"


def normalize_kimden(value) -> str:
    t = _ascii(value) if value is not None else ""
    if "sahib" in t:
        return "Sahibinden"
    if "emlak" in t or "ofis" in t or "danisman" in t:
        return "Emlak Ofisinden"
    if "banka" in t or "kurum" in t or "belediye" in t or "icra" in t:
        return "Banka/Kurum"
    return "Diğer"


def header_lines():
    lines = [PROJECT_TITLE, COURSE]
    lines.append("Hazırlayanlar: " + "; ".join(f"{n} ({no})" for n, no in STUDENTS))
    lines.append(ADVISOR)
    return lines


def ensure_dirs():
    for d in (RASTER_DIR, VECTOR_DIR, RAW_DIR, PRIVATE_DIR, PUBLIC_DIR, PROCESSED_DIR,
              RUNTIME_DIR, TEMPLATE_DIR, MODEL_DIR, FIG_DIR, TABLE_DIR, MAP_DIR):
        d.mkdir(parents=True, exist_ok=True)


def utf8_stdout():
    import sys
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass


# kisa dogrulama: tum SHP sutun adlari <= 10 karakter
assert all(len(c) <= 10 for c in MODEL_FEATURES + [TARGET]), "SHP icin sutun adi > 10 karakter"
