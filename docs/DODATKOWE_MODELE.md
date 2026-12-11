# Dodatkowe modele i same przekroje

W panelu **Przekroje poprzeczne** sekcja **Dodatkowe modele** jest domyślnie
zwinięta. Można dodawać powierzchnie LandXML przed obliczeniami lub do gotowego
wyniku. W pliku wielopowierzchniowym wybiera się TIN. Checkbox steruje widocznością,
przycisk koloru otwiera dialog Tkintera, nazwę zatwierdza Enter, a × usuwa model.
Pełna nazwa i źródło są w podpowiedziach; komunikaty profili są w Diagnostyce.
Zwinięcie listy nie zmienia widoczności. Lista i legenda mają ograniczoną wysokość
oraz przewijanie, aby zachować dostęp do parametrów i miejsce na wykres.

## Dwa działania

* **Sprawdź dane**, następnie **Oblicz roboty ziemne**: dotychczasowe obliczenia
  pomiaru i odniesienia. Dodatkowe profile powstają osobno, w rzeczywistych
  płaszczyznach pobrania (również po istniejącym przesunięciu pobrania).
  Ich zakres ogranicza skrajny domiar gotowego profilu pomiaru. Jeśli nie ma
  tego zakresu, nie powstaje dodatkowa linia. Dodanie modelu do gotowego wyniku
  uruchamia tylko jego przecięcia, bez ponownego porównania powierzchni/objętości.
* **Generuj same przekroje**: wymaga osi i co najmniej jednej poprawnej
  powierzchni dodatkowej. Nie wymaga pomiaru ani odniesienia i nie wywołuje
  porównania profili, szukania zastępczego pobrania ani obliczeń robót ziemnych.
  Tabela pokazuje kilometraż i dostępność profili; pola, objętości i bilans nie
  istnieją w tym wyniku. Raporty robót ziemnych PDF/XLSX są wyłączone.

Zakres kilometrażu (**Cała oś** / **Wskazany zakres od–do**) i szerokość
(**Pełny zasięg modeli** / **Lewa i prawa granica od osi**) są niezależne.
Granice wpisuje się jako nieujemne odległości od osi, np. lewa `15`,
prawa `10` daje domiary od −15 do +10 m. Wpisanie granic automatycznie
włącza ograniczenie szerokości; wyczyszczenie obu pól przywraca pełny zasięg.
Dotychczasowe sposoby pikietowania, krok i punkty charakterystyczne pozostają.
W samych przekrojach każdy model ma własny pełny zasięg. W robotach ziemnych
modele dodatkowe nie rozszerzają zakresu pomiaru ani obliczeń. Braki pokrycia
pozostają przerwami; nie stosuje się ekstrapolacji ani mostkowania luk.

Numer modelu jest trwały w projekcie. Usuwanie go nie zwalnia numeru; po 99
następuje 100. Paleta dziesięciu wskazanych kolorów powtarza się niezależnie od
usuwania i edycji. Legenda identyfikuje model numerem i nazwą.

## Zapis i aktualność

Kontener ZIP `.obmiar` pozostaje w wersji 1. Rozszerzenie dotyczy jawnie
wersjonowanego modelu snapshotu (wersja 2), z zamkniętą listą rekordów JSON:

* `snapshot`: roboty ziemne, oryginalne rekordy obliczeń oraz dodatkowe modele;
* `profiles_snapshot`: samodzielny zestaw ramek i profili, bez tabeli, pól,
  podstawowych modeli, reguł obliczania objętości i fikcyjnych wartości zero.

Oba warianty przechowują ustawienia, selektory powierzchni i fingerprinty XML,
numery/nazwy/kolory/widoczność modeli, licznik następnego numeru oraz fragmenty
geometrii i osobną diagnostykę. Starsze snapshoty wersji 1 są odczytywane bez
przeliczenia i bez dopisywania modeli. Zapis niezmienionego starego modelu
zachowuje jego dawny schemat. Nowsze nieobsługiwane wersje nadal blokują odczyt
oraz nadpisanie. Poprzednie wydania aplikacji nie otworzą nowych snapshotów.

