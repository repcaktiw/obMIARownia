# Rozszerzony zakres numeryczny klotoid

Nowe wzorce z 2026-12-07; nie zastępują i nie modyfikują wcześniejszych danych
w [clothoids](../clothoids/README.md), [arcs](../arcs/README.md) ani głównego
`../reference-values.json`. Pliki XML/JSON są chronione przed konwersją końców
linii przez istniejący `.gitattributes` w korzeniu repozytorium.

## Zawartość

- `JD1-spiral-9.xml`, `JD2-spiral-3.xml`, `JD2-spiral-15.xml`: surowe elementy
  Spiral z `../../../../_DATA/real3/JD1_JD2.xml`, opakowane w pojedynczą oś.
- `Civil-JD13-spiral-4.xml`: surowy Spiral z osi JD13, indeks osi 19 w
  `../../../../_DATA/osie/03_DK29_civil.xml`. Nie dopisano staStart do elementu;
  początek minimalnej osi wyznaczono z poprzednich źródłowych długości.
- Osiem syntetycznych `enter/exit-cw/ccw-L20/L80-R30.xml`: oba kierunki
  i oba przejścia INF→R / R→INF, w tym granica wcześniejszego argumentu 1
  i argumenty do 4. End i PI wyznacza niezależny rachunek Decimal.
- `reference-values.json`: SHA-256 źródeł i wyciągów, atrybuty, pełne pikietaże
  oraz próbki początku, wnętrza i końca. `center_en` zachowuje surowy End,
  `computed_en` podaje wynik całki przed zastosowaniem reguły końca źródłowego.
- `generate_reference.py`: generator konserwacyjny, nieuruchamiany przez pytest.

## Niezależność wzorca

Generator korzysta z istniejącego, samodzielnego rachunku Decimal z wcześniejszego
generatora: 80 cyfr roboczych, 61 wyrazów bezpośrednio rozwiniętego dwumianem
szeregu wykładniczego. Nie importuje kodu aplikacji i nie używa produkcyjnej
rekurencji ani podziału całki. Trigonometria wzorców także jest liczona w Decimal.
Ładuje wcześniejsze funkcje przez runpy bez wywoływania ich procedury zapisu.
Wszystkie nowe pliki zapisuje wyłącznie w tym katalogu.

Normalna nowych wzorców ma aktualną konwencję: `(u_N, -u_E)` w prawo,
domiar ujemny w lewo. Starszych wzorców z historyczną normalną nie zmieniono.

Odtworzenie wymaga zgodnych oryginalnych źródeł i uruchomienia z korzenia repo:

```powershell
.venv-obmiarownia/Scripts/python.exe -B tests/data/cross_sections/clothoids_extended/generate_reference.py
```

Testy podstawowe działają bez `_DATA`. Testy pełnych osi i procesu real3 mają
jawną kontrolę SHA-256 i skip przy braku źródeł. Lokalizację można zmienić przez
`OBMIAROWNIA_PROFILE_DATA_DIR` oraz `OBMIAROWNIA_DK29_DATA_DIR`.

Wyniki: [audyt importu osi](../../../../docs/AUDYT_IMPORTU_OSI_LANDXML.md).
