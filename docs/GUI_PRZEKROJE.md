# GUI: Różnica modeli i Przekroje poprzeczne

Aktualna obsługa wyszukiwania pikiety, zwijania danych i menu **Eksportuj**:
[GUI_UKLAD03.md](GUI_UKLAD03.md). Dokument układu 02 opisuje wcześniejszy etap.

Aktualny zwarty układ i pomiary powierzchni wykresu:
[GUI_UKLAD02.md](GUI_UKLAD02.md). Nagłówek zawiera menu **Projekt**,
a domyślną zakładką przekrojów jest **Przekrój**.

## Uruchomienie i pierwszy przebieg

Uruchom źródła istniejącym środowiskiem projektu:

```powershell
.venv-obmiarownia/Scripts/python.exe main.py
# równoważnie:
.venv-obmiarownia/Scripts/python.exe -m obmiarownia
```

Instalację środowiska opisuje [ZALEZNOSCI.md](ZALEZNOSCI.md). GUI korzysta
z CustomTkinter, ttk, Matplotlib i Tcl/Tk; eksport DXF dodatkowo z ezdxf,
a raport XLSX z openpyxl. [Raporty PDF i XLSX](RAPORT_ROBOT_ZIEMNYCH.md)
są dostępne również po otwarciu `.obmiar` bez źródeł. Kontrolny build onedir
raportów znajduje się w `output/report-build`.

1. Domyślny moduł **Różnica modeli** zachowuje dotychczasowe tryby A/B/C,
   analizę, zgody na ekstrapolację, widok TIN, PDF i zapis LandXML. Nie wymaga osi.
2. Przełącz na **Przekroje poprzeczne** w nagłówku. Wskaż LandXML osi,
   wybierz konkretną pozycję katalogu, następnie pliki i powierzchnie
   **pomiaru** oraz **terenu odniesienia**. Powierzchnie mogą pochodzić
   z tego samego pliku. Indeks w liście odróżnia także powtarzające się nazwy.
3. Ustaw początek, koniec i dodatni krok w metrach. Tryby:
   **Przekroje w pełnych km** lub **Przekroje co wskazany krok**. Opcjonalne punkty trasy
   obejmują obsługiwane granice prostych, łuków i klotoid. Nie ma wyboru
   niwelety, jej punktów charakterystycznych ani punktów PI poza osią.
4. Opcjonalne **Lewa granica od osi [m]** i **Prawa granica od osi [m]**
   ograniczają obliczenie poprzecznie. Podaj obie odległości bez minusa,
   np. `15` i `15` daje zakres domiarów od −15 do +15 m. Strony określa
   kierunek wzrostu kilometrażu. Można wpisać zero po jednej stronie osi.
   Pola są dostępne także przy pełnym zasięgu modeli; wpisanie granicy
   automatycznie włącza ograniczenie szerokości. Wyczyszczenie obu pól
   przywraca pełny zasięg modeli, bez domyślnej szerokości.
   Pola początku/końca pokazują metry do dwóch miejsc, ale nieedytowana
   granica wykorzystuje pełną wartość źródłową z czytnika osi. Informacja pod
   polem pokazuje dokładne źródło i wartość używaną w obliczeniach. Można
   używać kropki lub przecinka dziesiętnego (metry, nie zapis `0+125`).
5. Naciśnij **Sprawdź dane**, a potem **Oblicz przekroje**. Sprawdzenie
   wczytuje wybraną oś i oba TIN oraz waliduje ustawienia przez istniejące API
   kilometrażu przekrojów. Błędy geometrii czynnej części TIN mogą zostać zgłoszone
   dopiero podczas przecięć. Jednostki muszą być jawnie w metrach; dane
   powinny mieć zgodny CRS i datum wysokościowe. GUI nie transformuje układów.