Bez XML można oglądać i eksportować zapisaną geometrię. Opcja **Dołącz dane
źródłowe** obejmuje również dodatkowe XML, z istniejącą kontrolą fingerprintów
i deduplikacją bajtów. Samo otwarcie projektu nie parsuje TIN. Zmiany wyglądu
modeli oznaczają niezapisany projekt i nie wymagają obliczenia robót ziemnych.

Zmiana osi, parametrów lub źródeł podstawowych unieważnia bieżący widok i
blokuje zapis nieaktualnego wyniku, zgodnie z dotychczasową polityką aplikacji.
Po ponownym generowaniu/obliczeniu dodatkowe modele są przecinane od nowa.
Brak albo zmiana ich źródła daje osobny komunikat i brak nowej geometrii;
stare linie nie są przenoszone do nowego wyniku. Ponowne generowanie wymaga
zgodnych zewnętrznych XML; automatyczne przeliczanie z dołączonych XML nie jest
podłączone (tak samo jak dla podstawowych źródeł). Przed pierwszym wygenerowaniem
wyniku projekt pozostaje niezapisanym formularzem, zgodnie z istniejącą polityką.

DXF 2007 zachowuje konwencje identyfikatora przekroju i współrzędnych 2D/3D.
Widoczne modele trafiają na warstwy `<ID>_dodatkowy_model_<numer>`, z kolorem
True Color. Ciągłe fragmenty tworzą polilinie, a luki i kontakty punktowe
pozostają rozdzielone.
Eksport samych profili ma własne opisy/ramki i nie tworzy warstw wykopu/nasypu.
Eksport zapisanych robót ziemnych również działa bez XML; odtwarza parametry
zapisanej osi, stosując dotychczasową aproksymację łuków i klotoid.

## Import dodatków — wariant A

`landxml.load_optional` jest odrębną ścieżką dla modeli dodatkowych. Pomija
wyłącznie trójkąty z **dokładnie zerowym** iloczynem XY w float64. Zachowuje
wszystkie współrzędne punktów oraz kolejność i połączenia pozostałych trójkątów.
Nie przebudowuje siatki, nie ekstrapoluje ani nie wypełnia przerw.
Niezerowe trójkąty nadal podlegają dotychczasowemu progowi Mesh `1e-12`.
Pominięcie wszystkich użytecznych elementów, brak referencji, powielone ID,
NaN/Inf, niewłaściwy typ powierzchni i nieprawidłowe F pozostają błędami.

Pominięty element może być pionową ścianą poprawną w 3D. Dlatego komunikat
pod modelem zawiera liczbę pominiętych trójkątów i ostrzeżenie o pionowych
ścianach. Pełna podpowiedź oraz Diagnostyka zawierają do ośmiu przykładów:
oryginalny numer F, jego ID (jeśli występuje) i ID punktów. Informacja jest
dostępna już po dodaniu modelu, przed obliczeniami.

Komunikaty importu mają prefiks `[LandXML wariant A]` i są zapisywane w
istniejącym polu `AdditionalModel.messages` snapshotu v2. Pozostają po
generowaniu, nieudanej próbie ponownego odczytu XML i otwarciu `.obmiar` bez
źródeł. Nie dodano pól ani nowej wersji schematu; kontener pozostaje v1,
snapshoty dodatków v2. Starsze zapisane geometrie pozostają czytelne.
Walidator zapisanych dodatków uwzględnia dokładnie tę normalizację normalnej
ramki, którą wykonuje `intersect_tin`; nie wymusza równości surowego wektora
z jego wersją po usunięciu reszty numerycznej długości jednostkowej.

Pomiar i odniesienie do robót ziemnych nadal używają **ścisłego** `landxml.load`.
Nie zmieniono tolerancji wysokości ani reguł wyboru powierzchni. Udany import
wariantu A nie potwierdza jednoznaczności profilu: konflikty wysokości,
nakładanie powierzchni i inne błędy są nadal zgłaszane przy jego wyznaczaniu.
Aktualny wariant A zachowuje jednoznaczne części profilu, wycinając zakresy
konfliktów wysokości, zgodnie z opisem poniżej.
Pełne przekroje pionowych ścian i przewieszek wymagają odrębnej obsługi siatki 3D.

