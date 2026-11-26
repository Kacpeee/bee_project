"""Przykladowa mapa klasyfikatora rzepaku dla jednego bloku testowego (rysunek w notebooku).

Klasyfikator jest ten sam co w krzywe_wielo.py: las losowy (150 drzew) uczony w obszarze
Wlodawa na punktach treningowych z deklaracji ARiMR 2025, cechy sprzed kwitnienia
(F.CECHY_PRZED), maska gruntow ornych ESA WorldCover. Wycinek to jeden blok 2,5 km z czesci
TESTOWEJ podzialu przestrzennego (klasyfikator_gsa.punkty: (bx + by) % 10 < 3), wiec zadna
dzialka z wycinka nie byla uzyta w treningu.

Wynik: wyniki/cache/maska_przyklad.npz
  klasa  uint8 [250 x 250]: 1 rzepak, 0 inna uprawa, 255 poza gruntami ornymi
  x0, y0, x1, y1: granice bloku w EPSG:2180 [m], piksel 10 m, wiersz 0 = polnoc

Uruchomienie (wymaga Earth Engine i pliku .ee_projekt):
    python skrypty/fenologia/maska_przyklad.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import ee
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(p) for p in (ROOT / "skrypty").iterdir() if p.is_dir()]

import fenologia_gsa as F                      # noqa: E402
import gee_klasyfikator_rzepaku as K           # noqa: E402
import klasyfikator_gsa as G                   # noqa: E402
from fenologia_wielo import OBSZARY, PROMIEN_M  # noqa: E402
from gee_klasyfikator_rzepaku import LICZBA_DRZEW, cechy, orne_maska  # noqa: E402
from gee_ndyi_przeglad import start            # noqa: E402

OBSZAR = "Wlodawa"
BLOK = (313, 169)          # blok testowy z najwieksza powierzchnia rzepaku w promieniu 8 km
WYJ = ROOT / "wyniki" / "cache" / "maska_przyklad.npz"


def main() -> None:
    assert (BLOK[0] + BLOK[1]) % 10 < G.UDZIAL_TESTU * 10, "blok nie nalezy do czesci testowej"
    start()
    lat, lon = OBSZARY[OBSZAR]
    aoi = ee.Geometry.Point([lon, lat]).buffer(PROMIEN_M).bounds()
    K.AOI = aoi

    df = G.punkty(lat, lon, PROMIEN_M, cicho=True)
    x25 = cechy(G.ROK).updateMask(orne_maska())
    proba = x25.sampleRegions(collection=G.kolekcja(df), scale=10,
                              geometries=False, tileScale=4)
    las = ee.Classifier.smileRandomForest(LICZBA_DRZEW).train(
        features=proba.filter(ee.Filter.eq("test", 0)),
        classProperty="rzepak", inputProperties=F.CECHY_PRZED)

    x0, y0 = BLOK[0] * G.BLOK_M, BLOK[1] * G.BLOK_M
    x1, y1 = x0 + G.BLOK_M, y0 + G.BLOK_M
    prostokat = ee.Geometry.Rectangle([x0, y0, x1, y1], proj="EPSG:2180", geodesic=False)
    siatka = dict(crs="EPSG:2180", crsTransform=[10, 0, x0, 0, -10, y1])
    obraz = (x25.classify(las).rename("klasa").unmask(255)
             .reproject(**siatka).toUint8())
    tab = obraz.sampleRectangle(region=prostokat, defaultValue=255).get("klasa").getInfo()
    klasa = np.array(tab, dtype=np.uint8)
    print(f"{OBSZAR}, blok {BLOK}: {klasa.shape}, rzepak {np.mean(klasa == 1):.1%}, "
          f"poza ornymi {np.mean(klasa == 255):.1%}")
    np.savez_compressed(WYJ, klasa=klasa, x0=x0, y0=y0, x1=x1, y1=y1,
                        obszar=OBSZAR, blok=np.array(BLOK), rok=G.ROK)
    print("zapisano", WYJ)


if __name__ == "__main__":
    main()
