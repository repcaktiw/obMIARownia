# Kilometraż w GUI przekrojów poprzecznych

## Nazwy i znaczenie trybów

Formularz używa etykiet **Początek kilometrażu [m]**, **Koniec kilometrażu
[m]**, **Krok przekrojów [m]**. Kolumna tabeli i diagnostyki to **Kilometraż**,
a tytuł wykresu ma postać **Przekrój 0+080.00**. Nie zmieniono technicznych
identyfikatorów `station`, `start`, `end`, `full_chainage`, `from_start` ani
nazw modułów i plików silnika.

| Wybór w GUI | Identyfikator API | Zakres 13–88 m, krok 25 m |
|---|---|---|
| Przekroje w pełnych km | `full_chainage` | 13,25,50,75,88 m |
| Przekroje co wskazany krok | `from_start` | 13,38,63,88 m |

Pierwszy tryb oznacza **wielokrotności wybranego kroku od kilometrażu 0**,
nie tylko całkowite kilometry. Drugi odmierza krok od początku zakresu.
Oba zachowują początek i koniec. Nie zmieniono algorytmu, dodawania punktów
trasy, progów ani zasad scalania. Zmieniło się wyłącznie nazewnictwo GUI.

## Zapis w tabeli i na wykresie

| Wartość obliczeniowa [m] | Widok |
|---:|---|
| 0 | 0+000.00 |
| 20 | 0+020.00 |
| 112,0830532 | 0+112.08 |
| 1025 | 1+025.00 |
| −20 | −0+020.00 |
| −1025 | −1+025.00 |

Minus przed całością oznacza ujemną wartość bezwzględną zapisu km+metry:
**−1+025.00 = −1025 m**, nie −975 m. Część metrów ma trzy cyfry przed
kropką i dwie po niej. Zaokrąglamy prezentację do centymetrów metodą
`ROUND_HALF_UP`, również z przeniesieniem przez 1000 m: 999,999 m →
1+000.00. Wartość zaokrąglona do zera nie ma minusa. To konwencja widoku,
bez zmiany jakiejkolwiek wartości obliczeniowej.

Każdy wynik nadal ma pełny liczbowy kilometraż i własny indeks wiersza.
Nie sortujemy po opisie i nie odtwarzamy wartości z tekstu tabeli/wykresu.
Różne przekroje 0,001 i 0,004 m pozostają oddzielnymi wierszami mimo wspólnego
opisu `0+000.00`. Szczegóły wybranego przekroju zawsze, także bez opcji
technicznej, pokazują **Kilometraż dokładny** oraz numer wiersza.
Alerty odcinków zachowują źródłową wartość; gdy ich opisy kilometrażu
kolidują po zaokrągleniu, dołączają dokładne wartości w metrach.

## Granice osi a wpis użytkownika

Po wyborze osi pola początku/końca pokazują metry do dwóch miejsc, np.
**112,08**. Pod każdym polem są widoczne:

- pełna źródłowa granica osi dostępna w API;
- dokładna wartość używana do obliczeń i jej pochodzenie: **z osi** albo
  **wpis użytkownika**;
- informacja, że widok do dwóch miejsc może być zaokrąglony.

Nieedytowane pole korzysta z dokładnej granicy z **pełnego czytnika osi**,
nie z zaokrąglonego tekstu ani samej długości katalogowej. Jeśli katalog
nie podaje długości, informację uzupełnia „Sprawdź dane”. Dla JD3a widok
112,08 zachowuje końcowy przekrój dokładnie w **112,0830532 m**.

`BoundaryInput` przechowuje osobno tekst, źródło i ewentualną zaakceptowaną
wartość użytkownika. Sam fokus i zapis identycznego tekstu nie są edycją,
nie unieważniają wyniku ani nie zmieniają zakresu. Po rzeczywistej zmianie
pole pozostaje wpisem użytkownika. Ręczne przywrócenie tekstu 112,08 oznacza
wówczas **112,08 m**, a nie powrót do 112,0830532 m.

Podczas wpisywania dopuszczamy większą liczbę miejsc. „Sprawdź dane”
waliduje wpis i normalizuje widok do dwóch miejsc, zachowując całą wpisaną
wartość do obliczeń. Przykład: wpis 1,125 m po sprawdzeniu widać jako
1,13, ale obliczenia nadal korzystają z 1,125 m, co pokazuje opis pod polem.
Nie formatujemy pola automatycznie przy przejściu fokusu. Ponowne sprawdzenie
nie zamienia zaakceptowanej wartości na tekst zaokrąglonego widoku.
Wczytanie/wybranie osi ustawia jej granice źródłowe; wybór modelu pomiaru,
odniesienia, zmiana motywu lub przełączenie modułu ich nie resetuje.