6. Wybierz kilometraż z listy nad wykresem albo wiersz tabeli. Zakładka **Przekrój** pokazuje dokładnie ten sam
   indeks wyniku; dwuklik w tabeli otwiera tę zakładkę. Przyciski poprzedni/
   następny przesuwają wybór według kolejności kilometrażu.
   Rozwijana lista otwiera się przy polu na jego monitorze i pozostaje
   w obszarze roboczym tego monitora, również po przeniesieniu okna.
7. **PDF…** lub **XLSX…** w pasku wyników pozwala wybrać plik
   docelowy. Raport zawiera tabelę i sumy do dwóch miejsc po przecinku.
   Brak wyniku pozostaje pusty / oznaczony `—`, bez przeliczania odcinków.

Przykład kontrolny synt1: oś `tests/data/cross_sections/alignments/droga_Synt1.xml`,
pomiar `tin_profiles/synt1_102.xml`, odniesienie `tin_profiles/synt1_odniesienie.xml`
(pliki modeli pod `tests/data/cross_sections/`). Ustaw 0..750 m, krok 250 m,
domiar od −20 do 20 m. Wynik: pola 0 m² wykopu i 120 m² nasypu na każdej pikiecie,
0 m³ wykopu, 90 000 m³ nasypu, bilans +90 000 m³.

## Tabela i wykres

Tabela ma kolumnę kilometrażu w zapisie km+metry oraz kolumny pól
wykopu/nasypu [m²], odległości [m],
średnich pól [m²], objętości odcinkowych [m³], statusu przekroju i alertów
odcinka. Odcinek jest przy końcowym przekroju; **pierwszy wiersz ma „—”**
w kolumnach poprzedniego odcinka. Sumy i bilans wyświetlane są nad tabelą.
Bilans przekrojów to **nasyp − wykop**; nie zmienia to dotychczasowej
konwencji bilansu modułu Różnica modeli.

Kilometraż ma zapis np. `0+080.00`, z dwoma miejscami w części metrów.
Pozostałe wyniki nadal mają trzy miejsca po przecinku; do silnika trafiają
wartości niezaokrąglone. Powiązanie wiersza z wykresem używa indeksu, nie tekstu
zaokrąglonego kilometrażu. Tabela ma przewijanie poziome i pionowe.

Podgląd korzysta tylko z geometrii zwróconej przez silnik:

- pomiar i odniesienie: źródłowe odcinki TIN, bez łączenia przerw;
- wykop/nasyp: zamknięte wielokąty, odróżnione kolorem i szrafowaniem;
- `gap_bridge`: osobno oznaczona, kropkowana linia połączenia dziury;
- `reference_extrapolation`: osobna linia przerywana odniesienia;
- kontakty punktowe: znaczniki, bez fikcyjnego profilu H=0;
- oś o domiarze 0, jednostki, kilometraż przekroju, pola i legenda. Skale wysokości i domiaru są niezależne;
  nie jest to podgląd o gwarantowanym równym skalowaniu obu osi.

### Strony, skala i podsumowanie (dopracowanie GUI)

Patrząc zgodnie ze wzrostem kilometrażu: **lewa strona ma domiar ujemny**,
oś ma domiar 0, **prawa strona ma domiar dodatni**. Wykres pokazuje lewą
stronę po lewej i prawą po prawej; wartości rosną od lewej do prawej.
Podpis osi to **Domiar [m]**, a oznaczenia stron: **LEWA (−)** i **PRAWA (+)**.
API zwraca tę samą konwencję, bez lustrzanego odwracania widoku.
Test fizycznie niesymetryczny dla trasy skierowanej na wschód ma H=9 m
po północnej, lewej stronie (domiar −5 m) i H=1 m po południowej, prawej
stronie (domiar +3 m). Pole wynosi 40 m². Zmiana kierunku trasy zamienia
fizyczne strony i znaki, zachowując obliczenia dla tego samego obszaru.
Zmianę kontraktu i odczyt historycznych wzorców opisuje
[DOMIARY.md](DOMIARY.md).

