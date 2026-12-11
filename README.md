# obMIARownia

Lokalna aplikacja Windows do różnicy modeli TIN i przekrojowych obliczeń robót ziemnych z LandXML. CustomTkinter, motywy jasny i ciemny, obliczenia niezależne od GUI. Jedyne źródło wersji: `obmiarownia/_version.py`; korzystają z niego pakiet Python, okno, pomoc i metadane pliku EXE. Wersję źródeł można sprawdzić przez `python main.py --version` lub `python -m obmiarownia --version`.

Logo nagłówka (`logo.png`) i ikony (`app.png`, `app.ico`) znajdują się w `obmiarownia/assets`. Logo zachowuje proporcje 3:2 i białe tło źródła; osobna ikona ma przezroczystość. Plik ICO zawiera rozmiary od 16 do 256 px. Zasoby przygotowano poleceniem `python tools/prepare_branding.py "_INFO/Ikona obMIARownia.png" --logo "_INFO/Logo obMIARownia.png"`. Po podmianie grafik przebuduj EXE. Gotowe zasoby są częścią pakietu; budowanie nie wymaga prywatnego katalogu `_INFO`.

obMIARownia jest niezależną kopią SaiyanPile, z własną wersją początkową 0.1.0. Dotychczasowy moduł hałd działa pod nazwą **Różnica modeli**; nowy moduł **Przekroje poprzeczne** ma pierwszą wersję GUI. Osobna tożsamość Windows to `obMIARownia.Desktop.Application`.

Pierwszy etap robót ziemnych udostępnia w Pythonie katalog osi/profili LandXML
oraz odczyt osi z prostych: [docs/OSIE_LANDXML.md](docs/OSIE_LANDXML.md).
Kolejny etap dodaje [kilometraż oraz położenie i orientację przekrojów](docs/PIKIETOWANIE.md)
na prostych, [poziomych łukach kołowych](docs/LUKI_KOLOWE.md)
i [klotoidach](docs/KLOTOIDY.md), w tym pełny odczyt osi JD3a, DP1163F i DK29.
Osobne API wyznacza już [profil wysokościowy pojedynczego przekroju z pojedynczym TIN](docs/PROFILE_TIN.md),
z zachowaniem źródłowej triangulacji i przerw.
[Tabela robót ziemnych z gotowych pól](docs/TABELA_ROBOT_ZIEMNYCH.md) oblicza
objętości metodą średnich pól, z odcinkiem przypisanym do końcowego przekroju
i zachowaniem alertów braku pomiaru. [Porównanie profili pomiaru i odniesienia](docs/POROWNANIE_PROFILI.md)
wyznacza zamknięte obszary i pola wykopu/nasypu, z oznaczeniem mostków przez
potwierdzone dziury i zachowaniem rozłącznych części. Skraje odniesienia są
ekstrapolowane do granic pomiaru po spadku skrajnych dostępnych odcinków,
z osobnym pochodzeniem geometrii i diagnostyką. Bilans tabeli to nasyp minus wykop.
GUI przekrojów korzysta z tych API i umożliwia [eksport DXF 2007](docs/EKSPORT_DXF.md)
do osobnych plików 2D i 3D oraz [raporty PDF i XLSX](docs/RAPORT_ROBOT_ZIEMNYCH.md).
Przyciski „Raport PDF…” i „Raport XLSX…” zapisują tabelę, metadane źródeł
i sumy, również z otwartego projektu `.obmiar` bez źródłowych XML.

[Model snapshotu przekrojów](docs/SNAPSHOT_PRZEKROJOW.md) zachowuje wyniki,
geometrię i diagnostykę bez Mesh i ponownego odczytu XML. To pierwszy etap
formatu `.obmiar`. Osobne [API zapisu i odczytu projektu](docs/FORMAT_OBMIAR.md)
obsługuje wersjonowany ZIP/JSON i opcjonalne kopie XML/CAD.
[GUI projektu przekrojów](docs/PROJEKT_GUI.md) umożliwia zapis, „Zapisz jako”
i otwarcie wyniku bez XML. Import DXF i rewizje pozostają na późniejszy etap.

[Proces obliczeń robót ziemnych](docs/PROCES_ROBOT_ZIEMNYCH.md) łączy już te
etapy w jednym API `run_earthworks`: od osi i kilometrażu przekrojów do tabeli i bilansu.
Zachowuje geometrię i diagnostykę wszystkich przekrojów; niepełne porównanie
blokuje tabelę bez pomijania przekrojów, gdy brakuje podpory spadku lub
pozostaje nierozstrzygnięta przerwa wewnętrzna odniesienia.

