# obMIARownia 0.1.0 — przemianowanie i weryfikacja

Opis historycznego etapu. Późniejsze rozdzielenie profili instalacji i bieżące polecenia: [ZALEZNOSCI.md](ZALEZNOSCI.md).

Data: 05.12.2026. Punkt odniesienia: gałąź `main`, commit `10b6271`
(SaiyanPile 1.0.0). Przed pracą drzewo Git było czyste. Nie znaleziono
`AGENTS.md` w repozytorium ani sprawdzonych katalogach nadrzędnych.
Prace dotyczą wyłącznie kopii obMIARowni; nie zmieniano osobnego projektu
SaiyanPile, jego skrótów, logów ani danych. Nie utworzono commita.

## Zakres zmian

- Produkt: `obMIARownia`; pakiet: `obmiarownia`; EXE: `obMIARownia.exe`.
- Jedno źródło wersji: `obmiarownia/_version.py`, początkowo `0.1.0`.
- Zaktualizowano importy, testy, narzędzia, konfigurację setuptools,
  `obMIARownia.spec`, metadane PE i dokumentację.
- Windows AppUserModelID: `obMIARownia.Desktop.Application`.
  Log: `%TEMP%/obMIARownia/application.log`. Nie ma migracji logów poprzednika.
- `main.py` oraz `python -m obmiarownia` korzystają z `obmiarownia.cli`:
  bez argumentów otwierają GUI, obsługują `--version` i `--self-test <katalog>`.
  Wcześniej uruchomienie pakietu otwierało GUI bez obsługi tych przełączników.
  Zachowano dotychczasowe otwieranie GUI przy pozostałych argumentach.
- Self-test przeniesiono z `tools/selftest.py` do `obmiarownia/selftest.py`,
  aby był częścią instalowanego pakietu, a nie tylko drzewa źródeł i EXE.
- `build.ps1` preferuje `.venv-obmiarownia`, korzysta z
  `requirements-lock.txt` i `OBMIAROWNIA_ONEDIR`. Deklaracja Pythona
  w `pyproject.toml` odpowiada zakresowi dokumentacji i buildu: 3.11–3.13.
- Grafiki PNG i ICO zachowano bajtowo. Miejsce późniejszej podmiany:
  `obmiarownia/assets`; narzędzie: `tools/prepare_branding.py`.

Nie zmieniono treści `engine.py`, `model.py`, `view.py`, `report.py`
ani `workflow.py` względem poprzednich plików w `saiyanpile/`.
W imporcie LandXML zmieniły się wyłącznie komunikaty z nazwą produktu.
Nie zmieniono metod, tolerancji, wyników, trybów A/B/C ani reguł zgód.
Nie dodano przekrojów, DXF, Excela ani pustych modułów.

## Środowisko

Windows 11, wersja raportowana przez PyInstaller: 10.0.26300.
Python 3.13.7, 64-bit, lokalne `.venv-obmiarownia`.
Zastane `.venv313` wskazywało niedostępnego Pythona 3.15; pozostawiono je
bez zmian. Nowe środowisko utworzono z istniejącego interpretera 3.13.7.
Zainstalowano gotowe koła z `requirements.txt`; uzyskane wersje zależności
odpowiadają istniejącemu `requirements-lock.txt`. `pip check`: bez błędów.

Główne wersje: NumPy 2.2.6, Shapely 2.1.2, CustomTkinter 5.2.2,
Matplotlib 3.10.8, ReportLab 4.4.5, pyproj 3.7.2, Pillow 12.0.0,
pytest 9.0.1, pypdf 6.4.1, PyInstaller 6.17.0.

Izolacja blokowała sieć pip i dostęp do `init.tcl`. Instalację oraz kontrole
Tk/EXE wykonano po zatwierdzeniu uruchomienia poza izolacją. Ten sam
interpreter z dostępem do Tcl/Tk poprawnie uruchomił self-test i GUI.

## Wyniki przed i po

| Kontrola | Przed zmianami | Po zmianach |
|---|---|---|
| Pełny pytest | 104 passed, 1 skipped | 110 passed, 1 skipped |
| `main.py --version` | 1.0.0 | 0.1.0 |
| `python -m obmiarownia --version` | Nie dotyczy | 0.1.0 |
| `main.py --self-test` | `ok=true` | `ok=true` |
| `python -m obmiarownia --self-test` | Nie dotyczy | `ok=true` |
| `tools/gui_smoke.py` | Zaliczone | Zaliczone |
| Piramida, tryby A/B/C | 1333,3333333333333 m³ | Dokładnie te same wszystkie pola `Result` |
| Wheel i import z zainstalowanej kopii | Nie wykonywano | Zbudowane; wersja, zasoby i moduł self-testu dostępne |
| EXE onefile | Nie budowano w punkcie odniesienia | Zbudowane, self-test `ok=true`, kod wyjścia 0 |
| Zasoby PE | Nie wykonywano | Nazwa, wersja 0.1.0 i wszystkie klatki ICO potwierdzone |

