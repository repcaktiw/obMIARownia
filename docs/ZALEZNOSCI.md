# Zależności i odtwarzanie środowisk obMIARowni

Aktualizacja raportów robót ziemnych (07.12.2026): dodano wykonawcze
`openpyxl==3.1.5` (MIT/Expat) oraz pośrednie `et-xmlfile==2.0.0` (MIT).
Constraints przypinają obie wersje, spec pakuje metadane i licencje.
PDF nadal korzysta z istniejącego ReportLab i fontów Matplotlib.
Kontrolny build onedir wykonano w `output/report-build`; opis i weryfikacja:
[RAPORT_ROBOT_ZIEMNYCH.md](RAPORT_ROBOT_ZIEMNYCH.md).

Stan i weryfikacja: 05.12.2026, Windows 11 (10.0.26300), Python 3.13.7 x64.
Repozytorium: `KW_obMIARownia`, gałąź `main`. Zachowano zastane
niezacommitowane przemianowanie i nowe grafiki. Nie znaleziono `AGENTS.md`
w repozytorium ani sprawdzonych katalogach nadrzędnych. Bez commita.

## Profile

Zachowano pip, venv i istniejące dynamiczne zależności setuptools.
Nie dodano menedżera zależności ani równoległych list w extras.

| Plik | Przeznaczenie |
|---|---|
| `requirements.txt` | Wyłącznie aplikacja: NumPy, Shapely, CustomTkinter, Matplotlib, ReportLab, defusedxml, Pillow, pyproj, ezdxf |
| `requirements-test.txt` | Profil aplikacji oraz pytest, pypdf i PyInstaller wymagany przez testy zasobów Windows |
| `requirements-build.txt` | Profil testowy, setuptools jako backend dystrybucji Python oraz jawne pefile dla kontroli EXE na Windows |
| `requirements-lock.txt` | Wspólne ograniczenia wersji bezpośrednich i pośrednich; wybór instalowanych pakietów należy do profilu |

`pyproject.toml` nadal odczytuje zależności z `requirements.txt`, dlatego
instalowany pakiet nie wymaga pytest, pypdf ani PyInstallera. Wersja aplikacji
pozostaje w jednym miejscu. W etapie DXF dodano ezdxf 1.4.5 i pośrednie
typing_extensions 4.16.0 do ograniczeń. Pozostałe wersje zachowano.
Instalacja uzupełniająca istniejącego środowiska: `python -m pip install
-c requirements-lock.txt -r requirements.txt`. Zależność DXF nie wymaga
AutoCAD/TrueView ani dodatkowego menedżera pakietów. Metadane i licencje obu
nowych bibliotek dodano do spec PyInstaller; EXE nie przebudowano w tym etapie.

PyInstaller występuje w profilu testowym celowo:
`tests/test_branding.py` wywołuje `tools.windows_version.windows_version_info`,
które importuje `PyInstaller.utils.win32.versioninfo`. Usunięcie go ze
środowiska testowego zepsułoby dwa istniejące przypadki. Nie wprowadzono
pomijania tych testów. Na Windows PyInstaller instaluje także pefile i
setuptools pośrednio; profil budowania deklaruje je jawnie zgodnie z użyciem.
Profil budowania zawiera testy, bo `build.ps1` wymaga ich zaliczenia przed EXE.

Pozostawiono wszystkie zależności pośrednie potrzebne przez biblioteki
wykonawcze, zasoby i spec PyInstaller, m.in. darkdetect, fonttools,
python-dateutil, tzdata oraz certifi. `pefile` i `pywin32-ctypes` mają
warunek Windows w ograniczeniach; bezpośrednia deklaracja pefile w profilu
budowania również jest warunkowa. Nie zmieniono konfiguracji spec ani
wykluczeń pakowania.

PyMuPDF to opcjonalna zależność `tools/verify_report.py` do renderowania PDF
na potrzeby QA. Nie jest potrzebny do eksportu PDF, self-testu, pytest ani
budowania EXE. Nie instalowano go i nie uruchamiano tego narzędzia w tym
etapie. Jeśli jest potrzebne, należy osobno dobrać i zapisać jego wersję dla
środowiska QA; obecny zestaw przypiętych wersji go nie obejmuje.

