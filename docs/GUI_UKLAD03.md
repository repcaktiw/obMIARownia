# Aktualizacja GUI 03

Zmiany z 10.12.2026 dotyczą prezentacji i wyboru istniejących przekrojów.
Specyfikację i osiem zrzutów odczytano z `_INFO/GUI_aktualizacja03`.
Drzewo przed rozpoczęciem było czyste. Nie dodano zależności, nie zmieniono
silnika, geometrii, modeli trwałych, formatu `.obmiar`, raportów ani DXF.

## Układ i dane

Kolejność nagłówka: logo, **Projekt**, moduły, nazwa/stan, motyw i pomoc.
Istniejące operacje projektu pozostają dostępne w przekrojach. Różnica modeli
nadal nie zapisuje swojego stanu do projektu przekrojów; nie dodano jej
fikcyjnej obsługi. Zachowano ochronę niezapisanych zmian i pełną nazwę projektu.

Oba moduły mają nagłówek przewijanego panelu z przyciskiem **◀ Ukryj**.
Po zwinięciu na lewej krawędzi pozostaje **▶ Pokaż dane**. Przyciski obsługują
Enter/Spację, mają widoczny fokus i podpowiedzi Ukryj/Pokaż dane. Zwijanie
nie usuwa widgetów, nie zmienia ustawień, nie unieważnia wyników i nie
czyści plików. Stan zwinięcia jest niezależny dla obu modułów.

Przy nagłówkach źródeł są mniejsze przyciski **Otwórz…**. Nazwa pliku,
wybrany model/oś, listy i komunikaty pozostają dostępne. Pełne teksty
zawijają się lub są dostępne w podpowiedziach. Wszystkie pola i opcje,
w tym dane raportu hałd, pozostały w przewijanych panelach. Zachowano
dotychczasowe wybory katalogu i walidację XML. Nieaktywny przycisk Analiza
ma neutralne tło i czytelny tekst; aktywny zachowuje akcent programu.
W małym oknie ograniczono też puste odstępy w podglądzie hałd.

Sumy mają równe kafelki na odmiennym tle, z pogrubioną wartością i jednostką
**m³**. Wykop ma krawędź `#C37762`, nasyp `#3CA99B`, bilans neutralną;
opisy i znak bilansu **nasyp − wykop** pozostają. Pola przekroju **m²**
nadal są osobno nad wykresem. Brak wyniku pozostaje `—`, bez podstawiania zer.

## Wyszukiwanie przekrojów

`station_search.StationIndex` indeksuje istniejące nominalne pikiety.
`StationPicker` zawiera pole CTk i listę z jawnie ustawionymi kolorami
jasnego/ciemnego motywu. Lista nie jest systemowym rozwinięciem ttk.
Obramowanie popdown jest zwykłym Tk Toplevel bez belki, wewnątrz są
stylowane kontrolki CTk i Tk. Unika to opóźnionych zmian fokusu belki
CTkToplevel na Windows. Zamknięte pole i lista pasują do motywu.

- Wpisywanie tylko filtruje propozycje. Nie zmienia tabeli, geometrii,
  diagnostyki ani faktycznego wyboru.
- **Enter** samodzielnie wybiera jedyny pasujący przekrój, jeżeli wpis
  jest również dokładnie jego wartością liczbową. **Dół/Góra** wskazuje
  konkretną propozycję, a Enter zatwierdza. Kliknięcie wiersza zatwierdza go.
  PageUp/PageDown przesuwają wskazanie po propozycjach. Strzałki obok pola
  nadal zmieniają wybrany przekrój według istniejącej kolejności.
- **Escape**, odejście z kontrolki lub zatwierdzenie bez jednoznacznego
  wyniku przywraca tekst rzeczywistego wyboru. Komunikat braku/niejednoznaczności
  nie zmienia wyboru. Nie wybiera się najbliższej pikiety i nie tworzy nowej.
- `240` oznacza wyszukiwanie prefiksu wartości w metrach, więc może pokazać
  również np. `2400`. `0+240` ogranicza prefiks do kilometra 0. Zapisy
  z częścią dziesiętną, np. `0+240,00` lub `240.00`, wyszukują równą wartość
  liczbową oraz jej istniejące aliasy wyświetlania. Wspierane są kropka,
  przecinek, znak `-`/`−`, pełna precyzja i skończony zapis wykładniczy.
  Znak przed km dotyczy całej wartości; `−1+025,125` oznacza −1025,125 m.
