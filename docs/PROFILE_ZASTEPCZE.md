# Przekroje graniczne i profile zastępcze

## Potwierdzone reguły

Proces domyślnie sprawdza pierwszy i ostatni przekrój zakresu w jego
oryginalnym kilometrażu oraz przy przesunięciach −0,01 i +0,01 m.
Warianty poza osią są pomijane, bez przesuwania do jej końca. Wariant może
leżeć poza zakresem obliczeń, jeżeli pozostaje na osi.

**Szerokość** to suma długości źródłowych odcinków pokrytych pomiarem,
bez wliczania przerw — zarówno dziur, jak i rozłącznych części. Liczymy ją
przed mostkowaniem i porównaniem z odniesieniem. Jeśli podano `t_range`,
uwzględniamy to samo jawne ograniczenie domiarów, co w obliczeniu profilu.
Szerokość nie jest rozpiętością od skrajnego lewego do prawego punktu.

Na granicy wybierany jest najszerszy dostępny profil, jeżeli przewaga nad
oryginałem wynosi **więcej niż 0,05 m**. Różnica do 0,05 m włącznie
pozostawia użyteczny oryginał. Przy identycznej największej szerokości
wybieramy **mniejszy kilometraż**, czyli wariant wcześniejszy.
Próg jest porównywany na dziesiętnych reprezentacjach obliczonych szerokości,
bez zaokrąglania do widoku. Pozwala to uniknąć błędu samego odejmowania
`2.05-2 > 0.05` w float64. Nie dodano tolerancji geometrycznej ani tolerancji
remisów; porównywane są pełne obliczone szerokości.

Jeżeli profil jest nieużyteczny, poszukujemy zastępstwa także wewnątrz
zakresu: **co 0,001 m w obu kierunkach, do 0,01 m włącznie**, wyłącznie
w granicach osi. Preferujemy najbliższą odległość z użytecznym profilem,
następnie większą szerokość, a przy remisie mniejszy kilometraż.
Na granicy najpierw działa kontrola szerszego profilu ±1 cm; jeżeli nie
rozstrzygnęła i oryginał nadal jest nieużyteczny, działa poszukiwanie.
Próg 5 cm nie jest minimalną szerokością użytecznego profilu: pusty oryginał
może otrzymać zastępstwo węższe niż 5 cm według reguły poszukiwania.

Wszystkie powyższe zasady szerokości, remisu i siatki poszukiwania zostały
jawnie wybrane przez użytkownika podczas tego etapu.

## Pusty profil, zdegenerowanie i błędy danych

Użyteczny profil zawiera co najmniej jeden odcinek o dodatniej długości
w domiarach. Pola wykopu i nasypu nie uczestniczą w tej kwalifikacji:
poprawny profil równy odniesieniu pozostaje poprawnym profilem o polach 0.

Brak przecięcia i sam kontakt punktowy nie dostarczają użytecznego odcinka.
Zachowujemy kontakt punktowy w oryginalnym profilu audytowym. Istniejący
przypadek numerycznej nierozróżnialności trójkąta od krawędzi w danej
płaszczyźnie ma teraz podtyp `DegenerateProfileError`, nadal dziedziczący
po `ProfileGeometryError`. Warunek, komunikat i tolerancja w TIN są takie
same jak wcześniej; zmieniono jedynie możliwość odróżnienia tego przypadku.

Nie naprawiamy wadliwego modelu. Nakładające się trójkąty, sprzeczne
wysokości i inne błędy geometrii pozostają błędami. Jeśli błąd dotyczy
sprawdzanego sąsiedniego wariantu, wynik ma jawną diagnostykę i zablokowaną
tabelę; nie uznajemy niesprawdzonego wyboru za kompletny.

Po wyczerpaniu poszukiwania nieużyteczny pomiar daje pola **0 i alert
braku pomiaru**, także dla kontaktu punktowego lub nierozróżnialnego
przecięcia. Objętości przyległych odcinków liczymy normalnie z tym zerem.
Samodzielne `intersect_tin` i `compare_profiles` nadal zwracają surowy
kontakt/diagnostykę; regułę po poszukiwaniu stosuje proces robót ziemnych.

## API i położenie geometrii

