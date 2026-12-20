// ALTERNATIF: Python yerine Google Earth Engine Code Editor (code.earthengine.google.com) icin betik.
// 1) Betigi yapistirin, "Run" deyin. 2) Sag panelde "Tasks" sekmesinde "gee_stack" ve "s2_rgb" icin RUN'a basin.
// 3) Google Drive'dan indirilen gee_stack.tif dosyasini  data/layers/rasters/gee_stack.tif  olarak kaydedin.
// 4) Konsolda yazan tarihleri (Sentinel-2 araligi, RGB tarihi) rapora ve data/layers/rasters/gee_metadata.json dosyasina yazin.
// Izgara: EPSG:32635, 30 m, 1168 x 855 piksel (config + scripts/02_gee_export.py ile ayni).

var X0 = 551100, Y1 = 4564620, W = 1168, H = 855, RES = 30, CRS = 'EPSG:32635';
var START = '2026-05-01', END = '2026-09-30';          // Sentinel-2 donemi
var VSTART = '2025-01-01', VEND = '2025-12-31';         // VIIRS donemi
var BASE_YEAR = '2018';                                 // yapilasma degisimi icin eski donem
var transform = [RES, 0, X0, 0, -RES, Y1];
var region = ee.Geometry.Rectangle([27.6027303, 40.9926102, 28.03334, 41.2358017]);

var s2 = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED').filterBounds(region).filterDate(START, END)
  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 30));
print('Sentinel-2 goruntu sayisi', s2.size());
print('Goruntu tarihleri', s2.aggregate_array('system:time_start').map(function (t) { return ee.Date(t).format('YYYY-MM-dd'); }));
function mask(img) {
  var scl = img.select('SCL');
  return img.updateMask(scl.neq(3).and(scl.neq(8)).and(scl.neq(9)).and(scl.neq(10)).and(scl.neq(11)));
}
var proj10 = s2.first().select('B8').projection();
var comp = s2.map(mask).median().setDefaultProjection(proj10);
var idx = ee.Image.cat([
  comp.normalizedDifference(['B8', 'B4']).rename('ndvi'),
  comp.normalizedDifference(['B11', 'B8']).rename('ndbi'),
  comp.normalizedDifference(['B3', 'B11']).rename('mndwi')]);
function to30(img, proj) {
  return img.setDefaultProjection(proj).reduceResolution({reducer: ee.Reducer.mean(), bestEffort: true, maxPixels: 1024})
    .reproject({crs: CRS, crsTransform: transform});
}
var s2_30 = to30(idx, proj10);

var vc = ee.ImageCollection('NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG').filterDate(VSTART, VEND).select('avg_rad');
var viirs = vc.median().setDefaultProjection(vc.first().projection()).resample('bilinear').rename('viirs');

var srtm = ee.Image('USGS/SRTMGL1_003');
var elev = srtm.select('elevation').rename('elev');
var slope = ee.Terrain.slope(srtm).rename('slope');

var wc = ee.ImageCollection('ESA/WorldCover/v200').first().select('Map');
var built = to30(wc.eq(50).toFloat().rename('built'), wc.projection());
var crop = to30(wc.eq(40).toFloat().rename('crop'), wc.projection());

var dw = ee.ImageCollection('GOOGLE/DYNAMICWORLD/V1').filterBounds(region).select('built');
var recent = dw.filterDate(START, END).mean();
var base = dw.filterDate(BASE_YEAR + START.slice(4), BASE_YEAR + END.slice(4)).mean();
var chg = to30(recent.subtract(base).rename('builtchg'), dw.first().projection());

var stack = ee.Image.cat([s2_30, viirs, elev, slope, built, crop, chg])
  .select(['ndvi', 'ndbi', 'mndwi', 'viirs', 'elev', 'slope', 'built', 'crop', 'builtchg']).toFloat().unmask(-9999);

Export.image.toDrive({image: stack, description: 'gee_stack', fileNamePrefix: 'gee_stack', region: region,
  crs: CRS, crsTransform: transform, maxPixels: 1e10, fileFormat: 'GeoTIFF', formatOptions: {noData: -9999}});

// Sentinel-2 RGB: BIR tarihli goruntu. Konsoldaki tarihlerden bulutsuz bir gun secip asagiya yazin.
var RGB_DAY = '2026-07-15';  // <-- DEGISTIRIN (ornegin en az bulutlu gun) ve rapora yazin
var d1 = ee.Date(RGB_DAY).advance(1, 'day');
var day = s2.filterDate(RGB_DAY, d1).mosaic();
Map.addLayer(day, {bands: ['B4', 'B3', 'B2'], min: 0, max: 3000}, 'Sentinel-2 RGB ' + RGB_DAY);
Map.centerObject(region, 10);
Export.image.toDrive({image: day.select(['B4', 'B3', 'B2']).visualize({min: 0, max: 3000}), description: 's2_rgb', fileNamePrefix: 's2_rgb',
  region: region, scale: 30, crs: 'EPSG:4326', maxPixels: 1e9});