- Wszystkie porównania wpisu są dziesiętne, bez konwersji wpisu na float,
  tolerancji lub zaokrąglania do centymetra. Dostępna precyzja źródła to
  `str/repr` zapisanej liczby wyniku. Nie używa się ograniczonej precyzji
  kontekstu Decimal do dodawania części kilometrażu.
- Alias prezentacji, np. `0+240.00` dla 240,001 m, tylko ujawnia propozycję.
  Sam Enter nie wybierze takiej wartości. Jeżeli kilka wartości wygląda
  identycznie po formatowaniu, wszystkie pozostają na liście; trzeba wskazać
  wiersz. Propozycja pokazuje numer wiersza, kilometraż i pełną wartość w m.
- Wpisy niepoprawne są opisane, nie zgadywane. Wewnętrzne spacje/grupowanie
  tysięcy, ujemna część metrowa po `+` i wyszukiwanie po numerze wiersza nie
  są obsługiwane. W kilometrażu część metrowa ma od 0 do 999. To jawne reguły,
  nie nowe pikiety ani zmiana zakresu obliczeń.
- Wyniki zachowują kolejność i identyfikatory wierszy źródła. Tabela,
  diagnostyka, lista oraz poprzedni/następny wskazują ten sam indeks.
  Nowy wynik lub unieważnienie wejścia zamyka propozycje i wymienia indeks.

Indeks powstaje raz na wynik w O(n log n). Prefiksy korzystają z bisekcji
posortowanych kluczy; filtrowanie jest opóźnione o 120 ms i poprzednie
odpytywanie jest anulowane. Nie można kliknąć propozycji poprzedniego zapytania
w trakcie oczekiwania. Lista tworzy najwyżej **10 wierszy**, przewijając
widok pełnego zbioru; nie odrzuca dalszych wyników. Jest pionowy i poziomy
pasek przewijania. Okno mieści się na ekranie, nad lub pod polem.

## Eksport i stany

Jedno **Eksportuj ▾** zastępuje PDF/XLSX/DXF także w szerokim oknie.
Miejsce otwierania menu jest zawsze aktywne; każda pozycja ma własny stan
i słowne uzasadnienie niedostępności:

| Stan | PDF / XLSX | DXF |
|---|---|---|
| Brak lub nieaktualny wynik | niedostępne | niedostępny |
| Operacja w tle | niedostępne | niedostępny |
| Wynik z przekrojami, tabela niepełna | dostępne | niedostępny |
| Kompletny wynik obliczeń z XML | dostępne | dostępny |
| Otwarty snapshot `.obmiar` | dostępne | niedostępny, wymagane obliczenie z XML |

Są to dotychczasowe warunki. Menu wywołuje istniejące `export_report`
i `export_dxf`, z dotychczasowymi dialogami, obsługą anulowania i błędów.
Nie zmieniono plików generatorów ani formatów eksportu.

## Weryfikacja

Windows / Python 3.13.7, istniejące środowisko projektu:

- `pytest -q`: **930 zaliczonych, 1 dotychczasowy test pominięty**.
  Dodano 29 przypadków parsera/indeksu: bezpieczne skróty, prefiksy,
  niejednoznaczność i duplikaty, ujemne/zerowe wartości, granica kilometra,
  pełna precyzja, skrajne float, odrzucanie błędnych wpisów oraz 50 000 pikiet.
- `gui_update03_smoke.py`: realne widgety, Enter/Escape/strzałki, brak wyniku,
  odrzucenie nieaktualnej propozycji, synchroniczny wybór trzech widoków,
  precyzja bliskich pikiet, przewijanie listy 50 000 pozycji, oba panele,
  pusty XML, jednostki i kolory, motywy oraz granice popdown.
  Pomiar indeksu 50 000 pozycji w pierwszej próbie: około **0,61 s**;
  nie jest to gwarancja dla każdego sprzętu.