## Ciągłe polilinie i legenda DXF

W obu wariantach wyników każdy ciągły fragment dodatkowego profilu jest
zapisywany jako jedna LWPOLYLINE w 2D lub POLYLINE 3D. Łączenie wymaga tego
samego `ProfileFragment` i dokładnie równych końców `(t,H)`. Nie używa
tolerancji ani upraszczania punktów. Nawet reszta wysokości dopuszczona przez
silnik nie jest zastępowana nowym połączeniem. Kontakty punktowe pozostają POINT.
Próba 38 odcinków daje jedną polilinię z 39 wierzchołkami.

Legenda zawiera numer, nazwę oraz próbkę linii z True Color modelu.
Uwzględnia tylko widoczne modele z eksportowaną geometrią danego przekroju;
warstwy i ich dotychczasowe zasady widoczności pozostają bez zmian. Długie
nazwy są łamane na wiersze. Wysokość ramki 2D i położenie kolejnego przekroju
uwzględniają całą legendę; odstęp między ramkami pozostaje 10 m. Legenda w 3D
leży w rzeczywistej płaszczyźnie przekroju, nad profilami; etykiety mają
kierunek normalnej i odpowiednią płaszczyznę tekstu. Nie przesuwa geometrii ENH.

## Duże pliki i próba na danych rzeczywistych

Odczyt dodatku parsuje XML raz, łącząc katalog metadanych z odczytem TIN.
Typowy przepływ GUI nadal wcześniej czyta katalog wyboru powierzchni:
łącznie dwa parsowania zamiast dotychczasowych czterech. Pozostawiono oba
odczyty SHA-256, przed i po imporcie. Pliki z F przed P są obsługiwane przez
odroczenie sufiksu referencji do bufora do 1 MiB, a potem pliku tymczasowego.
Filtrowanie zerowych trójkątów i walidacja Mesh działają partiami po 65 536
elementów, bez budowania globalnej geometrii Shapely. Tablice TIN i mapa ID
nadal mieszczą się w pamięci — nie jest to pełny odczyt poza pamięcią.

Profile dodatków zachowują przerwy bez globalnej klasyfikacji ich topologii
(`classify_gaps=False`); nie powstaje kosztowna unia całego TIN tylko po to,
aby nazwać przerwę. Przecięcia i kontrole konfliktów wysokości pozostają aktywne.
Domyślna klasyfikacja luk modeli obliczeniowych nie została zmieniona.

Próba w `_DATA/real_test/2026.07` objęła **13 plików / 1,658 GB**. Wszystkie
wczytano, pomijając łącznie **405** elementów zgodnie z audytem. Pozostało
17 387 263 trójkątów; wszystkie 8 766 060 punktów zachowano. Czasy `read_mesh`
(z dwoma odczytami SHA-256, bez katalogu GUI) wyniosły **3,59–15,86 s** na plik.

Na identycznym poprawnym `_edit.xml` (920 547 punktów, 1 824 866 trójkątów)
zmierzono **26,20 s** dla odczytu ścisłego i **15,65 s** dla wariantu A.
To pojedynczy pomiar każdej ścieżki, z rozgrzaną pamięcią podręczną systemu,
z oboma hashami i bez generowania profili. Nie jest gwarancją wydajności dla
innych plików ani pomiarem szczytowej pamięci.

Dla `…01.xml` sprawdzono JD3: 55 przekrojów robót ziemnych, krok 25 m,
granice ±15 m. Uzyskano 54 profile dodatku; ostatni przekrój nie ma zakresu
pomiaru, więc zgodnie z dotychczasową regułą nie wyznacza się tam dodatku.
Obliczenia pozostały: wykop 1845,347813379556 m³, nasyp 10114,933946534471 m³.
Osobno wygenerowano trzy same przekroje 0/25/50 m. Oba wyniki zapisano jako
`.obmiar` i pary DXF w `output/optional_models_variant_a`. Jest to próba importu
wszystkich plików i wybranych przekrojów jednego modelu, nie pełna weryfikacja
topologii ani wszystkich osi/przekrojów całego zestawu.

