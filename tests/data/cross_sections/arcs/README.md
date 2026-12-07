# Wersjonowane wzorce poziomych łuków kołowych

> Konwencja źródłowa wzorców ramek osi jest historyczna: dodatni domiar oznaczał
> lewą stronę osi. Oryginalnych JSON, XML, hashy ani generatora wzorców
> nie zmieniono. Bieżące API przyjmuje ujemny domiar w lewo i dodatni w prawo.
> Testy tych ramek odwracają normalną, mapują domiar `d=-t_źródłowe`, zakres
> `[a,b] -> [-b,-a]`, a punkty porządkują rosnąco; H, E/N, pola i objętości
> pozostają bez zmian. Szczegóły: [konwencja domiarów](../../../../docs/DOMIARY.md).


Testy podstawowe działają bez `_DATA`. Zawartość:

`.gitattributes` wyłącza konwersję końców linii dla XML i JSON w katalogu
`cross_sections`, aby SHA-256 pozostały takie same po checkout na Windows
i innych systemach. Nie zmienia to bajtów istniejących danych źródłowych.

| Plik | Źródło i znaczenie |
|---|---|
| `JD3a.xml` | Bajtowo identyczny `_DATA/real2/JD3a.xml`, 6030 bajtów, 5 prostych i 3 łuki; brak TIN |
| `real1-first-arc.xml` | Pierwszy Curve z `_DATA/real1/DK29.xml`, opakowany w minimalną oś i jednostki; zachowane dane segmentu i namespace 1.0; nie jest kopią całej osi DK29 |
| `reference-values.json` | Niezależne wyniki E/N i kierunków dla 13 pikiet JD3a, SHA-256 źródeł i fixture'ów |

Manifest zawiera też hash lokalnego DP1163F dla testu jawnego odrzucenia
Spiral. Plik DP1163F nie jest kopiowany do repozytorium. Zabezpieczony
`../reference-values.json` etapu 2 pozostaje bez zmian; jego first_arc
dostarcza niezależnego punktu środkowego łuku real1 (pikieta 356.90134085 m).

## Niezależna metoda i dokładność

Nowy JSON wyznaczono tymczasowym skryptem Python bez importów aplikacji,
z tekstowych współrzędnych XML, używając Decimal z precyzją 60 cyfr.
Nie wykorzystano implementacji ArcSegment ani stationing. Wartości zapisano
jako tekst. Wejściowe N,E zamieniono jawnie na E,N. Jednostki: pikiety i XY
w metrach; wektory stycznych i normalnych bezwymiarowe, jednostkowe.

Dla łuku: `q0=(Start-Center)/|Start-Center|`, `a=(s-staStart)/R`,
`sign=+1` dla ccw, `-1` dla cw. Bez atan2 i bez funkcji trygonometrycznych
kodu produkcyjnego obliczono:

```
qE = q0E*cos(a) - sign*q0N*sin(a)
qN = q0N*cos(a) + sign*q0E*sin(a)
P = Center + R*q
u = sign*(-qN, qE)
n = (-uN, uE)
```

Sinus i cosinus wyznaczono przez 100 wyrazów szeregów Taylora, korzystając
z rekurencji `sin_term *= -a²/((2k)*(2k+1))` oraz
`cos_term *= -a²/((2k-1)*(2k))`. Suma zaczynała się odpowiednio od a i 1.
Dla prostych zastosowano znormalizowaną różnicę źródłowych końców.
Na dokładnych końcach użyto surowych współrzędnych; styczne łuku wynikają
ze znormalizowanego promienia danego końca. Na styku użyto End dochodzącego
i znormalizowanej sumy obu stycznych. Dopasowanie do zapisanych granic
zastosowano jawnie z tolerancją 1e-6 m, bez zmiany pikiet źródłowych.

Pikiety JD3a [m]: 0, 3.0118919, 13.52392585, 24.0359598, 50,
57.1556993, 65.0346387, 72.9135782, 80.6548202, 87.6489542,
94.6430882, 100.5066969, 112.0830532.
Trzy środki łuków są średnimi zadeklarowanych pikiet ich końców.
Na stykach z rozbieżnym pikietażem test zachowuje geometry_station
końca segmentu dochodzącego, zgodnie z udokumentowaną regułą.

Porównania pytest: E/N JD3a z tolerancją bezwzględną 1e-8 m,
kierunki 2e-10, bez tolerancji względnej. Łuk real1 porównywany jest
z oryginalnym wzorcem etapu 2 przy 1e-6 m. Tolerancje porównania wzorców
nie zmieniają progów walidacji wejścia, scalania ani lokalizacji.
Nie są to wzorce powierzchni, pól ani objętości.

## Testy lokalne i ograniczenia

`tests/test_alignment_arcs.py` przed użyciem pełnego lokalnego JD3a, DK29
lub DP1163F sprawdza jego SHA-256. Brak oznacza jawny skip; niezgodność
oznacza błąd. Porównanie lokalnego DK29 sprawdza też zgodność wydzielonego
Curve ze źródłem, nie deklaruje pełnej obsługi osi z klotoidami.

Małe ćwiartki cw/ccw o R=10 m, większy łuk, styki, PI poza osią i błędne
dane są zapisane jawnie w kodzie testów i serializowane w katalogu tmp pytest.
Wyniki analityczne wykorzystują 0, 10 i 5*sqrt(2), bez modułu produkcyjnego
do wyznaczania oczekiwań. Oryginalnych źródeł `_DATA` nie zmieniono.
