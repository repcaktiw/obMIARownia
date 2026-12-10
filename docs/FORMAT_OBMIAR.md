# Plik projektu `.obmiar`

Rozszerzenie modelu snapshotu do wersji 2 (roboty ziemne z modelami dodatkowymi
i samodzielne profile) opisuje [Dodatkowe modele](DODATKOWE_MODELE.md).
Poniższy opis dotyczy pierwotnego modelu wersji 1 i wspólnego kontenera ZIP.

API `obmiarownia.project_file` zapisuje i odczytuje jeden pierwotny snapshot
modułu **Przekroje poprzeczne**. Nie wymaga GUI, Mesh ani parsera LandXML.
API jest już podłączone do [GUI projektu przekrojów](PROJEKT_GUI.md).
Nie dodano rewizji, importu DXF ani automatycznego ponownego przeliczenia.
Moduł Różnica modeli pozostaje bez zmian.

## Użycie

```python
from obmiarownia.earthworks_snapshot import snapshot_from_run, SnapshotPresentation
from obmiarownia.project_file import save_project, load_project, ProjectError

snapshot = snapshot_from_run(run, context=context)
save_project('output/droga.obmiar', snapshot)  # domyślnie bez załączników

opened = load_project('output/droga.obmiar')
view = SnapshotPresentation(opened.snapshot)
if view.table is not None:
    print(view.table.total_cut_volume, view.table.total_fill_volume, view.table.balance)
section = view.section(0)
details = view.details(0)
```

GUI używa dodatkowej jawnej opcji `prefer_embedded=True` przy zapisie istniejącego
projektu: poprawne, już dołączone bajty mają pierwszeństwo przed zmienionym
zewnętrznym plikiem. Fingerprint jest nadal sprawdzany. Domyślne `False` API
zachowuje wcześniejszą, konserwatywną kontrolę wskazanego pliku zewnętrznego.

Ponowny odczyt działa także w nowym procesie Pythona. Z zapisanego wyniku
można odtworzyć tabelę, wykres przekroju, szczegóły i linie 3D profili.
Pozostają zachowane kontakty, luki, obrysy, ekstrapolacje i podpory spadku,
ramki nominalne i faktyczne, profile wszystkich kandydatów oraz pełne
oryginalne komunikaty. Wynik niepełny zachowuje `table=None` i problemy;
odczyt nie tworzy brakującej tabeli ani nie zamienia braku odniesienia na zero.
Nie odtworzymy całego TIN, nowych przekrojów ani źródłowych bajtów XML z samego
snapshotu. Sam hash nie jest kopią pliku.

`load_project(..., check_sources=False)` nie czyta zewnętrznych źródeł nawet
w celu hashowania. Domyślne `check_sources=True` wykonuje wyłącznie binarną
kontrolę fingerprintów; **nie parsuje XML ani nie oblicza TIN**. Kontrola dużych
zewnętrznych plików może trwać; przyszłe GUI powinno uruchamiać ją w robotniku.

## Struktura wersji 1

```text
droga.obmiar                      # ZIP, kompresja DEFLATE
├── manifest.json
├── snapshots/result.json         # wymagany, jeden snapshot
└── attachments/<sha256>          # opcjonalne dokładne bajty XML/DXF
```

Manifest zawiera `format="obMIARownia.obmiar"`, `version=1`,
`module="cross_sections"`, UUID snapshotu, wymagany wpis snapshotu oraz listę
załączników. Wpis zawiera ścieżkę, SHA-256 i liczbę bajtów; załącznik dodatkowo
`file_id`. Wersja aplikacji, wersja modelu oraz wersja rekordu polityki są
w wymaganym snapshocie. Manifest i wymagane części mają także kontrolę CRC ZIP.
Hashe wykrywają uszkodzenia, **nie są podpisem potwierdzającym autora projektu**.

Źródła, selektory, role załączników i kontekst znajdują się w snapshocie,
objętym hashem wymaganej części. Nie wydzielono teraz osobnych `datasets`,
`sources`, `revisions`, `exports`, `imports` ani `ui.json` z propozycji technicznej:
na tym etapie nie istnieje jeszcze ich cykl życia. Rozwój wielomodułowego
projektu i rewizji wymaga jawnego rozszerzenia/wersjonowania schematu.

JSON zawiera kontrolowane rekordy `{ "kind": "...", "data": {...} }`.
Tagi są stałą, zamkniętą listą w `_snapshot_codec.py`; nie są nazwami modułów
do zaimportowania. Nie używa się pickle, eval ani dowolnego odtwarzania klas.
Pola, ich typy, warianty, liczby elementów krotek i odwołania są walidowane.
Nieznane pola i typy są błędem wersji/struktury, nie są pomijane.

