> Archiwum weryfikacji SaiyanPile sprzed przemianowania. Nazwy EXE, ścieżki i wyniki poniżej opisują poprzednika, nie bieżącą obMIARownię. Aktualny raport: [PRZEMIANOWANIE.md](PRZEMIANOWANIE.md). Obecny PDF jest jednostronicowy — zob. [RAPORT_POMIAROWY.md](RAPORT_POMIAROWY.md).

# Weryfikacja wersji 0.1.0

Data: **03.12.2026**. Wszystkie podane poniżej pomiary i testy rzeczywiście wykonano. Brak danych użytkownika nie wstrzymał implementacji, ale nie jest zastąpiony deklaracją dokładności geodezyjnej.

## Środowisko

Windows 11 (10.0.26300), Python 3.13.7 64-bit, procesor raportowany jako Intel64 Family 6 Model 167 Stepping 1. Zależności w `requirements-lock.txt`, biblioteki główne: NumPy 2.2.6, Shapely 2.1.2, CustomTkinter 5.2.2, Matplotlib 3.10.8, ReportLab 4.4.5, PyInstaller 6.17.0.

Izolowany proces nie miał dostępu do plików Tcl/Tk z instalacji Pythona. Ten sam interpreter z normalnym dostępem uruchomił okno. Pierwszą kompilację, która pomijała Tk, zastąpiono kompilacją z dostępem do Tcl/Tk. Spec teraz kończy budowanie błędem, jeśli Tk nie jest dostępne, zamiast tworzyć niesprawny EXE.

## Testy automatyczne

`python -m pytest -q`: **24 passed, 1 skipped**. Pominięty test to pusta lista zewnętrznych danych kontrolnych (`tests/data/validation.json`).

Sprawdzone przypadki:

- stała różnica płaskich powierzchni i powierzchnia nachylona;
- części dodatnie i ujemne, ich bilans i wariant całkowicie poniżej rzędnej;
- różne przekątne TIN o identycznych Z w wierzchołkach: wynik analityczny 1/3 m³, którego nie wykrywa proste porównanie wierzchołków;
- częściowe pokrycie z wymuszeniem zgody oraz całkowity brak pokrycia z blokadą ekstrapolacji;
- zamknięta dziura góry i dołu, brak wypełnienia oraz opcjonalne wypełnienie;
- obrys L i zachowanie wklęsłości; w C wysokości krawędzi dziury wewnętrznej nie są pomiarami odniesienia;
- duże przesunięcie współrzędnych XY typowe dla układów polskich;
- zdegenerowane i zdublowane ściany, NaN, nieciągły styk typu T;
- wiele powierzchni w jednym XML, namespace, niekolejne napisowe ID, Faces przed Pnts, ściany niewidoczne;
- błędny XML/DTD, nieznane lub odmienne CRS (brak blokady przy pokryciu), brak zgadywania EPSG z przypadkowej liczby;
- jawne oznaczenia EPSG w URN oraz WKT (AUTHORITY i ID);
- zapis/odczyt wypełnienia, odniesienia z obwiedni i pełnego dołu z ekstrapolacją;
- zapis/odczyt rozpoznanych jednostek oraz jawna informacja o założeniu metrów dla jednostek nieznanych;
- piramida 20 × 20 × 10 m: 1333,333333… m³ w B i C;
- unieważnianie stanu i odrzucanie spóźnionych analiz;
- generowanie PDF, odczyt polskich znaków, wyników, daty i azymutu przez pypdf.

## GUI i raport

`tools/gui_smoke.py` rzeczywiście otworzył okno i wykonał analizę oraz obliczenia A/B/C na przykładzie `demo.xml`. Sprawdzono programowo przełączanie motywów, układ 980 × 780, zmianę stanu po checkboxie oraz obrót z 45° do 75°. Zrzuty `output/qa/gui_dark.png`, `gui_light.png`, `gui_compact.png` skontrolowano wizualnie (panelowe rozmieszczenie, widoczny podgląd/legenda, przewijanie, brak nakładania elementów).

PDF z `tools/selftest.py` utworzono, ponownie otwarto, sprawdzono tekst oraz wyrenderowano obie strony. W środowisku nie znaleziono Popplera; do kontroli wizualnej użyto PDFium (`pypdfium2`, wyłącznie narzędzie QA, nie zależność aplikacji). Skontrolowano polskie znaki, tabelę, legendę i paginację. Prosty raport może zajmować więcej niż jedną stronę; ostrzeżenia przepływają na następne strony. Legendę dla stałej wysokości oznaczono pojedynczą rzeczywistą rzędną, bez fikcyjnego zakresu wysokości.

