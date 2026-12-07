# Audyt importu geometrii osi LandXML i poprawka klotoid

Data: 2026-12-07. Punkt wyjścia: commit `bb1567c`.

Audyt kontraktu i plików wykonano przed zmianą algorytmu. Implementacja w tym
zadaniu dotyczy wyłącznie numerycznej ewaluacji już obsługiwanych klotoid.
Nie dodano nowych typów geometrycznych, rekonstrukcji osi, konwersji jednostek
ani napraw źródeł. Wszystkie ścieżki lokalne poniżej są względne do dokumentu.

## 1. Zakres kontroli

Przejrzano [importer](../obmiarownia/alignment.py), [pikietowanie](../obmiarownia/stationing.py),
użycie w procesie i GUI, eksporter DXF oraz testy osi, tolerancji, łuków,
klotoid i zgodności eksportów DK29. Odczytano wszystkie pliki osi z dostępnego
`../_DATA`, w tym cały katalog 41 osi Civil.

W siedmiu plikach rzeczywistych jest 48 wpisów osi, z uwzględnieniem kopii DK29.
Dwa pliki syntetyczne dodają dwa wpisy. Liczby nie oznaczają 50 różnych tras.

| Źródło | Wpisy | Przed poprawką | Po poprawce |
|---|---:|---|---|
| [Civil](../_DATA/osie/03_DK29_civil.xml) | 41 | 40 OK; JD13 blokowany numerycznie | 41 OK |
| [Geo Professional](../_DATA/osie/03_DK29_icon.xml) | 1 | OK | OK |
| [InRoads](../_DATA/osie/03_DK29_inroads.xml) | 1 | OK | OK |
| [real1 DK29](../_DATA/real1/DK29.xml) | 1 | OK | OK |
| [real2 DP1163F](../_DATA/real2/DP1163F.xml) | 1 | OK | OK |
| [real2 JD3a](../_DATA/real2/JD3a.xml) | 1 | OK | OK |
| [real3 JD1/JD2](../_DATA/real3/JD1_JD2.xml) | 2 | Obie osie blokowane numerycznie | 2 OK |
| synt1 / synt2 | 2 | OK | OK |

Odczyt całej osi nie potwierdza jeszcze zgodności każdego dodatkowego atrybutu,
pełnej walidacji XSD, pokrycia TIN ani dostępności niwelety. Raport rozdziela te
kwestie. Nie wykonywano niezależnej kontroli w programie CAD ani pomiarów terenowych.

## 2. Rozpoznawane elementy i warianty

### Dokument i katalog

- Ścieżka rozpoznawania: `LandXML/Alignments/Alignment`.
- Namespace: 1.0, 1.1, 1.2 lub brak; prefiksy XML nie mają znaczenia.
- Katalog zachowuje kolejność pliku; wybór osi odbywa się po indeksie.
  Powtarzające się nazwy są dozwolone, nie tworzą reguły automatycznego wyboru.
- `staStart` osi musi być jawne i skończone. `length` osi może nie występować.
- Pełny odczyt wymaga dokładnie jednego niepustego `CoordGeom`.
- Wymagane są jawne metry Metric dla XY; H także w metrach, jeśli określono.
  Nie ma automatycznej konwersji stóp, milimetrów ani domyślania jednostek.
- Parser odrzuca DTD/encje zewnętrzne i nie jest walidatorem całego XSD.

### Geometria

| Element | Obsługiwany wariant | Podstawa położenia i kierunku |
|---|---|---|
| `Line` | Start i End jako N E lub N E H; dodatnia długość jawna albo z XY | Znormalizowany wektor Start→End; punkt w odległości d od Start |
| `Curve` | Kołowy `crvType=arc` lub brak crvType; cw/ccw; Start/Center/End; jawny dodatni radius; length jawne albo wyliczane | Źródłowy środek/promień, kierunek promienia początkowego i rotacja; bez cięciwy |
| `Spiral` | Wyłącznie `spiType=clothoid`; cw/ccw; INF→R lub R→INF; jawne length; Start/PI/End | Styczna Start→PI, liniowa krzywizna wynikająca z promieni i długości |