Odtworzenie: `python -m tools.audit_optional_models`.
Liczby elementów, hashe i czasy są w `imports.jsonl`, `reader_timings.json`
i `real_profiles.json` we wskazanym katalogu wyników.

## Przypadek real4: brak dodatkowego profilu w km 6+760

Poniższy opis dokumentuje **stan przed wdrożeniem częściowych profili**.
Aktualne zachowanie i ponowną weryfikację opisuje następna sekcja.

Sprawdzono lokalny zestaw `_DATA/real4` z następującymi ustawieniami:

* oś `03_dr_krajowa_DK29(klasaGP)` z `DK_29_Model_osie.xml`, indeks 3;
* cała oś 0–11383,211158367169 m, krok **20 m**, pełne kilometraże,
  bez punktów charakterystycznych i bez dodatkowego ograniczenia szerokości;
* pomiar `P0515-GEP-I-D-308-1.xml`, odniesienie `D-odhumusowanie-W.xml`;
* dodatki `DK29_TOP.xml` oraz `2023-017-MNPT-20260703-05.xml`.

Powstało **571 przekrojów** i kompletna tabela robót ziemnych, bez problemów
obliczeń podstawowych. Pomiar występuje na **37 przekrojach od 6+160 do 6+880**.
Na pozostałych 534 nie ma zakresu pomiaru: `section_window` zwraca pusty zakres,
więc `sample_model` nie wyznacza dodatków. Nie dowodzi to braku danych dodatku
w tych miejscach. Przykładowe osobne próby ±30 m potwierdziły profil TOP
w 5+320 oraz profil MNPT w 7+100, mimo braku pomiaru podstawowego.

| Dodatek | Profile na 37 przekrojach z pomiarem | Pokrycie i braki |
|---|---:|---|
| `DK29_TOP.xml` | 37 | 34 pełne zakresy, 3 skrócone po prawej |
| `2023-017-MNPT-20260703-05.xml` | 36 | Pełne zakresy; cały profil niedostępny w 6+760 |

TOP importuje się bez pomijania elementów: 110 722 punkty i 209 913 trójkątów.
Jego trzy częściowe przekroje wynikają z rzeczywistego zasięgu TIN:

| Kilometraż | Prawy skraj pomiaru [m] | Prawy skraj TOP [m] | Brak szerokości [m] |
|---|---:|---:|---:|
| 6+380 | 10,408320 | 9,970527 | 0,437793 |
| 6+400 | 9,601893 | 6,080150 | 3,521743 |
| 6+440 | 9,448596 | 9,370110 | 0,078486 |

Dodatkowych profili nie ekstrapoluje się do granic pomiaru, więc te końcówki
pozostają puste. Kierunki lewo/prawo odnoszą się do wzrostu kilometrażu.

### Dlaczego MNPT nie pojawia się w 6+760

MNPT importuje się w wariancie A: zachowano 691 825 punktów i 1 370 271
trójkątów; pominięto 20 trójkątów o zerowym polu XY. Brak profilu w 6+760
jest osobnym problemem. Przy domiarze **−1,9444546649513597 m**, po lewej
stronie osi, nakładają się w rzucie XY trójkąty o różnych wysokościach.
Położenie konfliktu: **E=5509760,339843602; N=5769064,072845812**.

| F w źródłowym XML¹ | ID punktów | Pole XY [m²] | H w miejscu konfliktu [m], w przybliżeniu |
|---|---|---:|---:|
| 656323 | 299482, 299225, 299249 | 0,004053416196 | 87,687835 |
| 656444 | 299225, 299237, 299249 | 0,022572037298 | 87,687835 |
| 656500 | 299359, 299391, 299403 | 0,009483187459 | 88,367408 |

