# Odczyt osi LandXML

Moduł `obmiarownia.alignment` dostarcza katalog osi i profili oraz odczyt
wybranej osi złożonej z prostych, poziomych łuków kołowych i obsługiwanych
klotoid. Nie importuje GUI, silnika hałd ani
czytnika powierzchni. Nie zmieniono `obmiarownia.landxml`.
Nie generuje przekrojów, pikiet, pól, objętości ani raportów. Nowy odczyt
jest wykorzystywany przez GUI przekrojów; nie dodano osobnego polecenia CLI.

Kolejny etap jest dostępny jako osobne API `obmiarownia.stationing`:
[pikiety, położenie i orientacja przekrojów](PIKIETOWANIE.md).
Szczegóły rozszerzenia o `ArcSegment`, wzory i aktualne ograniczenia:
[łuki kołowe](LUKI_KOLOWE.md).
Obsługiwane warianty Spiral, metoda obliczeń i wyniki DP1163F/DK29:
[klotoidy](KLOTOIDY.md).
Zabezpieczona zgodność trzech reprezentacji DK29, testy formatów i semantyka
przesuniętych styków: [ZGODNOSC_DK29.md](ZGODNOSC_DK29.md).
Poniższy opis dotyczy odpowiedzialności samego importera; reguły siatki
i wyboru punktu na rozbieżnym styku opisano w dokumentacji pikietowania.

Aktualny, całościowy przegląd obsługiwanych wariantów, danych pomijanych
i wyników plików rzeczywistych: [audyt importu osi](AUDYT_IMPORTU_OSI_LANDXML.md).

## Użycie

```python
from obmiarownia.alignment import (
    AlignmentError, UnsupportedAlignmentError,
    list_alignments, load_alignment,
)

path = 'tests/data/cross_sections/alignments/droga_synt2.xml'
catalogue = list_alignments(path)
for info in catalogue:
    print(info.index, info.name, info.station_start, info.geometry_types)
    for profile in info.profiles:
        print(profile.index, profile.name, profile.kind, profile.element_counts)

axis = load_alignment(path, index=0)  # indeks wybranej osi, nie wybór nazwy
print(axis.info.station_start, axis.station_end, axis.length)
for line in axis.segments:
    print(line.start.e, line.start.n, line.end.e, line.end.n)
    print(line.station_start, line.station_end, line.length, line.geometric_length)
    print(line.tangent_start_en, line.tangent_end_en)
for notice in axis.notices:
    print(notice.code, notice.segment_index, notice.delta_m, notice.message)
```

`list_alignments` zwraca krotkę `AlignmentInfo`, także dla osi z geometrią
nieobsługiwaną przez ten etap albo jednostką inną niż metr. To katalog,
a nie potwierdzenie poprawności geometrii. `load_alignment` sprawdza
wybraną oś i zwraca `Alignment` albo czytelny błąd `AlignmentError`.
`UnsupportedAlignmentError` jest jego podklasą dla nieobsługiwanych
jednostek, geometrii i równań pikietażu.

Identyfikacja osi to plik źródłowy i indeks w kolejności pliku. Indeks
profilu jest lokalny dla osi. Nazwy mogą się powtarzać; nie służą do
automatycznego wyboru osi, profilu ani jego roli. Katalog zawiera surowe
atrybuty osi, namespace, wersję LandXML i deklarację jednostek.
Struktury są niemutowalnymi dataclass z krotkami metadanych.
Indeksy API, także `ReadNotice.segment_index`, zaczynają się od zera;
czytelne komunikaty numerują proste od 1.

## Geometria, jednostki i pikietaż

- Obsługiwane przestrzenie nazw: LandXML 1.0, 1.1, 1.2 oraz dokumenty bez
  namespace. Prefiks XML nie ma znaczenia. Jest to odczyt obsługiwanego
  podzbioru struktury, nie walidacja całego dokumentu przez XSD.
