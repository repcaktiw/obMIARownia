# Poziome łuki kołowe LandXML

## Zakres i model danych

`load_alignment` odczytuje całą oś złożoną z `Line` oraz `Curve` o kołowej
geometrii. `crvType` musi być `arc` albo nie występować. Wymagane są jawne
`rot="cw"` lub `rot="ccw"`, dodatni skończony `radius` oraz współrzędne
Start, Center, End w konwencji N E [H] LandXML. API przechowuje E,N.
Brak `staStart` segmentu nadal oznacza kontynuację poprzedniego pikietażu,
z diagnostyką. Brak `length` łuku oznacza wyznaczenie `radius*sweep_angle`
ze źródłowych kierunków promieni, również z diagnostyką `length_derived`.

`Alignment.segments` zawiera `LineSegment | ArcSegment | ClothoidSegment`
(ostatni typ opisano w [KLOTOIDY.md](KLOTOIDY.md)). Łuk zachowuje:

- Start/End/Center i ich opcjonalne H, promień, rotację, staStart i length;
- wszystkie surowe atrybuty Curve (także chord, dirStart, dirEnd i crvType);
- opcjonalny `pi: PointEN | None` oraz `elements`: pełne surowe dzieci Curve,
  w tym atrybuty/nazwy punktów PI, Start/End/Center i rozszerzenia Feature;
- pochodzenie długości/pikietażu (`length_source`, `station_source`).

H jest metadanymi, nie rzędną niwelety. Profile nadal są wyłącznie surowymi
metadanymi, bez wyboru po nazwie, interpretacji PVI/ParaCurve i obliczania H(s).
Obsługiwane są łuki mniejsze i większe niż półokrąg, ale **krótsze niż pełny
okrąg**. Zerowa geometria, pełne okręgi, wielokrotne obroty, Curve innego
typu i równania pikietażu nie są obsługiwane. Klotoidy wdrożono w osobnym
etapie: patrz KLOTOIDY.md. Inne typy i nieobsługiwane warianty Spiral są
odrzucane w całości; nie powstaje pozornie kompletna oś z pominięciami.

## API i geometria

API pikietowania nie zmieniło sygnatur. Oba rodzaje segmentów udostępniają:

- `position_en_at(distance)` i `tangent_en_at(distance)`: odległość od początku
  segmentu w metrach, w domkniętym zakresie 0..length;
- `tangent_start_en`, `tangent_end_en`: styczne na źródłowych końcach;
- `station_start`, `station_end`, `length`, `geometric_length`.

Dotychczasowe `LineSegment.tangent_en` nadal działa. Łuk nie ma jednej
stałej stycznej; użyj metod zależnych od odległości lub właściwości końców.

```python
from obmiarownia.alignment import ArcSegment, load_alignment
from obmiarownia.stationing import locate_section, generate_sections

axis = load_alignment('tests/data/cross_sections/arcs/JD3a.xml')
frame = locate_section(axis, 13.52392585)  # środek pierwszego łuku
print(frame.center_en, frame.tangent_en, frame.normal_en, frame.notices)
layout = generate_sections(axis, 0, axis.station_end, 10, include_vertices=True)
assert len(layout.sections) == 20
for segment in axis.segments:
    if isinstance(segment, ArcSegment):
        print(segment.rotation, segment.radius, segment.pi)
```

W płaszczyźnie E,N: `sign=+1` dla ccw, `-1` dla cw.
`a0=atan2(Start_N-Center_N, Start_E-Center_E)`, `d=s-staStart`,
`a=a0+sign*d/R`. Wewnątrz łuku:

```
P = Center + R*(cos(a), sin(a))
u = sign*(-sin(a), cos(a))
n = (-u_N, u_E)
```

`u` jest jednostkową styczną zgodną ze wzrostem pikietażu, `n` jednostkowym
kierunkiem przekroju skierowanym w lewo. Dodatnia odchyłka t daje `P+t*n`.
Położenie zależy od `d/R`, bez skalowania length do odległości między końcami.

Dokładnie na początku/końcu zwracany jest surowy Start/End, a styczna wynika
z odpowiedniego surowego promienia względem Center. Zaakceptowana rozbieżność
promienia lub zamknięcia łuku może oznaczać drobną nieciągłość względem
wewnętrznego modelu kołowego. Nie jest ukrywana ani naprawiana: wnętrze używa
zadeklarowanego R, końce zachowują swoje współrzędne, diagnostyka zostaje.
Nie korzysta się z dirStart/dirEnd do wyznaczania kierunku: pozostają surowymi
atrybutami, bez zgadywania jednostki kątowej lub sprawdzania ich zgodności.

