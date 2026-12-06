# Małe osie wersjonowane

Pliki są niezmienionymi kopiami niewielkich źródeł z etapu 2:

| Fixture | Źródło lokalne względem repozytorium | SHA-256 |
|---|---|---|
| `droga_Synt1.xml` | `_DATA/synt1/droga_Synt1.xml` | `cebef472d272d75496fbe6e2570e25afff1d5b1e14dbf60c2be4a6048ea4cdc5` |
| `droga_synt2.xml` | `_DATA/synt2/droga_synt2.xml` | `2c5676c351ca44beaf234920ae823593ba67cac885c0e3f4c0611667bedd1a14` |

Osie mają odpowiednio jedną i dwie proste oraz po jednym profilu z dwoma
surowymi PVI. Są używane bez katalogu `_DATA`. Oczekiwania geometryczne
i hashe pochodzą z `../reference-values.json`; testy kontrolują również hash
tego zabezpieczonego JSON. Drobne różnice końców prostych i zakresów profili
pozostawiono bez zmian. Nie dodano TIN-ów ani dużych danych rzeczywistych.

Pozostałe niewielkie przypadki (niezerowy pikietaż, wiele profili, błędne
jednostki, nieobsługiwana geometria, uszkodzony XML i bezpieczeństwo XML)
są tworzone jawnie przez testy w ich katalogach tymczasowych.
