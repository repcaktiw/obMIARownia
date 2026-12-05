# Architektura i decyzje techniczne

Bieżąca aplikacja to obMIARownia, niezależna kopia SaiyanPile. Przemianowanie, punkty wejścia i aktualne wyniki opisuje [PRZEMIANOWANIE.md](PRZEMIANOWANIE.md). Poniższa historia implementacji pochodzi z poprzednika.

## Stan początkowy i etapy

03.12.2026: repozytorium zawierało `_INFO/motyw_gui.png` oraz niesprawne środowisko `.venv` wskazujące Pythona 3.15. Brak kodu, plików LandXML i pomierzonych danych kontrolnych. Zachowano wzór oraz stare środowisko. Zbudowano niezależne `.venv313` na Pythonie 3.13.7.

1. Analiza i wybór narzędzi: Python, NumPy, Shapely/GEOS, CustomTkinter, Matplotlib Agg, ReportLab, defusedxml, PyInstaller. Bez sieci w aplikacji.
2. Odczyt strumieniowy i analiza modeli; triangulacja źródłowa pozostaje zachowana.
3. Wszystkie tryby i testy syntetyczne przed GUI.
4. Stan analizy niezależny od Tk i interfejs z kolejką pracy.
5. Statyczny rzut, raport PDF, strumieniowy zapis XML i testy ponownego odczytu.
6. Konfiguracja pojedynczego EXE oraz katalogowej dystrybucji; wyniki budowania i uruchomień opisane osobno w WALIDACJA.md.

## Granice modułów

`Mesh` to niemutowalne tablice float64 E/N/H i int64 indeksów ścian; metadane/nazwy przechowujemy osobno. Shapely polygonizuje wyłącznie istniejące trójkąty w XY. Geometria, unia, STRtree, gradienty i statystyki są obliczane leniwie. Metadane pliku i lista powierzchni nie powodują wczytania wszystkich siatek do pamięci. Silnik nie importuje GUI, Matplotlib ani eksportera PDF. Wypełnianie i ekstrapolacja zwracają nowe obiekty; źródłowe pozostają niezmienione.

`Options` opisuje geometrię analizy. `Analysis` zawiera przygotowane powierzchnie, ostrzeżenia, pokrycie, propozycję ekstrapolacji i eksportowalne modele. `calculate` wymaga analizy i osobnej zgody na ekstrapolację. `Result` zawiera liczby o pełnej precyzji i informacje interpretacyjne. `Workflow` ma licznik rewizji, odrzuca spóźnione analizy i unieważnia wyniki po zmianach.

GUI działa na jednym wątku Tk. Jeden worker wykonuje odczyt, analizę, całkowanie, rysowanie i eksport. Komunikacja wyłącznie przez kolejkę odczytywaną `after`; worker nie odwołuje się do widgetów. Dane wejściowe blokowane w czasie zadania, okno nadal obsługuje odrysowanie i przewijanie. Postęp jest nieoznaczony podczas operacji GEOS, oznaczony podczas partii całkowania. Przerwanie zadania i odzyskiwanie stanu po zamknięciu nie są zaimplementowane.

## LandXML

Odczyt `defusedxml.iterparse`: przestrzeń nazw odcinana z nazwy lokalnej, dzieci usuwane z rodzica po każdym zdarzeniu. DTD i encje zewnętrzne są odrzucane. Obsługujemy `Surface/Definition surfType="TIN"/Pnts/P` i `Faces/F`, dokładnie trzy współrzędne N E H oraz trzy referencje na trójkąt. W pamięci osie E i N są zamienione na standardowe X/Y; zapis przywraca N E H. Identyfikatory mogą być dowolnymi niepowtarzalnymi napisami; eksport nadaje nowe kolejne numery. Dwa przebiegi pozwalają odczytać także Faces przed Pnts bez trzymania tekstowych ścian. Osobny skan katalogu poprzedza wybór powierzchni. Znak `F i="1"`/`true` oznacza ścianę niewidoczną, pomijaną z jawnym licznikiem. Brak automatycznej triangulacji, interpretacji breaklines czy stosowania dodatkowych Boundaries wbrew liście aktywnych ścian: domenę definiują aktywne trójkąty. Powierzchnie Grid, punkty bez TIN i definicje z błędami są odrzucane.

