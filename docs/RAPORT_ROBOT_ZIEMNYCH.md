# Raport robót ziemnych PDF / XLSX

W module **Przekroje poprzeczne** użyj **Raport PDF…** lub **Raport XLSX…**
i wybierz nazwę oraz katalog. Raport jest dostępny po obliczeniu lub otwarciu
projektu `.obmiar`; nie wymaga odczytu XML ani ponownego obliczania TIN.
Zmiana ustawień unieważnia wynik i wyłącza eksport. Anulowanie dialogu
niczego nie zapisuje. Błędy trafiają do istniejącego panelu komunikatów.
Zastąpienie pliku potwierdza standardowy dialog zapisu.

## Dane i precyzja

`earthworks_report.build_report` tworzy niemutowalny `EarthworksReport`, wspólny
dla obu generatorów z `earthworks_report_export`. Nie jest drugim silnikiem.
Wiersze tabeli wynikowej są przypisane do nominalnych przekrojów i sprawdzane
pod kątem zgodności pikietażu. Dane raportu pozostają niezależne od widgetów.

| Pozycja | Źródło |
|---|---|
| Odcinek | Faktycznie obliczony zakres `settings.start/end`, bez wymyślonej nazwy zadania |
| Data | Lokalna data generowania, a nie data projektu ani pomiaru |
| Oś, pomiar, teren odniesienia | Nazwa pliku i elementu w wyniku; w snapshocie preferowane `inputs.files/selections`, następnie zachowane metadane modeli |
| Pikietaż | Nominalne `section.station`, format kilometrowy aplikacji do centymetra |
| Pola przekrojów | Efektywne pola z tabeli, a przy braku tabeli dostępne `section.areas` |
| Odległości, średnie pola, objętości | Istniejące `row.interval`, przypisane do końca odcinka |
| Sumy | Wyłącznie `table.total_cut_volume/total_fill_volume` |

Snapshot wersji 1 przechowuje wszystkie te dane. Nie zmieniono schematu,
wersji kontenera, dekodera ani zasad otwierania starszych projektów. Niepełna
informacja o nazwach jest oznaczona `—`; nazw nie odtwarza się z aktualnego
formularza, nazwy pliku projektu ani dostępności XML. Raport nie zawiera
diagnostyki luk i ekstrapolacji ani rysunków przekrojów.

Liczby są formatowane do dwóch miejsc. Model raportu nie zaokrągla danych,
nie sumuje wydrukowanych liczb i nie oblicza ponownie odcinków. XLSX zapisuje
wartości liczbowe (także pikietaż w metrach i datę Excela), bez formuł.
Obowiązują standardowe ograniczenia precyzji liczb Excela; zapis nie zmienia
wyników w aplikacji ani snapshocie. Suma liczb widocznych po zaokrągleniu może
różnić się od wyświetlonej sumy aplikacji. Separator liczb w XLSX zależy od
ustawień Excela; PDF używa przecinka dziesiętnego i spacji grupującej tysiące.

## Braki i wyłączenia

Obecny silnik oraz snapshot nie mają flagi wyłączenia całego przekroju ani
interakcji GUI do jego wyłączania. Nie dodano jej w etapie raportów.
Wyłączenie przerwy pomiędzy rozłącznymi fragmentami pomiaru dotyczy fragmentu
profilu, nie całego przekroju: raport zachowuje jego rzeczywiste pola i objętości.

Przekrój bez wyniku pól pozostaje w tabeli z pikietażem i pustymi polami
obliczeniowymi. W obecnym silniku nierozstrzygnięte porównanie powoduje
`table=None` dla całego przebiegu, więc żaden odcinek ani suma nie jest wtedy
raportowany. Dostępne pola pozostałych przekrojów można wyeksportować;
sumy mają oznaczenie `—`. Raport nie interpoluje i nie łączy przekrojów ponad
brakującym wynikiem. Nie wyprowadza częściowych sum.

`measurement_missing` to inny przypadek: silnik jawnie przyjmuje pola zerowe
i wylicza oba sąsiednie odcinki. Raport pokazuje **0,00** i te same objętości,
bez zmiany zera na pusty wiersz. Pierwszy przekrój nie ma odcinka wejściowego.
Puste pola / `—` oznaczają brak wyniku lub „nie dotyczy”. Przyszłe prawdziwe
wyłączenia wymagają najpierw ustalenia ich semantyki w silniku i modelu zapisu.

