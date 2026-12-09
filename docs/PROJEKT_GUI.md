# Projekty przekrojów w GUI

Menu **Projekt** w nagłówku modułu **Przekroje poprzeczne** zawiera **Nowy projekt**,
**Otwórz projekt…**, **Zapisz projekt**, **Zapisz projekt jako…**.
Obok menu (w węższym oknie pod nim) widoczna jest nazwa pliku i stan wyniku.
Pełny tekst można przeczytać po najechaniu, kliknięciu lub Enter przy fokusie.
Gwiazdka oznacza
niezapisane zmiany. Projekt nie zapisuje stanu Różnicy modeli; przełączanie
modułów zachowuje ich niezależne wyniki w bieżącej sesji.

## Zapis i załączniki

Po wskazaniu osi/powierzchni sprawdź dane i oblicz przekroje. Pierwszy zapis
pyta o lokalizację `.obmiar` oraz niezależne opcje **Dołącz dane źródłowe**
i **Dołącz pliki CAD**. Domyślnie obie są wyłączone. **Dodaj pliki CAD…**
pozwala wskazać DXF jako załączniki, bez wpływu na obliczone pola.
Dopiero udany zapis usuwa gwiazdkę i zmienia tożsamość bieżącego pliku.

Fingerprinty XML i wybrane indeksy są rejestrowane podczas sprawdzania danych,
przed i po ich rzeczywistym odczycie. Zmiana XML podczas odczytu jest błędem;
nie tworzymy fingerprintu dawnego wyniku dopiero przy zapisie.

**Zapisz** zachowuje dotychczasowe opcje i istniejące kopie archiwalne.
**Zapisz jako** ponownie pokazuje opcje, domyślnie zgodne z faktycznie
dołączonymi plikami, także uszkodzonymi kopiami, aby nie zniknęły po cichu.
Wyłączenie wcześniej dołączonej grupy wymaga potwierdzenia. Dodanie CAD
zachowuje poprzednie pliki; nie ma jeszcze usuwania pojedynczego załącznika.

GUI używa jawnego `prefer_embedded=True` API zapisu: poprawna kopia archiwalna
pozostaje tą samą kopią, nawet gdy zewnętrzny XML/DXF został zmieniony.
Nie zmienia się fingerprintu ani nie stosuje edycji CAD do wyniku.
Uszkodzona kopia bez zgodnego źródła zastępczego blokuje zapis danej grupy.
Zasady kontenera i bezpiecznego zapisu: [FORMAT_OBMIAR.md](FORMAT_OBMIAR.md).

## Otwieranie bez XML

Otwieranie odtwarza ustawienia i dokładne granice, selektory, tabelę,
sumy, bilans, profile, obszary i diagnostykę z `EarthworksSnapshot`.
Nie tworzy pustego `EarthworksRun`, Mesh ani nie parsuje ponownie LandXML.
Kontrola źródeł to tylko binarne sprawdzenie fingerprintów w robotniku.

Ostatni wybór wiersza nie jest częścią wersji 1 formatu. Początkowo wybierany
jest pierwszy przekrój z problemem blokującym, a jeśli go nie ma — pierwszy
w zakresie. Można następnie wybrać dowolny wiersz. Wykres korzysta z dokładnej
geometrii tego samego przekroju, nie z zaokrąglonego tekstu kilometrażu.
`table=None` pozostaje wynikiem niepełnym: brak sum i objętości jest wyraźnie
oznaczony, geometria częściowa i problemy są dostępne, a zapis jest możliwy.

Stan XML widać przy źródłach w formularzu i w szczegółach **Diagnostyki**:
zgodny, zmieniony, brakujący, niedostępny lub niesprawdzony. Kopie dołączone
i uszkodzone są opisane osobno. Zmieniony XML nie jest podstawiany za źródło
zapisanych obliczeń. Informacja dotyczy ostatniej kontroli, nie ciągłego
monitorowania systemu plików.

Zgodne zewnętrzne XML ze znanymi indeksami umożliwiają jawne sprawdzenie
danych. Inne źródła trzeba świadomie wskazać przez **Otwórz LandXML…**.
Użycie kopii osadzonej w projekcie do przeliczenia **nie jest jeszcze
podłączone**. Kopia pozostaje dostępna do kolejnego zapisu.
Eksport DXF bezpośrednio ze snapshotu także nie jest podłączony: przycisk jest
niedostępny, a opis pod nazwą projektu wyjaśnia ograniczenie. Eksport żywego
wyniku obliczeń pozostaje dostępny.

## Zmiany i ochrona sesji

Zmiana pliku/powierzchni/ustawień unieważnia widoczny wynik i oznacza formularz
jako wymagający obliczenia. Format zapisuje wyniki, nie robocze, nieobliczone
zmiany formularza. Zapis jest wtedy niedostępny; wybranie „Tak” w pytaniu
o zapis wyjaśnia potrzebę obliczenia, zamiast zapisać stary wynik jako aktualny.
Można anulować operację albo jawnie odrzucić zmiany. Nie rozszerzono formatu.

