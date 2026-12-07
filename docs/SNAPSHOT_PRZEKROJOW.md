# Snapshot wyników przekrojów — etap 1a formatu `.obmiar`

`obmiarownia.earthworks_snapshot` udostępnia niemutowalny model wyniku
oraz adapter `EarthworksRun → EarthworksSnapshot`. Model działa w pamięci:
**sam model pamięci nie jest plikiem `.obmiar` ani schematem JSON/ZIP**.
Ten moduł nie realizuje operacji plikowych, importu DXF, rewizji ani GUI projektu.
Nie zmieniono silnika, eksportera DXF ani działania Różnicy modeli.

Etap 1b dodaje osobne [API pliku `.obmiar`](FORMAT_OBMIAR.md): wersjonowany
ZIP/JSON, kontrolę spójności i opcjonalne kopie XML/CAD. Nie zmienia adaptera
snapshotu. Kolejny etap podłącza [GUI projektu](PROJEKT_GUI.md), bez importu DXF.
Poniższe ograniczenia
etapu 1a dotyczą samego modelu pamięci.

Podstawa projektu: lokalna propozycja
`_INFO/Projekt_formatu_obmiar_i_importu_DXF.md`, etapy 1a i 15.
Do użycia i testowania tego modułu `_INFO` nie jest potrzebne.

## API

```python
from obmiarownia.earthworks_snapshot import snapshot_from_run, SnapshotPresentation

# run to istniejący wynik run_earthworks(...), również niepełny.
saved = snapshot_from_run(run)
view = SnapshotPresentation(saved)

if view.table is not None:
    print(view.table.total_cut_volume, view.table.total_fill_volume, view.table.balance)
section = view.section(0)          # indeks, nigdy zaokrąglony tekst kilometrażu
row_text = view.table_values(0)    # obecny formatter; tylko prezentacja
details = view.details(0)         # pełne rekordy i oba przyległe odcinki
lines_3d = section.profile_spans_3d('measurement')

# Opcjonalny podgląd poza produkcyjnym GUI:
from obmiarownia.cross_section_view import draw_section
# draw_section(matplotlib_axes, section, dark=False)
```

Adapter nie czyta żadnych plików, nie tworzy Mesh i nie wywołuje obliczeń.
Kopiuje istniejące pola oraz tabelę, włącznie z zapisanym bilansem. Nie
odbudowuje tabeli przez `build_earthworks_table()` i nie poprawia historycznych
wyników nowym silnikiem. Metoda `profile_spans_3d()` jedynie osadza zapisane
punkty domiar/H w zapisanej ramce; nie przecina TIN ani nie interpoluje braków.

`complete=False` zachowuje wszystkie przekroje, geometrię częściową, problemy
i `table=None`. Prezentacja nie tworzy pozornej tabeli przez pomijanie wierszy.
`table_values()` może pokazać zachowane pola częściowe ze statusem niepełnym;
kolumny nieistniejących odcinków są puste. Poprawne zero jest odrębne od
`measurement_missing=True` i nie wymaga wymyślania alertu.

## Rekordy

| Rekord | Dane |
|---|---|
| `EarthworksSnapshot` | Wersja modelu 1, moduł `cross_sections`, UUID snapshotu, wersja aplikacji, ustawienia, źródła, oś, przekroje, tabela, layout, pełna diagnostyka i czas pierwotnego obliczenia. |
| `SavedSettings`, `SavedRules` | Dokładne wartości zakresu, krok, tryb, punkty trasy, zakres domiarów, polityka zastępstw; konwencje i zapisane progi numeryczne. `record_version` wersjonuje rekord polityki, nie jest historycznym numerem wersji całego silnika. |
| `SnapshotContext`, `BoundaryProvenance` | Pochodzenie obu granic (`axis`, `user`, `api`, `unknown`), użyte i źródłowe wartości, opcjonalny tekst wpisu i prezentacji. |
| `FileReference`, `SourceSelection` | Plik i jego fingerprint oddzielnie od roli, indeksu, nazwy wybranej osi/powierzchni oraz opcjonalnych metadanych katalogowych powierzchni. Jeden plik może mieć kilka ról i selektorów. |
| `SavedModelInfo` | Nazwa, pierwotna ścieżka diagnostyczna, jednostka, CRS źródłowy i ręczny, deklaracja CRS, kolejność i podstawa osi, uwagi, status modyfikacji i liczby punktów/ścian. Bez tablic TIN. |
| `SavedAxis`, `SavedAxisSegment` | Katalog osi i profili, metadane XML, segmenty prostych/łuków/klotoid wraz z pochodzeniem długości i kilometrażu oraz pełne komunikaty importu. Bez cache i bez wyboru niwelety. |
| `SavedSection` | UUID przekroju, dokładny tekst kilometrażu, nominalna i faktyczna ramka, profile, porównanie, pola, próbkowanie zastępcze, status, diagnostyka i problemy. |
| `SavedTable` | Kopia wszystkich wierszy i odcinków, sum oraz bilansu; pierwszy wiersz nie ma poprzedzającego odcinka. Diagnostyka odcinków zachowuje indeks i kilometraż przekroju pochodzenia. |
| `GeometryBinding` | Jawne pochodzenie geometrii i efektywnych pól: w tym etapie wyłącznie `engine` oraz status `source_result`. Nie oznacza aktualnej geometrii po przyszłej edycji CAD. |
| `AttachmentReference` | Odwołanie do pliku, rola `source_landxml`, `cad_export_2d`, `cad_export_3d` lub `cad_edited`, opcjonalne powiązanie ze snapshotem i przekrojami. Bez bajtów. |
| `SnapshotPresentation`, `SectionDetails` | Odczyt tabeli, wybranego przekroju, pełnych rekordów szczegółów i obu przyległych odcinków. Bez widżetów i zmiany produkcyjnego GUI. |