Nieprawidłowe/niekompletne punkty, powielone ID, brakujące referencje, NaN/Inf, nie-trójkątne ściany, zdegenerowane XY (doubled area ≤ 1e-12 m²) blokują wczytanie. Nie pomijamy ich po cichu. Nakładanie ścian z tolerancją max(1e-8 m², 1e-10 pola) blokuje analizę, podobnie różne Z w identycznym XY (>1e-7 m). Dodatkowe węzły typu T wymagają kontroli zgodności wysokości na stykach do 1e-6 m; zgodne są dopuszczane z ostrzeżeniem. Te tolerancje są numeryczne, nie geodezyjne. Znaczenie bardzo małych elementów wymaga walidacji na danych źródłowych.

Metry są założeniem obliczeń. Brak jednostek, jednostki inne niż metry, mieszane jednostki XY/Z i różnice między modelami generują ostrzeżenia; nie następuje przeliczanie. Deklarację EPSG:2176–2180 rozpoznajemy przy jednoznacznym kodzie w CoordinateSystem albo poprawnym WKT równoważnym lokalnej definicji PROJ. Osobna, niepotwierdzona sugestia wynika z wartości XY i oceny obu kolejności osi. Ręczny wybór jest odrębną deklaracją użytkownika i nie zmienia współrzędnych. Jawne przestawienie osi wymaga ponownej analizy. Brak informacji jest odróżniony od rozpoznanej różnicy układów; o dopuszczalności A nadal decyduje faktyczne pokrycie. Nie ma transformacji CRS ani wysokości. Reguły offline, progi diagnostyczne, eksport rozszerzeń i ograniczenia: [CRS.md](CRS.md).

Zapis LandXML 1.2 jest strumieniowy, 17 cyfr znaczących, XML escaping nazw, ciągłe ID, źródłowa łączność ścian i utworzone ściany. Uzupełnienia w opisie Surface; opis jest zachowany także po odczycie. Eksport zachowuje rozpoznane metadane długości: meter, millimeter, centimeter, kilometer, foot, USSurveyFoot, inch, mile i odrębne jednostki wysokości. Przy nieznanych jednostkach stosuje robocze założenie metrów, bez przeliczenia liczb, i zapisuje jawne ostrzeżenie w opisie powierzchni. Przy takich źródłach weryfikacja jednostek przed przekazaniem eksportu do innego programu pozostaje konieczna. Eksportowane są pojedyncze wybrane powierzchnie, więc różne układy nie trafiają pod wspólną deklarację. Test roundtrip weryfikuje punkty, łączność, jednostki i domenę; nie jest to walidacja XSD ani certyfikacja zgodności każdego programu CAD. Nie udało się uzyskać oficjalnego XSD przez dostępne narzędzie przeglądania; zgodność z konkretnymi programami CAD należy jeszcze sprawdzić.

## Całkowanie

Dla dwóch TIN budujemy STRtree trójkątów odniesienia i odpytujemy partie 512 trójkątów góry. Dokładne przecięcia wypukłych trójkątów XY dają wypukłe wielokąty. Na każdym istnieje jedna płaszczyzna góry i jedna dołu. Różnicę ich wysokości przecinamy półpłaszczyznami `dz ≥ 0` oraz `dz ≤ 0`, rozcinając także krawędzie przecinające zero. Całka funkcji liniowej na trójkącie = pole XY × średnia wysokości w trzech wierzchołkach. Wielokąt dzielimy wachlarzowo; sumy objętości używają `math.fsum`. Analogicznie w B, ale bez nakładki siatek. Gradienty liczone względem lokalnego początku trójkąta minimalizują odejmowanie dużych wartości przy polskich współrzędnych. Nie stosujemy rastra, siatki próbkowania ani różnic wyłącznie w wierzchołkach góry.

Pominięcia raportujemy w dwóch kategoriach: istniejący obszar góry bez wymaganego odniesienia oraz dziury góry poza jej domeną. Nie sumujemy ich jako jedno pole modelu. Pole 3D to suma pełnych pól źródłowych/uzupełnionych trójkątów góry; wysokości min/max pochodzą tylko z używanych punktów.

Obszary przecięć ≤ 1e-14 m² są numerycznie pomijane. Bardzo źle uwarunkowane trójkąty, geometria bliska tolerancjom i duże stosunki zakresów mogą wymagać wcześniejszego uporządkowania. Obliczenia zmiennoprzecinkowe nie są arytmetyką dokładną, mimo analitycznej metody całkowania.

## Dziury i obwiednia