[Dodatkowe modele i same przekroje](docs/DODATKOWE_MODELE.md): zwijana lista TIN,
niezależne zakresy kilometrażu/szerokości i generowanie profili bez robót ziemnych,
z zapisem projektu i eksportem DXF również bez XML.
Dokumentacja zawiera analizę real4, km 6+760, oraz zachowywanie jednoznacznych
fragmentów dodatku z przerwą w zakresie konfliktu wysokości. Przyszły kierunek
rozwoju opisuje [pełny przekrój siatki 3D](docs/PELNY_PRZEKROJ_3D.md) — plan
obsługi pionowych ścian, przewieszek i wielu rzędnych przy jednym domiarze.

[Instrukcja GUI przekrojów](docs/GUI_PRZEKROJE.md): wybór osi i powierzchni,
ustawienia, sprawdzanie danych, tabela, wybór przekroju, wykres i diagnostyka.
Moduły przełącza się w nagłówku, z zachowaniem ich stanu.
[Zwarty układ GUI](docs/GUI_UKLAD02.md) udostępnia menu projektu i wykres
wypełniający obszar wyników. [Aktualizacja GUI 03](docs/GUI_UKLAD03.md)
dodaje wyszukiwanie istniejących pikiet, zwijane panele obu modułów
i wspólne menu eksportu. Uruchom źródła przez `main.py` lub
`python -m obmiarownia`. Wcześniejszy kontrolny build raportów (onedir)
w `output/report-build` oraz dystrybucja w `dist` wymagają przebudowania,
aby zawierały aktualny układ GUI.

## Uruchomienie

Python **3.11–3.13, 64-bit**, z Tcl/Tk (standardowy instalator python.org). Lokalne środowisko obMIARowni: `.venv-obmiarownia`. Zastane `.venv313` wskazywało niedostępnego Pythona 3.15; pozostawiono je bez zmian. Jeśli `python` nie wskazuje obsługiwanej wersji, użyj pełnej ścieżki do interpretera 3.11–3.13.

```powershell
python -m venv .venv-obmiarownia
.venv-obmiarownia/Scripts/python.exe -m pip install --only-binary=:all: -c requirements-lock.txt -r requirements.txt
.venv-obmiarownia/Scripts/python.exe main.py
```

`requirements.txt` zawiera wyłącznie zależności wykonawcze. `requirements-lock.txt` jest wspólnym plikiem ograniczeń wersji (także pośrednich), używanym przez `-c`; nie instaluj go jako profilu przez `-r`. Profile testowy i budowania opisano poniżej oraz w [docs/ZALEZNOSCI.md](docs/ZALEZNOSCI.md). W PyCharm wskaż interpreter `.venv-obmiarownia/Scripts/python.exe`, plik `main.py` i katalog roboczy repozytorium. Po zainstalowaniu zależności program działa bez sieci; nie korzysta z usług zewnętrznych.

`python main.py` i `python -m obmiarownia` uruchamiają to samo GUI. Oba punkty wejścia obsługują `--version` oraz `--self-test <katalog>` (np. `python -m obmiarownia --self-test output/selftest_module`). Self-test jest częścią pakietu. Stare importy i polecenie `python -m saiyanpile` nie są obsługiwane.

## Praca — Różnica modeli

1. Wybierz tryb A (dwa TIN), B (TIN i rzędna) lub C (odniesienie z obwiedni).
2. Otwórz plik góry, wybierz powierzchnię z listy. W A analogicznie wybierz dół. Możesz użyć dwóch powierzchni z jednego pliku.
3. Naciśnij **Analiza**. Przeczytaj liczniki elementów, informacje o jednostkach/układzie, dziurach i pokryciu.
4. Wypełnienie dziur jest opcjonalne: zaznacz odpowiedni checkbox i wykonaj analizę ponownie. Bez wypełnienia dziury zostaną pominięte.
5. Jeśli A wymaga ekstrapolacji, analiza pokaże jej pole i procent góry. Zaznacz **Akceptuję ekstrapolację dołu**, aby odblokować obliczenia. Brak pokrycia blokuje również ekstrapolację. Przejście do C odbywa się wyłącznie po kliknięciu użytkownika.
6. Naciśnij **Oblicz**. Bilans to **powyżej minus poniżej**. Wyniki częściowe oraz obszary szacunkowe są opisane w komunikatach.
7. Obróć rzut co 30°. Uzupełnij tytuł i datę raportu (RRRR-MM-DD), wybierz **Eksport PDF**. Raport zachowuje ustawiony azymut i ma jasne tło do druku.
8. **Zapisz LandXML** pozwala wybrać utworzoną lub zmodyfikowaną powierzchnię. Pełny dół z ekstrapolacją wymaga wcześniejszej zgody. Źródłowe pliki nie są automatycznie nadpisywane.

