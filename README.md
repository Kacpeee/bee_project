# Predykcja faz kwitnienia rzepaku ozimego

Kod i wyniki pracy inżynierskiej *„Predykcja faz fenologicznych rzepaku ozimego z wykorzystaniem uczenia maszynowego oraz integracji danych agrometeorologicznych i satelitarnych”* (AGH, WGGiOŚ, Geoinformatyka, 2026).

Model przewiduje trzy fazy kwitnienia rzepaku ozimego - początek, pełnię i koniec - z sumy temperatur efektywnych (GDD). Progi modelu nie pochodzą z obserwacji polowych, tylko z dat odczytanych ze zdjęć Sentinel-2 (wskaźnik NDYI). Pola rzepaku na zdjęciach wskazuje las losowy uczony na deklaracjach upraw ARiMR.

**Zakres:** 19 obszarów 30 × 30 km w województwie lubelskim, 9 sezonów (2018-2026), 13 614 scen Sentinel-2, 153 obserwacje.

## Wyniki

RMSE w dniach, walidacja krzyżowa z pominięciem jednego sezonu:

| | początek | pełnia | koniec |
|---|:-:|:-:|:-:|
| średnia data z pozostałych sezonów | 8,34 | 7,71 | 7,50 |
| **model GDD, znana pogoda** | **3,65** | **3,82** | **3,84** |
| model GDD, prognoza z 15 IV | 5,08 | 4,98 | 5,67 |

- klasyfikator rzepaku: F1 = 0,81 na działkach nieużytych do uczenia,
- początek kwitnienia z satelity wobec obserwacji polowych COBORU: RMSE 4,2 dnia (6 sezonów).

## Najważniejsze rysunki

**Obszary analizy** na tle powierzchni upraw rzepaku (deklaracje ARiMR 2025)

![Obszary analizy](notebooki/rysunki_do_pracy/rys_3_1_mapa_obszarow.png)

**Klasyfikator** - deklaracje ARiMR (z lewej) i rzepak wskazany przez model (z prawej), blok testowy 2,5 × 2,5 km

![Klasyfikator](notebooki/rysunki_do_pracy/rys_4_1_klasyfikator_mapa.png)

**Odczyt faz z krzywej NDYI** - pełnia ze szczytu paraboli, początek i koniec z przecięcia połowy szczytu

![Odczyt faz](notebooki/rysunki_do_pracy/rys_4_4_odczyt_faz.png)

**Model GDD wobec średniej daty** przy znanej pogodzie

![Model wobec średniej daty](notebooki/rysunki_do_pracy/rys_5_1_model_kalendarz.png)

**Błąd prognozy** w zależności od dnia, w którym jest stawiana

![Prognoza](notebooki/rysunki_do_pracy/rys_5_4_prognoza_dzien_decyzji.png)

## Zawartość

| | |
|---|---|
| [`notebooki/model_kwitnienia.ipynb`](notebooki/model_kwitnienia.ipynb) | cała analiza w kolejności rozdziałów pracy: dane, odczyt faz, kalibracja, walidacja, prognoza, rysunki |
| [`notebooki/rysunki_do_pracy/`](notebooki/rysunki_do_pracy) | rysunki z pracy (PNG, 300 dpi) |
| [`skrypty/`](skrypty) | pobieranie danych w Google Earth Engine i Open-Meteo |
| [`wyniki/json/`](wyniki/json) | wyniki pośrednie, z których korzysta notebook |

| skrypt | co robi |
|---|---|
| `skrypty/fenologia/krzywe_wielo.py` | krzywe NDYI rzepaku dla 19 obszarów i 9 sezonów |
| `skrypty/fenologia/spis_scen.py` | spis wszystkich scen przed odrzuceniem |
| `skrypty/fenologia/wrazliwosc_scen.py` | reguły odrzucania scen, porównanie z COBORU |
| `skrypty/fenologia/f1_klasyfikatora.py` | ocena klasyfikatora na działkach testowych |
| `skrypty/fenologia/maska_przyklad.py` | przykładowa mapa klasyfikatora |
| `skrypty/fenologia/kwitnienie_gatunki.py` | daty kwitnienia na działkach z deklaracji ARiMR |
| `skrypty/fenologia/fenologia_kalibracja.py` | pogoda z Open-Meteo dla środków obszarów |

Pozostałe pliki w `skrypty/` to moduły importowane przez powyższe.

## Uruchomienie

Notebook jest zapisany razem z wynikami, więc można go przeglądać bez uruchamiania.

```bash
pip install -r requirements.txt
earthengine authenticate          # identyfikator projektu GEE w pliku .ee_projekt
jupyter lab notebooki/model_kwitnienia.ipynb
```

Ponowne obliczenia wymagają danych, których nie ma w repozytorium (ok. 2 GB): deklaracji upraw ARiMR 2025, danych IMGW oraz plików pośrednich w `wyniki/cache/` tworzonych przez skrypty. Pogodę dla modelu pobrano 19 VIII 2026 - archiwum Open-Meteo było później poprawiane, więc nowe pobranie może przesunąć daty o około 1 dzień.

## Dane

Sentinel-2 L2A (Copernicus, przez Google Earth Engine) · Open-Meteo · deklaracje upraw ARiMR · obserwacje COBORU · IMGW-PIB