Suma XY aktywnych ścian zachowuje obrysy niewypukłe i rozłączne części. Wewnętrzne pierścienie to zamknięte dziury. Nie znamy intencji autora: mogą oznaczać brak pomiaru albo zamierzony obszar wyłączony. Dlatego wypełnienie zawsze wymaga checkboxa i kolejnej analizy. Przerw połączonych z zewnętrzem nie da się wiarygodnie odróżnić od prawdziwego obrysu; program o tym informuje.

Wypełnienie: constrained Delaunay triangulation (CDT) każdego pierścienia, z zachowaniem wszystkich jego krawędzi i wysokości wierzchołków, bez używania wnętrza. Dopisane trójkąty dają ciągły model kawałkami liniowy. Nie ma wygładzania ani rekonstrukcji brakującego pomiaru. To szacunek zależny od rozkładu punktów brzegu.

Tryb C: osobna CDT każdego zewnętrznego obrysu, wysokości tylko jego punktów. Nie używamy otoczki wypukłej ani punktów wewnątrz hałdy. Jeśli pozostawiono dziury, od gotowej powierzchni odniesienia odcinamy ich XY; wysokości nowych punktów wynikają z płaszczyzn odniesienia, nie z wysokich brzegów dziur w hałdzie. Przy niekoplanarnej obwiedni nie istnieje jedyne poprawne podłoże; wybór przekątnych CDT wpływa na szacunkowy wynik. Nie odwzorowuje to zakrytych form terenu. Długie wąskie trójkąty i silnie zróżnicowane wysokości brzegu mogą dawać mało realistyczne podłoże. Źródłowa góra pozostaje bez retriangulacji.

## Pokrycie i ekstrapolacja

Góra wyznacza dziedzinę. Zerowe pokrycie (w tolerancji pola) blokuje obliczenia i ekstrapolację. Częściowe zewnętrzne pokrycie w A wymaga zaakceptowania oszacowania po pokazaniu pola i procentu. Nie ma progu procentowego. Bez akceptacji nie uruchamiamy także obliczeń samej części wspólnej w tym przypadku. Osobny checkbox wypełnienia dziur dołu decyduje o wewnętrznych brakach; bez niego są wyłączane z obliczeń i nie są po cichu ekstrapolowane.

Brakujący obszar zewnętrzny: różnica góry i unii zewnętrznych powłok dołu. CDT zachowuje granice tego obszaru. Wysokości jego wierzchołków bierzemy z najbliższego odcinka obwiedni dołu, interpolując liniowo wzdłuż odcinka. Łączymy je płaskimi trójkątami. Zachowujemy istniejący dół, dodajemy tylko brakujące części. Na wspólnej granicy stosujemy wysokości dołu. To stabilne oszacowanie bez przedłużania stromych spadków; nie odtwarza ogólnego trendu terenu, a daleko od brzegu i przy konkurujących najbliższych odcinkach może być nierealistyczne. Wysokości pomiędzy węzłami ekstrapolacji wynikają z CDT, nie z ciągłego pola odległości do brzegu. Brak ograniczenia odległości/udziału to świadoma realizacja wymagania; decyzja należy do użytkownika. Niepowodzenie daje komunikat i przycisk zmiany na C, bez automatycznej zmiany trybu.

## Wydajność i prezentacja

Zużycie pamięci O(P+T) dla tablic i O(T) dla obiektów GEOS, unii i drzewa; dodatkowa pamięć zależy od liczby przecięć w partii. To nie jest silnik out-of-core. Nie buforujemy pełnej macierzy par ani pełnej listy wyników przecięć. Sumy są redukowane po partiach. Przy patologicznej siatce nawet 512 trójkątów może przecinać znaczną część drugiego TIN. Analiza unii/topologii i słownik identyfikatorów również mogą zużywać znaczącą pamięć. Brak deklaracji obsługi milionów ścian bez pomiarów. Dodatkowe ograniczenie: pojedynczy worker zapewnia responsywność, ale nie obliczenia równoległe CPU.

