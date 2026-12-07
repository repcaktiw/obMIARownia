# Wykop i nasyp w przekrojach — korekta 2026-12-07

## Obowiązująca definicja

Dla jawnie wybranych modeli pomiaru M i odniesienia R:

- **H_M > H_R: NASYP**, `EarthworksRegion.kind='fill'`;
- **H_M < H_R: WYKOP**, `EarthworksRegion.kind='cut'`;
- **H_M = H_R: brak pola** wykopu i nasypu, bez fikcyjnego wielokąta.

Bilans pozostaje **całkowita objętość nasypu − całkowita objętość wykopu**.
Wynik dodatni oznacza przewagę nasypu. Zmiana kategorii odwraca poprzedni
znak bilansu; nie zmienia jego wzoru.

Poprawiono `_cell` w `profile_comparison.py`, gdzie wcześniej dodatnia
różnica wysokości była odwrotnie przypisana do wykopu. Nie zmieniono
interpolacji, przecięć, pierścieni, domknięć, progów ani sumowania pól.
Dotychczasowe grupowanie komórek w obszary pozostaje identyczne.
`cut_area`, `fill_area`, `to_section_areas`, odcinki tabeli, sumy i bilans
otrzymują już poprawnie sklasyfikowane obszary. Sygnatury API nie zmieniły
się, lecz interpretacja dawnych wyników kategorii wymaga zamiany.

GUI nadal wiąże Wykop z `cut` (brązowy kolor, szrafowanie `///`), a Nasyp
z `fill` (zielony kolor, przeciwne szrafowanie). Nie zamienia etykiet
niezależnie od silnika. Geometria i `kind` przeznaczone do przyszłego DXF
są takie same jak w GUI; nie dodano eksportu ani dodatkowego mapowania.

Domiar ujemny w lewo i dodatni w prawo pozostaje bez zmian. Zachowano
mostki wewnętrznych dziur, wykluczenie przerw rozłącznych części pomiaru,
ekstrapolację odniesienia po spadku podpory oraz brak pomiaru jako zero
z alertem i normalnym liczeniem obu sąsiednich objętości metodą średnich pól.
Nie zmieniono modułu „Różnica modeli”.

## Oryginalne wzorce i makieta

Wzorce synt1/synt2 w `tests/data/cross_sections/reference-values.json`
zawierają poprawne niezależne geometrie i liczby, lecz dawne odwrotne nazwy
kategorii. JSON zachowano bajtowo, SHA-256:
`4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455`.
Nie regenerowano wzorców kodem produkcyjnym ani nie zmieniano oryginalnych
XML, `_DATA`, `_INFO` i logo.

Pomocnik testowy `tests/reference_categories.py` kopiuje opis scenariuszy
i mapuje wyłącznie nazwy kategorii w `sections`, `volumes` oraz
`proposed_small_fixtures`: stare `cut` → obecne `fill`, stare `fill` →
obecne `cut`. Liczby, profile i wielokąty pozostają niezmienione.
Testy nadal osobno mapują historyczny znak domiaru, zgodnie z
[DOMIARY.md](DOMIARY.md). To niezależne przekształcenia etykiet i układu
domiarów, bez generowania nowych oczekiwań silnikiem.

**`workbook` nie jest mapowany**: zawiera jawnie nazwane pola wejściowe
tabeli. Makieta nadal daje **10800 m³ wykopu, 7150 m³ nasypu i −3650 m³
bilansu**. Nierówny rozstaw 0,10,40 m nadal daje 1890 m³ wykopu i 485 m³
nasypu. Testy `test_earthworks_table.py` pozostały niezmienione.

Przykład synt1 S1-F: pomiar H=102, odniesienie H=99, szerokość 40 m daje
**120 m² nasypu**, bez wykopu. Pikiety 0,250,500,750 m dają **90000 m³
nasypu** i bilans **+90000 m³**. S2 full z załamaniem daje obecnie wykop
około **8161,630848 m³**, bez nasypu i z bilansem ujemnym. Zamiana modeli
w tych samych fizycznych zakresach zamienia wykop i nasyp.

## JD3a / real2_pomiarB / real2_odniesienie

Sprawdzono lokalne pliki i SHA-256 względem istniejących manifestów:

| Źródło pod `_DATA/real2` | SHA-256 |
|---|---|
| JD3a.xml | ca83206b23e91d16f1b1623226a4dd237150c3c5b8918816b0feb48206a2f022 |
| real2_pomiarB.xml | 6b60451e80fb3102d138e29950445dd7c66660b05cd124d5acc36589f5933ecb |
| real2_odniesienie.xml | 6bbf017e6795195c96c8c8748b6817e4a6b5db67c848d59009ca7a052eac3ee2 |