Pominięty test: pusta lista zewnętrznych przypadków w
`tests/data/validation.json`. Nie oznacza walidacji na danych terenowych.
Pierwsze wywołanie pytest przed zmianami miało 27 błędów przygotowania
`tmp_path` przez brak katalogu nadrzędnego wskazanego `--basetemp`.
Po poprawieniu ścieżki, bez zmiany kodu, wynik wyniósł 104 passed, 1 skipped.

GUI smoke sprawdził A/B/C, oba motywy, małe okno, unieważnienie wyników
i obrót. Self-testy sprawdziły obliczenie kontrolne 2 m³, PNG, PDF,
roundtrip LandXML, CRS offline, natywne ikony okna i ustawienie AppUserModelID.
Self-test EXE dodatkowo potwierdził obecność bazy PROJ wewnątrz paczki.
Testy PDF sprawdziły jedną stronę A4, tekst i liczby, polskie znaki,
przepełnienie układu oraz brak nazw obu produktów w raporcie klienta.

Zbudowano EXE bezpośrednio przez PyInstaller ze zmienionego spec;
`build.ps1` sprawdzono składniowo, nie uruchamiano całego skryptu tworzącego
drugie środowisko. Tryb `--version` EXE sprawdzono przez kod wyjścia;
plik z `console=False` nie udostępnia zwykłego wyjścia konsolowego.
Wersję EXE niezależnie odczytano z zasobów PE.

## Zgodność i pozostałe nazwy poprzednika

`SaiyanPileSpatialReference` pozostaje identyfikatorem rozszerzenia LandXML
w odczycie oraz nowych zapisach. Nie wprowadzono nowego identyfikatora.
Stały plik `tests/data/saiyanpile_legacy.xml` powstał przed zmianami przez
oryginalny eksporter tej kopii. Test potwierdza deklarację EPSG:2176,
oddzielny ręczny CRS EPSG:2177, kolejność osi, współrzędne, wynik i ponowny zapis.

Nazwy SaiyanPile pozostają celowo w identyfikatorze formatu, nazwie wzorca
i testu zgodności, asercji neutralności PDF, informacjach o pochodzeniu
oraz archiwalnym `WALIDACJA.md`. Stary pakiet i stare polecenie modułowe
nie mają aliasu zgodności. Nie znaleziono innych zależności wymagających
zachowania starych importów.

## Artefakty i odtworzenie

Lokalne artefakty są ignorowane przez Git:

- `output/audit-before/`: XML pytest, self-test, wzorzec wyników i kopie zrzutów GUI.
- `output/audit-after/`: XML pytest, porównanie wyników, self-testy obu
  punktów wejścia i EXE; `output/qa/`: zrzuty GUI po zmianach.
- `output/branding/exe-resources.json`: wynik odczytu zasobów PE i SHA-256 EXE.
- `output/wheels/`, `output/package-test/`: wheel i jego instalacja kontrolna.
- `output/pyinstaller/`: dane diagnostyczne budowania; `dist/obMIARownia.exe`:
  pojedyncza dystrybucja Windows.

Podstawowe polecenia (z katalogu repozytorium):

```powershell
.venv-obmiarownia/Scripts/python.exe -m pytest -q
.venv-obmiarownia/Scripts/python.exe main.py --version
.venv-obmiarownia/Scripts/python.exe -m obmiarownia --self-test output/selftest_module
.venv-obmiarownia/Scripts/python.exe tools/gui_smoke.py
.venv-obmiarownia/Scripts/python.exe -m PyInstaller --noconfirm obMIARownia.spec
.venv-obmiarownia/Scripts/python.exe tools/verify_branding.py
Start-Process ./dist/obMIARownia.exe -ArgumentList '--self-test output/selftest_exe' -WindowStyle Hidden -Wait
```

## Ograniczenia i następny etap

Nie testowano czystego komputera bez Pythona, innych wersji Windows,
wszystkich DPI, systemowych dialogów i przypinania skrótów. Osobne
AppUserModelID, EXE i logi przygotowują współistnienie, ale nie wykonano
testu dwóch aplikacji uruchomionych jednocześnie. Nie budowano wariantu onedir.
Nie wykonywano nowej wizualnej oceny zrzutów ani wydruku PDF;
kontrole GUI i raportu były programowe. Nie potwierdzono niezależnej
dokładności geodezyjnej ani wymiany z docelowymi programami CAD.

Następny mały etap: oddzielenie zależności wykonawczych od narzędzi
testowania/budowania, z zachowaniem jednego odtwarzalnego zestawu wersji.
Niezależnie warto uzupełnić przypadki walidacyjne o dane z zewnętrznym
znanym wynikiem. Nie wymaga to przebudowy silnika ani GUI.