Wewnątrz snapshotu ponownie wykorzystano istniejące **niemutowalne rekordy
wartościowe** `TerrainProfile`, `ProfileComparison`, `ProfileSampling`,
`SectionFrame`, `EarthworksRow` i ich składowe. Nie zawierają Mesh.
Adapter tworzy ich niezależne kopie przez jawną listę dozwolonych typów.
Współdzielone rekordy w kopii zachowują wspólną tożsamość — np. faktyczna ramka
obu modeli i wybranego kandydata jest tą samą zapisaną ramką.

Zachowane są surowe profile TIN i odrębne odcinki porównania, w tym
`gap_bridge`, `reference_extrapolation`, podpory spadków i kotwice, pochodzenie
ścian, kontakty punktowe, luki i ich topologia, zakresy porównane i nieporównane,
przecięcia i obrysy. Sampling zawiera także profile wszystkich zbadanych
kandydatów, błędy kandydatów, pominięte przesunięcia i przyczynę wyboru.
Nie usuwa się powtórzeń diagnostyki ani nie zastępuje oryginalnych komunikatów
terminologią prezentacyjną. Skróty tabeli nie zastępują danych technicznych.

## Pochodzenie wejścia i granic

Sam `EarthworksRun` **nie zachowuje** indeksów powierzchni, hashy plików ani
decyzji formularza o pochodzeniu granic. Nie da się ich bezpiecznie odgadnąć
z nazwy modelu czy równości liczby z końcem osi. Domyślny snapshot zapisuje
nieustalone dane jawnie i wymienia braki w `provenance_limitations`.
Indeks osi jest dostępny z `AlignmentInfo` i pozostaje zachowany.

Wywołujący może przekazać kontekst zarejestrowany przy obliczeniu:

```python
from obmiarownia.earthworks_snapshot import (
    SnapshotContext, BoundaryProvenance, FileReference, SourceSelection,
)

# Przykład wywołania API: granice świadomie przekazane jako argumenty.
context = SnapshotContext(
    start=BoundaryProvenance(run.settings.start, 'api', run.axis.info.station_start),
    end=BoundaryProvenance(run.settings.end, 'api', run.axis.station_end),
    # files=(...), selections=(...), attachments=(...) — fakty z chwili obliczeń
)
saved = snapshot_from_run(run, context=context)
```

Dla przyszłej integracji GUI `BoundaryInput.from_axis` rozróżnia oś i wpis
użytkownika. Do snapshotu należy przekazać dokładną **użytą** wartość; sam
zaokrąglony `text` nie wystarcza. `entered_text` jest opcjonalny: jeśli pierwotny
wpis nie został zachowany, nie należy go odtwarzać z tekstu po formatowaniu.

Kontekst sprawdzany jest wobec użytych granic i znanego indeksu osi oraz nazw
modeli. Adapter sprawdza unikalność ról/plików, odwołania do plików i zapis
SHA-256. Indeksów powierzchni i hashy **nie weryfikuje z XML**: caller odpowiada
za ich powiązanie z obliczeniem. Hash odczytany dopiero przy zapisywaniu projektu
nie jest dowodem tożsamości dawnych danych. Ścieżki diagnostyczne osi/modeli
mogą być absolutne; są historyczną informacją, nie automatycznym wskazaniem
pliku do otwarcia. `FileReference.relative_path` jest osobnym odwołaniem.

