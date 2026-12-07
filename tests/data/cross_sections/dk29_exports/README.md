# DK29: zgodność trzech reprezentacji LandXML

> Konwencja źródłowa wzorców ramek osi jest historyczna: dodatni domiar oznaczał
> lewą stronę osi. Oryginalnych JSON, XML, hashy ani generatora wzorców
> nie zmieniono. Bieżące API przyjmuje ujemny domiar w lewo i dodatni w prawo.
> Testy tych ramek odwracają normalną, mapują domiar `d=-t_źródłowe`, zakres
> `[a,b] -> [-b,-a]`, a punkty porządkują rosnąco; H, E/N, pola i objętości
> pozostają bez zmian. Szczegóły: [konwencja domiarów](../../../../docs/DOMIARY.md).


## Zabezpieczony zakres audytu

Odnaleziono i odczytano cztery pliki audytu: `comparison.json`,
`diagnostics.csv`, `catalogue.csv`, `inventory.json`. Zawierały odpowiednio
wyniki porównania 13 767 pikiet, 565 komunikatów diagnostycznych, 43 wpisy
katalogu (1 + 41 + 1) i pełną inwentaryzację struktur wybranych osi.

`audit-summary.json` jest **zwięzłym wyciągiem**, nie kopią pełnego audytu.
Zachowuje SHA-256 i rozmiary czterech artefaktów, hashe trzech źródeł,
wersję kodu/interpretera, metodę, jednostki, progi, nazwy katalogowe,
strukturę geometrii/profili, liczby i maksima diagnostyki, obserwacje
kątowe oraz wybrane wyniki porównania. Zachowano wszystkie trzy pary,
ich maksima ogólne, maksima poza stykami i dla trzech rodzajów geometrii.
24 pikiety kontrolne zawierają 72 zapisane układy przekrojów.

Nie dodano `samples.csv` (około 6.4 MB), pełnej inwentaryzacji około
571 KB, pełnego CSV diagnostycznego ani oryginalnych XML `_DATA/osie`.
Po usunięciu katalogu tymczasowego z repozytorium da się odtworzyć
zabezpieczone kontrole i metodę, ale **nie cały pierwotny zapis audytu**.
Pierwotne pliki nie są potrzebne do uruchomienia małych testów.

Źródła, względem katalogu głównego projektu:

| Alias | Plik | Dokładna nazwa wybranej osi |
|---|---|---|
| inroads | `_DATA/osie/03_DK29_inroads.xml` | `03_DK29` |
| civil | `_DATA/osie/03_DK29_civil.xml` | `03_dr_krajowa_DK29(klasaGP)` |
| icon (Geo Professional) | `_DATA/osie/03_DK29_icon.xml` | `03_DK29` |

Pełne SHA-256 są w `sources.*.sha256`. Hash samego skrótu jest przypięty
w `tests/test_dk29_exports.py`. W `audit_artifacts` zapisano hashe oryginalnych
artefaktów, a nie nowych fixture'ów. Hashe fixture'ów są osobno w `fixtures`.
`.gitattributes` zachowuje bajty XML/JSON bez konwersji końców linii.

## Małe fixture'y

| Pliki | Rodzaj i cel |
|---|---|
| `inroads-mini.xml`, `civil-mini.xml`, `icon-mini.xml` | Syntetyczne ilustracje trzech formatów, nie dosłowne fragmenty tych eksportów |
| `joint-inroads.xml`, `joint-civil.xml`, `joint-icon.xml` | Oryginalne elementy Line 21 i 22 wybranych DK29 w minimalnych kontenerach |

Każda syntetyczna oś ma tę samą geometrię: prosta 10 m, ćwiartka koła
R=10 m, klotoida wyjściowa L=2 m, R=10→INF i prosta 5 m.
Geo Professional pomija length/crvType łuku; Civil pomija staStart
wszystkich segmentów i zawiera dwie dodatkowe osie oraz PI łuku poza osią.
Wersje namespace i jednostki kątowe odtwarzają różnice formatu.

Geometria ćwiartki jest analityczna. Klotoidę otrzymano przez skalowanie
1:100 i obrót o 90° niezależnej klotoidy `exit-ccw.xml` poprzedniego etapu
(L=200 m, R=1000 m, wzorce Decimal w `../clothoids`). Nie wyznaczono
oczekiwań kodem produkcyjnym podczas testu. Profile syntetyczne mają
celowo zredukowane, ilustracyjne PVI/ParaCurve i mylące nazwy: profil
o nazwie osi może zawierać dane odpowiadające profilowi rowu. Nie są
rzeczywistymi niweletami i nie określają automatycznie żadnej roli.

