# -*- coding: utf-8 -*-
"""Wrazliwosc wynikow na reguly odrzucania scen: lejek scen, stara regula z bledem odczytu daty, poprawiona regula
i inne progi chmur oraz pokrycia. Model jak w notebooki/model_kwitnienia.ipynb, dane z spis_scen.py.

Uruchomienie:
    python skrypty/fenologia/wrazliwosc_scen.py
Wynik: wyniki/json/wrazliwosc_scen.json
"""
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[2]
CACHE, JSONK = ROOT / "wyniki" / "cache", ROOT / "wyniki" / "json"
FAZY = ["poczatek", "pelnia", "koniec"]
PROG_ODRZUTU = 8
NDOY, START_DOY = 367, 74
BAZY = np.arange(0.0, 8.51, .5)
PROGI = np.arange(100, 901, 5)
D15IV = 105

_m = pd.read_csv(CACHE / "meteo_obszary.csv", parse_dates=["data"])
_m["Tsr"] = (_m.Tmax + _m.Tmin) / 2
OBSZARY = sorted(_m.obszar.unique())
LATA = list(range(2018, 2027))
IO = {n: i for i, n in enumerate(OBSZARY)}
IR = {r: i for i, r in enumerate(LATA)}
TSR = np.full((len(OBSZARY), len(LATA), NDOY), np.nan)
for (n, r), g in _m.groupby(["obszar", _m.data.dt.year]):
    if r in IR:
        TSR[IO[n], IR[r], g.data.dt.dayofyear.to_numpy()] = g.Tsr.to_numpy()
GDD = {b: np.nan_to_num(np.maximum(TSR - b, 0)) for b in BAZY}
SUMA = {}
for b in BAZY:
    G = GDD[b].copy()
    G[:, :, :START_DOY] = 0
    SUMA[b] = np.cumsum(G, axis=2)


def krance(pkt, ulamek=.5):
    s = pd.DataFrame(pkt).groupby("doy")["nadwyzka"].mean().sort_index()
    d, v = s.index.to_numpy(float), s.to_numpy()
    i = int(np.argmax(v))
    prog, lewo, prawo, ll, lk = v[i] * ulamek, np.nan, np.nan, np.nan, np.nan
    for k in range(i, 0, -1):
        if v[k - 1] < prog:
            lewo, ll = d[k-1] + (prog - v[k-1]) * (d[k] - d[k-1]) / (v[k] - v[k-1]), d[k] - d[k-1]
            break
    for k in range(i, len(v) - 1):
        if v[k + 1] < prog:
            prawo, lk = d[k] + (v[k] - prog) * (d[k+1] - d[k]) / (v[k] - v[k+1]), d[k+1] - d[k]
            break
    return lewo, prawo, ll, lk, d, v


def parabola3(d, v):
    """fenologia_gsa.szczyt: parabola przez trzy najwyzsze sasiadujace punkty."""
    i = int(np.argmax(v))
    if i in (0, len(v) - 1):
        return float(d[i])
    (x1, y1), (x2, y2), (x3, y3) = ((d[j], v[j]) for j in (i - 1, i, i + 1))
    d1, d2, d3 = (x1-x2)*(x1-x3), (x2-x1)*(x2-x3), (x3-x1)*(x3-x2)
    a = y1/d1 + y2/d2 + y3/d3
    b = -y1*(x2+x3)/d1 - y2*(x1+x3)/d2 - y3*(x1+x2)/d3
    if a >= 0:
        return float(x2)
    w = -b / (2 * a)
    return float(w) if x1 <= w <= x3 else float(x2)


def surowe(krzywe, pelnia_z=None):
    """Tabela dat z krzywych {obszar: {rok: [{doy, nadwyzka}]}}. pelnia_z: gotowe pelnie jak w notebooku."""
    w = []
    for o, s in krzywe.items():
        for r, p in s.items():
            l, k, ll, lk, d, v = krance(p)
            pel = parabola3(d, v) if pelnia_z is None else pelnia_z[o][r]
            w.append({"obszar": o, "rok": int(r), "poczatek": l, "pelnia": pel, "koniec": k,
                      "luka_p": ll, "luka_k": lk, "daty": len(d)})
    return pd.DataFrame(w)


