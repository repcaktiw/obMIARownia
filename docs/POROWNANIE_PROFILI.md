# Porównanie pomiaru i odniesienia: zamknięte obszary przekroju

`obmiarownia.profile_comparison.compare_profiles` przyjmuje dwa wyniki
`terrain_profile.intersect_tin` na **tej samej linii**. Wynikiem są osobne
wielokąty wykopu i nasypu, pola, punkty przecięcia, pokrycie i diagnostyka.
Nie dodano GUI, DXF, raportu ani nowego silnika objętości.

## Konwencje i potwierdzone źródła zasad

- E/N i dodatni domiar w prawo względem rosnącej pikiety pochodzą z `SectionFrame`
  w `stationing.py`. Porównanie nie odwraca kierunku ani nie zmienia początku t.
- **Nasyp: H_pomiar > H_odniesienie; wykop: H_pomiar < H_odniesienie.**
  Równe rzędne nie tworzą obszaru ani pola. To obowiązująca decyzja użytkownika
  z 2026-12-07; zastępuje odwrotne nazwy z etapu 2. Oryginalne wzorce
  zachowano, a testy jawnie zamieniają ich kategorie bez zmiany geometrii.
  Role modeli podaje wywołujący, bez wnioskowania z nazw.
- Domknięcie pionowe na granicach porównywanego obszaru odpowiada opisowi
  wielokątów we wzorcach oraz bieżącej decyzji użytkownika. Zakres bierze się
  z rzeczywistego pomiaru; można go dodatkowo ograniczyć jawnym `t_range`.
- Łączenie wewnętrznej luki prostą dotyczy obu profili. Ogólna reguła jest
  zapisana w projekcie `_INFO/GUI/Projekt_GUI_Roboty_Ziemne.md`, rozdział 2;
  rozdział 6, podrozdział „Przekrój”, wymaga oznaczenia interpolacji i modelu, którego
  dotyczy (akapit „Interpolowaną lukę…”). Bieżące wymaganie ogranicza tę regułę
  do potwierdzonej wewnętrznej dziury i wyklucza łączenie rozłącznych pomiarów.
- Późniejsze ustalenie użytkownika dodaje ekstrapolację **skrajów odniesienia**
  do granic pomiaru po spadku odpowiedniego skrajnego odcinka. Nie zmienia
  profilu pomiaru ani reguł przerw między jego częściami.
- Projekt GUI jest kontekstem prezentacji, a nie wzorcem liczbowym. Nie
  znaleziono osobnej, wiążącej specyfikacji warstw/encji DXF; zachowujemy
  pochodzenie geometrii potrzebne do późniejszego odróżnienia linii.
- Nie zmieniamy zachowania, raportu ani algorytmów modułu „Różnica modeli”.
  Zmiana dotyczy klasyfikacji obszarów przekrojowych; tabela otrzymuje już
  poprawnie nazwane pola. Bilans nadal wynosi nasyp minus wykop.

## API

```python
from obmiarownia.landxml import load
from obmiarownia.terrain_profile import intersect_tin
from obmiarownia.profile_comparison import compare_profiles
from obmiarownia.earthworks_table import build_earthworks_table

# frame pochodzi z locate_section; role powierzchni są jawne.
measurement = intersect_tin(load('pomiar.xml'), frame)
reference = intersect_tin(load('odniesienie.xml'), frame)
result = compare_profiles(measurement, reference)

for region in result.regions:
    print(region.kind, region.area, region.vertices)
    for edge in region.measurement_spans:
        print(edge.origin, edge.source_span.face_indices)

section_areas = result.to_section_areas()  # pikieta z measurement.frame
# Dla SectionLine: result.to_section_areas(station=123.45).
table = build_earthworks_table([section_areas])
```