Nowe obliczenie po otwarciu/zapisaniu projektu wymaga potwierdzenia i tworzy
osobny niezapisany projekt. Dotychczasowy plik i załączniki pozostają na dysku.
Nie tworzymy systemu rewizji ani nie przenosimy starego CAD pod nowy wynik.
Zastąpienie innego projektu wymaga potwierdzenia obejmującego jego załączniki.

Przed **Nowy**, otwarciem innego projektu i zamknięciem aplikacji pojawia się
pytanie o niezapisany projekt: **Tak** zapisuje i dopiero po sukcesie
kontynuuje, **Nie** świadomie odrzuca zmiany, **Anuluj** pozostawia sesję.
Anulowanie wyboru pliku/opcji lub błąd nie oznacza projektu jako zapisanego.
Błąd otwarcia zachowuje stary wynik, formularz, wybór i diagnostykę; błąd
instalowania widoku po odczycie przywraca poprzedni stan. Przy niezapisanych
zmianach i pracy w toku trzeba zaczekać przed zmianą/zamknięciem projektu.

Odczyt, zapis, fingerprinty i przygotowanie snapshotu pracują przez istniejący
`App.start_job()`. `ProjectSession` ma token generacji i zmiany sesji;
spóźniony sukces/błąd nie zastępuje nowszego projektu. To token w pamięci,
nie rewizja CAD ani nowe pole formatu pliku.

## Kontrola i ograniczenia

```powershell
.venv-obmiarownia/Scripts/python.exe -m pytest tests/test_project_session.py -q
.venv-obmiarownia/Scripts/python.exe -m pytest -q -rs
.venv-obmiarownia/Scripts/python.exe tools/gui_project_smoke.py
.venv-obmiarownia/Scripts/python.exe tools/gui_cross_sections_smoke.py
.venv-obmiarownia/Scripts/python.exe tools/gui_layout_smoke.py
```

Testy stanów i kontynuacji nie wymagają pulpitu, `_DATA` ani `_INFO`.
Przebieg własnej aplikacji używa rzeczywistych widżetów/robotnika, z odpowiedziami
dialogów kontrolowanymi przez test. Sprawdza obliczenie → zapis → zamknięcie →
otwarcie bez XML, geometrię, tabelę i diagnostykę, oba motywy, okno 860×680,
załączniki, „Zapisz jako”, zmieniony XML, wynik niepełny, anulowanie, błędy
i moduły. Zrzuty/kopie są w ignorowanym `output/qa_project`.

Tcl/Tk wymagał kontroli poza piaskownicą z powodu dostępu do `init.tcl`.
Przy ponownym tworzeniu CTk w tym samym procesie QA występowały komunikaty
o wygasłych callbackach Tk; nie przerwały przebiegu. Nie jest to test ręcznego
klikania przez użytkownika ani nowego EXE. Nie ma jeszcze importu DXF,
rewizji, odświeżania 3D ani zapisu pełnego stanu Różnicy modeli.
Dla bardzo dużych wyników koszt tworzenia tabeli/wykresu na wątku Tk nie
został zmierzony.

Weryfikacja etapu (Python 3.13.7 / Windows): przed zmianami 865 passed,
1 skipped; po zmianach 884 passed, 1 skipped. Pominięcie dotyczy istniejącej
pustej listy `tests/data/validation.json`. Nowe testy sesji/GUI bez pulpitu:
19 passed; łącznie plik projektu, snapshot i sesja bez lokalnego `_DATA`:
112 passed. Kontrola działającego GUI projektu oraz wcześniejsza regresja
GUI przekrojów/Różnicy modeli przeszły. `pip check` i `git diff --check`
poprawne. Nie budowano nowego EXE.

## Regresja układu i skalowania

Poprawiono nakładanie paska projektu i znikanie wyników po zmianie DPI.
Pasek zajmuje wiersz 0, formularz i wyniki od początku wiersz 1, który przejmuje
wolną wysokość. Nie przesuwamy przewijanego panelu przez `grid_configure`,
ponieważ omija to opakowanie i cache geometrii CustomTkinter.
Ukrywane panele/moduły używają `grid_forget` i jawnego przywracania układu,
aby powiadomienie o skalowaniu nie pokazywało ich ponownie. Własny handler
rozmiaru okna zachowuje także wewnętrzny handler CTk (`add='+'`).

`gui_layout_smoke.py` odtworzył błąd przed poprawką. Po poprawce sprawdza
rzeczywiste granice i widoczność widżetów po obliczeniu: tabela i wykres,
skalowanie CTk 100/125/150%, oba motywy, okno 860×680, duże i zmaksymalizowane,
ukrywanie danych oraz zmianę skali przy przełączaniu modułów. Zrzuty są
w `output/qa_layout`. Nie jest to test fizycznego przenoszenia między monitorami.
Po tej poprawce ponownie zaliczono pełną regresję (884 passed, 1 skipped),
przebieg zapisu/otwarcia projektu oraz GUI Różnicy modeli w trybach A/B/C.
Obejrzano zrzut zmaksymalizowanego okna z widocznym wykresem i paskiem projektu
nad obszarem wyników. Silnik i dane obliczeń nie zostały zmienione.