def filtruj(sur, prog=PROG_ODRZUTU):
    o = sur.copy()
    for f in FAZY:
        odst = (o[f] - o.groupby("rok")[f].transform("median")).abs()
        o.loc[odst > prog, f] = np.nan
    return o.dropna(subset=FAZY).sort_values(["rok", "obszar"]).reset_index(drop=True)


def _ind(ob):
    return np.array([IO[n] for n in ob.obszar]), np.array([IR[r] for r in ob.rok])


def _daty(b, oi, ri):
    sk = SUMA[b][oi, ri, :]
    i = np.array([np.searchsorted(x, PROGI) for x in sk])
    return np.where(i < NDOY, i, np.nan).astype(float)


def termiczny(Y, ob):
    oi, ri = _ind(ob)
    pred = {f: np.full(len(ob), np.nan) for f in Y}
    param = {f: {} for f in Y}
    got = {b: _daty(b, oi, ri) for b in BAZY}
    for rok in sorted(ob.rok.unique()):
        tr = (ob.rok != rok).to_numpy()
        naj = {f: (np.inf, None, None) for f in Y}
        for b in BAZY:
            P = got[b]
            for f, yv in Y.items():
                r = np.sqrt(np.nanmean((P[tr] - yv[tr, None]) ** 2, 0))
                j = int(np.nanargmin(r))
                if r[j] < naj[f][0]:
                    naj[f] = (r[j], P[:, j], (b, PROGI[j]))
        for f in Y:
            pred[f][~tr] = naj[f][1][~tr]
            param[f][rok] = naj[f][2]
    return pred, param


def w_trakcie(param, dzien, ob):
    oi, ri = _ind(ob)
    pred = {f: np.full(len(ob), np.nan) for f in param}
    for rok in sorted(ob.rok.unique()):
        tr = (ob.rok != rok).to_numpy()
        lt = sorted(set(ob.rok[tr]))
        for f, p in param.items():
            baza, prg = p[rok]
            G = GDD[baza].copy()
            klim = np.nanmean(G[:, [IR[r] for r in lt], :], axis=1)
            G[:, :, dzien + 1:] = klim[:, None, dzien + 1:]
            G[:, :, :START_DOY] = 0
            sk = np.cumsum(G, axis=2)[oi[~tr], ri[~tr], :]
            i = np.array([np.searchsorted(x, prg) for x in sk])
            pred[f][~tr] = np.where(i < NDOY, i, np.nan)
    return pred


def rmse(a, b):
    m = ~np.isnan(a) & ~np.isnan(b)
    return float(np.sqrt(np.mean((a[m] - b[m]) ** 2)))


def rmse_sez(a, b, ob):
    return np.array([np.sqrt(np.nanmean((a[(ob.rok == r).to_numpy()] - b[(ob.rok == r).to_numpy()]) ** 2))
                     for r in sorted(ob.rok.unique())])


def _coboru(ob):
    """Komorka 21: mediana poczatku z satelity wobec mediany z pola, bez 2018 i z 2018."""
    c = json.loads((JSONK / "coboru_kwitnienie.json").read_text(encoding="utf-8"))
    pole = {}
    for r, st in c["lata"].items():
        r = int(r)
        if r == 2019:
            continue
        d = [v + (r % 4 == 0) for v in st.values() if v]
        if not d:
            continue
        med = np.median(d)
        d = [x for x in d if abs(x - med) <= 12]
        if len(d) >= 3:
            pole[r] = float(np.median(d))
    sat = ob.groupby("rok").poczatek.median()
    wsp = [r for r in sorted(pole) if r in sat.index]
    gl = [r for r in wsp if r != 2018]
    e = lambda L: float(np.sqrt(np.mean([(sat[r] - pole[r]) ** 2 for r in L])))
    return e(gl), e(wsp), len(gl)


