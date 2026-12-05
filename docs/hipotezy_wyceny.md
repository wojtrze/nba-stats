# Rejestr hipotez: gdzie Superbet może źle wyceniać linie

*Założony 1 listopada 2026 r. Zapisy w tym pliku powstają **przed** testem na nocach oceny; zmiana definicji po
obejrzeniu tych nocy unieważnia test danej hipotezy, a nowy test wymaga nowej daty D.*

## Po co ten rejestr

Superbet zatrzymuje marżę (ok. 8,4% na propsach) i 12% stawki jako podatek. Przy typowych kursach strona zakładu
musi wygrywać o **ok. 11 pp częściej**, niż wynika z kursu bez marży (zmierzone na archiwum: mediana 11,2 pp,
zakres 8,8–12,9 pp). Takiej różnicy nie daje dopracowywanie prognozy. Dlatego każda hipoteza tutaj opisuje
**mechanizm błędu Superbetu**: z jakiego powodu i w jakiej sytuacji jego cena może być zła.

| Mechanizm | Na czym polega |
|---|---|
| **A. Opóźnienie informacji** | Wiadomość (np. „nie zagra” w RotoWire) jest, a linia jeszcze się nie zmieniła |
| **B. Niespójność wewnętrzna** | Jedna cena Superbetu przeczy innym jego cenom |
| **C. Słabe przetworzenie znanej informacji** | Linia ustawiona szablonowo, bez roli, minut i kształtu rozkładu |
| **D. Rynki zaniedbane lub przesunięte** | Mało oglądane linie albo przesunięcie pod gusta graczy |

## Zasady wspólne

**Statusy** (plik `data/backtest/mispricing_status.json`, ustawiany ręcznie po lekturze raportu, nigdy przez
skrypt):

| Status | W aplikacji | Znaczenie |
|---|---|---|
| `untested` | 🧪 Obserwacja, niesprawdzona | Pokazujemy fakt, bez kierunku „za / przeciw” |
| `admitted` | ✅ Sprawdzona | Przeszła test na nocach oceny; sygnał może być „za” albo „przeciw” |
| `rejected` | nie pokazujemy przy linii | Test ją odrzucił; wynik zostaje w raporcie |
| `no_signals` | nie pokazujemy przy linii | Werdykt „brak sygnałów”: za mało sygnałów, by na nich grać; wynik zostaje w raporcie |

**Werdykty ustawione 5.12** (decyzja użytkownika po lekturze raportów, logi bez meczów All-Star):
- **H1:** `no_signals`: 0 sygnałów na 31 nocach oceny (`data/backtest/mispricing.md`).
- **H2, H5, H6:** `rejected`: górny koniec 99% zakresu CLV po podatku poniżej 0 na 31 nocach oceny (CLV −18,2%,
  −19,3%, −17,2%; 557, 1877 i 18 sygnałów).
- **H10:** `rejected`: 14 nocy oceny, 364 sygnały, CLV po podatku −18,5% (górny koniec zakresu poniżej 0), ROI
  −27,1% (`data/backtest/absence_shift.md`). Lista sytuacji na stronie Research zostaje jako zapis, z opisem
  werdyktu.
- **H4:** `rejected`: 14 nocy oceny po 19.11, 25 sygnałów, CLV po podatku −19,2% (99%: −24,2…−17,6; 11 z
  zamknięciem), ROI −16,0% (−61,2…+19,4) (`data/backtest/news_lag.md`). Do naszego odczytu Superbet ruszył albo
  zdjął 83% linii kolegów (druga drużyna: 73%). Okno wiadomości na stronie Research zostaje jako zapis, z opisem
  werdyktu.
- **H3:** `rejected`: 13 nocy oceny po 20.11, 691 sygnałów, CLV po podatku −18,5% (99%: −18,9…−18,1), ROI −15,2%
  (−21,5…−8,7) (`data/backtest/team_total.md`); korelacja różnicy z wynikiem graczy wobec linii 0,00.

**Powrót do zamkniętej hipotezy** (`rejected` albo `no_signals`): detektory, zapisy ofert i raporty zostają, więc
można do niej wrócić, ale tylko jako nowa wersja (np. H2b): zmieniona definicja zapisana tu **przed** obejrzeniem
nocy, na których będzie oceniana, nowa data D i co najmniej 10 nocy po niej. Ponowne liczenie tej samej definicji
na kolejnych nocach, aż wynik się poprawi, nie jest testem.

Przyjęcie hipotezy **nie zmienia samo decyzji** *Obstaw* ani 5★. Dopuszczenie do decyzji przechodzi osobną
procedurą, jak `ADMITTED_THRESHOLD` w `backtest/threshold_admission.py`.

**Podział nocy:** każda hipoteza ma datę D. Noce ≤ D służą do rozpoznania i ustalenia progów, a noce > D do
oceny (co najmniej 10 nocy). Danych z nocy oceny nie oglądamy przed oceną.

**Miary:**
- **Główna:** średnia przewaga nad kursem zamknięcia po podatku (w aplikacji: „cena lepsza niż na koniec”), z 95%
  zakresem z losowania całych nocy (`backtest.ablation.night_bootstrap`, `tracking.closing_props`).
- **Pomocnicza:** ROI po podatku na rozliczonych liniach.

**Progi decyzji:**

| Werdykt | Warunek |
|---|---|
| ✅ przyjęta | Dolny koniec zakresu > 0 przy ≥ 60 sygnałach z ≥ 10 nocy. Zakres 99% zamiast 95%, bo hipotez jest dziewięć |
| ❌ odrzucona | Górny koniec zakresu < 0 albo średnia ≤ 0 po ≥ 150 sygnałach |
| ❌ brak sygnałów | Mniej niż 1 sygnał na 5 nocy oceny: mechanizm może istnieć, ale nie da się na nim grać |

Wynik nie mieszczący się w żadnym z tych warunków oznacza: zostaje 🧪 i czekamy na kolejne noce.

**Testy „b” (czy mechanizm działa)** liczą, o ile strona wskazana przez sygnał wygrywała częściej, niż mówi jej
cena bez marży, **ponad ogólne przechylenie** tej samej statystyki i strony na wszystkich liniach w tym samym
okresie. Bez tej kontroli sygnał, który wskazuje prawie zawsze Under, odkryłby tylko to, że Under na danej
statystyce wygrywał częściej, a to jest osobna hipoteza (H9).

**Sygnał się liczy** tylko wtedy, gdy przy następnym pobraniu była nadal ta sama linia, a kurs nie gorszy (można
go było postawić).

**Komunikaty w aplikacji** (od 2026-11-11, pakiet B audytu reasonów, `audit/reasons/RAPORT.md`). Hipoteza
niedopuszczona to model alternatywny, nie argument. Strona zawodników pokazuje ją tylko w zwiniętej sekcji „Hipotezy
badawcze: nie wpływają na decyzję”, bez ikon za/przeciw, pogrupowaną według oferty. Dopuszczona (dotąd żadna) byłaby
pokazana razem z powodami. Każdy komunikat odpowiada w tej kolejności:
1. Której oferty dotyczy (tej ocenianej czy innej, np. składowej kombinacji)?
2. Na ile jest sprawdzona (status)?
3. Jak dotąd wypadały takie sygnały na nocach rozpoznania (albo: brak zapisu)? Wynik, także ujemny, stoi przed
   hipotetyczną korzyścią.
