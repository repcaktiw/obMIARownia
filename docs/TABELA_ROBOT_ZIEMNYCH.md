# Tabela robót ziemnych z gotowych pól

`obmiarownia.earthworks_table` jest niezależnym od GUI, importera i TIN modułem
arytmetycznym. Przyjmuje **gotowe pola** przekrojów. Nie porównuje profili,
nie wyznacza pól z TIN i nie generuje raportu. Korzysta wyłącznie z biblioteki
standardowej Pythona; nie wymaga nowych zależności.

## API i jednostki

```python
from obmiarownia.earthworks_table import (
    SectionAreas, SectionDiagnostic, build_earthworks_table,
)

table = build_earthworks_table([
    SectionAreas(station=0, cut_area=10, fill_area=0),
    SectionAreas(
        station=25, cut_area=0, fill_area=0,
        measurement_missing=True,
        diagnostics=(SectionDiagnostic('survey_failure', 'Brak pomiaru.'),),
    ),
    SectionAreas(station=50, cut_area=20, fill_area=8),
])

assert table.rows[0].interval is None
assert table.rows[1].interval.cut_volume == 125
assert table.rows[2].interval.cut_volume == 250
assert table.total_cut_volume == 375
assert table.total_fill_volume == 100
assert table.balance == -275  # nasyp 100 minus wykop 375 m³
```

Pikietaż i odległość: **m**. Pola: **m²**. Objętości: **m³**.
Wszystkie rekordy wynikowe są niemutowalnymi dataclasses, listy wynikowe
są krotkami. Wejście może być listą, krotką lub iteratorem `SectionAreas`.
Funkcja nie modyfikuje wejścia. Jeden przekrój jest poprawny; puste wejście
zgłasza `EarthworksTableError` zamiast sugerować wykonanie pomiaru.

| Obiekt / pole | Znaczenie |
|---|---|
| `SectionAreas` | Pikieta, dostarczone pola, krotka `SectionDiagnostic(code, message)`, jawny znacznik `measurement_missing` |
| `EarthworksTable.rows` | Wiersze w niezmienionej kolejności wejścia |
| `EarthworksRow.source` | Oryginalny rekord wejściowy, także przed zastąpieniem pól zerami przy braku pomiaru |
| `EarthworksRow.station`, `cut_area`, `fill_area` | Zweryfikowana pikieta i efektywne pola użyte do obliczeń |
| `EarthworksRow.measurement_missing`, `diagnostics` | Jawny status pomiaru i pełna diagnostyka przekroju, wraz z ewentualnie dodanym alertem braku pomiaru |
| `EarthworksRow.interval` | Poprzedzający odcinek kończący się w tym wierszu; w pierwszym wierszu `None` |
| `EarthworksInterval` | `station_start`, `station_end`, `distance`, `mean_cut_area`, `mean_fill_area`, `cut_volume`, `fill_volume`, `diagnostics` |
| `SectionDiagnosticRef` | Diagnostyka odcinka: indeks źródłowego przekroju od 0, pikieta, oryginalny obiekt `diagnostic` |
| `total_cut_volume`, `total_fill_volume` | Osobne sumy objętości odcinkowych, 0 dla pojedynczego przekroju |
| `balance` | Nasyp minus wykop [m³]; dodatni = przewaga nasypu, ujemny = przewaga wykopu |
| `balance_decision_required` | Zachowana zgodność z pierwszym API; teraz `None`, decyzja o znaku została podjęta |

## Obliczenia i przypisanie do wiersza

Dla kolejnych przekrojów i−1 oraz i:

```
d_i = s_i − s_(i−1)
średnie_pole_wykopu_i = (pole_wykopu_(i−1) + pole_wykopu_i) / 2
średnie_pole_nasypu_i = (pole_nasypu_(i−1) + pole_nasypu_i) / 2
objętość_wykopu_i = średnie_pole_wykopu_i * d_i
objętość_nasypu_i = średnie_pole_nasypu_i * d_i
```

**Odcinek przypisujemy do wiersza jego końcowego przekroju.** Pierwszy wiersz
zawiera własne pola i diagnostykę, ale `interval=None`: odległość, średnie
pola i objętości odcinkowe nie istnieją. Przyszła tabela/raport powinny je
pozostawić puste, bez tworzenia odcinka o zerowej długości. Ostatni wiersz
ma zwykły odcinek poprzedzający, jeżeli przekrojów jest co najmniej dwa.

