# Konwencja domiarów przekrojów poprzecznych

## Kontrakt obecnego API i GUI

Patrząc zgodnie z rosnącym pikietażem: **lewa strona — domiar ujemny,
oś — domiar 0, prawa strona — domiar dodatni**. Współrzędne planarne
pozostają E/N. Wykres ma podpis **Domiar [m]** i zwykłą rosnącą oś poziomą:
strona lewa jest po lewej ekranu, prawa po prawej. Nie stosuje lustrzanego
odwracania ani zmiany znaku wyłącznie w prezentacji.

Dla jednostkowej stycznej trasy `u=(u_E,u_N)` dodatnia normalna to
`n=(u_N,-u_E)`. Punkt o domiarze `d` ma położenie `C+d*n`. Na załamaniu
nadal najpierw wyznaczamy dwusieczną stycznych; zasada punktu z segmentu
dochodzącego i wszystkie tolerancje pozostają bez zmian. Dotyczy to
prostych, łuków i klotoid. Nie zmieniono współrzędnych osi ani danych TIN.

Jest to **zmiana semantyki publicznego API**, nie tylko etykiet GUI:

| Dane | Obecna konwencja |
|---|---|
| `SectionFrame.normal_en` | Jednostkowy kierunek w prawo; styczna i środek bez zmian |
| `SectionLine.normal_en` | Jawny kierunek dodatniego domiaru; wywołujący podaje prawą normalną trasy |
| `ProfilePoint.t`, `ProfileSpan`, punkty izolowane | Domiar w metrach, ujemny w lewo; H i źródłowe indeksy bez zmian |
| `t_range`, `requested_range`, `evaluated_range` | Rosnące granice domiaru, od minimum do maksimum |
| Fragmenty, przerwy, zakresy pomiaru/porównania | Uporządkowane według rosnącego domiaru |
| Przecięcia i `EarthworksRegion.vertices` | Domiar/wysokość w tej samej konwencji; pierścień zamknięty |
| Mostki i `reference_extrapolation` | Ta sama konwencja; zachowane źródło, kotwica i podpora |
| `ReferenceExtension.side` | `left` ku mniejszym domiarom, fizycznie w lewo; `right` w prawo |
| `ReferenceExtension.slope` | Zmiana wysokości na metr rosnącego domiaru |

Nazwy parametrów `t_range`, pól `.t`, `.t_start`, `.t_end`, `.t_min`,
`.t_max` pozostawiono dla uniknięcia zbędnej przebudowy. W opisach dla
użytkownika oznaczają **domiar**. W kodzie GUI nazwy pól formularza nadal
są techniczne; widoczne etykiety, legenda, pomoc i komunikaty używają słowa
„domiar” lub „domiar do osi”.

Nie ma wewnętrznej reprezentacji o dawnej konwencji: ramki od początku
mają normalną w prawo, a przecięcia źródłowych trójkątów wyznaczają wyniki
w tym układzie i porządkują je rosnąco. Porównanie, tabela, GUI i przyszły
DXF korzystają z tych samych wyników. Nie wolno ponownie odwracać ich znaku
w przyszłym eksporcie. Eksportu DXF nie zaimplementowano.

Sam `SectionLine` nie zawiera stycznej ani osi, więc nie da się ustalić jego
fizycznej lewej/prawej strony na podstawie samego wektora. Dodatni kierunek
podaje wywołujący. Dla trasy należy użyć `locate_section`/`generate_sections`
albo jawnie dostarczyć prawą normalną; nie ma niejawnej konwersji dowolnego
wektora wejściowego. Dwie porównywane linie nadal muszą mieć identyczny
środek i kierunek.

## Przykład API i migracja zakresu

```python
from obmiarownia.stationing import locate_section
from obmiarownia.terrain_profile import intersect_tin
from obmiarownia.profile_comparison import compare_profiles

frame = locate_section(axis, 100.0)
# Od 4 m w lewo do 2 m w prawo. Bez zaokrąglania danych wejściowych.
measurement = intersect_tin(measurement_tin, frame, t_range=(-4.0, 2.0))
reference = intersect_tin(reference_tin, frame, t_range=(-4.0, 2.0))
comparison = compare_profiles(measurement, reference)
for fragment in measurement.fragments:
    for point in fragment.points:
        print(point.t, point.h)  # domiar [m], wysokość [m], rosnący domiar
```

Dawne ograniczenie `(-2,4)` odpowiada teraz `(-4,2)`. Zachowanie tych samych
liczbowych granic przy niesymetrycznym zakresie oznaczałoby inny fizyczny
pas i mogłoby zmienić pola. Brak zapisu sesji/eksportu przekrojowego w tej
wersji oznacza, że nie migrujemy plików użytkownika.

## Historyczne niezależne wzorce

Oryginalne JSON, XML, hashe i generator wzorców pozostały niezmienione.
W szczególności `tests/data/cross_sections/reference-values.json` nadal ma
SHA-256 `4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455`.
Wzorce ramek osi etapu 2, łuków, klotoid i porównania eksportów DK29
zapisano z dodatnią normalną **w lewo**. Testy jawnie mapują:

- normalna: `n_nowe = -n_źródłowe`; środek i styczna bez zmian;
- domiar: `d_nowe = -d_źródłowe`; wysokość bez zmian;
- przedział: `[a,b] -> [-b,-a]`;
- uporządkowany profil: odwrócenie kolejności i znaku domiarów;
- pierścień obszaru: odwrócenie znaku pierwszej współrzędnej oraz kolejności
  wierzchołków; sprawdzenie zamknięcia i geometrii;
- pola, objętości i bilans: bez zmiany znaku ani wartości.

Źródłowe skalarne wyniki testów analitycznych bez osi odnoszą się do jawnego
wektora ich `SectionLine`; nie przypisujemy im automatycznie fizycznej strony
drogi. Dotyczy to także lokalnych linii diagnostycznych TIN zapisanych
w `tin_profiles/sources.json`. Nie są to ramki trasy do migracji.

## Kontrola niezmienności i testy (2026-12-06)

Przed zmianami: Python 3.13.7, **634 zaliczone, 1 pominięty**. Po zmianach:
**640 zaliczonych, 1 pominięty** (dotychczasowy pusty `validation.json`).
`tests/test_offset_convention.py` dodaje sześć przypadków bez danych lokalnych:
fizyczne strony i odwrócenie kierunku osi, niesymetryczny zakres, rosnącą
kolejność profilu i wykresu, rozłączne części, jednostronną ekstrapolację,
dziurę z mostkiem, kontakt punktowy, dwusieczną i geometrię obszarów.

Kontrola analityczna: trasa na wschód, pomiar od N=−3 do N=5, H=4+N,
odniesienie H=0. Wynik domiarów: −5..3, wysokości końców 9..1 m.
Pole nasypu `8*(9+1)/2=40 m²`; dla osi 50 m objętość 2000 m³.
Ograniczenie domiarów −4..2 daje pole `6*(8+2)/2=30 m²` i 600 m³
na długości 20 m. Te wyniki ustalono rachunkiem analitycznym.

Oddzielnie porównano stan silnika przed zmianą i po niej na tych samych
fizycznych zakresach, z tymi samymi hashami źródeł. To test niezmienności,
nie niezależne potwierdzenie objętości danych rzeczywistych:

| Przebieg | Przekroje | Wykop [m³] | Nasyp [m³] |
|---|---:|---:|---:|
| S1-F, zakres −20..20 | 4 | 0 | 90000 |
| S1-A, zakres −200..200 | 4 | 48637,07846993158 | 1214859,2024503183 |
| S1-V, zakres −200..200 | 4 | 365319,40844433324 | 133734,51139929146 |
| S1-F, dawniej −7..13, teraz −13..7 | 4 | 0 | 45000 |
| S2 pełne pokrycie z załamaniem | 3 | 8161,630847550683 | 0 |
| DP1163F/A, krok 25 m i punkty trasy | 33 | 43,378814999411574 | 21028,687094288787 |
| JD3a/B, krok 25 m i punkty trasy | 13 | 9,21783211220313 | 1035,9876448699854 |

Największa różnica pola: 1,14e−13 m²; sum objętości/bilansu: 3,64e−12 m³;
wierzchołków obszarów po odtworzeniu E/N/H: 1,42e−14 m. Są to reszty float64
po odwróceniu kierunku, bez zmiany progów geometrycznych. Liczba przekrojów,
ich środki i statusy pozostały takie same. Synt1/Synt2 nadal przechodzą
porównania z niezależnymi wzorcami, także po zamianie modeli.

Kontrolę GUI wykonuje `tools/gui_cross_sections_smoke.py`, a regresję trybów
A/B/C `tools/gui_smoke.py`. Materiały kontrolne zapisujemy do ignorowanego
`output/`, bez zmiany `_DATA`, `_INFO` i logo. Duże dane nie są wymagane
do testów podstawowych. Nie przebudowano EXE ani nie badano wszystkich DPI.

Oba skrypty GUI zakończyły się kodem 0; uruchomiono rzeczywiste widżety Tk,
pracę w tle i obejrzano zrzuty niesymetrycznego przekroju oraz ekstrapolacji.
Test błędnego kroku celowo generuje wpis ERROR z komunikatem walidacyjnym.
Kontrola bez plików lokalnych (zmienne `OBMIAROWNIA_PROFILE_DATA_DIR` oraz
`OBMIAROWNIA_DK29_DATA_DIR` wskazujące nieistniejące katalogi):
**216 zaliczonych, 19 jawnie pominiętych** w zestawie testów profili,
porównania, procesu, GUI, DK29 i nowej konwencji. Nowe testy analityczne
nie wymagają `_DATA` ani `_INFO`.

Kategorie przykładów i tabeli zaktualizowano po korekcie 2026-12-07,
bez zmiany liczb bezwzględnych ani konwencji domiarów; szczegóły w
[KLASYFIKACJA_ROBOT_ZIEMNYCH.md](KLASYFIKACJA_ROBOT_ZIEMNYCH.md).

## Przekroje graniczne i zastępcze

Wcześniejsze zestawienia niezmienności dotyczą przebiegów surowych (`sampling_policy=None`). Nowa reguła profili zastępczych może zmienić miejsce pobrania, zachowując konwencję domiarów i nominalny kilometraż tabeli. Szczegóły: [PROFILE_ZASTEPCZE.md](PROFILE_ZASTEPCZE.md).
