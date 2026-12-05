# Pełny TIN w podglądzie i PDF - 04.12.2026

Pomiary poniżej pochodzą z poprzednika aplikacji. Polecenia dostosowano do
obMIARowni; bieżące wyniki testów: [PRZEMIANOWANIE.md](PRZEMIANOWANIE.md).

## Przyczyna przerw

Dotychczasowe `np.linspace(0, count-1, 20000, dtype=int)` wybierało pojedyncze ściany z listy. Nie była to decymacja przez zwijanie krawędzi ani triangulacja uproszczonej powierzchni. Odrzucone ściany pozostawiały puste miejsca. Zmiana kolejności ścian w pliku wpływała na rozkład przerw. Obliczenia miały pełne dane, ale zarówno GUI, jak i raport otrzymywały niepełny obraz.

W dostarczonych plikach góry jest od 52 074 do 191 353 ścian. Dla H3G stary podgląd zawierał jedynie 10,45% ścian. Samo podniesienie progu odsuwałoby problem do następnego większego pliku.

## Zastosowana zmiana

- Wszystkie aktywne trójkąty odczytane z LandXML są rysowane, także powyżej 20 tys.
- Jednorazowy rzut wierzchołków NumPy, rzeczywiste proporcje E/N/H, lokalny początek dla dużych współrzędnych.
- Pełne ściany rysuje Matplotlib Agg `PolyCollection`. Zastępuje to cięższe przekształcenia `Poly3DCollection`, zachowując sortowanie ścian według średniej głębokości. Nie jest to z-buffer; przy skomplikowanych przesłonięciach metoda malarza może mieć błędy kolejności, tak jak wcześniejsze sortowanie mplot3d.
- Dla gęstych siatek wyłączone są tylko kreski krawędzi. Antyaliasing styków jest wyłączony, aby uniknąć prześwitów koloru tła. Nie ma łatania ani powiększania ścian.
- Oryginalna łączność TIN zachowuje obrys niewypukły, rozłączne części i rzeczywiste dziury. Nie wprowadzamy retriangulacji, rastra wysokości, dodatkowych punktów ani modyfikacji danych obliczeniowych.
- GUI i PDF używają tej samej funkcji. Raport podaje liczbę trójkątów pełnego TIN. Nie dodano zależności.

## Pomiary na `_haldy`

Windows 11, Python 3.13.7, NumPy 2.2.6, Matplotlib 3.10.8. Każdy plik badano w nowym procesie. Czas rysowania obejmuje projekcję, rysowanie, legendę i kodowanie PNG 1120 × 728, bez odczytu XML, analizy geometrii i obliczeń objętości. Pamięć to szczytowy working set całego procesu, razem z importami i modelem. Pomiary jednorazowe, azymut 45°, motyw jasny.

| Model | Punkty | Trójkąty | Rysowanie | Szczyt procesu |
|---|---:|---:|---:|---:|
| H1D | 2 041 | 2 039 | 0,132 s | 70,77 MB |
| H1G | 43 864 | 85 684 | 0,725 s | 111,03 MB |
| H2D | 2 373 | 2 371 | 0,253 s | 70,57 MB |
| H2G | 54 671 | 106 967 | 0,900 s | 121,80 MB |
| H3D | 2 681 | 2 679 | 0,131 s | 70,55 MB |
| H3G | 97 018 | 191 353 | 1,556 s | 164,90 MB |
| H4D | 1 569 | 1 567 | 0,095 s | 69,89 MB |
| H4G | 26 823 | 52 074 | 0,452 s | 94,08 MB |
| H5D | 1 751 | 1 749 | 0,131 s | 70,19 MB |
| H5G | 41 596 | 81 439 | 0,678 s | 109,54 MB |
| H6D | 1 929 | 1 927 | 0,127 s | 70,50 MB |
| H6G | 50 241 | 98 551 | 0,891 s | 118,02 MB |

Dodatkowo H3G w ciemnym motywie, kąty 45°, 75°, 225°: 1,530 / 1,504 / 1,477 s, szczyt całej sesji 170,45 MB. Skróty SHA-256 punktów i ścian przed/po rysowaniu były identyczne dla wszystkich plików.

Próba samego usunięcia limitu przy zachowaniu starego mplot3d dla H3G trwała 8,548 s, ze szczytem procesu 605,05 MB. Ten pomiar wykonano po wcześniejszym podglądzie 20 tys. ścian w tym samym procesie, więc nie jest ścisłym porównaniem pamięci dwóch nowych procesów. Potwierdza jednak koszt starej ścieżki pełnego rysowania. Nie wyciągamy z tych pomiarów gwarancji dla milionów ścian ani innych komputerów.

## Kontrola poprawności

`python -m pytest -q`: **30 passed, 1 skipped**. Sześć nowych przypadków regresyjnych sprawdza:

- rzeczywiste pokrycie pikseli wnętrza modelu o 21 632 trójkątach, dla jasnego i ciemnego motywu oraz dwóch azymutów; ponad 99,9% pikseli wnętrza ma kolor powierzchni;
- zachowanie tła w prawdziwej dziurze i we wklęsłym wycięciu;
- brak zmian punktów i ścian oraz izometryczne proporcje osi, niezależność od dużego przesunięcia współrzędnych;
- PDF z dużym modelem: osadzony obraz RGB jest identyczny z pełnym podglądem, a objętość płaskiego modelu odpowiada wzorcowi analitycznemu.

Skontrolowano wizualnie sześć rzeczywistych modeli góry, trzy obroty H3G w ciemnym motywie oraz podgląd GUI i raport H3G. W oknie rzeczywiście wykonano analizę oraz obliczenia B dla H3G z poziomem 84,20 m, zmianę motywu i obrót do 75°. Analiza razem z odczytem i rysowaniem zajęła 14,523 s. Raport jest kontrolą obrazu; odniesieniem jest wpisana rzędna, a nie H3D. Nie jest to porównanie objętości z niezależnym wynikiem pomiarowym.

## Odtworzenie

```powershell
.venv-obmiarownia/Scripts/python.exe -m pytest -q
.venv-obmiarownia/Scripts/python.exe tools/benchmark_view.py --input _haldy --output output/render_review/all
.venv-obmiarownia/Scripts/python.exe tools/benchmark_view.py --input _haldy/H3G.xml --output output/render_review/rotations --angles 45 75 225 --dark
```

Surowe pomiary: `output/render_review/all/measurements.json`, `output/render_review/rotations/measurements.json`. Każdy przebieg zapisuje podglądy PNG. Raport kontrolny: `output/pdf/H3G_pelny_TIN.pdf`. Modele użytkownika i wygenerowane wyniki pozostają w katalogach ignorowanych przez Git.

Brak limitu liczby ścian nie oznacza stałego zużycia pamięci. Raster wynikowy ma ograniczoną rozdzielczość, a pamięć i czas nadal rosną z liczbą ścian. Dotychczasowe kwestie analizy jednostek, topologii i dokładności geodezyjnej pozostają opisane w WALIDACJA.md.