- Istniejące `gui_cross_sections_smoke.py`, `gui_project_smoke.py`,
  `gui_reports_smoke.py`, `gui_layout_smoke.py` i `gui_smoke.py`: regresja
  przekrojów i lokalnych danych kontrolnych, projektów/załączników,
  PDF/XLSX/DXF, małych/dużych/maksymalnych okien, 100/125/150%, obu motywów
  oraz trybów A/B/C hałd. Skrypty dostosowano do faktycznego nowego menu
  i paneli, zachowując kontrole wyników. Testy negatywne celowo logują błędy
  pustego XML, niewłaściwego kroku, brakującego projektu lub katalogu zapisu.
- `compileall`, `pip check`, `git diff --check`.

Obejrzano zrzuty GUI i listy w obu motywach. Wyniki QA są w ignorowanym
`output/qa_gui03` i dotychczasowych katalogach QA. Nie przebudowywano EXE.
Nie utworzono commita.

Do ręcznej akceptacji: otwieranie i wybór pozycji natywnych menu Projekt/
Eksportuj, systemowe dialogi plików, wpisywanie z fizycznej klawiatury oraz
przenoszenie okna między monitorami o różnym DPI. Automatyczne skalowanie
CTk nie zastępuje kontroli rzeczywistej konfiguracji wielu monitorów.

## Dopracowanie po testach manualnych

Kolejna poprawka zachowuje wcześniejsze niezacommitowane zmiany GUI 03.
W przekrojach po wczytaniu źródła nagłówek z **Otwórz…** prowadzi bezpośrednio
do listy osi/modeli. Usunięto powtarzane nazwy pliku i elementu; pełne dane
są w podpowiedzi listy. Osobny wiersz pozostaje na komunikaty odczytu,
błędy i status źródeł projektu (m.in. brakujące lub zmienione XML).
Przywrócenie GUI po błędzie odczytu projektu odtwarza również opisy i ich
widoczność. W hałdach nazwa pliku, jednostki i deklaracja CRS nie powtarzają
nazwy powierzchni z listy, więc te istotne informacje zachowano.

`VolumeCards` prezentuje objętości całego zakresu, bez zmian obliczeń
i formatowania. Trzy kafelki mają etykietę nad wartością 16 px bold,
wspólne wymiary, delikatne tło i dotychczasowe akcenty kolorystyczne.
Grupa jest wyśrodkowana, a kafelek ma maksymalnie 260 jednostek CTk.
Minimalna szerokość dostosowuje się do liczb (160–210 jednostek).
Gdy brakuje miejsca, układ przechodzi w 2+1 z wyśrodkowanym bilansem,
a następnie jedną kolumnę. Bardzo długie wartości zawijają się na
separatorach tysięcy, bez zmiany tekstu i jednostki m³. Wysokość wszystkich
kafelków rośnie wspólnie. Pola przekroju pozostają oddzielne w m².
Kolumny grid uwzględniają całe piksele także przy skalowaniach ułamkowych.

Nowy `tools/gui_refinement_smoke.py` sprawdza realne widgety: błąd źródła
i przywrócenie stanu, równość wymiarów, wyśrodkowanie, limit szerokości,
brak ucięcia tekstu, znaki, jednostki, zawijanie długich liczb i unieważnianie.
Macierz obejmuje 860×680, 1100×760 i 1500×900, oba motywy oraz skalowania
CTk 100/125/150%. Zrzuty są w ignorowanym `output/qa_refinement`.
Testy layoutu, projektów i wielu osi/modeli otrzymały kontrole nowej
prezentacji źródeł i kafelków. `gui_update03_smoke.py` sprawdza dodatkowo
pusty, uszkodzony i brakujący XML oraz minimalne okno 860×560.

Testowanie skalowania CTk jest automatyczne; nie oznacza ręcznej kontroli
ustawień DPI Windows. Duże skalowane okna mogą wykraczać poza obszar
monitora testowego: ich geometrię sprawdzają asercje widgetów, ale zrzut
części poza ekranem może nie zostać w pełni odmalowany przez Windows.
Do ręcznej akceptacji pozostaje zmiana DPI systemowego 100/125/150%,
przenoszenie okna między monitorami, natywne dialogi i rozwijanie list
z fizycznej klawiatury/myszy. Przy każdej konfiguracji należy wczytać plik
z wieloma osiami/modelami, zmienić wybór, odczytać projekt z brakującym
lub zmienionym XML, zwęzić okno i sprawdzić kafelki oraz wykres.