Konwencja odpowiada `_INFO/Makieta_roboty_ziemne.xlsx`, arkusz `Roboty ziemne`,
B11:I22: C12=`B12-B11`, F12=`(D11+D12)/2`, G12=`(E11+E12)/2`,
H12=`C12*F12`, I12=`C12*G12`; C11 i F11:I11 są puste. Podczas tego etapu
odczytano wartości i formuły XML skoroszytu bez jego zmiany. SHA-256 źródła:
`5155994d147beba82c2262acfa2e15265750fe57bf2d8b8829fc7ce1ad3c63d4`, zgodny
z manifestem etapu 2. Nie wykonywano przeliczenia w aplikacji Excel.
Zarys GUI w `_INFO/GUI/Projekt_GUI_Roboty_Ziemne.md` wspomina odległość do
następnego wiersza. Dla tej implementacji obowiązuje późniejsze wymaganie
użytkownika i makieta: odcinek przy końcowym przekroju. Materiału GUI nie zmieniono.

Ustalony przez użytkownika bilans robót ziemnych: **nasyp − wykop**.
Wartość dodatnia oznacza przewagę nasypu, ujemna przewagę wykopu, 0 równowagę.
Dla makiety: 7150 − 10800 = **−3650 m³**. To jawna konwencja robót ziemnych;
nie zmienia znaczenia bilansu w dotychczasowym module hałd.

## Brak pomiaru i diagnostyka

Prawidłowe pole 0 nie generuje alertu. Całkowity brak pomiaru trzeba oznaczyć
przez `measurement_missing=True`; samo zero lub treść komunikatu nie zmieniają
statusu. Wtedy **oba efektywne pola wynoszą 0**, również jeżeli wywołujący
dostarczył niezerowe wartości. Wartości wejściowe pozostają w `row.source`.
Walidacja skończonych, nieujemnych pól obowiązuje także taki przekrój.
Tabela sama nie odczytuje profili. Moduł porównania udostępnia już
`ProfileComparison.to_section_areas()`, przekazujący pola, status i diagnostykę;
patrz [porównanie profili](POROWNANIE_PROFILI.md). Niepełne porównanie jest
blokowane przez ten adapter, aby częściowe pola nie udawały pełnego wyniku.

Wynik zachowuje wszystkie dostarczone komunikaty. Przy braku pomiaru dodaje
`SectionDiagnostic` o kodzie `missing_measurement`, jeżeli takiego kodu jeszcze
nie ma. Diagnostyka wejściowa wymaga krotki obiektów z niepustym kodem i treścią.
Istniejący komunikat braku pomiaru zachowuje swoją treść.

Każdy odcinek otrzymuje diagnostykę **obu** końcowych przekrojów, z indeksami
i pikietami źródła. Alert przekroju wewnętrznego jest więc na odcinku
dochodzącym i wychodzącym; alert skrajnego przekroju na jednym odcinku.
Dwa takie same komunikaty z różnych przekrojów pozostają rozróżnialne.
Pojedynczy przekrój zachowuje alert bez tworzenia sztucznego odcinka.

Odcinków sąsiadujących z brakiem pomiaru **nie pomijamy**. Dla pól wykopu
10 i 0 m² na odcinku 25 m wynik wynosi 125 m³. Dla trzech przekrojów
0,25,50 m z polami 10,0,20 m² otrzymujemy 125+250=375 m³; środkowy
przekrój ma alert na obu odcinkach. To zasada potwierdzona w obecnym etapie;
historyczna otwarta kwestia z opisu etapu 2 nie jest już nierozstrzygnięta.

## Walidacja, precyzja i ograniczenia

`EarthworksTableError` obejmuje nieskończone, NaN lub nieliczbowe pikiety i pola,
ujemne pola, błędne rekordy/diagnostykę oraz powtórzone lub malejące pikiety.
Nie sortujemy, nie scalamy i nie naprawiamy wejścia. Ujemny i niezerowy
pikietaż jest dozwolony. Nie ma tolerancji porównywania pikiet: różnica
musi być ściśle dodatnia w reprezentacji float64. Jeżeli wejściowe liczby
zleją się po konwersji do float, powtórzona pikieta zostaje odrzucona.
Nie korzystamy z tolerancji importera osi ani dopasowania do styku.

