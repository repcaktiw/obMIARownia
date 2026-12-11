# Eksport przekrojów do DXF

Aktualne zasady dodatkowych modeli, dokładnego łączenia ich fragmentów,
kolorowej legendy 2D/3D i kontroli CAD opisuje
[DODATKOWE_MODELE.md](DODATKOWE_MODELE.md#ciągłe-polilinie-i-legenda-dxf).

## Zakres i użycie

Eksporter zapisuje dwa pliki **DXF 2007 (AC1021), w metrach** (`$INSUNITS=6`,
`$MEASUREMENT=1`). Korzysta wyłącznie z gotowego `EarthworksRun`: nie przecina
ponownie TIN, nie zmienia profili, pól, klasyfikacji, reguł luk i ekstrapolacji,
polityki zastępstw ani kilometrażu tabeli. Niepełny wynik obliczeń podstawowych
jest odrzucany. Częściowy profil dodatku może być eksportowany: zachowuje
jednoznaczne fragmenty i przerwy konfliktów wysokości, bez ich łączenia.
Alerty braku pomiaru, rozłączności i zastąpienia profilu nie blokują kompletnego
wyniku z zachowaną diagnostyką.

W GUI: oblicz przekroje, następnie **Eksport DXF…**. Domyślna nazwa pochodzi
od nazwy pliku pomiarowego. Dla `pomiar.xml` powstają:

- `pomiar_przekroje_2D.dxf`;
- `pomiar_profile_3D.dxf`.

Użytkownik wybiera lokalizację i może świadomie zmienić wspólną nazwę bazową.
Wskazanie nazwy zakończonej `_przekroje_2D.dxf` lub `_profile_3D.dxf` nie dubluje
sufiksów. Potwierdzenie zastąpienia wymienia oba istniejące cele. Eksport działa
w tle i jest niedostępny po zmianie ustawień do ponownego obliczenia wyniku.

```python
from obmiarownia.dxf_export import export_sections_dxf

# Nazwa bazowa odpowiada plikowi pomiarowemu; katalog wybiera wywołujący.
files = export_sections_dxf(run, "output/pomiar")
last = export_sections_dxf(run, "output/pomiar_koniec", indices=[len(run.sections)-1])
```

API nie nadpisuje plików domyślnie (`overwrite=False`). Oba dokumenty są
budowane i kontrolowane przed zapisem. Najpierw powstają pliki tymczasowe
w katalogu docelowym, potem każdy jest osobno publikowany przez zastąpienie.
**Para nie jest transakcją**: blokada drugiego pliku może pozostawić pierwszy
już zapisany. Przy błędzie nie zgłaszamy sukcesu; trzeba sprawdzić oba cele.
Pliki tymczasowe są sprzątane.

## Identyfikatory i warstwy

Obowiązują [aktualne założenia DXF](../_INFO/Zalozenia_DXF_przekroje.md).
Identyfikator pochodzi z pełnego kilometrażu nominalnego, niezależnie od
prezentacyjnego `format_chainage()`. Minimum cztery cyfry części całkowitej,
ułamek po kropce bez końcowych zer, minus przed wartością bezwzględną:

| Kilometraż [m] | ID |
|---|---|
| 0 | `0000` |
| 25 | `0025` |
| 1000 | `1000` |
| 100.319 | `0100.319` |
| 10101.200099 | `10101.200099` |
| -25 | `-0025` |
| -0.001 | `-0000.001` |
| 112.0830532 | `0112.0830532` |

Pełny dziesiętny zapis wartości silnika od razu zapewnia dostępną precyzję;
nie ma etapu zaokrąglania do 0,01 m. Nie dodajemy `_02` ani `_03`. Jeśli nawet
pełne zapisy kolidują, eksport przerywa się z numerami przekrojów i diagnostyką.
Kontrola obejmuje cały wynik, także przed eksportem podzbioru. Odrzucane są
wartości nieskończone i nazwy warstw przekraczające 255 znaków.

| Sufiks `<ID>_...` | Zawartość |
|---|---|
| `WYKOP` | Zamknięte obrysy wykopu i osobne HATCH w 2D; obrysy 3D |
| `NASYP` | Zamknięte obrysy nasypu i osobne HATCH w 2D; obrysy 3D |
| `pomiar`, `odniesienie` | Rzeczywiste fragmenty profili |
| `pomiar_luki`, `odniesienie_luki` | Gotowe połączenia wewnętrznych dziur z silnika |
| `odniesienie_ekstrapolacja` | Gotowe przedłużenia po spadku z silnika |
| `opis` | Kilometraże, pola, przesunięcie pobrania, alerty i legenda |
| `ramka` | Ramki, oś widoku, podziałki i podpisy domiarów/rzędnych |
| `linia_przekroju` | Linia przekroju w planie XY w pliku 3D |

Obie warstwy obliczeniowe istnieją również przy polach zerowych i braku
pomiaru. Nie powstaje fikcyjny obrys zerowy. Nie wydzielamy warstw kreskowania,
domiarów ani rzędnych. Nieużywane warstwy pomocnicze mogą pozostawać puste.

## Wspólny układ 2D

Przekroje są uporządkowane według pełnego nominalnego kilometrażu od góry
do dołu. Wszystkie elementy trafiają bezpośrednio do modelspace jako samodzielne
obiekty: bez INSERT, bloków przekrojów i grup. Współrzędne `(domiar, H)` są
przesuwane o translację Y widoku, bez skalowania, obrotu i odbicia. Domiar rośnie
w prawo: lewa strona ujemna, prawa dodatnia.

Przed rysowaniem przygotowujemy geometrię całego wybranego zbioru. Z niej
wyznaczamy niezależne, wspólne min/max domiarów i rzędnych. Uwzględniamy profile
po przycięciu, obszary, gotowe mostki i ekstrapolacje oraz rzeczywiste kontakty
punktowe. Zakres poziomy obejmuje także zero. Marginesy rysunkowe wynoszą 1 m.
Nie zmieniają zakresu obliczeń ani geometrii.

Wszystkie przekroje, także bez pomiaru, otrzymują identyczny zakres wykresu
i identyczną ramkę. Gdy cały zbiór nie ma użytecznej geometrii, zakres pomocniczy
wynosi -1..1 dla obu osi; nie jest to profil ani zadeklarowany teren H=0.

Skala geometryczna jest **1:1, bez przewyższenia**. Ramka rezerwuje miejsce
na najdłuższy opis całego zbioru oraz czterorzędową legendę. Opisy mają jawne
podziały na wiersze po maksymalnie 90 znaków. Odstęp zewnętrznych ramek wynosi
10 m. Elementy pomocnicze i ich podpisy są na `_ramka`, a opisy i legenda na
`_opis`. Oś i podpis zera są zawsze obecne.

Przy wspólnym zakresie przekraczającym 200 m API i szczegóły GUI informują
o potrzebie sprawdzenia czytelności wydruku. Nie zmieniamy skali pojedynczego
przekroju. Metryki tekstu sprawdzono programowo; końcowy wygląd zależy także
od czcionek i renderowania docelowego CAD.

### Samodzielne obiekty i przyszły import

Nie trzeba używać edytora bloków ani EXPLODE. Każdy obrys pozostaje oddzielną
zamkniętą polilinią, a HATCH osobnym obiektem na tej samej warstwie. Profile,
teksty, podziałki i ramki także są niezależnymi encjami. Polilinii obliczeniowych
nie rozbijamy na pojedyncze odcinki, bo muszą zachować zamknięcie i pole.

Cały przekrój można przesuwać zaznaczeniem jego elementów lub wyborem warstw
z właściwym ID. Translacja zachowuje pole. Przesunięcie samego obrysu nie
przesuwa jego HATCH ani opisów. Nowe obrysy należy rysować na właściwej `_NASYP`
lub `_WYKOP`; ich identyfikacja nie może wymagać XDATA.

Współrzędna Y w modelspace nie jest po translacji rzędną terenową. Początkowe
przesunięcie jest w pomocniczych metadanych każdej encji; po kolejnej edycji CAD
może być nieaktualne. Pole i odzyskanie rzędnej to osobne kwestie. Nie dodano
importera ani `.obmiar`; nie deklarujemy trwałości metadanych po edycji CAD.

## Geometria, kolory i zakres odniesienia

- Profile 2D: otwarte LWPOLYLINE; profile 3D: otwarte POLYLINE z flagą 3D.
- Obszary: oddzielne zamknięte LWPOLYLINE w 2D i POLYLINE 3D w przestrzeni.
  Flaga zamknięcia zastępuje powtórzenie pierwszego wierzchołka.
- HATCH jest osobnym obiektem na tej samej warstwie co obrys. ANSI31:
  wykop czerwony, 45°; nasyp niebieski, 135°. Obrót wzoru wynosi 0°/90°,
  ponieważ ANSI31 ma bazowo 45°.
- Pomiar: `#ED9853`; odniesienie: `#75C9FF`, niezależnie od motywu GUI.
- Źródłowe profile są ciągłe. Luki mają przerywany `OBM_GAP` z odcinkiem
  0,2 m i przerwą 0,2 m; ekstrapolacja przerywany `OBM_EXTRAP`: 0,4/0,2 m.
- Łączone są wyłącznie kolejne odcinki tej samej roli i pochodzenia
  o dokładnie wspólnych końcach. Rozłączne fragmenty pozostają rozłączne.
- Rzeczywisty izolowany kontakt jest POINT, bez fikcyjnego odcinka.

W obu plikach odniesienie jest ograniczone do skrajnych domiarów pomiaru.
Przycięcie interpoluje końce gotowych odcinków, bez ponownego przecinania TIN.
Nie przywracamy pełnego źródłowego zakresu odniesienia do wyznaczania ramek.
Odniesienie między rozłącznymi fragmentami pomiaru może być widoczne;
nie tworzymy tam połączenia pomiaru ani obszaru obliczeniowego.

## Plan i geometria 3D

Plik 3D zawiera:

- oś w planie XY na `OS_DROGI`, jako osobną LWPOLYLINE na każdy segment;
- linie przekrojów w XY na `<ID>_linia_przekroju`, w rzeczywistej ramce pobrania;
- profile i zamknięte obszary w rzeczywistych współrzędnych E/N/H;
- opisy z nominalnym i faktycznym kilometrażem, przesunięciem oraz alertami.

Oś i linie planu mają Z=0 i nie są profilami wysokościowymi. Linia przekroju
obejmuje skrajne domiary pomiaru; przy braku pomiaru używa wspólnego poziomego
zakresu widoku i ma jawne `extent_origin=shared_view_no_measurement`. Jest
elementem pomocniczym, nie zastępczym profilem. Segmenty osi nie są łączone
fikcyjnymi odcinkami przez ewentualne różnice źródłowych końców.

### Dokładność odwzorowania osi

Proste łączą dokładne źródłowe końce. Łuki i klotoidy są **aproksymowane**
łamanymi z istniejącego API położenia osi. Dla parametryzacji długością łuku
`|C''| = |krzywizna|`; błąd interpolacji odcinka ma ograniczenie:

```text
błąd cięciwy ≤ K × krok² / 8
K = 1/R dla łuku
K = max(|k_start|, |k_end|) dla klotoidy
```

Liczba odcinków jest dobierana tak, by ten składnik nie przekroczył 0,001 m.
Surowe końce XML są zachowane. Ich odchylenie od analitycznej krzywej może
zwiększać granicę błędu: raportujemy je oddzielnie i dodajemy do ograniczenia.
Nie obiecujemy więc bezwarunkowo 1 mm względem całej krzywej przy niedomknięciu
źródła. Granica jest geometryczna, bez błędów ewaluacji i zapisu float64.

XDATA każdego segmentu osi zawiera typ źródła, zakres kilometrażu, metodę,
`chord_error_bound_m`, `endpoint_deviation_m` i `approximation_bound_m`.
Przekroczenie limitu miliona wierzchołków segmentu przerywa eksport zamiast
obniżania dokładności. Nie jest to zmiana tolerancji silnika obliczeniowego.

### Profile zastępcze

Identyfikator i wynik odnoszą się do pierwotnego kilometrażu. Profile i obszary
3D leżą w faktycznej ramce pobrania obu modeli. Dla końca JD3a:

- nominalnie 112.0830532 m, ID `0112.0830532`;
- pobranie 112.0730532 m;
- przesunięcie około -0.01 m.

Nie ma HATCH w 3D. Edycja 2D nie aktualizuje automatycznie profili, opisów ani
obszarów 3D. Plik 3D przedstawia stan z chwili wygenerowania. Brak transformacji
CRS: odbiorca musi używać zgodnego układu planu i wysokości.

## Metadane pomocnicze

Encje mają XDATA `OBMIAROWNIA`: JSON ASCII dzielony po 200 znaków, tag 1000.
Metadane przekrojów mają wersję schematu 3; rekordy segmentów osi zachowują 2.
Zapisujemy m.in. pełny kilometraż nominalny i pobrania,
`sampling_offset_m`, jednostki, skalę widoku `(1,1)`, translację, środki i normalną,
pola, flagę braku pomiaru, kody alertów i wspólne `plot_bounds_dH`.
W 2D `space=sheet_dH`: położenie arkuszowe jest zapisane bezpośrednio
w geometrii każdej encji, a `sheet_translation_xy` opisuje pierwotny układ.

Profile zachowują `origin=tin/gap_bridge/reference_extrapolation`; obrysy
`entity_kind=area`, HATCH `entity_kind=hatch`. To dane pomocnicze i ślad
pochodzenia, nie warunek identyfikacji przyszłych nowych obrysów. Metadane pól,
teksty i HATCH mogą stać się nieaktualne po edycji CAD. Projekt nie jest jeszcze
pełnym archiwum procesu i nie odtwarza sesji GUI z DXF.

## Pliki do ręcznych prób

Generator nie zmienia XML ani wzorców. Przykłady analityczne powstają w pamięci:

```powershell
.venv-obmiarownia/Scripts/python.exe -B tools/generate_dxf_manual_cases.py
```

Ponowny zapis istniejących przykładów wymaga `--overwrite` albo innego `--output`.
Domyślny katalog: [output/cad_dxf_flat](../output/cad_dxf_flat).
Raport [kontrola.json](../output/cad_dxf_flat/kontrola.json) podaje źródła,
hashe, ustawienia, pola, pobrania, diagnostykę i ścieżki względem korzenia repo.

| Baza pary | Przypadek |
|---|---|
| `synt1_modelV` | Istniejące `synt1_modelV.xml` i `synt1_odniesienie.xml`, oś Synt1, 0..750 m co 250 m, bez ograniczenia domiarów; wykop i nasyp. |
| `real2_pomiarB` | JD3a / pomiarB / odniesienie, 0..112.0830532 m co 20 m; początkowy brak pomiaru i końcowy profil zastępczy. |
| `analityczny_ekstrapolacja` | Obustronna ekstrapolacja; na każdym przekroju wykop 4.5 m², nasyp 24.5 m². |
| `analityczny_rozlaczny` | Dwa fragmenty pomiaru bez połączenia i bez pola w przerwie; nasyp 10 m². |
| `analityczny_luki` | Istniejący wzorzec pierścienia: rozpoznana wewnętrzna dziura, osobny mostek i alert. |

Każda baza daje `<baza>_przekroje_2D.dxf` oraz `<baza>_profile_3D.dxf`.
Brak lokalnych real2 daje jawny SKIP generatora; nie tworzy pozornego przykładu.
Źródła synt1 z zakresem ±20 m dają inne przypadki: nie należy mylić ich z pełnym
zakresem użytym tutaj do pokazania obu kategorii.

## Weryfikacja i ograniczenia — 2026-12-07

- Testy zapisanych DXF: **33 passed**. Obejmują aktualne nazwy, precyzję i kolizje,
  ujemny kilometraż, warstwy i style, obrysy, HATCH i pola, clipping, wspólne
  zakresy i ramki także bez pomiaru, długie opisy, metryki tekstu, plan 3D,
  łuki i klotoidy, pobranie zastępcze, luki i ekstrapolację. Odczytane pliki nie
  zawierają INSERT, bloków przekrojów ani grup. Test przesunięcia samodzielnych
  obiektów sprawdza pole oraz niezależność obrysu i HATCH.
- Pełna regresja: **751 passed, 1 skipped**. Pominięcie dotyczy pustego
  [tests/data/validation.json](../tests/data/validation.json).
- W poprzednim etapie, przed usunięciem bloków, test GUI przekrojów przeszedł:
  eksport synt1/JD3a, stan i blokada niepełnego
  wyniku, motywy, małe okno i współistnienie modułów. Tcl/Tk wymagał uruchomienia
  poza piaskownicą z powodu dostępu do `init.tcl`.
- Regresja GUI modułu „Różnica modeli” przeszła: A/B/C, motywy, mały układ,
  unieważnianie wyniku i obrót. Nie zmieniano kodu jego silnika ani workflow.
- Pięć par manualnych odczytano przez ezdxf; struktura bez błędów i napraw,
  pola zgodne z wynikiem silnika. Wszystkie ramki i zakresy w danej parze 2D
  identyczne, teksty mieszczą się według metryk ezdxf.
- Osobny prosty czytnik tagów ASCII potwierdził wersję i metry we wszystkich
  10 plikach. Nie jest pełnym niezależnym czytnikiem CAD.

Nie wykonano rzeczywistej edycji i zapisu w CAD, kontroli wydruku ani budowy
nowego EXE. Nie potwierdzono zgodności wizualnej, edytowalności i trwałości
XDATA w poszczególnych CAD. Arial jest odwołaniem do czcionki odbiorcy.
Nie dodano importera, `.obmiar`, układów papieru ani geometrii niwelety.

## Lista kontroli manualnej

W każdej parze:

1. Sprawdź jednostki metryczne, otwarcie bez naprawy i powiększenie do całości.
2. W 2D sprawdź kolejność, identyczne ramki i zakresy, skalę 1:1, znaki domiarów,
   zero, rzędne, legendę i brak nakładania opisów. Sprawdź też podgląd wydruku.
3. Wybierz obrys NASYP/WYKOP: sprawdź typ, zamknięcie i pole, niezależnie od HATCH.
   Porównaj kolory i kreskowanie 45°/135° z opisem.
4. Wybierz osobno obrys, HATCH, profil, tekst i ramkę — nie mogą zaznaczać się
   jako jedna celka. Przesuń cały przekrój zaznaczeniem jego elementów, zmień
   wierzchołek obrysu, dodaj obrys na właściwej warstwie i usuń jeden obrys.
5. Zapisz kopię, otwórz ją ponownie i sprawdź zachowanie warstw, obrysów oraz
   pustych NASYP/WYKOP. Zanotuj zachowanie po usunięciu ostatniego obrysu/PURGE.
6. W 3D sprawdź oś i linie przekrojów przy Z=0, rzeczywiste profile z rzędnymi,
   zamknięte obszary w płaszczyznach przekrojów oraz brak HATCH.
7. Dla JD3a sprawdź oba kilometraże i przesunięcie końca; dla przykładów
   analitycznych — osobne warstwy luk/ekstrapolacji oraz brak mostka i obszaru
   w rozłącznej przerwie. Przy braku pomiaru nie może pojawić się fikcyjny profil.

Importu zmian do tabeli jeszcze nie ma. Do czasu jego implementacji pola po
edycji można porównywać narzędziem pola w CAD; opisy i 3D nie odświeżają się same.

## Źródła API

Eksporter używa przypiętego ezdxf 1.4.5. Dokumentacja:
[polilinie](https://ezdxf.readthedocs.io/en/stable/tutorials/lwpolyline.html),
[jednostki](https://ezdxf.readthedocs.io/en/stable/concepts/units.html),
[bloki i INSERT](https://ezdxf.readthedocs.io/en/stable/blocks/insert.html).

Wcześniejszy etap eksportera miał 18 testów DXF i pełną regresję 736 passed,
1 skipped. Obejmował poprzedni format nazw i indywidualne ramki; te ustalenia
są zastąpione powyższą specyfikacją. Historyczne wyniki nie potwierdzają nowego
zachowania ani pracy w CAD.