¹ Numer kolejnego elementu F, liczony od 1, nie atrybut `id` ani numer linii
pliku. Indeksy w komunikacie silnika `[656318, 656439, 656495]` są liczone od
0 w przefiltrowanej siatce; po pominięciu elementów nie odpowiadają bezpośrednio
numerom F w źródle.

Silnik zgłasza rozrzut **0,679572716462 m**, przy tolerancji zgodności
wysokości `1e-7 m`. Wszystkie trzy elementy mają dodatnie pola XY i częściowo
nakładające się rzuty. Nie jest to reszta numeryczna ani przypadek objęty
pomijaniem zerowych trójkątów. Sam XML nie określa, jaki fizyczny obiekt
spowodował tę wielowarstwową lub przewieszoną geometrię.

Obecny `intersect_tin` wymaga jednej jednoznacznej rzędnej dla domiaru.
Zgłasza `ProfileGeometryError`, a `sample_model` zapisuje `None` dla całego
dodatkowego profilu tego przekroju i zachowuje opis błędu. Dotyczy to również
pozostałych, potencjalnie poprawnych odcinków tego profilu: nie trafiają do
wykresu ani DXF. Pomiar podstawowy, odniesienie i profil TOP w 6+760 są poprawne.
Udany import modelu nie oznacza zatem, że każdy jego przekrój można przedstawić
jako funkcję `H(t)`.

Sprawdzenie objęło wszystkie 571 wygenerowanych przekrojów i obydwa dodatki
na wszystkich 37 przekrojach z zakresem pomiaru. Nie jest to kontrola wszystkich
możliwych płaszczyzn ani pełnej topologii modeli. Lokalny raport, pełne dane
i ilustracje są w ignorowanym przez Git `output/real4_analysis_20m`
(`raport.txt`, `analysis.json`, `coverage.png`, `conflict_6760.png`). Powyższe
ustalenia pozostają czytelne bez tych plików. Analiza nie zmieniała kodu ani XML.

Przypadek 6+760 jest punktem odniesienia dla przyszłej
[obsługi pełnego przecięcia siatki 3D](PELNY_PRZEKROJ_3D.md).

## Częściowe profile dodatków przy konflikcie wysokości

`intersect_optional_tin` korzysta z tych samych przecięć źródłowych trójkątów
co ścisłe `intersect_tin`, lecz inaczej składa wynik. Zmiana dotyczy wyłącznie
modeli dodatkowych. Pomiar, odniesienie, ich diagnostyka, pola, objętości i bilans
nadal korzystają z dotychczasowej ścisłej ścieżki. Zakresy dodatków na robotach
ziemnych nadal wynikają z istniejących przekrojów i zakresu pomiaru.

### Granice konfliktu

Algorytm dzieli domiar na komórki wyznaczone końcami odcinków przecięcia.
W każdej otwartej komórce zestaw aktywnych trójkątów jest stały, a wysokość
każdego odcinka jest funkcją liniową. Dla każdej pary wyznacza przedział,
w którym `abs(H_i(t) - H_j(t)) <= 1e-7 m`; granice wynikają z równań
`H_i(t) - H_j(t) = ±1e-7 m`. Część wspólna wszystkich tych przedziałów jest
jednoznaczna. Jej dopełnienie zostaje przerwą konfliktu.

Porównywane są liniowe różnice wysokości wyznaczone na końcach komórki,
aby podczas szukania granic nie odejmować wielokrotnie niezależnie zaokrąglanych
dużych rzędnych. Granice są doprecyzowywane do akceptowanych reprezentowalnych
wartości t, bez zwiększania tolerancji. Osobno sprawdzane są incydentne końce
i kontakty punktowe. Jeżeli tylko wspólny koniec jest sprzeczny, zachowane
odcinki kończą się na najbliższych wewnętrznych wartościach float64; nie powstaje
pionowe połączenie między ich różnymi rzędnymi. Zachowuje się także samodzielny
jednoznaczny kontakt punktowy, jeśli nie ma odcinka o dodatniej długości.