Łuki większe od półokręgu są obsługiwane. Pełny okrąg z identycznym Start/End
jest odrzucany. Ronda w aktualnym Civil są niemal pełnymi łukami z różnymi
końcami: np. Rondo_01 ma szczelinę około 6.91 mm. Nie zamknięto jej automatycznie.
Ich nazwa nie jest dowodem geometrii pełnego okręgu.

Każdy rodzaj jest odrębną niemutowalną strukturą: `LineSegment`, `ArcSegment`,
`ClothoidSegment`. Nieznany typ w `CoordGeom` blokuje całą oś, zamiast zwracać
część geometrii jako kompletną trasę.

## 3. Dane zachowane, wyliczane i pomijane

| Dane źródłowe | Zachowanie obecnego kodu |
|---|---|
| Kolejność osi i elementów | Zachowana; bez sortowania po staStart i bez odwracania odcinków |
| Namespace, wersja, ścieżka i indeks osi | Zachowane w `AlignmentInfo` |
| Atrybuty Alignment i Metric/Imperial | Zachowane jako pary nazwa/wartość; wybrane liczby dodatkowo parsowane |
| Start/End, Center, PI | Współrzędne float64 E/N; opcjonalne H jako `source_height` |
| Atrybuty Line/Curve/Spiral | Zachowane w `attributes`, także oryginalny zapis INF, dir i staStart |
| Dzieci Curve i Spiral | Zachowane rekurencyjnie w `elements`, z tekstem i atrybutami punktów/Feature; obce namespace nie są usuwane |
| Dzieci Line | Brak analogicznego `elements`; nazwy/kody punktów i Feature nie są zachowane jako surowe poddrzewo |
| Długość i pikietaż źródłowe | Zachowane; brakujące pola wyliczane wyłącznie według opisanych reguł |
| Kierunek Line | Wyliczany z XY; `dir` pozostaje surowym atrybutem |
| Kierunek Curve | Z promieni i rotacji; dirStart/dirEnd nie sterują geometrią |
| Kierunek Spiral | Z Start→PI i całki krzywizny; dirStart/dirEnd/theta pozostają metadanymi |
| Promień Curve | Używana jawna wartość; odległości Start/End od Center podlegają kontroli |
| Promienie Spiral | INF to zero krzywizny; znak krzywizny pochodzi z rot, nie ze zmiany kolejności punktów |
| `Profile/ProfAlign`, `Profile/ProfSurf` | Surowe metadane, elementy PVI/ParaCurve itd.; bez H(s) i wyboru po nazwie |
| StaEquation | Zachowane w katalogu, ale blokują pełny odczyt |
| Atrybuty CoordGeom oraz nadrzędnego Alignments | Nie są osobnym zachowanym rekordem |
| Feature bezpośrednio pod Alignment, CrossSects, Superelevation itd. | Pomijane w modelu osi; nie uczestniczą w obliczeniu planu |
| Project, Application, CoordinateSystem i rejestr CgPoints | Nie są zachowane przez czytnik osi jako komplet archiwalny |

Utrata metadanych Line jest potwierdzona na źródłach: w InRoads DK29 36 punktów
Start/End prostych ma atrybuty, a w JD1/JD2 — 22. Same współrzędne i H pozostają.
Nie jest więc prawdą, że obecny model pozwala bezstratnie odtworzyć cały XML.

W Civil pomijane są m.in. 18 kontenerów CrossSects, 71 Superelevation i 35 Feature
bezpośrednio pod Alignment. To zakres poza obecnym modelem planu, a nie usunięcie
fragmentów Line/Curve/Spiral. Nie dodano ich obsługi w tej poprawce.

## 4. Kierunki, promienie i kilometraż na rzeczywistych danych

### Kierunki