4. Jak wypada obok modelu głównego na tej samej ofercie (szansa i EV obu)? Innej oferty nie porównujemy.
5. O ile model alternatywny jest nad progiem opłacalności po kosztach albo pod nim? Próg obejmuje marżę i koszty
   profilu wybranego na stronie, nie sam podatek.
6. Jak jest liczony, jakie ma założenia i ograniczenia? Wielkości modelu (np. stosunek średnich trafień i prób w H2,
   rozkład Poissona w H6) nie są przypisywane Superbetowi; bez twierdzeń o spóźnionej cenie, gdy nie ma na to dowodu
   czasowego.
7. Jak długo sygnał jest aktualny?

Bez słów „pewniak”, „okazja”, „warto”; zawsze z liczbą i punktem odniesienia.

---

## H1: Sumy łączone a ich składowe (mechanizm B)

**Data D: 2026-11-01.** Ocena na nocach od 2.11, werdykt najwcześniej po 10 nocach. Kod:
`dashboard/mispricing.py` (`combo_signals`).

**Mechanizm:** Superbet wycenia PRA, PR, PA i RA jako osobne linie obok punktów, zbiórek i asyst. Jeśli jedna
z tych cen nie nadąża za resztą (np. linia punktów się przesunęła, a PRA nie), ceny przestają do siebie pasować.

**Definicja** (wszystko z jednego pobrania kursów i z meczów gracza rozegranych przed tym meczem):
1. Wymagane: linia sumy łączonej i linie wszystkich jej składowych, z kursami Over i Under, na liniach x,5;
   co najmniej 8 meczów gracza.
2. Dla każdej składowej szukamy średniej, przy której rozkład liczby (dwumianowy ujemny, a gdy rozrzut mniejszy
   od średniej, Poissona; wariancja gracza skalowana ze średnią) przekracza linię dokładnie tak często, jak mówi
   kurs bez marży.
3. Suma składowych: średnia = suma średnich; wariancja = suma wariancji + kowariancje. Korelacje bierzemy
   z meczów gracza, ściągnięte do korelacji ligowej (liczonej w obrębie zawodników) z wagą 10 meczów.
4. `p_składowe` = szansa sumy powyżej linii z tego rozkładu. `p_Superbet` = szansa z kursu sumy bez marży.
   `g` = różnica w pp dla strony, którą wskazują składowe.

**Test H1a (ekonomiczny, rozstrzyga status):** sygnał, gdy `p_składowe` dla wskazanej strony ≥ próg opłacalności
tej strony po podatku (`metrics.break_even`). Miary i progi jak w zasadach wspólnych.

**Test H1b (czy mechanizm działa, opisowy):** dla `g` ≥ 3 pp sprawdzamy, czy do zamknięcia cena sumy zbliżyła się
do wartości wynikającej ze składowych częściej niż w 50% przypadków. Jeśli nie, różnice są szumem metody, a nie
nieaktualnymi cenami.

**Kontrola metody:** średnie `g` ze znakiem (dodatnie = składowe wskazują Over) na wszystkich liniach powinno
leżeć w [−1, 1] pp. Inaczej metoda ma skrzywienie i poprawiamy ją przed oceną.

**Rozpoznanie na nocach ≤ D** (archiwum 20–31.10, wynik opisany przed oceną):

| Zestaw | Sumy łączone | Mediana `g` | `g` ≥ 3 pp | Największa `g` | Sygnały H1a |
|---|---|---|---|---|---|
| ostatni kurs przed meczem | 3 278 | 0,7 pp | 1–3% | 10,7 pp | 0 |
| pierwszy kurs (ten sam zapis) | 1 805 | 0,7 pp | 1,3% | 5,0 pp | 0 |

- Kontrola metody przeszła: średnie `g` ze znakiem = +0,34 pp.
- Korelacje ligowe w obrębie zawodnika: PTS–REB 0,34, PTS–AST 0,23, REB–AST 0,25.

**Przewidywanie zapisane przed oceną:** Superbet liczy sumy łączone spójnie ze składowymi, prawdopodobnie z tego
samego modelu. Największe różnice (≤ 5 pp w pierwszym kursie) są wielokrotnie mniejsze od ~11 pp potrzebnych po
podatku. Spodziewany werdykt H1a: **❌ brak sygnałów**. H1 zostaje w rejestrze, bo:
- jest tani w działaniu;
- wykryje zmianę, jeśli Superbet zacznie wyceniać sumy inaczej;
- jego komunikat jest wzorcem dla kolejnych hipotez.

W aplikacji (zakładka Werdykt na stronie zawodników) sygnał pojawia się tylko przy `g` ≥ 3 pp, w trybie 🧪.

**Rozliczenie rozpoznania** (wyniki z ESPN, 12 nocy 20–31.10, ten sam detektor co w aplikacji, przedziały 95%
z losowania nocy): przy `g` ≥ 4 pp było 28 linii, strona sygnału wygrała 46%, a cena dawała jej 49% (−2,1 pp,
przedział od −30 do +19 pp). Sygnał pokrywający podatek był 1 i przegrał.

---

## H2: Trafione rzuty a oddane i skuteczność gracza (mechanizm B)

**Data D: 2026-11-01.** Ocena na nocach od 2.11. Kod: `dashboard/mispricing.py` (`shooting_signals`).

**Mechanizm:** Superbet wycenia trafione rzuty (3PM, FGM, FTM) i oddane rzuty (3PA, FGA, FTA) jako osobne linie.
Razem zakładają pewną skuteczność. Gdy jedna linia się przesunie bez drugiej, ta skuteczność przestaje pasować do
gracza.

**Definicja** (jedno pobranie kursów, mecze gracza sprzed meczu):
1. Wymagane: linia trafionych i linia oddanych tego samego rodzaju, obie z kursami Over i Under, na liniach x,5;
   co najmniej 8 meczów gracza.
2. Średnią liczbę oddanych rzutów bierzemy z ceny ich linii, tą samą metodą co w H1. Rozrzut liczymy z ostatnich
   40 meczów.
3. Skuteczność gracza = trafione / oddane ze wszystkich jego meczów w danych, ściągnięta do skuteczności ligowej
   z wagą 200 rzutów. Ligowa: 3P 35,9%, FG 46,8%, FT 78,1%.
4. Średnia trafionych = średnia oddanych × skuteczność gracza. Rozkład liczby (rozrzut gracza jak w H1) daje
   szansę linii trafionych. Porównujemy ją z ceną tej linii bez marży: różnica `g` dla wskazanej strony.
5. Sygnał dotyczy **linii trafionych**. Pokazujemy go też przy linii oddanych, bo opiera się na obu.

