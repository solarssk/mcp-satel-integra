# Lokalne sterowanie strefą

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
