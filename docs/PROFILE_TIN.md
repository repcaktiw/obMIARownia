# Pojedynczy przekrój i pojedynczy TIN: profil domiar/wysokość

`obmiarownia.terrain_profile.intersect_tin` przecina przekrój ze źródłowymi
trójkątami przekazanego `Mesh`. Nie importuje silnika hałd ani GUI, nie
wykonuje nowej triangulacji, nie wypełnia przerw i nie ekstrapoluje profilu.
Nie porównuje dwóch modeli, nie oblicza pól/objętości i nie czyta niwelety.

## Użycie i układ współrzędnych

```python
from obmiarownia.alignment import load_alignment
from obmiarownia.stationing import locate_section
from obmiarownia.landxml import load
from obmiarownia.terrain_profile import intersect_tin, SectionLine

axis = load_alignment('tests/data/cross_sections/alignments/droga_Synt1.xml')
frame = locate_section(axis, 250)
mesh = load('tests/data/cross_sections/tin_profiles/synt1_102.xml', index=0)
profile = intersect_tin(mesh, frame, t_range=(-20, 20))
for fragment in profile.fragments:
    print([(p.t, p.h) for p in fragment.points])
for gap in profile.gaps:
    print('Brak danych:', gap.t_start, gap.t_end)

# Także bez osi: dodatni t biegnie w podanym jednostkowym kierunku.
line = SectionLine(center_en=(5505658.667887605, 5771048.554251533),
                   normal_en=(0.4796156687005935, -0.8774786665992983))
whole = intersect_tin(mesh, line)
```

Współrzędne są w kolejności E,N. Punkt przekroju to C+t*n. Dla
`SectionFrame` n jest skierowane w prawo względem rosnącego pikietażu.
Przy `SectionLine` kierunek dodatniego t jawnie określa wywołujący.
Przykład zakresu -20..20 pochodzi z konkretnego wzorca synt1; **nie jest
domyślną szerokością przekroju**. Wymagane są jawne metry w `Mesh.unit`
(`meter`, `metre`, `m`). Nie ma zgadywania ani konwersji jednostek.
Oś i model muszą być w tym samym układzie planarnym; API nie transformuje
ani nie uzgadnia CRS.

`t_range=(a,b)` wymaga skończonych liczb i a<b, ogranicza wynik bez
ekstrapolacji. Zakres poza modelem pozostaje bez danych. Przy braku zakresu
skończony przedział roboczy wynika z minimum i maksimum rzutów **używanych**
wierzchołków TIN na kierunek przekroju. Nieużywane punkty go nie rozszerzają.
To zakres potrzebny do przeszukania TIN, a nie przyszły zakres pomiaru,
domykania pól ani arbitralna szerokość. W kolejnych etapach można przekazać
zakres wynikający z pomiaru bez zmiany tego API.

## Reprezentacja wyniku

Wyniki są niemutowalnymi dataclass z krotkami. `TerrainProfile` zawiera:

| Pole | Znaczenie |
|---|---|
| `line` | Środek i kierunek rzeczywiście użyte w obliczeniu |
| `frame` | Oryginalny SectionFrame z jego pikietą, powodami i diagnostyką; None dla SectionLine |
| `source` | TinProvenance: nazwa/plik, liczby punktów i ścian, jednostka, CRS/ręczny CRS, źródłowa kolejność osi, modified i notes |
| `requested_range`, `evaluated_range` | Zakres użytkownika lub None oraz skończony przedział roboczy |
| `fragments` | Uporządkowane fragmenty pokrycia, każdy z uporządkowanymi spans |
| `isolated_points` | Osobne kontakty punktowe bez dodatniej długości pokrycia |
| `gaps` | Otwarte przedziały bez danych z klasyfikacją topologiczną, jeśli można ją potwierdzić |
| `status` | profile, point_contact albo no_intersection |
| `notices`, `candidate_faces` | Diagnostyka i liczba trójkątów rozpatrzonych przez filtr |