**Testy:**
- **H2a (ekonomiczny):** sygnał, gdy szansa strony ≥ próg opłacalności po podatku.
- **H2b (mechanizm):** przy `g` ≥ 4 pp, ponad przechylenie statystyki i strony.

**W aplikacji:** przy `g` ≥ 6 pp. Typowa różnica H2 to ok. 3 pp, więc niższy próg zasypałby panel sygnałami.

**Rozpoznanie na nocach ≤ D** (12 nocy, 3 169 par linii: 3PM 837, FGM 1 167, FTM 1 165):
- Mediana `g` 3,2 pp. Kontrola metody przeszła: średnie `g` ze znakiem −0,06 pp.
- **H2b:** przy `g` ≥ 4 pp (n = 1 235) strona sygnału wygrała 53,8% wobec 51,0% w cenie, czyli +2,9 pp
  [+0,2; +5,0]. Ponad przechylenie statystyki zostaje +2,5 pp [0,0; +4,5].
  - Prawie cały efekt to rzuty wolne: bez FTM tylko +0,4 pp [−2,7; +3,8].
  - Wniosek: mechanizm w rzutach z gry jest niewidoczny, a w rzutach wolnych możliwy.
- **H2a:** 130 sygnałów (FTM 87, 3PM 26, FGM 17) wygrało 54,6%, a ROI po podatku wyniosło **−9,8%**
  [−21,2; +3,0]. Nawet najlepsza część (FTM: 58,6% trafień) nie pokryła podatku (ROI −5,7%).
- **Uwaga:** rzuty wolne idą parami, więc przy małych liniach (FTA 1,5, FTM 0,5) metoda może brać za błąd ceny
  to, że gracz albo w ogóle nie stanie na linii, albo odda dwa rzuty. FTM zostaje w H2, bo tak zapisano definicję
  przed testem, ale werdykt podajemy też osobno dla FTM.

**Przewidywanie zapisane przed oceną:** H2a ❌ odrzucona; H2b dodatnie tylko w FTM.

---

## H6: Rozrzut małych liczb (mechanizm C)

**Data D: 2026-11-01.** Ocena na nocach od 2.11. Kod: `dashboard/mispricing.py` (`spread_signals`).

**Mechanizm:** przy małych liniach (0,5–2,5) liczy się, jak często gracz kończy na 0 albo 1. Cena Superbetu pasuje
do typowego rozrzutu. Gracz, którego wyniki wahają się mocniej przy tej samej średniej, częściej kończy poniżej
linii.

**Definicja:**
1. Statystyki BLK, STL, 3PM, TO, PF; linie ≤ 2,5 z kursami Over i Under; co najmniej 8 meczów gracza.
2. **Bez FTM** (decyzja z rozpoznania, przed oceną). Rzuty wolne idą parami, więc rozrzut około 2× (mediana
   ligowa 1,97) jest cechą tej statystyki, a nie gracza. Sygnały FTM pokrywające podatek wygrały 48,6%
   (ROI −15,9%).
3. Rozrzut gracza = wariancja / średnia z ostatnich 40 meczów, ściągnięta do ligowej mediany tej statystyki
   z wagą 20 meczów. Mediany ligowe: BLK 1,07, STL 1,10, 3PM 1,21, TO 1,11, PF 1,04.
4. Średnią bierzemy z ceny bez marży, tak jakby wynik miał rozkład Poissona. Rozkład z tą średnią i rozrzutem
   gracza daje szansę linii. Przy rozrzucie ≤ 1 nie ma sygnału.
5. Sygnał wskazuje prawie zawsze **Under**.

**Testy:**
- **H6a (ekonomiczny):** jak H2a.
- **H6b (mechanizm):** przy `g` ≥ 4 pp, ponad przechylenie statystyki i strony.

**W aplikacji:** przy `g` ≥ 4 pp.

**Rozpoznanie na nocach ≤ D** (12 nocy, 1 913 linii bez FTM):
- **H6b:** przy `g` ≥ 4 pp (n = 124) Under wygrał 50,0% wobec 44,5% w cenie, czyli +5,5 pp [+1,0; +10,5]. Ponad
  przechylenie statystyki zostaje +5,3 pp [+1,1; +9,8].
- **H6a:** 6 sygnałów na 4 nocach, 3 wygrane, ROI +11% [−47; +117]. To za mało, żeby cokolwiek wiedzieć.
- To najciekawszy wynik rozpoznania. Ale: 124 linie, 12 nocy i kilka sprawdzonych wariantów (progi 3/4/6 pp,
  z FTM i bez), więc przedział może być zbyt optymistyczny. Nawet +5 pp to połowa tego, czego wymaga podatek.

**Przewidywanie zapisane przed oceną:** H6b dodatnie, ale słabsze niż w rozpoznaniu. H6a: za mało sygnałów na
werdykt przez wiele tygodni (ok. 1 sygnał na 2 noce).

---

## H5: Zmiana roli (mechanizm C)

**Data D: 2026-11-01** (zapisane 2.11, przed wynikami nocy 2.11). Ocena na nocach od 2.11. Kod:
`dashboard/mispricing.py` (`role_signals`).

**Mechanizm:** gdy gracz dostaje nową rolę (wchodzi do pierwszej piątki albo z niej wypada), jego linie mogą być
ustawione pod minuty, które grał dotąd.

**Definicja** (kurs z jednego pobrania, rola z ostatniej wersji RotoWire zapisanej przed tym pobraniem, mecze gracza
sprzed tego meczu):
1. **Awans:** RotoWire podaje go w pierwszej piątce, a w ostatnich 5 meczach zaczynał najwyżej raz.
   **Degradacja:** jego drużyna jest na liście RotoWire, on nie (ławka), a w ostatnich 5 meczach zaczynał 4 lub 5 razy.
   Gracz z niepewnym występem nie daje sygnału. Co najmniej 8 meczów.
2. Minuty w nowej roli: jego średnia z meczów w tej roli spośród ostatnich 40, ściągnięta do „minuty z ostatnich 5
   meczów ± ligowa różnica między piątką a ławką” z wagą 3 meczów. Ligowa różnica to mediana po graczach, którzy
   mieli co najmniej 3 mecze w każdej roli.
3. Średnią z ceny każdej linii (`market_mean`, z rozrzutem gracza ściągniętym do ligowego) mnożymy przez stosunek
   minut nowej roli do minut z ostatnich 5 meczów. Z tej średniej liczymy szansę linii (`count_over`).

Zmiana wobec planu: bez warunku „skok minut ≥ 25% w 3 meczach”. Ostatnie minuty to nie nowa wiadomość, model i ceny
je już widzą. Dodana degradacja, symetryczna do awansu.

**Testy:**
- **H5a (ekonomiczny):** jak H2a.
- **H5b (mechanizm):** czy strona, na którą wskazuje zmiana roli (awans: Over, degradacja: Under), wygrywała częściej,
  niż mówi jej cena, ponad przechylenie tej samej statystyki i strony na całym rynku. Raport podaje też test „b” dla
  `g` ≥ 4 pp, jak przy innych hipotezach.