- Wymagany `LandXML/Alignments/Alignment` i jawne, skończone `staStart` osi.
  Dopuszczone są początki dodatnie i ujemne; nie zakłada się zera.
- Pełny odczyt wymaga dokładnie jednego niepustego `CoordGeom` z `Line`,
  kołowymi `Curve` (`crvType="arc"` lub brak crvType) i/lub obsługiwanymi
  `Spiral spiType="clothoid"`. Wymagania i walidację opisano w LUKI_KOLOWE.md
  oraz KLOTOIDY.md. Inne typy i warianty Spiral, inne geometrie i StaEquation
  są jawnie blokowane. Nie zastępuje się łuków
  cięciwami i nie zwraca fragmentu osi jako całej.
- Punkty Start/End zapisane w XML jako N E lub N E H trafiają do `PointEN`
  w kolejności E,N. Opcjonalne H jest wyłącznie `source_height`;
  długość i styczna są liczone w XY, bez wykorzystania tego H jako niwelety.
  Odwołania pntRef zamiast współrzędnych nie są jeszcze obsługiwane.
- Wymagane są jednostki Metric i metry (`meter`, `metre`, `m`). Brak
  deklaracji, jednostki niemetryczne i mieszane XY/H są blokowane, bez
  założenia metrów i bez konwersji. Atrybuty angularUnit/directionUnit
  pozostają w metadanych; kierunek prostej wynika ze współrzędnych,
  nie z opcjonalnego atrybutu dir. Nie zgaduje się CRS ani nie transformuje XY.
- `Line.length` i `Line.staStart`, jeśli podane, zostają zachowane.
  Ich brak ma jednoznaczne zastępstwo: długość XY oraz początek wynikający
  z końca poprzedniej prostej (dla pierwszej: ze staStart osi).
  Każde takie wyznaczenie zapisuje ReadNotice i źródło pola w
  `length_source`/`station_source`; brakujący atrybut nie jest dopisywany
  do metadanych źródła. Nie wynika z tego żadna reguła kotwiczenia siatki pikiet.
- `Alignment.length` zachowuje długość deklarowaną. Jeśli jej nie ma,
  wynika z końcowego pikietażu segmentów minus staStart osi i ma diagnostykę
  `alignment_length_derived`. `geometric_length` to oddzielna długość XY.

DTD, encje i odwołania zewnętrzne XML są zabronione przez defusedxml.
Skan strumieniowy zachowuje poddrzewa osi; zwalnia m.in. niepotrzebne dane
powierzchni w plikach łączących TIN i Alignment. Nie są potrzebne nowe pakiety.

## Tolerancje bez naprawy danych

Przyjęte przez użytkownika tolerancje zgodności wynoszą **0.0001 m (0.1 mm)**.
Są bezwzględne, bez tolerancji względnej zależnej od długości lub dużych E/N:

| Stała w `alignment.py` | Kontrola |
|---|---|
| `LENGTH_TOLERANCE_M` | Długość prostej względem XY oraz długość osi względem końcowego pikietażu |
| `XY_TOLERANCE_M` | Odległość XY między końcem poprzedniej i początkiem następnej prostej |
| `STATION_TOLERANCE_M` | Początek pierwszego odcinka względem początku osi i początki kolejnych względem końca poprzednika |

Każda stała ma osobną definicję. Konwencja granicy: **`abs(delta) <= próg`
jest akceptowane**, a `abs(delta) > próg` powoduje `AlignmentError`.
`delta` oznacza różnicę faktycznie obliczoną w float64, nie dokładną różnicę
dziesiętnych tekstów XML. Nie stosuje się dodatkowego epsilonu, zaokrąglania
do prezentacji ani `isclose`. Dlatego zapis nominalnie równy granicy może
przy odejmowaniu dużych współrzędnych wypaść minimalnie po jednej z jej stron.
Testy dokładnej granicy konstruują obliczoną różnicę równą stałej, a następnie
sprawdzają również następną większą reprezentowalną wartość float64.
Nie jest to deklaracja dokładności geodezyjnej.