`run_earthworks(...)` używa zatwierdzonej polityki automatycznie, bez nowego
przełącznika GUI. `sampling_policy=None` jest jawnym trybem diagnostycznym
odtwarzającym obliczenie bez tej korekty. `SamplingPolicy` zapisuje
niezmienne zatwierdzone zasady; nie dodano alternatywnych opcji użytkowych.

| Wynik | Znaczenie |
|---|---|
| `section.station`, `section.frame`, `run.layout` | Oryginalny kilometraż, ramka i powody dodania przekroju |
| `section.geometry_frame` | Rzeczywista ramka pobrania wybranego profilu |
| `measurement_profile.frame`, `reference_profile.frame` | Ta sama rzeczywista ramka pobrania |
| `section.sampling.original` | Oryginalny profil lub opis jego numerycznego zdegenerowania, szerokość i ramka |
| `section.sampling.selected` | Wybrany wariant, jego profil, ramka i szerokość |
| `candidates`, `skipped_offsets` | Sprawdzone warianty i przesunięcia pominięte poza osią |
| `reason`, `width_gain` | Powód wyboru i zmiana szerokości |
| `section.areas`, wiersze/odcinki tabeli | Pola przypisane do **oryginalnego** kilometrażu |

Po wyborze pomiaru profil odniesienia i porównanie liczymy w jego
rzeczywistej ramce. Nie łączymy modeli z różnych płaszczyzn. Brak wymaganego
odniesienia w wybranym miejscu nadal blokuje tabelę; nie wracamy po cichu
do węższego pomiaru ani nie zastępujemy braku odniesienia zerem.

`ProfileComparison.to_section_areas()` zachowuje dotychczasowy kontrakt
i zwraca rzeczywisty kilometraż swojej ramki. Proces jawnie przypisuje te
pola do oryginalnego kilometrażu w `section.areas`, z diagnostyką zastąpienia.
Wynikiem do tabeli jest **`section.areas`**, nie ponowny transfer z porównania
z niezgodnym kilometrażem. Długości odcinków nigdy nie używają przesunięć.

```python
run = run_earthworks(axis, measurement, reference, 0, axis.station_end, 20)
section = run.sections[-1]
print(section.station, section.geometry_frame.station)
for origin, start_enh, end_enh, face_indices in section.profile_spans_3d('reference'):
    print(origin, start_enh, end_enh)
```

`profile_spans_3d('measurement'/'reference')` zwraca oddzielne odcinki
w rzeczywistym miejscu pobrania. Pochodzenie `tin`, `gap_bridge` lub
`reference_extrapolation` pozostaje rozpoznawalne. Przerwy nie stają się
liniami. Wielokąty domiar/H można umieścić w E/N/H przy pomocy rzeczywistej
ramki/profilu, nigdy przez ramkę nominalną tabeli. Nie zaimplementowano DXF.

Diagnostyka `profile_replaced` zawiera oba kilometraże i zmianę szerokości.
Trafia do przekroju oraz przyległych odcinków przez istniejące powiązania
`SectionDiagnosticRef`. `profile_sampling_checked` jest informacją źródłową,
nie alertem odcinka. Brak zastępstwa i zdegenerowanie są czytelnymi alertami.
GUI pokazuje miejsce pobrania w tytule wykresu i szczegółach, szerokości
oryginalną/wybraną oraz pełną listę wariantów w szczegółach technicznych.

## JD3a / real2_pomiarB / real2_odniesienie

Hashe wejść pozostają takie jak w
[KLASYFIKACJA_ROBOT_ZIEMNYCH.md](KLASYFIKACJA_ROBOT_ZIEMNYCH.md).
Nominalny koniec: **112,0830532 m**. Surowa linia nadal nie przecina TIN;
diagnoza [JD3A_KONIEC_OSI.md](JD3A_KONIEC_OSI.md) nie została zanegowana
przez podniesienie tolerancji.

| Wariant | Kilometraż [m] | Szerokość pomiaru [m] | Wynik |
|---|---:|---:|---|
| Oryginalny | 112,0830532 | 0 | Brak przecięcia |
| −0,01 m | 112,0730532 | 4,018128496234 | Wybrany |
| +0,01 m | 112,0930532 | — | Poza osią, bez pobierania |