Liczby są konwertowane do `float`; `bool` nie jest liczbą wejściową.
Brak zaokrąglania do prezentacji. Średnie obliczamy bez przepełniania sumy
dużych pól, sumy objętości przez `math.fsum`. Nieskończone różnice pikiet,
objętości lub sumy są błędami. Obowiązują ograniczenia float64, w tym jego
rozdzielczość i reprezentacja bardzo małych liczb; nie obiecujemy dokładności
60 cyfr zapisanych we wzorcach. Tolerancje dotyczą wyłącznie porównań testowych:
0 dla dokładnie reprezentowalnych wyników makiety; 1e−7 m³ bezwzględnie dla
synt1/synt2 (ostrzej niż 0,01 m³ akceptacji etapu 2); 1e−12 m dla różnic pikiet
zapisanych dziesiętnie. Nie zmieniają danych ani algorytmu.

Wyniki są metodą średnich pól **dla podanych pikiet**, nie dokładną całką TIN.
Nie ma interpolowania brakujących przekrojów, wyznaczania zakresu pomiaru,
domykania obszarów, obsługi częściowego braku jednego modelu, współczynników
spulchnienia ani eksportu w module tabeli. Wyznaczanie pól należy do osobnego
modułu porównania profili. Nie zmieniono algorytmów hałd ani GUI.

## Odtwarzalne testy

```powershell
.venv-obmiarownia/Scripts/python.exe -B -m pytest tests/test_earthworks_table.py -q -p no:cacheprovider
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
```

Testy podstawowe korzystają wyłącznie z wersjonowanego
`tests/data/cross_sections/reference-values.json` oraz małych przykładów w teście.
Kontrolują SHA-256 wzorca:
`4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455`.
Nie potrzebują `_DATA`, `_INFO`, GUI ani nowych fixture'ów z pełnymi plikami.

- Makieta: 11 wierszy, 10 odcinków, osobne średnie i wyniki odcinkowe,
  sumy **10 800 m³ wykopu / 7150 m³ nasypu**, brak pierwszego odcinka.
- Pierwsze trzy pary pól makiety z pikietami 0,10,40 m:
  odcinki wykopu 360 i 1530 m³, nasypu 80 i 405 m³;
  razem **1890 m³ / 485 m³**.
- Wszystkie 7 zapisanych wariantów synt1/synt2, także z zamianą pól wykopu
  i nasypu: wejściowe pola i oczekiwane objętości pochodzą z niezależnego etapu 2.
  Test nie wyznacza pól z TIN ani nie oblicza oczekiwanych wyników kodem produkcyjnym.
- Brak pomiaru na skraju i w środku, propagacja diagnostyki, zera prawidłowe,
  jeden przekrój, nieprawidłowe dane, brak sortowania, pełne wartości przed
  prezentacją i kontrola przepełnienia zakresu liczbowego.

Oryginalnych wzorców i danych lokalnych nie zmieniono. Testy obejmują też
dodatni, ujemny i zerowy bilans oraz −3650 m³ dla makiety. Gotowe pola może
dostarczać osobny moduł porównania profili; nierozstrzygnięte braki odniesienia
pozostają opisane w jego dokumentacji.

## Historyczny wynik weryfikacji pierwszego etapu tabeli (2026-12-06)

Python 3.13.7, Windows, istniejące środowisko `.venv-obmiarownia`, bez instalacji
zależności. Przed zmianami pełny pytest: **440 zaliczonych, 1 pominięty**.
Po zmianach: **508 zaliczonych, 1 pominięty**; w tym **68 nowych testów tabeli**.
Pominięcie jest dotychczasowe: pusty zestaw `tests/data/validation.json`
w `tests/test_validation_files.py`. Użyto poleceń powyżej, z
`PYTHONDONTWRITEBYTECODE=1`. Dodatkowe uruchomienie nowych testów z audytem
Pythona blokującym otwieranie plików pod `_DATA` i `_INFO`: **68 zaliczonych**.

`main.py --version` i `python -m obmiarownia --version` zwracają `0.1.0`.
`main.py --self-test output/selftest_earthworks_table` zakończył się `ok=true`
po uruchomieniu poza piaskownicą: kontrole GUI, ikon, PDF, LandXML i CRS.
W piaskownicy wcześniejszą próbę zatrzymał błąd Tcl/Tk „Can't find a usable
init.tcl”, mimo istnienia pliku; nie była to zaliczona próba. Nie budowano EXE.

Kontrola hashy 85 zastanych plików kodu, testów, dokumentacji i makiety
wykazała zmianę tylko `README.md`. `terrain_profile.py`, jego testy, fixture'y,
wzorce oraz dotychczasowe zmiany `docs/PIKIETOWANIE.md` pozostały nienaruszone.
Nie utworzono commita ani nie wykonano push.