Obie linie muszą mieć identyczny środek i kierunek po normalizacji wykonanej
przez `intersect_tin`. Przy dwóch `SectionFrame` ich pikiety muszą być równe.
Nie transformujemy układów ani nie uzgadniamy CRS; modele muszą być już
w tym samym układzie planarnym i wysokościowym. Wymagane są jednostki metrów.
Opcjonalny `t_range=(a,b)` jest skończonym, rosnącym zakresem domiarów; ogranicza
rzeczywiste pokrycie pomiaru, nigdy go nie rozszerza.

| Pole `ProfileComparison` | Znaczenie |
|---|---|
| `measurement`, `reference` | Oryginalne profile z pełnym pochodzeniem TIN, punktami styczności i diagnostyką |
| `measurement_spans`, `reference_spans` | Uporządkowane odcinki źródłowe oraz ewentualne mostki przez potwierdzone dziury; nie modyfikują źródeł |
| `measurement_ranges` | Przedziały obliczenia wynikające z pomiaru po dozwolonych mostkach i ograniczeniu domiarów |
| `compared_ranges` | Część tych przedziałów faktycznie pokryta odniesieniem |
| `gap_treatments` | Rola modelu, oryginalny `ProfileGap` z topologią i akcja: `bridged`, `excluded`, `unresolved` |
| `uncompared_ranges` | Przedziały pomiaru nadal bez odniesienia po dozwolonych uzupełnieniach; bez pola |
| `reference_extensions` | Osobne rekordy `ReferenceExtension`: geometria ekstrapolacji, strona, kotwica, spadek i źródłowy odcinek odniesienia |
| `intersection_points` | Punkty przecięcia lub odosobnionego styku, t,H; bez udawania nieskończonej listy przy pokrywaniu linii |
| `coincident_ranges` | Dodatniej długości odcinki identycznych profili; pole 0 |
| `regions` | Oddzielne `EarthworksRegion`: `kind='cut'/'fill'`, zamknięty pierścień `vertices`, `area`, `measurement_spans`, `reference_spans` |
| `cut_area`, `fill_area` | Osobne sumy pól obszarów; przy `complete=False` są to tylko dostępne pola częściowe |
| `measurement_missing` | Całkowity brak pomiaru, odróżniony od poprawnego pola 0 |
| `complete` | Czy ustalone reguły pozwoliły policzyć cały wybrany pomiar; jawne zero braku pomiaru też jest przekazywalne |
| `diagnostics` | Krotka `SectionDiagnostic(code,message)`: także komunikaty obu profili z prefiksem roli |

`vertices` powtarza pierwszy punkt na końcu. Współrzędne pierścienia to t,H
w metrach, pole w m². Granice w t nie są zaokrąglane do prezentacji.
`ComparedSpan` zachowuje przycięte `start/end` i `source_span` wskazujący
cały oryginalny odcinek z indeksami ścian i wysokościami źródłowymi.
`origin` deleguje do tego źródła: `tin`, **`gap_bridge`** lub
**`reference_extrapolation`**. Dla mostka i ekstrapolacji
`face_indices=()` — nie przypisujemy go fikcyjnemu trójkątowi. Końce mostka
zachowują prawdziwe podpory i ich pochodzenie. To dane do przyszłego stylu
linii GUI i DXF, bez narzucania teraz nazw warstw czy rodzaju encji.

## Topologia i braki

Sam układ przerw t nie rozstrzyga, czy to dziura czy rozłączne części.
`ProfileGap` rozszerzono o `kind`, `component_indices`, `hole_index`,
wyznaczane z **unii XY źródłowych trójkątów**, bez nowej triangulacji.
Szczegóły i koszt pierwszej klasyfikacji: [PROFILE_TIN.md](PROFILE_TIN.md).

