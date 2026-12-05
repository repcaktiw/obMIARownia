# Poziomy CRS i kolejność osi

## Rozpoznawanie metadanych

Przed zmianą importer odczytywał LandXML jako `N E H` i zapisywał NumPy jako `E N H`. Wyszukiwał fragmenty EPSG w połączonym tekście metadanych; nie zachowywał ich oryginalnej treści. Analiza pokazywała wspólny komunikat o różnych lub nieznanych układach. Obliczenia opierały się wyłącznie na rzeczywistym XY.

Domyślna interpretacja `N E H` pozostaje bez zmian. `Mesh.crs` zawiera wyłącznie deklarację, `crs_metadata` zachowuje oryginalne atrybuty/treść i sprzeczne identyfikatory, `user_crs` jest osobnym wyborem użytkownika. Sugestie istnieją wyłącznie w `Analysis.spatial` i nigdy nie są wpisywane do `Mesh.crs`.

Rozpoznawane są dokładne `EPSG:2176`–`EPSG:2180`, jawne numery w atrybutach `epsgCode`/`epsg`, standardowe URN/URL OGC oraz poprawne WKT odpowiadające lokalnym definicjom PROJ. Nazwa „PL-2000 pas 5”, sam numer w opisie czy tekst zawierający „EPSG:2180 kopia” nie są jednoznaczną deklaracją. Niepełny WKT i sprzeczność identyfikatora z parametrami nie potwierdzają CRS. Dla WKT1 porównywana jest lokalna definicja w tym samym dialekcie, ponieważ konwersja WKT1 traci część informacji o osiach i operacji. Numery datum/jednostek zagnieżdżone w WKT nie są traktowane jak kod całego CRS.

Deklaracja powierzchni ma pierwszeństwo przed deklaracją ogólną pliku. Wielokrotne sprzeczne deklaracje w tym samym zakresie pozostają nieustalone. Oryginalny tekst można obejrzeć w analizie.

## Reguły diagnostyczne

- Definicje i prostokątne obszary stosowania pochodzą z bazy `proj.db` dołączonej do pyproj 3.7.2. Program obsługuje pięć kodów wskazanych powyżej. Pas PL-2000 wynika z pełnej wartości E: prefiks milionowy 5, 6, 7 albo 8. Sam prefiks nie wystarcza.
- Całe XY jest skanowane blokami po 65 536 punktów, bez kopiowania pełnego modelu. Do diagnostyki trafia równomierna próba najwyżej 2048 punktów i rzeczywiste punkty skrajne E/N: łącznie najwyżej 2052. Uwzględnia to również punkty nieużywane przez ściany; aplikacja osobno zgłasza ich liczbę.
- Wstępna obwiednia współrzędnych jest wyliczana z obszaru CRS przez PROJ, z zagęszczeniem krawędzi (`transform_bounds`, 21 punktów). Następnie próbka przechodzi odwrotne rzutowanie w obrębie macierzystego datum CRS. Nie wykonuje się transformacji modelu ani przejścia datum do WGS84.
- Sprawdzane są obie interpretacje zapisu NE/EN. Wiarygodność położenia opiera się na prostokącie obszaru stosowania. Bufor **0,25°** wokół niego jest jawną, umowną strefą ostrzegawczą, a nie granicą EPSG ani rozszerzeniem dopuszczalnego stosowania. Zachowuje kandydaturę blisko granicy pasa; w przybliżeniu odpowiada kilkunastu–kilkudziesięciu kilometrom zależnie od osi i szerokości geograficznej.
- Kandydat wymaga co najmniej **80% punktów próby** zgodnych z obwiednią i miękkim obszarem. To umowny filtr odporny na mniejszościowe wartości odstające, **nie procent pewności**. Interfejs podaje liczby sprawdzonych punktów, skrajne położenia i ostrzeżenia, bez statystycznej oceny pewności. Rozpiętość całych danych oraz obecność skrajnych punktów w próbie pomagają ujawnić odległe obserwacje.
- Jednostki inne niż metry wyłączają szacowanie; brak jednostki powoduje ostrzeżenie o założeniu metrów. Wartości pozostają nieprzeliczone.

Próbka może pominąć niektóre anomalie wewnątrz zakresu danych. Prostokąt EPSG nie jest dokładnym wielokątem granic państwa. Układ lokalny może przypadkowo mieć wartości podobne do państwowego CRS. Zgodność zakresów i położenia nie stanowi dowodu, a sugestia nie potwierdza georeferencji. Uzgodnienie XY nie sprawdza układu wysokościowego.