XY w źródłach jest zapisane jako N E, a w API jako E,N. Rotacja cw/ccw jest
stosowana w tym układzie. Normalna przekroju `(u_N,-u_E)` wskazuje prawą stronę
wzdłuż rosnącego kilometrażu. PI klotoidy definiuje styczną, ale nie staje się
punktem osi ani miejscem automatycznego przekroju.

Niezależnie porównano atrybuty kierunków z wektorami geometrii:

| Źródło | Liczba porównanych wartości | Zgodna konwencja w tym pliku | Maksymalna różnica [rad] |
|---|---:|---|---:|
| Civil, wszystkie 41 osi | 389 | Stopnie, od E przeciwnie do wskazówek zegara | 4.51e-10 |
| InRoads DK29 | 76 | Radiany, azymut od N zgodnie ze wskazówkami zegara | 3.13e-7 |
| DP1163F | 23 | Jak InRoads | 2.60e-7 |
| JD3a | 11 | Jak InRoads | 5.68e-8 |
| JD1/JD2 | 49 | Jak InRoads | 1.35e-7 |

Geo Professional w badanym eksporcie osi nie podaje tych atrybutów. Dane
potwierdzają zasadność wyznaczania stycznych z geometrii w obecnym obsługiwanym
wariancie. Nie uzasadniają globalnego zgadywania konwencji po nazwie producenta
lub samym angularUnit. Test celowo sprzecznego dirStart potwierdza, że atrybut
nie nadpisuje Start→PI. Redundantne kierunki nie mają pełnej kontroli zgodności.

### Promienie i długości

Nie dobiera się promienia do punktów metodą dopasowania. Łuk używa radius
z XML i sprawdza jego zgodność z Center/Start/End. Brak length łuku oznacza
R razy skierowany kąt między końcami. W Geo Professional wyliczane są tak
wszystkie 16 długości łuków DK29; nie są to długości cięciw.

Klotoida używa długości łuku L i `k(s)=k0+(k1-k0)*s/L`; jej rodzaj i promienie
nie zmieniają się w poprawce. INF→R i R→INF są liczone zgodnie z kolejnością osi.

### Kolejność i kilometraż

- Jawny staStart elementu pozostaje źródłowy. Brak oznacza kontynuację od końca
  poprzedniego elementu, z `station_derived`. Wszystkie 364 elementy Civil
  mają w badanym pliku brak staStart i korzystają z tej reguły.
- Brak length prostej oznacza długość XY; brak length osi — zakres segmentów.
  Każde wyliczenie ma diagnostykę i oznaczenie pochodzenia.
- Tolerancje zgodności XY/długości/pikietażu wynoszą nadal 0.0001 m.
  Zaakceptowane reszty są raportowane, nie korygowane.
- Dopasowanie przekroju do styku i scalanie kandydatów pikiet pozostaje 0.000001 m.
  Nie jest to ta sama operacja co przyjęcie danych przez importer.
- Na styku używany jest End elementu dochodzącego i dwusieczna stycznych.
  `geometry_station` i diagnostyka pokazują numeryczne dopasowanie, bez zmiany
  źródłowego kilometrażu tabeli. PI leżące poza osią nie jest projektowane na nią.

W rzeczywistych plikach maksymalne różnice styków pikietażu są około 1e-7 m
w InRoads i około 1e-6 m w Geo Professional. Zostały zachowane. Ogólnie importer
może zaakceptować np. szczelinę 50 µm, której środek jest poza dopasowaniem 1 µm:
wtedy lokalizacja jawnie zgłasza lukę lub nakładanie, zamiast rekonstruować oś.
Takie zachowanie jest zabezpieczone istniejącymi testami.

## 5. Potwierdzony problem numeryczny i wdrożona poprawka

Przed zmianą cała klotoida musiała spełniać
`|k0*L|+|(k1-k0)*L/2| <= 1`. Był to limit ewaluatora, nie kryterium poprawności XML.

