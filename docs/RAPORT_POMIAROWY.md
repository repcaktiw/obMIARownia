# Jednostronicowy raport pomiarowy

Eksport PDF przedstawia wyniki `Result` bez zmiany silnika obliczeń. Objętość oznacza objętość powyżej odniesienia, Wykop oznacza objętość poniżej, a bilans jest ich różnicą. Liczby są formatowane do dwóch miejsc po przecinku wyłącznie na etapie prezentacji.

W panelu danych raportu należy podać nazwę obiektu; data opracowania domyślnie odpowiada dacie bieżącej i pozostaje edytowalna. Lokalizacja i wykonawca są opcjonalne. Opis odniesienia wynika z wybranego trybu i danych analizy. Nazwy źródeł nie zawierają katalogów.

Raport ma jedną stronę A4 pionowo, marginesy boczne 15 mm, tekst podstawowy 9,5 pkt i objaśnienia 9 pkt. Dolna granica treści wynosi 50 mm od dołu strony, a stopka znajduje się poniżej 15 mm: pomiędzy nimi pozostaje co najmniej 35 mm wolnego miejsca, bez pól i opisów podpisu. Układ mierzy tekst i tabelę przed zapisem. Ilustracja otrzymuje od 48 do 94 mm wysokości; podgląd dla PDF dopasowuje proporcje do przydzielonego miejsca. Jeśli treść jest za długa, eksport zgłasza `ReportLayoutError`, widoczny w standardowym komunikacie aplikacji, i nie nadpisuje istniejącego pliku. Treść nie jest ucinana.

Renderer raportu korzysta ze wszystkich oryginalnych ścian modelu góry po analizie i z kąta wybranego w aplikacji. Nie próbkuje siatki ani nie tworzy zastępczej geometrii. Pomija jedynie linie krawędzi, używa białego tła i ciągłej skali viridis z legendą rzędnych w metrach. Nie zmienia danych obliczeniowych.

Informacje o pominięciach, dziurach góry poza modelem i ekstrapolacji pochodzą z pól liczbowych wyniku. Informacje o wypełnieniu odniesienia oraz dokładna rzędna są przekazywane z analizy. Ostrzeżenia dotyczące jednostek są zachowane; komunikaty o układach współrzędnych pozostają w aplikacji.

## Weryfikacja

Bieżące wyniki obMIARowni: [PRZEMIANOWANIE.md](PRZEMIANOWANIE.md).
Poniższy opis czterech raportów i liczba 43 zaliczonych testów dotyczą
historycznej weryfikacji poprzednika, nie ponownego pomiaru danych H1.

```powershell
.venv-obmiarownia/Scripts/python -m pytest -q
.venv-obmiarownia/Scripts/python tools/verify_report.py
```

Druga komenda wymaga opcjonalnego pakietu PyMuPDF, używanego tylko do kontroli, i tworzy PDF, kolorowe oraz czarno-białe PNG i zapis wartości wejściowych w `output/pdf/`. Korzysta z dostępnego przykładu demonstracyjnego i modeli H1, jeśli znajdują się w `_haldy`, oraz jawnie utworzonych geometrii testowych dla pominięć, ekstrapolacji i wypełnienia dziur. Geometrie testowe nigdy nie zastępują danych użytkownika w aplikacji.

Sprawdzono cztery raporty: demonstracyjny, H1, długie dane z jednoczesnym pominięciem 1,00 m² i ekstrapolacją 6,00 m² (40,00%) oraz wypełnienie dziur z odniesieniem interpolowanym z obwiedni. Każdy ma dokładnie jedną stronę A4, komplet wyników zgodnych z obliczeniami oraz zachowany obszar wolny od tekstu. Obejrzano renderowane strony, w tym wydruk w skali szarości. H1: Objętość 1 909,36 m³, Wykop 4,44 m³, bilans 1 904,92 m³. To kontrola zgodności prezentacji z silnikiem, nie niezależne potwierdzenie pomiaru geodezyjnego.

Zestaw testów: 43 zaliczone, 1 pominięty (pusta lista zewnętrznych przypadków walidacyjnych). Testy obejmują trzy tryby odniesienia, wartości ujemnego bilansu, polskie znaki, długie metadane, obie opcje wypełnienia, kontrolę niezmienności danych i ochronę istniejącego PDF przy przepełnieniu układu. Kontrola obrazu gęstej siatki obejmuje także renderer raportu. Bardzo duże modele nadal wymagają czasu i pamięci proporcjonalnych do liczby ścian.