Wartości float mają zapis pozwalający odtworzyć dokładne float64 silnika,
bez formatowania GUI. Kilometraż zachowuje również `station_text`.
NaN, Infinity, przepełnione liczby JSON, powtórzone klucze i niepoprawne UTF-8
są odrzucane. Nieskończony promień prostoliniowego końca klotoidy pozostaje
`null` (`None`) z zachowaniem źródłowego `INF` w metadanych. Krotki są tablicami
JSON i wracają jako krotki. Współdzielone rekordy geometrii są odczytywane jako
równe wartości; tożsamość obiektów Pythona nie jest częścią formatu.

Kontrola obejmuje m.in. UUID, rosnącą kolejność i tekst dokładnego kilometrażu,
ramki layoutu, faktyczne pobranie i kandydatów, referencje plików, selektory,
przypisania diagnostyki, zamknięcie i kategorie obszarów, zgodność pól
porównania, wierszy i odcinków, sum oraz bilansu. Sprawdzanie arytmetycznej
spójności zapisu nie zastępuje wartości nowymi i nie uruchamia silnika TIN.
Nie jest to niezależna weryfikacja poprawności historycznych pomiarów.

## Opcjonalne źródła i CAD

```python
saved = save_project(
    'output/droga.obmiar', snapshot,
    include_sources=True,
    include_cad=True,
    source_base_dir='katalog_bazowy_dotychczasowych_odwolan',
    file_paths={'xml_id': 'dane/droga.xml', 'cad_id': 'cad/edycja.dxf'},
)
```

`file_paths` jest opcjonalną mapą **istniejących identyfikatorów** `FileReference`
na jawnie wskazane lokalizacje. Nie tworzy źródła, hasha ani selektora.
Pełny `SnapshotContext` należy zarejestrować przy obliczeniu — patrz
[model snapshotu](SNAPSHOT_PRZEKROJOW.md). Nie odgaduje się indeksu powierzchni
z nazwy ani fingerprintu użytych danych przez hashowanie dowolnej późniejszej
wersji pliku.

| XML | CAD | Dołączane bajty |
|---|---|---|
| nie | nie | Tylko manifest i snapshot |
| tak | nie | Pliki źródeł z selektorów i roli `source_landxml` |
| nie | tak | Wskazane role `cad_export_2d`, `cad_export_3d`, `cad_edited` |
| tak | tak | Obie niezależne grupy |

Jeden XML w kilku rolach jest jednym odwołaniem fizycznym z kilkoma
selektorami. Identyczne bajty kilku plików są deduplikowane według SHA-256.
Role i pochodzenie CAD pozostają w kontekście snapshotu. CAD jest załącznikiem
archiwalnym: nie jest interpretowany, wykonywany ani stosowany do pól.
Zaznaczenie CAD bez zarejestrowanych plików CAD nie tworzy fikcyjnego DXF.

Dołączenie wymaga znanego SHA-256 zgodnego z aktualnie czytanymi bajtami,
a także zgodnego rozmiaru, jeśli został zapisany. Brak pliku lub fingerprintu
powoduje błąd dołączenia. Zmienione XML/DXF nie zostają przypisane dawnemu
wynikowi. Bez dołączania można zapisać snapshot z niepełnym kontekstem;
jego ograniczenia pozostają jawne.

## Odczyt i stany źródeł

`LoadedProject.snapshot` jest kompletnym, zwalidowanym modelem pamięci.
`sources` grupuje role osi/pomiaru/odniesienia według pliku:

* `external_status`: `matching`, `changed`, `missing`, `unreadable`,
  `unverified` (brak fingerprintu), `unrecorded` (brak odwołania) lub
  `not_checked` (kontrola binarna wyłączona).
* `embedded_status`: `available`, `damaged` lub `not_included`.
* `usable_copy`: zgodne źródło `external`, poprawna kopia `embedded` lub `None`.

Brak zewnętrznego XML i zmiana jego treści **nie uszkadzają snapshotu**.
Również przy zmienionym źródle zgodna dołączona kopia pozostaje dostępna.
Nie podmienia się fingerprintów i nie odczytuje automatycznie nowego TIN.
`opened.read_attachment(file_id)` zwraca ponownie zweryfikowane bajty,
bez rozpakowywania ich do pliku.

Brak/uszkodzenie snapshotu, manifestu, jego odwołań lub nieobsługiwana wersja
powodują `ProjectError` / `UnsupportedProjectVersion`, bez udostępnienia
częściowego projektu jako poprawnego. Uszkodzone **bajty opcjonalnego
załącznika** są izolowane: wynik otwiera się, wpis ma `available=False`,
a `warnings` opisuje problem. Błędne odwołanie załącznika w wymaganym indeksie
jest błędem struktury projektu. Limity bezpieczeństwa i niebezpieczne ścieżki
blokują odczyt niezależnie od opcjonalności elementu.

## Przenoszenie i „Zapisz jako”