**Rozpoznanie na nocach ≤ D** (13 nocy 20.10–1.11, ostatni kurs przed meczem, rozliczone wynikami ESPN):
- RotoWire trafnie podaje awanse: 89% graczy z awansem naprawdę zaczęło mecz i grało średnio o 6,2 min dłużej niż
  w ostatnich 5 meczach (75 przypadków, także bez linii).
- Z liniami: 54 awanse i 60 degradacji (gracz × noc), 1265 linii.
- **Strona zmiany roli przegrywała z ceną:** awans (Over) wygrał 45,1% przy cenie 49,6%, ponad przechylenie rynku
  −2,8 pp [−10,4; +3,7]; degradacja (Under) 48,1% przy 50,7%, −4,0 pp [−6,9; +6,3] (przedziały 95%).
- Przy `g` ≥ 4 pp (1215 z 1265 linii, bo przeliczenie minut daje duże różnice prawie zawsze): −3,8 pp [−11,8; +1,0]
  (99%).
- **H5a:** 462 sygnały do postawienia, wygrało 50%, ROI po podatku **−18,5%** [−40,7; +4,8] (99%).

Wniosek: linie Superbetu już uwzględniają rolę podaną przez RotoWire. Przeliczenie minut liczy ją drugi raz.
Pytanie, czy Superbet reaguje na zmianę roli z opóźnieniem, to pytanie o czas reakcji, czyli H4.

**Przewidywanie zapisane przed oceną:** H5a ❌ odrzucona; H5b ≤ 0.

**W aplikacji:** nie pokazujemy. Detektor dawałby duże różnice prawie przy każdej linii gracza ze zmianą roli,
i to w kierunku, który w rozpoznaniu przegrywał. Działa tylko w ocenie (`backtest/mispricing_eval.py`).
`offer_signals` przyjmuje rolę (`role`), ale strona zawodników jej nie przekazuje. Teksty komunikatu są gotowe
(`mispricing.h5.*`), na wypadek gdyby ocena wyszła inaczej niż rozpoznanie.

---

## H10: Ważny zawodnik Out, a linie kolegów (mechanizm C)

**Data D: 2026-11-19** (reguła zapisana 19.11, zanim zobaczyliśmy noce oceny). Ocena na nocach od 20.11, co
najmniej 10. Kod: `dashboard/absence_window.py` (ten sam w aplikacji i w ocenie), ocena:
`python -m backtest.absence_shift` → `data/backtest/absence_shift.md` i `.json`.

**Skąd:** przepis eksperta od zakładów, który przekazał użytkownik (15.11, zakład Walker REB Over 6,5 @ 1,97 bez
Embiida). (1) „Out” w RotoWire, nawet kilka godzin przed meczem, traktujemy jako pewne; (2) macierz with/without
pokazuje kolegów z największą |zmianą| bez tego zawodnika; (3) w pierwszym meczu bez niego Superbet może być
niedostrojony.

**Mechanizm:** Superbet ustawia linie kolegów pod skład, w którym ten zawodnik gra, i nie przelicza ich (albo
przelicza za mało), gdy wypada, zwłaszcza w pierwszym meczu bez niego.

**Definicja** (wersje RotoWire tej nocy, mecze sprzed tej nocy):
1. **Nieobecny:** gracz z ≥ 20 min (średnio w swoich 10 ostatnich meczach) z `play_pct` 0 w najnowszej wersji
   RotoWire. Gdy wcześniej był Out, a najnowsza wersja mówi „Ques”, zostaje, z dopiskiem (Embiid 15.11: od 21:00 UTC
   „Ques, 100%”, a nie zagrał). *Od kiedy:* nasz pierwszy odczyt z Out. *Mecz bez niego nr:* 1 + mecze drużyny,
   które opuścił tuż przed dziś. Liczą się tylko świeże nieobecności, nr 1–3: dłuższą Superbet wycenia od tygodni
   (zmiana wobec planu, 19.11, przed oceną: bez tego 15.11 dawał 116 linii, w tym nieobecnych od 184 meczów).
2. **Koledzy:** ich linie PTS / REB / AST / PRA / 3PM; zmiana = suma po świeżych nieobecnych (średnia bez − z nim,
   w okresie wspólnej gry, × n / (n + 5), `metrics.absence_breakdown`). Linia trafia na listę, gdy |zmiana| ≥ 10%
   zwykłej średniej i choć jeden nieobecny ma ≥ 3 mecze bez niego.
3. **Strona:** zgodna ze znakiem zmiany (Over, gdy rośnie, Under, gdy maleje). Bez progu opłacalności: tak działa
   przepis.
4. **Sygnał (test a):** każda taka linia przy jej pierwszym odczycie harmonogramu po tym, jak Out był znany (także
   linia wystawiona później, jak Walkera o 17:20 UTC), liczona i oceniana jak H1/H2/H4/H5/H6
   (`mispricing_eval.signals` i `economic`). Raport podaje też „pierwszy mecz bez niego” osobno oraz wygrane − cena.

**Rozpoznanie** (19.11, opis, nic nie ustawia):
- **Unibet 2022/23** (`2022_lines.csv`, wariant *absences*: nieobecności znane z góry, czyli górna granica): pierwszy
  mecz bez gracza z ≥ 20 min, linie ze zmianą ≥ 10%: 3670 linii, 129 nocy, wygrane − cena **+0,1 pp** (95%: −2,1…+2,1),
  ROI po podatku −17%. Mecze 2–3: −0,6 pp, 4+: −4,6 pp. Ze zmianą ≥ 20% to samo (+0,1 pp w pierwszym meczu).
- **Superbet** (15 nocy z harmonogramu ≤ D): 527 sygnałów do wzięcia, wygrało 51,8% (+1,7 pp ponad cenę), ROI po
  podatku −14,8% (99%: −25,8…−7,1), CLV po podatku −18,5% (235 z zamknięciem). Pierwszy mecz bez niego: 344 sygnały,
  +4,5 pp ponad cenę, ROI −10,4% (−24,0…+3,5), CLV −18,2%. 289 linii nie dało się wziąć (przy następnym odczycie
  linia albo kurs już się zmieniły): Superbet dociąga linie w ciągu godziny.
- **Przypadek Walkera (15.11):** Embiid Out od 08:46 UTC; Superbet wystawił linie Walkera dopiero o 17:20, po tym, jak
  RotoWire wpisał go do pierwszej piątki (17:00). REB 6,5 przy zwykłej średniej 3,2 i +0,8 z macierzy (39 meczów bez
  Embiida): linia była wyżej, niż mówi macierz, czyli Superbet uwzględnił brak. Wynik 7 zbiórek, zakład wszedł o włos.

**Przewidywanie zapisane przed oceną:** ❌ odrzucona (2022/23 daje +0,1 pp, a do zysku po podatku trzeba ok. 8–11 pp;
w rozpoznaniu Superbetu CLV −18%, tak samo jak H4).

