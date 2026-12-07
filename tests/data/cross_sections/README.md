# Wzorce przekrojów - zakończony etap 2

> Konwencja źródłowa wzorców ramek osi jest historyczna: dodatni domiar oznaczał
> lewą stronę osi. Oryginalnych JSON, XML, hashy ani generatora wzorców
> nie zmieniono. Bieżące API przyjmuje ujemny domiar w lewo i dodatni w prawo.
> Testy tych ramek odwracają normalną, mapują domiar `d=-t_źródłowe`, zakres
> `[a,b] -> [-b,-a]`, a punkty porządkują rosnąco; H, E/N, pola i objętości
> pozostają bez zmian. Szczegóły: [konwencja domiarów](../../../docs/DOMIARY.md).


`reference-values.json` jest zabezpieczoną, bajtowo identyczną kopią pełnego
pliku z katalogu tymczasowego etapu 2. Zawiera 18 przekrojów, 7 wariantów
objętości, dane liczbowe makiety, kontrole real1, sześć propozycji małych
fixture'ów, jednostki, tolerancje i 12 hashy źródeł (11 XML oraz XLSX).
To specyfikacja scenariuszy i wyników, nie implementacja modułu ani aktywny
zestaw pytest. Istniejącego `tests/data/validation.json` nie zmieniono.

SHA-256 zabezpieczonego JSON:
`4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455`.
W `_INFO/reference-values.json` znaleziono również identyczną lokalną kopię.
Pola `commit`, `repository_status_before_and_after` i `preserved_logo_sha256`
są historycznymi metadanymi etapu 2, nie opisem bieżącego drzewa Git.
Wartości Decimal zapisano jako tekst, aby nie tracić cyfr przy odczycie JSON.
Ścieżki źródeł są względne wobec głównego katalogu repozytorium; manifest
zachowuje oryginalne separatory ścieżek z Windows.

## Historyczne konwencje scenariuszy źródłowych

- M oznacza model pomiarowy, R model odniesienia. Są to założenia testów,
  a nie wnioski o przeznaczeniu plików z ich nazw.
- W JSON historycznie „cut/wykop” oznacza dodatnią część H_M - H_R,
  a „fill/nasyp” dodatnią część H_R - H_M. Te nazwy były odwrócone.
  Obecnie pomiar powyżej odniesienia to **nasyp**, poniżej **wykop**.
  Testy profili mapują stare kategorie przez `tests/reference_categories.py`.
  Korzystają z oryginalnych liczb i geometrii; nie regenerują wzorców.
  `workbook` pozostaje bez mapowania: to jawnie nazwane dane wejściowe tabeli.
- Współrzędne przekrojów zapisano jako E,N; w kontrolach real1 pola z sufiksem
  `N_E` zachowują jawnie opisaną kolejność źródłową. Nie potwierdzono CRS.
- Środek to C(s), jednostkowy wektor poprzeczny to n(s), a punkt przekroju
  to C(s) + t*n(s). Dodatnie t jest skierowane w lewo względem rosnącej pikiety.
- Obszary pomiędzy profilami domykamy na ich przecięciach lub pionowo na
  jawnych granicach t. Lista wierzchołków jest cykliczna: ostatni łączy się
  z pierwszym, również gdy nie powtórzono pierwszego punktu na końcu listy.
- Na załamaniu synt2 kierunek wynika z dwusiecznej jednostkowych stycznych;
  środek pochodzi z końca pierwszej prostej. Nie ustanawia to globalnej
  tolerancji scalania lekko rozbieżnych końców osi.
- Zamiana M/R przy niezmienionym zakresie zamienia wykop i nasyp. Takie
  przypadki opisano w etapie 2; JSON zawiera bezpośrednio podstawowe role.