Zero długości, NaN/Inf, niepoprawne współrzędne i nierozróżnialne końce
zakresu pikietażu nadal są błędami. Próg nie naprawia ani nie scala danych.
Każda niezerowa zaakceptowana różnica daje `ReadNotice` w `Alignment.notices`:
`line_length_rounding`, `endpoint_rounding`, `station_rounding` lub
`alignment_length_rounding`. `delta_m` zachowuje obliczoną różnicę w metrach
(dla XY jest to nieujemna odległość), `segment_index` indeks od zera,
a dla długości całej osi `None`. `message` opisuje kontrolę i zachowanie
wartości źródłowych. Kod wywołujący może wypisać te pola lub pokazać je
użytkownikowi; nie ma automatycznego podłączenia importera osi do GUI.
Kody zawierające `rounding` nie dowodzą przyczyny rozbieżności.

`stationing.py` zachowuje niezależne `MERGE_TOLERANCE_M = 1e-6 m`
i `JOINT_TOLERANCE_M = 1e-6 m`. Zmiana tolerancji importu nie rozszerza
scalania pikiet ani dopasowania układu przekroju do styku. W zaakceptowanej
przerwie pikietażu większej niż zakres dopasowania lokalizacja może nadal
zgłosić brak położenia; nie interpoluje przerwy. Progi walidacji TIN nie zmieniły się.

Nie scala się punktów, nie przesuwa staStart i nie zastępuje deklarowanych
długości geometrycznymi. Dlatego koniec jednej prostej może minimalnie
różnić się od początku następnej, a koniec osi od końca ostatniego segmentu.
Moduł pikietowania jawnie określa zachowanie na takich stykach, zachowując
niezmienioną geometrię i diagnostykę importera (patrz PIKIETOWANIE.md).

## Co rzeczywiście wiadomo o profilach

Z elementów `Profile/ProfAlign` i `Profile/ProfSurf` odczytywane są nazwy,
indeksy, rodzaj profilu, atrybuty profilu i kontenera oraz surowe elementy
z tekstem, atrybutami i dziećmi (np. PVI, ParaCurve, Feature/Property).
`element_counts` podaje ich liczby. Obce rozszerzenia zachowują swój namespace.

Tekst PVI i parametr length ParaCurve nie są oceniane geometrycznie.
Nie ma obliczania rzędnej, interpretacji łuków pionowych, walidacji całej
niwelety, wyboru punktów charakterystycznych ani wyboru po nazwie
„niweleta”. Profil nie ogranicza teraz zakresu osi. Różnice końców profili
syntetycznych 0.00005/0.000306 m pozostają w surowym tekście; nie są
przykrywane tolerancją walidacji geometrii prostych.

Przykładowo katalog DK29 zwraca wszystkie trzy profile, w tym 30 ParaCurve
w `niweleta_DK29`. Oś DK29 jest już odczytywana w całości, ale jej profile
nadal pozostają metadanymi, bez obliczania rzędnych.

## Historia pierwszego etapu: testy i ograniczenia

```powershell
.venv-obmiarownia/Scripts/python.exe -m pytest -q tests/test_alignment.py
.venv-obmiarownia/Scripts/python.exe -m pytest -q
```

Dwie małe osie w `tests/data/cross_sections/alignments` są bajtowo zgodne
ze źródłami etapu 2. Testy sprawdzają SHA-256 zarówno zabezpieczonego JSON,
jak i właściwego źródła osi przed porównaniem współrzędnych, długości
i stycznych. Nie wyprowadzają oczekiwań z nowego czytnika.
Wersjonowane dane nie wymagają `_DATA`. Dodatkowe trzy testy lokalne
sprawdzają obie osie syntetyczne oraz katalog DK29 i jego odmowę pełnego
odczytu. Brak pliku oznacza jawny skip; niezgodny hash oznacza błąd.

