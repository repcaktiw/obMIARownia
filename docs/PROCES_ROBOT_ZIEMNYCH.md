# Proces obliczeń robót ziemnych

`obmiarownia.earthworks_process.run_earthworks` łączy istniejące etapy:
oś → pikietowanie → dwa profile źródłowych TIN → zamknięte obszary i pola
→ tabela objętości → bilans. Nie zmienia metod obliczeń ani tolerancji.
Nie korzysta z GUI, nie wybiera niwelety i nie dodaje DXF ani raportu.

## Użycie

```python
from obmiarownia.alignment import load_alignment
from obmiarownia.landxml import load
from obmiarownia.earthworks_process import run_earthworks

# Oś i powierzchnie wybiera jawnie wywołujący. API procesu przyjmuje już
# odczytane Alignment oraz dwa Mesh, bez zgadywania ich ról z nazw.
axis = load_alignment('tests/data/cross_sections/alignments/droga_Synt1.xml')
measurement = load('tests/data/cross_sections/tin_profiles/synt1_102.xml')
reference = load('tests/data/cross_sections/tin_profiles/synt1_odniesienie.xml')

run = run_earthworks(
    axis, measurement, reference, start=0, end=750, step=250,
    mode='from_start', include_vertices=False, t_range=(-20, 20),
)
if run.complete:
    table = run.require_table()
    print(table.total_cut_volume, table.total_fill_volume, table.balance)
    # 0 m³, 90000 m³, +90000 m³ (w granicy dokładności float64)
else:
    for issue in run.issues:
        print(issue.station, issue.stage, issue.message)

for section in run.sections:
    print(section.station, section.status, section.frame.reasons)
    if section.comparison is not None:
        for region in section.comparison.regions:
            print(region.kind, region.area, region.vertices)
```

Argumenty `start`, `end`, `step` oraz opcjonalne `mode`, `include_vertices`
delegują do `stationing.generate_sections`. `full_chainage` (domyślnie)
odmierza wielokrotności kroku od pikiety 0; `from_start` od początku zakresu.
Początek i koniec są włączane. `include_vertices=True` dodaje obsługiwane
granice prostych, łuków i klotoid wraz z kompletem przyczyn przy scaleniu.
Nie przypisuje pikiety punktom PI leżącym poza osią, nie dodaje punktów
niwelety i nie wybiera profilu po nazwie.

`t_range` jest opcjonalnym **jawnym ograniczeniem** domiaru do osi,
przekazywanym obu profilom i porównaniu. `None` oznacza rzeczywisty zasięg
pomiaru, bez nowej domyślnej szerokości. Przykładowe −20..20 m są zakresem
scenariusza S1-F, nie ustawieniem domyślnym. Nie przycinamy automatycznie
pomiaru do odniesienia, aby ukryć brak pokrycia. Modeli nie przekształcamy;
muszą być w tym samym układzie planarnym i wysokościowym, w metrach.

Układ E/N, dodatni domiar w prawo (ujemny w lewo) względem rosnącego pikietażu. Pikiety,
domiary, współrzędne i wysokości w m; pola w m²; objętości i bilans w m³.
Obliczenia nie zaokrąglają wartości do prezentacji. **Bilans = nasyp − wykop**.

## Kontrakt wyniku

