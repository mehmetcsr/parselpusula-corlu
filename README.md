
# ParselPusula: CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Karar Destek Sistemi

**Proje başlığı:** Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi
**Ders:** CME434 Coğrafi Bilgi Sistemleri (BSM419), Karabük Üniversitesi
**Danışman: Dr. Öğr. Üyesi Sohaib K. M. Abujayyab**

| Grup üyesi | Öğrenci no |
|---|---|
| Mehmet Ömer Coşar | 2210-2050-04 |
| Kezban Gizem Akkaya | 2210-2050-65 |
| Rüveyda Bayram | 2210-2050-06 |

| | |
|---|---|
| GitHub deposu | https://github.com/mehmetcsr/parselpusula-corlu |
| Barındırılan sistem | https://parselpusula-corlu.streamlit.app |
| Zenodo DOI | [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25454326.svg)](https://doi.org/10.5281/zenodo.25454326) |

> Sonuçlar yalnızca yol göstericidir; lisanslı bir değerleme uzmanının resmi ekspertizi yerine geçmez.

## Ne yapıyor?

Çorlu (Tekirdağ) ilçesindeki satılık arsa/tarla ilanlarından arazi birim değerini (TL/m²) tahmin eder.
Elle toplanan ilanlara Google Earth Engine'den uzaktan algılama (NDVI, NDBI, MNDWI, VIIRS gece ışıkları, yükseklik, eğim,
yapılaşma ve tarım payı, yapılaşma değişimi) ve OpenStreetMap'ten erişilebilirlik (merkez, ana yol, durak, okul, hastane,
park, dere, sanayi alanı) öznitelikleri eklenir (toplam 27 öznitelik). Rastgele Orman, XGBoost ve LightGBM **mekânsal blok çapraz doğrulama** ile
karşılaştırılır, en iyi model SHAP ile açıklanır, 30 m'lik fiyat ve fiyat endeksi haritası üretilir.

**ParselPusula** web uygulaması: tıklayarak tahmin, makul fiyat kontrolü (ucuz/makul/pahalı), fırsat arama, filtreleme,
senaryolar (emsal değişimi, yeni durak/park/okul/hastane), fiyat endeksi (medyan = 100), veri yükleme ve modeli yeniden eğitme, sonuç indirme.
Uygulama çalışırken **hiçbir harici API çağrılmaz**; tüm katmanlar ve model bu depodadır.

## Klasörler

```
app.py                      Streamlit web uygulaması (ParselPusula)
config.py                   Tüm ayarlar (isimler, çalışma alanı, öznitelikler)
src/                        geo.py (öznitelik motoru), modeling.py, gridmap.py, appcore.py
scripts/                    01_osm_download, 02_gee_export, 03_build_dataset, 04_spatial_autocorr,
                            05_train_models, 06_predict_map, run_all
gee/gee_code_editor.js      GEE Code Editor alternatifi
data/templates/             İlan toplama şablonu
data/layers/                Rasterlar (GEE) ve vektörler (OSM): uygulamanın yerel katmanları
data/public/                value_points.gpkg/.shp, regression_dataset.csv, data_dictionary.md
models/                     Eğitilmiş model sürümleri (registry.json)
outputs/                    Şekiller, tablolar, harita katmanları
report/                     Rapor üretici (build_report.py)
docs/                       İlan toplama rehberi, teslim kontrol listesi
```

## Kurulum ve çalıştırma

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\streamlit run app.py
```

Veriyi sıfırdan yeniden üretmek için (ayrıntı: `docs/TESLIM_REHBERI.md`):

```powershell
.venv\Scripts\python scripts\01_osm_download.py          # sınır + OSM katmanları
.venv\Scripts\python scripts\02_gee_export.py --project PROJE_ID   # GEE rasterları (hesap gerekir)
# data/raw/listings.csv dosyasını elle toplanan ilanlarla doldurun (şablon: data/templates)
.venv\Scripts\python scripts\run_all.py                  # veri seti, Moran/LISA, modeller, haritalar
.venv\Scripts\python report\build_report.py              # Word raporu
```

## Veri, etik ve kurallar

- İlanlar herkese açık sitelerden **elle** toplanmıştır; otomatik veri çekme aracı/bot kullanılmamıştır; satıcı adı ve telefon kaydedilmemiştir.
- **Ham ilan verisi, ilan URL'leri ve İlan No bu depoda yoktur** (ders kuralı). Yalnızca model için gerekli değişkenler
  (koordinat, fiyat, m², imar, tarih ve öznitelikler) `data/public/` içindedir; parseller anonim `parsel_id` ile anılır.
  URL ve İlan No özel rapor ekindedir.
- Veri sözlüğü, kaynak/tarih/çözünürlük: `data/public/data_dictionary.md`.

## Yöntem özeti

1. Çalışma alanı sınırı ve OSM katmanları (Overpass), GEE rasterları (30 m, EPSG:32635).
2. Öznitelikler: nokta çevresi 300 m disk ortalaması (raster) ve en yakın obje mesafesi (vektör). Eğitim ve uygulama **aynı kodla** (`src/geo.py`) hesaplar.
3. Global Moran's I ve LISA ile mekânsal özilişki testi.
4. Model: log(TL/m²) hedefi; 3 km'lik bloklarla GroupKFold + ayrı tutulan test blokları; hiperparametre araması; R² ve RMSE (TL/m²).
5. SHAP ile açıklama; 30 m ızgarada tahmin; 1 km bölge endeksi.

## Lisans ve atıf

Kod: MIT. Veri kaynakları: OpenStreetMap katkıcıları (ODbL), Copernicus Sentinel-2, NOAA VIIRS, USGS SRTM, ESA WorldCover (CC BY 4.0),
Google Dynamic World (CC BY 4.0). Atıf için `CITATION.cff`.

## Ekip ve katkılar

- Mehmet Ömer Coşar (2210-2050-04): sistem mimarisi, makine öğrenmesi modelleri, Streamlit uygulaması, GitHub ve Zenodo yayını, rapor derleme.
- Rüveyda Bayram (2210-2050-06): uzaktan algılama ve mekânsal analiz kodlarının kontrolü, koordinat sistemi düzeltmeleri, GEE çalışma alanı ve veri sözlüğü güncellemeleri.
- Kezban Gizem Akkaya (2210-2050-65): ilan verisi toplama ve doğrulama, imar ve tapu bilgilerinin girilmesi.
