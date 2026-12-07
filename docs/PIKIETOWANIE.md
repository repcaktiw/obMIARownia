# Pikietowanie i położenie przekrojów na prostych, łukach i klotoidach

`obmiarownia.stationing` korzysta z `Alignment` zwróconego przez
[`load_alignment`](OSIE_LANDXML.md). Jest niezależny od GUI, powierzchni TIN
i silnika hałd. Wyznacza listę pikiet i układy przekrojów w planie, bez
przecięć z terenem, rzędnych, pól, objętości i raportów. Nie wymaga nowych
zależności. Obowiązują jednostki i ograniczenia importera: metry, geometria
`Line`, kołowe `Curve` i obsługiwane `Spiral spiType="clothoid"`, brak równań
pikietażu. Nie należy ręcznie konstruować niesprawdzonego
`Alignment` zamiast korzystać z importera.

Gotowy `SectionFrame` można przekazać do osobnego
[API profilu pojedynczego TIN](PROFILE_TIN.md), bez zmiany pikietowania.

## API i dwa tryby

```python
from obmiarownia.alignment import load_alignment
from obmiarownia.stationing import (
    StationMode, StationingError,
    generate_stations, locate_section, generate_sections,
)

axis = load_alignment('tests/data/cross_sections/alignments/droga_Synt1.xml')

# A. Pełny pikietaż: wielokrotności kroku od pikiety 0.
marks = generate_stations(axis, 13, 88, 25, mode=StationMode.FULL_CHAINAGE)
assert [mark.value for mark in marks] == [13, 25, 50, 75, 88]

# B. Od początku zakresu.
marks = generate_stations(axis, 13, 88, 25, mode=StationMode.FROM_START)
assert [mark.value for mark in marks] == [13, 38, 63, 88]

# Alternatywnie mode='full_chainage' albo mode='from_start'.
layout = generate_sections(axis, 13, 88, 25, mode='from_start', include_vertices=True)
for section in layout.sections:
    print(section.station, section.center_en, section.normal_en)
    print(section.reasons, section.notices)

# Pojedyncza dowolna pikieta w zakresie osi, bez generowania siatki.
frame = locate_section(axis, 50)
# Punkt przekroju o dodatnim domiarze 10 m w prawo:
point_en = tuple(c + 10*n for c, n in zip(frame.center_en, frame.normal_en))
```

- `generate_stations(...) -> tuple[Station, ...]`: rosnąca lista pikiet.
  `Station.value` jest liczbą w metrach, a `reasons` krotką `StationReason`.
  Domyślny tryb to `FULL_CHAINAGE`, punkty charakterystyczne domyślnie wyłączone.
- `locate_section(axis, station) -> SectionFrame`: położenie i orientacja
  jednej pikiety; powód `requested`. Nie wymaga, aby pikieta należała do siatki.
- `generate_sections(...) -> SectionLayout`: generowanie pikiet i ich układów;
  te same argumenty co `generate_stations`. `sections` zawiera krotkę wyników,
  `merge_tolerance_m` faktyczną tolerancję scalania, a `notices` unikalne
  komunikaty importera i dopasowań. Błąd dowolnego układu przerywa operację;
  API nie zwraca pozornie kompletnego częściowego wyniku.

Wszystkie struktury wynikowe są niemutowalne. `SectionFrame` zawiera:

| Pole | Znaczenie |
|---|---|
| `station` | Pikieta wynikowa, bez zaokrąglania do prezentacji |
| `geometry_station` | Pikieta źródłowa po numerycznym dopasowaniu do styku/końca; zwykle równa `station` |
| `center_en` | Punkt osi jako (E,N), m |
| `tangent_en`, `normal_en` | Jednostkowe wektory w kolejności E,N |
| `segment_indices` | Indeks segmentu lub obu segmentów na styku; od 0 |
| `reasons` | Wszystkie przyczyny dodania, z oryginalnymi pikietami i indeksami segmentów |
| `notices` | Pełna diagnostyka importera oraz dopasowania tej pikiety |

## Zakres, siatka i punkty charakterystyczne

Wymagane są skończone liczby, `start < end`, `step > 0`, a cały zakres musi
mieścić się w domkniętym zakresie osi. Początek i koniec są zawsze obecne,
także gdy nie należą do siatki. Równe końce to błąd zakresu, nie pojedynczy
przekrój (do tego służy `locate_section`). Pikiety poza osią są odrzucane
ściśle, nawet przy przekroczeniu mniejszym od tolerancji dopasowania.

Pełny pikietaż korzysta z `k*step` dla całkowitych k, także ujemnych.
Drugi tryb korzysta z `start+k*step`. Przykład zakresu -88 do -13 i kroku 25:
odpowiednio -88,-75,-50,-25,-13 oraz -88,-63,-38,-13.
Siatka powstaje przez mnożenie w `Decimal` z tekstowych reprezentacji
wejściowych float, bez wielokrotnego dodawania float i bez zaokrąglania
do liczby cyfr GUI. Wyniki pozostają float64; nierozróżnialne kolejne
regularne pikiety zgłaszają błąd. Jawny limit 100 000 kandydatów (przed
scaleniem, także końce/duplikaty) chroni pamięć; wynik nie jest ucinany.