**Objętości są wzorcami metody średnich pól wyłącznie dla podanych pikiet:**
V_i = (A_(i-1) + A_i)/2 * (s_i - s_(i-1)), osobno dla wykopu i nasypu.
Nie są dokładną całką objętości TIN ani niezależnym pomiarem terenowym.
Dodanie pikiety charakterystycznej może zmienić wynik. Liczymy z pełnej
precyzji, a nie z wartości zaokrąglonych do prezentacji.

## Źródła, role i zakresy

Wszystkie ścieżki w tej tabeli są względem katalogu głównego repozytorium.

| Klucze scenariuszy w JSON | Oś | M | R | Pikiety s [m] | Zakres t [m] |
|---|---|---|---|---|---|
| `synt1_flat_*`, `synt1_flat` | `_DATA/synt1/droga_Synt1.xml` | `_DATA/synt1/synt1_102.xml` | `_DATA/synt1/synt1_odniesienie.xml` | 0, 250, 500, 750 | -20 do 20 |
| `synt1_A_*`, `synt1_A` | `_DATA/synt1/droga_Synt1.xml` | `_DATA/synt1/synt1_modelA.xml` | `_DATA/synt1/synt1_odniesienie.xml` | 0, 250, 500, 750 | -200 do 200 |
| `synt1_V_*`, `synt1_V` | `_DATA/synt1/droga_Synt1.xml` | `_DATA/synt1/synt1_modelV.xml` | `_DATA/synt1/synt1_odniesienie.xml` | 0, 250, 500, 750 | -200 do 200 |
| `synt2_fixed_*` | `_DATA/synt2/droga_synt2.xml` | `_DATA/synt2/synt2_A.xml` | `_DATA/synt2/synt2_B.xml` | 50, 100.318563, 150 | -20 do 20 |
| `synt2_full_*` | `_DATA/synt2/droga_synt2.xml` | `_DATA/synt2/synt2_A.xml` | `_DATA/synt2/synt2_B.xml` | 50, 100.318563, 150 | Pełne wspólne pokrycie obu TIN-ów na danej linii |

Warianty `without_bend` korzystają tylko z pikiet 50 i 150. Warianty
`with_bend` dodają 100.318563. Są to jawne listy testowe; nie rozstrzygają
kotwiczenia regularnego kroku ani reguł dodawania końców analizowanego odcinka.
Dokładne granice `full` są w `sections.*.range`: około +/-40 m na prostych
oraz -41.616308431 do 41.616308519 m na dwusiecznej. W tych scenariuszach
nie ekstrapolowano modeli. Wskazane zakresy synt1 mają pokrycie obu modeli.

`workbook` pochodzi z arkusza `Roboty ziemne`, komórek B11:I22 w
`_INFO/Makieta_roboty_ziemne.xlsx`. Zawiera 11 pikiet od 0 do 250 m co 25 m,
pola, 10 odcinków i sumy. Wariant `uneven_three_rows` wykorzystuje pierwsze
trzy pary pól, ale testowo zmienia pikiety na 0,10,40 m; nie jest modyfikacją
arkusza źródłowego. Pierwszy wiersz nie ma odległości, średnich ani objętości
odcinkowych (`null`), ponieważ nie istnieje poprzedni przekrój.

`real1` obejmuje `_DATA/real1/DK29.xml`, `D-98-0.xml` i
`D-odhumusowanie.xml` w manifeście źródeł. Kontrole osi i profili nie wymagają
przypisywania ról M/R. Para M=D-98-0, R=D-odhumusowanie oraz jej zamiana
były propozycjami przyszłych testów lokalnych, nie zatwierdzonymi dodatnimi
wzorcami objętości; JSON nie zawiera dla nich objętości.

## Jednostki i dokładność

Pikietaż, domiary, współrzędne i wysokości: m; pola: m²; objętości: m³.
Kierunki przekrojów są wektorami jednostkowymi E,N; kąty w kontrolach real1
mają jawne jednostki w nazwach pól, np. `heading_radians`.