| Przypadek | Zachowanie |
|---|---|
| Potwierdzona zamknięta dziura w pomiarze lub odniesieniu, z dwiema podporami | Prosta pomiędzy końcami źródłowych odcinków; `gap_bridge`, diagnostyka, zapis `bridged` |
| Rozłączne części pomiaru | Osobne przedziały i obszary; alert `measurement:disconnected_measurement`; brak pola na przerwie, `excluded` |
| Wklęsły otwarty obrys, brak topologii, niepewna klasyfikacja lub niewystarczające podpory | Przerwa zachowana; `unresolved`; żadnego mostka. Jeśli dotyczy zakresu obliczeń, wynik niepełny |
| Brak odniesienia na skraju pomiaru, z dostępnym odcinkiem do wyznaczenia spadku | Osobno lewy i prawy kraniec; ekstrapolacja spadkiem skrajnego odcinka, `reference_extrapolation`, alert i uwzględnienie obszarów w pełnych polach |
| Nieuzupełniona wewnętrzna przerwa odniesienia lub brak podpory spadku | Tylko dostępne obszary, `uncompared_ranges`, `complete=False` i alert; ekstrapolacja skrajów nie wypełnia przerwy wewnętrznej |
| Całkowicie brak odniesienia przy istniejącym pomiarze | Bez obszarów, `complete=False`; zero dostępnego pola nie oznacza poprawnego zera całego przekroju |
| Całkowicie brak pomiaru, także gdy brakuje obu modeli | Pola 0, `measurement_missing=True`, alert `missing_measurement`; możliwe przekazanie do tabeli |
| Tylko punkt styczności pomiaru, bez dodatniej długości | Brak obszaru, zachowany oryginalny punkt i diagnostyka; `complete=False`, bez udawania całkowitego braku pomiaru |
| Jawny zakres poza istniejącym pomiarem | Pusty wybór z diagnostyką, nie dowód braku pomiaru; `complete=False` |

Braki poza wybranym zakresem nie blokują wyniku. Na granicach dostępnego
wspólnego pokrycia również powstają pionowe zamknięcia, ale taki obszar jest
**częściowy**, jeśli po zastosowaniu ustalonej ekstrapolacji odniesienie nadal
nie pokrywa całego pomiaru. Nie udajemy,
że pionowe domknięcie rozstrzyga brak danych poza nim.

### Decyzje nadal potrzebne

Przedłużenie skrajów odniesienia jest już ustalone i opisane poniżej.
Brak całego odniesienia lub sam kontakt punktowy nie dostarczają spadku:
wynik pozostaje niepełny, z diagnostyką, bez zastępowania odniesienia zerem.
Decyzji wymaga ewentualne liczenie przez otwartą wklęsłość pomiaru
niebędącą zamkniętą dziurą oraz operacyjne traktowanie samego kontaktu
punktowego jako przekroju pomiarowego. Do tego czasu te przypadki pozostają
jawne i nie są automatycznie przekazywane jako pełne pola do tabeli.

## Ekstrapolacja skrajów odniesienia

Dla każdego krańca niezależnie wybieramy skrajny **źródłowy** odcinek
odniesienia o dodatniej długości. Spadek i rzędna przedłużenia wynoszą:

```
g = (H_1 − H_0) / (t_1 − t_0)          [m/m]
H(t) = H_kotwicy + g * (t − t_kotwicy) [m]
```

Przy dolnej granicy domiaru kotwicą jest początek pierwszego odcinka, przy górnej
koniec ostatniego. Mogą mieć różne spadki. Nie wyznaczamy spadku z mostka
przez dziurę ani z pojedynczego punktu. Oryginalny `reference` pozostaje
bez zmian, tak samo cały profil pomiaru. Dodane odcinki są w
`reference_spans` i osobno w `reference_extensions`.

`ReferenceExtension` przechowuje:

- `span` z `origin='reference_extrapolation'` i pustym `face_indices`;
- `source_span`: rzeczywisty odcinek TIN odniesienia będący podporą spadku;
- `anchor`: źródłowy punkt krańcowy oraz `slope`: spadek dH/dt;
- `side`: `left` dla przedłużenia ku mniejszym domiarom, `right` ku większym domiarom.

