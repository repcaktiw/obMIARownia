# Dane do przecięcia pojedynczego TIN

> Konwencja źródłowa wzorców ramek osi jest historyczna: dodatni domiar oznaczał
> lewą stronę osi. Oryginalnych JSON, XML, hashy ani generatora wzorców
> nie zmieniono. Bieżące API przyjmuje ujemny domiar w lewo i dodatni w prawo.
> Testy tych ramek odwracają normalną, mapują domiar `d=-t_źródłowe`, zakres
> `[a,b] -> [-b,-a]`, a punkty porządkują rosnąco; H, E/N, pola i objętości
> pozostają bez zmian. Szczegóły: [konwencja domiarów](../../../../docs/DOMIARY.md).


`analytic-meshes.json` zawiera małe, jawne Mesh w E,N,H (metry), z indeksami
ścian od zera i ręcznie wyznaczonymi wynikami. Nie powstały przez nowy kod
produkcji. Obejmują poziomą płaszczyznę H=5, płaszczyznę H=2E+3N+7,
załamanie zależne od konkretnej przekątnej triangulacji, styczny trójkąt,
pierścień z otworem oraz dwie rozłączne części. Pozostałe niewielkie przypadki
są zapisane jawnie w kodzie testów: wspólna krawędź, T-styk, mała przerwa,
odwrócenie kierunku, numeryczna zgodność H i wadliwa geometria.

Sześć małych XML jest bajtowo identycznymi kopiami źródeł etapu 2:

| Fixture | Źródło |
|---|---|
| synt1_102.xml | _DATA/synt1/synt1_102.xml |
| synt1_odniesienie.xml | _DATA/synt1/synt1_odniesienie.xml |
| synt1_modelA.xml | _DATA/synt1/synt1_modelA.xml |
| synt1_modelV.xml | _DATA/synt1/synt1_modelV.xml |
| synt2_A.xml | _DATA/synt2/synt2_A.xml |
| synt2_B.xml | _DATA/synt2/synt2_B.xml |

Łącznie około 16 KB; nie dodano dużych modeli rzeczywistych ani makiet.
Hashe w sources.json są sprawdzane także względem niezmienionego
`../reference-values.json`, SHA-256
`4abf51d907b24ce7cb0acf03777cd422c59d308c38efa31ea11c12340693c455`.
Fixture'y osi pozostają w istniejącym katalogu `../alignments` i również
są sprawdzane z właściwym hashem źródła. `.gitattributes` zapobiega
konwersji bajtów XML/JSON przy checkout.

## Niezależne oczekiwania

Dla płaszczyzn i przekątnych wystarcza podstawienie do równania lub
liniowa interpolacja na jawnych krawędziach. Przykład przekroju N=5,
C=(5,5), n=(1,0): dla H=2E+3N+7 dostajemy H=32+2t na t=-5..5.
Ta sama czwórka punktów z inną źródłową przekątną daje inny profil;
test chroni przed zastąpieniem triangulacji przez nową siatkę.
Pierścień i dwie osobne części mają ręcznie ustalone przedziały
[-3,-1] i [1,3] z przerwą (-1,1), bez rozstrzygania rodzaju tej przerwy.

Zabezpieczony wzorzec etapu 2 zawiera 18 scenariuszy synt1/synt2.
Testy sprawdzają każdy model osobno (36 przypadków), z ramką wyznaczoną
przez API osi/pikietowania, zakresem t zapisanym w scenariuszu oraz
H z `profile_offset_measurement_reference`. Kolumna measurement/reference
oznacza przyjętą rolę w starym scenariuszu, nie rozpoznanie po nazwie pliku.
Nie porównuje się dwóch profili w nowym API i nie liczy pól ani objętości.

Stara tabela zawiera również przecięcia dwóch profili, nie tylko krawędzie
jednego TIN. Dlatego nie wymaga się, by nowy profil miał identyczną listę
węzłów. Porównywane są wysokości liniowych spans w podanych domiarach.
Na granicy stosuje się testowe dopasowanie do najbliższego końca do 1e-6 m,
z tolerancją H 1e-7 m. To zgodność porównania ze wzorcem Decimal i ramką
float64, nie produkcyjne łączenie luk. Osobny test zachowuje rzeczywistą
przerwę 1e-10 m, mimo że jest mniejsza od tolerancji klasyfikacji linii.

## Źródła lokalne

sources.json zapisuje SHA-256 real2 A/B/odniesienia, real3 pomiaru/odniesienia,
D-98-0 i wadliwego D-odhumusowanie z real1. Dla sześciu poprawnie wczytywanych
modeli zapisano parametry **linii diagnostycznej**, nie domyślną szerokość
ani wzorzec rzędnych pochodzący z nowej produkcji. Linia A przechodzi przez
wnętrza obu części rozłącznego modelu. Dodatkowe kontrole używają ram
z wersjonowanych osi DP1163F i JD3a, z weryfikacją hashy osi.

Granice lokalnych profili sprawdzane są odmienną metodą: GEOS przecina linię
z unią źródłowych trójkątów. W środkach spans wysokości wyznaczane są
niezależnym rachunkiem barycentrycznym Decimal (50 cyfr). Tolerancje testowe:
granice 1e-6 m, wysokości 1e-7 m. Nie stanowi to globalnej walidacji modelu
ani niezależnego pomiaru projektowego z CAD.

Brak pełnego XML oznacza skip; niezgodny SHA-256 oznacza błąd przed odczytem.
`D-odhumusowanie.xml` ma nadal powodować błąd istniejącego czytnika z powodu
zdegenerowanych ścian. Nie filtruje się ich na potrzeby uzyskania profilu.

```powershell
.venv-obmiarownia/Scripts/python.exe -B -m pytest -q -p no:cacheprovider -ra tests/test_terrain_profile.py
```

Domyślny katalog danych lokalnych to _DATA. Opcjonalna zmienna testowa
`OBMIAROWNIA_PROFILE_DATA_DIR` wskazuje jego zamiennik z podkatalogami
real1/real2/real3. Ustawienie jej w procesie potomnym na pusty katalog
potwierdziło działanie bez źródeł lokalnych: 69 passed, 9 skipped.
Przy dostępnych danych: 78 passed. Oryginalnych źródeł i wcześniejszych
wzorców nie zmieniono.

API, tolerancje i ograniczenia: [PROFILE_TIN.md](../../../../docs/PROFILE_TIN.md).