| Oś / element od 1 | Początek [m] | L [m] | Promienie | Wcześniejsza miara argumentu |
|---|---:|---:|---|---:|
| JD1 / 9 | 279.6454642 | 50 | 60→INF | 1.25 |
| JD2 / 3 | 43.1252654 | 30 | 30→INF | 1.5 |
| JD2 / 15 | 400.8962890 | 30 | 40→INF | 1.125 |
| JD13 Civil / 4 | 40.469739560889 (z kolejności długości) | 30 | 40→INF | 1.125 |

Nowa funkcja całkuje tę samą fazę kwadratową na bezpiecznych podprzedziałach.
Podział nie zmienia listy elementów osi. Szczegóły: [KLOTOIDY.md](KLOTOIDY.md).
Dotychczasowy zakres korzysta z identycznej ścieżki pojedynczego szeregu.
Zachowano surowe Start/PI/End, atrybuty, promienie, cw/ccw i reguły kilometrażu.

Nie zwiększono żadnej tolerancji zgodności. Wynik obliczenia końca nadal musi
pasować do źródłowego End; dotyczy to również stycznej i kontroli constant/totalX/Y.
Limit 4096 podprzedziałów i kontrola skończoności zapobiegają nieograniczonej pracy.

Niezależne wzorce wykorzystują Decimal i bezpośrednie rozwinięcie dwumianowe,
a nie produkcyjną rekurencję. Wcześniejsza kontrola Gaussa–Legendre'a również
potwierdziła wskazane klotoidy. Nie uznano samego porównania funkcji z nią samą
za dowód poprawności.

## 6. Pozostałe braki i ich klasyfikacja

Poniższych wariantów nie dodano. Dopuszczalność części konstrukcji potwierdzono
w publikowanym schemacie LandXML 1.1; nie przeprowadzono pełnej walidacji XSD
każdego źródła. Nie wszystkie warianty występują w dostępnych danych.

| Wariant / problem | Klasyfikacja i dowód | Konsekwencje przyszłej obsługi |
|---|---|---|
| Feature bezpośrednio w CoordGeom | Potwierdzona luka kodu: jest traktowany jak nieobsługiwana geometria, choć to dozwolone rozszerzenie metadanych. Brak takiego przypadku w badanych osiach | Oddzielić geometrię od metadanych i zachować oba zbiory; nie dodawać segmentu ani rekonstrukcji |
| Nazwy/kody punktów Line, Feature osi i metadane kontenera | Potwierdzona utrata części metadanych, występująca w źródłach | Rozszerzyć rekordy zachowujące źródło; bez zmiany położenia i kilometrażu |
| pntRef zamiast tekstu punktu | Potwierdzony brak obsługi; zapis dopuszcza schema. Brak w badanych osiach | Resolver CgPoints z kontrolą zakresu nazw, duplikatów i braków; bez zgadywania współrzędnych |
| Curve bez radius, z poprawnymi Start/Center/End | Importer wymaga radius; schema określa go jako opcjonalny. Brak w badanym zestawie | Jawnie wyznaczyć R z definicji, zachować brak atrybutu i zweryfikować oba końce |
| Dwa skończone promienie klotoidy | Potwierdzony brak obsługi, odrzucany jawnie. Brak w badanym zestawie | Zweryfikować liniową zmianę krzywizny, constant oraz semantykę totalX/Y; nie wystarczy usunąć warunku INF |
| Inne spiType, np. Bloss/cubic | Potwierdzony brak typu; nie występuje w źródłach | Osobne definicje, klasy i niezależne wzorce. Nie traktować jak clothoid |
| Curve crvType=chord | Jawnie nieobsługiwany wariant; występuje w enum schematu, brak w źródłach | Ustalić semantykę parametrów i wzorce; nie zamieniać automatycznie na prostą |
| Pełne okręgi z identycznymi końcami | Jawnie odrzucane, także przez ogólny warunek dodatniej cięciwy | Osobne rozstrzygnięcie pełnego obiegu z długości i rotacji; nie zgadywać obiegu z samych końców |
| IrregularLine, Chain | Inne dopuszczane konstrukcje schematu, jawnie odrzucane; brak w źródłach | Osobny model źródłowy i reguły odległości/stycznej; nie przebudowywać automatycznie w ciąg Line |
| StaEquation | Celowo nieobsługiwane; katalog je zachowuje, pełny odczyt odrzuca | Oddzielić fizyczną odległość od etykiety kilometrażu. Dotyczy długości tabeli, identyfikacji i DXF |
| Jednostki inne niż metry | Celowo nieobsługiwane, nie dowodzą wadliwego XML | Osobny kontrakt konwersji wszystkich długości, promieni, wysokości i opisów |
| Sprzeczne redundantne dir/delta/tangent/PI łuku | Potencjalna luka walidacji: część pól zachowywana bez pełnej interpretacji | Wymaga pewnej konwencji jednostki i kierunku; nie wybierać arbitralnie innej geometrii |
| Skrajne parametry float64 i limit pracy | Jawne ograniczenie numeryczne | Nie deklarować obsługi dowolnych promieni/długości; rozszerzenie wymaga osobnego dowodu stabilności |