XML i CAD mają odrębne role załączników. Przyszłe opcje „Dołącz dane źródłowe”
i „Dołącz pliki CAD” mogą wybierać je niezależnie. Obecny adapter nie czyta,
nie dołącza, nie kopiuje ani nie weryfikuje bajtów tych plików. Nie ma jeszcze
obsługi „Zapisz jako” i przeliczania względnych lokalizacji.

## Precyzja i odstępstwa od propozycji technicznej

* Wartości float zachowują dokładne wartości silnika, bez zaokrąglania.
  `station_text=repr(station)` przechowuje pełny tekst dziesiętny odpowiadający
  float, obok nominalnej wartości liczbowej. Tekst GUI nie jest identyfikatorem.
* Prostoliniowy koniec klotoidy ma w silniku promień `+inf`. W rekordzie
  `SavedAxisSegment` zapisano go jako `None`, wyłącznie w polu promienia końca
  klotoidy; znaczenie jest jawne. Oryginalny zapis `INF` pozostaje w atrybutach
  XML. Nie zamieniono go na duży skończony promień ani na zero.
  Pozostałe wartości kopiowanych rekordów muszą być skończone.
* Nie duplikowano całej hierarchii niezmiennych rekordów geometrii w drugim
  zestawie klas. Kodek etapu 1b wprowadza jawny schemat i mapowanie
  tych rekordów; sam model pamięci nie obiecuje automatycznej migracji
  klas Pythona ani nie jest deserializatorem dowolnych nazw klas.
* Jest UUID snapshotu i UUID każdego przekroju, niezależny od kilometrażu
  oraz nazw warstw DXF. Nowa adaptacja tego samego run tworzy nową tożsamość.
  Nie ma jeszcze projektu, datasetów, rejestru eksportów ani UUID rewizji.
  Identyfikatory plików dostarcza caller; w tym etapie nie wymuszamy UUID.

## Przyszłe rewizje i ograniczenia

Snapshot opisuje wyłącznie pierwotny wynik silnika. Przyszła rewizja CAD musi
przechować efektywne pola, edytowane obrysy i status ich położenia osobno od
źródłowych profili oraz powiązać je z UUID przekrojów tego snapshotu. Będzie
też wymagała rozróżnienia źródłowego i efektywnego braku pomiaru.
Nie wolno podmienić samych pól tabeli i prezentować pierwotnych wielokątów lub
pól w tytule wykresu jako aktualnego wyniku CAD. Obecny `GeometryBinding`
nie oferuje takiej operacji; obsługuje wyłącznie spójny wynik silnika.

Bez XML można odtworzyć zapisaną tabelę, wybrać ten sam przekrój, pokazać
geometrię i pełne szczegóły oraz uzyskać linie 3D z faktycznego pobrania.
Nie można uzyskać pełnego widoku TIN, nowych przekrojów, ponownego obliczenia
ani geometrii niwelety. Nie podłączono snapshotu do eksportera DXF: zachowano
potrzebne dane, ale plan osi wymaga przyszłego adaptera zapisanych segmentów.
Nie potwierdzono kosztów pamięci dla bardzo dużych zbiorów; profile kandydatów
są zachowywane w całości, a wspólne rekordy kopiowane tylko raz.

`module='cross_sections'` określa zakres pierwszej wersji. Różnica modeli
może później otrzymać osobny typ snapshotu i discriminator w manifestach;
nie należy wciskać jej wyników w profile przekrojów ani tworzyć pustej osi.

## Testy

```powershell
.venv-obmiarownia/Scripts/python.exe -m pytest tests/test_earthworks_snapshot.py -q
.venv-obmiarownia/Scripts/python.exe -m pytest -q -rs
```

Małe przypadki analityczne, wersjonowane synt1/synt2, łuki i klotoidy działają
bez lokalnych `_DATA` i `_INFO`. Sprawdzane są fizyczne punkty i wielokąty,
pola, objętości i bilans; brak pomiaru, poprawne zero, niepełne wyniki, błędy,
rozłączność, dziura, ekstrapolacja, kontakt punktowy, zastępstwo, precyzja,
źródła i pełne oryginalne komunikaty. Test usuwa XML przed adaptacją, blokuje
Mesh/odczyt/obliczenia i potwierdza zwolnienie oryginalnych Mesh przez słabe
referencje. Istniejący renderer rysuje saved section na Figure bez GUI.
Testy etapu 1a nie obejmują zapisu–odczytu `.obmiar`, edycji CAD ani otwarcia
projektu w produkcyjnym GUI. Zapis–odczyt ma osobne testy etapu 1b opisane
w [FORMAT_OBMIAR.md](FORMAT_OBMIAR.md), a podłączenie do GUI w [PROJEKT_GUI.md](PROJEKT_GUI.md).
Edycja/import CAD nadal nie są zaimplementowane.