## Wpisywanie liczb i walidacja

Pola przyjmują **metry**, liczby całkowite i dziesiętne, znak +/− oraz
kropkę lub przecinek: `112.08`, `112,08`, `-20,25`. Obsługiwany jest zapis
wykładniczy, np. `1e3`, oraz białe znaki na początku/końcu. Nie przyjmują
zapisu `0+080.00`, separatorów tysięcy, podkreśleń ani mieszanych separatorów
dziesiętnych. Nieskończoności i NaN są odrzucane.

Po skasowaniu pola, które użytkownik edytował, pojawia się błąd wpisu;
program nie przywraca po cichu źródła. Niepoprawny zakres lub niedodatni
krok nadal zgłasza walidację, a stare wyniki są unieważniane. Formatowanie
nie koryguje ani nie przycina zakresu do osi. Treść komunikatów silnika
jest dostosowana terminologicznie w prezentacji; oryginalne rekordy i kody
diagnostyczne pozostają w wyniku API.

## Weryfikacja (2026-12-07)

Python 3.13.7, istniejące środowisko, bez instalowania pakietów. Punkt
odniesienia: **651 zaliczonych, 1 pominięty**. Po zmianach: **691 zaliczonych,
1 pominięty** (dotychczasowy pusty `validation.json`).
`tests/test_gui_chainage.py` dodaje 40 przypadków: format i znak, przeniesienie
kilometra, walidację wpisu, dwa tryby, precyzję granic, edycję i powrót do
tekstu zaokrąglonego źródła, równoważne zapisy bez edycji, duplikaty etykiet,
tożsamość wierszy oraz zachowanie wyników. Używa małych wersjonowanych
plików, w tym kopii osi JD3a; nie wymaga `_DATA` ani `_INFO`.

Zestaw testów GUI, nowego formatowania, kategorii i konwencji domiarów:
**89 zaliczonych** z danymi lokalnymi; przy wskazaniu brakującego
`OBMIAROWNIA_PROFILE_DATA_DIR`: **87 zaliczonych, 2 jawne pominięcia**
wcześniejszych testów lokalnych JD3a.

Uruchomione GUI sprawdzono skryptem `tools/gui_cross_sections_smoke.py`,
uzupełniając kontrolę wizualnym przeglądem własnych zrzutów. Przejścia
fokusu nie zmieniły rewizji ani wyniku; rzeczywiste edycje początku/końca
zachowały pełne wpisy po normalizacji. Dwa przekroje o tym samym opisie
pozostały wybieralne, z pełnymi wartościami w szczegółach.
Sprawdzono JD3a, przekrój niesymetryczny, ekstrapolację i oba motywy.
Materiały są w ignorowanym `output/qa_cross_sections_chainage`.

Wyniki JD3a dla zakresu źródłowego 0..112,0830532 m i kroku 20 m pozostają
bez zmian: 7 przekrojów, wykop 6,969990061465 m³, nasyp 1195,246771659350 m³,
bilans +1188,276781597885 m³. To obserwacje tego procesu, nie niezależne
potwierdzenie objętości real2. Synt1 S1-F nadal daje 90000 m³ nasypu na
zakresie 0..750 m, a oba tryby na zakresie 13..88 m dają po 9000 m³ nasypu.

Silnik osi, TIN, porównania profili i tabeli nie jest zmieniony. Domiar,
klasyfikacja wykopu/nasypu, wzór bilansu, tolerancje i zasady braków oraz
ekstrapolacji pozostają bez zmian. Wyłącznie poprawiono zaległy opis tych
definicji w pomocy GUI. Nie przebudowano EXE, nie implementowano dopasowania
pomiaru, eksportów ani nowych reguł. Nie testowano wszystkich ustawień DPI.

## Przekroje graniczne i zastępcze

Precyzja i kilometraż tabeli pozostają bez zmian. Wcześniejsze sumy real2 opisują przebieg bez profili zastępczych (`sampling_policy=None`); domyślny proces może obecnie pobrać profil w sąsiedniej rzeczywistej ramce. Szczegóły: [PROFILE_ZASTEPCZE.md](PROFILE_ZASTEPCZE.md).
