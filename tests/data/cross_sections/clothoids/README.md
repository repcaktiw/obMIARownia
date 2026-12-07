# Klotoidy: małe dane i niezależne wyniki

> Konwencja źródłowa wzorców ramek osi jest historyczna: dodatni domiar oznaczał
> lewą stronę osi. Oryginalnych JSON, XML, hashy ani generatora wzorców
> nie zmieniono. Bieżące API przyjmuje ujemny domiar w lewo i dodatni w prawo.
> Testy tych ramek odwracają normalną, mapują domiar `d=-t_źródłowe`, zakres
> `[a,b] -> [-b,-a]`, a punkty porządkują rosnąco; H, E/N, pola i objętości
> pozostają bez zmian. Szczegóły: [konwencja domiarów](../../../../docs/DOMIARY.md).


Podstawowe testy nie wymagają `_DATA`. Nowe pliki:

| Pliki | Znaczenie |
|---|---|
| `enter-cw.xml`, `enter-ccw.xml`, `exit-cw.xml`, `exit-ccw.xml` | Cztery analityczne klotoidy L=200 m, R=1000 m, początkowa styczna na wschód, pikietaż 1000–1200 m |
| `DK29-first-clothoid.xml` | Pierwszy oryginalny Spiral z DK29, opakowany w minimalną oś i jednostki; zachowane współrzędne, PI, atrybuty i namespace 1.0 |
| `DP1163F.xml` | Bajtowo identyczny `_DATA/real2/DP1163F.xml` (13330 bajtów), pełna mała oś bez TIN |
| `reference-values.json` | Niezależne wyniki syntetyczne, klotoid i styków DP1163F/DK29, różnice pikietażu oraz hashe źródeł i fixture'ów |
| `generate_reference.py` | Generator konserwacyjny, bez importów aplikacji; nie jest uruchamiany przez pytest |

Nie dodano pełnego DK29, TIN-ów ani makiet. Poprzedni
`../reference-values.json` etapu 2 i wzorce łuków w `../arcs` nie zostały
zmienione. `.gitattributes` zachowuje dokładne bajty XML/JSON bez konwersji
końców linii, również przy checkout na innym systemie.

## Metoda niezależna

Generator używa Decimal z precyzją 60 cyfr i surowych współrzędnych XML.
Początkowa styczna to normalize(PI-Start), k0/k1 to podpisane odwrotności
promieni (cw ujemne, ccw dodatnie, INF daje zero). Przy odległości d:
`a=k0*d`, `b=(k1-k0)*d²/(2L)`. Całka po podstawieniu t=d*x wynosi
`d*integral[0..1] exp(i*(a*x+b*x²)) dx`.

Każdy z 61 wyrazów szeregu wykładniczego rozwinięto **bezpośrednio dwumianem**:

```
integral (a*x+b*x²)^n dx =
  sum[j=0..n] binomial(n,j)*a^(n-j)*b^j/(n+j+1)
```

Następnie zastosowano czynnik i^n/n!, a części rzeczywistą i urojoną
obrócono do początkowej stycznej. To inny sposób wyznaczania wartości niż
rekurencja współczynników float64 w aplikacji. Kierunki uzyskano obrotem
o a+b z 80 wyrazów szeregów Taylora sin/cos w Decimal. Dla łuków na stykach
wykorzystano obroty promieni; dla prostych znormalizowane różnice końców.
Na granicach punkt pochodzi ze źródłowego końca dochodzącego elementu,
a styczna z unormowanej sumy obu kierunków. Nie wywołuje się kodu produkcyjnego.

Syntetyczne End i PI wyznaczono z tej całki i przecięcia stycznych.
Dla źródeł rzeczywistych nie zmieniono żadnych punktów, promieni ani długości.
`samples` zawierają 0, L/2 i L dla wszystkich klotoid obu źródeł;
`computed_en` dodatkowo zapisuje koniec obliczony, zanim zastosuje się regułę
zwrócenia źródłowego End. `joints` obejmuje wszystkie wewnętrzne styki osi.
`station_gaps` zawiera dokładne różnice tekstowych pikietażów w Decimal.

Pikietaż i współrzędne: metry, kierunki E,N: bezwymiarowe jednostkowe,
dodatnia normalna w lewo. Testy syntetyczne: XY 1e-11 m i kierunki 1e-14;
rzeczywiste: XY 1e-8 m, kierunki 2e-10, bez składnika względnego.
Historyczny punkt DK29 przy lokalnym s=100 m pochodzi z niezmienionego
wzorca etapu 2 i jest sprawdzany przy 1e-6 m. Tolerancje porównania
wzorców nie zmieniają progów walidacji wejścia ani dopasowania do styku.

## Odtworzenie i źródła lokalne

```powershell
.venv-obmiarownia/Scripts/python.exe -B tests/data/cross_sections/clothoids/generate_reference.py
```

Regeneracja wymaga obu oryginalnych plików lokalnych o hashach zapisanych
w skrypcie; najpierw sprawdza ich SHA-256, potem zapisuje wyłącznie
pliki we własnym katalogu. Nigdy nie zapisuje do `_DATA`.
Po świadomej regeneracji należy sprawdzić różnice i hash JSON przypięty
w `tests/test_alignment_clothoids.py`. Nie jest to część uruchamiania testów.

Testy na pełnym lokalnym DK29/DP1163F są dodatkowymi przypadkami:
brak źródła to jawny skip, inny hash to błąd. Portable DP1163F i mały fragment
DK29 działają bez źródeł lokalnych. Szczegóły zakresu importera, sposobu
wykorzystania PI i ograniczeń numerycznych: [KLOTOIDY.md](../../../../docs/KLOTOIDY.md).