Legenda znajduje się pod płótnem, poza geometrią. Opis skali podaje stosunek
liczby pikseli na metr H do liczby pikseli na metr domiaru, aktualizowany po zmianie
rozmiaru. To stosunek skal widoku, nie skala wydruku. Wykres wypełnia
dostępną przestrzeń bez osobnego przewijania i stałego minimum 340 px.
Legenda pokazuje także nieobecne w danym przekroju kategorie i zawija się
do kolejnych wierszy. Tabela nadal ma oba paski przewijania. Panel danych można ukryć.

Wykop, nasyp i bilans mają osobne pola z jednostkami m³, separatorami
tysięcy oraz jawnym znakiem bilansu. Przy braku kompletnej tabeli wszystkie
trzy wartości pozostają `—`. Pełna nazwa osi jest w panelu danych i
szczegółach technicznych; zwięzłe podsumowanie może ją skracać.

## Diagnostyka i wynik niepełny

Status odróżnia poprawne pola 0, brak pomiaru z zerami, rozłączne części
pomiaru, ekstrapolację odniesienia oraz wynik niepełny/błąd.
Zakładka **Diagnostyka** ma wybieralną listę przekrojów i szczegóły tego samego
wyboru co tabela/wykres. Szczegóły zawierają powody wyznaczenia przekroju,
położenie, kierunek, komunikaty przekroju oraz obu przyległych odcinków
tabeli. Komunikaty odcinków zachowują kilometraż źródła alertu.
Powtarzające się teksty w szczegółach są grupowane bez usuwania oryginalnej
diagnostyki wyniku silnika. Alerty istotne dla obliczeń mają opis słowny,
nie tylko kolor; informacje o zaokrągleniach importu mają osobne oznaczenie.

Kolumna **Alerty odcinka** zawiera wyłącznie alerty interpretacyjne, z kilometrażem
ich źródła. Nie zawiera liczników informacji o imporcie. W diagnostyce osobna
kolumna pokazuje informacje źródłowe. Komunikaty `stationing:*` oraz techniczne
komunikaty przecięcia (pokrycie, kontakt, normalizacja kierunku itp.) są
informacjami; brak pomiaru, ekstrapolacja, łączenie dziury, rozłączne części
i brak odniesienia pozostają alertami porównania. Nieznane komunikaty są
domyślnie pokazywane jako alerty, aby nie ukrywać przyszłych problemów.

Domyślne szczegóły pokazują zwięzłe alerty przekroju i obu odcinków. Opcja
**Szczegóły techniczne i informacje źródłowe** udostępnia pełne
kody, treści, liczby powtórzeń, położenie, powody wyznaczenia przekrojów, dane źródeł,
przerwy oraz oryginalną diagnostykę ramki i profili. Prezentacja grupuje
powtórzenia; nie usuwa rekordów z wyniku silnika. Alerty lewej/prawej
ekstrapolacji mają wspólne hasło, ale pozostają osobne w szczegółach.

Jeżeli `run.table` jest `None`, widoczny jest komunikat **BRAK KOMPLETNEJ
TABELI**, przyczyna i dostępne pola przekrojów, oznaczone jako częściowe
w niepełnych przekrojach. Wszystkie wartości odcinkowe i sumy pozostają
niedostępne („—”), bez przeskakiwania niepełnego przekroju. Automatyczny
wybór wskazuje pierwszy przekrój z problemem, jeśli taki istnieje. Wykres
niepełnego przekroju ma dopisek „pola częściowe”. Błąd całej tabeli, np.
przepełnienie, jest dostępny również w szczegółach diagnostyki.

Zasady braków, ekstrapolacji i pól pozostają w
[POROWNANIE_PROFILI.md](POROWNANIE_PROFILI.md) oraz
[PROCES_ROBOT_ZIEMNYCH.md](PROCES_ROBOT_ZIEMNYCH.md). GUI ich nie wyznacza.

## Stan, wątki i układ

