"""1. adim: Calisma alani siniri (Nominatim) ve erisilebilirlik katmanlari (OpenStreetMap / Overpass).

Bu betik yalnizca VERI HAZIRLAMA asamasinda calisir; web uygulamasi calisirken internet gerekmez.
Cikti:
  data/layers/vectors/study_area.gpkg  (katman: boundary)
  data/layers/vectors/osm_layers.gpkg  (center, mainroad, transit, school, hospital, park, river)
  data/layers/vectors/osm_metadata.json (indirme tarihi, kaynak, sayilar)
"""
import json
import sys
import time
from datetime import date
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import LineString, Point, Polygon, box, shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402

C.utf8_stdout()
C.ensure_dirs()

UA = {"User-Agent": "arsa-degerleme-ders-projesi/1.0 (akademik ders projesi)"}
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]


def get_boundary():
    r = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": C.NOMINATIM_QUERY, "format": "jsonv2", "polygon_geojson": 1, "limit": 5, "accept-language": "tr"},
        headers=UA, timeout=60,
    )
    r.raise_for_status()
    for item in r.json():
        gj = item.get("geojson")
        if gj and gj["type"] in ("Polygon", "MultiPolygon") and item.get("osm_type") == "relation":
            geom = shape(gj)
            print(f"Sinir bulundu: {item['display_name']}")
            return geom, (float(item["lat"]), float(item["lon"]))
    raise RuntimeError("Nominatim'de sinir poligonu bulunamadi; NOMINATIM_QUERY degerini degistirin.")


def overpass(query):
    last = None
    for url in OVERPASS:
        for attempt in range(3):
            try:
                r = requests.post(url, data={"data": query}, headers=UA, timeout=240)
                if r.status_code == 200:
                    return r.json()
                last = f"{url} -> HTTP {r.status_code}"
            except (requests.RequestException, ValueError) as e:
                last = f"{url} -> {e}"
            time.sleep(15 * (attempt + 1))  # sunucu mesgulse bekle
    raise RuntimeError(f"Overpass yanit vermedi: {last}")


def elements_to_gdf(data):
    rows = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        t = el["type"]
        geom = None
        if t == "node":
            geom = Point(el["lon"], el["lat"])
        elif t == "way" and el.get("geometry"):
            pts = [(p["lon"], p["lat"]) for p in el["geometry"]]
            if len(pts) >= 4 and pts[0] == pts[-1]:
                geom = Polygon(pts)
            elif len(pts) >= 2:
                geom = LineString(pts)
        elif t == "relation" and el.get("bounds"):
            b = el["bounds"]
            geom = Point((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2)
        if geom is not None and not geom.is_empty:
            rows.append({"osm_id": el["id"], "osm_type": t, "name": tags.get("name", ""), "geometry": geom})
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=C.CRS_GEO) if rows else gpd.GeoDataFrame(
        {"osm_id": [], "osm_type": [], "name": []}, geometry=[], crs=C.CRS_GEO)


def main():
    boundary, nominatim_center = get_boundary()
    gpd.GeoDataFrame({"name": [C.STUDY_AREA_NAME]}, geometry=[boundary], crs=C.CRS_GEO).to_file(
        C.STUDY_AREA_GPKG, layer="boundary", driver="GPKG")
    minx, miny, maxx, maxy = boundary.bounds
    pad = 0.03  # sinir disindaki yakin tesisler de mesafeyi etkiler
    bbox = f"{miny - pad},{minx - pad},{maxy + pad},{maxx + pad}"  # S,W,N,E
    print("Calisma alani sinir kutusu:", bbox)

    queries = {
        "mainroad": ('way["highway"~"^(motorway|trunk|primary|secondary|motorway_link|trunk_link|primary_link|secondary_link)$"]', "ana yollar"),
        "transit": ('(node["highway"="bus_stop"];node["public_transport"~"^(platform|stop_position|station)$"];node["railway"~"^(station|halt|tram_stop)$"];node["amenity"="bus_station"];)', "toplu tasima"),
        "school": ('(node["amenity"~"^(school|university|college)$"];way["amenity"~"^(school|university|college)$"];)', "okullar"),
        "hospital": ('(node["amenity"~"^(hospital|clinic)$"];way["amenity"~"^(hospital|clinic)$"];node["healthcare"="hospital"];way["healthcare"="hospital"];)', "hastaneler"),
        "park": ('(way["leisure"~"^(park|garden)$"];node["leisure"~"^(park|garden)$"];way["landuse"="recreation_ground"];)', "parklar"),
        "industry": ('(way["landuse"="industrial"];)', "sanayi alanlari / OSB"),
        "river": ('way["waterway"~"^(river|stream|canal)$"]', "nehir/dere"),
    }
    meta = {"indirme_tarihi": str(date.today()), "kaynak": "OpenStreetMap katkicilari (ODbL), Overpass API",
            "sinir_kaynagi": "Nominatim / OpenStreetMap", "bbox_SWNE": bbox, "katmanlar": {}}

    have = set(gpd.list_layers(C.OSM_GPKG)["name"]) if C.OSM_GPKG.exists() and "--force" not in sys.argv else set()
    if have:
        print("Mevcut katmanlar atlanacak (yeniden indirmek icin --force):", sorted(have))
    # sehir merkezi
    center_q = f'[out:json][timeout:120];(node["place"~"^(town|city)$"]["name"="{C.STUDY_AREA_NAME}"];);out;'
    cgdf = gpd.read_file(C.OSM_GPKG, layer="center") if "center" in have else elements_to_gdf(overpass(center_q))
    if len(cgdf):
        cgdf = cgdf.iloc[[0]]
        print("Merkez: OSM place=town dugumu kullanildi.")
    else:
        cgdf = gpd.GeoDataFrame({"osm_id": [0], "osm_type": ["nominatim"], "name": [C.STUDY_AREA_NAME]},
                                geometry=[Point(nominatim_center[1], nominatim_center[0])], crs=C.CRS_GEO)
        print("Merkez: Nominatim koordinati kullanildi.")
    if "center" not in have:
        cgdf.to_file(C.OSM_GPKG, layer="center", driver="GPKG")
    meta["katmanlar"]["center"] = {"adet": len(cgdf), "aciklama": "ilce merkezi"}

    for name, (filt, label) in queries.items():
        if name in have:
            meta["katmanlar"][name] = {"adet": len(gpd.read_file(C.OSM_GPKG, layer=name)), "aciklama": label}
            continue
        # her ifadeye sinir kutusu ekle: node["x"="y"](S,W,N,E);
        parts = "".join(f"{p}({bbox});" for p in _split_parts(filt))
        q = f"[out:json][timeout:180];({parts});out geom;"
        data = overpass(q)
        gdf = elements_to_gdf(data)
        gdf.to_file(C.OSM_GPKG, layer=name, driver="GPKG")
        meta["katmanlar"][name] = {"adet": len(gdf), "aciklama": label}
        print(f"{name:9s}: {len(gdf):5d} obje ({label})")
        time.sleep(2)

    (C.VECTOR_DIR / "osm_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Tamam ->", C.OSM_GPKG)


def _split_parts(filt: str):
    """'(a;b;)' veya 'a' bicimindeki sorgu parcasini ayri ifadelere boler."""
    f = filt.strip()
    if f.startswith("(") and f.endswith(")"):
        f = f[1:-1]
    return [p for p in f.split(";") if p.strip()]


if __name__ == "__main__":
    main()