| Wielkość | Proponowana tolerancja bezwzględna scenariuszy |
|---|---:|
| XY przekrojów syntetycznych | 0.000001 m |
| H | 0.0000001 m |
| Pole | 0.0001 m² |
| Objętość | 0.01 m³ |

Dla kontroli położenia rzeczywistego łuku i klotoidy z zaokrąglonych
parametrów XML etap 2 proponował 0.00001 m. To osobne tolerancje kontroli
numerycznej, nie reguły naprawy, scalania punktów ani dokładność geodezyjna.
Dokładne wartości zapisano z precyzją Decimal 60; prezentacja może mieć sześć
miejsc po przecinku. Nie wymaga się zgodności implementacji float64 do 60 cyfr.

## Niezależne wyznaczenie i powtórna kontrola

Źródłowe współrzędne i łączność TIN odczytano bez importowania aplikacji.
Przecięcia płaszczyzn przekrojów z krawędziami trójkątów i wysokości policzono
liniowo, następnie dodano przecięcia profili. Pola policzono cyklicznym
wzorem Gaussa i sprawdzono trapezami. Wysokości kontrolowano oddzielnie
współrzędnymi barycentrycznymi. Wzorce łuku wynikają z geometrii okręgu,
a pierwszej klotoidy z całkowania cos/sin kierunku zmiennego z kwadratem
długości. Dla ParaCurve zabezpieczono strukturę wejściową, bez kompletnego
wzorca obliczeniowego wszystkich łuków pionowych.

Podczas zabezpieczania etapu 2 ponownie uruchomiono tymczasowy, niezależny
skrypt geometryczny na plikach XML. Uzyskano dokładnie te same dane 18
przekrojów, ramy osi i 7 wariantów objętości. Skrypt nie importował
`obmiarownia`; nie został dodany jako kod aplikacji ani testów.
Dodatkowo przeliczono pola z zapisanych wierzchołków, objętości z pól
i rozstawu oraz rachunki z odczytanych komórek XLSX. Wszystkie 12 hashy
źródeł zgadzało się z manifestem. Nie znaleziono rozbieżności względem
podsumowania etapu 2 przy prezentacji do sześciu miejsc.

Poniższa tabela zachowuje **historyczne kategorie źródłowe** etapu 2.
Dla synt1/synt2 przy aktualnej interpretacji zamień kolumny. Dwa wiersze
makiety pozostają bez zamiany; ich pola są już jawnie nazwane.

| Scenariusz | Wykop źródłowy [m³] | Nasyp źródłowy [m³] |
|---|---:|---:|
| S1-F | 90000.000000 | 0 |
| S1-A | 1214859.202450 | 48637.078471 |
| S1-V | 133734.511399 | 365319.408445 |
| S2 fixed bez załamania | 0 | 2133.333333 |
| S2 fixed z załamaniem | 0 | 2102.681156 |
| S2 full bez załamania | 0 | 8000.000000 |
| S2 full z załamaniem | 0 | 8161.630848 |
| Makieta, krok 25 m | 10800 | 7150 |
| Pierwsze trzy pary pól makiety, pikiety 0,10,40 | 1890 | 485 |

Kontrola pola S1-F: 40*3=120 m² na każdym przekroju; 120*750=90000 m³.
Przy s=500 m S1-A ma pola 1568.631796/70.293463 m², a S1-V
209.648378/481.092122 m² (wykop/nasyp).

## Co już jest samowystarczalne, a co wymaga danych lokalnych

- JSON wystarcza do kontroli rachunku objętości, pól zapisanych wielokątów,
  danych tabelarycznych makiety, pierwszego wiersza i nierównego rozstawu.
  W takich przyszłych testach nie będzie potrzebny Excel ani lokalny XLSX.
- Ponowne wyznaczenie przecięć TIN, punktów i pól S1/S2 z geometrii wymaga
  obecnie odpowiednich plików `_DATA`. Wartości pośrednie i numery ścian
  zapisano, lecz pełnych siatek źródłowych nie skopiowano do tego katalogu.