`ProfileSpan` zawiera start/end (`ProfilePoint`: t, h, face_indices,
height_face_index), indeksy aktywnych ścian oraz `origin='tin'`.
Indeksy są od zera i odnoszą się do przekazanego `Mesh.faces`, **nie do
identyfikatorów/ordinali F w XML**: czytnik pomija np. ściany i=1.
Punkty przechowują wszystkie ściany incydentne i konkretną ścianę będącą
źródłem danej wysokości. Przy wspólnej krawędzi powstaje jeden span
z obiema ścianami, nie dwa nałożone odcinki.

`ProfileFragment.t_start/t_end` wyznaczają pokrycie fragmentu. `.points`
jest skróconym widokiem uporządkowanych węzłów bez duplikatów t.
Zachowuje także przejścia między trójkątami, które mogą być współliniowe,
a nie tylko widoczne załamania nachylenia. Przy zaakceptowanej numerycznej
różnicy H na styku wybiera reprezentanta z najmniejszym height_face_index.
**Do dalszych dokładnych obliczeń należy używać spans:** ich końce zachowują
wysokości interpolowane z własnej ściany. Nie zastępuje się ich wysokością
sąsiada ani nie uśrednia. Różnica do 1e-7 m nie staje się sztuczną rampą
w płaszczyźnie sąsiedniego trójkąta; jest jawna w `height_agreement`.

Wszystkie obecne odcinki mają pochodzenie tin, ale nie oznacza to, że Mesh
jest niezmienionym pomiarem. Jeśli wywołujący przekaże wcześniej zmodyfikowany
Mesh, zachowane są `source.modified` i `source.notes`. Ten etap sam niczego
nie dodaje. [Porównanie profili](POROWNANIE_PROFILI.md) zachowuje te dane
i oznacza odcinki łączące zamknięte dziury przez `origin='gap_bridge'`,
aby GUI i DXF mogły je odróżniać.

## Przecięcie i przypadki graniczne

Wierzchołki rzutowane są do lokalnego układu (t, odległość od linii).
Filtr wektorowy odrzuca trójkąty z jednej strony przekroju i poza zakresem domiarów.
Dla pozostałych obliczane są przecięcia **źródłowych krawędzi**, z liniową
interpolacją H. Przecięcia wspólnych krawędzi są współdzielone; kierunek
obiegu trójkąta i powtórzone rekordy tych samych współrzędnych nie tworzą
dodatkowych odcinków. Przy numerycznym dopasowaniu wierzchołka do linii H
jest oceniane na oryginalnej płaszczyźnie trójkąta, nie na przesuniętej krawędzi.
Sortowanie zdarzeń zachowuje wszystkie przedziały źródłowej triangulacji.

- Przejście przez wierzchołek należący do odcinka nie dodaje osobnego punktu.
- Wspólna krawędź daje jeden odcinek z pełnym pochodzeniem.
- Styczność bez dodatniej długości daje `isolated_points`, a nie odcinek 0 m.
  Samotny kontakt oznacza status point_contact. Może też współistnieć z
  fragmentem w innej części modelu. Jest granicą sąsiadujących gaps.
- Brak przecięcia daje pustą geometrię i status no_intersection z komunikatem,
  **nie profil H=0** i nie wynik pola/objętości 0.
- Przerwy pozostają widoczne, także bardzo małe. Nie scala się zdarzeń t
  tylko dlatego, że są blisko. Test zachowuje przerwę 1e-10 m.

Gaps obejmują braki przed/za pokryciem w wybranym zakresie i pomiędzy nim.
Rozszerzenie etapu porównania dodaje `ProfileGap.kind`, `component_indices`
i `hole_index`. Długość przerwy nie jest kryterium. Zamknięty pierścień
wewnętrzny w unii XY źródłowych trójkątów, obejmujący cały odcinek przerwy
z dwoma końcami opartymi na źródłowych odcinkach tej samej składowej, daje
`internal_hole`. Końce w różnych składowych dają `disconnected`.
Numery składowych są indeksami wielokątów unii uporządkowanych po bounds;
`hole_index` jest indeksem listy pierścieni tych składowych. Nie są to ID XML.
Braki poza pokryciem mają `outside_coverage`. Wklęsły otwarty obrys,
niepewność numeryczna, punkt styczności zamiast drugiej podpory lub
niepowodzenie topologii pozostają `unclassified`. Błąd GEOS generuje
`gap_topology_unavailable`; nie wypełnia przerw.