Sama wielokrotność trójkątów nie jest konfliktem, jeżeli wysokości mieszczą się
w tolerancji w całym zachowywanym zakresie. Reprezentanta wybiera się dopiero
po potwierdzeniu zgodności wszystkich aktywnych odcinków, według indeksu ściany.
W niejednoznacznym zakresie nie wybiera się żadnej powierzchni. Nie ma
ekstrapolacji, mostkowania, uśredniania ani automatycznej naprawy siatki.
Inne błędy, np. nierozróżnialna płaszczyzna trójkąta, nadal są zgłaszane;
ta poprawka nie jest ogólnym mechanizmem pomijania wszystkich błędów.

### Wynik, GUI, DXF i zapis

W istniejącym `TerrainProfile` używane są następujące konwencje:

| Pole | Znaczenie dla dodatków |
|---|---|
| `fragments`, `isolated_points` | Zachowana jednoznaczna geometria źródłowa |
| `gaps.kind = no_coverage` | Brak przeciętej powierzchni w zakresie |
| `gaps.kind = height_conflict` | Wyłączony zakres sprzecznych wysokości; również kontakt o zerowej szerokości |
| `status = partial_conflict` | Pozostała geometria, ale występują konflikty |
| `status = height_conflict` | Nie zachowano geometrii; dostępny profil jest niejednoznaczny |
| `status = no_intersection` | Brak przecięcia, bez konfliktu wysokości |

Końce zapisanej przerwy są granicami wyłączenia; na granicy tolerancji mogą
stanowić jednocześnie dozwolony koniec zachowanego fragmentu. Geometria nie
może przechodzić przez wnętrze konfliktu. Dotykające się zakresy konfliktu
łączą się tylko wtedy, gdy nie rozdziela ich zachowany punkt zgodności.

`ProfileNotice(code='height_conflict')` przechowuje zakres domiarów, indeksy
ścian w przefiltrowanym Mesh, rozrzut na granicach komórek oraz zastosowaną
tolerancję. `AdditionalModel.messages` dodaje numer/nazwę modelu i kilometraż.
Informacja o pominiętych pionowych trójkątach `[LandXML wariant A]` pozostaje
osobnym komunikatem importu.

Panel modeli pokazuje liczbę przekrojów z konfliktem. Legenda wykresu oznacza
profil niepełny albo cały profil objęty konfliktem; nie dodaje fikcyjnej linii.
Diagnostyka zawiera dokładne zakresy. Tabela samych przekrojów rozróżnia liczbę
dostępnych profili i występowanie konfliktu.

DXF 2D i 3D eksportują tylko zachowane fragmenty i kontakty, według istniejących
zasad dokładnego łączenia końców. Nie ma połączenia przez konflikt. XDATA
geometrii dodatku zawiera również `height_conflicts_m`. Całkowicie niejednoznaczny
profil nie tworzy polilinii ani punktów. Widoczność, warstwy i kolory zachowano.

Nie dodano pól ani typów rekordów JSON. Wykorzystano istniejące pola tekstowe
`status`, `kind`, rekordy `ProfileGap`/`ProfileNotice` oraz `messages`; kontener
pozostaje v1, snapshot dodatków v2. Nie trzeba migrować starszych projektów ani
odczytywać XML do odtworzenia geometrii i powodów niepełności. Kodek sprawdza
nowe zakresy konfliktów i odrzuca zapis, jeśli zachowana geometria przez nie
przechodzi. Ścisłe profile modeli podstawowych nie otrzymują nowych stanów.

### Weryfikacja na real4 po poprawce

Ponownie sprawdzono całą oś co 20 m: 571 przekrojów podstawowych, 37 z pomiarem
od 6+160 do 6+880. Dla obu dodatków wyznaczono wszystkie 37 profili.
**37 profili TOP i 36 profili MNPT bez konfliktów ma dokładnie te same końce
odcinków t,H co ścisłe wyznaczanie**. Pozostałe 534 przekroje nadal pomijają
dodatki z powodu braku zakresu pomiaru. Geometria i tabela wyniku podstawowego
pozostały bez zmian: wykop 901,4610363621567 m³, nasyp 12711,611838808454 m³
dla wskazanej całej osi i kroku 20 m.