**W aplikacji:** Overview → „Duże szanse vs Superbet” pokazuje każdą sytuację z reguły (decyzja użytkownika 19.11), z
oznaczeniem 🧪, z bilansem z `absence_shift.json` i z liczbami do oceny: linia Superbetu z ostatniego meczu z nim
i przesunięcie, „nowa po wiadomości”, nasza szansa (z korektą na nieobecność) wobec ceny bez marży i próg po
podatku. Nie wpływa na decyzje ani gwiazdki.

---

## H3: Suma punktów drużyny a linie PTS jej graczy (mechanizm B)

**Data D: 2026-11-20** (reguła zapisana 21.11, przed pierwszym meczem nocy 21.11). Ocena na nocach od 21.11, co
najmniej 10. Kod: `dashboard/team_total.py`, ocena: `python -m backtest.team_total` → `data/backtest/team_total.md`.

**Skąd:** rozmowa 20.11 o podejściach lepszych niż przepis eksperta (H10). Rynki meczowe (spread, total, sumy
drużyn) są najpłynniejsze, a linie graczy Superbet może ustawiać osobno.

**Mechanizm:** linie PTS graczy jednej drużyny nie składają się w sumę drużyny, którą wycenia sam Superbet; jeśli suma
drużyny jest dokładniejsza, linie graczy są za nisko (albo za wysoko) i Over (Under) wygrywa częściej, niż mówi cena.

**Definicja** (przy każdym odczycie meczu, tylko dane sprzed tego odczytu):
1. **T:** punkty drużyny z drabinki HOME_TOTAL / AWAY_TOTAL (linia, przy której szansa Over bez marży = 50%,
   interpolowana; bez niej z TOTAL i SPREAD).
2. **S:** suma median linii PTS graczy drużyny (linia + kwantyl normalny szansy bez marży × (3,5 + 0,2 × linia)).
3. **Pozostali:** punkty pozostałych graczy drużyny (ostatnia drużyna w logach) z jej 10 ostatnich meczów / 10
   (opuszczony mecz = 0), bez graczy z linią PTS i bez Out w najnowszej wersji RotoWire (szansa gry ≤ 25%).
4. **Różnica** = T − S − pozostali − OFFSET (OFFSET = 0: średnia różnica w rozpoznaniu −0,8 pkt).
5. **Sygnał (test a):** każda linia PTS drużyny z |różnicą| ≥ 6 pkt, strona zgodna ze znakiem (Over, gdy > 0), bez
   progu opłacalności; liczona i oceniana jak H1/H2/H4/H5/H6/H10 (`mispricing_eval.signals` i `economic`).

**Rozpoznanie** (30 nocy do 20.11, opis):
- **Pierwsza próba (20.11, skrypt roboczy)** dała obiecujący obraz: korelacja różnicy z wynikiem graczy wobec ich linii
  0,26, strona różnicy +3,5 pp ponad cenę (95%: 1,9…5,2). Ale „pozostałych” liczyła z graczy, **którzy tej nocy
  zagrali** – to wiedza z przyszłości. Sprawdzenie 21.11: z faktycznymi punktami pozostałych korelacja 0,47, z
  udziałem (kto zagrał) 0,22, z danymi sprzed meczu **0,04** (inna wersja przed meczem – rotacja z 3 ostatnich
  meczów – −0,03). Cały ślad brał się z tego, kto zagra i ile rzucą rezerwowi, czego przed meczem nie wiadomo.
- **Reguła z D:** 1379 sygnałów, wygrało 51,6% (+1,3 pp ponad cenę), ROI po podatku **−16,2%** (99%: −20,1…−11,2),
  CLV po podatku **−18,6%** (365 z zamknięciem). Według progów rejestru byłoby to „odrzucona”.
- **Wg |różnicy| przy ostatnim odczycie:** od −2,4 do +1,3 pp, żaden przedział nie jest w całości nad zerem; większa
  różnica nie daje więcej.
- **Na poziomie drużyny:** korelacja różnicy z (punkty graczy − ich linie) 0,04, z (punkty drużyny − T) 0,03.
- **Jako składnik modelu** (część c, dopasowanie na 70% nocy, ocena na 30%): przesunięcie linii o jej udział w
  różnicy pogarsza log loss (+0,0023 wobec rynku, 95%: +0,0002…+0,0050; współczynnik −0,13, czyli przeciwny znak).
  Nie wchodzi do modelu ani do ablacji.
- **Mecze do jednej bramki (pomysł obok, 20.11, skrypt roboczy):** Under u graczy z ≥ 30 min przy |spreadzie| > 12
  +3 pp ponad przechył rynku, zakres obejmuje 0; reszta pasm ≈ 0. Superbet wycenia ryzyko wyraźnej przewagi.

**Przewidywanie zapisane przed oceną:** ❌ odrzucona (bez informacji z przyszłości mechanizmu nie widać; trzeba
8–11 pp).

**Werdykt 5.12:** `rejected` (wyżej, „Werdykty ustawione 5.12”).

**W aplikacji:** nic (tylko ocena).

---

## H3–H9: definicje do uzupełnienia przed ich testem

Każda dostanie tu własną datę D, progi i wynik rozpoznania, zanim jej detektor trafi do aplikacji.

| Id | Mechanizm | Krótko | Główna miara | Zależność od danych |
|---|---|---|---|---|
| **H3** | B | Opisana wyżej (D = 2026-11-20); pomysł z drabinkami meczowymi między sobą (suma, handicap, sumy drużyn) nie był sprawdzany | – | – |
| **H4** | A | Opóźnienie po wiadomości z RotoWire (gracz z ≥ 20 min: nie zagra, zmiana piątki, powrót). Etap 1 opisuje wielkość ruchu i opóźnienie; etap 2 to detektor, tylko gdy typowy ruch ≥ próg po podatku | zamknięcie po podatku i czy kurs był do wzięcia | archiwum: mediana 3 zapisy na mecz, najbliższy ok. 2,9 h przed startem, więc opóźnienia nie zmierzymy; potrzebne kursy z harmonogramu (od 1.11). Pełne noce z harmonogramu na 10.11: tylko 2.11, 4.11 i 9.11 (przerwy: zawieszona konsola 5–7.11, uśpiony komputer 8–10.11), więc etap 1 czeka na ok. 10 pełnych nocy. Wcześniej **przegląd przypadków** (niżej) |
| **H7** | D | *Definicja ostateczna: „Wzorce w czasie”, P3a.* Dryf wczesnych linii (statystyki poboczne, rezerwowi, kurs > 6 h przed meczem): czy linia idzie do zamknięcia w stronę naszej oceny w > 50% przypadków | odsetek ruchu w stronę oceny i zamknięcie po podatku | archiwum i harmonogram |
| **H8** | D | Ruchy bez wiadomości (zmiana linii bez zmiany w RotoWire w ciągu 60 min przed nią). *Od 30.11 strona: **przeciw ruchowi** (definicja w sekcji „Wzorce w czasie”, P3b); wcześniej: „gramy stronę, która zyskała”* oraz Overy PTS u graczy z największym udziałem w akcjach | tylko ROI po podatku (zamknięcie może być skrzywione) | ok. 33 nocy lub więcej |
| **H9** | D | Under na trafionych rzutach (3PM, FGM, FTM): Superbet może przesuwać te linie pod graczy grających Over. Zauważone w rozpoznaniu H2: Under wygrywał częściej, niż mówi cena (3PM +3,0 pp, FGM +2,5 pp, FTM +4,1 pp, 12 nocy). Na razie bez detektora w aplikacji, bo dotyczyłby każdej takiej linii | wynik po podatku na wszystkich takich liniach; ponieważ +3–4 pp to za mało na podatek, ważne głównie przy promocji bez podatku | archiwum i kolejne noce |