Przed zmianami: 110 passed, 1 skipped. Po zmianach na Pythonie 3.13.7 x64:
54 nowe testy passed; pełny zestaw 164 passed, 1 skipped. Jedyne pominięcie
pełnego zestawu to nadal puste validation.json hałd; lokalne XML były obecne.
Nie budowano EXE i nie podłączano nowego modułu do interfejsu.

## Historia zmiany tolerancji zgodności na 0.1 mm

Poniższa tabela dotyczy stanu przed obsługą łuków. Aktualnie JD3a, DK29
i DP1163F są odczytywane w całości (patrz KLOTOIDY.md).
Kontrola lokalnych osi przed i po zmianie samej tolerancji dała te same wyniki:

| Zestaw | Wynik |
|---|---|
| synt1, `droga_Synt1.xml` | OK, 1 prosta; zachowane źródła i diagnostyka długości |
| synt2, `droga_synt2.xml` | OK, 2 proste; zachowana różnica końców około 0.00000008064 m |
| real1, `DK29.xml` | Katalog OK; pełny odczyt blokują Spiral i Curve |
| real2, `DP1163F.xml` | Katalog OK; pełny odczyt blokują Spiral i Curve |
| real2, `JD3a.xml` | Katalog OK; pełny odczyt blokuje Curve |

Problematyczną prostą JD3a sprawdzono również w osobnym pliku diagnostycznym,
z zachowaniem oryginalnych Start/End, length i staStart. Dla początku
94.6430882 m deklarowane `length` wynosi 5.8636087 m. Niezależne obliczenie
Decimal (50 cyfr precyzji) z tekstu współrzędnych daje długość
5.86360971067353697553… m, czyli różnicę 0.00000101067353697553… m.
Importer float64 oblicza około 0.000001010542 m: poprzedni próg 1 µm
ją odrzucał, obecny 100 µm akceptuje z `line_length_rounding`. Dane źródłowe
pozostają zachowane; różnica reprezentacji float64 nie jest naprawą danych.
Obsługi łuków i klotoid nie wdrożono w tej zmianie.

`tests/test_alignment_tolerances.py` zawiera 43 przypadki: poniżej progu,
dokładnie na granicy, następny float powyżej i wyraźny błąd (0.01 m),
z oboma znakami różnicy. Sprawdza długość odcinka, styk XY, pikietaż początku
osi i styku oraz domknięcie długości całej osi. Dodatkowo sprawdza JD3a na
małym wejściu niezależnym od `_DATA`, opcjonalnie na prawdziwym lokalnym XML,
a także brak rozszerzenia scalania i dopasowania pikiet. Akceptowane wejścia
zachowują liczby źródłowe i surowe atrybuty; pliki nie są zapisywane przez czytnik.

Po zmianie: testy osi, tolerancji i pikietowania **150 passed**; pełny zestaw
**260 passed, 1 skipped**, Python 3.13.7. Pominięcie dotyczy pustego zestawu
`tests/data/validation.json`, nie osi. Hashami sprawdzono zachowanie 31 plików:
lokalnych źródeł, `tests/data`, logo, README oraz modułów odczytu i walidacji TIN.
Lokalne zestawienia przed/po i kontrola wyizolowanej prostej są w ignorowanym
`output/tolerance_audit`. Nie utworzono commita.

Makiety i `_INFO/GUI/Projekt_GUI_Roboty_Ziemne.md` potraktowano jako kontekst
przyszłego wyboru osi/profilu, nie jako istniejące API ani źródło liczb.
Kotwiczenie kroku, końce zakresu, punkty charakterystyczne prostych,
dwusieczna i jawna polityka różnic na stykach są już opisane i realizowane
w kolejnym module `stationing`. Importer nadal tylko rozpoznaje i zachowuje
dane. Zakres poprzeczny i geometria profili pozostają poza tymi dwoma etapami.
