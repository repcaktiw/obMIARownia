# Dodatkowe modele i same przekroje

W panelu **Przekroje poprzeczne** sekcja **Dodatkowe modele** jest domyślnie
zwinięta. Można dodawać powierzchnie LandXML przed obliczeniami lub do gotowego
wyniku. W pliku wielopowierzchniowym wybiera się TIN. Checkbox steruje widocznością,
przycisk koloru otwiera dialog Tkintera, nazwę zatwierdza Enter, a × usuwa model.
Pełna nazwa i źródło są w podpowiedziach; komunikaty profili są w Diagnostyce.
Zwinięcie listy nie zmienia widoczności. Lista i legenda mają ograniczoną wysokość
oraz przewijanie, aby zachować dostęp do parametrów i miejsce na wykres.

## Dwa działania

* **Sprawdź dane**, następnie **Oblicz roboty ziemne**: dotychczasowe obliczenia
  pomiaru i odniesienia. Dodatkowe profile powstają osobno, w rzeczywistych
  płaszczyznach pobrania (również po istniejącym przesunięciu pobrania).
  Ich zakres ogranicza skrajny domiar gotowego profilu pomiaru. Jeśli nie ma
  tego zakresu, nie powstaje dodatkowa linia. Dodanie modelu do gotowego wyniku
  uruchamia tylko jego przecięcia, bez ponownego porównania powierzchni/objętości.
* **Generuj same przekroje**: wymaga osi i co najmniej jednej poprawnej
  powierzchni dodatkowej. Nie wymaga pomiaru ani odniesienia i nie wywołuje
  porównania profili, szukania zastępczego pobrania ani obliczeń robót ziemnych.
  Tabela pokazuje kilometraż i dostępność profili; pola, objętości i bilans nie
  istnieją w tym wyniku. Raporty robót ziemnych PDF/XLSX są wyłączone.

Zakres kilometrażu (**Cała oś** / **Wskazany zakres od–do**) i szerokość
(**Pełny zasięg modeli** / **Lewa i prawa granica od osi**) są niezależne.
Granice wpisuje się jako nieujemne odległości od osi, np. lewa `15`,
prawa `10` daje domiary od −15 do +10 m. Wpisanie granic automatycznie
włącza ograniczenie szerokości; wyczyszczenie obu pól przywraca pełny zasięg.
Dotychczasowe sposoby pikietowania, krok i punkty charakterystyczne pozostają.
W samych przekrojach każdy model ma własny pełny zasięg. W robotach ziemnych
modele dodatkowe nie rozszerzają zakresu pomiaru ani obliczeń. Braki pokrycia
pozostają przerwami; nie stosuje się ekstrapolacji ani mostkowania luk.

Numer modelu jest trwały w projekcie. Usuwanie go nie zwalnia numeru; po 99
następuje 100. Paleta dziesięciu wskazanych kolorów powtarza się niezależnie od
usuwania i edycji. Legenda identyfikuje model numerem i nazwą.

## Zapis i aktualność

Kontener ZIP `.obmiar` pozostaje w wersji 1. Rozszerzenie dotyczy jawnie
wersjonowanego modelu snapshotu (wersja 2), z zamkniętą listą rekordów JSON:

* `snapshot`: roboty ziemne, oryginalne rekordy obliczeń oraz dodatkowe modele;
* `profiles_snapshot`: samodzielny zestaw ramek i profili, bez tabeli, pól,
  podstawowych modeli, reguł obliczania objętości i fikcyjnych wartości zero.

Oba warianty przechowują ustawienia, selektory powierzchni i fingerprinty XML,
numery/nazwy/kolory/widoczność modeli, licznik następnego numeru oraz fragmenty
geometrii i osobną diagnostykę. Starsze snapshoty wersji 1 są odczytywane bez
przeliczenia i bez dopisywania modeli. Zapis niezmienionego starego modelu
zachowuje jego dawny schemat. Nowsze nieobsługiwane wersje nadal blokują odczyt
oraz nadpisanie. Poprzednie wydania aplikacji nie otworzą nowych snapshotów.