**H4, przegląd przypadków (10.11, tylko opis, bez werdyktu).** `python -m backtest.news_lag_cases` →
`data/backtest/news_lag_cases.md`. Zdarzenie: gracz z ≥ 20 min średnio w ostatnich 10 meczach przechodzi między
dwiema wersjami RotoWire (najwyżej 2 h od siebie) z „gra” na „nie zagra”. Termin harmonogramu czyta RotoWire, a
potem Superbet z tym samym znacznikiem, więc odczyt Superbetu z tego terminu to nasz pierwszy po wiadomości. Dla
każdego zdarzenia: czy linie samego gracza były jeszcze w ofercie, linie PTS/REB/AST/PRA kolegów przed, przy
pierwszym odczycie i na zamknięciu, a jako tło linie drugiej drużyny między tymi samymi odczytami. Na 3 nocach
(31 zdarzeń): linie gracza zniknęły przed naszym odczytem RotoWire w 11, do naszego pierwszego odczytu w 17, były
jeszcze w ofercie w 3; linie kolegów ruszyły się do naszego odczytu w 83% (tło: 68% linii drugiej drużyny); linie,
które stały i ruszyły się później przy tej samej linii (21), przesunęły się o medianę 1,2 pp (maks. 6,5) wobec
ok. 11 pp potrzebnych po podatku. Na razie Superbet reaguje w tej samej godzinie, co nasz odczyt RotoWire; czy
reaguje szybciej niż wiadomość z RotoWire, rozstrzygnie dopiero etap 1 przy gęstszym odczycie RotoWire.

**H4, etap 1 (19.11, D = 2026-11-19).** `python -m backtest.news_lag` → `data/backtest/news_lag.md` (i
`news_lag.json` dla okna newsów w Overview). Zdarzenia i reakcje liczy ten sam kod co aplikacja
(`dashboard/news.py`). Ustalone przed jakąkolwiek nocą oceny:
- **Zdarzenia:** gracz z ≥ 20 min przechodzi z „gra” na „nie zagra” (*out*) albo z „nie zagra” na „gra” (*return*)
  między dwiema wersjami RotoWire najwyżej 2 h od siebie; tylko mecze czytane przez harmonogram przed wiadomością
  i w jej terminie (najwyżej 10 min po niej).
- **Strona:** po *out* Over linii PTS/REB/AST/PRA kolegów z drużyny, po *return* Under. Kierunek z mechanizmu, nie
  z modelu (stopień „+ absences” w ablacji nic nie dodaje) ani z ruchu do zamknięcia (to wiedza z przyszłości).
- **Sygnał:** linia kolegi, która przy naszym pierwszym odczycie po wiadomości stała jak przed nią (ta sama linia,
  szansa bez marży zmieniona < 0,5 pp), po kursie z tego odczytu; liczona i oceniana jak sygnały H1/H2/H5/H6
  (`mispricing_eval.signals` i `economic`: musi dać się postawić, CLV i ROI po podatku, zakres 99%, progi rejestru).
- **Noce:** ≤ D to rozpoznanie (opis), > D ocena (co najmniej 10 nocy, ok. początek grudnia).

Rozpoznanie (15 nocy z harmonogramu, 60 zdarzeń: 55 *out*, 5 *return*; 953 linie kolegów): do naszego odczytu
Superbet ruszył albo zdjął 86% linii kolegów (tło: 70% linii drugiej drużyny w tych samych odczytach). Ruszyło się
później 123 (mediana 60 min po naszym odczycie, mediana ruchu 1,0 pp wobec ok. 11 pp potrzebnych po podatku), a 12 nie
ruszyło się wcale. Sygnałów do wzięcia: 65, z czego 61 rozliczonych: wygrało 44,3%, ROI po podatku −26,8% (99%: od
−73,6 do −1,3), CLV po podatku −18,8% (od −19,6 do −18,0, 29 z ważnym zamknięciem). Na nocach rozpoznania sygnał
traci, a Superbet reaguje zwykle w tym samym terminie, w którym my widzimy wiadomość. To tylko opis; werdykt
dadzą noce po D. Werdykt 5.12: `rejected` (wyżej, „Werdykty ustawione 5.12”).

*Poprawka 19.11 (przed nocami oceny):* rynek PRA Superbet nazywa `ARP`, a `news.STATS` szukał `PRA`, więc linie PRA
kolegów w ogóle nie wchodziły do H4, choć definicja je obejmuje. Po poprawce liczby wyżej (wcześniej: 746 linii,
52 sygnały, ROI −34,0%, CLV −18,8%). Definicja się nie zmienia, wnioski też nie.

**Kolejność:** H4 etap 1 i H7 (H5 opisana wyżej), potem H3, H8 i H9 (koniec listopada, razem z weryfikacją modelu zliczeń).

**Ocena:** `python -m backtest.mispricing_eval` zapisuje raport w `data/backtest/mispricing.md`. Używa tych samych
detektorów co aplikacja i rozlicza wynikami z ESPN. Przedziały mają 99% i pochodzą z losowania całych nocy. Ustalone
przed oceną, 1.11:
- **Oferta w chwili każdego pobrania.** Mecz pobierany przez harmonogram odtwarzamy z `superbet_prop_quotes` (zapisane
  są tylko zmiany, więc linia w danej chwili to jej ostatnia zmiana). Starsze mecze bierzemy z zapisów dashboardu
  (`superbet_props`).
- **Testy „a” liczą sygnał raz:** na mecz, gracza, zakład i stronę, przy pierwszym pobraniu, w którym dało się go
  postawić (następne pobranie miało tę samą linię i kurs nie gorszy). Sygnał z ostatniego pobrania przed meczem nie
  da się tak sprawdzić i nie jest liczony; raport podaje, ile ich było. Miary: przewaga nad zamknięciem po podatku
  (`tracking.add_clv`, tylko ważne zamknięcia) i ROI po podatku. Główną miarą jest zamknięcie, gdy ma je większość
  sygnałów.
- **Testy „b” i kontrolę metody H1** liczymy na ostatnim kursie każdej linii przed meczem, jak w rozpoznaniu.
  Raport odtwarza liczby rozpoznania (12 nocy): H2b +2,8 pp, H6b +5,5 pp, średnie `g` H1 +0,3 pp.