## Instalacja i uruchomienie

Wymagany jest Python 3.11–3.13, 64-bit, z Tcl/Tk. Tkinter, ctypes i pozostałe
moduły biblioteki standardowej nie są pakietami pip. Build EXE wymaga Windows.
Zweryfikowano Python 3.13.7; nie wykonano macierzy innych wersji i systemów.
Polecenia poniżej zakładają katalog główny repozytorium oraz właściwe `python`.
W razie potrzeby zastąp je pełną ścieżką do interpretera.

Sama aplikacja z drzewa źródeł:

```powershell
python -m venv .venv-run
.venv-run/Scripts/python.exe -m pip install --only-binary=:all: -c requirements-lock.txt -r requirements.txt
.venv-run/Scripts/python.exe main.py --version
.venv-run/Scripts/python.exe -m obmiarownia --self-test output/selftest-run
.venv-run/Scripts/python.exe -m obmiarownia
```

Instalacja pakietu jest również dostępna przez
`python -m pip install -c requirements-lock.txt .`. Backend setuptools działa
wtedy w tymczasowej izolacji PEP 517, nie jako zależność uruchomieniowa.
Do budowania wheel z przypiętym backendem użyj profilu budowania i
`python -m pip wheel --no-build-isolation --no-deps .`.

Pełny zestaw testów:

```powershell
python -m venv .venv-test
.venv-test/Scripts/python.exe -m pip install --only-binary=:all: -r requirements-test.txt
.venv-test/Scripts/python.exe -m pytest -q
.venv-test/Scripts/python.exe -m obmiarownia --self-test output/selftest-test
```

Automatyczny build (tworzy `.venv-build-3.13` przy Pythonie 3.13):

```powershell
./build.ps1 -PythonPath 'C:/sciezka/do/python.exe'
# albo automatyczne wykrycie interpretera:
./build.ps1
.venv-build-3.13/Scripts/python.exe tools/verify_branding.py
Start-Process ./dist/obMIARownia.exe -ArgumentList '--self-test output/selftest-exe' -WindowStyle Hidden -Wait
Get-Content output/selftest-exe/selftest.json
```

Skrypt instaluje teraz `requirements-build.txt` zamiast instalowania całego
pliku ograniczeń przez `-r`. Nadal uruchamia pytest przed PyInstallerem,
zachowuje wybór interpretera, wariant `-OneDir` i nazwę `obMIARownia.exe`.
Przy ręcznym przygotowaniu środowiska użyj:

```powershell
python -m venv .venv-build-manual
.venv-build-manual/Scripts/python.exe -m pip install --only-binary=:all: -r requirements-build.txt
.venv-build-manual/Scripts/python.exe -m pytest -q
.venv-build-manual/Scripts/python.exe -m PyInstaller --noconfirm obMIARownia.spec
```

Profil testowy automatycznie dołącza `-c requirements-lock.txt`, a profil
budowania dziedziczy to ograniczenie. Dla samej aplikacji podaj `-c` jawnie.
Nie używaj `-r requirements-lock.txt` jako sposobu wyboru środowiska:
zainstalowałoby to również narzędzia zbędne do uruchomienia aplikacji.
Ograniczenia nie mają hashy i nie stanowią uniwersalnego locka dla wszystkich
systemów oraz wersji Pythona; ich odtworzenie sprawdzono w opisanym środowisku.

## Instalacja offline

Przygotuj wheelhouse dla docelowego systemu, architektury i Pythona:

```powershell
python -m pip download --only-binary=:all: -r requirements-build.txt -d wheelhouse
python -m pip install --no-index --find-links wheelhouse -c requirements-lock.txt -r requirements.txt
# zamiast ostatniej komendy, dla testów lub buildu:
python -m pip install --no-index --find-links wheelhouse -r requirements-test.txt
python -m pip install --no-index --find-links wheelhouse -r requirements-build.txt
```

Automatyczny skrypt można uruchomić z tym samym lokalnym źródłem:

```powershell
$env:PIP_NO_INDEX = '1'
$env:PIP_FIND_LINKS = (Resolve-Path wheelhouse).Path
./build.ps1
```