`include_vertices=True` dodaje początek i koniec osi oraz początki i końce
każdego segmentu w **dokładnie wskazanym** przedziale. Obejmuje to wierzchołki
prostych oraz granice łuków i klotoid. PI łuku nie jest automatycznie punktem na osi
ani przekrojem; patrz [ograniczenia wierzchołków](LUKI_KOLOWE.md).
Punkty poza zakresem nie są wciągane przez
tolerancję. Przyczyny `kind` to:

| Przyczyna | Źródło |
|---|---|
| `range_start`, `range_end` | Granice użytkownika |
| `regular` | Siatka wybranego trybu |
| `alignment_start`, `alignment_end` | Granice osi, gdy włączono punkty charakterystyczne |
| `segment_start`, `segment_end` | Granice prostych, łuków i klotoid, z `segment_index` |
| `curve_start`, `curve_end` | Dodatkowe przyczyny oznaczające granice łuku, z `segment_index` |
| `spiral_start`, `spiral_end` | Dodatkowe przyczyny oznaczające granice klotoidy, z `segment_index` |

Nie dodaje się punktów profilu, nawet jeśli ma nazwę „niweleta” i zawiera PVI.
Importer przechowuje tylko metadane; nie interpretuje geometrii PVI/ParaCurve.
Wybór profilu i jego walidacja, wierzchołki niwelety oraz początki/końce łuków
pionowych pozostają na później. Początki i końce poziomych łuków kołowych
już działają, podobnie jak granice obsługiwanych klotoid. Pozostałe typy
Spiral są jawnie odrzucane, bez przybliżania prostymi.

## Konwencja E,N i dwusieczna

Dla prostej `u = (End-Start)/|End-Start|` w płaszczyźnie E,N, zgodnie
ze wzrostem pikietażu. Dodatni domiar jest skierowany w prawo (ujemny w lewo):
`n = (u_N, -u_E)`, `P(t) = center_en + t*n`. Brak wysokości przekroju.
Wewnątrz prostej punkt osi to `Start + (s-staStart)*u` (odległość w metrach).
Nie skaluje się odległości przez stosunek długości geometrycznej do deklarowanej.
Na dokładnym końcu prostej zwracany jest jej zapisany punkt End. Zaakceptowana
przez importer rozbieżność długości może więc dać zmianę położenia do 0.1 mm
przy końcu; pozostaje widoczna w diagnostyce, bez poprawiania źródła.

Na styku: `u = normalize(u_in + u_out)`, następnie `n = (u_N, -u_E)`.
To dwusieczna stycznych zorientowana zgodnie ze wzrostem pikietażu.
Proste współkierunkowe mają zwykły kierunek; przeciwne i numerycznie
przeciwne (`|u_in+u_out| <= 1e-12`) powodują `StationingError`.
Próg jest bezwymiarowy i chroni normalizację prawie zerowego wektora;
nie jest tolerancją kątową pomiaru ani próbą wyboru jednej z dwóch stron nawrotu.

**Zasada rozbieżnego styku:** środkiem jest zapisany End segmentu dochodzącego.
Nie bierze się średniej XY, nie przesuwa początku następnej prostej i nie
zmienia żadnych segmentów. Kierunek nadal uwzględnia obie źródłowe styczne.
Niezerowa różnica XY powoduje dodatkowy `joint_endpoint_choice`; komunikaty
importera pozostają w wyniku. Na granicach całej osi obowiązuje pierwszy Start
lub ostatni End i kierunek pojedynczego segmentu. Dla łuku używane są
styczne odpowiednio na końcu i początku segmentu, nie cięciwa ani jedna
stała styczna. Dla ciągłych stycznych suma daje ten sam kierunek, a dla
załamania dwusieczną. Położenie i kierunki wewnątrz łuku opisuje
[LUKI_KOLOWE.md](LUKI_KOLOWE.md).
Na klotoidzie używane są te same metody segmentów i ta sama reguła styków;
szczegóły metody, ograniczeń i analizy pikietażu: [KLOTOIDY.md](KLOTOIDY.md).

Dla synt2 w pikiecie 100.318563 m:

- środek E=5504788.577453018 m, N=5771032.744652024 m (koniec pierwszej prostej);
- dodatnia normalna około (0.0367118046000958, -0.9993258944923845);
- źródłowy początek drugiej prostej pozostaje oddalony o około 8.064e-8 m.

Środek i dwusieczna odpowiadają wzorcowi etapu 2; normalna ma przeciwny znak,
ponieważ historyczny wzorzec przyjmował dodatni domiar w lewo. Przekroje wewnątrz
drugiej prostej nadal korzystają z jej własnego Start. Drobna nieciągłość
geometrii jest zachowana, a nie naprawiana.

## Tolerancje i jednoznaczność

Tolerancje są bezwzględne, bez względnego składnika zależnego od dużych E/N.
Nie stanowią dokładności geodezyjnej i nie służą do poprawy pliku.