- **Przechylenie (2.11, przed oceną):** liczone na wszystkich liniach rynku tej samej statystyki i strony, a nie
  tylko na liniach hipotezy. Tak mówią zasady wspólne, a H5 tego wymaga: jej linie to prawie same zmiany roli,
  więc przechylenie z nich samych zjadłoby efekt. Z 13 nocami rozpoznania (z 1.11) i tym przechyleniem: H2b
  +2,5 pp, ponad przechylenie +2,2 pp [−1,3; +5,1]; H6b +4,4 pp, ponad przechylenie +3,4 pp [−2,5; +9,0]
  (przedziały 99%). H6 słabnie głównie przez BLK: na całym rynku Under wygrywał tam o 5,6 pp częściej, niż mówi
  cena.
- **Werdykt podaje raport, status ustawiamy ręcznie** w `data/backtest/mispricing_status.json`.

Na nocach rozpoznania test „a” liczony tą zasadą daje mniej sygnałów niż liczby w sekcjach wyżej (liczone na ostatnim
kursie): H2a 94 sygnały do postawienia, ROI −18,3%; H6a 2; H1a 0. Starsze mecze często mają tylko jeden zapis, więc
wiele sygnałów zostaje niesprawdzonych (H2: 56).

---

## Wzorce w czasie (P1–P4)

*Zapisane 30.11.2026, **D = 2026-11-30**, przed jakąkolwiek nocą oceny. Plan:
`~/.claude/plans/decissions-1-yes-happy-storm-of-ba51f22b-df4c-4c3f-94af-ae6d2aa57804.md`.*

**Po co.** Czy wzorce rozłożone w czasie (jak Superbet zmienia linie z dnia na dzień i w ciągu dnia, jak gracz wypada
wobec własnych linii, rola i przewidywany przebieg meczu) mówią o wyniku minus linia coś, czego nie mówi cena.
Liczy się tylko to: przewidywanie samej statystyki (MAE) nie wystarcza, bo projekcja już teraz nie mówi nic o
wyniku minus linia (korelacja ≈ 0).

**Wspólne zasady (decyzje użytkownika z 30.11):**
- **Rozstrzyga Superbet.** Noce ≤ D to rozpoznanie (tylko opis), noce > D to ocena; werdykt dopiero po co najmniej
  10 nocach oceny (ok. połowa grudnia). Unibet 2022/23 pokazujemy tylko informacyjnie. Ta sama zasada obowiązuje od
  D wszystkie cechy kontekstu w `backtest/reason_lift.py` (także sześć już testowanych).
- **Zakresy 99%** z losowania całych nocy, bo naraz oceniamy ok. ośmiu rzeczy.
- **Tylko dane dostępne w chwili linii** (nigdy to, kto dziś faktycznie zagrał: lekcja z H3).
- Definicji, progów i stron **nie zmieniamy po D**; zmiana oznacza nowy test z nową datą D.
- Statusy ustawiamy ręcznie po lekturze raportu, razem z użytkownikiem.
- Do czasu werdyktu wzorzec jest w aplikacji kontekstem bez kierunku („W trakcie testu…” albo „Nieprzetestowane”)
  albo hipotezą badawczą w zwiniętej sekcji.

**Cechy kontekstu** (test: `backtest/reason_lift.py`, log loss z cechą minus bez niej na liniach po D; werdykt
`lift`, gdy cały zakres 99% leży poniżej 0; kierunek = znak β dopasowanego na nocach ≤ D):

| Id | Cecha | Definicja (w chwili linii) |
|---|---|---|
| **P2** | `line_record`: bilans gracza wobec jego linii | Średnia z (wynik − ostatnia linia przed meczem) / sd z jego 5 ostatnich rozliczonych linii Superbetu w tej statystyce, tylko z wcześniejszych nocy; co najmniej 3 linie. sd = odchylenie statystyki gracza w obecnym klubie (co najmniej 1). Znak dla Over. Seria (≥ 4 w jedną stronę, strona Research) to jej przypadek skrajny; raport pokazuje ją osobno, tylko opisowo |
| **P4a** | `role`: rola dziś wobec ostatnich meczów | Rola z RotoWire z ostatniej wersji przed pobraniem linii (starter = 1, rezerwowy = 0) minus udział meczów w pierwszej piątce w jego 10 ostatnich meczach w obecnym klubie |
| **P4b** | `blowout`: ryzyko jednostronnego meczu | \|handicap\| z ostatniego pobrania kursów meczu przed pobraniem linii × udział minut gracza (minuty / 48 z 10 ostatnich meczów); znak ujemny dla Over u startera (krótsza gra przy wysokiej przewadze), dodatni u rezerwowego |

**Hipotezy wyceny** (test: `backtest/mispricing_eval.py`, zasady wspólne tego rejestru: sygnał liczony raz przy
pierwszym odczycie, w którym dało się go postawić; CLV i ROI po podatku; progi z tabeli „Progi decyzji”):

| Id | Mechanizm | Definicja | Strona |
|---|---|---|---|
| **H11 = P1** | C | **Pogoń linii za ostatnim meczem.** Poprzedni mecz gracza skończył się co najmniej 1,5 sd od poprzedniej linii Superbetu (sd jak w P2). Dzisiejsza linia przesunęła się w tę samą stronę o więcej, niż uzasadnia zmiana naszej projekcji: Δlinii − Δproj_avg ≥ 0,5 sd (obie zmiany między pierwszym odczytem poprzedniej i dzisiejszej linii) | przeciw pogoni (po meczu ponad linią Under, po słabym meczu Over) |
| **H7 = P3a** | D | **Dryf wczesnych linii.** Linia po raz pierwszy w ofercie > 6 h przed meczem, na statystyce pobocznej (nie PTS, REB, AST, PRA) albo u rezerwowego (wg RotoWire w tej chwili). Sygnał, gdy nasza skalibrowana przewaga przy tym odczycie jest ≥ 0 | nasza strona; dodatkowo opis: odsetek linii, które do zamknięcia przesunęły się w naszą stronę |
| **H8 = P3b** | D | **Ruch bez wiadomości.** Między dwoma kolejnymi odczytami harmonogramu zmienia się linia albo jej szansa bez marży o ≥ 3 pp, a w ciągu 60 min przed tym ruchem RotoWire nie zmienił statusu żadnego gracza obu drużyn | **przeciw ruchowi**, po kursie z odczytu po ruchu. Podstawa wyboru (sprzed D): linie, które do meczu przesunęły się przeciw naszej stronie, wygrywały +9,2 pp ponad cenę wobec +1,5 pp pozostałych (F5, 29 nocy, 19.11) |

