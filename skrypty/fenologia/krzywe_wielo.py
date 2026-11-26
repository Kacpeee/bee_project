"""Ponowna ekstrakcja fenologii: zapisuje PELNE KRZYWE NDYI, nie same wierzcholki.

Powod: metoda odczytu daty (parabola przez 3 punkty) okazala sie wrazliwa na luki
chmurowe - przy usunieciu 40% scen przesuwa date nawet o 7,6 dnia, podczas gdy
dopasowanie kwadratowe w oknie o 0,0 (patrz notebooki/rzepak.ipynb, sekcja 3.2).
Zmiana metody wymaga krzywych, a poprzedni przebieg (fenologia_wielo.py) zapisywal
tylko wierzcholek. Ten skrypt to naprawia.

Zapis przyrostowy po kazdym obszarze - przerwanie nie kasuje policzonego.

Uruchomienie:
    python skrypty/fenologia/krzywe_wielo.py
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
from fenologia_wielo import LATA, OBSZARY, PROMIEN_M   # noqa: E402
from gee_klasyfikator_rzepaku import LICZBA_DRZEW, cechy, orne_maska  # noqa: E402
from gee_ndyi_przeglad import start            # noqa: E402

WYJ = ROOT / "wyniki" / "cache" / "krzywe_wielo.json"


def krzywe_obszaru(nazwa: str, lat: float, lon: float) -> dict[str, list]:
    """Pelna krzywa nadwyzki NDYI dla kazdego sezonu, na pikselach wskazanych
    przez klasyfikator PRZEDKWITNIENIOWY (jesien + marzec, bez okna kwitnienia)."""
    aoi = ee.Geometry.Point([lon, lat]).buffer(PROMIEN_M).bounds()
    K.AOI = aoi

    df = G.punkty(lat, lon, PROMIEN_M, cicho=True)
    x25 = cechy(G.ROK).updateMask(orne_maska())
    proba = x25.sampleRegions(collection=G.kolekcja(df), scale=10,
                              geometries=False, tileScale=4)
    las = ee.Classifier.smileRandomForest(LICZBA_DRZEW).train(
        features=proba.filter(ee.Filter.eq("test", 0)),
        classProperty="rzepak", inputProperties=F.CECHY_PRZED)

    out = {}
    for rok in LATA:
        for proba_nr in range(3):
            try:
                maska = cechy(rok).updateMask(orne_maska()).classify(las).selfMask()
                w = F.krzywa(rok, maska, aoi)
                break
            except Exception as e:
                if proba_nr == 2:
                    print(f"    {rok}: blad {type(e).__name__} - pomijam", flush=True)
                    w = []
                    break
                time.sleep(20 * (proba_nr + 1))
        if len(w) < F.MIN_DAT:
            print(f"    {rok}: {len(w)} dat - za malo, pomijam", flush=True)
            continue
        out[str(rok)] = [{"doy": int(v["doy"]),
                          "nadwyzka": v["ndyi_rz"] - v["ndyi_tlo"],
                          "ndvi": v["ndvi_rz"],
                          "pokrycie": v.get("pokrycie")}
                         for v in sorted(w, key=lambda v: v["doy"])]
        print(f"    {rok}: {len(out[str(rok)])} scen", flush=True)
    return out


if __name__ == "__main__":
    start()
    gotowe = {}
    if WYJ.exists():
        gotowe = json.loads(WYJ.read_text(encoding="utf-8"))
        print(f"wznawiam, gotowe juz {len(gotowe)} obszarow: {', '.join(gotowe)}\n",
              flush=True)

    for i, (nazwa, (lat, lon)) in enumerate(OBSZARY.items(), 1):
        if nazwa in gotowe:
            continue
        print(f"[{i}/{len(OBSZARY)}] {nazwa} ({lat}, {lon})", flush=True)
        t0 = time.time()
        gotowe[nazwa] = krzywe_obszaru(nazwa, lat, lon)
        WYJ.write_text(json.dumps(gotowe, ensure_ascii=False), encoding="utf-8")
        print(f"    -> {len(gotowe[nazwa])} sezonow, {time.time() - t0:.0f} s, "
              f"zapisano ({len(gotowe)}/{len(OBSZARY)} obszarow)\n", flush=True)

    n = sum(len(v) for v in gotowe.values())
    print(f"GOTOWE: {len(gotowe)} obszarow, {n} krzywych -> {WYJ}")