Wybrany wariant daje **0,784351941116 m² wykopu** i
**0,000044947921 m² nasypu**. Oba profile i linie 3D leżą przy
112,0730532 m. Wiersz tabeli pozostaje przy 112,0830532 m.

Dla zakresu 0..112,0830532 m, kroku 20 m, bez punktów trasy:

| Wynik | Bez korekty | Z profilem zastępczym |
|---|---:|---:|
| Liczba przekrojów | 7 | 7 |
| Długość ostatniego odcinka [m] | 12,0830532 | 12,0830532 |
| Wykop ostatniego odcinka [m³] | 0,570477122838 | 5,309160238852 |
| Nasyp ostatniego odcinka [m³] | 5,124164468094 | 5,124436022153 |
| Suma wykopu [m³] | 6,969990061465 | 11,708673177479 |
| Suma nasypu [m³] | 1195,246771659350 | 1195,247043213410 |
| Bilans nasyp − wykop [m³] | +1188,276781597885 | +1183,538370035931 |

Brak pomiaru przy 0 m pozostaje. Na siatce z krokiem 25 m i punktami trasy
jest nadal 13 przekrojów; braki przy 0 i 3,0118919 m pozostają. Nowe sumy
tej osobnej siatki: wykop 13,757800879681 m³, nasyp 1035,987905036559 m³,
bilans +1022,230104156878 m³. DP1163F/A nadal ma 33 przekroje i 9 braków.

To **obserwacje procesu na danych o sprawdzonych hashach**, nie niezależne
potwierdzenie objętości real2. Szczegóły porównania są w ignorowanym
`output/profile_sampling/jd3a-comparison.json`. Nie dodano pełnych danych.

## Testy i ograniczenia

Python 3.13.7; istniejące środowisko bez instalacji zależności. Punkt
odniesienia: **691 zaliczonych, 1 pominięty**. Nowych testów: **27**, w tym
**25 małych analitycznych** bez `_DATA` oraz dwa lokalne z hashami i jawnym
skipem. Zestaw bez lokalnych danych: **25 zaliczonych, 2 pominięte**.
Pełna regresja: **718 zaliczonych, 1 dotychczasowe pominięcie**.

Analityczne kontrole obejmują granice osi i zakresu, obie strony,
przewagi 0,049/0,050/0,051 m, remisy, zerowe pola, pusty/kontaktowy oraz
numerycznie zdegenerowany profil, brak zastępstwa, rozłączne części,
ekstrapolację i brak odniesienia, odcinki i linie 3D. Nie generowano
oczekiwanych wartości kodem produkcyjnym. Oryginalne wzorce pozostają bez zmian;
tryb surowy jest nadal dostępny do ich diagnostycznego odtworzenia.

Kontrola działającego GUI i zrzutów obejmuje koniec JD3a, rzeczywiste
pobranie, alert przekroju/odcinka, tabelę, oba motywy i przypadki wcześniejszych
etapów. Zrzuty są w `output/qa_cross_sections_sampling`. Nie przebudowano EXE.
Skrypt przekrojów i osobny `tools/gui_smoke.py` dla Różnicy modeli A/B/C
zakończyły się kodem 0. Celowy test błędnego kroku zapisuje oczekiwany błąd
walidacji w logu. Nie utworzono commita ani push.

Siatka 1 mm **może ominąć użyteczne pokrycie pomiędzy próbkami**; jest na to
osobny test. Nie obiecujemy ciągłego przeszukania wszystkich położeń w 1 cm.
Nie zmieniono tolerancji TIN, importu ani dopasowania kilometrażu do styku;
dotychczasowe `geometry_station` i diagnostyka takich dopasowań pozostają.

Zwykły użyteczny przekrój wewnętrzny wymaga jednego przecięcia pomiaru;
graniczny do trzech; poszukiwanie pustego do 21 (oryginał i po 10 na stronę,
z wykorzystaniem już sprawdzonych wariantów). Odniesienie wyznaczane jest
raz, po wyborze. Więcej braków zwiększa czas; zachowanie wariantów zwiększa
pamięć wyniku. Nie dodano indeksu przestrzennego ani streamingu.
Pomiar czasu zależy od cache: przykładowy przebieg JD3a 20 m z korektą po
rozgrzaniu geometrii trwał około 0,04 s; GUI i pierwszy przebieg były wolniejsze.