**Doprecyzowanie definicji (30.11, w kodzie `dashboard/time_patterns.py`, test `python -m backtest.time_patterns`;
zapisane przed obejrzeniem jakiegokolwiek wyniku detektorów, potem bez zmian):**
- **Wspólne:** każda strona wzorca to sygnał, bez progu opłacalności (jak H4); liczony i oceniany jak sygnały
  `mispricing_eval` (`signals`, `economic`, `verdict`). Liczby modelu (projekcja, przewaga) tylko z zapisów
  `superbet_props` nagranych na żywo (`prediction_origin = recorded_live`), bo przeliczone mogły widzieć późniejsze
  dane. D jak w `backtest/reason_lift.py`. Opis „b”: wygrane strony minus jej cena bez marży przy odczycie sygnału.
- **H11:** „poprzednia linia” do pomiaru wyniku to ostatnia linia przed poprzednim meczem (jak w P2); Δlinii i
  Δproj_avg liczone między pierwszymi zapisami na żywo obu linii. Poprzednia linia liczy się tylko, gdy to był
  jego bezpośrednio poprzedni mecz i oba zapisy mają tę samą `model_version` (zmiana modelu to nie zmiana gracza).
  sd ze statystyki (kombinacje sumowane) w obecnym klubie przed dzisiejszą nocą, co najmniej 1. Sygnał przy
  pierwszym zapisie dzisiejszej linii, po jego kursie.
- **H7:** „po raz pierwszy w ofercie” = pierwszy nasz odczyt z tą linią. Przewaga = `edge_pp` z zapisu na żywo przy
  tym samym odczycie i tej samej linii, strona = `pick`; odczyt bez takiego zapisu nie daje sygnału. Rezerwowy wg
  ostatniej wersji RotoWire zapisanej do odczytu (`mispricing_eval.rotowire_role`); bez wersji kwalifikują się
  tylko statystyki poboczne. „Ruch w naszą stronę” jak w H1b: inna linia przesunięta w stronę naszej strony albo
  przy tej samej linii wzrost jej szansy bez marży.
- **H8:** tylko odczyty harmonogramu (`source = schedule`), pary kolejnych odczytów meczu, linia obecna w obu.
  Ruch: inna linia (dowolnie) albo ta sama linia i szansa Overa bez marży zmieniona o ≥ 3 pp. „Bez wiadomości”:
  od 60 min przed wcześniejszym odczytem do późniejszego żadna wersja RotoWire nie zmieniła u żadnego gracza obu
  drużyn obecności na liście, roli ani `play_pct`. Nie da się tego stwierdzić (brak wersji zapisanej przed
  początkiem okna, ostatnia wersja starsza niż 2 h w chwili odczytu, drużyna nie na liście) → ruch pominięty.
  Sygnał przy późniejszym odczycie (pierwszym, który pokazuje ruch), po jego kursie.

**Prezentacja** (po wdrożeniu detektorów): karta wzorca z mini osią czasu (10 ostatnich meczów wobec linii z
każdej nocy, z zaznaczonym meczem albo ruchem, który uruchomił wzorzec), odpowiedziami z „Komunikatów w aplikacji”
i bilansem wzorca (linie, noce, wygrane − cena z zakresem).
*Wdrożone 30.11 (`dashboard_v2/core/pattern_card.py`, zakładka werdyktu na stronie Props, zwinięta sekcja „Wzorce
w czasie” pod powodami):* karty H11, H7, H8 i P2; aplikacja wykrywa wzorce tym samym kodem co test
(`time_patterns.detect`). Kierunek (✅/❌) tylko po przyjęciu wzorca w teście; sygnał, którego linii albo kursu już nie
ma w ofercie, jest opisany jako nieaktualny. Rola i blowout zostają zwykłymi powodami kontekstu (bez karty). Karty
nie trafiają do `reason_log`.

**Rozpoznanie i werdykty:** dopisywane tutaj po każdym uruchomieniu; werdykt po co najmniej 10 nocach po D.

**Rozpoznanie H11, H7, H8 (30.11, noce ≤ D, tylko opis).** `python -m backtest.time_patterns` →
`data/backtest/time_patterns.md` i `.json`. 39 nocy (H8: 24 noce z gęstym odczytem).
- **H11:** 213 sygnałów do wzięcia (198 rozliczonych), wygrało 54,0%, ROI po podatku −20,5% (99%: −33,2 do −8,8),
  CLV po podatku −20,1%. Strona przeciw pogoni wygrywała o +0,9 pp częściej niż cena (−6,2 do +7,6; 312 linii).
- **H7:** tylko 8 sygnałów: linia widziana > 6 h przed meczem rzadko ma zapis modelu na żywo przy tym samym
  odczycie. Przy takim pokryciu ocena skończy się najpewniej werdyktem „brak sygnałów”.
- **H8:** 5188 sygnałów do wzięcia (5003 rozliczone), wygrało 53,9%, ROI po podatku −17,0% (−20,0 do −13,6), CLV
  po podatku −20,0%. Strona przeciw ruchowi wygrywała o +0,7 pp częściej niż cena (−0,2 do +1,8; 8695 linii):
  wskazówka z F5 (+9,2 pp, liczona z ruchu do zamknięcia, czyli z wiedzy z przyszłości) nie powtarza się przy
  odczycie, w którym da się postawić.
Żaden wzorzec nie zbliża się do ok. 8–11 pp potrzebnych po podatku. Statusy zostają `untested` do decyzji
użytkownika; werdykt dadzą noce po D.

**Zmiana definicji 5.12: bez meczów All-Star; nowy test H11 (D = 2026-12-05).** Testy czytały surowe logi meczów,
razem z meczami All-Star (drużyny spoza NBA). `time_patterns.stint_sd` brał taki mecz za zmianę klubu, więc po
każdym All-Star liczył sd gracza od nowa; aplikacja (`player_logs`, tylko drużyny NBA) tych meczów nie miała.
Od 5.12 wszystkie analizy czytają logi przez `storage.load_nba_gamelogs` albo `prepare_logs` (bez All-Star; test
`tests/test_all_star.py`). Decyzja użytkownika z powodu jakości danych, nie wyników; porównanie obu wersji na
tych samych danych:
- **H11:** na nocach oceny zmienił się 1 z 20 sygnałów (rozliczone: wygrane 50,0% → 46,7%), status „wait”
  (4 z 10 nocy). Zgodnie z zasadą rejestru test H11 zaczyna się od nowa: D = 2026-12-05
  (`backtest/time_patterns.D_OF`); jego dotychczasowe noce oceny są odtąd rozpoznaniem. H7 i H8 bez zmian, D bez
  zmian.
- **H2:** na nocach oceny (po 1.11, 31 nocy) 561 → 557 sygnałów; **H5:** 1876 → 1877. Obie „odrzucone” w obu
  wersjach, więc werdykty zostają (decyzja użytkownika). H1, H6: noce oceny bez zmian; na nocach eksploracji
  (≤ 1.11) H2 97 → 96 sygnałów i drobne zmiany opisu H6.
- **H10:** zmiany tylko na nocach rozpoznania (560 → 557 sygnałów), wiersze oceny identyczne; werdykt bez zmian.
- **news_lag, news_lag_cases, team_total:** wyniki identyczne.