MNPT w 6+760 ma teraz stan `partial_conflict` i dwa zachowane fragmenty:

| Fragment | Zakres domiarów [m] |
|---|---|
| Lewy | −10,61654069367936 do −1,9444546649513599 |
| Przerwa konfliktu | −1,9444546649513599 do −1,870073870398038 |
| Prawy | −1,870073870398038 do +12,529931900329622 |

Wyłączona szerokość wynosi około **0,074380795 m**, czyli **7,44 cm**.
Nie założono tych granic na podstawie wcześniejszego pojedynczego komunikatu:
wynikają ze wszystkich aktywnych przecięć na tym przekroju i tolerancji.
Taką samą przerwę potwierdzono w trybie samych przekrojów z szerokością ±15 m
na 6+740, 6+760 i 6+780. To próba tych danych, nie wszystkich możliwych modeli
ani wszystkich płaszczyzn przekroju.

Projekty kontrolne `.obmiar`, pary DXF i `verification.json` zapisano w
`output/real4_partial_conflicts`; odtworzenie: `python -m tools.audit_real4_conflicts`.
Zapis i odczyt bez parsowania źródeł oraz oba eksporty sprawdzono na trzech
przekrojach **6+740, 6+760, 6+780**. Granice tego krótkiego przebiegu nadal
podlegają dotychczasowemu próbkowaniu ±1 cm, więc przy zmianie zakresu trzeba
wyznaczać profile w rzeczywistych płaszczyznach pobrania. Pełny projekt 571
przekrojów przekroczył istniejący limit 128 MiB surowego snapshotu; limitu nie
zwiększano. Nie deklaruje się udanego zapisu pełnego takiego projektu.

Testy `tests/test_optional_conflicts.py` obejmują konflikty wewnętrzne, skrajne,
rozłączne, zgodne nakładanie, sąsiednie wartości float wokół tolerancji,
geometryczne granice, kontakty punktowe, stany bez geometrii, rzeczywiste luki,
wykres, DXF obu wariantów i odczyt `.obmiar` bez XML. Test GUI
`tools/gui_optional_import_smoke.py` sprawdza przerwę na wykresie, ostrzeżenia,
oba rodzaje wyników i otwarcie zapisanej geometrii bez XML. Obsługa pełnej
siatki 3D, pionowych ścian i wielu rzędnych nadal pozostaje poza zakresem.

Weryfikacja tej poprawki: **1024 passed, 1 skipped**, test GUI zaliczony,
`git diff --check` bez błędów. Nie tworzono commita ani nowego pliku EXE.

Do ręcznej kontroli CAD: otworzyć pary `6_760_earthworks_*.dxf` i
`6_760_profiles_*.dxf`, wybrać warstwę `6760_dodatkowy_model_02`, przybliżyć
domiary około −1,95…−1,86 m i sprawdzić, że nie ma polilinii łączącej oba brzegi.
W 3D ustawić widok w płaszczyźnie przekroju i sprawdzić ENH. W `.obmiar`
wybrać 6+760, porównać przerwę i Diagnostykę, a potem powtórzyć bez dostępnego
XML. Kontrolę wykonano programowo oraz na zrzucie okna; ręcznej kontroli w CAD
nie wykonano. Narzędzie Computer Use zgłaszało niedostępny kanał natywny.

## Kontrola wariantu A i ręczna kontrola CAD

Zestaw pytest: **1006 passed, 1 skipped**. Dodatkowe przypadki są w
`tests/test_optional_landxml.py` i `tests/test_optional_dxf.py`: import,
nieprawidłowe dane, zgodność starszych snapshotów, trwałość diagnostyki bez XML,
normalizacja normalnej ramki, 38 odcinków, najmniejsze reprezentowalne luki
i rozbieżności wysokości, legendy 18 modeli oraz odstępy ramek w obu wynikach.
Test `tools/gui_optional_import_smoke.py` sprawdza widoczne ostrzeżenie przed
obliczeniami, wykres, eksporty oraz ponowne otwarcie projektu bez XML.

