# -*- coding: utf-8 -*-
"""Pelny spis scen dla 19 obszarow i 9 sezonow, BEZ zadnego filtra poza progiem chmur danego przebiegu.
Klasyfikator i statystyki jak w krzywe_wielo.py. Data z system:time_start, a obok stary odczyt z Reducer.first(),
zeby stara regule dalo sie odtworzyc. Dzieki temu progi mozna zmieniac bez ponownego liczenia w GEE; porownanie
wariantow liczy wrazliwosc_scen.py. Zapis przyrostowy do wyniki/cache/sceny_pelne/.

Uruchomienie (kilka procesow naraz skraca przebieg do okolo 30 minut):
    python skrypty/fenologia/spis_scen.py lt60|ge60 <nr_procesu> <liczba_procesow>
"""
import json
import sys
import time
from pathlib import Path

import ee

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(p) for p in (ROOT / "skrypty").iterdir() if p.is_dir()]
sys.stdout.reconfigure(encoding="utf-8")

import fenologia_gsa as F                         # noqa: E402
import gee_klasyfikator_rzepaku as K              # noqa: E402
import klasyfikator_gsa as G                      # noqa: E402
from fenologia_wielo import LATA, OBSZARY, PROMIEN_M  # noqa: E402
from gee_klasyfikator_rzepaku import LICZBA_DRZEW, cechy, orne_maska, przygotuj  # noqa: E402
from gee_ndyi_przeglad import MAX_CHMUR, start    # noqa: E402

KAT = ROOT / "wyniki" / "cache" / "sceny_pelne"
KAT.mkdir(exist_ok=True)


def pobierz(base, maska, aoi, od, do, poziom=0):
    """Sceny z okna [od, do); przy przekroczeniu limitu GEE dzieli okno na pol."""
    orne = orne_maska()

    def stat(raw):
        img = ee.Image(przygotuj(raw))
        tlo = (img.select("NDYI").updateMask(orne)
               .reduceRegion(ee.Reducer.median(), aoi, F.SKALA, maxPixels=1e9, bestEffort=True).get("NDYI"))
        rz = (img.select(["NDYI", "NDVI"]).updateMask(maska)
              .reduceRegion(ee.Reducer.mean(), aoi, F.SKALA, maxPixels=1e9, bestEffort=True))
        pokrycie = (img.select("NDYI").updateMask(maska).mask()
                    .reduceRegion(ee.Reducer.mean(), aoi, 200, maxPixels=1e9, bestEffort=True).get("NDYI"))
        return ee.Feature(None, {
            "t": raw.get("system:time_start"), "kafel": raw.get("MGRS_TILE"),
            "ch": raw.get("CLOUDY_PIXEL_PERCENTAGE"), "sat": raw.get("SPACECRAFT_NAME"),
            "doy_first": img.select("DOY").reduceRegion(ee.Reducer.first(), aoi, 1000, maxPixels=1e9, bestEffort=True).get("DOY"),
            "ndyi_rz": rz.get("NDYI"), "ndvi_rz": rz.get("NDVI"), "ndyi_tlo": tlo, "pokrycie": pokrycie})

    fc = ee.FeatureCollection(base.filterDate(od, do).map(stat))
    for proba in range(3):
        try:
            return [f["properties"] for f in fc.getInfo()["features"]]
        except Exception as e:
            print(f"      {od}..{do}: {type(e).__name__} {str(e)[:90]}", flush=True)
            time.sleep(15 * (proba + 1))
    if poziom >= 4:
        raise RuntimeError(f"nie udalo sie: {od}..{do}")
    a, b = ee.Date(od).millis().getInfo(), ee.Date(do).millis().getInfo()
    sr = ee.Date((a + b) // 2).format("YYYY-MM-dd").getInfo()
    return pobierz(base, maska, aoi, od, sr, poziom + 1) + pobierz(base, maska, aoi, sr, do, poziom + 1)


if __name__ == "__main__":
    przebieg, nr, ile = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    start()
    warunek = (ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", MAX_CHMUR) if przebieg == "lt60"
               else ee.Filter.gte("CLOUDY_PIXEL_PERCENTAGE", MAX_CHMUR))
    for i, (nazwa, (lat, lon)) in enumerate(OBSZARY.items()):
        if i % ile != nr:
            continue
        plik = KAT / f"{przebieg}_{nazwa}.json"
        wyn = json.loads(plik.read_text(encoding="utf-8")) if plik.exists() else {}
        if all(str(r) in wyn for r in LATA):
            continue
        aoi = ee.Geometry.Point([lon, lat]).buffer(PROMIEN_M).bounds()
        K.AOI = aoi
        df = G.punkty(lat, lon, PROMIEN_M, cicho=True)
        x25 = cechy(G.ROK).updateMask(orne_maska())
        proba = x25.sampleRegions(collection=G.kolekcja(df), scale=10, geometries=False, tileScale=4)
        las = ee.Classifier.smileRandomForest(LICZBA_DRZEW).train(
            features=proba.filter(ee.Filter.eq("test", 0)),
            classProperty="rzepak", inputProperties=F.CECHY_PRZED)
        for rok in LATA:
            if str(rok) in wyn:
                continue
            t0 = time.time()
            maska = cechy(rok).updateMask(orne_maska()).classify(las).selfMask()
            udzial = maska.mask().reduceRegion(ee.Reducer.mean(), aoi, 200, maxPixels=1e9, bestEffort=True).getInfo()
            base = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(aoi).filter(warunek))
            sceny = pobierz(base, maska, aoi, f"{rok}-{F.OKNO_OD}", f"{rok}-{F.OKNO_DO}")
            wyn[str(rok)] = {"udzial_maski": list(udzial.values())[0], "sceny": sceny}
            plik.write_text(json.dumps(wyn, ensure_ascii=False), encoding="utf-8")
            print(f"GOTOWE {przebieg} {nazwa} {rok}: {len(sceny)} scen, {time.time()-t0:.0f} s", flush=True)
    print(f"KONIEC procesu {przebieg} {nr}", flush=True)
