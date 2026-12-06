# Zgodność trzech eksportów osi DK29

## Potwierdzony zakres

Aktualny `list_alignments` i `load_alignment` prawidłowo odczytują wskazane
poziome osie trzech plików. Nie zmieniono zachowania importera, reprezentacji
geometrii ani tolerancji. Nowe testy nie ujawniły błędu wymagającego poprawki
kodu aplikacji. Nie wynika z tego zgodność wszystkich możliwych LandXML
z danego programu ani pełna obsługa wszystkich osi katalogu Civil.

| Eksport | Wybrana dokładna nazwa | Katalog | LandXML | Długość [m] |
|---|---|---:|---|---:|
| InRoads | `03_DK29` | 1 oś, indeks 0 | 1.0 | 11383.211163 |
| Civil 3D | `03_dr_krajowa_DK29(klasaGP)` | 41 osi, indeks 3 | 1.2 | 11383.211158367169 |
| Geo Professional | `03_DK29` | 1 oś, indeks 0 | 1.2 | 11383.211161 |

Każda DK29 ma początek 0 m i tę samą kolejność 47 elementów:
18 prostych, 16 łuków, 13 klotoid. Wszystkie deklarują metry.
Testy lokalne sprawdzają komplet nazw i kolejność katalogu Civil oraz
wybierają DK29 po nazwie, nie przez domyślne `index=0` ani częściowy prefiks.
Podobna nazwa osi lub profilu nie jest regułą wyboru.

## Różnice formatu zabezpieczone testami

- **InRoads:** jawne length i staStart wszystkich elementów, punkty N E H.
- **Civil:** jawne length, brak staStart wszystkich 47 segmentów; pikietaż
  jest wyznaczany z kolejności i długości, z `station_derived`. Punkty N E.
- **Geo Professional:** brak length we wszystkich 16 łukach; importer
  wyznacza R razy kąt skierowany między końcami, z `length_derived`
  i `length_source='coordinates'`. Nie używa długości cięciwy. Punkty N E.
- Wszystkie łuki mają Start/End/Center; Civil ma dodatkowo PI przy łukach.
  Wszystkie klotoidy mają Start/PI/End i spiType=clothoid. Występują
  wejścia INF→R i wyjścia R→INF, cw i ccw, bez potrzeby przybliżania geometrii.

Civil deklaruje `decimal degrees`, Geo Professional `radians`, a InRoads
nie deklaruje jednostek kątowych. Zbadane dir/dirStart/dirEnd Civil
odpowiadają kątom od E przeciwnie do wskazówek zegara w stopniach;
InRoads — azymutom od N zgodnie ze wskazówkami zegara w radianach.
Potwierdzono po 50 wartości. Przykład pierwszej prostej: odpowiednio
20.165269530876° oraz 1.218845979 rad. **Sama zmiana jednostki nie rozstrzyga
konwencji kierunku.** Obecny czytnik wyznacza kierunki z geometrii XY/PI,
a te atrybuty pozostawia metadanymi. Test nie utrwala założenia, że każda
przyszła wersja eksportu danego programu musi używać tej samej konwencji.

Pierwotny audyt zwrócił 193/197/175 komunikatów odpowiednio dla InRoads,
Civil i Geo Professional. Zawierają zaakceptowane różnice i pochodzenie
wyznaczonych pól, nie setki błędów importu. W skrócie zachowano liczby
i maksymalne różnice dla każdego kodu. Testy nie wymagają identycznej liczby
komunikatów o niezerowych resztach float na każdym systemie, ale wymagają
m.in. 16 wyznaczonych długości Geo Professional i 47 pikiet Civil.

## Ta sama pikieta a odpowiadający styk

Trzy minimalne fragmenty źródłowe dokumentują załamanie prostych:

| Eksport | Pikieta styku [m] |
|---|---:|
| InRoads | 6093.3033399 |
| Civil | około 6093.303338988266 |
| Geo Professional | 6093.303338 |

Przy tej samej liczbowo pikiecie klasyfikacja może się różnić:

| Pikieta [m] | InRoads | Civil | Geo Professional |
|---|---|---|---|
| 6093.3033379 | prosta dochodząca | prosta dochodząca | styk/dwusieczna |
| 6093.3033385 | prosta dochodząca | styk/dwusieczna | styk/dwusieczna |
| 6093.3033395 | styk/dwusieczna | styk/dwusieczna | prosta wychodząca |

To obecna semantyka: dopasowanie do źródłowych granic w odległości do 1 µm.
Na styku środek pochodzi z End elementu dochodzącego, a kierunek z
dwusiecznej. Poza dopasowaniem obowiązuje kierunek pojedynczego elementu.
Próg importu pozostaje 100 µm i nie rozszerza dopasowania do styku.

Dlatego porównanie w tej samej liczbowo pikiecie może dać około 1.799°
różnicy normalnych przy niemal identycznych współrzędnych. Osobne porównanie
**każdego odpowiadającego styku we własnej pikiecie** daje zgodne kierunki
dwusiecznych z dokładnością zaokrągleń źródeł. Testy rozróżniają oba przypadki
oraz kierunki 20 µm przed i za każdym stykiem. Niezależne oczekiwania kierunków
pochodzą z 60-cyfrowej normalizacji źródłowych prostych i ich sumy.
Nie podniesiono tolerancji, nie przesunięto punktów ani pikietażu.

## Zachowane wyniki porównania i ich ograniczenia

