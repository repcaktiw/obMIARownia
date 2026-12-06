# Walidacja z plików użytkownika

Wzorce przyszłego modułu przekrojów są opisane osobno w
[cross_sections/README.md](cross_sections/README.md). Nie są przypadkami
silnika hałd i nie należy dopisywać ich do `validation.json`.

`saiyanpile_legacy.xml` jest małym, syntetycznym eksportem utworzonym przed
przemianowaniem przez niezmieniony kod SaiyanPile 1.0.0 z commita `10b6271`
w tej kopii repozytorium (05.12.2026). Zawiera deklarację EPSG:2176 oraz
oddzielny ręczny wybór EPSG:2177 w `SaiyanPileSpatialReference`.
To stały wzorzec zgodności formatu, a nie niezależna walidacja terenowa.

Dodaj dane lokalnie (zalecane poza repozytorium dla dużych modeli) i wpis w `validation.json`. Ścieżki względne są względem tego katalogu; można podać bezwzględne. Puste `[]` oznacza, że nie dostarczono jeszcze danych terenowych; pytest pokaże pominięty test, nie fikcyjną walidację.

Przykład wpisu:

```json
[
  {
    "name": "Ćwiczenie 1",
    "top": "C:/dane/gora.xml",
    "top_surface": 0,
    "bottom": "C:/dane/dol.xml",
    "bottom_surface": 0,
    "mode": "A",
    "fill_top": false,
    "fill_bottom": false,
    "accept_extrapolation": false,
    "above": 12500.25,
    "below": 10.5,
    "tolerance_m3": 0.01
  }
]
```

Dla B podaj `level` i pomiń `bottom`. Dla C pomiń `bottom` i `level`. Indeksy powierzchni są od zera. Każde oczekiwanie musi mieć niezależnie ustalone źródło; nie przepisuj wyniku aplikacji jako wzorca. Uruchom `python -m pytest tests/test_validation_files.py -v`.