Zmiana pliku, powierzchni, trybu, rzędnej lub wypełniania dziur usuwa ważność analizy i wyników. Zmiana motywu, azymutu, tytułu czy daty raportu nie zmienia geometrii. Przy małym oknie panel Analiza/Wyniki przechodzi pod dane i podgląd; formularz oraz wyniki są przewijane. Długie zadania mają oddzielny wątek i stan/postęp. Zamknięcie podczas zadania wymaga potwierdzenia; proces kończy się po ukończeniu zadania.

## Dane demonstracyjne

- `examples/piramida.xml`: góra z czterech trójkątów, podstawa 20 × 20 m, wysokość 10 m; objętość względem drugiej powierzchni = **1333,333333… m³**, poniżej = 0.
- `examples/demo.xml`: przykładowa hałda i poziome podłoże 114 m. Sztuczne dane do prezentacji interfejsu; oznaczenie EPSG jest demonstracyjne.
- Odtworzenie przykładów: `python tools/generate_demo.py`.

## Testy i pomiary

```powershell
# Osobne środowisko: aplikacja, pytest, pypdf i PyInstaller wymagany przez testy metadanych
python -m venv .venv-test
.venv-test/Scripts/python.exe -m pip install --only-binary=:all: -r requirements-test.txt
.venv-test/Scripts/python.exe -m pytest -q
.venv-test/Scripts/python.exe tools/gui_smoke.py
.venv-test/Scripts/python.exe tools/benchmark.py --size 101 --output output/benchmark_20000.json
.venv-test/Scripts/python.exe main.py --self-test output/selftest_python
```

`gui_smoke.py` otwiera okno i zapisuje zrzuty w `output/qa`. Testy obliczeń nie potrzebują działającego okna. Bieżące profile i wyniki weryfikacji: [docs/ZALEZNOSCI.md](docs/ZALEZNOSCI.md). Wcześniejszy etap przemianowania: [docs/PRZEMIANOWANIE.md](docs/PRZEMIANOWANIE.md). Historyczne pomiary poprzednika: [docs/WALIDACJA.md](docs/WALIDACJA.md).

Przyszłe dane kontrolne dodawaj do `tests/data/validation.json`; instrukcja i format znajdują się w `tests/data/README.md`. Można wskazać dwa pliki lub różne powierzchnie jednego pliku, tryb, tolerancje i oczekiwane objętości. Dużych plików nie trzeba umieszczać w repozytorium.

## Windows EXE

Docelowy pojedynczy plik po kompilacji: **`dist/obMIARownia.exe`**. Zawiera interpreter, Tcl/Tk, CustomTkinter, biblioteki obliczeniowe, czcionki i eksport PDF. Nie wymaga instalacji Pythona ani dostępu do internetu na komputerze odbiorcy.

```powershell
# Automatycznie: wykrycie Pythona 3.11-3.13 (64-bit), osobne środowisko, testy i PyInstaller
./build.ps1
# albo ze wskazaniem interpretera
./build.ps1 -PythonPath 'C:/ścieżka/do/python.exe'
# albo ręczne przygotowanie środowiska (profil zawiera też testy wykonywane przed buildem)
python -m venv .venv-build-manual
.venv-build-manual/Scripts/python.exe -m pip install --only-binary=:all: -r requirements-build.txt
.venv-build-manual/Scripts/python.exe -m pytest -q
.venv-build-manual/Scripts/python.exe -m PyInstaller --noconfirm obMIARownia.spec
.venv-build-manual/Scripts/python.exe tools/verify_branding.py
# test zbudowanej aplikacji (powstaje selftest.json, XML, PNG i PDF)
Start-Process -FilePath ./dist/obMIARownia.exe -ArgumentList '--self-test output/selftest_exe' -Wait -WindowStyle Hidden
Get-Content output/selftest_exe/selftest.json
```

Skrypt preferuje `.venv-obmiarownia`, następnie `.venv313`, dostępne interpretery, instalacje pyenv i launcher `py`. Instaluje profil `requirements-build.txt`, obejmujący aplikację i testy, z ograniczeniami wersji z `requirements-lock.txt`. Aktywne środowisko z nieobsługiwanym Pythonem nie blokuje automatycznego wyboru. Jawny `-PythonPath` jest sprawdzany przed instalacją. Środowiska budowania są oddzielone według wersji, np. `.venv-build-3.13`; stary katalog `.venv-build` pozostaje nietknięty. Instalowane są wyłącznie gotowe koła, aby brak zgodnej paczki nie uruchamiał kompilacji NumPy ze źródeł.