Dla ramek osi są to również fizyczne strony trasy: ujemny domiar jest
w lewo, dodatni w prawo względem rosnącego pikietażu. Przy samym `SectionLine`
wywołujący odpowiada za skierowanie normalnej w prawo. Syntetyczne punkty ekstrapolacji
nie mają ściany TIN (`height_face_index=-1`); kotwica zachowuje prawdziwe
pochodzenie. `ComparedSpan.source_span` w regionie wskazuje na dodany span;
odpowiadający mu rekord `ReferenceExtension` zachowuje źródłową podporę.
Pozwala to wyświetlić fragment linią przerywaną i później przypisać go
do osobnej warstwy DXF, bez implementowania teraz eksportu.

Geometria ekstrapolacji jest przycięta do rzeczywistych przedziałów pomiaru
(z uwzględnieniem jawnego `t_range`). Nie dodajemy jej przez przerwę między
rozłącznymi pomiarami i nie domykamy tam pola. Brak wewnątrz zasięgu
odniesienia nadal podlega dotychczasowej klasyfikacji luk, nie tej regule.
Ekstrapolacja wchodzi do przecięć, zamkniętych obszarów i pól tak samo jak
inne odcinki; `to_section_areas()` przekazuje te pola do tabeli objętości.

Diagnostyka: `reference:extrapolated_left`, `reference:extrapolated_right`.
Przy braku odcinka lub niemożności obliczenia skończonego spadku/rzędnej:
`reference:extrapolation_unavailable`, zachowana przerwa i `complete=False`.
Obie strony są oceniane niezależnie. Brak pomiaru nadal daje jawne pola 0
i alert, bez tworzenia ekstrapolacji i bez zmiany sąsiednich objętości.

Kontrole analityczne: dla M=10, R=3+t na [0,10] przecięcie jest w t=7,
nasyp 7·7/2=24,5 m², wykop 3·3/2=4,5 m². Wynik jest ten sam przy
źródłowym zakresie R=[2,10], [0,8] lub [2,8], po właściwym przedłużeniu.
Dla R=3−t nasyp wynosi 120 m², dla R=3: 70 m². Dla stałych takich pól
na pikietach 0,25,50 m wariant R=3+t daje 1225 m³ nasypu, 225 m³ wykopu
i bilans +1000 m³. Wartości pochodzą z równań prostych i pól figur,
nie z kodu produkcyjnego.

## Przecięcia, obszary i precyzja

Przesuwamy się po uporządkowanych odcinkach obu profili. Każdy wspólny
przedział dzielimy w węzłach źródłowego TIN i w liniowym zerze różnicy H.
Odcinki profili są liniowe, więc w takim podprzedziale różnica ma stały znak.
Sumowanie pól trapezów/trójkątów daje pole zamkniętego wielokąta. Metoda
nie zastępuje źródłowej triangulacji. Pola i ich sumy korzystają z float64
i `math.fsum`; niewyrażalne/przepełnione wyniki zgłaszają `ProfileComparisonError`.

Sąsiednie części tego samego znaku łączymy w jeden obszar tylko przy zgodnej
geometrii końców obu profili. W punkcie zerowej różnicy obszary rozdzielamy,
także gdy znak po obu stronach jest ten sam. Nie tworzymy wielokąta
samostykającego w jednym punkcie. Przy numerycznej nieciągłości wysokości
akceptowanej przez TIN zachowujemy oddzielne obszary i źródłowe końce;
nie tworzymy niejawnej rampy. Połączenie na granicy ma zerową szerokość.

Nie wprowadzono tolerancji zacierającej rzeczywistą różnicę między modelami:
równość H oznacza dokładną równość wartości float. Dodatnia różnica 1e−9 m
na 10 m daje 1e−8 m², a nie „równe modele”. Identyczne odcinki dają
`coincident_ranges` i prawidłowe pole 0 bez alertu braku pomiaru. Samotne
dotknięcie obu linii daje punkt przecięcia i nie generuje obszaru 0 m².
Nie scalamy pobliskich t ani nie wypełniamy małej przerwy z powodu jej rozmiaru.

