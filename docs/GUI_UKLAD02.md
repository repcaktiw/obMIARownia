# Zwarty układ GUI przekrojów

Zmiana z 09.12.2026 pozostaje przy CustomTkinter, ttk i Matplotlib.
Podstawą były pełny opis i makieta w `_INFO/GUI_aktualizacja02`.
Pliki referencyjne nie są wymagane do uruchomienia aplikacji.

## Obsługa

- Nagłówek zawiera małą ikonę i nazwę, przełącznik modułów, menu **Projekt**,
  nazwę i stan projektu przekrojów, motyw oraz pomoc. Usunięto informacyjny
  pasek etapów i osobny blok czterech przycisków projektu.
- **Projekt** udostępnia te same działania i kontynuacje zapisu: nowy,
  otwórz, zapisz, zapisz jako. Obowiązują dotychczasowe warunki dostępności
  i ochrona zmian. W module Różnica modeli menu projektu przekrojów jest
  nieaktywne, tak jak wcześniej nie był w nim widoczny pasek projektów.
- Nazwa projektu wykorzystuje wolne miejsce; przy węższym oknie przechodzi
  do drugiego wiersza. Skrócenie wielokropkiem dotyczy tylko etykiety,
  nigdy stanu projektu. Pełny tekst jest dostępny po najechaniu, kliknięciu
  lub Enter przy fokusie. Nazwy źródeł i komunikaty pozostają zawijane
  w przewijanym panelu; wybrane długie nazwy mają także podpowiedzi.
- Zakładki **Tabela / Przekrój / Diagnostyka**, **Ukryj/Pokaż dane** oraz
  **PDF…**, **XLSX…**, **Eksport DXF…** są w pasku wyników. Zachowano
  istniejące generatory i warunki eksportu. Przy małej szerokości działania
  przechodzą do kolejnego wiersza. Sumy i bilans mają zwarty układ bez kafli;
  bilans w węższym obszarze otrzymuje własny wiersz.
- Domyślna zakładka to **Przekrój**. Bezpośrednio nad wykresem są przyciski
  poprzedni/następny, lista numerów i kilometraży przekrojów, status oraz
  pola w m². Wybór synchronizuje tabelę i diagnostykę w obie strony. Numer
  wiersza nadal identyfikuje przekrój, a nie zaokrąglony kilometraż.
- Tytuł osi nie dubluje już kilometrażu, statusu i pól. Informacja o rzeczywistym
  przesuniętym pobraniu jest osobno nad wykresem, z zachowaniem dokładnej
  wartości. Dostępne pola częściowe nadal są tak oznaczane. Pełny status,
  alerty, informacje źródłowe i szczegóły pozostają w **Diagnostyce**.
- Wykres dostaje pozostałą wysokość i szerokość. Nie ma własnego przewijania
  ani minimum 340 px. Tabela i panel danych zachowują przewijanie.
  Legenda pod wykresem zawija całe grupy i pokazuje wszystkie dziesięć
  oznaczeń, także gdy dana kategoria w bieżącym przekroju nie występuje.
- Zachowano bazowe kolory wykopu `#C37762` i nasypu `#3CA99B`, przezroczystość
  oraz przeciwne kierunki kreskowania. Symbole wykopu i nasypu w legendzie
  również różnią się kierunkiem kresek. Pozostałe oznaczenia zachowują
  istniejące kolory i style linii. Pod legendą jest aktualizowany stosunek
  skal H/domiaru z jawną informacją o ich niezależnym dopasowaniu.
- Pasek stanu i przyciski obliczeń pozostały na dole. Pasek postępu pojawia
  się tylko podczas pracy; nadal używa rzeczywistych komunikatów silnika
  lub trybu nieokreślonego, bez wymyślonych procentów.

Nowe elementy układu są w `gui_components.py`: menu działań, etykieta pełnego
stanu, podpowiedzi i zakładki z selektorem poza obszarem treści. Są oparte
na istniejących widgetach. Nie zmieniono silnika, geometrii, modeli projektu,
formatu `.obmiar`, importu ani implementacji eksportów. Nie dodano importu
zmienionego DXF ani kolejnych modeli XML. Nie dodano zależności.

## Klawiatura i skalowanie

**Tab / Shift+Tab** przechodzi między kontrolkami. Przyciski obsługują
**Enter / Spację** i wyróżniają fokus. Selektory modułu i zakładek obsługują
**lewo / prawo**, lista pikiet standardową obsługę ttk, a płótno wykresu
**lewo / prawo** do nawigacji przekrojów. Menu można otworzyć klawiaturą.
Skróty projektu: **Ctrl+N**, **Ctrl+O**, **Ctrl+S**, **Ctrl+Shift+S**;
działają wyłącznie w module przekrojów i poza operacją roboczą. **F1** otwiera
pomoc. Wszystkie akcje nadal przechodzą przez istniejące zabezpieczenia.

