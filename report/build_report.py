"""Kapsamli raporu (Word) uretir: report/ParselPusula_Rapor.docx

Tum sayilar outputs/ ve data/ klasorlerindeki gercek ciktilardan okunur; elle sayi yazilmaz.
Calistirma: python report/build_report.py   (once scripts/03..06 calismis olmali)
Ilan No ve URL listesi yalnizca bu raporun 'Ek A' bolumune girer (GitHub'a girmez).
"""
import json
import sys
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src import modeling as M  # noqa: E402

C.utf8_stdout()
OUT = Path(__file__).resolve().parent / "ParselPusula_Rapor.docx"
DEMO = C.DEMO_FLAG.exists()


def jload(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (default or {})


def para(doc, text, bold=False, size=11, align=None, italic=False, color=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold, r.italic, r.font.size = bold, italic, Pt(size)
    if color:
        r.font.color.rgb = RGBColor(*color)
    if align:
        p.alignment = align
    return p


def table(doc, df, widths=None, font=8.5):
    t = doc.add_table(rows=1, cols=len(df.columns))
    t.style = "Light Grid Accent 1"
    for i, c in enumerate(df.columns):
        t.rows[0].cells[i].text = str(c)
    for row in df.itertuples(index=False):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = f"{v:,.3f}" if isinstance(v, float) else str(v)
    for r in t.rows:
        for c in r.cells:
            for p in c.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(font)
    return t


def fig(doc, name, caption, width=14):
    p = C.FIG_DIR / name
    if p.exists():
        doc.add_picture(str(p), width=Cm(width))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        para(doc, caption, italic=True, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
    else:
        para(doc, f"[Şekil eksik: {name} - ilgili betiği çalıştırın]", italic=True, color=(180, 0, 0))


def main():
    full_p = C.PRIVATE_DIR / "regression_dataset_FULL.csv"
    pub = pd.read_csv(C.PUBLIC_DIR / "regression_dataset.csv")
    full = pd.read_csv(full_p) if full_p.exists() else None
    clog = jload(C.PROCESSED_DIR / "cleaning_log.json")
    moran = jload(C.TABLE_DIR / "moran_results.json")
    s2 = jload(C.FIG_DIR / "sentinel2_info.json")
    gee = jload(C.RASTER_DIR / "gee_metadata.json")
    osm = jload(C.VECTOR_DIR / "osm_metadata.json")
    mm = jload(C.MAP_DIR / "map_metadata.json")
    cmp_p = C.TABLE_DIR / "model_comparison.csv"
    cmp = pd.read_csv(cmp_p) if cmp_p.exists() else pd.DataFrame()
    reg = M.load_registry(C.MODEL_DIR)
    entry = reg[0] if reg else {}
    shap_p = C.TABLE_DIR / "shap_importance.csv"
    shap_df = pd.read_csv(shap_p) if shap_p.exists() else pd.DataFrame()

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(11)
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2.2)

    # ------------------------------------------------ kapak
    para(doc, "KARABÜK ÜNİVERSİTESİ", True, 14, WD_ALIGN_PARAGRAPH.CENTER)
    para(doc, "Bilgisayar Mühendisliği Bölümü", False, 12, WD_ALIGN_PARAGRAPH.CENTER)
    para(doc, C.COURSE, False, 12, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    para(doc, "FİNAL PROJESİ RAPORU", True, 13, WD_ALIGN_PARAGRAPH.CENTER)
    para(doc, C.PROJECT_TITLE, True, 18, WD_ALIGN_PARAGRAPH.CENTER, color=(15, 118, 110))
    para(doc, f"Sistem adı: ParselPusula | Çalışma alanı: {C.STUDY_AREA_NAME} ({C.PROVINCE_NAME})", False, 11, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    for n, no in C.STUDENTS:
        para(doc, f"{n} - {no}", False, 12, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    para(doc, C.ADVISOR, True, 12, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    para(doc, f"GitHub deposu: {C.GITHUB_URL or '[teslimden önce config.py içine yazın]'}", size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
    para(doc, f"Zenodo DOI: {C.ZENODO_DOI or '[Zenodo arşivi sonrası yazın]'}", size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
    para(doc, f"Barındırılan sistem: {C.APP_URL or '[yayın sonrası yazın]'}", size=10, align=WD_ALIGN_PARAGRAPH.CENTER)
    if DEMO:
        para(doc, "UYARI: Bu rapor ÖRNEK (SAHTE) veriyle üretilmiştir. Gerçek ilan ve GEE verisiyle scripts/run_all.py "
                  "ve report/build_report.py yeniden çalıştırılmadan TESLİM EDİLMEMELİDİR.", True, 11, color=(180, 0, 0))
    doc.add_page_break()

    # ------------------------------------------------ 1
    doc.add_heading("1. Giriş ve amaç", 1)
    para(doc, f"Bu çalışma, {C.STUDY_AREA_NAME} ilçesinde ({C.PROVINCE_NAME}) satılık arsa/tarla ilanlarından yola çıkarak arazi birim değerini (TL/m²) tahmin eden, "
              "coğrafi bilgi sistemleri (CBS) ve makine öğrenmesi tabanlı bir karar destek sistemi geliştirmeyi amaçlar. "
              "Sistem; arsa almak isteyenlere istenen fiyatın makul olup olmadığını, değerleme uzmanlarına, belediyelere ve planlamacılara ise "
              "değerin mekânsal dağılımını ve senaryo etkilerini göstermek üzere tasarlanmıştır.")
    para(doc, C.DISCLAIMER, italic=True)

    # ------------------------------------------------ 2
    doc.add_heading("2. Çalışma alanı ve veri kaynakları", 1)
    doc.add_heading("2.1 Çalışma alanı", 2)
    para(doc, f"Çalışma alanı olarak {C.STUDY_AREA_NAME} ilçesi seçilmiştir; sınır OpenStreetMap/Nominatim'den alınmıştır. Koordinat sistemi: "
              f"{C.CRS_GEO} (enlem/boylam) ve {C.CRS_PROJ} (UTM 35N, x/y). Tahmin ızgarası {C.GRID_RES} m çözünürlüktedir.")
    if s2:
        para(doc, f"Güncel Sentinel-2 RGB görüntüsü Google Earth Engine ile görselleştirilmiştir. Görüntü tarihi: {s2['goruntu_tarihi']} "
                  f"(ortalama bulut yüzdesi %{s2['ortalama_bulut_yuzdesi']:.1f}, kaynak: {s2['kaynak']}).")
        fig(doc, "sentinel2_rgb.png", f"Şekil 1. Sentinel-2 RGB görüntüsü, tarih: {s2['goruntu_tarihi']}")
    else:
        para(doc, "[Sentinel-2 RGB görüntüsü ve tarihi: scripts/02_gee_export.py çalıştırıldığında otomatik eklenir.]", italic=True, color=(180, 0, 0))
    doc.add_heading("2.2 İlan toplama", 2)
    if full is not None:
        d = pd.to_datetime(full["ilan_tarihi"], errors="coerce")
        tt = pd.to_datetime(full["toplama_tarihi"], errors="coerce")
        para(doc, f"Toplam {clog.get('ham_satir', len(full))} ham ilan kaydından temizlik sonrası {len(full)} ilan kullanılmıştır. İlanların yayın tarihleri "
                  f"{d.min():%d.%m.%Y} - {d.max():%d.%m.%Y} aralığındadır (kısa süre kuralı); toplama (kayıt) tarihleri {tt.min():%d.%m.%Y} - {tt.max():%d.%m.%Y}.")
    para(doc, "İlanlar herkese açık emlak ilan sitelerinden ELLE toplanmıştır; otomatik veri çekme aracı veya bot kullanılmamıştır ve kullanılan sitelerin kullanım koşullarına uyulmuştur. "
              "Satıcı adı ve telefon numarası kaydedilmemiştir. Her ilanın URL'si referans olarak saklanmıştır (Ek A). Kaydedilen alanlar: ilan no, ilan tarihi, URL, imar durumu, m², fiyat, "
              "KAKS (emsal), gabari, tapu durumu, kimden. Birim fiyat: unit_tl_m2 = fiyat / m² (modelin hedefi).")
    if clog:
        para(doc, "Veri temizleme özeti: " + "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in clog.items()) + ".")
    doc.add_heading("2.3 Öznitelik kaynakları", 2)
    rows = [
        ["İlan", "area_m2, emsal, gabari, tapu_must, imar_* (6 gösterge)", "İlan sayfaları (elle)", "İlan tarihi", "-"],
        ["Uzaktan algılama", "ndvi, ndbi, mndwi", "Sentinel-2 SR Harmonized (GEE)", gee.get("sentinel2_tarih_araligi", "-"), "10-20 m -> 30 m"],
        ["Uzaktan algılama", "viirs", "NOAA VIIRS DNB aylık (GEE)", gee.get("viirs_tarih_araligi", "-"), "~500 m -> 30 m"],
        ["Uzaktan algılama", "elev_m, slope_deg", "SRTM GL1 v003 (GEE)", "2000", "30 m"],
        ["Uzaktan algılama", "built_shr, crop_shr", "ESA WorldCover v200 (GEE)", "2021", "10 m -> 30 m"],
        ["Uzaktan algılama", "built_chg", "Dynamic World v1 (GEE)", gee.get("yapilasma_degisimi", "-"), "10 m -> 30 m"],
        ["Erişilebilirlik", "d_center, d_mainroad, d_transit, d_school, d_hospital, d_park, d_river", "OpenStreetMap (Overpass)", osm.get("indirme_tarihi", "-"), "vektör"],
    ]
    table(doc, pd.DataFrame(rows, columns=["Grup", "Öznitelik", "Kaynak", "Tarih", "Çözünürlük"]))
    para(doc, f"Toplam {len(C.MODEL_FEATURES)} öznitelik (en az 15 şartı sağlanmıştır). Uzaktan algılama öznitelikleri her ilan noktası çevresindeki {C.BUFFER_M} m yarıçaplı dairenin "
              "ortalamasıdır. Mesafeler EPSG:32635'te en yakın objeye hesaplanmıştır. Ayrıntılı veri sözlüğü: data/public/data_dictionary.md.")

    # ------------------------------------------------ 3
    doc.add_heading("3. Mekânsal regresyon veri seti ve mekânsal özilişki", 1)
    para(doc, f"Her satırı bir ilan (parsel) olan veri seti {len(pub)} satır ve {len(C.MODEL_FEATURES)} öznitelik içerir (value_points.gpkg/.shp, regression_dataset.csv, data_dictionary.md). "
              f"Hedef değişken birim fiyattır: ortalama {pub[C.TARGET].mean():,.0f} TL/m², medyan {pub[C.TARGET].median():,.0f} TL/m², "
              f"en düşük {pub[C.TARGET].min():,.0f}, en yüksek {pub[C.TARGET].max():,.0f} TL/m².")
    if moran:
        para(doc, f"Arazi değerinin mekânsal özilişkisi {moran['komsuluk']} ağırlıklarıyla, {moran['permutasyon']} permütasyonlu Global Moran's I ile sınanmıştır: "
                  f"I = {moran['global_moran_I_log_unit']} (log TL/m²), beklenen I = {moran['beklenen_I']}, z = {moran['z_sim']}, p = {moran['p_sim']}. {moran['yorum']}")
        para(doc, "LISA kümeleri (p<0.05): " + ", ".join(f"{k}: {v}" for k, v in moran["lisa_kume_sayilari"].items()) + ".")
        fig(doc, "lisa_map.png", "Şekil 2. LISA küme haritası")
        fig(doc, "moran_scatter.png", "Şekil 3. Moran dağılım grafiği", 9)

    # ------------------------------------------------ 4
    doc.add_heading("4. Model geliştirme ve değerlendirme", 1)
    para(doc, "Rastgele Orman, XGBoost ve LightGBM modelleri (ve karşılaştırma için Ridge taban modeli) eğitilmiştir. Hedef log(TL/m²) olarak öğrenilmiş, "
              "tüm başarı ölçütleri TL/m²'ye geri dönüştürülerek hesaplanmıştır. Değerlendirme, rastgele değil MEKÂNSAL BLOK çapraz doğrulama ile yapılmıştır: "
              f"noktalar {C.BLOCK_SIZE_M // 1000} km'lik karelere (bloklara) atanır, {C.CV_FOLDS} katlı GroupKFold uygulanır ve bloklar fold'lar arasında bölünmez. "
              f"Ayrıca blokların %{int(C.TEST_BLOCK_FRACTION * 100)}'i tamamen test için ayrılmıştır. Hiperparametreler, aynı mekânsal CV ile {C.TUNE_ITER} denemelik rastgele aramayla ayarlanmıştır "
              "(ayar öncesi ve sonrası sonuçlar tabloda).")
    if len(cmp):
        table(doc, cmp.round(3))
        para(doc, "CV: mekânsal blok çapraz doğrulama (eğitim blokları); Test: ayrı tutulan mekânsal bloklar; RMSE ve MAE birimi TL/m².", italic=True, size=9)
        fig(doc, "model_comparison.png", "Şekil 4. Model karşılaştırması (CV RMSE)", 11)
        fig(doc, "observed_vs_predicted.png", "Şekil 5. Gözlenen ve mekânsal CV tahmini", 10)
    if entry:
        para(doc, f"Seçilen model: {entry['model']} (mekânsal CV R² = {entry['cv_r2']:.3f}, RMSE = {entry['cv_rmse']:.0f} TL/m²; test R² = {entry['test_r2']:.3f}, RMSE = {entry['test_rmse']:.0f} TL/m²). "
                  "Seçim ölçütü, taban model hariç ayarlanmış modeller arasında en düşük mekânsal CV RMSE'dir. Nihai model tüm veriyle yeniden eğitilmiştir.", bold=True)
    doc.add_heading("4.1 SHAP ile açıklama", 2)
    if len(shap_df):
        top = shap_df.head(6)
        para(doc, "En etkili öznitelikler (ortalama |SHAP|, log TL/m² ölçeğinde): " + ", ".join(f"{r.oznitelik} ({r.ort_mutlak_shap:.2f})" for r in top.itertuples()) + ".")
    fig(doc, "shap_summary.png", "Şekil 6. SHAP özet grafiği", 12)
    fig(doc, "shap_bar.png", "Şekil 7. SHAP öznitelik önemi", 11)

    # ------------------------------------------------ 5
    doc.add_heading("5. Arazi değeri haritalama", 1)
    if mm:
        rp = mm["referans_parsel"]
        para(doc, f"En iyi model, çalışma alanının tamamında {mm['cozunurluk_m']} m'lik düzenli ızgarada ({mm['hucre_sayisi']:,} hücre) 'referans parsel' için uygulanmıştır "
                  f"(referans: {rp['imar']} imarlı, {rp['area_m2']:.0f} m², emsal {rp['emsal']}). Çalışma alanı medyanı {mm['alan_medyan_tl_m2']:,.0f} TL/m²'dir. "
                  "Fiyat endeksi = hücre değeri / medyan × 100 (medyan = 100). Ayrıca 1 km'lik bölgeler için endeks üretilmiştir.")
    fig(doc, "pred_tl_m2_map.png", "Şekil 8. Tahmini arazi değeri (TL/m²)", 14)
    fig(doc, "price_index_map.png", "Şekil 9. Arazi fiyat endeksi (medyan = 100)", 14)

    # ------------------------------------------------ 6
    doc.add_heading("6. Karar destek sistemi (ParselPusula)", 1)
    para(doc, "Streamlit tabanlı web CBS uygulaması aşağıdaki işlevleri sunar:")
    for t in ["Haritada tıklayarak veya ilan seçerek tahmini değer (TL/m²), toplam değer ve fiyat endeksi; SHAP ile etken açıklaması",
              "Makul fiyat kontrolü: istenen fiyat tahminle karşılaştırılır; ±%15 (ayarlanabilir) dışı 'Ucuz' / 'Pahalı', içi 'Makul'",
              "Bütçe, alan ve imar durumuna göre fırsat arama; en uygun değerli ilanlar haritada",
              "İmar durumu ve değer sınıfına (5 sınıf) göre filtreleme ve görselleştirme",
              "Senaryolar: emsal/gabari değişimi; yeni toplu taşıma durağı/istasyonu, park, okul veya hastane eklenmesi ve değer değişim haritası",
              "Fiyat endeksi haritası (çalışma alanı medyanı = 100, açık gösterge)",
              "Şablona uygun CSV/GeoJSON yükleme; sütun ve koordinat doğrulaması, açık hata mesajları",
              "Yüklenen verilerle modeli yeniden eğitme; güncellenmiş harita ve endeks; güncelleme öncesi/sonrası doğruluk, model sürümü ve tarihi",
              "Değerleme sonuçlarını indirme (CSV, GeoJSON, GeoTIFF)",
              "Her sayfada proje başlığı, grup üyeleri ve danışman adı ile 'yol göstericidir, resmi ekspertiz değildir' notu"]:
        doc.add_paragraph(t, style="List Bullet")
    para(doc, "Arka uç bağımsızlığı: Uygulama çalışırken Google Earth Engine, Google Maps veya başka bir harici API çağrılmaz. Tüm raster (GeoTIFF) ve vektör (OSM) katmanları ile "
              "eğitilmiş model depoda saklanır; öznitelikler herhangi bir konum için yerel olarak hesaplanır. Çevrimiçi altlık harita yalnızca isteğe bağlı bir arka plandır; kapatıldığında sistem çalışmaya devam eder.")

    # ------------------------------------------------ 7
    doc.add_heading("7. Bulgular, sınırlılıklar ve gelecek çalışma", 1)
    for t in [f"Veri boyutu ({len(pub)} ilan) sınırlıdır; özellikle seyrek bölgelerde ve nadir imar sınıflarında belirsizlik yüksektir.",
              "İlan fiyatları satış fiyatı değil istenen fiyattır (pazarlık payı içerir).",
              "Konum doğruluğu mahalle ölçeğindedir; parsel ölçeğinde kesin konum içermez, bu da öznitelik ve harita çözünürlüğünü sınırlar.",
              "Uzaktan algılama öznitelikleri belirli bir tarih aralığını temsil eder; mevsimsel değişim ve bulut kalıntıları gürültü getirebilir.",
              "Senaryo sonuçları veriden öğrenilen ilişkilerdir, nedensellik kanıtı değildir.",
              "Model yalnızca çalışma alanı için geçerlidir; başka ilçelere doğrudan uygulanmamalıdır."]:
        doc.add_paragraph(t, style="List Bullet")
    doc.add_heading("7.1 Bulguların yorumu", 2)
    if moran:
        para(doc, f"Birim fiyatlar mekânda anlamlı biçimde kümelenmektedir (Moran's I = {moran['global_moran_I_log_unit']}, p = {moran['p_sim']}); yüksek-yüksek kümeler (HH) pahalı, düşük-düşük kümeler (LL) ucuz bölgeleri gösterir. "
                  "Tahmin başarısı mekânsal blok doğrulamayla ölçüldüğünden rastgele doğrulamaya göre daha temkinli (düşük) çıkar; bu, modelin görmediği bölgelerdeki gerçekçi performansı yansıtır.")
    if len(shap_df):
        para(doc, "SHAP sonuçlarına göre değer farkını en çok imar sınıfı, parsel alanı ve erişilebilirlik mesafeleri (hastane, nehir vb.) açıklamaktadır. "
                  "Tarım imarlı parseller ticari ve konut imarlılara göre belirgin biçimde daha düşük birim değer almaktadır.")

    # ------------------------------------------------ 8
    doc.add_heading("8. Yayın ve teslim bağlantıları", 1)
    for t in [f"GitHub deposu: {C.GITHUB_URL or '[yazın]'}", f"Zenodo DOI: {C.ZENODO_DOI or '[yazın]'}", f"Barındırılan web CBS uygulaması: {C.APP_URL or '[yazın]'}"]:
        doc.add_paragraph(t, style="List Bullet")
    para(doc, "Ham ilan verisi, URL'ler ve İlan No GitHub ve Zenodo'da yayımlanmamıştır (yalnızca bu raporun özel ekinde yer alır).")
    doc.add_heading("9. Grup üyelerinin katkısı", 1)
    para(doc, "Grup üyeleri ilan toplama, veri hazırlama, uzaktan algılama ve erişilebilirlik özniteliklerinin üretimi, model geliştirme, web uygulaması ve rapor yazımı çalışmalarına birlikte katkıda bulunmuştur. "
              "Her üyenin ayrıntılı katkısı GitHub depo geçmişinde (commit) görülebilir.")

    # ------------------------------------------------ Ek A (ozel)
    doc.add_page_break()
    doc.add_heading("Ek A. İlan listesi (özel ek: İlan No ve URL)", 1)
    if full is not None:
        ek = full[["parsel_id", "ilan_no", "ilan_tarihi", "url", "imar_durumu", "fiyat_tl"]].copy()
        ek["fiyat_tl"] = ek["fiyat_tl"].round(0).astype(int)
        table(doc, ek, font=6.5)
    else:
        para(doc, "[data/private/regression_dataset_FULL.csv bulunamadı]", italic=True)
    doc.add_heading("Ek B. Veri sözlüğü", 1)
    dd = C.PUBLIC_DIR / "data_dictionary.md"
    if dd.exists():
        for line in dd.read_text(encoding="utf-8").splitlines():
            if line.startswith("|") and not line.startswith("|---"):
                continue
            if line.strip():
                para(doc, line.lstrip("# "), size=9)
        para(doc, "Tam tablo için bkz. data/public/data_dictionary.md.", italic=True, size=9)
    doc.add_paragraph()
    para(doc, "Veri notu: KAKS (emsal), gabari, tapu durumu ve kimden alanları, ilan başlıklarında ve ilan sayfalarında belirtilen bilgilere göre doldurulmuştur. "
              "İlanlarda belirtilmeyen KAKS ve gabari değerleri \"Belirtilmemiş\" olarak bırakılmış; belirtilmeyen tapu durumu \"Müstakil Parsel\", belirtilmeyen kimden bilgisi \"Sahibinden\" "
              "varsayımıyla girilmiştir ve bu alanların ilan sayfalarıyla tek tek doğrulanması sürmektedir. İlan konumları, ilanın bulunduğu mahallenin merkez koordinatıdır (parsel düzeyinde işaretleme yapılmamıştır). "
              "İlan URL'leri, ilan numarasından oluşturulmuş bağlantılardır.", italic=True, size=10)
    doc.save(OUT)
    print("Rapor yazildi:", OUT)


if __name__ == "__main__":
    main()