Automatyzacja własnego okna nie zastępuje testu użytkownika: systemowe dialogi otwierania/zapisu plików, działanie na różnych DPI, drukarki PDF i nietypowe skalowanie Windows wymagają jeszcze ręcznej próby.

## EXE

PyInstaller zbudował na tym Windows **pojedynczy `dist/SaiyanPile.exe`**. Uruchomiono go jako oddzielny proces z `--self-test output/selftest_exe`. Wynik JSON: `ok=true`, `above=2.0`, `tk=true`, `pdf=true`, `landxml_roundtrip=true`. Oznacza to rzeczywiste załadowanie zależności z paczki, uruchomienie Tk, obliczenie kontrolne, wyrenderowanie PNG, utworzenie PDF i zapis/odczyt XML.

Nie uruchamiano EXE na osobnym, czystym komputerze bez Pythona ani pod innymi wersjami Windows. Nie wykonywano instalatora, podpisu cyfrowego, testu antywirusów czy długotrwałej sesji użytkowej. Wariant `onedir` ma konfigurację, ale końcowym artefaktem jest przetestowany `onefile`.

## Pomiary większych modeli

Polecenia: `python tools/benchmark.py --size 101` i `--size 225`. Dwa płaskie, identycznie triangulowane TIN, różnica wysokości 2 m, krok 1 m. Każdy pomiar w nowym procesie. Czasy nie obejmują XML/GUI/PDF; obejmują odpowiednio analizę i obliczenie. Pamięć to szczytowy working set całego procesu z Windows API, nie sama wielkość tablic. Pomiary jednorazowe, bez uśredniania.

| Trójkąty każdego modelu | Punkty każdego | Analiza | Obliczenia | Szczyt pamięci procesu | Wynik / wzorzec |
|---:|---:|---:|---:|---:|---:|
| 20 000 | 10 201 | 3,105 s | 8,274 s | 59,56 MB | 20 000 / 20 000 m³ |
| 100 352 | 50 625 | 13,989 s | 45,904 s | 158,84 MB | 100 352 / 100 352 m³ |

Surowe wyniki: `output/benchmark_20000.json`, `output/benchmark_100352.json`. Różne rozdrobnienie i orientacja siatek zwiększają liczbę przecięć, więc czasy nie są prognozą dla fotogrametrii. Nie badano milionów trójkątów ani pamięci w najgorszym przypadku. Nie zmierzono jeszcze pełnego czasu od odczytu dużego LandXML do raportu.

## Do walidacji na rzeczywistych danych

1. Porównanie z niezależnymi znanymi objętościami ćwiczeń i narzędzi geodezyjnych, z opisem domeny, jednostek i datum wysokościowego.
2. LandXML z kilku programów CAD/fotogrametrii, szczególnie ich interpretacja `i`, zewnętrznych Boundaries i powierzchni z długimi, wąskimi trójkątami.
3. Ocena wiarygodności podłoża z niewspółpłaszczyznowej obwiedni, wypełnienia dużych dziur oraz dalekiej ekstrapolacji na terenach o trendzie wysokości.
4. Eksport i import w docelowym CAD oraz zewnętrzna walidacja XSD. Obecne testy roundtrip sprawdzają własny czytnik i zapis geometrii.
5. Duże, nieregularne modele, długie sesje, skrajne zakresy współrzędnych, DPI i czysty komputer Windows bez Pythona.

To są ograniczenia przeprowadzonej weryfikacji, a nie przesłanki do przedstawiania częściowego wyniku jako pełnego. Aplikacja raportuje obszar obliczeń, pominięcia i operacje szacunkowe.

## Uzupełnienie 04.12.2026 - dane rzeczywiste i podgląd

Po dostarczeniu `_haldy` sprawdzono rysowanie wszystkich 12 plików, do 191 353 trójkątów, i usunięto próbkowanie 20 tys. ścian w GUI/PDF. Aktualny zestaw ma **30 testów zaliczonych, 1 pominięty**. Pominięta pozostaje walidacja objętości z zewnętrznym znanym wynikiem: dostarczone modele pozwalają badać renderer, ale nie zawierają niezależnych wzorców objętości. Opis zmiany, wyniki pomiarów i zakres kontroli: [PODGLAD.md](PODGLAD.md).