Odziedziczono jawne progi numeryczne etapu TIN: klasyfikacja wierzchołków
na linii od 1e−9 m, zgodność wysokości źródłowego węzła 1e−7 m, norma
wektora 1e−12. Nie zmieniono ich. Tolerancja węzła TIN **nie** jest progiem
uznawania dwóch różnych profili za identyczne. Przy przecięciu wyznaczamy
wspólne t i reprezentatywne H z interpolacji pomiaru; oryginalne odcinki
pozostają dostępne. Zwykła reszta float w H na matematycznym przecięciu
nie tworzy trzeciego, sztucznego obszaru. Jeśli punktu przecięcia nie da się
odróżnić od końców w float64, zgłaszamy błąd zamiast zaokrąglać geometrię.
Topologiczne rozpoznanie dziury przez GEOS jest zachowawcze i nie stosuje
buforowania obrysu: niepewny wynik pozostaje nierozpoznany.

## Przekazanie do tabeli i bilans

`result.to_section_areas(station=None)` przenosi pola, diagnostykę i jawny
znacznik braku pomiaru. Pikieta domyślnie pochodzi z `measurement.frame`.
Przy profilu `SectionLine` musi zostać podana. Pikieta jawna nie może
zaprzeczać `SectionFrame`. Wynik `complete=False` zgłasza błąd zamiast
przekazywać częściowe pola jako pełne. Nie blokujemy przekroju z potwierdzoną
przerwą między rozłącznymi pomiarami: pola na jego dostępnych częściach są
wyznaczone zgodnie z regułą, a przerwa pozostaje wyłączona z alertem.

Tabela zachowuje alerty przekroju i obu przyległych odcinków. Dla pól
10,0(brak),20 m² na pikietach 0,25,50 m otrzymujemy 125+250=375 m³ wykopu.
Ustalony teraz bilans tabeli to **suma nasypu − suma wykopu**: dodatni oznacza
przewagę nasypu, ujemny wykopu. Makieta: 7150−10800 = **−3650 m³**.
Nie zmieniono konwencji objętości odcinkowych przy końcowym przekroju.