| Obiekt/pole | Zawartość |
|---|---|
| `EarthworksRun.axis`, `measurement_model`, `reference_model` | Wybrana oś i referencje do wejściowych Mesh; proces ich nie modyfikuje |
| `settings` | Zweryfikowany zakres, krok, tryb, opcja punktów trasy i jawne ograniczenie domiarów |
| `layout` | Oryginalny `SectionLayout`, z tolerancją scalania i pełną diagnostyką pikietowania |
| `sections` | Jeden `EarthworksSection` na każdy wygenerowany przekrój, bez pomijania |
| `section.frame` | Pikieta, pikieta geometryczna, powody dodania, położenie, styczna, normalna i komunikaty |
| `measurement_profile`, `reference_profile` | Profile z pochodzeniem TIN, przerwami i topologią; `None` wyłącznie przy błędzie danego etapu |
| `comparison` | Pełny `ProfileComparison`, w tym wielokąty, przecięcia, mostki `gap_bridge`, pola częściowe i nieporównane zakresy; `None` przy błędzie |
| `comparison.reference_extensions` | Osobna geometria `reference_extrapolation`, kotwice i źródła spadków; pola i objętości obejmują te fragmenty |
| `areas` | `SectionAreas` gotowe do tabeli, z diagnostyką ramki i porównania; `None` dla błędu lub niepełnego porównania |
| `section.diagnostics`, `section.issues` | Komunikaty przekroju i problemy blokujące tabelę |
| `run.table` | Kompletna tabela albo **`None`**; nigdy tabela z pominiętymi niepełnymi przekrojami |
| `run.complete` | Czy istnieje kompletna tabela, a nie czy brak komunikatów informacyjnych/alertów |
| `run.issues` | Wszystkie problemy: pikieta, etap, kod i opis; pikieta `None` tylko dla błędu całej tabeli, np. przepełnienia |
| `run.diagnostics` | Komunikaty z indeksem przekroju od 0, pikietą i `SectionDiagnostic` |
| `elapsed_seconds` | Czas wywołania procesu, bez wcześniejszego importu XML |

Rekordy i krotki wynikowe są niemutowalne. Pełne oryginalne metadane osi,
profili i TIN są dostępne przez `layout`, `frame` i profile. To dane do
przyszłych wizualizacji i DXF; nie ustanawiamy teraz warstw ani encji DXF.

### Status przekroju i kompletność

- `valid`: wyznaczone pola, także **prawidłowe pole 0**, bez oznaczenia braku pomiaru.
- `measurement_missing`: całkowicie brak pomiaru; pola 0, alert i
  `measurement_missing=True`. Oba sąsiednie odcinki liczą się normalnie.
- `measurement_disconnected`: policzone pola na dostępnych rozłącznych
  częściach pomiaru, bez mostka i bez pola na przerwie. To wynik ograniczony
  do tych części, z alertem; jest przekazywalny do tabeli zgodnie z regułą.
- `incomplete`: `comparison.complete=False`, np. brak podpory spadku
  odniesienia, nierozpoznana luka wewnętrzna lub sam kontakt punktowy. Częściowe obszary
  i pola pozostają w `comparison`, ale `areas=None` i **cała tabela nie powstaje**.
- `error`: oczekiwany błąd geometrii któregoś etapu. Zachowujemy ramkę,
  dostępny drugi profil i opis z pikietą, a proces diagnozuje następne przekroje.

Przy `run.table=None` nie prezentujemy częściowych sum jako sum całego zadania.
`run.require_table()` zgłasza `EarthworksProcessError` z pierwszą przyczyną
i liczbą problemów; pełna lista jest w `run.issues`. Nie zmieniamy braku
odniesienia w brak pomiaru ani zero. Skraje odniesienia ekstrapolujemy
według potwierdzonej reguły spadku, a brak podpory pozostaje niepełny. Nie przeskakujemy
niepełnego przekroju w obliczeniu objętości pomiędzy jego sąsiadami.

Błędy globalnych ustawień/modeli lub przygotowania układów przekrojów
zgłaszają `EarthworksProcessError` przed obliczeniami TIN. Nie przechwytujemy
nieoczekiwanych błędów programistycznych jako rzekomych braków danych.

## Alerty, obszary i reguły braków