def ocen(sur, prog=PROG_ODRZUTU, pelne=True):
    """Pelna ocena na tabeli dat: te same miary co slajdy 10-13."""
    ob = filtruj(sur, prog)
    Y = {f: ob[f].to_numpy(float) for f in FAZY}
    pr, par = termiczny(Y, ob)
    odn = {f: np.empty(len(ob)) for f in FAZY}
    for rok in sorted(ob.rok.unique()):
        tr = (ob.rok != rok).to_numpy()
        for f in FAZY:
            odn[f][~tr] = Y[f][tr].mean()
    w = {"n": len(ob), "sezony": ob.groupby("rok").size().to_dict(),
         "model": [rmse(pr[f], Y[f]) for f in FAZY], "kal": [rmse(odn[f], Y[f]) for f in FAZY]}
    if not pelne:
        return w
    w["p"] = [float(wilcoxon(rmse_sez(pr[f], Y[f], ob), rmse_sez(odn[f], Y[f], ob)).pvalue) for f in FAZY]
    w["wygrane"] = [int((rmse_sez(pr[f], Y[f], ob) < rmse_sez(odn[f], Y[f], ob)).sum()) for f in FAZY]
    pp = w_trakcie(par, D15IV, ob)
    w["pr15"] = [rmse(pp[f], Y[f]) for f in FAZY]
    w["p15"] = [float(wilcoxon(rmse_sez(pp[f], Y[f], ob), rmse_sez(odn[f], Y[f], ob)).pvalue) for f in FAZY]
    w["coboru"] = _coboru(ob)
    w["rozrzut"] = {f: float(ob.groupby("rok")[f].std().mean()) for f in FAZY}
    return w


def wczytaj():
    w = []
    for plik in sorted((CACHE / "sceny_pelne").glob("*.json")):
        przebieg, obszar = plik.stem.split("_", 1)
        for rok, x in json.loads(plik.read_text(encoding="utf-8")).items():
            for s in x["sceny"]:
                d = dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=s["t"])
                w.append({"przebieg": przebieg, "obszar": obszar, "rok": int(rok), "doy": d.timetuple().tm_yday,
                          "kafel": s.get("kafel"), "sat": s.get("sat"), "ch": s.get("ch"), "doy_first": s.get("doy_first"),
                          "ndyi_rz": s.get("ndyi_rz"), "ndvi_rz": s.get("ndvi_rz"), "ndyi_tlo": s.get("ndyi_tlo"),
                          "pokrycie": s.get("pokrycie") or 0.0, "udzial": x["udzial_maski"]})
    return pd.DataFrame(w)


def krzywe(T, ch=60, pok=.03, wzgl=None, stara=False):
    """Te same warunki co fenologia_gsa.krzywa i krzywe_wielo.py: minimum 6 wierszy w sezonie."""
    m = (T.ch < ch) & T.ndyi_rz.notna() & T.ndyi_tlo.notna() & (T.pokrycie > pok)
    if wzgl is not None:
        m &= T.pokrycie >= wzgl * T.udzial
    if stara:
        m &= T.doy_first.fillna(0) > 0
    wyn = {}
    for (o, r), g in T[m].groupby(["obszar", "rok"]):
        if len(g) >= 6:
            wyn.setdefault(o, {})[str(r)] = [{"doy": int(a), "nadwyzka": b - c} for a, b, c in zip(g.doy, g.ndyi_rz, g.ndyi_tlo)]
    return wyn


STARE = json.loads((CACHE / "krzywe_wielo_przed_poprawka_daty.json").read_text(encoding="utf-8"))
PELNIA_STARA = json.loads((JSONK / "fenologia_wielo.json").read_text(encoding="utf-8"))["obserwacje"]


def zgodnosc(T):
    st = krzywe(T, stara=True)
    gotowe = set(zip(T.obszar, T.rok))
    rozne, roz, por = [], [], 0
    for o, r in sorted(gotowe):
        a, b = STARE.get(o, {}).get(str(r), []), st.get(o, {}).get(str(r), [])
        por += 1
        if len(a) != len(b) or {x["doy"] for x in a} != {x["doy"] for x in b}:
            rozne.append((o, r, len(a), len(b)))
            continue
        if not a:
            continue
        sa =pd.DataFrame(a).groupby("doy").nadwyzka.mean()
        sb = pd.DataFrame(b).groupby("doy").nadwyzka.mean()
        if len(sa):
            roz.append(float((sa - sb).abs().max()))
    return {"porownano": por, "zgodne": por - len(rozne), "rozne": rozne, "max_roznica_ndyi": max(roz) if roz else None}