Oba moduły zachowują w sesji własne pliki, ustawienia i wyniki. Przełączenie
modułu, zmiana motywu lub ukrycie panelu danych nie unieważnia obliczeń.
Zmiana pliku, powierzchni/osi, zakresu, kroku, trybu lub opcji punktów trasy
czyści stare wyniki, wybór i sprawdzenie danych. Ponowne „Sprawdź dane”
jest wymagane przed obliczeniami. Numer rewizji odrzuca wynik spóźnionego
zadania, jeśli ustawienia zmieniono programowo w trakcie pracy.

Import, sprawdzenie i obliczenia wykorzystują istniejący pojedynczy
`ThreadPoolExecutor`, kolejkę i odpytywanie przez Tk `after`. Robotnik nie
dotyka widżetów. W czasie operacji formularz, przełączanie modułów i kolejne
uruchomienie są blokowane. Pasek jest nieokreślony, bo proces nie dostarcza
rzeczywistego procentowego postępu. Nie dodano pozornego anulowania;
zamykanie aplikacji korzysta z istniejącego potwierdzenia pracy w toku.

Jasny/ciemny motyw obejmuje także tabelę ttk, wykres i legendę.
Panel danych jest przewijany i można go ukryć, co zwiększa miejsce na
tabelę/wykres w oknie 860×680. Przy bardzo dużej liczbie przekrojów koszt
tworzenia wierszy i rysowania w wątku Tk nie został zmierzony; brak stronicowania.

Przycisk **Eksport DXF…** zapisuje wszystkie przekroje kompletnego wyniku do
osobnych plików 2D i 3D. [Układ, warstwy i ograniczenia](EKSPORT_DXF.md).
Menu **Projekt** w nagłówku umożliwia [zapis i otwarcie projektu `.obmiar`](PROJEKT_GUI.md),
także przeglądanie wyników bez XML oraz ochronę niezapisanych zmian.
Przyciski **PDF…** i **XLSX…** eksportują bieżący wynik lub
otwarty snapshot, także bez źródłowych XML. [Zasady raportowania](RAPORT_ROBOT_ZIEMNYCH.md).
Nie dodano zakładki planu ani edytora przekrojów.
Eksporty dotychczasowego modułu pozostają dostępne po powrocie do Różnicy modeli.