Zewnętrzne ścieżki zapisuje się względem katalogu projektu. Dla nowego
snapshotu `source_base_dir` określa bazę dotychczasowych odwołań; domyślnie
jest nią katalog docelowy. Nie należy zakładać, że domyślną bazą jest cwd.
Dla `LoadedProject` domyślną bazą jest katalog starego projektu:

```python
opened = load_project('stary/droga.obmiar')
save_project('nowy/droga.obmiar', opened, include_sources=True, include_cad=True)
```

Nowe ścieżki są przeliczane bez zmiany fingerprintów ani selektorów.
Przy braku zewnętrznego pliku zapis może zachować jego istniejącą, zgodną
kopię z poprzedniego projektu. Gdy plik zewnętrzny istnieje, ale jest zmieniony,
próba jego dołączenia kończy się błędem; nie zastępujemy go niejawnie inną wersją.
Trzeba wskazać zgodną kopię albo wybrać zapis bez dołączania tej grupy.

Między różnymi woluminami Windows `relpath` może być niemożliwe. Wtedy
`relative_path=None`: pozostają nazwa, fingerprint, selektory i ewentualna kopia
w kontenerze, a ostrzeżenie wskazuje potrzebę ponownej lokalizacji źródła.
Nie dodajemy automatycznie absolutnego fallbacku. Historyczne ścieżki w
metadanych silnika pozostają informacją diagnostyczną i nie służą do szukania
plików. Do kolejnego zapisu można podać `file_paths`.

Zewnętrzna wskazówka `../dane/plik.xml` jest dopuszczalną ścieżką względną
poza katalogiem projektu; nie jest nazwą elementu ZIP. Nazwy elementów ZIP
nie dopuszczają `..`, ścieżek bezwzględnych, dysków, backslash, duplikatów,
linków ani szyfrowania. Nie wywołuje się `extract`/`extractall`.

## Bezpieczny zapis i limity

Domyślnie istniejący cel nie jest nadpisywany (`overwrite=False`). Jawne
`overwrite=True` nadal odrzuca nierozpoznany plik, nowszy kontener lub
nieobsługiwany/uszkodzony wymagany snapshot.

Zapis przygotowuje pełny ZIP tymczasowy w katalogu docelowym, zamyka go,
wykonuje `fsync`, ponownie odczytuje i weryfikuje snapshot oraz załączniki,
a dopiero potem używa `os.replace`. Błąd zapisu, kontroli, brak miejsca,
blokada lub przerwanie przed podmianą zachowują poprzedni plik. Plik tymczasowy
jest sprzątany w `finally`, o ile system plików na to pozwala. Nie jest to
gwarancja odporności nośnika na awarię zasilania ani mechanizm blokady
współbieżnych edytorów. Sprawdzamy zmianę rozmiaru/czasu celu przed podmianą.

Domyślne limity: 512 elementów ZIP, manifest 1 MiB, snapshot 128 MiB,
pojedynczy załącznik 512 MiB, łączny deklarowany rozmiar 2 GiB,
głębokość rekordów 128. Obsługiwane są DEFLATE i elementy bez kompresji.
Snapshot JSON i wybrane załączniki są przetwarzane w pamięci, więc koszt RAM
może być znacznie większy niż rozmiar skompresowanego pliku. Nie potwierdzono
obsługi dużych projektów na granicach tych limitów.

## Testy

```powershell
.venv-obmiarownia/Scripts/python.exe -m pytest tests/test_project_file.py -q
.venv-obmiarownia/Scripts/python.exe -m pytest -q -rs
```

Testy podstawowe nie wymagają `_DATA` ani `_INFO`. Sprawdzają rzeczywiste
archiwa, dokładne wartości i geometrię, odczyt w nowym procesie, cztery opcje
załączników, jeden XML w wielu rolach, brak/zmianę źródeł, przeniesienie,
zapis jako, błędy JSON/typów/odwołań/hashy, uszkodzenia opcjonalnych kopii,
nowsze wersje, niebezpieczne ścieżki, przerwanie i błędy przed podmianą.
Zapis źródeł nie oznacza potwierdzenia ich poprawności pomiarowej, a przechowanie
DXF nie oznacza importu obrysów ani niezależnej kontroli CAD.

Weryfikacja etapu: Python 3.13.7 / Windows. Punkt odniesienia: 809 passed,
1 skipped; po zmianach: 865 passed, 1 skipped. Pominięcie dotyczy istniejącej
pustej listy `tests/data/validation.json`. Testy pliku projektu: 56 passed;
łącznie z modelem snapshotu przy niedostępnym lokalnym `_DATA`: 93 passed.
`pip check` i `git diff --check` zaliczone. Nie dodano zależności, nie
przebudowywano EXE ani nie testowano GUI projektu w etapie 1b.
Późniejsze podłączenie i kontrolę GUI opisuje [PROJEKT_GUI.md](PROJEKT_GUI.md).