def miary_luk(kr):
    L = []
    W = []
    for s in kr.values():
        for p in s.values():
            lp, lk = krance(p)[2:4]
            L += [x for x in (lp, lk) if x == x]
            W += list(np.diff(sorted({x["doy"] for x in p})))
    L, W = np.array(L), np.array(W)
    return {"luka_przec_med": float(np.median(L)), "luka_przec_15": float((L > 15).mean() * 100),
            "luka_wsz_med": float(np.median(W)), "luka_wsz_15": float((W > 15).mean() * 100)}


def wariant(nazwa, kr, pelnia_z=None):
    sur = surowe(kr, pelnia_z)
    w = ocen(sur)
    b = ocen(sur, 10_000, pelne=False)
    kk = sum(len(v) for v in kr.values())
    wiersze = sum(len(p) for s in kr.values() for p in s.values())
    daty = sum(len({x["doy"] for x in p}) for s in kr.values() for p in s.values())
    bk = sorted((o, r) for o in OBSZARY for r in LATA if str(r) not in kr.get(o, {}))
    r = {"wariant": nazwa, "krzywe": kk, "sceny": wiersze, "daty": daty, "brak": bk, "brak_konca": int(sur.koniec.isna().sum()),
         "bez_filtra_n": b["n"], "bez_filtra_model": b["model"], "bez_filtra_kal": b["kal"], **w, **miary_luk(kr)}
    return r, sur


def szum(T):
    """Odchylenie sceny od mediany innych dat z +-7 dni: miara jakosci niezalezna od modelu i kalendarza."""
    O = T[T.ndyi_rz.notna() & T.ndyi_tlo.notna() & (T.pokrycie > .03)].copy()
    O["nad"] = O.ndyi_rz - O.ndyi_tlo
    R = []
    for _, g in O.groupby(["obszar", "rok"]):
        d, v = g.doy.to_numpy(), g.nad.to_numpy()
        for i in range(len(g)):
            m = (np.abs(d - d[i]) <= 7) & (d != d[i])
            if m.sum() >= 3:
                R.append((g.ch.iloc[i], v[i] - np.median(v[m])))
    R = pd.DataFrame(R, columns=["ch", "res"])
    gr = pd.cut(R.ch, [-1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 101],
                labels=["do 10", "10-20", "20-30", "30-40", "40-50", "50-60", "60-70", "70-80", "80-90", "90-100"])
    return {str(k): {"n": int(len(x)), "rms": float(np.sqrt((x.res ** 2).mean()))} for k, x in R.groupby(gr, observed=True)}


def bez_wyborow(S):
    """Bez filtra 8 dni i z dniem startu wybieranym wewnatrz foldu: nic nie zostalo wybrane po obejrzeniu sezonu testowego."""
    ob = S.dropna(subset=FAZY).sort_values(["rok", "obszar"]).reset_index(drop=True)
    Y = {f: ob[f].to_numpy(float) for f in FAZY}
    oi, ri = _ind(ob)
    rok = ob.rok.to_numpy()
    P = {}
    for d0 in range(32, 122, 2):
        P[d0] = {}
        for b in BAZY:
            G = GDD[b].copy()
            G[:, :, :d0] = 0
            sk = np.cumsum(G, axis=2)[oi, ri, :]
            i = np.array([np.searchsorted(x, PROGI) for x in sk])
            P[d0][b] = np.where(i < NDOY, i, np.nan).astype(float)
    pr = {f: np.full(len(ob), np.nan) for f in Y}
    od = {f: np.empty(len(ob)) for f in Y}
    for r in sorted(set(rok)):
        tr = rok != r
        best = (np.inf, None)
        for d0 in P:
            suma, loc = 0, {}
            for f, y in Y.items():
                naj = (np.inf, None)
                for b in BAZY:
                    e = np.sqrt(np.nanmean((P[d0][b][tr] - y[tr, None]) ** 2, 0))
                    j = int(np.nanargmin(e))
                    if e[j] < naj[0]:
                        naj = (e[j], P[d0][b][:, j])
                suma += naj[0]
                loc[f] = naj[1]
            if suma < best[0]:
                best = (suma, loc)
        for f, y in Y.items():
            pr[f][~tr] = best[1][f][~tr]
            od[f][~tr] = y[tr].mean()
    return {"n": len(ob), "model": [rmse(pr[f], Y[f]) for f in FAZY], "kal": [rmse(od[f], Y[f]) for f in FAZY],
            "p": [float(wilcoxon(rmse_sez(pr[f], Y[f], ob), rmse_sez(od[f], Y[f], ob)).pvalue) for f in FAZY],
            "wygrane": [int((rmse_sez(pr[f], Y[f], ob) < rmse_sez(od[f], Y[f], ob)).sum()) for f in FAZY]}