Proces wykorzystuje bez zmian [profil TIN](PROFILE_TIN.md),
[porównanie profili](POROWNANIE_PROFILI.md) i [tabelę](TABELA_ROBOT_ZIEMNYCH.md).
Potwierdzona wewnętrzna dziura jest łączona prostą z jawnym `gap_bridge`;
pochodzenie odcinka i źródłowych trójkątów pozostaje dostępne. Rozłączne
części nie są łączone. Luki nierozpoznane pozostają bez interpolacji.
Skraje odniesienia są przedłużane do granic pomiaru spadkiem skrajnego
dostępnego odcinka, niezależnie ku mniejszym i większym domiarom. Wynik zachowuje
`reference_extrapolation`, źródłową podporę i diagnostykę przy przekroju;
alert trafia również do przyległych odcinków tabeli. Pomiar pozostaje bez zmian.

Diagnostyka ramki i porównania trafia do `SectionAreas`, a dalej do własnego
wiersza tabeli i obu przyległych odcinków z identyfikatorem źródłowego
przekroju. Dla 10,0(brak),20 m² na pikietach 0,25,50 m otrzymujemy
125+250=375 m³ wykopu; środkowy alert jest na obu odcinkach. Pierwszy
wiersz nadal nie ma poprzedniego odcinka, a odcinek należy do wiersza końca.

Przedłużanie skrajów odniesienia jest już ustalone. Brak całego odniesienia
lub odcinka pozwalającego ustalić spadek pozostaje wynikiem niepełnym.
Nierozstrzygnięte pozostają otwarte wklęsłości
pomiaru i operacyjne traktowanie samego kontaktu punktowego. Proces ich
nie rozstrzyga; zachowuje diagnostykę i blokadę tabeli z poprzedniego etapu.

## Przebiegi real2 — obserwacje, nie niezależne wzorce objętości

Windows/Python 3.13.7; pełny zakres każdej osi, krok 25 m, `full_chainage`,
`include_vertices=True`, `t_range=None`. Hashe obu osi i modeli potwierdzono
względem istniejących manifestów `arcs/reference-values.json`,
`clothoids/reference-values.json` oraz `tin_profiles/sources.json`.
Modele wczytano raz przed pomiarem czasu; trzy przebiegi współdzielą te same
Mesh, więc kolejne korzystają z istniejącego cache geometrii.

| Oś / model pomiaru | Zakres pikiet [m] | Przekroje | Z pomiarem / brak pomiaru | Czas pierwszy / następne [s] |
|---|---|---:|---|---|
| `04_DP1163F` / real2 A | 0..474,4250459 | 33 | 24 / 9 | 0,162 / 0,159; 0,159 |
| `JD3a` / real2 B | 0..112,0830532 | 13 | 10 / 3 | 0,405 / 0,090; 0,080 |

Oba przebiegi zwróciły tabelę, bez błędów geometrii i bez niepełnego
porównania odniesienia. Wszystkie przekroje mają komunikaty diagnostyczne,
głównie odziedziczone informacje o zaokrągleniach importu osi. To 2070 i 334
**rekordy komunikatów**, nie tyle niezależnych wad. Informacje osi powtarzają
się przy przekrojach, co przyszły GUI powinien czytelnie grupować.

Braki pomiaru A: 0; 4,5453773; 192,6307683; 200; 225; 229,4245334;
450; 455,0401233; 474,4250459 m. Braki B: 0; 3,0118919; 112,0830532 m.
Na tej siatce przekrojów prostopadłych nie wystąpiła linia przecinająca
obie rozłączne części A naraz. Nie oznacza to połączenia modelu A;
obsługę takiej przerwy sprawdza analityczny test procesu i wcześniejszy
test lokalnej linii diagnostycznej real2 A.

| Przebieg | Wykop [m³] | Nasyp [m³] | Bilans [m³] |
|---|---:|---:|---:|
| DP1163F/A/odniesienie | 43,378815 | 21028,687094 | +20985,308279 |
| JD3a/B/odniesienie | 9,217832 | 1035,987645 | +1026,769813 |