Wyniki końcowej weryfikacji tej poprawki:

- `pytest -q -rs`: **930 zaliczonych, 1 pominięty** (pusty zestaw opcjonalnych
  przypadków `test_validation_files.py`).
- Zaliczone: `gui_refinement_smoke.py`, `gui_update03_smoke.py`,
  `gui_layout_smoke.py`, `gui_project_smoke.py`, `gui_cross_sections_smoke.py`
  i `gui_smoke.py`. Obejmuje to również lokalne DP1163F/JD3a, rzeczywisty
  eksport DXF, zapis/odczyt projektu i tryby A/B/C hałd.
- `compileall`, `pip check`, `git diff --check`: bez błędów.
- Obejrzano zrzuty małego i minimalnego okna oraz długich wartości.
  Negatywne testy celowo logują błędy źródeł/projektów i walidacji;
  wielokrotne tworzenie aplikacji w teście projektu emituje też znane
  komunikaty Tcl o opóźnionych callbackach zamkniętego okna.

Nie przebudowywano EXE i nie utworzono commita.

## Wyrównanie głównych paneli

Wspólne wartości z istniejącego układu są w `obmiarownia/gui_style.py`:
margines zewnętrzny 14, odstęp między panelami 10, odsunięcie zawartości
od krawędzi 6 oraz promienie paneli, kart i przycisków 6 jednostek CTk.
Kategorie mają osobne stałe, więc można je zmieniać niezależnie.

Oba moduły korzystają z tych samych marginesów poziomych i pionowych.
W hałdach zakładki Analiza/Wyniki/Układy i osie są w pełnej ramie,
której górna i dolna krawędź pokrywają się z pozostałymi panelami.
Przy małej szerokości rama przechodzi pod dane i wizualizację, z takim
samym odstępem 10. Próg układu używa jednostek CTk, niezależnie od skali.
Wszystkie zakładki analizy przewijają się, także kontrolki pod opisem.
Rama analizy ma zwarty rozmiar żądany, a grid rozszerza ją do dostępnej
przestrzeni, a zawartość zakładek pozostaje dostępna przez przewijanie.

Główne panele zachowują zaokrąglenia, a wewnętrzne prostokątne widoki
(przewijane obszary, tabela, osadzony wykres) są odsunięte od ich krawędzi.
Nie zasłaniają żadnego z czterech narożników. Podgląd hałdy dopasowuje obraz
do rzeczywistego viewportu, po przeliczeniu pikseli na jednostki CTk,
również po zwinięciu danych i zmianie modułu. Legenda przekrojów mierzy
rzeczywisty tekst zamiast rezerwować nadmiarową szerokość; zachowuje całą
treść, a mniej wierszy pozostawia więcej miejsca na wykres w małym oknie.
Jej próbki kreskowania również uwzględniają skalowanie.

`tools/gui_panels_smoke.py` sprawdza realne widgety obu modułów: wyrównanie
krawędzi, marginesy, odstępy w układzie poziomym i pionowym, odsunięcie
zawartości przy czterech krawędziach, wszystkie zakładki, dojście do końca
przewijania, ponowne pokazanie danych, stan obliczeń i dopasowanie obrazu.
Macierz: 860×560 i 1500×900, jasny/ciemny motyw, CTk 100/125/150%.
Opcja `--visible` wykonuje wariant 1280×700 przy 100% do pełnych zrzutów
na monitorze testowym. Zrzuty są w `output/qa_panels`.

Automatyczna geometria i odczyt zrzutów nie zastępują ręcznej akceptacji
na rzeczywistych DPI Windows 100/125/150%. Do ręcznej kontroli pozostają:
przenoszenie między monitorami, narożniki przy każdym DPI, przewijanie
myszą/touchpadem i obsługa zakładek klawiaturą. Duże skalowane okna mogą
wykraczać poza ekran testowy; geometria jest kontrolowana, lecz ich części
poza ekranem mogą nie zostać odmalowane na zrzucie przez Windows.