Zrzut `_INFO/GUI_zrzuty01/Zrzut ekranu 2026-12-06 181724.png` odpowiada
zakresowi **0..112,0830532 m**, krokowi **20 m**, bez dodatkowych punktów
trasy i bez poprzecznego ograniczenia pomiaru. To **7 przekrojów**:
0,20,40,60,80,100,112,0830532 m.

| Wynik | Wykop | Nasyp | Bilans nasyp − wykop |
|---|---:|---:|---:|
| Pola przy 80 m [m²] | 0,218068130103 | 10,369279099526 | — |
| Cały przebieg, krok 20 m [m³] | 6,969990061465 | 1195,246771659350 | +1188,276781597885 |
| Osobny przebieg: krok 25 m i punkty trasy, 13 przekrojów [m³] | 9,217832112203 | 1035,987644869985 | +1026,769812757782 |

Przy 80 m silnik zachowuje trzy obszary: dwa nasypy o polach
9,635043262887 i 0,734235836639 m² oraz wykop 0,218068130103 m².
Nie scalano geometrii tylko dla prezentacji. Większy wizualny obszar nad
odniesieniem jest nasypem. Braki pomiaru dla siatki ze zrzutu pozostają
przy 0 i 112,0830532 m. Nie zmieniono klasyfikacji końca osi ani tolerancji.

Są to **obserwacje aktualnego procesu**, nie niezależne potwierdzenie
objętości terenowych lub całego TIN. Samodzielny przebieg obliczeń trwał
około 0,38 s w tym środowisku; czas jest zależny od cache i obciążenia.

## Weryfikacja

Python 3.13.7, istniejące środowisko, bez instalowania zależności.
Przed poprawką: **640 zaliczonych, 1 pominięty**. Po poprawce:
**651 zaliczonych, 1 pominięty** (dotychczasowy pusty `validation.json`).
Nowych testów w `test_earthworks_classification.py`: 11, w tym jeden
lokalny, sprawdzający hashe i jawnie pomijany przy braku danych.

Testy obejmują pomiar nad/pod odniesieniem, równość, przecięcia i oba
typy regionów, zamianę modeli, wszystkie znaki bilansu, ekstrapolację,
geometrię obszarów, mapowanie oryginalnych kategorii bez zmiany makiety
oraz zgodność pól tabeli, sum, legendy, kolorów i szrafowania obu motywów.
Istniejąca regresja nadal obejmuje luki, brak pomiaru i rozłączne części.

Zapisano stan przed poprawką i po niej dla S1-F/A/V, niesymetrycznego
zakresu S1-F, S2 full z załamaniem oraz obu przebiegów real2 z krokiem 25 m
i punktami trasy. W siedmiu przypadkach uzyskano **dokładnie te same**
wierzchołki E/N/H obszarów, pola poszczególnych obszarów, ich kolejność,
statusy i wartości bezwzględne objętości w float64. Kategorie są zamienione,
a bilans ma przeciwny znak. To kontrola niezmienności, nie nowy wzorzec
niezależny od silnika. Materiały kontrolne pozostają w ignorowanym
`output/classification`.

Przy wskazaniu nieistniejącego `OBMIAROWNIA_PROFILE_DATA_DIR`: **206
zaliczonych, 5 jawnie pominiętych** w zestawie testów klasyfikacji, tabeli,
porównania, procesu, konwencji domiarów i GUI. Testy podstawowe nie wymagają
lokalnych `_DATA` ani `_INFO`.

Oba skrypty okienkowe zakończyły się kodem 0: `tools/gui_smoke.py`
(Różnica modeli A/B/C) i `tools/gui_cross_sections_smoke.py` (przekroje).
Uruchomione GUI sprawdzono automatyzowanym przebiegiem widżetów i wizualnym
przeglądem zrzutów JD3a przy 80 m, tabeli oraz obu motywów. Wyniki i zrzuty
są pod `output/qa_cross_sections_classification`. Oczekiwany błąd walidacji
kroku w skrypcie jest celowo zapisany w logu. Nie przebudowano EXE,
nie wykonano commita ani push i nie sprawdzano wszystkich ustawień DPI.

## Przekroje graniczne i zastępcze

Wcześniejsze wyniki real2 opisują przebieg bez korekty miejsca pobrania (`sampling_policy=None`). Obecny proces może użyć profilu zastępczego, co zmienia pola końcowe i sumy, ale nie klasyfikację wykopu/nasypu. Szczegóły: [PROFILE_ZASTEPCZE.md](PROFILE_ZASTEPCZE.md).