Układ zachowuje geometrię również po zmianie skalowania CTk i przełączaniu
modułów. Minimalna wysokość okna wynosi teraz 560 jednostek CTk, aby okno
zmaksymalizowane mieściło się na dostępnym ekranie także przy powiększeniu.
Początkowy rozmiar uwzględnia ekran i skalę. Zalecane porównanie użytkowe:
860×680, duże okno i maksymalizacja. Przy bardzo ograniczonej przestrzeni
można ukryć panel danych, zachowując przycisk jego ponownego pokazania.

## Pomiar i weryfikacja

Pomiar przed zmianami i po nich wykonano w rzeczywistym oknie na tym samym
ekranie, przy skali 100%. Mierzono widoczną wysokość osi danych (przecięcie
prostokąta osi z obszarem zakładki), a nie sam żądany rozmiar bitmapy.
Duże żądane okno 1500×900 zostało przez środowisko ograniczone do 1444×881;
porównywane rozmiary rzeczywiste były identyczne.

| Okno rzeczywiste | Widoczna wysokość osi przed | Po | Wzrost |
|---|---:|---:|---:|
| 1444×881 | 249,7 px | 511,3 px | około 2,05× |
| 860×680 | 72,1 px | 202,4 px | około 2,81× |

Górna krawędź obszaru wyników przesunęła się z y=281 px do y=46 px w dużym
oknie i y=77 px w mniejszym. Nie zmieniano danych geometrycznych ani skali
w celu uzyskania tego wyniku. JSON pomiarów i zrzuty są w ignorowanym
`output/qa_gui02`; dokument nie wymaga tych plików do działania aplikacji.

Weryfikacja Windows / Python 3.13.7:

- `python -m pytest -q`: **901 zaliczonych, 1 dotychczasowy test pominięty**.
  Nowe cztery przypadki sprawdzają oba motywy, niezmienione obszary/kolory
  i kreskowanie oraz kompletną legendę także przy braku wyników.
- `tools/gui_compact_smoke.py`: realne widgety i zdarzenia klawiatury,
  fokus, lista i przyciski nawigacji, synchronizacja trzech widoków, stan
  nieaktualny, pełna długa nazwa, ochrona zmian, praca w tle i oba rodzaje
  robót w obu motywach. Wykop i nasyp po 32 m³ na analitycznych TIN.
  Dla menu Windows test sprawdza realne powiązanie Enter z `tk_popup`,
  zastępując samo modalne otwarcie; działania menu uruchamia natywnym
  `Menu.invoke`. Nie udaje ręcznego wyboru pozycji w pętli systemowej.
- `tools/gui_layout_smoke.py`: obie zakładki tabeli i przekroju, oba motywy,
  100/125/150%, małe/duże/maksymalne okno, zwijanie panelu i przełączanie
  modułów. Kontrole granic, braku kolizji działań i legendy.
- `tools/gui_cross_sections_smoke.py`: scenariusze analityczne i dostępne
  lokalne DP1163F/JD3a, wybór źródeł, niepełne wyniki, diagnostyka,
  rzeczywisty eksport DXF 2D/3D oraz zachowanie wyniku Różnicy modeli.
- `tools/gui_project_smoke.py`: projekty i załączniki, zapis/otwarcie bez
  XML, „Zapisz jako”, anulowanie, błędy i ochrona niezapisanych zmian.
- `tools/gui_reports_smoke.py`: rzeczywiste PDF/XLSX z wyniku i snapshotu,
  dostępność akcji, anulowanie i błąd zapisu; oba motywy i trzy skale.
- `tools/gui_smoke.py`: dotychczasowe A/B/C modułu Różnica modeli.
- `compileall`, `pip check`, `git diff --check`.

Obejrzano zrzuty obu motywów, wykopu i nasypu, małego i maksymalnego okna
oraz porównano je z makietą. Zrzuty przy rozmiarach przekraczających fizyczny
ekran mogą zawierać niezamalowane fragmenty przechwytywania Windows;
do kontroli całego okna służą zrzuty maksymalizacji i okna mieszczącego się
na ekranie. Są też automatyczne kontrole pozycji widgetów w całym oknie.

Ręczna akceptacja nadal powinna obejmować wybór pozycji natywnego menu
myszą i klawiaturą, systemowe dialogi otwierania/zapisu oraz przenoszenie
okna między monitorami o różnym DPI. Automatyzacja CTk nie zastępuje testu
fizycznego zestawu monitorów. W etapie nie przebudowywano dystrybucyjnego EXE;
wcześniejsze paczki wymagają ponownego budowania, by zawierały nowy układ.