- Testy pełnej osi real1, wszystkich profili, błędnego modelu oraz wydajności
  wymagają pełnego lokalnego `_DATA/real1`. Brak plików lub zmiana SHA-256
  musi być jawnie zgłoszona; nie oznacza zaliczenia testu.
- Bieżące 19 ścian poniżej progu w float64 oraz 18 przy rachunku Decimal
  to różne, jawnie opisane kontrole. Nie wolno zastąpić nimi pełnej walidacji.
  Pozostaje niezależnie potwierdzony konflikt wysokości około 0.002401445512 m
  w punkcie 21329. Odsianie samych ścian zdegenerowanych nie naprawia modelu.

Docelowe małe, wersjonowane fixture'y (jeszcze ich nie utworzono):

1. Osiem niewielkich XML z synt1 i synt2, z manifestem hashy i bez zmiany
   współrzędnych, do testów geometrii niezależnych od katalogu `_DATA`.
2. Jawne pola i pikiety makiety, w tym 0,10,40; są już opisane w JSON,
   docelowo mogą stanowić osobny mały fixture bez całego XLSX.
3. Ręcznie określone siatki: pierścień z dziurą, przekrój przez wierzchołek
   i wspólną krawędź, wiele obszarów, równe modele, różne zasięgi i brak
   danych. Sekcja `proposed_small_fixtures` jest opisem, nie gotowymi plikami TIN.
4. Małe przypadki prostych, łuków i klotoid oraz osobne wzorce łuków pionowych.

Otwarte pozostają: domyślne role i znaki, zakresy i domknięcie, brak jednego
modelu, braki skrajne, wpływ zerowego przekroju na sąsiednie objętości,
kotwiczenie kroku i punkty charakterystyczne, scalanie bliskich pikiet,
wybór profilu oraz polityka błędnych danych. Wariantów warunkowych nie
należy zmieniać w obowiązujące reguły bez decyzji użytkownika.

## Lokalny projekt GUI

Znaleziono `_INFO/GUI/Projekt_GUI_Roboty_Ziemne.md` i dwie grafiki:

- `_INFO/GUI/obMIARownia_ plan i tabela robót ziemnych.png`;
- `_INFO/GUI/obMIARownia_ analiza przekroju terenu.png`.

Są ignorowane przez Git wraz z `_INFO`; ich treści i obrazów nie kopiowano
ani nie modyfikowano. Dokument jest projektem funkcjonalnym i zastrzega,
że grafiki nie są wzorcami obliczeniowymi ani gotowym API silnika.
Nie użyto widocznych na nich liczb do wyznaczania wyników.

Projekt GUI proponuje odcinek do następnej pikiety i pusty ostatni wiersz,
ale nakazuje zgodność z makietą, jeśli ta przewiduje inną konwencję.
Zabezpieczone wzorce stosują konwencję XLSX: od poprzedniej pikiety do
bieżącej, z pustymi wartościami odcinka w pierwszym wierszu. Integracja GUI
musi uwzględnić tę różnicę, aby nie przesunąć objętości o jeden wiersz.
GUI nie zaimplementowano.

Aktualną definicję i kontrolę niezmienności geometrii po zmianie kategorii
opisuje [KLASYFIKACJA_ROBOT_ZIEMNYCH.md](../../../docs/KLASYFIKACJA_ROBOT_ZIEMNYCH.md).

Wzorce źródłowe opisują przekroje w podanych nominalnych ramkach.
Nie zastępujemy ich wartościami z nowych ramek pobrania. Do surowej kontroli
używaj `intersect_tin` lub `run_earthworks(..., sampling_policy=None)`.
Domyślną regułę nowych profili zastępczych opisuje
[PROFILE_ZASTEPCZE.md](../../../docs/PROFILE_ZASTEPCZE.md).
