# Pełny przekrój siatki 3D — przyszły kierunek rozwoju

Status: **plan do przyszłej implementacji**. Ten dokument nie wprowadza
nowego trybu ani zmiany bieżących obliczeń. Punktem odniesienia jest
[analiza real4, km 6+760](DODATKOWE_MODELE.md#przypadek-real4-brak-dodatkowego-profilu-w-km-6760).

## Potrzeba i zakres

Użytkownik chce w przyszłości wyznaczać pełny przekrój modelu przestrzennego:
przecięcie źródłowych trójkątów z pionową płaszczyzną przekroju. Wynik może
zawierać kilka linii dla tego samego domiaru, odcinki pionowe, przewieszki,
rozłączne fragmenty oraz rozgałęzienia.

Obecny `TerrainProfile` opisuje profil o jednej wysokości dla danego domiaru.
Zapisanie jego geometrii jako POLYLINE 3D w DXF nie usuwa tego ograniczenia.
Aktualny wariant A zachowuje już jednoznaczne części i wycina tylko zakresy
konfliktu. Przyszły wariant B ma zachowywać również wycięte dziś gałęzie i ich
różne rzędne, zamiast wymagać pojedynczej wysokości.
Również wariant A importu nie jest pełną obsługą siatki 3D: pomija pionowe
trójkąty o zerowym polu XY, a następnie nadal wymaga jednoznacznego profilu.

Pierwszym zastosowaniem przyszłej obsługi mają być **modele dodatkowe do
podglądu i eksportu**. Wykorzystanie wielowarstwowego przekroju do pól i
objętości robót ziemnych wymagałoby osobnych zasad wskazania powierzchni oraz
obszarów. Nie wynika automatycznie z uzyskania geometrii przecięcia.

## Założenia do projektu implementacji

* Odczyt siatki musi dopuszczać trójkąty o zerowym polu XY, jeśli mają
  niezerowe pole w 3D. Obecnego `Mesh`, wymagającego dodatniego pola XY,
  nie należy osłabiać globalnie dla modeli obliczeniowych.
* Brakujące referencje, NaN/Inf i nieprawidłowa struktura pozostają błędami.
  Postępowanie z elementami faktycznie zdegenerowanymi w 3D wymaga jawnej
  reguły i diagnostyki; nie można utożsamiać ich z pionowymi ścianami.
* Przecięcie ma zachowywać wszystkie gałęzie i wysokości, bez automatycznego
  wyboru górnej lub dolnej powierzchni i bez podnoszenia tolerancji do wartości
  ukrywającej rzeczywiste różnice wysokości.
* Współrzędne wyniku to E,N,H oraz lokalne t,H w rzeczywistej płaszczyźnie
  pobrania. Geometria nie musi być funkcją `H(t)` ani rosnąć po t.
* Źródłowa siatka nie jest przebudowywana. Rzeczywiste luki, odrębne składowe
  i niepołączone powierzchnie pozostają rozdzielone.

### Reprezentacja i składanie linii

Potrzebna będzie reprezentacja odmienna od obecnego pojedynczego profilu:
zbiór odcinków, punktów i ich powiązań ze źródłowymi ścianami/krawędziami,
a następnie jawne polilinie lub graf przecięcia. Musi dopuszczać `Δt = 0`
przy `ΔH ≠ 0` oraz wiele rzędnych przy tym samym t. Nie należy wymuszać
ograniczeń `ProfileSpan`, które obecnie zakładają rosnący domiar.

Łączenie powinno wykorzystywać udokumentowaną tożsamość końców i źródłową
topologię. Samo pokrycie punktów w projekcji t,H nie dowodzi połączenia dwóch
powierzchni. Ewentualna polityka numerycznego utożsamiania punktów wymaga
oddzielnych kryteriów i testów; nie może scalać rzeczywistych przerw.
Przy rozgałęzieniach nie wolno arbitralnie wybierać jednej drogi przez graf.

### Przypadki wymagające decyzji przed wdrożeniem

Należy określić zachowanie dla płaszczyzny przechodzącej przez wierzchołek
lub krawędź, trójkątów współpłaszczyznowych z przekrojem, powielonych ścian
i krawędzi nienależących do regularnej siatki. Trójkąt leżący w płaszczyźnie
przekroju daje obszar, a nie pojedynczy odcinek. Trzeba ustalić sposób
przedstawiania jego brzegu i wspólnych krawędzi, bez wprowadzania sztucznych
linii triangulacji ani ukrytego wyboru jednej z nakładających się powierzchni.

Lokalna niejednoznaczność składania linii nie powinna bez informacji usuwać
całego przekroju. Projekt powinien określić, jak zachować poprawną geometrię
oraz oznaczyć elementy wymagające interpretacji. Nie oznacza to automatycznej
naprawy topologii źródłowego modelu.

## Integracja z aplikacją

Wykres ma pokazywać wszystkie uzyskane linie w układzie t,H, w tym odcinki
pionowe i wielokrotne rzędne. Eksport 2D i 3D powinien zachować tę samą
geometrię, granice fragmentów, numer/nazwę/kolor i widoczność modelu.
Ciągłe linie mają pozostać wygodne do edycji jako polilinie, bez mostków
przez luki i bez wymuszania jednej polilinii na rozgałęzionym grafie.

Trzeba jawnie określić szerokość i kilometraż nowego trybu. Dzisiejsze dodatki
na robotach ziemnych są ograniczone zakresem pomiaru; pełna geometria 3D
sama w sobie nie zmienia tej reguły ani nie oznacza wyznaczania dodatków
poza zakresem pomiaru podstawowego.

Nowa reprezentacja oraz jej diagnostyka muszą być zapisywane w `.obmiar`
i odtwarzane bez XML. Jeśli potrzebne będą nowe rekordy lub pola snapshotu,
wymagana będzie jawna wersja schematu zgodna z polityką zamkniętego formatu.
Starsze snapshoty v1/v2 i zapisane profile muszą pozostać czytelne bez
przeliczania. Otwarcie projektu nie może samoczynnie przekształcać wyniku
jednopoziomowego w nowy wynik przestrzenny. Numer wersji i migracje należy
ustalić przy projektowaniu rzeczywistego formatu, nie rezerwuje się ich tutaj.

## Duże modele

Przyszła implementacja powinna ograniczać liczbę badanych trójkątów przez
indeks przestrzenny lub przetwarzanie kandydatów partiami. Nie powinna budować
globalnej unii rzutów TIN tylko po to, aby wyznaczyć przekrój. Indeks musi
obejmować również pionowe i przewieszone ściany. Należy zmierzyć czas,
pamięć oraz koszty budowy/ponownego użycia indeksu na rzeczywistych dużych
plikach; obecne pomiary wariantu A nie przewidują wydajności nowego algorytmu.

## Przyszłe kryteria weryfikacji

1. Zwykła powierzchnia jednoznaczna: zgodność geometrii z obecnym profilem,
   bez zmiany pól i objętości dotychczasowych obliczeń.
2. Pionowa ściana o zerowym polu XY i niezerowym polu 3D: zachowana geometria
   przecięcia, zamiast pominięcia przez wariant A.
3. Dwa poziomy lub przewieszka: wszystkie linie przy wspólnym domiarze,
   bez automatycznego wyboru wysokości.
4. Real4, 6+760: zachowanie lokalnej geometrii z poziomami około
   H=87,687835 i H=88,367408 m przy t≈−1,944455 m. Różnica około 0,680 m
   nie może powodować ukrytego odrzucenia całego dodatku.
5. Rzeczywiste luki, styki, rozgałęzienia, wspólne krawędzie, powielone ściany
   i przypadki współpłaszczyznowe: zgodność z wcześniej ustaloną polityką,
   zachowana diagnostyka i brak wymyślonych połączeń.
6. Zapis/odczyt bez XML, oba rodzaje wyników aplikacji, widoczność i legenda,
   DXF 2D/3D oraz kontrola w CAD.
7. Pomiary na plikach z audytu i brak regresji w ścisłym imporcie oraz
   obliczeniach pomiaru/odniesienia.

Przy wdrażaniu należy przygotować mały, deterministyczny fixture odtwarzający
konflikt 6+760. Pełne lokalne modele z `_DATA` nie są przenośnym zamiennikiem
testów. Ostateczny algorytm, interfejs użytkownika i harmonogram pozostają
do ustalenia w osobnym zadaniu implementacyjnym.