Po sesji offline usuń te zmienne ze swojej powłoki, jeśli chcesz ponownie
korzystać z indeksu pip. Podział profili sam w sobie nie oznacza mniejszego EXE.

## Wykonana weryfikacja

Przed zmianami użyto istniejącego `.venv-obmiarownia`:

```powershell
.venv-obmiarownia/Scripts/python.exe -m pip check
.venv-obmiarownia/Scripts/python.exe -m pytest -q --basetemp output/dependencies/before/pytest-temp -o cache_dir=output/dependencies/before/pytest-cache --junitxml=output/dependencies/before/pytest.xml
.venv-obmiarownia/Scripts/python.exe main.py --version
.venv-obmiarownia/Scripts/python.exe -m obmiarownia --self-test output/dependencies/before/selftest
```

Po zmianach utworzono trzy nowe środowiska: `.venv-runtime-check`,
`.venv-test-check` oraz `.venv-build-3.13` (ostatnie przez `build.ps1`).
Pakiety pobrano raz do `output/dependencies/wheelhouse`, a wszystkie trzy
instalacje przeprowadzono offline. Istniejącego środowiska nie odchudzano.
Instalacja profilu wykonawczego nie odinstaluje narzędzi dodanych wcześniej;
do uzyskania czystego runtime należy utworzyć nowe venv.

| Kontrola | Przed | Po |
|---|---|---|
| Python | 3.13.7 x64 | 3.13.7 x64 we wszystkich nowych środowiskach |
| pytest | 110 passed, 1 skipped | 110 passed, 1 skipped w profilu testowym i podczas pełnego buildu |
| pip check | Bez błędów | Bez błędów w każdym z trzech środowisk |
| main.py / moduł --version | 0.1.0 dla sprawdzonego main.py | 0.1.0 dla obu punktów wejścia i zainstalowanego pakietu |
| Self-test | ok=true | ok=true w runtime, testowym i EXE |
| Build Windows | Nie powtarzano przed tym etapem | Pełny build.ps1 zakończony kodem 0; dist/obMIARownia.exe |
| Zasoby PE | Nie powtarzano przed tym etapem | Wersja, nazwa produktu i wszystkie rozmiary ikon potwierdzone |

Jedyny pominięty test ma pustą listę zewnętrznych przypadków w
`tests/data/validation.json`; nie dodano nowych pominięć. Self-testy sprawdziły
Tk, PNG, neutralny PDF, roundtrip LandXML, CRS offline oraz natywne ikony.
Self-test EXE potwierdził lokalną bazę PROJ wewnątrz paczki i zakończył się
kodem 0. Nie zastępuje to niezależnej walidacji geodezyjnej.

W czystym runtime potwierdzono brak modułów pytest, pypdf, PyInstaller i
pefile. Dodatkowo zbudowano i zainstalowano pakiet przez pip z izolowanym
backendem. Uruchomienie `python -I -m obmiarownia --self-test ...` korzystało
z zainstalowanej kopii, bez importowania pakietu z katalogu roboczego.
Metadane Requires-Dist zawierają dokładnie osiem bibliotek wykonawczych;
wszystkie trzy grafiki są dostępne w zainstalowanej kopii.

Porównanie SHA-256 potwierdziło brak zmian wszystkich 18 plików aplikacji,
punktu wejścia i grafik względem początku tego etapu. Nie zmieniono testów,
algorytmów, GUI, formatów ani zachowania aplikacji. `git diff --check`: OK.

Wyniki XML pytest, self-testy i listy pakietów zapisano lokalnie w
`output/dependencies/before` i `output/dependencies/after`. Kontrola PE:
`output/branding/exe-resources.json`. Artefakty są ignorowane przez Git.

Nie testowano Pythona 3.11/3.12, innych systemów, czystego komputera bez
Pythona ani wariantu onedir. Instalacja pip i kontrole Tcl/Tk wymagały
zatwierdzonego dostępu poza izolacją. Nie przeprowadzano ponownego testu
wizualnego GUI ani opcjonalnego renderowania przez PyMuPDF; wykonano
programowe kontrole okna w self-testach oraz istniejące testy PDF.
