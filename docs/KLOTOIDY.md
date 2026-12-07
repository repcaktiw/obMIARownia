# Klotoidy LandXML: geometria i pikietowanie

## Zakres potwierdzony na danych

Pełny czytnik `load_alignment` obsługuje `Line`, kołowe `Curve` oraz
`Spiral` **wyłącznie z jawnym `spiType="clothoid"`** w opisanym poniżej
zakresie. Nazwa elementu Spiral sama nie wystarcza do uznania go za klotoidę.
Nie zwracamy niepełnej osi po pominięciu nieobsługiwanej geometrii.

| Źródło | Geometrie | Klotoidy | Kierunki | Skończone promienie [m] | Długości klotoid [m] |
|---|---|---|---|---|---|
| `_DATA/real2/DP1163F.xml` | 5 Line, 3 Curve, 6 Spiral | 3 INF→R, 3 R→INF | 4 cw, 2 ccw | 360, 975 | 27, 30, 40 |
| `_DATA/real1/DK29.xml` | 18 Line, 16 Curve, 13 Spiral | 6 INF→R, 7 R→INF | 10 cw, 3 ccw | 200, 800, 1000, 1200, 1500, 1800 | 30, 150, 200 |

Rozszerzenie numeryczne z 2026-12-07 obejmuje również JD1 i JD2 z
`../_DATA/real3/JD1_JD2.xml` oraz JD13 z eksportu Civil. Pełny zakres odczytu,
zachowanie metadanych i pozostałe ograniczenia opisuje
[audyt importu osi](AUDYT_IMPORTU_OSI_LANDXML.md).

W obu plikach każdy Spiral deklaruje clothoid, length, radiusStart,
radiusEnd, rot, staStart i zawiera Start, PI, End w kolejności N E H.
INF oznacza nieskończony promień, czyli zerową krzywiznę. Przejście INF→R
wchodzi w łuk, R→INF wychodzi z łuku, zawsze zgodnie z kolejnością osi.
Nie odwracamy punktów ani pikietażu dla wariantu wyjściowego.

Deklaracje `constant`, `theta`, `totalX/Y`, `tanLong/Short`, `dirStart/End`
występują w przygotowanych eksportach. Niezależne rachunki potwierdziły:

- liniową zmianę krzywizny oraz `constant = sqrt(L*R)`;
- zmianę kierunku o L/(2R), także przy wyjściu z łuku;
- totalX/Y jako współrzędne **kanonicznej klotoidy INF→R**, również w eksportach
  R→INF. Nie są to składowe przemieszczenia wyjściowej klotoidy w jej stycznej
  początkowej ani współrzędne globalne;
- w tych konkretnych danych dirStart/End są zgodne z azymutami od północy
  zgodnie z ruchem wskazówek zegara w radianach. Maksymalne różnice względem
  wektorów Start→PI oraz PI→End to około 1.06e-7 rad w DP1163F i 5.97e-8 rad
  w DK29, co odpowiada zaokrągleniu źródłowych współrzędnych/kierunków.

Ostatni punkt jest kontrolą przygotowanych plików, **nie regułą zgadywania
jednostek**. Ich Metric nie deklaruje directionUnit/angularUnit. Czytnik
wyznacza początkową styczną z Start→PI, a nie z wartości dirStart.
dirStart/End, theta i tanLong/Short są zachowane jako skończone metadane,
bez interpretacji jednostki kątowej lub pełnej walidacji tych pól.
Pochodzenie stycznej ujawnia `spiral_tangent_source` w diagnostyce.

