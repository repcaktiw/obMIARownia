# JD3a / pomiarB: brak pomiaru na końcu osi

## Zakres kontroli

Dotyczy pikiety **112,0830532 m**, całej prostej przekroju, bez ograniczenia
szerokości przez użytkownika. Źródła i SHA-256 są w
[`jd3a-endpoint.json`](../tests/data/cross_sections/gui/jd3a-endpoint.json).
Współrzędne punktu końcowego: E=5506003,681997 m, N=5771280,290016 m.
Odniesienie nie powoduje tu alertu braku pomiaru: rozstrzygający jest kontakt
przekroju z `real2_pomiarB.xml`.

## Wyniki niezależnej kontroli

Z surowego XML odczytano ostatnią prostą osi i wszystkie 45 punktów TIN.
Zamieniono kolejność LandXML N/E na E/N. Arytmetyka Decimal z precyzją
70 cyfr daje jednostkową styczną u=(End−Start)/|End−Start|. Dla każdego
punktu P obliczono d=(P−End)·u. Wszystkie d są ujemne, także największe:
**−0,000000096449075128… m** (punkt id=6). Zatem cały model jest po jednej
stronie nieskończonej prostej przekroju. Żaden jego trójkąt nie może jej
przeciąć, niezależnie od szerokości widoku.

Minimalna odległość **linii** od TIN wynosi ok. **0,09645 µm**. Minimalna
odległość **punktu końca osi** od TIN jest inną wielkością: ok. **0,14211 µm**.
Tę drugą obliczono niezależnie na krawędziach źródłowych trójkątów:
q=A+clamp(((End−A)·(B−A))/|B−A|²,0,1)(B−A), potem minimum |End−q|.
Najbliższa krawędź ma identyfikatory punktów 10 i 11. Odległość do samego
najbliższego wierzchołka nie zastępuje odległości do TIN.

Test lokalny ponownie liczy znak i minimalny odstęp linii z surowego XML
(tolerancja porównania zapisanej wartości 1e−22 m), sprawdza hashe i brak
przecięcia całego modelu. Wynik GEOS/float64 jest nieco inny:
0,09623 µm dla linii i 0,14202 µm dla punktu. Nie przedstawiamy tych wyników
tego samego środowiska geometrycznego jako niezależnego wzorca.

## Zachowanie surowego przecięcia, bez profilu zastępczego

- `no_intersection`, 0 kandydatów trójkątów, brak fragmentów i kontaktów
  punktowych. Porównanie zwraca brak pomiaru, pola 0 i alert; tabela używa
  tego zera według dotychczasowej reguły średnich pól.
- Odstęp linii ok. 9,64e−8 m przekracza niezmienioną tolerancję strony
  przecięcia 1e−9 m. Tolerancje ciągłości osi i dopasowania pikiety do styku
  nie są tolerancją kontaktu z TIN i nie mogą jej zastąpić.
- Długość deklarowana ostatniej prostej jest większa od długości z jej
  współrzędnych o ok. **0,357574 µm**. Pikietowanie zachowuje tę diagnostykę.
  Dokładny koniec korzysta ze źródłowego End, zgodnie z dotychczasową zasadą.
- Kontrola sąsiedztwa: 1 µm oraz 0,5 µm przed końcem istnieje profil;
  0,2 µm przed końcem i na końcu już nie. Są to obserwacje silnika, a nie
  niezależne wzorce pól/objętości. Żadnej z tych wartości nie wykorzystano
  do przesunięcia pikiety ani przedłużenia pomiaru.

Zapis końca osi ma sześć miejsc po przecinku w metrach, czyli rozdzielczość
serializacji 1 µm. Nie jest to deklaracja dokładności pomiaru. Rozbieżność
rzędu ułamka mikrometra może odpowiadać zaokrągleniom eksportu, ale dane nie
pozwalają tego rozstrzygnąć jako faktu. Wynik opisuje zapisaną geometrię,
nie dowodzi fizycznej luki w pomiarze. Nie wykryto błędu silnika wymagającego
poprawki; nie zmieniono tolerancji, źródeł ani klasyfikacji.

## Proces z profilem zastępczym

Surowa diagnoza pozostaje poprawna. Domyślny proces pobiera teraz profil
przy 112,0730532 m, zachowując w tabeli 112,0830532 m. Nie zmieniono źródeł
ani tolerancji kontaktu. Szerokość, pola, wpływ na odcinek i sumy oraz reguły
opisuje [PROFILE_ZASTEPCZE.md](PROFILE_ZASTEPCZE.md). Dawny przebieg można
odtworzyć przez `run_earthworks(..., sampling_policy=None)`.