## Walidacja i tolerancje

Zachowano ustalone progi, bez tolerancji względnej:

| Kontrola | Próg bezwzględny |
|---|---:|
| Ciągłość XY oraz pikietażu segmentów | 0.0001 m |
| Długość geometryczna względem deklarowanej i długość całej osi | 0.0001 m |
| Odległości Start/End od Center względem radius | 0.0001 m |
| Obliczony koniec łuku (a0 + sign*length/R) względem End | 0.0001 m |
| Zadeklarowana chord względem odległości Start–End, jeśli występuje | 0.0001 m |
| Dopasowanie pikiety do styku | 0.000001 m |
| Scalanie kandydatów pikiet | min(0.000001 m, step/4, zakres/4) |

Długość geometryczna łuku to R razy kąt skierowany między promieniami,
wybrany zgodnie z rotacją (0..2π), nie długość cięciwy. Każda niezerowa
zaakceptowana różnica daje ReadNotice. Nowe kody: `arc_radius_rounding`,
`arc_length_rounding`, `arc_closure_rounding`, `arc_chord_rounding`.
Akceptacja jednej kontroli nie zastępuje pozostałych; np. mała różnica
długości i promienia może łącznie przekroczyć próg kontroli końca.
Konwencja granicy pozostaje `abs(obliczone_delta_float64) <= próg`.

## Styki i granice jednoznaczności

Na styku stosuje się dotychczasową regułę: środek z End segmentu dochodzącego,
styczna `normalize(u_in_end+u_out_start)`, normalna skierowana w lewo.
Działa dla prosta–łuk, łuk–prosta, łuk–łuk oraz prosta–prosta.
Przy ciągłych stycznych otrzymujemy wspólny kierunek geometryczny, przy
załamaniu dwusieczną. Przeciwne lub numerycznie przeciwne styczne
(`|suma| <= 1e-12`) oraz dopasowanie do wielu styków są błędami.
Nie wprowadzono nowego progu wygładzania kierunków.

**Nie każdy import zaakceptowany przy 0.1 mm daje położenie dla każdej pikiety.**
Testy badają różnice 0.5 µm, 50 µm i 100 µm (także oba znaki pikietażu):

| Sytuacja | Zachowanie |
|---|---|
| Rozbieżność XY przy spójnym pikietażu, także >1 µm | Styk ma jednoznaczny wynik według reguły End; źródłowa różnica pozostaje w diagnostyce |
| Przerwa pikietażu; pikieta do 1 µm od któregoś zapisanego końca | Dopasowanie do tego samego styku, End dochodzącego i dwusieczna |
| Przerwa pikietażu; środek dalej niż 1 µm od obu końców | Błąd z zakresem luki; brak ekstrapolacji i brak fikcyjnego punktu |
| Nakładanie pikietażu; środek poza dopasowaniem do styku | Błąd wskazujący dwa segmenty; bez arbitralnego wyboru |
| Dokładnie na dowolnej z obu zapisanych pikiet styku | Jak wcześniej: End dochodzącego, jawne geometry_station i komunikat dopasowania |

Próg 1 µm jest odległością od **każdego z zapisanych końców**, nie maksymalną
różnicą `station-geometry_station`. Dlatego np. trafienie dokładnie w początek
następnego segmentu po przerwie 50 µm może dać geometry_station różniące się
o pełne 50 µm. Wartości i `station_matched_to_joint` ujawniają to zachowanie.
Źródła odległe o >1 µm nie są scalane na liście pikiet. Przy włączonych
punktach charakterystycznych mogą więc powstać dwa przekroje o tym samym
położeniu i różnych pikietach; nie usuwamy ich arbitralnie.

Przy rozbieżnych granicach całej osi dokładna granica ma priorytet i zwraca
źródłowy Start/End. Pikiety wewnątrz większej przerwy przy takiej granicy,
poza dopasowaniem 1 µm, nadal mogą być niemożliwe do zlokalizowania.