1. **Scalanie pikiet:** `min(1e-6 m, step/4, (end-start)/4)`.
   Limit 1 µm jest niezależny od tolerancji importera osi (obecnie 0.1 mm)
   i pokrywa rozbieżności zapisu synt2.
   Dodatkowe ograniczenia zachowują intencjonalnie mały krok i dwa różne końce
   bardzo krótkiego zakresu. Wartość użyta w danym wywołaniu jest w `SectionLayout`.
   Kandydaci są sortowani; grupa ma rozpiętość najwyżej równą tolerancji.
   Nie stosuje się przechodniego scalania łańcucha bliskich punktów.
2. **Reprezentant scalonej grupy:** pierwszeństwo granic użytkownika,
   potem końców segmentów/granic osi, potem początków segmentów, potem siatki.
   Przy remisie wybierana jest mniejsza pikieta. `StationReason.source_station`
   zachowuje wszystkie oryginalne wartości. Zmiana którejkolwiek wartości
   względem reprezentanta jest jawna przez `stations_merged` w układzie przekroju.
3. **Dopasowanie położenia do styku:** bezwzględnie 1e-6 m, osobna stała
   `JOINT_TOLERANCE_M`, niezależna od tolerancji ciągłości pikietażu importera.
   Sprawdza się odległość od obu zapisanych
   pikiet styku. Wynik zachowuje `station`, ale `geometry_station` wskazuje
   koniec prostej dochodzącej; różnicę zgłasza `station_matched_to_joint`.
   Nie ma ekstrapolacji poza oś. Przy dopasowaniu do jej rozbieżnej granicy
   używany jest `station_matched_to_endpoint`. Dokładne granice całej osi
   mają pierwszeństwo przed dopasowaniem do styku.
   Importer może zaakceptować rozbieżność pikietażu do 0.1 mm. Punkt wewnątrz
   takiej przerwy, poza 1 µm od obu zapisanych granic, nadal nie ma położenia
   i powoduje `StationingError`; zakres dopasowania nie wypełnia przerwy.
   W środku zaakceptowanego nakładania zakresów, poza dopasowaniem do styku,
   wynik również jest blokowany: pikieta należy do dwóch segmentów.
   Dokładnie na dowolnej z obu zapisanych pikiet styku pozostaje dotychczasowa
   reguła końca prostej dochodzącej i jawny `station_matched_to_joint`.
4. Jeśli w tolerancji dopasowania znajduje się więcej niż jeden styk,
   zgłaszany jest czytelny błąd. Nie wybiera się arbitralnie segmentu przy
   kilku bardzo bliskich wierzchołkach. Przy kroku mniejszym niż tolerancja
   różne pikiety mogą mieć ten sam układ na styku; `geometry_station`
   i diagnostyka ujawniają to dopasowanie. Tolerancja scalania siatki
   i tolerancja lokalizacji mają różne zadania.

## Weryfikacja

```powershell
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_stationing.py
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider
```

Małe proste/załamania są zapisane jawnie w kodzie testów i tymczasowo
serializowane do XML. Dodatkowo wykorzystywane są dwie wersjonowane osie
w `tests/data/cross_sections/alignments`. Porównania z niezależnym
`reference-values.json` sprawdzają najpierw SHA-256 JSON oraz właściwego źródła.
Nie używają przyszłego kodu przecięć TIN. Kontrola E/N stosuje bezwzględne
1e-8 m, kierunków 1e-11, bez tolerancji względnej. Osobne przypadki
analityczne sprawdzają siatki, przyczyny, małe kroki, rozbieżne styki,
nawroty, błędy wejścia i granice precyzji. Dwa testy dodatkowo odczytują
lokalne `_DATA/synt1` i `_DATA/synt2`: brak pliku oznacza skip, inny hash błąd.

Historyczna weryfikacja etapu prostych na Pythonie 3.13.7 x64 (istniejące środowisko,
bez instalowania zależności): przed zmianami pełny zestaw **164 passed,
1 skipped**; po zmianach **215 passed, 1 skipped**, w tym 51 nowych testów.
Polecenie końcowe: `python -B -m pytest -q -p no:cacheprovider -ra`
(interpreter `.venv-obmiarownia/Scripts/python.exe`, zmienna
`PYTHONDONTWRITEBYTECODE=1`). Oba nowe testy lokalne wykonały się, ponieważ
pliki były dostępne. Pominięcie dotyczy pustego `tests/data/validation.json`
hałd (`test_validation_files.py`, empty parameter set), nie geometrii osi.
Kontrola SHA-256 22 chronionych plików potwierdziła zachowanie logo,
wcześniejszego importera i jego testów, wzorców oraz źródłowych XML `_DATA`.

Projekt `_INFO/GUI/Projekt_GUI_Roboty_Ziemne.md` i obie makiety PNG są
kontekstem przyszłego podglądu planu i wyboru punktów charakterystycznych.
GUI i jego zasoby nie zostały zmienione. Nie sprawdzano nowego EXE ani
interaktywnego podglądu: nowe API nie jest jeszcze podłączone do aplikacji.