## Testy i odtwarzalne QA

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra
.venv-obmiarownia/Scripts/python.exe -B tools/gui_smoke.py
.venv-obmiarownia/Scripts/python.exe -B tools/gui_cross_sections_smoke.py
```

`tests/test_cross_section_ui.py` działa bez okna i danych lokalnych:
walidacja, rewizje, wybór wiersza, pola i objętości S1-F, rysowanie źródłowych
odcinków, rozłączne części, połączenie dziury, kreskowana ekstrapolacja,
niepełne pola i brak fikcyjnych zer odcinkowych.

Testy okienkowe wymagają działającego Tcl/Tk i pulpitu Windows. Sprawdzają
rzeczywiste widżety i kolejkę roboczą, a nie zastępczy model GUI. Nowy test
otwiera pliki synt1 przez katalogi GUI; sprawdza stary wynik po przełączeniu,
obie skórki, tabelę/wykres, minimalne okno, błędny krok, a potem rzeczywiste
analityczne pliki LandXML dla niepełnego odniesienia i ekstrapolacji.
Sprawdza też wybór drugiej osi i drugiej powierzchni o tej samej nazwie.
Oczekiwane wartości pochodzą z S1-F i prostych figur analitycznych.

Jeśli real2 są dostępne, test sprawdza SHA-256 osi i obu modeli, wykonuje
DP1163F/A oraz JD3a/B z krokiem 25 m i punktami trasy. W przeciwnym razie
drukuje jawne `SKIP local real2`. Brak pomiaru wybierany jest w tabeli;
test sprawdza alert i brak fikcyjnej linii pomiaru. Nie jest to niezależna
walidacja rzeczywistych objętości.

Zrzuty okna (bez przechwytywania zasłaniających je okien innych programów)
i bufor własnego płótna wykresu (PrintWindow może pomijać bitmapę TkAgg)
i małe analityczne pliki wejściowe powstają wyłącznie w ignorowanym
`output/qa_cross_sections`. Oryginalnych `_DATA`, `_INFO` i grafik aplikacji
nie zmieniono.

## Wyniki weryfikacji (2026-12-06)

Python 3.13.7 / Windows; istniejące środowisko, bez instalacji zależności.
Przed zmianami **602 zaliczone, 1 pominięty**; po zmianach **623 zaliczone,
1 pominięty**. Pominięcie dotyczy dotychczasowego pustego validation.json.
Nowych testów bez okna: **21**.

Oba skrypty testów okienkowych zakończyły się kodem 0. Uruchomiono rzeczywiste
GUI poza piaskownicą (Tcl/Tk wymaga odczytu plików instalacji Pythona).
Automatyzowane przejścia przez widżety i pracę w tle uzupełniono wizualną
kontrolą zrzutów jasnego/ciemnego motywu, tabeli, ekstrapolacji, niepełnego
wyniku i okna 860×680. Przy sprawdzeniu błędnego kroku skrypt celowo wywołuje
komunikat „Krok musi być dodatni”; wpis ERROR w logu tej próby jest oczekiwany.

- Synt1 S1-F: 4 przekroje, 90 000 m³ nasypu, bilans +90 000 m³.
- Analityczne niepełne odniesienie: blokada tabeli, wskazanie s=25 m,
  dostępna geometria i diagnostyka, bez pozornej sumy.
- Analityczna ekstrapolacja H=3+N (współrzędna północna) wobec H=10: 1225 m³ nasypu, 225 m³
  wykopu i +1000 m³ bilansu, przerywana linia odniesienia oraz alerty.
- Real2 DP1163F/A: 33 przekroje, 9 bez pomiaru; JD3a/B: 13 przekrojów,
  3 bez pomiaru. Sprawdzono hashe i prezentację alertów. Te przebiegi nie są
  niezależnym potwierdzeniem rzeczywistych objętości.

Regresja okienkowa Różnicy modeli obejmuje A/B/C, motywy, mniejsze okno,
unieważnienie i obrót. Wynik tego modułu przetrwał przełączenie do przekrojów
i powrót. Nie przebudowano EXE, nie tworzono commita ani push.
Istniejący `main.py --self-test output/selftest_gui_modules` również przeszedł
(`ok=true`): GUI/Tcl/Tk, ikony, PDF, LandXML i kontrole CRS offline.

### Weryfikacja dopracowania GUI (2026-12-06)

Przejrzano cztery zrzuty użytkownika z `_INFO/GUI_zrzuty01` (181718,
181724, 181731, 181742) oraz aktualne widoki aplikacji. Dane i zrzuty lokalne
pozostają ignorowane. Zestaw przed dopracowaniem: **623 zaliczone, 1 pominięty**;
po dopracowaniu: **634 zaliczone, 1 pominięty** (ten sam pusty validation.json).
Nowy `tests/test_gui_refinement.py` obejmuje strony niesymetrycznego przekroju,
niezmienioną geometrię silnika, diagnostykę, format sum, skalę i granicę JD3a.
Podstawowe testy nie wymagają danych lokalnych; jedyny lokalny test w tym
pliku sprawdza hashe i jawnie pomija analizę JD3a, gdy plików brak.

Przyczyna braku pomiaru na końcu JD3a i niezależny sposób sprawdzenia są
opisane w [JD3A_KONIEC_OSI.md](JD3A_KONIEC_OSI.md). Nie zmieniono silnika,
tolerancji ani klasyfikacji braków. Zrzuty nowej kontroli można zapisać osobno:

```powershell
$env:OBMIAROWNIA_GUI_QA_DIR='output/qa_cross_sections_refined'
.venv-obmiarownia/Scripts/python.exe -B tools/gui_cross_sections_smoke.py
```

Końcowy przebieg tego skryptu i regresja `tools/gui_smoke.py` zakończyły się
kodem 0. Sprawdzono okno 860×680, przewinięcie do legendy i opisu skali,
widoczność listy i szczegółów diagnostyki, długą nazwę osi i pliku, obie
skórki oraz przypadki bez pomiaru, ekstrapolacji i wyniku niepełnego.
Podczas dopracowania QA wykryło zbyt małą wysokość szczegółów; poprawiono
podział miejsca i ponowiono próbę. W końcowym przebiegu nie występuje
ostrzeżenie Matplotlib o zerowej powierzchni osi. Celowy test błędnego
kroku nadal zapisuje oczekiwany błąd walidacji w logu.

Zestaw GUI bez danych lokalnych (`OBMIAROWNIA_PROFILE_DATA_DIR` wskazuje
nieistniejący katalog): **31 zaliczonych, 1 pominięty**, z jawną przyczyną
braku JD3a. Z danymi lokalnymi: **32 zaliczone**. Pełna regresja na Pythonie
3.13.7: **634 zaliczone, 1 pominięty**. GUI real2: DP1163F/A — 33 przekroje,
9 bez pomiaru; JD3a/B — 13 przekrojów, 3 bez pomiaru (krok 25 m i punkty
trasy). Nie oznacza to niezależnego potwierdzenia ich objętości. Nie badano
wszystkich ustawień DPI ani bardzo dużych tabel; nie przebudowano EXE.

### Aktualizacja: domiar ujemny w lewo, dodatni w prawo

Obowiązuje konwencja z [DOMIARY.md](DOMIARY.md), zarówno w API, jak i GUI.
Zastępuje wcześniejszy widok z odwróconą osią. Nazwy parametrów kodu
pozostają techniczne; podpis osi to „Domiar [m]”. Wartości rosną na ekranie
od lewej do prawej. Pozostałe nazwy modułów, obliczenia i alerty bez zmian.

Regresja po tej aktualizacji: **640 zaliczonych, 1 dotychczasowe pominięcie**.
Przeszły oba skrypty GUI, w tym A/B/C Różnicy modeli. Kontrola działającego
okna i jego zrzutów obejmuje niesymetryczny profil po obu stronach osi
(domiar −5..3, H=9..1, pole 40 m²), ekstrapolację (24,5 m² nasypu,
4,5 m² wykopu), jasny/ciemny motyw oraz małe okno. Dodatkowe zrzuty trafiają
do `output/qa_cross_sections_right_positive`. Nie jest to kontrola EXE.


### Korekta klasyfikacji (2026-12-07)

Pomiar powyżej odniesienia to **Nasyp**, poniżej to **Wykop**. GUI nie
przypisuje kategorii niezależnie: używa `EarthworksRegion.kind` i pól silnika.
Wykop zachowuje kolor brązowy, nasyp zielony; geometria trafia do właściwej
kolekcji, legendy i podsumowania. Przykłady liczbowe powyżej podano już
w poprawionych kategoriach. Bilans pozostaje nasyp − wykop.
Przebieg ze zrzutu JD3a (krok 20 m, bez punktów trasy) i wyniki przy 80 m
opisano w [KLASYFIKACJA_ROBOT_ZIEMNYCH.md](KLASYFIKACJA_ROBOT_ZIEMNYCH.md).

### Kilometraż i precyzja granic

Obowiązują nowe etykiety, zapis `km+metry` i rozdzielenie widocznego tekstu
od pełnej wartości zakresu. Dokładne zasady, ujemne wartości, formaty wpisu,
zaokrąglone duplikaty oraz wyniki testów opisuje
[KILOMETRAZ_GUI.md](KILOMETRAZ_GUI.md). Zmiana nie wpływa na obliczenia.

## Przekroje graniczne i zastępcze

Wykres zachowuje oryginalny kilometraż tabeli, a po zastąpieniu pokazuje osobno rzeczywisty kilometraż pobrania. Szczegóły pokazują obie szerokości i ich zmianę; alert jest także przy właściwych odcinkach. Wcześniejsze liczby real2 w tym dokumencie opisują stan przed korektą; można go odtworzyć przez `sampling_policy=None`. Szczegóły: [PROFILE_ZASTEPCZE.md](PROFILE_ZASTEPCZE.md).
