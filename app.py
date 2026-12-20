"""ParselPusula - Arsa Degerleme Karar Destek Sistemi (Streamlit).

Calisma: streamlit run app.py
Bu uygulama CALISIRKEN Google Earth Engine, Google Maps veya baska bir harici API cagirmaz.
Tum raster/vektor katmanlari ve model depodadir. Cevrimici altlik harita yalnizca istege baglidir.
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
import folium
import matplotlib
import plotly.express as px
from branca.colormap import LinearColormap
from streamlit_folium import st_folium

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
from src import appcore as A  # noqa: E402
from src import modeling as M  # noqa: E402
from src.geo import FeatureEngine, xy_to_lonlat, lonlat_to_xy  # noqa: E402
from src.gridmap import Grid, parcel_frame  # noqa: E402

st.set_page_config(page_title="ParselPusula | Arsa Değerleme", layout="wide", initial_sidebar_state="expanded")

CLASS_NAMES = ["Çok düşük", "Düşük", "Orta", "Yüksek", "Çok yüksek"]
CLASS_COLORS = ["#2c7bb6", "#7fb8da", "#e8e0a0", "#f4a259", "#c0392b"]
LABEL_COLORS = {"Ucuz": "#1a9850", "Makul": "#e0a800", "Pahalı": "#c0392b"}

st.markdown("""
<style>
.block-container {padding-top: 1.2rem;}
.pp-head {border-left: 6px solid #0f766e; padding: 6px 14px; background: #f1f7f6; border-radius: 4px; margin-bottom: 10px;}
.pp-brand {font-size: 0.8rem; letter-spacing: .14em; color: #0f766e; font-weight: 700;}
.pp-title {font-size: 1.25rem; font-weight: 700; color: #12302c; margin: 0;}
.pp-meta {font-size: 0.85rem; color: #35504c;}
.pp-badge {display:inline-block; padding: 4px 14px; border-radius: 4px; color: white; font-weight: 700; font-size: 1.1rem;}
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ onbellekli kaynaklar
@st.cache_resource(show_spinner="Katmanlar yükleniyor (ilk açılışta birkaç saniye sürer)...")
def get_engine():
    return FeatureEngine()


@st.cache_resource(show_spinner=False)
def get_grid():
    return Grid(get_engine())


def _token():
    p = A.active_dir() / "registry.json"
    return f"{p}|{p.stat().st_mtime}"


@st.cache_resource(show_spinner=False)
def _bundle(token):
    return M.load_bundle(A.active_dir())


def get_bundle():
    return _bundle(_token())


@st.cache_resource(show_spinner=False)
def _explainer(token):
    import shap
    return shap.TreeExplainer(_bundle(token)[0]["model"])


@st.cache_data(show_spinner=False)
def _scored(token):
    bundle, _ = _bundle(token)
    df = A.current_dataset().copy()
    df["pred_unit"] = M.predict_unit(bundle, df)
    df["pred_total"] = df["pred_unit"] * df["area_m2"]
    df["ratio"] = df[C.TARGET] / df["pred_unit"]
    df["etiket"] = df["ratio"].map(lambda r: "Ucuz" if r < 1 - C.PRICE_TOLERANCE else ("Pahalı" if r > 1 + C.PRICE_TOLERANCE else "Makul"))
    q = df["pred_unit"].quantile([0.2, 0.4, 0.6, 0.8]).values
    df["deger_sinifi"] = [CLASS_NAMES[int(np.searchsorted(q, v, side="right"))] for v in df["pred_unit"]]
    return df


def scored():
    return _scored(_token())


def maps_meta():
    d = A.maps_dir()
    return json.loads((d / "map_metadata.json").read_text(encoding="utf-8")), d


def medians():
    return A.current_dataset()[C.GEO_FEATURES].median()


# ------------------------------------------------------------------ ortak arayuz
def header():
    st.markdown(
        f"""<div class="pp-head"><div class="pp-brand">PARSELPUSULA</div>
        <p class="pp-title">{C.PROJECT_TITLE}</p>
        <div class="pp-meta">{C.COURSE}<br>
        Hazırlayanlar: {"; ".join(f"{n} ({no})" for n, no in C.STUDENTS)}<br>
        <b>{C.ADVISOR}</b></div></div>""", unsafe_allow_html=True)
    if C.DEMO_FLAG.exists():
        st.error("ÖRNEK (SAHTE) VERİ MODU: Bu sayfadaki sonuçlar gerçek ilanlardan üretilmedi; yalnızca sistemin çalıştığını denemek içindir.")
    st.info(C.DISCLAIMER)


def base_map(zoom=11, center=None, online=True):
    meta, _ = maps_meta()
    b = meta["bounds_latlon"]
    center = center or [(b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2]
    m = folium.Map(location=center, zoom_start=zoom, tiles=None, control_scale=True)
    folium.TileLayer("OpenStreetMap", name="Çevrimiçi altlık (isteğe bağlı)", show=online).add_to(m)
    eng = get_engine()
    if eng.area is not None:
        import geopandas as gpd
        gj = gpd.GeoSeries([eng.area_geo], crs=C.CRS_GEO).to_json()
        folium.GeoJson(gj, name="Çalışma alanı sınırı", style_function=lambda f: {"color": "#0f766e", "weight": 2, "fillOpacity": 0}).add_to(m)
    return m


def _cmap_legend(name, vmin, vmax, caption):
    cmap = matplotlib.colormaps[name]
    cols = [matplotlib.colors.to_hex(cmap(v)) for v in np.linspace(0, 1, 7)]
    return LinearColormap(cols, vmin=vmin, vmax=vmax, caption=caption)


def add_overlay(m, kind):
    meta, d = maps_meta()
    if kind == "Tahmin (TL/m²)":
        folium.raster_layers.ImageOverlay(str(d / "pred_overlay.png"), bounds=meta["bounds_latlon"], name="Tahmini değer (TL/m²)", opacity=0.85).add_to(m)
        _cmap_legend("YlOrRd", meta["vmin"], meta["vmax"], "Tahmini arazi değeri (TL/m², referans parsel)").add_to(m)
    elif kind == "Fiyat endeksi":
        folium.raster_layers.ImageOverlay(str(d / "index_overlay.png"), bounds=meta["bounds_latlon"], name="Fiyat endeksi", opacity=0.85).add_to(m)
        _cmap_legend("RdYlBu_r", meta["index_vmin"], meta["index_vmax"], "Fiyat endeksi (çalışma alanı medyanı = 100)").add_to(m)


def add_points(m, df, color_by="deger_sinifi", name="İlan noktaları"):
    fg = folium.FeatureGroup(name=name)
    for r in df.itertuples():
        if color_by == "deger_sinifi":
            col = CLASS_COLORS[CLASS_NAMES.index(r.deger_sinifi)]
        else:
            col = LABEL_COLORS[r.etiket]
        tip = (f"<b>{r.parsel_id}</b><br>{r.imar_durumu} | {r.area_m2:,.0f} m²<br>"
               f"İstenen: {getattr(r, C.TARGET):,.0f} TL/m² ({r.fiyat_tl:,.0f} TL)<br>Tahmin: {r.pred_unit:,.0f} TL/m²<br>"
               f"{r.etiket} | Değer sınıfı: {r.deger_sinifi}")
        folium.CircleMarker([r.latitude, r.longitude], radius=5, color="#222", weight=0.7, fill=True, fill_color=col,
                            fill_opacity=0.95, tooltip=folium.Tooltip(tip)).add_to(fg)
    fg.add_to(m)


def show_map(m, key, height=560):
    folium.LayerControl(collapsed=False).add_to(m)
    return st_folium(m, height=height, use_container_width=True, returned_objects=["last_clicked"], key=key)


def handle_click(out):
    """Haritada tiklanan noktayi oturuma yazar; degistiyse yeniden calistirir."""
    if out and out.get("last_clicked"):
        c = (round(out["last_clicked"]["lat"], 6), round(out["last_clicked"]["lng"], 6))
        if st.session_state.get("pt") != c:
            st.session_state["pt"] = c
            st.rerun()


def parcel_inputs(prefix, defaults=None):
    ref = get_bundle()[0]["reference"]
    d = {"area_m2": ref["area_m2"], "imar": ref["imar"], "emsal": ref["emsal"], "gabari": ref["gabari"], "tapu_must": 1}
    d.update(defaults or {})
    a = st.number_input("Parsel alanı (m²)", 50.0, 1_000_000.0, float(d["area_m2"]), 50.0, key=f"{prefix}_a")
    imar = st.selectbox("İmar durumu", C.IMAR_CLASSES, index=C.IMAR_CLASSES.index(d["imar"]), key=f"{prefix}_i")
    e = st.number_input("Emsal (KAKS)", 0.0, 5.0, float(d["emsal"]), 0.05, key=f"{prefix}_e")
    g = st.number_input("Gabari (kat)", 0.0, 30.0, float(d["gabari"]), 1.0, key=f"{prefix}_g")
    t = st.selectbox("Tapu durumu", ["Müstakil Parsel", "Hisseli Tapu"], index=0 if d["tapu_must"] else 1, key=f"{prefix}_t")
    return {"area_m2": a, "imar": imar, "emsal": e, "gabari": g, "tapu_must": int(t == "Müstakil Parsel")}


def predict_here(lat, lon, parcel, extra=None):
    eng = get_engine()
    bundle = get_bundle()[0]
    geo = eng.geo_features(lon, lat, extra)
    geo = geo.fillna(medians()).fillna(0)
    par = parcel_frame(1, parcel["area_m2"], parcel["imar"], parcel["emsal"], parcel["gabari"], parcel["tapu_must"])
    X = pd.concat([par, geo.reset_index(drop=True)], axis=1)
    return float(M.predict_unit(bundle, X)[0]), X


def explain(X):
    try:
        ex = _explainer(_token())
        sv = ex.shap_values(X[C.MODEL_FEATURES].astype("float64"))[0]
        t = pd.DataFrame({"Etken": C.MODEL_FEATURES, "Değer": X[C.MODEL_FEATURES].iloc[0].values, "Etki (%)": (np.exp(sv) - 1) * 100})
        t = t.reindex(t["Etki (%)"].abs().sort_values(ascending=False).index).head(8)
        fig = px.bar(t.iloc[::-1], x="Etki (%)", y="Etken", orientation="h", color=t.iloc[::-1]["Etki (%)"] > 0,
                     color_discrete_map={True: "#c0392b", False: "#2c7bb6"})
        fig.update_layout(showlegend=False, height=300, margin=dict(l=0, r=0, t=10, b=0))
        st.caption("Bu tahmini en çok etkileyen etkenler (SHAP; ortalama tahmine göre yüzde değişim)")
        st.plotly_chart(fig, width="stretch")
    except Exception as e:  # noqa: BLE001
        st.caption(f"Açıklama grafiği üretilemedi: {e}")


def result_card(unit, area, extra_text=""):
    meta, _ = maps_meta()
    c1, c2, c3 = st.columns(3)
    c1.metric("Tahmini değer", f"{unit:,.0f} TL/m²")
    c2.metric("Tahmini toplam", f"{unit * area:,.0f} TL")
    idx = unit / meta["alan_medyan_tl_m2"] * 100
    c3.metric("Fiyat endeksi", f"{idx:,.0f}", help="Çalışma alanı medyanı (referans parsel) = 100")
    if extra_text:
        st.caption(extra_text)


# ------------------------------------------------------------------ sayfalar
def page_map():
    st.subheader("Harita ve tahmin")
    st.write("Haritada bir yere tıklayın; parsel özelliklerini sağda girin, o konum için tahmini değeri görün.")
    left, right = st.columns([3, 2])
    with right:
        layer = st.radio("Harita katmanı", ["Tahmin (TL/m²)", "Fiyat endeksi", "Yok"], horizontal=True)
        show_pts = st.checkbox("İlan noktalarını göster (renk = değer sınıfı)", True)
        st.markdown("**Parsel özellikleri**")
        parcel = parcel_inputs("p1")
    with left:
        m = base_map(online=st.session_state.get("online", True))
        add_overlay(m, layer)
        if show_pts:
            add_points(m, scored())
        if "pt" in st.session_state:
            folium.Marker(list(st.session_state["pt"]), tooltip="Seçili nokta", icon=folium.Icon(color="green")).add_to(m)
        handle_click(show_map(m, "map1"))
        leg = " ".join(f"<span style='background:{c};padding:2px 8px;border-radius:3px;margin-right:4px'>{n}</span>" for n, c in zip(CLASS_NAMES, CLASS_COLORS))
        st.markdown("İlan değer sınıfı: " + leg, unsafe_allow_html=True)
    with right:
        st.markdown("**Seçili nokta**")
        df = scored()
        pick = st.selectbox("veya bir ilan seçin", ["-"] + df["parsel_id"].tolist(), key="pick1")
        if pick != "-":
            r = df[df.parsel_id == pick].iloc[0]
            st.write(f"{r.imar_durumu} | {r.area_m2:,.0f} m² | istenen {r[C.TARGET]:,.0f} TL/m² ({r.fiyat_tl:,.0f} TL)")
            st.write(f"Model tahmini: **{r.pred_unit:,.0f} TL/m²** | etiket: **{r.etiket}** | değer sınıfı: {r.deger_sinifi}")
            st.session_state["pt"] = (float(r.latitude), float(r.longitude))
        if "pt" not in st.session_state:
            st.info("Henüz nokta seçilmedi.")
            return
        lat, lon = st.session_state["pt"]
        eng = get_engine()
        if not eng.inside_area(lon, lat)[0]:
            st.warning(f"Seçili nokta çalışma alanı ({C.STUDY_AREA_NAME}) dışında; model burada güvenilir değildir.")
            return
        unit, X = predict_here(lat, lon, parcel)
        st.caption(f"Konum: {lat:.5f}, {lon:.5f}")
        result_card(unit, parcel["area_m2"])
        with st.expander("Konumun özellikleri (yerel katmanlardan hesaplandı)"):
            st.dataframe(X[C.GEO_FEATURES].T.rename(columns={0: "değer"}).round(3))
        explain(X)


def page_check():
    st.subheader("Makul fiyat kontrolü")
    tol = st.slider("Tolerans (±%)", 5, 30, int(C.PRICE_TOLERANCE * 100)) / 100
    mode = st.radio("Giriş şekli", ["Mevcut ilanı seç", "Yeni ilan gir"], horizontal=True)
    df = scored()
    left, right = st.columns([3, 2])
    if mode == "Mevcut ilanı seç":
        pid = st.selectbox("İlan", df["parsel_id"].tolist())
        r = df[df.parsel_id == pid].iloc[0]
        lat, lon = float(r.latitude), float(r.longitude)
        parcel = {"area_m2": r.area_m2, "imar": r.imar_durumu, "emsal": r.emsal, "gabari": r.gabari, "tapu_must": int(r.tapu_must)}
        asked_total = float(r.fiyat_tl)
        st.write(f"İlan bilgisi: {r.imar_durumu}, {r.area_m2:,.0f} m², istenen fiyat {asked_total:,.0f} TL")
    else:
        with right:
            if "pt" not in st.session_state:
                st.info("Önce haritadan konum seçin.")
            lat, lon = st.session_state.get("pt", (41.1590, 27.8000))
            lat = st.number_input("Enlem", 40.0, 42.0, float(lat), 0.0005, format="%.5f")
            lon = st.number_input("Boylam", 31.0, 34.0, float(lon), 0.0005, format="%.5f")
            parcel = parcel_inputs("p2")
            asked_total = st.number_input("İstenen toplam fiyat (TL)", 1000.0, 1e10, 1_000_000.0, 10000.0)
        with left:
            m = base_map(online=st.session_state.get("online", True))
            folium.Marker([lat, lon], icon=folium.Icon(color="green")).add_to(m)
            handle_click(show_map(m, "map2", 420))
    if not get_engine().inside_area(lon, lat)[0]:
        st.error(f"Nokta çalışma alanı ({C.STUDY_AREA_NAME}) dışında; değerlendirme yapılamaz.")
        return
    unit, X = predict_here(lat, lon, parcel)
    asked_unit = asked_total / parcel["area_m2"]
    label, diff = A.price_label(asked_unit, unit, tol)
    st.markdown(f"<span class='pp-badge' style='background:{LABEL_COLORS[label]}'>{label.upper()}</span> &nbsp; "
                f"İstenen fiyat tahminden <b>%{diff * 100:+.1f}</b> farklı", unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("İstenen birim fiyat", f"{asked_unit:,.0f} TL/m²")
    c2.metric("Tahmini birim değer", f"{unit:,.0f} TL/m²")
    c3.metric("Makul aralık", f"{unit * (1 - tol):,.0f} - {unit * (1 + tol):,.0f}")
    c4.metric("Makul toplam aralık", f"{unit * parcel['area_m2'] * (1 - tol) / 1e6:,.2f} - {unit * parcel['area_m2'] * (1 + tol) / 1e6:,.2f} Mn TL")
    st.caption("Ucuz: istenen < tahmin×(1−tolerans); Pahalı: istenen > tahmin×(1+tolerans); arası Makul.")
    explain(X)


def page_search():
    st.subheader("Fırsat arama")
    df = scored()
    c1, c2, c3 = st.columns(3)
    budget = c1.number_input("Azami bütçe (TL)", 0.0, 1e10, 3_000_000.0, 100_000.0)
    amin, amax = c2.slider("Alan (m²)", 0, int(df.area_m2.max()) + 1, (0, int(df.area_m2.quantile(0.95))))
    imars = c3.multiselect("İmar durumu", C.IMAR_CLASSES, default=C.IMAR_CLASSES)
    f = df[(df.fiyat_tl <= budget) & df.area_m2.between(amin, amax) & df.imar_durumu.isin(imars)].copy()
    st.write(f"{len(f)} ilan bulundu. Sıralama: istenen / tahmin oranı en düşük olan (en uygun değerli) başta.")
    if f.empty:
        return
    f = f.sort_values("ratio")
    m = base_map(online=st.session_state.get("online", True))
    add_points(m, f, color_by="etiket", name="Uygun ilanlar (yeşil=ucuz)")
    top = f.head(5)
    for i, r in enumerate(top.itertuples(), 1):
        folium.Marker([r.latitude, r.longitude], tooltip=f"#{i} {r.parsel_id}", icon=folium.Icon(color="green", icon="star")).add_to(m)
    show_map(m, "map3", 520)
    out = f[["parsel_id", "imar_durumu", "area_m2", "fiyat_tl", C.TARGET, "pred_unit", "ratio", "etiket"]].rename(columns={
        "parsel_id": "İlan", "imar_durumu": "İmar", "area_m2": "m²", "fiyat_tl": "Fiyat (TL)", C.TARGET: "İstenen TL/m²",
        "pred_unit": "Tahmin TL/m²", "ratio": "İstenen/Tahmin", "etiket": "Etiket"})
    st.dataframe(out.head(50).round(2), hide_index=True, width="stretch")


def page_filter():
    st.subheader("Filtrele ve görselleştir")
    df = scored()
    c1, c2 = st.columns(2)
    imars = c1.multiselect("İmar durumu", C.IMAR_CLASSES, default=C.IMAR_CLASSES)
    classes = c2.multiselect("Değer sınıfı", CLASS_NAMES, default=CLASS_NAMES)
    f = df[df.imar_durumu.isin(imars) & df.deger_sinifi.isin(classes)]
    st.write(f"{len(f)} / {len(df)} ilan gösteriliyor.")
    m = base_map(online=st.session_state.get("online", True))
    add_overlay(m, st.radio("Alt katman", ["Tahmin (TL/m²)", "Fiyat endeksi", "Yok"], index=2, horizontal=True))
    add_points(m, f)
    show_map(m, "map4", 520)
    a, b = st.columns(2)
    if len(f):
        g = f.groupby("imar_durumu").agg(adet=("parsel_id", "count"), ort_tahmin=("pred_unit", "mean"), ort_istenen=(C.TARGET, "mean")).reset_index()
        a.plotly_chart(px.bar(g, x="imar_durumu", y=["ort_istenen", "ort_tahmin"], barmode="group",
                              labels={"value": "TL/m²", "imar_durumu": "İmar", "variable": ""}, title="İmara göre ortalama birim fiyat"),
                       width="stretch")
        h = f.groupby("deger_sinifi").size().reindex(CLASS_NAMES).fillna(0).reset_index(name="adet")
        b.plotly_chart(px.bar(h, x="deger_sinifi", y="adet", color="deger_sinifi", color_discrete_sequence=CLASS_COLORS,
                              labels={"deger_sinifi": "Değer sınıfı"}, title="Değer sınıfına göre ilan sayısı"), width="stretch")


def _delta_png(arr, vmax):
    from PIL import Image
    rows = np.where(np.isfinite(arr).any(axis=1))[0]
    cols = np.where(np.isfinite(arr).any(axis=0))[0]
    r0, r1, c0, c1 = rows.min(), rows.max() + 1, cols.min(), cols.max() + 1
    sub = arr[r0:r1, c0:c1]
    norm = matplotlib.colors.Normalize(-vmax, vmax, clip=True)
    rgba = matplotlib.colormaps["RdBu_r"](norm(np.nan_to_num(sub)))
    rgba[..., 3] = np.where(np.isfinite(sub), 0.75, 0)
    buf = io.BytesIO()
    Image.fromarray((rgba * 255).astype("uint8")).save(buf, format="PNG")
    t = get_engine().rs.transform
    x0, x1 = t.c + c0 * t.a, t.c + c1 * t.a
    y0, y1 = t.f + r1 * t.e, t.f + r0 * t.e
    lon, lat = xy_to_lonlat([x0, x1], [y0, y1])
    return buf.getvalue(), [[float(lat[0]), float(lon[0])], [float(lat[1]), float(lon[1])]]


def page_scenario():
    st.subheader("Senaryo analizi")
    st.caption("Sonuçlar, modelin veriden öğrendiği ilişkilerdir (ilişki nedensellik değildir); planlama kararı yerine geçmez.")
    tab1, tab2 = st.tabs(["Emsal (KAKS) değiştir", "Yeni tesis ekle (durak, park, okul, hastane)"])
    df = scored()
    bundle = get_bundle()[0]
    with tab1:
        pid = st.selectbox("İlan", df["parsel_id"].tolist(), key="sc_pid")
        r = df[df.parsel_id == pid].iloc[0]
        c1, c2 = st.columns(2)
        ne = c1.slider("Yeni emsal (KAKS)", 0.0, 3.0, float(r.emsal), 0.05)
        ng = c2.slider("Yeni gabari (kat)", 0, 15, int(r.gabari))
        X0 = df[df.parsel_id == pid][C.MODEL_FEATURES].copy()
        X1 = X0.copy()
        X1["emsal"], X1["gabari"] = ne, ng
        p0, p1 = float(M.predict_unit(bundle, X0)[0]), float(M.predict_unit(bundle, X1)[0])
        a, b, c = st.columns(3)
        a.metric("Mevcut tahmin", f"{p0:,.0f} TL/m²")
        b.metric("Senaryo tahmini", f"{p1:,.0f} TL/m²", f"{(p1 / p0 - 1) * 100:+.1f}%")
        c.metric("Toplam değer değişimi", f"{(p1 - p0) * r.area_m2:,.0f} TL")
        st.caption("İlanın konumu ve diğer özellikleri sabit tutulur; yalnızca emsal ve gabari değiştirilir.")
    with tab2:
        kinds = {"Toplu taşıma durağı / istasyonu (ör. metro)": "transit", "Park": "park", "Okul": "school", "Hastane": "hospital"}
        kc, rc = st.columns(2)
        kind = kinds[kc.selectbox("Tesis türü", list(kinds))]
        rad = rc.slider("Gösterilecek yarıçap (km)", 1.0, 5.0, 3.0, 0.5)
        left, right = st.columns([3, 2])
        with left:
            st.write("Haritada tesisin yeri için tıklayın.")
            m = base_map(online=st.session_state.get("online", True))
            if "sc_pt" in st.session_state:
                folium.Marker(list(st.session_state["sc_pt"]), icon=folium.Icon(color="purple"), tooltip="Yeni tesis").add_to(m)
            out = show_map(m, "map5", 420)
            if out and out.get("last_clicked"):
                c = (round(out["last_clicked"]["lat"], 6), round(out["last_clicked"]["lng"], 6))
                if st.session_state.get("sc_pt") != c:
                    st.session_state["sc_pt"] = c
                    st.rerun()
        with right:
            if "sc_pt" not in st.session_state:
                st.info("Önce haritadan yer seçin.")
                return
            lat, lon = st.session_state["sc_pt"]
            if not get_engine().inside_area(lon, lat)[0]:
                st.warning("Nokta çalışma alanı dışında.")
                return
            if st.button("Senaryoyu hesapla", type="primary"):
                x, y = lonlat_to_xy(lon, lat)
                R = rad * 1000
                win = (float(x) - R, float(y) - R, float(x) + R, float(y) + R)
                grid = get_grid()
                ref = bundle["reference"]
                with st.spinner("Hesaplanıyor..."):
                    base = grid.predict(bundle, ref, window=win)
                    new = grid.predict(bundle, ref, extra_lonlat={kind: [[lon, lat]]}, window=win)
                    dpct = (new / base - 1) * 100
                    # ilan duzeyi (x,y mevcut): yeni mesafe = min(eski, yeni tesise mesafe)
                    d = df.copy()
                    dist_new = np.hypot(d["x"] - float(x), d["y"] - float(y))
                    col = C.ACCESS_LAYERS[kind]
                    Xn = d[C.MODEL_FEATURES].copy()
                    Xn[col] = np.minimum(Xn[col], dist_new)
                    d["yeni"] = M.predict_unit(bundle, Xn)
                    d["degisim"] = (d["yeni"] / d["pred_unit"] - 1) * 100
                st.session_state["sc_res"] = (dpct, d.loc[dist_new <= R, ["parsel_id", "imar_durumu", "area_m2", "pred_unit", "yeni", "degisim"]])
            if "sc_res" in st.session_state:
                dpct, near = st.session_state["sc_res"]
                v = dpct[np.isfinite(dpct)]
                st.metric("Pencerede ortalama değişim", f"{np.nanmean(v):+.2f}%")
                st.metric("En büyük artış", f"{np.nanmax(v):+.2f}%")
        if "sc_res" in st.session_state and "sc_pt" in st.session_state:
            dpct, near = st.session_state["sc_res"]
            vmax = max(1.0, float(np.nanpercentile(np.abs(dpct), 99)))
            png, bounds = _delta_png(dpct, vmax)
            m = base_map(zoom=13, center=list(st.session_state["sc_pt"]), online=st.session_state.get("online", True))
            import base64
            folium.raster_layers.ImageOverlay("data:image/png;base64," + base64.b64encode(png).decode(), bounds=bounds, name="Değişim (%)", opacity=1).add_to(m)
            folium.Marker(list(st.session_state["sc_pt"]), icon=folium.Icon(color="purple"), tooltip="Yeni tesis").add_to(m)
            _cmap_legend("RdBu_r", -vmax, vmax, "Tahmini değer değişimi (%, referans parsel)").add_to(m)
            show_map(m, "map5b", 480)
            st.markdown("**Yarıçap içindeki ilanlarda tahmin değişimi**")
            st.dataframe(near.sort_values("degisim", ascending=False).head(15).round(2), hide_index=True, width="stretch")


def page_index():
    st.subheader("Arazi fiyat endeksi haritası")
    meta, d = maps_meta()
    st.write(f"Endeks = bölgenin tahmini TL/m² değeri ÷ çalışma alanı medyanı × 100. **Çalışma alanı medyanı = 100.** "
             f"(Medyan, referans parsel için {meta['alan_medyan_tl_m2']:,.0f} TL/m²; referans parsel: "
             f"{meta['referans_parsel']['imar']}, {meta['referans_parsel']['area_m2']:,.0f} m².) 100'ün üstü ortalamadan pahalı bölgedir.")
    import geopandas as gpd
    z = gpd.read_file(d / "index_zones.geojson")
    m = base_map(online=st.session_state.get("online", True))
    add_overlay(m, "Fiyat endeksi")
    cmap = _cmap_legend("RdYlBu_r", meta["index_vmin"], meta["index_vmax"], "Bölge endeksi")
    folium.GeoJson(z.to_json(), name=f"{C.INDEX_CELL_M // 1000} km'lik bölgeler",
                   style_function=lambda f: {"fillColor": cmap(min(max(f["properties"]["endeks"], meta["index_vmin"]), meta["index_vmax"])),
                                             "color": "#444", "weight": 0.4, "fillOpacity": 0.0},
                   tooltip=folium.GeoJsonTooltip(["bolge", "medyan_tl_m2", "endeks"], aliases=["Bölge", "Medyan TL/m²", "Endeks"])).add_to(m)
    show_map(m, "map6", 560)
    t = z.drop(columns="geometry").sort_values("endeks", ascending=False)
    a, b = st.columns(2)
    a.markdown("**En yüksek endeksli bölgeler**")
    a.dataframe(t.head(8), hide_index=True)
    b.markdown("**En düşük endeksli bölgeler**")
    b.dataframe(t.tail(8).iloc[::-1], hide_index=True)


def page_upload():
    st.subheader("Yeni veri yükle ve modeli güncelle")
    st.write("Şablona uygun CSV veya GeoJSON (Point) yükleyin. Öznitelikler (uzaktan algılama, mesafeler) konumdan sistem tarafından, "
             "depodaki yerel katmanlardan hesaplanır. İsterseniz sütunlarda hazır öznitelik de verebilirsiniz "
             f"({', '.join(C.GEO_FEATURES[:3])}, ...); verilen değer hesaplananın yerine geçer.")
    st.download_button("Şablonu indir (CSV)", A.template_csv(), "ilan_sablonu.csv", "text/csv")
    with st.expander("Sütun açıklamaları"):
        st.markdown("- **latitude, longitude**: parsel merkez koordinatı (derece, EPSG:4326)\n- **m2**: alan\n- **fiyat_tl**: toplam istenen fiyat\n"
                    f"- **imar_durumu**: {', '.join(C.IMAR_CLASSES)} (serbest metin tanınır)\n- **kaks_emsal, gabari, tapu_durumu, ilan_tarihi**: isteğe bağlı\n"
                    "- GeoJSON'da özellikler `properties` içinde, konum Point geometrisindedir.")
    up = st.file_uploader("Dosya (.csv, .geojson)", type=["csv", "geojson", "json"])
    if up is not None:
        try:
            raw = A.read_upload(up.name, up.getvalue())
        except Exception as e:  # noqa: BLE001
            st.error(f"Dosya okunamadı: {e}")
            return
        clean, errs, warns = A.validate_upload(raw, get_engine())
        st.write(f"Okunan satır: {len(raw)} | geçerli: {len(clean)} | hatalı: {len(raw) - len(clean)}")
        for w in warns:
            st.warning(w)
        if errs:
            with st.expander(f"Hata mesajları ({len(errs)})", expanded=len(clean) == 0):
                for e in errs[:200]:
                    st.error(e)
        if len(clean):
            st.dataframe(clean.head(20), hide_index=True)
            if st.button("Modeli bu verilerle yeniden eğit", type="primary"):
                with st.spinner("Öznitelikler hesaplanıyor, model eğitiliyor, haritalar yenileniyor (1-2 dk)..."):
                    eng = get_engine()
                    prefix = f"U{len(M.load_registry(A.active_dir())) + 1}-"
                    new_rows = A.build_new_rows(clean.reset_index(drop=True), eng, medians(), prefix)
                    st.session_state["retrain"] = A.retrain(new_rows, eng, log=lambda *_: None)
                    st.cache_data.clear()
                st.success("Model güncellendi.")
                st.rerun()
    res = st.session_state.get("retrain")
    if res:
        st.markdown(f"### Güncelleme sonucu: model sürümü **{res['version']}** ({res['entry']['date']})")
        b, a = res["before"], res["entry"]
        t = pd.DataFrame({"": ["Sürüm", "Model", "İlan sayısı", "Mekansal CV R²", "Mekansal CV RMSE (TL/m²)", "Test R²", "Test RMSE (TL/m²)"],
                          "Güncelleme ÖNCESİ": [b["version"], b["model"], b["n"], round(b["cv_r2"], 3), round(b["cv_rmse"]), round(b["test_r2"], 3), round(b["test_rmse"])],
                          "Güncelleme SONRASI": [a["version"], a["model"], a["n"], round(a["cv_r2"], 3), round(a["cv_rmse"]), round(a["test_r2"], 3), round(a["test_rmse"])]})
        st.dataframe(t, hide_index=True)
        if res["old_on_new"]:
            o = res["old_on_new"]
            st.caption(f"Eski model, yeni yüklenen {o['n']} ilanı hiç görmeden tahmin etseydi: R² = {o['r2']:.3f}, RMSE = {o['rmse']:.0f} TL/m².")
        st.caption("Önce/sonra farklı veri üzerinde ölçüldüğünden doğrudan kıyas yaklaşıktır. Güncellenmiş haritalar ve fiyat endeksi 'Fiyat endeksi' ve 'Harita' sayfalarında görünür.")
    st.markdown("### Model sürümleri")
    reg = M.load_registry(A.active_dir())
    st.dataframe(pd.DataFrame(reg)[["version", "date", "model", "n", "cv_r2", "cv_rmse", "test_r2", "test_rmse", "veri"]].round(3), hide_index=True)
    if (C.RUNTIME_DIR / "registry.json").exists() and st.button("İlk sürüme (teslim edilen model) dön"):
        A.reset_runtime()
        st.session_state.pop("retrain", None)
        st.cache_data.clear()
        st.rerun()
    st.caption("Not: Barındırıcıda (ör. Streamlit Cloud) yapılan güncellemeler geçicidir; uygulama yeniden başlayınca ilk sürüm yüklenir.")


def page_model():
    st.subheader("Model ve analizler")
    _, entry = get_bundle()
    st.write(f"Etkin model: **{entry['model']}** | sürüm {entry['version']} | {entry['date']} | {entry['n']} ilan")
    tbl = C.TABLE_DIR / "model_comparison.csv"
    cmp_runtime = C.RUNTIME_DIR / f"comparison_{entry['version']}.csv"
    p = cmp_runtime if cmp_runtime.exists() else tbl
    if p.exists():
        st.markdown("**Model karşılaştırma tablosu** (CV: mekansal blok çapraz doğrulama; Test: ayrı tutulan mekansal bloklar)")
        st.dataframe(pd.read_csv(p).round(3), hide_index=True)
    mo = C.TABLE_DIR / "moran_results.json"
    if mo.exists():
        r = json.loads(mo.read_text(encoding="utf-8"))
        st.markdown(f"**Mekansal özilişki:** Global Moran's I (log TL/m²) = **{r['global_moran_I_log_unit']}**, p = {r['p_sim']}, z = {r['z_sim']}. {r['yorum']}")
    figs = [("observed_vs_predicted.png", "Gözlenen / tahmin"), ("model_comparison.png", "Model karşılaştırma"),
            ("shap_summary.png", "SHAP özet"), ("shap_bar.png", "SHAP önem sırası"), ("lisa_map.png", "LISA haritası"), ("moran_scatter.png", "Moran grafiği")]
    cols = st.columns(2)
    for i, (f, cap) in enumerate(figs):
        if (C.FIG_DIR / f).exists():
            cols[i % 2].image(str(C.FIG_DIR / f), caption=cap)
    img = C.FIG_DIR / "sentinel2_rgb.png"
    if img.exists():
        st.image(str(img), caption="Sentinel-2 RGB görüntüsü (tarih için docs/ve outputs/figures/sentinel2_info.json)")
    st.markdown("**Veri kaynakları:** ilanlar elle toplanmıştır (kişisel veri yok); uzaktan algılama: Sentinel-2 SR, VIIRS, SRTM, ESA WorldCover, Dynamic World (Google Earth Engine, hazırlık aşamasında); "
                "erişilebilirlik: OpenStreetMap. Ayrıntı için `data/public/data_dictionary.md`.")


def page_download():
    st.subheader("Değerleme sonuçlarını indir")
    meta, d = maps_meta()
    df = scored()
    out = df[["parsel_id", "latitude", "longitude", "imar_durumu", "area_m2", "fiyat_tl", C.TARGET, "pred_unit", "pred_total", "ratio", "etiket", "deger_sinifi"]].copy()
    out.columns = ["parsel_id", "enlem", "boylam", "imar", "m2", "istenen_fiyat_tl", "istenen_tl_m2", "tahmin_tl_m2", "tahmin_toplam_tl", "istenen_tahmin_orani", "etiket", "deger_sinifi"]
    out["not"] = C.DISCLAIMER
    st.download_button("İlan değerleme tablosu (CSV)", out.to_csv(index=False).encode("utf-8-sig"), "ilan_degerleme.csv", "text/csv")
    for fname, label in [("index_zones.geojson", "Bölge fiyat endeksi (GeoJSON)"), ("pred_tl_m2.tif", "Tahmin rasteri 30 m (GeoTIFF, TL/m²)"),
                         ("price_index.tif", "Fiyat endeksi rasteri (GeoTIFF)")]:
        if (d / fname).exists():
            st.download_button(label, (d / fname).read_bytes(), fname)
    st.caption(f"Model sürümü: {meta['model_surumu']} ({meta['model']}) | harita tarihi: {meta['tarih']}")
    st.caption(C.DISCLAIMER)


def _fix_location(cur, path):
    """Mahalle merkezine konmuş bir ilanın konumunu haritadan tıklayarak düzeltir (ve KAKS/tapu vb. ekler)."""
    if "konum_kaynagi" not in cur.columns:
        cur["konum_kaynagi"] = "haritadan_tiklama"
    todo = cur[cur["konum_kaynagi"] == "mahalle_merkezi"]
    st.caption(f"Konumu henüz mahalle merkezi olan ilan sayısı: {len(todo)} / {len(cur)}")
    if todo.empty:
        st.success("Tüm ilanların konumu düzeltilmiş.")
        return
    labels = {str(r.ilan_no): f"{r.ilan_no} | {r.mahalle} | {r.imar_durumu} | {r.m2:,.0f} m² | {r.fiyat_tl:,.0f} TL"
              for r in todo.itertuples()}
    no = st.selectbox("Düzeltilecek ilan", list(labels), format_func=lambda k: labels[k])
    row = cur[cur["ilan_no"].astype(str) == no].iloc[0]
    center = [float(row.latitude), float(row.longitude)]
    m = base_map(zoom=14, center=center, online=st.session_state.get("online", True))
    pt = st.session_state.get("pt_fix")
    folium.CircleMarker(center, radius=6, color="#999", tooltip="Mahalle merkezi (eski konum)").add_to(m)
    if pt:
        folium.Marker(pt, tooltip="Yeni konum").add_to(m)
    out = show_map(m, "fix_map", 460)
    if out and out.get("last_clicked"):
        c = (round(out["last_clicked"]["lat"], 6), round(out["last_clicked"]["lng"], 6))
        if st.session_state.get("pt_fix") != c:
            st.session_state["pt_fix"] = c
            st.rerun()
    st.caption(f"Yeni koordinat: {pt[0]}, {pt[1]}" if pt else "Haritada parselin yerine tıklayın.")
    with st.form("fix", clear_on_submit=True):
        a, b, c, d = st.columns(4)
        kaks = a.number_input("KAKS / emsal", 0.0, 5.0, 0.0, 0.05)
        gabari = b.number_input("Gabari (kat)", 0, 30, 0)
        tapu = c.selectbox("Tapu durumu", [""] + C.TAPU_CLASSES)
        kimden = d.selectbox("Kimden", [""] + C.KIMDEN_CLASSES)
        url = st.text_input("İlan bağlantısı (isteğe bağlı)")
        ok = st.form_submit_button("Konumu kaydet")
    if ok:
        if not pt:
            st.error("Önce haritadan nokta seçin.")
            return
        from shapely.geometry import Point
        eng = get_engine()
        if eng.area is not None and not eng.area_geo.contains(Point(pt[1], pt[0])):
            st.error("Seçilen nokta çalışma alanı (Çorlu) dışında.")
            return
        i = cur.index[cur["ilan_no"].astype(str) == no][0]
        cur.loc[i, ["latitude", "longitude", "konum_kaynagi"]] = [pt[0], pt[1], "haritadan_tiklama"]
        if kaks > 0:
            cur.loc[i, "kaks_emsal"] = kaks
        if gabari > 0:
            cur.loc[i, "gabari"] = gabari
        if tapu:
            cur.loc[i, "tapu_durumu"] = tapu
        if kimden:
            cur.loc[i, "kimden"] = kimden
        if url.strip():
            cur.loc[i, "url"] = url.strip()
        cur.to_csv(path, index=False, encoding="utf-8-sig")
        st.session_state.pop("pt_fix", None)
        st.success("Konum güncellendi. Sıradaki ilana geçebilirsiniz.")
        st.rerun()


def page_entry():
    st.subheader("İlan girişi (elle toplanan gerçek ilanlar)")
    st.write("İlanı kendiniz inceleyip bilgileri forma yazın. Haritada parselin bulunduğu yere tıklayın; koordinat otomatik dolar. "
             "Kayıtlar `data/raw/listings_gercek.csv` dosyasına eklenir (bu dosya GitHub'a girmez).")
    path = C.RAW_DIR / "listings_gercek.csv"
    cols = ["ilan_no", "ilan_tarihi", "url", "toplama_tarihi", "mahalle", "imar_durumu", "m2", "fiyat_tl",
            "kaks_emsal", "gabari", "tapu_durumu", "kimden", "latitude", "longitude"]
    cur = pd.read_csv(path, encoding="utf-8-sig") if path.exists() else pd.DataFrame(columns=cols)
    st.metric("Kayıtlı ilan sayısı", len(cur))
    mode = st.radio("İşlem", ["Yeni ilan ekle", "Mevcut ilanın konumunu düzelt"], horizontal=True)
    if mode == "Mevcut ilanın konumunu düzelt":
        _fix_location(cur, path)
        return
    m = base_map(zoom=12, online=st.session_state.get("online", True))
    pt = st.session_state.get("pt")
    if pt:
        folium.Marker(pt, tooltip="Seçilen nokta").add_to(m)
    handle_click(show_map(m, "entry_map", 420))
    if pt:
        st.caption(f"Seçilen koordinat: {pt[0]}, {pt[1]}")
    else:
        st.info("Önce haritadan bir nokta seçin.")
    with st.form("entry", clear_on_submit=True):
        a, b, c = st.columns(3)
        ilan_no = a.text_input("İlan no")
        ilan_tarihi = b.date_input("İlan tarihi")
        mahalle = c.text_input("Mahalle / köy")
        url = st.text_input("İlan bağlantısı (URL)")
        d, e, f = st.columns(3)
        imar = d.selectbox("İmar durumu", C.IMAR_CLASSES)
        m2 = e.number_input("Alan (m²)", min_value=0.0, step=10.0)
        fiyat = f.number_input("Fiyat (TL)", min_value=0.0, step=1000.0)
        g, h, i, j = st.columns(4)
        kaks = g.number_input("KAKS / emsal", min_value=0.0, max_value=5.0, value=0.0, step=0.05)
        gabari = h.number_input("Gabari (kat)", min_value=0, max_value=30, value=0)
        tapu = i.selectbox("Tapu durumu", C.TAPU_CLASSES)
        kimden = j.selectbox("Kimden", C.KIMDEN_CLASSES)
        ok = st.form_submit_button("Kaydet")
    if ok:
        errs = []
        if not pt:
            errs.append("Haritadan nokta seçilmedi.")
        if not ilan_no.strip():
            errs.append("İlan no boş.")
        if not url.strip():
            errs.append("URL boş.")
        if m2 <= 0 or fiyat <= 0:
            errs.append("Alan ve fiyat sıfırdan büyük olmalı.")
        if ilan_no.strip() and ilan_no.strip() in set(cur["ilan_no"].astype(str)):
            errs.append("Bu ilan numarası zaten kayıtlı.")
        if pt and get_engine().area is not None:
            from shapely.geometry import Point
            if not get_engine().area_geo.contains(Point(pt[1], pt[0])):
                errs.append("Seçilen nokta çalışma alanı (Çorlu) dışında.")
        if errs:
            for x in errs:
                st.error(x)
        else:
            row = dict(ilan_no=ilan_no.strip(), ilan_tarihi=str(ilan_tarihi), url=url.strip(),
                       toplama_tarihi=str(pd.Timestamp.today().date()), mahalle=mahalle.strip(), imar_durumu=imar,
                       m2=m2, fiyat_tl=fiyat, kaks_emsal=kaks, gabari=gabari, tapu_durumu=tapu, kimden=kimden,
                       latitude=pt[0], longitude=pt[1], konum_kaynagi="haritadan_tiklama")
            C.RAW_DIR.mkdir(parents=True, exist_ok=True)
            pd.concat([cur, pd.DataFrame([row])], ignore_index=True).to_csv(path, index=False, encoding="utf-8-sig")
            st.success(f"Kaydedildi. Birim fiyat: {fiyat / m2:,.0f} TL/m². Toplam: {len(cur) + 1} ilan.")
    if len(cur):
        st.dataframe(cur.drop(columns=["url"]).tail(15), width="stretch")


# ------------------------------------------------------------------ yonlendirme
PAGES = {
    "Harita ve tahmin": page_map, "Makul fiyat kontrolü": page_check, "Fırsat arama": page_search,
    "Filtrele ve görselleştir": page_filter, "Senaryo analizi": page_scenario, "Fiyat endeksi haritası": page_index,
    "İlan girişi": page_entry, "Veri yükle ve modeli güncelle": page_upload, "Model ve analizler": page_model, "Sonuçları indir": page_download,
}

with st.sidebar:
    st.markdown("### ParselPusula")
    page = st.radio("Sayfa", list(PAGES))
    st.checkbox("Çevrimiçi altlık haritayı göster (isteğe bağlı)", True, key="online",
                help="Kapalıyken de sistem tam çalışır; yalnızca arka plan harita görünmez.")
    try:
        _, ent = get_bundle()
        st.caption(f"Model: {ent['model']} ({ent['version']}, {ent['date']})")
    except Exception:  # noqa: BLE001
        pass
    if C.GITHUB_URL:
        st.markdown(f"[GitHub deposu]({C.GITHUB_URL})")
    if C.ZENODO_DOI:
        st.markdown(f"[Zenodo DOI: {C.ZENODO_DOI}](https://doi.org/{C.ZENODO_DOI})")

header()
try:
    PAGES[page]()
except FileNotFoundError as e:
    st.error(f"Gerekli dosya bulunamadı: {e}")
    st.stop()