Klasyfikacja nie zmienia `fragments`, punktów, wysokości ani granic gaps.
Nie jest globalnym potwierdzeniem poprawności TIN. Domyślne `unclassified`
zachowuje możliwość odczytu wcześniejszych ręcznie zbudowanych rekordów.
Proste braki skrajne nie wymagają unii całej siatki; dla przerw między
fragmentami korzystamy z leniwie obliczanego `Mesh.footprint`, współdzielonego
przez następne przekroje tego samego Mesh. Pierwsze takie wywołanie może
być wyraźnie wolniejsze od wcześniejszego profilu bez topologii.

## Tolerancje i błędy

Nie zmieniono tolerancji osi, pikietowania, czytnika LandXML ani hałd.
Nowy moduł ma własne progi numeryczne:

| Wielkość | Reguła |
|---|---|
| Klasyfikacja wierzchołka na linii | max(1e-9 m, 32*eps64*max(1, suma wartości bezwzględnych składników iloczynu skalarnego)) |
| Zgodność wysokości węzła | 1e-7 m, bez tolerancji względnej |
| Zgodność normy wejściowego wektora z 1 | 1e-12, bezwymiarowo |
| Scalanie przerw w t | Brak: każda dodatnia reprezentowalna przerwa pozostaje |

1 nm pokrywa skalę float64 dla współrzędnych E/N około 5–6 mln m.
Dodatkowy człon uwzględnia błąd obliczeń rzutowania dla dużych odległości
lokalnych. To progi numeryczne, nie dokładność pomiarowa. `near_line_vertices`
ujawnia takie dopasowanie i jego największą odległość. Nie zmienia się
tablic Mesh ani źródłowego XML. Jeśli cały trójkąt jest w tej skali
nierozróżnialny od krawędzi, zgłaszany jest błąd zamiast fikcyjnego profilu.

Wektor spoza tolerancji normy jest odrzucany. Drobna reszta jednostkowego
wektora jest usuwana przy obliczeniu, z `unit_vector_normalized`; oryginalny
frame pozostaje dostępny. H i t nie są zaokrąglane do prezentacji.

`ProfileGeometryError` (podklasa GeometryError) obejmuje błędne wejście,
nieobsługiwane jednostki, nierozróżnialną geometrię i niejednoznaczny TIN.
Różnice H większe niż 1e-7 m są błędem. Gdy para aktywnych trójkątów ma
dodatnie pole nakładania XY, jest odrzucana także przy równych wysokościach:
nie usuwamy po cichu wadliwych/powielonych ścian. Nie jest to globalna
walidacja modelu — wady poza rozpatrywanym przekrojem mogą pozostać niewykryte.
Ograniczenia float64 dotyczą także bardzo odległego środka przekroju,
skrajnych wartości współrzędnych i wysokości oraz skrajnie cienkich trójkątów.

## Dane rzeczywiste i wydajność

Sprawdzono pomiary A/B i odniesienie real2, pomiar/odniesienie real3 oraz
D-98-0 z real1. Granice porównano z niezależnym przecięciem unii źródłowych
trójkątów przez GEOS; H w środkach odcinków — z 50-cyfrowym rachunkiem
barycentrycznym. To kontrola numeryczna tych danych, nie dowód poprawności
pól/objętości ani całego modelu poza linią.

Pomiar real2 A ma dwie rozłączne części. Linia diagnostyczna poprowadzona
przez punkty wnętrz obu części (nie przekrój prostopadły do osi) dała:

| Fragment | Zakres domiarów [m] | Liczba spans |
|---|---|---:|
| 1 | około -107.337724638 do 90.255728147 | 22 |
| 2 | około 150.317166405 do 309.249140659 | 17 |