Kategorie tabeli powyżej uwzględniają korektę z 2026-12-07: pomiar nad
odniesieniem oznacza nasyp. Liczby bezwzględne pozostały bez zmian.
To rezultaty tego procesu i konkretnej siatki, **nie niezależnie potwierdzone
objętości**. Dodanie/usunięcie przekrojów może je zmienić. Lokalne szczegóły
pomiaru zapisano w ignorowanym `output/earthworks-process-observations.json`;
nie dodano pełnych danych ani tego pliku do repozytorium.

Koszt rośnie z liczbą przekrojów i ścian obu TIN: każdy przekrój skanuje
używane punkty i ściany. Pierwsza klasyfikacja luk może obliczyć kosztowną
unię trójkątów. Wynik zachowuje geometrię wszystkich przekrojów w pamięci;
nie wprowadzono indeksu przestrzennego dla linii, streamingu, tła ani limitu
pamięci. Czasy dotyczą tych małych modeli i jednego komputera, nie gwarantują
wydajności na milionach ścian. Nie dodano zależności.

## Testy integracyjne

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.venv-obmiarownia/Scripts/python.exe -B -m pytest tests/test_earthworks_process.py -q -p no:cacheprovider -ra
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
```

Wersjonowane wzorce etapu 2 sprawdzają S1-F/A/V, zamianę modeli oraz S2
fixed i full z punktem załamania i bez niego: pola, objętości odcinkowe, sumy, bilans
i zachowane pochodzenie. SHA-256 źródeł i wzorca jest kontrolowany.
Oczekiwania nie są generowane nowym kodem procesu. Tolerancje testów:
1e−4 m² dla pól, 0,01 m³ dla objętości, zgodnie ze wzorcami; nie zmieniają
obliczeń ani produkcyjnych progów geometrycznych.

Małe analityczne siatki w kodzie testu obejmują oba tryby pikietowania,
łączenie powodów w jednej pikiecie, zero prawidłowe i brak pomiaru,
rozłączne części, wewnętrzną dziurę, niepełne/brakujące odniesienie,
błąd TIN i przepełnienie tabeli. Dwa testy lokalne sprawdzają hashe XML real2
i kontrakt przebiegu, bez udawania niezależnego wzorca rzeczywistych objętości.
Brak lokalnych plików daje jawny skip; niezgodny hash jest błędem.
Testowa zmienna `OBMIAROWNIA_PROFILE_DATA_DIR` wskazuje alternatywny katalog
z real2. Wszystkie testy podstawowe działają bez `_DATA` i `_INFO`.

## Historyczny wynik weryfikacji przed ekstrapolacją (2026-12-06)

Python 3.13.7, istniejące środowisko `.venv-obmiarownia`, bez instalacji
pakietów. Przed zmianami: **558 zaliczonych, 1 pominięty**. Po zmianach:
**586 zaliczonych, 1 pominięty**; w tym **28 testów nowego procesu**.
Dotychczasowe pominięcie dotyczy pustego `tests/data/validation.json` hałd.
Przy wskazaniu brakującego katalogu danych i blokadzie odczytu `_DATA`/`_INFO`
przez audit hook Pythona: **26 zaliczonych, 2 pominięte** testy lokalne real2.
Nie uruchamiano GUI ani budowania EXE w tym etapie. Nie utworzono commita
ani nie wykonano push.

Aktualną konwencję domiarów i migrację historycznych wzorców opisuje
[DOMIARY.md](DOMIARY.md). Nazwy pól API `.t` i `t_range` są zachowane.

Aktualne definicje i interpretację wzorców zawiera
[KLASYFIKACJA_ROBOT_ZIEMNYCH.md](KLASYFIKACJA_ROBOT_ZIEMNYCH.md).

## Przekroje graniczne i zastępcze

Proces domyślnie sprawdza przekroje graniczne i poszukuje zastępstwa pustego profilu. Oryginalny kilometraż tabeli jest oddzielony od rzeczywistej ramki pobrania. Szczegóły: [PROFILE_ZASTEPCZE.md](PROFILE_ZASTEPCZE.md).
