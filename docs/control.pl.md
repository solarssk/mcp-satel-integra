# Lokalne sterowanie centralą

[English](control.md) · [Protokół](../PROTOCOL.md#partition-control-preview)

Program `control.py` w repozytorium wysyła rzeczywiste polecenia. Jest
eksperymentalny. Serwer MCP i jego obraz nadal służą do odczytu. Podgląd
nie daje zgody na wykonanie. Zapewnij na czas operacji wyłączny dostęp do
ETHM i potem przywróć wcześniej wstrzymanego klienta.

## Przed próbą

Sprawdź lokalizację, zasięg czujek, gotowość domowników i uzgodnienia
z monitoringiem. Zapewnij dostęp do działającego manipulatora i możliwość
przywrócenia stanu początkowego. W trybie 2 wejścia natychmiastowe nadal
mogą wywołać alarm. Brak naruszeń w chwili odczytu nie potwierdza, że lokal
jest pusty. Sprawdź też zależności między strefami i timery.

Użyj lokalnego terminala i środowiska z zależnościami projektu. Ustaw
`SATEL_HOST` jako adres IP, `SATEL_PORT` i `SATEL_MODE`. Preferowany tryb
to `encrypted` z plikiem `SATEL_KEY_FILE`. Zachowaj istniejące szyfrowanie.
Na stanowisku z trybem `isolated-plaintext` program wymaga dodatkowo
`--accept-cleartext`. Osoba obserwująca ruch może wtedy odczytać kod.

## Sprawdzenie bez sterowania

Polecenie `python control.py check 1` sprawdza strefę 1. Obowiązują te same
zasady połączenia. Na podstawie jednego zestawu odczytów program pokazuje
aktywne wskaźniki strefy i pierwszą lokalną przeszkodę dla każdej operacji.
Kod zakończenia 0 oznacza ukończenie sprawdzenia, nawet gdy wszystkie
operacje są zablokowane. `no_local_blocker` nie potwierdza uprawnień,
nieobecności domowników ani zgody centrali. Program nie pyta o kod
użytkownika i nie wysyła poleceń sterujących. Każda późniejsza operacja
wymaga ponownego sprawdzenia i potwierdzenia.

## Jedna operacja

Składnię pokazuje `python control.py --help`. Podaj jedną akcję i numer jednej
strefy. [Dokumentacja SATEL, str. 11](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf#page=11)
opisuje polecenia.

| Akcja | Polecenie | Znaczenie |
| --- | --- | --- |
| `arm_mode_0` | 80 | Pełne czuwanie |
| `arm_mode_1` | 81 | Pełne czuwanie z zaprogramowanymi blokadami |
| `arm_mode_2` | 82 | Bez wejść wewnętrznych |
| `arm_mode_3` | 83 | Bez wejść wewnętrznych i bez czasu na wejście |
| `disarm` | 84 | Wyłączenie czuwania |

Program sprawdza model, ustawienia strefy EE/19, tryb serwisowy, awarie
i 15 masek stref, w tym alarmy zweryfikowane (0x27). Zatrzymuje się m.in. przy niezgodnym stanie początkowym,
wymogu dwóch kodów, alarmie lub odliczaniu. Nie zmienia trybu czuwającej
strefy. Przepisz potwierdzenie zawierające adres, port, tryb połączenia,
akcję i strefę. Kod z ewentualnym prefiksem wpisz tylko w ukrytym polu.
Po 60 sekundach lub po zmianie odczytów program anuluje operację. Stan
może się jeszcze zmienić między ostatnim odczytem a wysłaniem polecenia.

## Wynik

- `sent=false` oznacza zatrzymanie przed wysłaniem.
- `refused` oznacza EF 01 lub 02, a przy załączaniu także EF 11 lub 12.
  Inne odpowiedzi poza EF 00 i FF wymagają odczytu kontrolnego. Wynik
  pozostaje `unknown`, nawet jeśli strefa osiągnęła żądany stan. Program nie wymusza czuwania ani
  nie ponawia polecenia.
- `confirmed` wymaga EF 00 lub FF i zgodnego odczytu stanu oraz trybu.
  Samo FF potwierdza odbiór. Tryb 0 program rozpoznaje po czuwaniu bez
  wskazania trybów 1–3.
- Przy `unknown`, przerwaniu lub braku odpowiedzi sprawdź manipulator.
  Po utracie odpowiedzi nie wiadomo, co spowodowało zaobserwowaną zmianę.
  Po czasie na wyjście centrala może nadal załączyć czuwanie. Nie powtarzaj
  operacji tylko z powodu braku odpowiedzi.

Program zwykle sprawdza stan do trzech razy. Podczas odliczania czasu na
wyjście przy załączaniu czuwania czeka trzy sekundy między odczytami.
Po zakończeniu odliczania sprawdza stan do trzech razy. Łączny limit to 31
odczytów lub 90 sekund. Po przekroczeniu czasu zwraca `unavailable`.
Aktywny alarm ma pierwszeństwo przed zgodnym stanem czuwania. Tryb
serwisowy, awaria przy załączaniu, zmiana ustawień lub błąd odczytu
także kończą weryfikację. Program nie anuluje odliczania ani nie kasuje
alarmów. Powiązane automatyzacje mogą wpłynąć na inne urządzenia.
Przy sterowaniu kod 0 oznacza potwierdzenie, 1 brak potwierdzenia, 2 błąd.
Zweryfikuj stan końcowy niezależnie.

## Wyniki testów sprzętowych 80–84

Centrala odpowiedziała EF 00 dla wszystkich czterech trybów. Po 80 odczyt
potwierdził czuwanie bez flag trybów 1–3, a po 81, 82 i 83 pokazał flagę
właściwego trybu. Każdy cykl kończył się poleceniem 84. We wszystkich
czterech przypadkach po EF FF osobny odczyt potwierdził rozbrojenie.
Lokalny skrypt wykonał wcześniej zatwierdzone operacje. Próba nie obejmowała
interaktywnego wpisywania kodu, szyfrowania, reakcji czujek, odmów ani utraty łączności.

## Czasowa blokada wejść i sterowanie wyjściami

Zacznij od `python control.py check_zone 1` lub `python control.py check_output 1`.
Te odczyty pokazują funkcję, aktywne wskaźniki i pierwszą przeszkodę dla
każdej operacji. Wskaźniki stref obejmują tutaj **wszystkie** strefy.
Sprawdź okablowanie, powiązane urządzenia i sposób przywrócenia ich stanu.
Blokada wejścia ogranicza ochronę. Przełącznik BI może uruchomić urządzenie.
Program nie przywraca stanu automatycznie. Do sterowania wybierz samodzielnie
zweryfikowany numer.

| Akcja | Hex | Cel | Potwierdzenie |
|---|---|---|---|
| `zone_bypass` | 86 | Jedno wejście wewnętrzne lub zwykłe (3 lub 5) | Bit 06 ustawiony, 26 wyzerowany |
| `zone_unbypass` | 87 | Te same typy | Bity 06 i 26 wyzerowane |
| `output_on` | 88 | Jeden przełącznik BI (25) | Bit 17 ustawiony |
| `output_off` | 89 | Ten sam typ | Bit 17 wyzerowany |

Podaj akcję i numer wejścia lub wyjścia zamiast numeru strefy. Obowiązują
te same zasady połączenia i potwierdzania w terminalu. Program odmawia
przy trybie serwisowym, awarii, aktywnym wskaźniku dowolnej strefy
(w tym czuwaniu) lub już osiągniętym stanie. Odrzuca też wejścia trwale
zablokowane, naruszone, sabotowane, w alarmie lub zamaskowane. Po zmianie
sprawdź stan. Aby przywrócić ochronę, jawnie zdejmij blokadę i potwierdź
wynik niezależnie. Program nie obsługuje trwałej blokady, odwracania stanu
ani otwierania drzwi. Polecenia 88 i 89 czekają na test sprzętowy.

Pole `right_to_check` wskazuje uprawnienie do sprawdzenia. Dla wejść jest to
`bypass_zones` (blokowanie wejść), a dla wyjść `control_outputs` (sterowanie
wyjściami). Wartość `rights_checked: False` oznacza, że program nie sprawdza
uprawnień. Diagnostyka nie pyta o kod ani nie odczytuje profilu. Sprawdź
uprawnienie osobno. Sama flaga Administrator nie potwierdza prawa do blokowania.

## Wyniki testów sprzętowych 86–87

Oba polecenia zwróciły EF FF. Po nadaniu prawa do blokowania osobny odczyt
po 86 wykazał zmianę tylko jednego bitu w masce 06, odpowiadającego wybranemu
wejściu. Maska trwałych blokad 26 pozostała bez zmian. Po 87 obie maski były
identyczne jak przed próbą. Po wznowieniu połączenia klient działał poprawnie.

We wcześniejszej próbie bez prawa do blokowania centrala również odpowiedziała
EF FF na 86, ale podczas weryfikacji bit nie zmienił się. Program zwrócił
`unknown` i obserwację `unconfirmed`. Sam wynik nie wskazuje przyczyny.
Sprawdź stan wejścia i uprawnienia przed dalszym działaniem. Nie ponawiaj
polecenia na podstawie samego FF.

## Ostatnie zdarzenia i odmowy

Polecenie `python control.py events 8` odczytuje do ośmiu ostatnich wpisów
ze standardowego dziennika, od najnowszego. Liczba określa limit (1–32).
Obowiązują te same zasady połączenia. Program nie pyta o kod użytkownika.
Odczytuje tylko 8C i pomija źródła, tekst z centrali oraz surowe ramki.
Opisy pochodzą z lokalnego katalogu. Dziesiętny kod zdarzenia interpretuj
łącznie z flagą `restore`. Rok podano modulo cztery. Przy `end=False`
program nie napotkał znacznika końca w ramach limitu. Kolejne strony
można odczytać przez MCP.

Przy limicie 17–32 wpisów program pobiera drugą stronę tylko wtedy, gdy
na pierwszej stronie nie napotkał końca dziennika. Wznawia odczyt za pomocą
podpisanego kursora i buduje jedną oś czasu dla obu stron. Błąd kontynuacji
przerywa polecenie bez wyświetlania niepełnej osi. Dziennik może się zmienić
między odczytami.

Filtruj pobrane wpisy według kodu dziesiętnego (0–1023), flagi R lub
obecności wskazówki diagnostycznej. Kilka opcji `--event-code` oznacza
dowolny z podanych kodów. Pozostałe warunki muszą być spełnione łącznie.
Dodaj opcje połączenia wymagane przez wybrany tryb transmisji.

    python control.py events 32 --event-code 570 --restore 1
    python control.py events 32 --event-code 454 --event-code 988 --event-code 1003
    python control.py events 32 --diagnostics-only

Pole `scanned` podaje liczbę sprawdzonych wpisów, a `matched` liczbę
pasujących. Filtry nie powodują pobierania starszych stron w celu
uzupełnienia limitu. Oś czasu i liczniki dotyczą przefiltrowanej listy.
Brak wyników nie wyklucza zdarzeń na starszych stronach. Opcje te działają
tylko z `events`.

### Przerwany odczyt zdarzeń

Po błędzie połączenia program czeka sekundę i ponawia odczyt przerwanej
strony. Na całe wywołanie `events` przypada jedna dodatkowa próba, także
przy dwóch stronach. Lista `retries` jest pusta przy odczycie bez zakłóceń.
W razie ponowienia zawiera numer strony i przyczynę. Może to być zajęta
sesja (`busy`), brak pierwszego bajtu (`no_reply`), upływ limitu czasu
(`timeout`) lub problem z połączeniem (`connection_interrupted`). Drugi
błąd połączenia kończy odczyt wynikiem `read_failed` i kodem 2 bez
częściowych wyników. Sprawdź połączenie i obecność innych klientów.

Program odrzuca niekompletną stronę i zaczyna od jej pierwotnego kursora.
Dla pierwszej strony jest to najnowszy wpis, który mógł się zmienić.
Pole `scanned` obejmuje rekordy z ukończonych stron. Odpowiedź EF,
odrzucenie ramki i błędny kursor nie uruchamiają ponowienia. Mechanizm
dotyczy tylko lokalnego odczytu zdarzeń. Nie ponawia komend sterujących.

Wskazówki wyróżniają odmowę dostępu (421), nieudane lub przerwane załączanie
czuwania (454, 988, 1003) i zdarzenia dotyczące błędnych haseł (83, 461).
Pozostałe wpisy mogą nie mieć wskazówki. Dziennik obejmuje całą centralę.
Zbieżność czasu nie pozwala przypisać zdarzenia do polecenia. Po wysłaniu
komendy program nie pobiera automatycznie zdarzeń.

| Wynik lub etap diagnostyki | Znaczenie |
|---|---|
| `local` | Program nie wysłał komendy. Sprawdź wskaźniki i konfigurację celu. |
| `panel` | EF 01 oznacza nierozpoznane hasło, 02 brak dostępu. Przy załączaniu czuwania także 11 i 12 oznaczają odmowę. Program nie wymusza czuwania. |
| `verification` | Wynik niepewny. Przed kolejną operacją sprawdź stan. Nawet zgodny odczyt nie rozstrzyga, czy centrala przyjęła polecenie po utracie odpowiedzi. |
| `read_failed` | Odpowiedź EF przerwała odczyt. Kod zakończenia 2. Nie przesądza to o odmowie wykonania komendy. |

Kody EF są szesnastkowe. Wskazówka dotycząca uprawnienia podpowiada, co
sprawdzić. Program nie wnioskuje o braku prawa z samego wpisu ani z EF FF.

## Test sprzętowy standardowego dziennika

Program odczytał 16 ostatnich wpisów przez 8C. Osobny odczyt historii
zwrócił 32 wpisy na dwóch stronach. Dla 16 wspólnych rekordów zgadzały się
kolejność, pola daty, czas, kod, flaga R i opis. Każdy z 32 wpisów miał
opis w lokalnym katalogu. Program pominął identyfikatory źródeł i surowe
ramki. Obie ścieżki korzystają z tego samego dekodera, więc próba sprawdzała
spójność wyników. Po teście klient wznowił pracę.

W próbce wystąpiły odliczanie czasu na wyjście, załączanie i wyłączanie
czuwania oraz blokowanie i odblokowanie wejścia. Brak wskazówek o odmowie
w próbce nie wyklucza odmowy. Dziennik nie rozstrzyga też, które polecenie
wywołało zdarzenie. Próba objęła tylko standardowy dziennik.

W kolejnej próbie sprzętowej wynik `events 32` był zgodny z drugim
odczytem 8C na wszystkich 32 pozycjach. Sprawdzono unikalność kluczy
i ich echo oraz niezależnie zdekodowano pola daty, czas, kod i flagę R.
Kolejność, indeksy i liczniki osi czasu zgadzały się na obu stronach przy
użyciu tego samego katalogu klasyfikacji. Program nie zwrócił kursora
ani identyfikatorów źródeł.

W próbie sprzętowej wybór kilku kodów na obu stronach i obu wartości
flagi R dał wyniki zgodne z odczytem bez filtrów. Jedna próba odczytu
z opcją `--diagnostics-only` zakończyła się błędem przed dodaniem diagnostyki
połączenia. Osobna próba zwróciła zero dopasowań, zgodnie ze świeżym
odczytem porównawczym. Pierwotna przyczyna pozostaje nieznana. Dodatnie
dopasowania diagnostyczne i automatyczne ponowienie sprawdzono tylko
na danych syntetycznych.

### Jak czytać oś czasu

Polecenie `events` zachowuje w `items` wpisy od najnowszego. Pole
`control_timeline` pokazuje wybrane zdarzenia od najstarszego według
kolejności w dzienniku. Zachowuje powtórzenia także w tej samej minucie.
`item_index` wskazuje pozycję w `items`, licząc od zera. Znajdziesz tam
datę i kod. Pole `control_counts` podaje liczbę wystąpień każdego rodzaju
zdarzenia na osi czasu w ramach odczytanej próbki. Oba pola powstają bez
dodatkowych zapytań do centrali.

Oś czasu obejmuje wcześniejsze wskazówki diagnostyczne, odliczanie czasu
na wyjście (985, 1007, 1008), załączanie i wyłączanie czuwania (401, 407),
załączanie bez wejść wewnętrznych (441 z ustawioną flagą R) i zmiany
blokady wejścia (570). Dla 570 flaga R równa 0 oznacza blokadę, a 1 jej
zdjęcie. Pozostałe rekordy pozostają w `items`. Sąsiednie zdarzenia mogą
dotyczyć różnych urządzeń lub stref. Przed działaniem sprawdź bieżący stan.
