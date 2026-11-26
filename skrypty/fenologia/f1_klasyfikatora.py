"""Jakosc maski rzepaku, na ktorej licza sie krzywe NDYI.

Ten sam kod treningu co krzywe_wielo.py: las losowy uczony osobno w kazdym
obszarze na deklaracjach ARiMR GSA, cechy wylacznie sprzed kwitnienia
(F.CECHY_PRZED). Ocena na punktach testowych z blokow 2,5 km, ktore w calosci
trafiaja do treningu albo do testu. Zapis przyrostowy po kazdym obszarze.

Uruchomienie:
    python skrypty/fenologia/f1_klasyfikatora.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import ee

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(p) for p in (ROOT / "skrypty").iterdir() if p.is_dir()]

import fenologia_gsa as F                      # noqa: E402
import gee_klasyfikator_rzepaku as K           # noqa: E402
import klasyfikator_gsa as G                   # noqa: E402
from fenologia_wielo import OBSZARY, PROMIEN_M   # noqa: E402
from gee_klasyfikator_rzepaku import LICZBA_DRZEW, cechy, orne_maska  # noqa: E402
from gee_ndyi_przeglad import start            # noqa: E402

WYJ = ROOT / "wyniki" / "json" / "klasyfikator_krzywych.json"


def ocen_obszar(lat: float, lon: float) -> dict:
    K.AOI = ee.Geometry.Point([lon, lat]).buffer(PROMIEN_M).bounds()
    df = G.punkty(lat, lon, PROMIEN_M, cicho=True)
    x25 = cechy(G.ROK).updateMask(orne_maska())
    proba = x25.sampleRegions(collection=G.kolekcja(df), scale=10,
                              geometries=False, tileScale=4)
    las = ee.Classifier.smileRandomForest(LICZBA_DRZEW).train(
        features=proba.filter(ee.Filter.eq("test", 0)),
        classProperty="rzepak", inputProperties=F.CECHY_PRZED)
    m = (proba.filter(ee.Filter.eq("test", 1)).classify(las)
         .errorMatrix("rzepak", "classification").array().getInfo())
    (tn, fp), (fn, tp) = m[0], m[1]
    pr, cz = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return dict(tn=tn, fp=fp, fn=fn, tp=tp, precyzja=pr, czulosc=cz,
                f1=2 * pr * cz / max(pr + cz, 1e-9))


if __name__ == "__main__":
    wyn = json.loads(WYJ.read_text(encoding="utf-8")) if WYJ.exists() else {
        "opis": "las losowy z krzywe_wielo.py, osobny w kazdym obszarze; "
                "punkty testowe z blokow 2,5 km",
        "cechy": F.CECHY_PRZED, "rok_etykiet": G.ROK, "obszary": {}}
    start()
    for nazwa, (lat, lon) in OBSZARY.items():
        if nazwa in wyn["obszary"]:
            continue
        for proba_nr in range(3):
            try:
                wyn["obszary"][nazwa] = ocen_obszar(lat, lon)
                WYJ.write_text(json.dumps(wyn, ensure_ascii=False, indent=1), encoding="utf-8")
                print(f"{nazwa:<12} F1 = {wyn['obszary'][nazwa]['f1']:.3f}", flush=True)
                break
            except Exception as e:
                print(f"{nazwa}: proba {proba_nr + 1}, blad {type(e).__name__}", flush=True)
                time.sleep(20 * (proba_nr + 1))