WARIANTY = [("stara regula, pelnia z 19 VIII", dict(stara=True), PELNIA_STARA),
            ("stara regula", dict(stara=True), None),
            ("chmury 60%, pokrycie 3% (przyjete)", {}, None),
            ("chmury 20%", dict(ch=20), None), ("chmury 30%", dict(ch=30), None),
            ("chmury 40%", dict(ch=40), None), ("chmury 50%", dict(ch=50), None),
            ("chmury 70%", dict(ch=70), None), ("chmury 80%", dict(ch=80), None),
            ("bez progu chmur", dict(ch=101), None),
            ("pokrycie 1%", dict(pok=.01), None), ("pokrycie 2%", dict(pok=.02), None),
            ("pokrycie 5%", dict(pok=.05), None), ("pokrycie 10%", dict(pok=.10), None),
            ("co najmniej 25% rzepaku obszaru", dict(pok=0, wzgl=.25), None),
            ("co najmniej 50% rzepaku obszaru", dict(pok=0, wzgl=.50), None),
            ("co najmniej 75% rzepaku obszaru", dict(pok=0, wzgl=.75), None)]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    T = wczytaj()
    L = T[T.przebieg == "lt60"]
    bd = L.ndyi_rz.isna() | L.ndyi_tlo.isna()
    po = L[~bd]
    zb = po[po.pokrycie > .03]
    bl = zb.doy_first.fillna(0) <= 0
    wyn = {"lejek": {"wszystkie": len(T), "chmury_od_60": int((T.ch >= 60).sum()), "brak_pikseli": int(bd.sum()),
                     "pokrycie_do_3": int((po.pokrycie <= .03).sum()), "poprawne": len(zb),
                     "blad_daty": int(bl.sum()), "stara_regula": int((~bl).sum())},
           "blad_wg_obszaru": {k: float(v) for k, v in zb.assign(b=bl).groupby("obszar").b.mean().items()},
           "blad_wg_sezonu": {str(k): float(v) for k, v in zb.assign(b=bl).groupby("rok").b.mean().items()},
           "zgodnosc_starej_reguly": zgodnosc(L), "szum_wg_chmur": szum(T), "warianty": []}
    for nazwa, kw, pz in WARIANTY:
        r, _ = wariant(nazwa, krzywe(T if kw.get("ch", 60) > 60 else L, **kw), pz)
        wyn["warianty"].append(r)
        print(f"{nazwa:36s} n={r['n']:3d} model {[round(x, 2) for x in r['model']]} "
              f"kal {[round(x, 2) for x in r['kal']]} p {[round(x, 3) for x in r['p']]} COBORU {r['coboru'][0]:.1f}", flush=True)
    wyn["bez_wyborow"] = bez_wyborow(surowe(krzywe(L)))
    po_popr = [r for r in wyn["warianty"] if not r["wariant"].startswith("stara")]
    wyn["zestawienie"] = {"wariantow": len(po_popr),
                          "model_lepszy": sum(all(m < k for m, k in zip(r["model"], r["kal"])) for r in po_popr),
                          "p_ponizej_005_we_wszystkich_fazach": [r["wariant"] for r in po_popr if all(x < .05 for x in r["p"])]}
    print("bez wyborow:", {k: [round(x, 3) for x in v] if isinstance(v, list) else v for k, v in wyn["bez_wyborow"].items()})
    print("zestawienie:", wyn["zestawienie"])
    (JSONK / "wrazliwosc_scen.json").write_text(json.dumps(wyn, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("zapisano wyniki/json/wrazliwosc_scen.json")