Weryfikacja wyrównania paneli: **930 testów pytest zaliczonych, 1 pominięty**;
zaliczone `gui_panels_smoke.py` (pełna macierz oraz `--visible`),
`gui_layout_smoke.py`, `gui_smoke.py` i `gui_update03_smoke.py`.
`compileall`, `pip check` i `git diff --check` bez błędów.
Obejrzano zrzuty 860×560 i 1280×700 w obu motywach, w tym narożniki
wszystkich trzech paneli hałd i obu paneli przekrojów.
Kontrola zrzutów ujawniła też stare tło podglądu hałdy po zmianie motywu
w nieaktywnym module: podgląd odświeża teraz motyw przy powrocie do hałd.
Nie zmieniono obliczeń, plików projektu, raportów ani eksportu.
Zachowano wcześniejsze zmiany robocze, bez commita i przebudowy EXE.

## Czytelność tekstu po audycie

Etykiety CRS i kolejności punktów w module Różnica modeli zawijają się
do przydzielonej szerokości, po odjęciu paddingu CTk/Tk i przeliczeniu
skali. Szerokość pochodzi z widżetu wewnątrz viewportu, więc nie obejmuje
scrollbara ani marginesów rodzica. Dotyczy to również kart i komunikatów
wyników. Duże wartości zachowują cały tekst, znak, jednostkę i dotychczasowe
dwa miejsca dziesiętne; wielowierszowe karty pozostają przewijane pionowo.
Nie zmieniono wartości obliczeniowych ani formatowania raportów i eksportu.

Stopka po obliczeniu pokazuje „Obliczenia zakończone. Wyniki gotowe.”.
Nazwa projektu jest mierzona rzeczywistą, skalowaną czcionką etykiety,
z uwzględnieniem paddingu. Skracana jest najpierw nazwa, z rezerwacją miejsca
na gwiazdkę i stan projektu. Gdy zostaje bardzo mało miejsca, pierwszeństwo
ma stan z oznaczeniem niezapisanych zmian. Pełny tekst nadal udostępniają
podpowiedź oraz kliknięcie/Enter. Nazwa nie wyznacza minimalnej szerokości
kolumny nagłówka i nie wypycha pozostałych kontrolek.

Długi błąd źródła przekrojów nie zwiększa wysokości podsumowania o całą
ścieżkę i wyjątek. Podsumowanie wskazuje zakładkę Diagnostyka, gdzie
pozostaje pełna, przewijana treść błędu. Wielokrotnie powtarzane nazwy
plików/modeli ze stresowego zrzutu audytu były podstawione przez skrypt;
nie wprowadzono na tej podstawie zmian panelu źródeł ani ukrywania statusów.

Regresje rozszerzają istniejące `gui_panels_smoke.py` i
`gui_refinement_smoke.py`: kontrolują tekst natywnej etykiety Tk, jej
rzeczywisty rozmiar żądany i przydzielony, poziome granice viewportu,
przewijanie, dokładną treść liczb, widoczny stan projektu i pełną nazwę
w podpowiedzi. Uwzględniają zmianę czcionki/paddingu nagłówka, oba motywy,
CTk 100/125/150% oraz małe, średnie i duże okno. Przewijanie pionowe
nie jest traktowane jako błąd; poziome ucięcie tekstu jest błędem.

Nie zmieniono automatycznie czcionek Matplotlib. Ich proporcje względem
CTk przy 150% oraz rzeczywiste DPI Windows i przenoszenie między monitorami
pozostają do ręcznej akceptacji. Zrzuty okien przekraczających ekran albo
nieodmalowanych przez Windows nie stanowią pełnej weryfikacji wizualnej.

Weryfikacja korekt: **930 testów pytest zaliczonych, 1 pominięty**;
zaliczone rozszerzone `gui_panels_smoke.py`, `gui_refinement_smoke.py`
oraz dotychczasowe `gui_compact_smoke.py` i `gui_update03_smoke.py`.
Macierze używały zadanych rozmiarów 860×560/680, 1100×760, 1500×900,
obu motywów i skal CTk 100/125/150%. Dodatkowo obejrzano pełne zrzuty
1280×700 (duże liczby obu znaków, CRS i nazwa projektu) oraz wykres przy
CTk 150%, w rzeczywistym oknie 1290×840. Ekran tej końcowej kontroli
miał 1440×900 i DPI okna 96. Nie jest to weryfikacja DPI Windows 150%.
Obliczenia, geometria, pliki projektu, raporty i eksport pozostały bez zmian.