Przyjęte rozwiązanie tego etapu to **import z diagnostyką i jawna odmowa
niejednoznacznej lokalizacji**. Chroni znaczenie pikietażu i zachowuje progi.
Jeżeli ma być wymagana kompletna lokalizacja również w takich przerwach
i nakładaniach, potrzebna jest osobna decyzja: poprawiony eksport źródłowy
albo jawna reguła przypisania pikiet do segmentów/normalizacji. Samo
rozszerzenie dopasowania do 0.1 mm zmieniłoby wyniki i mogłoby objąć kilka
styków naraz. Nie wdrożono takiej zmiany ani reguł wypełniania braków z TIN.

## Wierzchołki i PI

Początki/końce wszystkich segmentów są punktami charakterystycznymi.
Granice łuków mają dodatkowe przyczyny `curve_start`/`curve_end`, obok
`segment_start`/`segment_end`. Pokrycie z siatką zachowuje wszystkie przyczyny.
Rzeczywiste załamanie prostych w JD3a (punkt PG185, code=W) przy
100.5066969 m jest takim wierzchołkiem i korzysta z dwusiecznej.

W JD3a nie znaleziono PI. W CoordGeom DK29 znaleziono 13 PI, wszystkie
wewnątrz Spiral, a nie Curve. Obsługiwane klotoidy Spiral są już wczytywane
w całości, ale ich PI nadal nie ma automatycznie przypisanej pikiety.
Test syntetyczny potwierdza zachowanie opcjonalnego PI w ArcSegment jako
punktu przecięcia stycznych poza osią. Nie przypisujemy mu automatycznie
pikiety ani nie umieszczamy środka przekroju w PI.

Decyzji użytkownika wymaga, czy przyszły przekrój „w wierzchołku PI” ma
odpowiadać np. rzutowi PI na łuk, połowie długości łuku, czy PI ma pozostać
tylko informacją o konstrukcji trasy. Warianty nie są ogólnie równoważne,
zwłaszcza przy krzywych przejściowych. Reguła nie została przyjęta po cichu.

## Dane i wyniki weryfikacji

Małe, wersjonowane dane i niezależne wyniki:
[`tests/data/cross_sections/arcs`](../tests/data/cross_sections/arcs/README.md).
JD3a (6030 bajtów) jest identyczną kopią źródła, a real1-first-arc to
wydzielony pierwszy łuk DK29 z zachowaniem namespace i danych segmentu.
Nie dodano pełnego DK29, DP1163F, TIN-ów ani prywatnych makiet.

JD3a: pełna oś **5 Line + 3 Curve**, zakres **0–112.0830532 m**. Sprawdzono
13 pikiet z niezależnym Decimal: granice, trzy środki łuków, pikietę 50 m
i załamanie prostych. Przykład pierwszego łuku w pikiecie 13.52392585 m:
E=5506061.418306858 m, N=5771333.837765759 m, normalna około
(0.6838314094521454, -0.7296400506048802).
Krok 10 m + punkty charakterystyczne daje **20 układów**.
JD3a ma rozbieżności długości/pikietażu rzędu 1e-7..1e-6 m, zachowane
w źródłach i diagnostyce. Pierwszy łuk DK29 zgadza się z zabezpieczonym
wzorcem etapu 2. W momencie wdrażania łuków pełne DK29 i DP1163F były jeszcze
odrzucane przez Spiral. Obecnie są odczytywane w całości; poniższe wyniki
testów są historycznym zapisem etapu łuków, aktualne wyniki są w KLOTOIDY.md.

Python 3.13.7 x64, istniejące środowisko, bez instalowania pakietów:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_alignment_arcs.py
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
```

Przed zmianami: **260 passed, 1 skipped**. Po zmianach: **295 passed,
1 skipped**, w tym 35 nowych testów. Testy osi/pikietowania: **185 passed**.
Nowe trzy kontrole lokalne wykonały się: JD3a, porównanie fragmentu DK29
ze źródłem i odmowa pełnego odczytu DP1163F. Przy braku lokalnych plików
każda pokazuje skip; przy innym SHA-256 błąd. Jedyne rzeczywiste pominięcie
pełnej regresji dotyczy pustego `tests/data/validation.json` hałd.
Dwa dawne oczekiwania testów uzupełniono: niekompletna Curve jest teraz
błędem danych, a nie nieobsługiwanym rodzajem geometrii.

Nie zmieniono modułu hałd, czytnika TIN, GUI ani zależności. Nie budowano
EXE i nie uruchamiano interaktywnego GUI; nowe API nadal działa wyłącznie
programistycznie. Nie wdrożono przecięć TIN, pól, objętości i raportów.