Źródła API: [CRS i area_of_use](https://pyproj4.github.io/pyproj/stable/api/crs/crs.html), [Transformer i always_xy](https://pyproj4.github.io/pyproj/stable/api/transformer.html), [wyłączenie sieci PROJ](https://pyproj4.github.io/pyproj/stable/api/network.html). LandXML zapisuje północ, wschód, wysokość; tę konwencję opisuje również [LandXML Mapping administracji geodezyjnej Singapuru](https://www.sla.gov.sg/qql/slot/u143/Newsroom/Circulars/Land-Survey/SGLX_Specification_1_4_0.pdf). Osie definicji GIS/WKT nie rozstrzygają kolejności liczb zapisanych w konkretnym pliku.

## Decyzje i obliczenia

W zakładce **Układy i osie** użytkownik wskazuje CRS lub pozostawia brak ręcznej deklaracji oraz wybiera domyślną albo jawną kolejność NE/EN osobno dla obu modeli. Wyniki rozpoznawania, uzasadnienia, sprzeczności i oryginalny tekst są w zakładce **Analiza**.

Ręczne wskazanie CRS współdzieli niezmienione tablice punktów i ścian. Zmiana osi jest jawnym przestawieniem E/N, z kopią współrzędnych dopiero na żądanie; wysokości pozostają identyczne. Obie zmiany usuwają poprzednią analizę, wynik i zgodę na ekstrapolację. Ponowna analiza zawsze sprawdza rzeczywistą geometrię i pokrycie. Brak pokrycia blokuje obliczenia jak dotąd; w pozostałych przypadkach pozostaje możliwość kontynuacji z ostrzeżeniami. Nowy kod nie zmienia całkowania objętości.

## Eksport i działanie offline

PDF klienta nie zawiera diagnostyki CRS. Standardowy `CoordinateSystem` w eksporcie jest używany wyłącznie dla deklaracji źródłowej. Ręczny wybór, kanoniczna kolejność zapisu NE, poprzednia interpretacja osi oraz oryginalne metadane trafiają do rozszerzenia `Surface/Feature` o kodzie `SaiyanPileSpatialReference` i właściwości `Property`. Po ponownym wczytaniu wybór użytkownika pozostaje odrębny od deklaracji. Inne programy mogą ignorować to rozszerzenie; nie należy oczekiwać od nich potwierdzenia ręcznego wyboru. Sugestie nie są eksportowane jako deklaracje.

Współrzędne są eksportowane w standardowej kolejności NE, również po jawnym przestawieniu osi wejściowych. Import własnego eksportu odtwarza te same wewnętrzne E/N/H. Kod rozpoznaje konflikty między standardową deklaracją i zachowaną deklaracją źródłową, zamiast ukrywać je rozszerzeniem.

Sieć PROJ jest wyłączana przed diagnostyką i parsowaniem CRS. Do rzutowania odwrotnego nie są potrzebne pobierane siatki transformacyjne. PyInstaller zbiera dane pyproj (`proj.db`, konfigurację i informacje licencyjne), metadane pakietu i DLL; standardowy hook pyproj zbiera też katalog `pyproj.libs`. Autotest EXE sprawdza, że baza faktycznie znajduje się w rozpakowanej paczce oraz że pięć kodów i obie kolejności można ocenić przy wyłączonej sieci.

## Weryfikacja

```powershell
.venv-obmiarownia/Scripts/python -m pytest -q
.venv-obmiarownia/Scripts/python tools/gui_crs_smoke.py
./build.ps1
Start-Process -FilePath ./dist/obMIARownia.exe -ArgumentList '--self-test output/selftest_crs_exe' -WindowStyle Hidden -Wait
Get-Content output/selftest_crs_exe/selftest.json
```

Testy obejmują znane lokalizacje Szczecina, Poznania, Warszawy, Białegostoku i Łodzi, oba zapisy osi, granice pasów, błędne i sprzeczne metadane, układy lokalne, wartości odstające, brak pokrycia, wybory użytkownika, eksport po przestawieniu osi, zachowanie geometrii/objętości oraz zabronione połączenia sieciowe. Test GUI sprawdza również unieważnianie wyników i ponowną ocenę pokrycia po każdej zmianie wyboru.

Kod `SaiyanPileSpatialReference` jest celowo zachowanym identyfikatorem formatu danych. obMIARownia odczytuje stare eksporty i nadal zapisuje ten kod; ręczny CRS nie zastępuje deklaracji źródłowej. Stały wzorzec zgodności: `tests/data/saiyanpile_legacy.xml`.