Przerwa około 60.061438259 m pozostała bez geometrii. Pomiar B na swojej
linii diagnostycznej dał jeden fragment około -5.786124628..5.786124628 m.
Parametry linii i hashe modeli są w sources.json; te powyższe obserwacje
nie są niezależnymi wzorcami wysokości wygenerowanymi z CAD.

Na osi DP1163F przy badaniu pomiaru A profil jest nieobecny m.in. dla
0, 200 i 450 m; na JD3a dla B — 0, 10 i 112.0830532 m. Pozostałe badane
pikiety mają pokrycie zgodne z niezależnym przecięciem obrysu.
`D-odhumusowanie.xml` nadal jest odrzucany przez istniejący czytnik/Mesh
z powodu zdegenerowanego trójkąta XY. Nie pomijano 19 wadliwych ścian i nie
deklarowano, że ich odrzucenie naprawiłoby pozostałe problemy modelu.

Koszt jednego wywołania to O(P+F) filtrowania punktów i ścian oraz sortowanie
zdarzeń kandydatów. Klasyfikacja przerw może leniwie zbudować unię całego TIN;
sprawdzenia nakładania dotyczą tylko współaktywnych ścian. Tablice robocze
profilu mają liniową wielkość. Poniżej historyczny pomiar sprzed dodania
klasyfikacji topologii, bez kosztu pierwszej unii i odczytu XML:

| Model | Ściany | Liczba prób | Mediana / maksimum |
|---|---:|---:|---:|
| real2 A | 320 | 19 | około 0.60 / 0.95 ms |
| real2 B | 68 | 12 | około 0.53 / 0.70 ms |
| real2 odniesienie | 13078 | 19 | około 3.73 / 6.46 ms |

To pomiary orientacyjne na jednym komputerze, nie gwarancja wydajności.
Dla bardzo dużych TIN i wielu pikiet pełne skanowanie może dominować;
ewentualny indeks/etap przygotowania danych należy rozważyć po pomiarach.
Nie przebudowano teraz architektury silnika ani GUI.

## Testy

Małe dane i pochodzenie wzorców:
[`tests/data/cross_sections/tin_profiles`](../tests/data/cross_sections/tin_profiles/README.md).
Podstawowe testy działają bez _DATA; lokalne sprawdzają hashe i jawnie
pomijają brakujące źródła. Nie wyznaczają oczekiwań kodem profilu.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra tests/test_terrain_profile.py
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
```

Python 3.13.7, istniejące środowisko bez instalowania pakietów:
przed zmianami 362 passed, 1 skipped; po zmianach **440 passed, 1 skipped**.
Nowe testy: **78 passed**, w tym 36 porównań z profilem wysokościowym etapu 2.
Po wskazaniu pustego katalogu przez testową zmienną
`OBMIAROWNIA_PROFILE_DATA_DIR`: **69 passed, 9 skipped**.
Pominięcie pełnej regresji dotyczy pustego validation.json hałd.
Nie budowano EXE, nie uruchamiano nowego interaktywnego GUI, nie tworzono commita.
Projekt `_INFO/GUI/Projekt_GUI_Roboty_Ziemne.md` i obie makiety PNG przejrzano
jako kontekst przyszłej wizualizacji danych źródłowych i luk.

Aktualną konwencję domiarów i migrację historycznych wzorców opisuje
[DOMIARY.md](DOMIARY.md). Nazwy pól API `.t` i `t_range` są zachowane.

## Przekroje graniczne i zastępcze

Surowy profil nadal opisuje wyłącznie zadaną linię. Nowy podtyp `DegenerateProfileError` odróżnia dotychczasową numeryczną nierozróżnialność przecięcia od innych błędów TIN; nie zmienia warunku ani tolerancji. Poszukiwanie innej linii należy do procesu. Szczegóły: [PROFILE_ZASTEPCZE.md](PROFILE_ZASTEPCZE.md).