## Testy i ograniczenia

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.venv-obmiarownia/Scripts/python.exe -B -m pytest tests/test_profile_comparison.py tests/test_earthworks_table.py -q -p no:cacheprovider -ra
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
```

Małe dane analityczne są w teście oraz w istniejącym wersjonowanym
`tin_profiles/analytic-meshes.json`; użyto także propozycji analitycznych
z etapu 2: pola 60 m² przy nachylonym mostku i osobne obszary 2,2,2 m².
Podstawowe testy nie odczytują `_DATA` ani `_INFO`.

Wszystkie 18 przekrojów wzorcowych S1-F, S1-A, S1-V oraz S2 fixed/full
porównujemy od źródłowych, wersjonowanych TIN po pola i geometrię regionów.
SHA-256 źródeł i pliku wzorcowego jest sprawdzany. Wartości oczekiwane
pochodzą z niezależnego etapu 2: punkty, wielokąty i rachunki Decimal,
a nie z kodu porównania uruchamianego podczas testu. Kontrola wielokątów
obejmuje ważność GEOS, pola i brak nakładania. Tolerancja względem etapu 2
wynosi 1e−4 m² dla pól i pola różnicy symetrycznej; jest progiem testu,
nie zmianą danych. Proste przypadki analityczne mają wyniki dokładne lub
ściślejsze tolerancje numeryczne.

Test lokalny real2 A sprawdza hashe pomiaru i odniesienia oraz zachowanie
przerwy około 60,061438259 m: klasyfikację rozłącznych części i brak mostka
lub pola na tej przerwie. **Nie jest niezależnym wzorcem rzeczywistych pól**.
Brak plików daje jawny skip; niezgodny hash jest błędem. Lokalizację można
zmienić przez testową zmienną `OBMIAROWNIA_PROFILE_DATA_DIR`, wspólną
z wcześniejszymi testami profilu.

Nie ma globalnej certyfikacji TIN, automatycznej transformacji CRS,
ekstrapolacji bez źródłowej podpory, korekty danych źródłowych, zaokrąglania prezentacji,
zapisu projektu ani eksportu. Pierwsze rozpoznanie topologii może wymagać
kosztownej unii trójkątów; kolejne przekroje korzystają z cache tego samego Mesh.
Nie zmieniono silnika hałd, osi, pikietowania, oryginalnych danych ani wzorców.

## Historyczna weryfikacja etapu przed ekstrapolacją (2026-12-06)

Istniejące środowisko Windows/Python 3.13.7; bez instalowania zależności.
Przed zmianami pełna regresja: **508 zaliczonych, 1 pominięty**.
Po zmianach: **558 zaliczonych, 1 pominięty** (pusty `tests/data/validation.json`
hałd, bez nowego pominięcia na dostępnych danych). Porównanie ma **47 testów**,
łącznie z lokalnym real2 A; tabela ma **71 testów** (trzy nowe testy znaku
bilansu i uaktualnione sprawdzenie −3650 m³ makiety).

Przy wskazaniu brakującego katalogu przez `OBMIAROWNIA_PROFILE_DATA_DIR`
oraz jednoczesnym blokowaniu odczytów `_DATA`/`_INFO` przez audit hook Pythona:
**117 zaliczonych, 1 pominięty** w testach porównania i tabeli. Pominięty
test jawnie zgłasza brak lokalnego XML real2 A. Podstawowe testy oraz wszystkie
syntetyczne wzorce nadal działają. Nowe oczekiwania liczbowe nie powstają
z produkcyjnego kodu porównania podczas testu.

Nie uruchamiano GUI/self-testu ani budowania EXE w tym etapie; pełny pytest
obejmuje istniejące testy silnika hałd, LandXML, osi, profili i raportu PDF.
Nie tworzono commita ani nie wykonywano push.

## Weryfikacja ekstrapolacji (2026-12-06)

Przed zmianą reguły: **586 zaliczonych, 1 pominięty**. Po zmianie:
**602 zaliczonych, 1 pominięty** w pełnej regresji (pusty zestaw walidacyjny
hałd). Wykorzystano istniejący Python 3.13.7 bez instalacji zależności.
Dodano 15 testów porównania i 1 test procesu, a dotychczasowe oczekiwania
blokady przy brakach skrajnych zastąpiono ustaloną ekstrapolacją.
Testy obejmują obie strony i trzy znaki spadku, różne spadki krańcowe,
przecięcie profili na ekstrapolacji, brak podpory, nieuzupełnioną przerwę
wewnętrzną, rozłączne pomiary, pola, objętości i alerty odcinków tabeli.

Po zablokowaniu odczytów `_DATA`/`_INFO` przez audit hook i wskazaniu
brakującego katalogu lokalnego: **88 zaliczonych, 3 pominięte** w testach
porównania i procesu. To jawne pominięcia real2, nie zaliczone kontrole.
Nie zmieniono oryginalnego pomiaru, triangulacji, tolerancji, danych źródłowych,
wzorców ani reguły zera przy całkowitym braku pomiaru. Nie tworzono commita.

Aktualną konwencję domiarów i migrację historycznych wzorców opisuje
[DOMIARY.md](DOMIARY.md). Nazwy pól API `.t` i `t_range` są zachowane.

Korektę kategorii, migrację wzorców i kontrolę real2 opisuje
[KLASYFIKACJA_ROBOT_ZIEMNYCH.md](KLASYFIKACJA_ROBOT_ZIEMNYCH.md).