Od 04.12.2026 widok Agg rysuje wszystkie źródłowe trójkąty. Poprzedni wybór 20 000 ścian tworzył sztuczne przerwy i został usunięty. NumPy oblicza sztywny rzut ortograficzny wierzchołków do lokalnego układu kamery, a PolyCollection rysuje pełne trójkąty w kolejności od dalszych do bliższych (średnia głębokość). To metoda malarza, analogiczna do sortowania Poly3DCollection, bez z-bufora; przy skomplikowanych wzajemnych przesłonięciach mogą wystąpić błędy kolejności. Siatki źródłowej nie upraszczamy ani nie odtwarzamy z punktów. Gęste siatki mają wyłączone obrysy krawędzi i antyaliasing styków, co zapobiega cienkim szczelinom koloru tła pomiędzy pełnymi ścianami. Tło pozostaje widoczne w rzeczywistych dziurach. Zużycie pamięci nadal rośnie z liczbą ścian, ale pomijamy kosztowne struktury per trójkąt w module mplot3d. Obliczenia mają własne pełne dane.

Ortograficzna kamera 35,264°, obrót azymutu o 30°, proporcje rzeczywiste bez przewyższenia. Granice obrazu wyznaczane są z używanych wierzchołków po projekcji (nieużywane punkty nie zmniejszają podglądu). Legenda w metrach, niezależna skala viridis. Na PDF ten sam renderer i azymut, jasne tło, czcionka DejaVu z polskimi znakami, jednostronicowy układ A4 z pomiarem treści i odmową zapisu przy przepełnieniu. Szczegóły: [RAPORT_POMIAROWY.md](RAPORT_POMIAROWY.md). Pomiary i regresje: PODGLAD.md.

## Dobór rozwiązań i licencje

Sprawdzono dokumentację publiczną 03.12.2026. Pełne teksty licencji z zainstalowanych dystrybucji są dołączane przez spec do paczki (third_party i dist-info); dodatkowo GEOS jest dystrybuowany z bibliotekami Shapely. Przy dalszej dystrybucji należy zachować noty, warunki i obowiązki odpowiednich bibliotek; projekt nie otrzymuje przez to automatycznie własnej licencji.

| Biblioteka | Zastosowanie i licencja | Dokumentacja źródłowa |
|---|---|---|
| NumPy | tablice, algebra; BSD-3-Clause | https://numpy.org/doc/stable/license.html |
| Shapely 2.1.2 / GEOS | geometria, indeks STRtree, CDT; Shapely BSD-3-Clause, GEOS LGPL-2.1 | https://shapely.readthedocs.io/en/2.1.2/ ; https://libgeos.org/usage/download/ |
| CustomTkinter | GUI, MIT | https://github.com/TomSchimansky/CustomTkinter/blob/master/LICENSE |
| Matplotlib | statyczny renderer i czcionki; licencja Matplotlib (oparta na PSF), DejaVu własna licencja fontu | https://matplotlib.org/stable/project/license.html |
| ReportLab | PDF, BSD | https://github.com/MrBitBucket/reportlab-mirror/blob/master/LICENSE.txt |
| Pillow | obrazy, HPND | https://pillow.readthedocs.io/en/stable/about.html#license |
| defusedxml | bezpieczny parser, PSF | https://github.com/tiran/defusedxml |
| PyInstaller | pakowanie; GPL z wyjątkiem pozwalającym dystrybuować wygenerowane aplikacje na własnej licencji | https://pyinstaller.org/en/stable/license.html |

CDT wymaga Shapely ≥2.1 i GEOS ≥3.10; kontrola coverage używa GEOS ≥3.12. Koła przypiętej wersji zawierają odpowiedni GEOS. Dokumentacja metody: https://shapely.readthedocs.io/en/2.1.2/reference/shapely.constrained_delaunay_triangles.html oraz indeksu https://shapely.readthedocs.io/en/2.1.2/strtree.html .

Rozważono nieograniczoną Delaunay (nie gwarantuje zachowania niewypukłego obrysu), siatkę rastrową (przybliżenie zależne od rozdzielczości), SciPy i podłoże harmoniczne (dodatkowy wybór siatki/warunków i zależności), biblioteki Triangle (dodatkowe ograniczenia licencyjne). Wybrano CDT GEOS i model liniowy z obwiedni jako prostą, jawną metodę pierwszej wersji. Brak SciPy w runtime. Nie używamy komercyjnego modułu triangulacyjnego.

Oficjalny poradnik CustomTkinter rekomenduje `--onedir` i dołączenie danych: https://customtkinter.tomschimansky.com/documentation/packaging/ . Spec dołącza te dane także do wersji `onefile`, która rozpakowuje je przed uruchomieniem. Katalogowa wersja pozostaje dostępna do diagnostyki i obsługi wymiany zależności, istotnej przy dystrybucji komponentów LGPL. Samo zbudowanie EXE nie zastępuje przeglądu warunków dalszej dystrybucji.