Bez XML można oglądać i eksportować zapisaną geometrię. Opcja **Dołącz dane
źródłowe** obejmuje również dodatkowe XML, z istniejącą kontrolą fingerprintów
i deduplikacją bajtów. Samo otwarcie projektu nie parsuje TIN. Zmiany wyglądu
modeli oznaczają niezapisany projekt i nie wymagają obliczenia robót ziemnych.

Zmiana osi, parametrów lub źródeł podstawowych unieważnia bieżący widok i
blokuje zapis nieaktualnego wyniku, zgodnie z dotychczasową polityką aplikacji.
Po ponownym generowaniu/obliczeniu dodatkowe modele są przecinane od nowa.
Brak albo zmiana ich źródła daje osobny komunikat i brak nowej geometrii;
stare linie nie są przenoszone do nowego wyniku. Ponowne generowanie wymaga
zgodnych zewnętrznych XML; automatyczne przeliczanie z dołączonych XML nie jest
podłączone (tak samo jak dla podstawowych źródeł). Przed pierwszym wygenerowaniem
wyniku projekt pozostaje niezapisanym formularzem, zgodnie z istniejącą polityką.

DXF 2007 zachowuje konwencje identyfikatora przekroju i współrzędnych 2D/3D.
Widoczne modele trafiają na warstwy `<ID>_dodatkowy_model_<numer>`, z kolorem
True Color. Osobne odcinki i kontakty punktowe nie tworzą połączeń przez luki.
Eksport samych profili ma własne opisy/ramki i nie tworzy warstw wykopu/nasypu.
Eksport zapisanych robót ziemnych również działa bez XML; odtwarza parametry
zapisanej osi, stosując dotychczasową aproksymację łuków i klotoid.

## Weryfikacja

Testy funkcjonalne: `tests/test_additional_models.py` oraz pełny zestaw pytest.
Test GUI: `tools/gui_additional_models_smoke.py`, opcjonalnie `--inspect`.
Artefakty testu trafiają do ignorowanego `output/qa_additional_models`.
Test używa rzeczywistych widgetów i robotników, obu trybów, obu motywów,
modeli dodanych przed i po obliczeniu, zapisu/odczytu, DXF i raportów.

Do kontroli ręcznej: wybór TIN z wielopowierzchniowego XML, Enter przy zmianie
nazwy, zatwierdzenie/anulowanie systemowego wyboru koloru, długie podpowiedzi,
przewijanie listy/legendy przy wielu modelach, kompaktowe okno i skalowanie DPI.
Sprawdzić również pliki DXF w docelowym CAD, w tym True Color, położenie,
widoczność i luki. Automatyczny audyt ezdxf nie zastępuje otwarcia w CAD.

Weryfikacja wdrożenia (Windows, Python 3.13.7): **955 passed, 1 skipped**
w pełnym zestawie; pominięcie dotyczy istniejącej pustej listy
`tests/data/validation.json`. Po końcowych korektach prezentacji: **72 passed**
w testach modeli, widoku, adaptera przekrojów i sesji projektu. `pip check`,
`compileall` oraz `git diff --check` zaliczone. Test GUI zakończył się `QA: OK`,
bez błędów callbacków; objął też wybór TIN z katalogu i rzeczywiste obliczenie
w module Różnica modeli, zachowane po przełączeniach.

Obejrzano wykresy obu wariantów w obu motywach; pokazane linie palety są
czytelne, więc palety nie zmieniono. Lista i legenda zostały sprawdzone
programowo na rzeczywistych widgetach (etykiety, widoczność, ograniczenie
wysokości), ale **nie wykonano wizualnej kontroli całego okna**. Narzędzie
Computer Use zgłaszało `native pipe is unavailable` / `os error 2`.
Wizualne sprawdzenie listy, legendy i natywnego dialogu koloru pozostaje
wśród powyższych testów ręcznych. Anulowanie wyboru koloru sprawdza test
jednostkowy; nie deklaruje się ręcznego użycia dialogu.