Wersja katalogowa: `./build.ps1 -PythonPath '…/python.exe' -OneDir`; wynik `dist/obMIARownia/obMIARownia.exe`. Alternatywnie ustaw `$env:OBMIAROWNIA_ONEDIR='1'` przed uruchomieniem PyInstaller. Wersja katalogowa ułatwia diagnostykę i wymianę bibliotek DLL. Plik pojedynczy przy starcie rozpakowuje zależności do katalogu tymczasowego, więc pierwsze uruchomienie może trwać kilka sekund. Dystrybucja nie jest podpisana cyfrowo. Zachowaj informacje licencyjne bibliotek przy dalszym udostępnianiu. Szczegóły: [docs/ARCHITEKTURA.md](docs/ARCHITEKTURA.md).

Budowanie wymaga Windows i wcześniej pobranych pakietów. Instalacja offline: przygotuj na komputerze z internetem koła dla tej samej wersji Pythona i architektury przez `python -m pip download --only-binary=:all: -r requirements-build.txt -d wheelhouse`, a potem `python -m pip install --no-index --find-links wheelhouse -r requirements-build.txt`.

Dla instalacji offline samej aplikacji użyj `-c requirements-lock.txt -r requirements.txt`, a dla testów `-r requirements-test.txt`. Profil build zawiera `pefile` do kontroli PE na Windows. Opcjonalny `tools/verify_report.py` wymaga osobnego PyMuPDF; nie jest częścią aplikacji ani zwykłego pytest. Podział zależności nie jest deklaracją zmniejszenia EXE.

## Metody i ograniczenia

Źródłowe TIN nie są odtwarzane z chmury punktów. Przecięcia trójkątów obu modeli dzielą obszar na części, na których różnica wysokości jest liniowa. Dodatnią i ujemną część całkujemy oddzielnie po przecięciu poziomem zerowym. Obwiednia i dziury używają triangulacji ograniczonej krawędziami, bez otoczki wypukłej. Ekstrapolacja bierze wysokości z najbliższych odcinków brzegu, a następnie tworzy liniową siatkę w brakującym obszarze; nie przedłuża nachylenia terenu. Każde uzupełnienie to oszacowanie, a nie odtworzenie pomierzonego terenu.

Wymagany jest jednoznaczny teren 2,5D (jedna wysokość dla XY), nie bryła z nawisami. Brak automatycznej transformacji układów, przeliczania jednostek, importu DXF oraz zapisu projektu. Wykrywane są zamknięte dziury w sumie trójkątów; luk połączonych z zewnętrzem nie można wiarygodnie rozpoznać jako ubytków. Małe lub bardzo wąskie trójkąty oraz niezgodność datum wysokościowego wymagają kontroli w danych źródłowych. Podgląd i PDF rysują wszystkie trójkąty źródłowego TIN, bez limitu 20 000 i bez sztucznych przerw. Dla gęstych siatek wyłączane są tylko linie krawędzi. Metodę oraz pomiary na rzeczywistych modelach opisano w [docs/PODGLAD.md](docs/PODGLAD.md). Dokładność geodezyjna i wydajność dla milionów trójkątów nie zostały potwierdzone.

W zakładce **Analiza** układ zadeklarowany, sugestie z wartości XY i ręczny wybór są pokazywane oddzielnie. Zakładka **Układy i osie** pozwala zadeklarować EPSG:2176–2180 oraz jawnie wskazać kolejność zapisu NE/EN. Zmiana wyboru wymaga ponownej analizy. Szacowanie działa offline przez pyproj/PROJ; nie potwierdza CRS i nie transformuje danych. Diagnostyka pozostaje w aplikacji, a sugestie nie są zapisywane jako pewne w eksporcie. Reguły, ograniczenia i pakowanie: [docs/CRS.md](docs/CRS.md).

Kod: `obmiarownia/model.py`, `landxml.py`, `crs.py`, `engine.py`, `workflow.py`, `gui.py`, `view.py`, `report.py`. Szczegółowe decyzje, źródła dokumentacji bibliotek i licencje: [docs/ARCHITEKTURA.md](docs/ARCHITEKTURA.md). Log błędów aplikacji: `%TEMP%/obMIARownia/application.log`.

## Zgodność danych

Identyfikator `SaiyanPileSpatialReference` pozostaje bez zmian w odczycie i nowych eksportach LandXML, aby zachować ręczny wybór CRS ze starszych plików. Nie jest nazwą produktu. Raport PDF pozostaje neutralny. W nagłówku używane jest logo obMIARowni, a okna i EXE korzystają z osobnej ikony; obie grafiki można podmienić narzędziem `tools/prepare_branding.py`. Nowy katalog logów nie migruje ani nie zmienia logów SaiyanPile.