## Wygląd i zapis

Punktem odniesienia były rzeczywiste pliki
`_INFO/Makieta_raport_roboty_ziemne.pdf` oraz
`_INFO/Makieta_raport_roboty_ziemne.xlsx` (nazwa XLSX różni się od podanej
w zleceniu). Nie są zależnościami uruchomienia ani pakowania.

Oba formaty mają osiem kolumn w kolejności makiet, odcinek, datę, nazwy źródeł,
karty sum i końcowy wiersz SUMA. Zachowano szare nagłówki, ceglaste tło wykopu
i zielone nasypu. Pełne nazwy źródeł są na osobnych wierszach, aby zmieścić
nazwę pliku oraz elementu. Nie dodano pól opisowych ani formularza.

PDF: A4 poziomo, osadzone istniejące fonty DejaVu Sans z Matplotlib
(polskie znaki, m², m³), powtarzany nagłówek tabeli, numer każdej strony,
wiersze niepodzielne, ostatni przekrój razem z sumą. XLSX: szerokości kolumn,
zawijane nagłówki, zamrożenie przy C13, wydruk A4 poziomo, jedna strona
na szerokość i dowolnie wiele w pionie, powtarzany wiersz 12 i numeracja stron.
Nie należy skalować całego raportu do jednej strony na wysokość.

Generatory najpierw tworzą dokument w pamięci, następnie zapisują plik
tymczasowy w katalogu docelowym i publikują go atomowo. Domyślne API
odmawia nadpisania pliku; `overwrite=True` zezwala na zastąpienie.
Nieudane generowanie lub publikacja zachowuje poprzednią zawartość.

## Zależności i sprawdzenie

PDF wykorzystuje istniejący ReportLab 4.4.5 oraz fonty Matplotlib.
XLSX dodaje `openpyxl==3.1.5` (MIT/Expat) i pośrednio
`et-xmlfile==2.0.0` (MIT). Zależność wykonawcza jest w `requirements.txt`,
obie wersje w constraints, a metadane i licencje w spec PyInstaller.
Excel nie jest wymagany do eksportu. Dokumentacja biblioteki:
https://openpyxl.pages.heptapod.net/openpyxl/index.html.

Weryfikacja 07.12.2026, Windows / Python 3.13.7:

- `python -m pytest -q`: 897 zaliczonych, 1 istniejący test pominięty;
  13 nowych przypadków raportowych obejmuje zgodność wyników, precyzję,
  zera/braki, odcinki, XLSX, wielostronicowy PDF i eksport z `.obmiar` bez XML.
- `python tools/gui_reports_smoke.py`: rzeczywiste widgety i worker,
  obliczenie i snapshot, obydwa formaty, anulowanie, błąd zapisu,
  100/125/150% i oba motywy; przełączenie do modułu hałd.
- `pip check`, `compileall`, `git diff --check`.
- Odczyt wygenerowanych plików przez openpyxl/pypdf, renderowanie PDF
  przez PDFium oraz porównanie obrazów z makietami. Długi PDF: 301 przekrojów.
- Weryfikacja w osobnej ukrytej instancji Microsoft Excel: liczbowe wartości,
  poprawny pikietaż `0+000.00` / `0+025.00`, data i wydruk wielostronicowy.
  Podgląd pomocniczego renderera XLSX nie obsługuje tych formatów poprawnie;
  o ich poprawności rozstrzyga kontrola w natywnym Excelu.
- Kontrolny build PyInstaller onedir do `output/report-build` w kompletnym
  środowisku `.venv-obmiarownia`. Oddzielne zastane środowisko build nie miało
  wcześniejszej zależności ezdxf; nie zmieniano wersji tej biblioteki.
- Self-test kontrolnego EXE: `ok=true`, PDF hałd, GUI/Tcl/Tk, LandXML,
  ikony i dane CRS offline. Potwierdzono obecność modułów raportów,
  openpyxl, et_xmlfile oraz plików LICENCE obu bibliotek w paczce.

Pliki kontrolne i obrazy są w ignorowanym `output/qa_reports`. Skrypt GUI
tworzy je ponownie bez prywatnych danych `_INFO` / `_DATA`. Zależności QA
(pypdf, renderer PDFium i zainstalowany Excel) nie są zależnościami aplikacji.