Definicje typów i parametrów porównano też ze
[schematem LandXML 1.1](https://schemas.liquid-technologies.com/LibraryDocs/NIEM/2.0/landxml-1_1_xsd.html)
(Spiral, direction). Schemat dopuszcza różne spiType, kierunek ma początek
na północy, a INF jest zapisem nieskończonego promienia. Nie oznacza to
zaimplementowania wszystkich wariantów dopuszczonych przez XSD.

## Model, API i zachowanie końców

`Alignment.segments` zawiera teraz `LineSegment | ArcSegment | ClothoidSegment`.
Nowa niemutowalna struktura zachowuje Start, PI, End z opcjonalnym H,
promienie (`radius_start`, `radius_end`, INF jako float inf), rotację,
length, staStart, wszystkie surowe atrybuty i dzieci XML w `elements`.
Oryginalny zapis INF oraz nazwy/kody punktów pozostają w metadanych.
`length_source` wynosi `file`: długość klotoidy jest wymagana, nie wyznaczamy
jej z cięciwy. Brak staStart nadal może wynikać z kolejności, z komunikatem.

Wspólny interfejs segmentów pozostaje bez zmian:

- `position_en_at(distance)`, `tangent_en_at(distance)`;
- `tangent_start_en`, `tangent_end_en`;
- `station_start`, `station_end`, `length`, `geometric_length`.

Dodatkowo klotoida udostępnia podpisane `curvature_start`, `curvature_end`
i `curvature_rate`. Jej parametr jest długością łuku, dlatego
`geometric_length == length`; niezależną kontrolą geometrii jest zamknięcie
na End, a nie druga długość wyznaczona z końców.

```python
from obmiarownia.alignment import ClothoidSegment, load_alignment
from obmiarownia.stationing import locate_section, generate_sections

axis = load_alignment('tests/data/cross_sections/clothoids/DP1163F.xml')
spiral = next(s for s in axis.segments if isinstance(s, ClothoidSegment))
point = spiral.position_en_at(spiral.length/2)
frame = locate_section(axis, spiral.station_start+spiral.length/2)
layout = generate_sections(axis, 0, axis.station_end, 25, include_vertices=True)
assert len(layout.sections) == 33
```

Położenie zwracane jest w E,N, jednostkowa styczna zgodnie z narastaniem
pikietażu, normalna `(u_N, -u_E)` w prawo. H nie jest niweletą.
Dokładnie na początku/końcu zwracany jest surowy Start/End. Styczna końcowa
wynika z całki krzywizny, a jej zgodność z PI→End podlega kontroli.
Nie przesuwa się źródłowego End do wyniku obliczeń. Zaakceptowana mała
różnica końca modelu i End pozostaje w diagnostyce i może oznaczać drobną
nieciągłość położenia przy końcu, analogicznie do istniejącej obsługi łuków.

## Metoda obliczeń i stabilność

Dla `sign=+1` (ccw), `-1` (cw): `k0=sign/radiusStart`,
`k1=sign/radiusEnd`, przy 1/INF=0. Dla lokalnej odległości d:

```
k(d) = k0 + (k1-k0)*d/L
delta_angle(d) = k0*d + (k1-k0)*d²/(2L)
u0 = normalize(PI-Start)
u(d) = rotate(u0, delta_angle(d))
P(d) = Start + rotate_to_u0( integral[0..d] exp(i*delta_angle(t)) dt )
```

Całka jest obliczana bez nowych zależności, przez szereg potęgowy.
Po podstawieniu t=d*x: `a=k0*d`, `b=(k1-k0)*d²/(2L)`.
Dla `exp(i*(a*x+b*x²))` współczynniki spełniają
`c0=1`, `c[n]=(i*a*c[n-1]+2*i*b*c[n-2])/n`, z c[-1]=0.
Całka to `d*sum(c[n]/(n+1))`, n=0..80; części rzeczywistą i urojoną
sumuje math.fsum. Kierunek jest obliczany bezpośrednio przez sin/cos
kąta względnego, nie przez numeryczne różniczkowanie położenia.

Ograniczenie `|a|+|b| <= 1 rad` dotyczy obecnie pojedynczego podprzedziału,
a nie całego źródłowego elementu. Dla wcześniejszego zakresu pozostawiono
identyczną ścieżkę obliczeń. Większy argument powoduje podział samej całki
na równe podprzedziały; ich liczba n jest potęgą dwóch. Dla x0=i/n:

```
theta0 = a*x0 + b*x0²
A = (a+2*b*x0)/n
B = b/n²
```

Dobieramy n tak, aby `max(|a|,|a+2*b|)/n + |b|/n² <= 1`, co ogranicza
`|A|+|B|` każdego podprzedziału. Całkę lokalną obracamy o theta0 i sumujemy
składowe przez fsum. To numeryczna ewaluacja tej samej definicji klotoidy:
nie tworzymy nowych elementów osi, cięciw ani polilinii.

Obowiązuje limit pracy 4096 podprzedziałów. Jego przekroczenie lub argumenty
nieskończone dają jawny błąd, bez obniżenia dokładności. Nie zwiększono tolerancji
XY, długości ani kilometrażu. Test niemal prostej klotoidy o R=1e16 m nadal
kontroluje małe odchyłki bez odejmowania bliskich wartości Fresnela. Zmiana
krzywizny zerowa w float64 lub niefinitywna jest nadal odrzucana.

W JD1/JD2 źródłowe klotoidy wyjściowe mają wcześniejszą miarę argumentu
1.25, 1.5 i 1.125; JD13 Civil — 1.125. Po poprawce przechodzą bez zmiany
punktów i parametrów. Nowe niezależne wzorce Decimal i wyciągi źródłowe są
w [clothoids_extended](../tests/data/cross_sections/clothoids_extended/README.md).
Starszych wzorców i ich hashy nie zmieniono.

## Walidacja i ograniczenia

Obsługiwane są tylko INF→R i R→INF: dokładnie jeden dodatni skończony
promień i jeden zapis INF. Odrzucane są: dwa skończone promienie, dwa INF,
ujemne/zerowe promienie, -INF/NaN, brak length/PI, zerowe styczne oraz
inne spiType, np. cubic/bloss. Nie ma aproksymacji nieobsługiwanej krzywej.

Oprócz dotychczasowych kontroli ciągłości osi, wszystkie z progiem 0.0001 m,
sprawdzane są:

| Kontrola | Diagnostyka |
|---|---|
| Obliczony koniec względem End w XY | `spiral_closure_rounding` |
| Różnica jednostkowych stycznych końcowych razy L | `spiral_tangent_rounding` |
| constant względem sqrt(L*R), jeśli zadeklarowano | `spiral_constant_rounding` |
| totalX/Y względem modelu kanonicznego, jeśli zadeklarowano | `spiral_totalx_rounding`, `spiral_totaly_rounding` |

Kontrola stycznej ma wymiar metrów i korzysta z istniejącego progu XY;
nie wprowadza ukrytej tolerancji kątowej ani wygładzania kierunku.
Każda niezerowa zaakceptowana różnica daje ReadNotice; różnica większa
od progu lub nieprawidłowy wynik numeryczny powoduje błąd. Zachowano
regułę porównania float64 bez marginesu względnego i bez poprawy źródeł.

Nie wdrożono rzędnych niwelety, interpretacji ParaCurve, równań pikietażu,
przecięć z TIN, pól, objętości, raportów, GUI ani nowych trybów CLI.

## Styki, charakterystyczne punkty i PI

Stosowane są dotychczasowe zasady: punkt z End segmentu dochodzącego,
kierunek z normalize(u_in_end+u_out_start), normalna w prawo. Ciągłe
styczne dają kierunek geometryczny, załamanie dwusieczną, a niejednoznaczny
nawrót błąd. Testy obejmują prosta–klotoida, klotoida–łuk, łuk–klotoida,
klotoida–prosta, cw i ccw, bez zmiany tolerancji dwusiecznej.

Początki/końce klotoid są opcjonalnymi punktami charakterystycznymi:
`segment_start/end` oraz dodatkowo `spiral_start/end`. Po pokryciu z siatką
zostaje jeden przekrój z kompletem przyczyn. PI przechowujemy i używamy
do określenia stycznej, ale **nie nadajemy mu pikiety i nie ustawiamy w nim
środka przekroju**. W szczególności nie rozstrzygnięto sposobu przypisania
przekroju do PI łuku leżącego poza osią.

## Różnice pikietażu na rzeczywistych stykach

Kontrola objęła wszystkie 13 styków DP1163F i 46 styków DK29, w tym
oba zapisane pikietaże styku i środek każdej przerwy/nakładania:

| Oś | Maksimum z tekstu XML | Maksimum obliczone w float64 | Wynik lokalizacji |
|---|---:|---:|---|
| DP1163F | 0.0000001 m | około 1.000000012e-7 m | wszystkie badane punkty jednoznaczne |
| DK29 | 0.0000001 m | około 1.000007615e-7 m | wszystkie badane punkty jednoznaczne |

Nie stwierdzono w tych plikach zakresów niedających się zlokalizować
z powodu różnic pikietażu. Są one mniejsze od dopasowania 0.000001 m
i progu importu 0.0001 m. Niczego nie normalizowano.
Przykłady niezerowych różnic są zapisane dla każdego styku w nowym JSON,
w `axes.*.station_gaps`; ujemna gap oznacza nakładanie zakresów.

Pozostaje ogólne ograniczenie poprzedniego etapu: zaakceptowana przerwa
np. 50 µm może mieć wnętrze poza dopasowaniem 1 µm, a zaakceptowane
nakładanie może dać dwie geometrie. Nowe testy z klotoidami potwierdzają
jawny błąd w takich miejscach. Nie wypełniamy luk i nie zwiększamy progu
dopasowania. Jeżeli przyszłe dane będą tego wymagać, potrzebny będzie
poprawiony eksport albo jawna, uzgodniona reguła przypisania pikiet do
segmentów. Rozszerzenie dopasowania mogłoby zmienić położenia i objąć
kilka styków; dlatego nie zostało wprowadzone automatycznie.

## Niezależne wzorce i wyniki

Wersjonowane pliki i niezależny generator konserwacyjny:
[`tests/data/cross_sections/clothoids`](../tests/data/cross_sections/clothoids/README.md).
Testy nigdy nie wywołują generatora oczekiwanych wartości.

- Cztery małe klotoidy L=200 m, R=1000 m: wejście/wyjście, cw/ccw,
  początek, 50, 100, 150, 200 m. Oczekiwania wyznaczono Decimal, 60 cyfr,
  bez importów aplikacji: bezpośrednim rozwinięciem dwumianowym fazy
  i analitycznym całkowaniem jednomianów, zamiast rekurencji produkcyjnej.
- DP1163F: niewielki pełny XML, identyczny ze źródłem. Dla wszystkich
  6 klotoid sprawdzono końce/środki, a dla wszystkich 13 styków punkt
  i kierunek względem niezależnego wzorca.
- DK29: mały fragment pierwszej klotoidy i oryginalny, niezmieniony wzorzec
  etapu 2 przy lokalnym s=100 m. Wynik około E=5504257.909699646 m,
  N=5770968.361452001 m; różnica względem wcześniejszego wzorca wynosi
  około +0.141 µm E i -0.390 µm N (mieści się w 1 µm).
  Wynika z oparcia kierunku na zaokrąglonym PI zamiast dirStart w radianach.
- Lokalny pełny DK29: wszystkie 13 klotoid, 46 styków i generowanie układów.
  Plik oraz manifest wzorców są sprawdzane hashami przed porównaniem.

DP1163F: zakres 0–474.4250459 m, 14 segmentów, **33 układy** przy kroku
25 m z punktami charakterystycznymi. DK29: zakres 0–11383.211163 m,
47 segmentów, **503 układy** przy tych samych ustawieniach.
Największe błędy zamknięcia klotoidy: około 2.171 µm i 4.399 µm odpowiednio
w DP1163F i DK29, poniżej progu 100 µm. Wszystkie badane typy elementów
obu osi są obsługiwane; nie pominięto żadnej geometrii.

Python 3.13.7 x64, istniejące środowisko, bez instalowania pakietów:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_alignment_clothoids.py
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
```

Nowe testy: **39 passed**. Pełny zestaw: przed zmianami **295 passed,
1 skipped**, po zmianach **334 passed, 1 skipped**. Pominięcie dotyczy
pustego `tests/data/validation.json` hałd. Nowe dwa testy na pełnych lokalnych
źródłach wykonały się; przy braku pliku zgłaszają skip, przy innym hashu błąd.
Zachowana regresja obejmuje proste, łuki, dwusieczną synt2 i pikietowanie JD3a.
Dawne testy odmowy całych DK29/DP1163F zaktualizowano na pełny odczyt;
niekompletny Spiral jest teraz błędem danych, a nie samym nieobsługiwanym tagiem.
Nie budowano EXE ani nie uruchamiano interaktywnego GUI.

Dodatkowo skierowano lokalne ścieżki nowych testów do pustego katalogu
tymczasowego, bez przenoszenia lub zmiany `_DATA`: **37 passed, 2 skipped**.
Potwierdza to działanie podstawowych fixture'ów i jawne pomijanie pełnych
źródeł lokalnych. Dwukrotna regeneracja nowych wzorców dała identyczne bajty
i nie zmieniła wartości. Kontrola SHA-256 29 chronionych plików potwierdziła
zachowanie wcześniejszych wzorców, źródłowych XML i logo. Gałąź `main`;
nie utworzono commita, istniejące zmiany użytkownika pozostają w drzewie.