W audycie porównano 13 767 pikiet wspólnego zakresu
0–11383.211158367169 m: siatkę 1 m, wnętrza każdego elementu, granice,
ich otoczenie i środki rozbieżności pikietażu. Nie wystąpił błąd lokalizacji.
Nie zaokrąglano pikiet przed obliczeniami.

| Para | Maksimum różnicy XY w próbce | Pikieta [m] |
|---|---:|---:|
| InRoads–Civil | 5.810 µm | 11020.153709100001 |
| InRoads–Geo Professional | 4.100 µm | 11020.153709100001 |
| Civil–Geo Professional | 4.313 µm | 6667.847643 |

Największe różnice kątów, około 1.799°, występują w opisanym otoczeniu
załamania. Poza 1 cm od granic wszystkich eksportów maksimum próbki wynosi
około 3.122e-7 rad. Pełne zapisane maksima par i rodzajów geometrii,
24 pikiety kontrolne i wektory są w `audit-summary.json`.

**Wzajemna zgodność wyników jednego importera nie jest niezależnym dowodem
zgodności z projektem źródłowym.** Oddzielne obliczenia Decimal sprawdziły
423 punkty wewnętrzne inną implementacją wzorów, ale korzystały z tych
samych XML i zasad geometrii. Pozostaje potrzeba kontroli z programów
źródłowych: współrzędnych, jawnie opisanych stycznych/krzywizn, jednostek
i CRS w środkach łuków/klotoid, na końcach osi i po obu stronach załamania.
Próbkowane maksima nie są matematycznym ograniczeniem błędu na całej ciągłej osi.

## Profile, PI i przyszłe GUI

| Eksport | Profil | PVI | ParaCurve |
|---|---|---:|---:|
| InRoads | L_row_DK29 | 126 | 0 |
| InRoads | niweleta_DK29 | 13 | 30 |
| InRoads | P_row_DK29 | 113 | 0 |
| Civil | 03_DK_29_Niweleta | 10 | 30 |
| Civil | 03_DK_29_RowL | 127 | 15 |
| Civil | 03_DK_29_RowP | 145 | 19 |
| Geo Professional | 03_DK29 | 124 | 0 |

124 PVI Geo Professional odpowiadają liczbowo części InRoads L_row_DK29.
Po porównaniu do 6 miejsc dziesiętnych wszystkie 126 PVI L_row_DK29 występują
w Civil RowP, nie RowL. Są to obserwacje liczbowe, nie automatyczna deklaracja
ról ani równoważności profili. Różnią się dodatkowe PVI, obecność ParaCurve,
zakresy i długości krzywych. Dla 30 porównanych kolejno ParaCurve profili
nazwanych jako niweleta największa różnica length to około 0.000497898 m.

Importer przechowuje metadane; nie oblicza H(s), nie interpretuje geometrii
niwelety i nie wybiera jej po nazwie. Małe testy zachowują podobne i mylące
nazwy, a także dowodzą, że zmiana kolejności/nazw profili nie zmienia planu osi.

**Przypisanie pikiety do PI łuku poza osią pozostaje nierozstrzygnięte.**
PI pozostaje metadanymi; nie tworzymy w nim automatycznego przekroju.
Na klotoidzie Start→PI nadal definiuje styczną, bez przypisywania PI pikiety.

Przyszłe GUI powinno podsumowywać liczne ReadNotice czytelnie: oddzielać
pochodzenie wartości od reszt numerycznych i błędów blokujących, grupować
komunikaty według kodu, pokazywać liczbę, maksimum oraz lokalizację segmentu.
Nie należy utożsamiać length_derived/station_derived z uszkodzeniem danych
ani ukrywać różnic pod jedną etykietą „naprawiono”. Podsumowania GUI w tym
etapie nie implementowano, pełna diagnostyka API pozostaje dostępna.

## Testy i zabezpieczenie danych

Fixture'y i zwięzły wyciąg z audytu:
[`tests/data/cross_sections/dk29_exports`](../tests/data/cross_sections/dk29_exports/README.md).
Cztery oryginalne artefakty były dostępne i odczytane. Zachowano potrzebny
wyciąg wraz z hashami; nie skopiowano pełnej inwentaryzacji, CSV diagnostyki
ani dużej listy próbek. Nie dodano oryginalnych `_DATA/osie` do Git.

Testy pełnych XML mają oddzielną bramkę SHA-256 przed parsowaniem i wybór
osi po dokładnej nazwie. Inna zawartość pod tą samą nazwą pliku jest błędem;
brak źródła jest jawnym skipem. Małe fixture'y działają bez `_DATA`.

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra tests/test_dk29_exports.py
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
```

Python 3.13.7, istniejące środowisko bez instalowania pakietów:

- punkt odniesienia: 334 passed, 1 skipped;
- nowe testy przy dostępnych trzech lokalnych źródłach: 28 passed;
- pełna regresja: 362 passed, 1 skipped;
- nowe testy ze ścieżką lokalnych źródeł skierowaną do pustego katalogu:
  22 passed, 6 skipped. Nie przenoszono oryginalnych danych.

Jedyne pominięcie pełnej regresji dotyczy pustego validation.json hałd.
Nie zmieniono kodu importera ani tolerancji. Nie implementowano TIN,
rzędnych niwelety, pól, objętości, raportów, GUI ani nowych trybów CLI.
Nie tworzono commita, nie wykonywano push.