Fragmenty styku zachowują współrzędne, długości, atrybuty i jednostki
dwóch źródłowych prostych. Dodano kontener osi z początkiem pierwszej
z nich. Dla Civil początek wynika z sumy źródłowych długości poprzedzających
elementów, obliczonej w Decimal. Może różnić się o około 1 ULP od sumowania
float64 całej osi. Kontrole wybrano z bezpiecznym odstępem od samej granicy
1 µm, aby dokumentować klasyfikację, a nie przypadkowy efekt tej różnicy.

## Jednostki, metody i tolerancje

Pikietaż i współrzędne: metry; kolejność E,N; wektory jednostkowe;
dodatnia odchyłka poprzeczna w lewo. Kąty w JSON są w radianach.

W pierwotnym audycie zestawiono bez zaokrąglania siatkę 1 m, granice
i ćwiartki/środki elementów wszystkich trzech osi, środki różnic pikietażu
oraz punkty przed/za granicami o 1e-7, 1e-6, 1e-5, 0.001 i 0.01 m.
Kąt liczono przez atan2(cross, dot). Maksima są **maksimami próbki**,
nie udowodnionymi granicami błędu na ciągłej osi.

Zapisane układy i maksima są obserwacjami aktualnego API, a nie całkowicie
niezależnymi wzorcami geodezyjnymi. Oddzielny audyt Decimal sprawdził
423 punkty wewnętrzne inną implementacją rachunków, ale korzystał z tych
samych XML i konwencji geometrii. Zabezpieczono też jego podsumowanie
i wyniki dwóch wcześniejszych punktów kontrolnych etapu 2. Żadna z tych
kontroli nie zastępuje punktów wyeksportowanych bezpośrednio z CAD.

Kierunki fragmentów dwóch prostych i ich dwusieczne wyznaczono niezależnie
ze źródłowych współrzędnych: Decimal, 60 cyfr, normalizacja różnic końców,
potem normalizacja sumy obu wektorów. Są zapisane w `shifted_joint`.
Kontrole w tej samej pikiecie zachowują niezależnie wyznaczoną pozycję
na odpowiedniej prostej lub źródłowym końcu dochodzącym.

| Wielkość | Próg |
|---|---:|
| Walidacja importu XY/długości/pikietażu | 1e-4 m, bez zmiany |
| Dopasowanie do styku | 1e-6 m, bez zmiany |
| Maksimum scalania pikiet | 1e-6 m; nadal min z krok/4 i zakres/4 |
| Porównanie E/N z zapisanym układem | 1e-8 m |
| Porównanie jednostkowych wektorów z audytu | 2e-9, bezwymiarowo |
| Odtworzenie wartości różnicy XY pary w zapisanej pikiecie maksimum | 2e-9 m |
| Odtworzenie różnicy kąta pary | 2e-9 rad |

Tolerancje testowego porównania nie zmieniają progów importera. Testy
małych przypadków mają ponadto ściślejsze tolerancje analityczne.
Lokalne testy nie odtwarzają całej siatki 13 767 punktów: badają wszystkie
segmenty i granice, 24 zapisane pikiety oraz punkty pierwotnych maksimów.
Nie powinny być opisywane jako ponowny kompletny audyt ciągłej geometrii.

## Testy lokalne i brak danych

```powershell
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra tests/test_dk29_exports.py
```

Domyślny katalog pełnych źródeł to `_DATA/osie`. Testy wybierają oś po
**dokładnej nazwie**, po sprawdzeniu SHA-256 pliku. Zmienione bajty pod tą
samą nazwą powodują błąd przed parsowaniem XML. Brak pliku powoduje skip.
Sprawdzane są też wszystkie nazwy i kolejność katalogu Civil, nie tylko DK29.

Opcjonalna zmienna **wyłącznie testowa** `OBMIAROWNIA_DK29_DATA_DIR`
pozwala wskazać inny katalog tych samych trzech plików. Przy weryfikacji
braku danych uruchomiono pytest w procesie potomnym z tą zmienną wskazującą
nowy pusty katalog tymczasowy. Nie przenoszono ani nie zmieniano `_DATA`.
Wynik: 22 passed, 6 skipped (trzy źródła i trzy porównania par).

Ograniczenia i wyniki zgodności:
[ZGODNOSC_DK29.md](../../../../docs/ZGODNOSC_DK29.md).