`tools/render_optional_dxf_review.py` tworzy syntetyczne przykłady i renderuje
rzeczywiste DXF przez ezdxf/Matplotlib do PNG. Sprawdzono rozmieszczenie próbek,
zawijanie nazw i brak kolizji także dla 18 modeli. Nie zastępuje to kontroli CAD.
Próba sterowania zainstalowanym DWG TrueView nie powiodła się: narzędzie
Computer Use nie połączyło się z natywnym kanałem (`os error 2`).

Do ręcznej kontroli w CAD:

1. Otwórz `output/optional_models_cad_review/earthworks_przekroje_2D.dxf`
   i odpowiednik `profiles_przekroje_2D.dxf`; wykonaj Zoom Extents.
2. Na warstwie `0000_dodatkowy_model_01` wybierz profil: to jeden obiekt
   LWPOLYLINE, 39 wierzchołków. W edytorze CAD sprawdź uchwyty/edycję całej linii.
3. Na `0000_dodatkowy_model_02` powinny być dwie osobne polilinie i luka.
   Model 03 jest ukryty, nie ma jego geometrii ani pozycji legendy.
4. Porównaj próbki, numer/nazwę i True Color modeli 01/02. Otwórz także
   `many_models_first_section.dxf`: 18 zawiniętych nazw mieści się w ramce.
5. Otwórz odpowiedniki `_profile_3D.dxf`. Ustaw widok prostopadły do płaszczyzny
   przekroju, aby widzieć jego geometrię i legendę; w rzucie XY pionowy tekst
   może być widoczny od krawędzi. Sprawdź POLYLINE 3D i położenie ENH.
6. W parach DXF z `output/optional_models_variant_a` sprawdź również rzeczywisty
   JD3 i odstępy ramek 2D kolejnych przekrojów.

## Weryfikacja

Testy funkcjonalne: `tests/test_additional_models.py` oraz pełny zestaw pytest.
Test GUI: `tools/gui_additional_models_smoke.py`, opcjonalnie `--inspect`.
Artefakty testu trafiają do ignorowanego `output/qa_additional_models`.
Test używa rzeczywistych widgetów i robotników, obu trybów, obu motywów,
modeli dodanych przed i po obliczeniu, zapisu/odczytu, DXF i raportów.

Do kontroli ręcznej: wybór TIN z wielopowierzchniowego XML, Enter przy zmianie
nazwy, zatwierdzenie/anulowanie systemowego wyboru koloru, długie podpowiedzi,
przewijanie listy/legendy przy wielu modelach, kompaktowe okno i skalowanie DPI.
Sprawdzić również pliki DXF w docelowym CAD, w tym True Color, położenie,
widoczność i luki. Automatyczny audyt ezdxf nie zastępuje otwarcia w CAD.

Pierwotna weryfikacja wdrożenia dodatków (Windows, Python 3.13.7): **955 passed, 1 skipped**
w pełnym zestawie; pominięcie dotyczy istniejącej pustej listy
`tests/data/validation.json`. Po końcowych korektach prezentacji: **72 passed**
w testach modeli, widoku, adaptera przekrojów i sesji projektu. `pip check`,
`compileall` oraz `git diff --check` zaliczone. Test GUI zakończył się `QA: OK`,
bez błędów callbacków; objął też wybór TIN z katalogu i rzeczywiste obliczenie
w module Różnica modeli, zachowane po przełączeniach.

Obejrzano wykresy obu wariantów w obu motywach; pokazane linie palety są
czytelne, więc palety nie zmieniono. Lista i legenda zostały sprawdzone
programowo na rzeczywistych widgetach (etykiety, widoczność, ograniczenie
wysokości), ale **nie wykonano wizualnej kontroli całego okna**. Narzędzie
Computer Use zgłaszało `native pipe is unavailable` / `os error 2`.
Wizualne sprawdzenie listy, legendy i natywnego dialogu koloru pozostaje
wśród powyższych testów ręcznych. Anulowanie wyboru koloru sprawdza test
jednostkowy; nie deklaruje się ręcznego użycia dialogu.