Brak PI klotoidy, złe rot, promień zerowy, nieskończone współrzędne i rozbieżności
ponad tolerancję są odrębnymi błędami danych w obecnym obsługiwanym wariancie.
Nie należy utożsamiać ich z poprawnym, ale jeszcze nieobsługiwanym typem.

## 7. Czy importer zastępuje źródłową geometrię przybliżeniem?

Nie zastępuje łuku lub klotoidy cięciwą, polilinią ani automatycznie odtworzoną
trasą. Odczytane elementy zachowują własne definicje. W obrębie klotoidy używana
jest numeryczna ewaluacja całki jej definicji, analogicznie do float64 sin/cos
dla łuku. Podprzedziały całkowania nie są elementami geometrii.

Są natomiast jawne efekty reprezentacji:

1. Konwersja liczb do float64 nie zachowuje dowolnej precyzji tekstu.
2. Zaakceptowana długość deklarowana nie skaluje współrzędnych. Np. prosta
   o minimalnie innej długości XY ma odległość d w kierunku jednostkowym,
   ale na końcu zwraca surowy End.
3. Na dokładnych końcach łuku i klotoidy zwracany jest surowy punkt XML.
   Różnica względem krzywej analitycznej może dać mikroskopijny skok położenia;
   jest ograniczona walidacją i widoczna w diagnostyce, bez przesuwania End.
4. Lokalizacja na styku przyjmuje koniec elementu dochodzącego i dwusieczną.
   To reguła ramki przekroju, a nie wygładzanie lub zmiana trasy.

Te efekty mogą nieznacznie wpływać na przecięcie TIN, szczególnie na jego
krawędziach. Dlatego nie rozszerzono tolerancji ani reguł profili zastępczych.

Osobny [eksporter DXF](../obmiarownia/dxf_export.py) aproksymuje oś do prezentacji
w planie, z udokumentowanym błędem cięciwy. Ta polilinia nie jest podawana
z powrotem do `locate_section` ani silnika przekrojów.

## 8. Testy i granice potwierdzenia

Istniejące testy obejmują namespace, N/E→E/N, początki ujemne i niezerowe,
wyliczanie brakujących length/staStart, duplikaty nazw osi, profile jako metadane,
brak częściowego odczytu, łuki cw/ccw i większe od półokręgu, PI, źródłowe końce,
progi tolerancji, szczeliny/nakładanie i dwusieczne. Dotychczasowe klotoidy
sprawdzano na niezależnych Decimal dla DP1163F i DK29.

Nowe [testy rozszerzone](../tests/test_alignment_clothoids_extended.py) dodają:

- cztery małe wyciągi problematycznych Spiral, zabezpieczone SHA-256;
- osiem syntetycznych wariantów cw/ccw, wejście/wyjście, granica argumentu i większy argument;
- niezależne próbki punktów i stycznych, także tuż przy końcach;
- zachowanie atrybutów, surowych punktów i kierunku normalnej;
- kontrolę lokalnej dziedziny szeregu i jawnego limitu pracy;
- pełny odczyt JD1/JD2, generowanie przekrojów i komplet 41 osi Civil;
- przebieg real3 z TIN, nominalne pikietaże, pierwotne braki i znak bilansu.

Zaktualizowano jeden stary przypadek odrzucenia: zmiana R=1000 na R=1 nie musi
już przekraczać dziedziny całkowania, ale nadal ma być odrzucona z powodu
niezgodnego End. Cel testu zachowano, zmieniła się właściwa przyczyna błędu.

Wyniki przy dostępnych źródłach:

- testy klotoid stare i nowe: 60 passed;
- pełna regresja: 772 passed, 1 skipped (pusty validation.json);
- nowe testy przy celowo niedostępnych źródłach lokalnych: 16 passed, 5 jawnych skipped;
- wszystkie 48 wpisów rzeczywistych i oba syntetyczne odczytane w całości.

Real3 nadal ma nierówne pokrycie pomiarem. Dla kroku 25 m bez punktów
charakterystycznych JD1 ma 19 braków w 21 przekrojach, JD2 — 2 braki w 20.
To nie ubytek geometrii osi ani problem rozwiązany zmianą całki.

Nie wdrożono ani nie potwierdzono niezależnymi danymi CAD pozostałych wariantów
z tabeli luk. Testów dotychczasowego braku obsługi nie przedstawia się jako
dowodu pełnej zgodności ze standardem.

## 9. Zalecana kolejność dalszych prac

1. Zachować źródłowe metadane Line/Alignment/CoordGeom i rozdzielić Feature od
   listy geometrii. Mały zakres, bez nowego typu i bez wpływu na ramki.
2. Obsłużyć pntRef i opcjonalny radius kołowego Curve, z osobnymi wzorcami
   i diagnostyką pochodzenia wartości. Nadal bez rekonstrukcji trasy.
3. Rozstrzygnąć dwa skończone promienie clothoid, pełny okrąg i crvType=chord.
   Każdy wariant osobno, po potwierdzeniu semantyki źródeł i konsekwencji.
4. Zaprojektować StaEquation razem z odległością fizyczną, tabelą i identyfikacją
   przekrojów. Nie zastępować etykiet kilometrażu zwykłym dodawaniem długości.
5. Inne spiType/IrregularLine/Chain wdrażać wyłącznie jako jawne nowe typy,
   na podstawie rzeczywistych potrzeb i niezależnych danych kontrolnych.

## 10. Źródła i ograniczenie interpretacji standardu

- [Publikowany schemat LandXML 1.1](https://schemas.liquid-technologies.com/LibraryDocs/NIEM/2.0/landxml-1_1_xsd.html):
  potwierdza m.in. odwołania punktowe, opcjonalny radius, dodatkowe warianty
  Spiral/Curve i Feature w CoordGeom. Samo dopuszczenie przez XSD nie zastępuje
  walidacji geometrycznej i jednoznacznego kontraktu parametrów.
- [buildingSMART: dane tras LandXML 1.2](https://buildingsmart.fi/infra/bSI_LandXML12_MVD/pages/3_Alignments.html):
  rozdzielenie geometrii poziomej i profilu oraz atrybutów elementów.
- [Dokumentacja istniejącej zgodności DK29](ZGODNOSC_DK29.md).
- [Nowe wzorce numeryczne](../tests/data/cross_sections/clothoids_extended/README.md).

Nie rozszerzono automatycznie wniosków z XSD 1.1 na wszystkie odmiany eksportu
ani na dowolną przyszłą wersję programu CAD. Ostateczne rozpoznanie nowego
wariantu musi mieć własne źródło, testy i opis jego wpływu na obliczenia.
