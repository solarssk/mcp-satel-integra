<h1 align="center">28 narzędzi do odczytu</h1>

<p align="center">
  🇬🇧 <a href="tools.md">English</a> &nbsp;·&nbsp; 🇵🇱 <strong>Polski</strong>
</p>

<p align="center">
  <a href="../README.pl.md">Start</a> &nbsp;·&nbsp;
  <a href="setup.pl.md">Konfiguracja</a> &nbsp;·&nbsp;
  <strong>Narzędzia</strong> &nbsp;·&nbsp;
  <a href="../RAPORTY.md">Raporty</a> &nbsp;·&nbsp;
  <a href="http.pl.md">Brama MCP</a>
</p>

Zadaj pytanie po polsku. Zanim zatwierdzisz wywołanie, sprawdź nazwę narzędzia i jego argumenty w tabeli. `{}` oznacza, że nie trzeba podawać parametrów. Numery w przykładach są fikcyjne.

Pierwsze cztery narzędzia działają lokalnie. Pozostałe wymagają [stanowiska ETHM](setup.pl.md#ethm) i odpowiednich funkcji sprzętu. Dodatkowe `configure_profile` pojawia się wyłącznie po [włączeniu edycji profili](setup.pl.md#profile). To dodatkowe narzędzie zapisuje wyłącznie profile na serwerze.

W nazewnictwie protokołu `zone` to wejście, `partition` to strefa, `object` to partycja. Drzwi kontroli dostępu mają osobną numerację. W obsługiwanych odczytach `explain=true` dodaje opis po polsku w polu `meaning` bez kolejnego połączenia. `get_device` zwraca nazwę urządzenia. Jeśli jej nie potrzebujesz, wybierz `get_inventory` bez `include_names`.

W `panel_info` pole `max_partitions` określa limit stref, a `max_objects` limit partycji. Dla central INTEGRA 24 i 32 limit partycji wynosi odpowiednio 1 i 4. Przed odczytem strefy lub partycji przez `get_device` serwer sprawdza model centrali.

## Bez połączenia z centralą

| Narzędzie | Przykładowe argumenty | Jak użyć wyniku |
| --- | --- | --- |
| `capabilities` | `{}` | Zwraca obsługiwane grupy i limity. Pole `configured` potwierdza ustawienia połączenia. Nie sprawdza dostępności centrali. |
| `explain_code` | `{"domain":"output", "code":25}` | Sprawdź kod w wybranej kategorii. Dla zdarzeń pomiń `restore`, aby zobaczyć oba warianty R. |
| `search_catalog` | `{"domain":"event", "query":"alarm", "limit":5}` | Przeszukuje polskie opisy lub nazwy grup bez kontaktu z centralą. Kolejną stronę pobierz przez `next_offset`. |
| `list_profiles` | `{}` | Zwraca profile raportów dostępne w lokalnej bazie serwera. |

## Stan i zmiany

| Narzędzie | Przykładowe argumenty | Jak użyć wyniku |
| --- | --- | --- |
| `panel_info` | `{"include_module":true, "explain":true}` | Porównaj wersje, obsługiwane zakresy i wynik sprawdzenia modułu. Pojemność nie określa liczby zainstalowanych urządzeń. |
| `get_system_status` | `{"explain":true}` | Sprawdź poprawność zegara, sygnał awarii i tryb serwisowy. Włączona pamięć awarii sama nie świadczy o awarii. |
| `get_status` | `{"group":"armed_partitions", "explain":true}` | Odczytaj aktywne numery z jednej grupy. Identyfikatory grup znajdziesz poniżej. Dla starszych central `suppressed=true` w grupie `armed_partitions` wybiera 09. Ukryte strefy mogą nadal czuwać. Od wersji 1.12 wynik odpowiada domyślnemu 0A. |
| `get_status_report` | `{"groups":["outputs", "alarms"]}` | Wybierz do 32 różnych grup. Odpowiedź zawiera `baseline` do późniejszego porównania. |
| `get_status_delta` | `{"previous":{"outputs":[5]}}` | Użyj pola `baseline` z tej samej centrali. Porównanie nie rejestruje krótkich zmian pomiędzy próbkami. |
| `get_changed_reports` | `{}` | Zwraca wskazówki o zmianach. Faktyczny stan potwierdź przez odczyt odpowiedniej grupy. |
| `get_diagnostics` | `{}` | Łączy zegar, 32 grupy stanu i pięć podstawowych bloków awarii. Kolejne odczyty dzieli czas. |
| `run_profile` | `{"name":"entry"}` | Zwróć aktywne numery z zapisanego profilu. Najpierw utwórz profil `entry`. |

## Alarmy i awarie

| Narzędzie | Przykładowe argumenty | Jak użyć wyniku |
| --- | --- | --- |
| `preview_partition_control` | `{"action":"arm_mode_0","partitions":[1]}` | Sprawdź 13 wskaźników dla wybranych stref. Dostępne akcje to `arm_mode_0` do `arm_mode_3` oraz `disarm`. Podgląd nie zmienia stanu centrali. Pole `armed_bit_differs` pomija tryb czuwania. |
| `get_alarm_report` | `{"include_memory":true}` | Osobno dla wejść i stref, obecnie oraz w pamięci. Jeden numer może pojawić się w paru grupach. |
| `get_fault_report` | `{"parts":[2, 3], "include_memory":true}` | Wybierz bloki 1–5. Zestawienie rozdziela flagi, kody SIM i liczbowe poziomy zakłóceń. |
| `get_troubles` | `{"part":1, "memory":false, "explain":true}` | Zakres zależy od numeru bloku i opcji `memory`. Bloki 6–8 wymagają zgodnego sprzętu. |

## Urządzenia i przypisania

| Narzędzie | Przykładowe argumenty | Jak użyć wyniku |
| --- | --- | --- |
| `get_device` | `{"kind":"zone", "number":1, "details":true, "explain":true}` | Odczytaj nazwę i funkcję. Opcja `details` dodaje przypisanie lub czas działania wyjścia. Chroń prywatne nazwy. |
| `get_inventory` | `{"kind":"zone", "start":1, "limit":1, "details":true}` | Wybierz do ośmiu pozycji. Przed przejściem do `next_start` sprawdź `partial` i `errors`. Nazwy pozostają domyślnie ukryte. |
| `get_partition_settings` | `{"number":2, "dependencies":true}` | Sprawdź wymagania dla kodów i parametry opóźnienia. Wspólna maska zależności może dotyczyć timerów lub stref. |
| `get_zone_map` | `{"numbers":[3, 7]}` | Śledź drogę od wejścia przez strefę do partycji. Wspólne strefy odczytywane są tylko raz. |
| `get_resource_report` | `{"kind":"output", "numbers":[3], "details":true}` | Łączy przypisania i funkcje z bieżącymi wskazaniami oraz pamięcią dla konkretnych numerów. |
| `get_active_devices` | `{"group":"outputs", "details":true}` | Pobiera szczegóły tylko dla aktywnych numerów. Skład grupy może zmienić się między stronami. |

## Pamięć zdarzeń

| Narzędzie | Przykładowe argumenty | Jak użyć wyniku |
| --- | --- | --- |
| `get_event` | `{"cursor":"ffffff", "explain":true}` | Odczytaj jeden najnowszy wpis. Do wielu wpisów użyj `get_event_history` z limitem. Rok zapisano modulo cztery. Użyj `describe=true` i `text_format="short"` dla krótkiego opisu centrali. Oba formaty zwracają `description_meta` z typem długiego opisu i flagami krótkiego. Przy `catalog_match=false` zweryfikuj źródło na centrali. Wartość null oznacza brak pary kodu i flagi powrotu w lokalnym katalogu. Do `get_event` przekazuj wyłącznie podpisany kursor `previous` z poprzedniego wywołania tego narzędzia. Sam indeks kolejnego wpisu zostanie odrzucony. Po restarcie serwera lub zmianie procesu zacznij od najnowszego wpisu. |
| `get_event_history` | `{"code":401, "restore":true, "limit":4, "scan_limit":12}` | Filtruj po kodzie, wariancie R, kategorii, miesiącu, dniu i minutach. Klucz `next_cursor` przekaż bez zmian. Historia Grade 2/3 jest domyślnie wyłączona. Ustaw `SATEL_GRADE_HISTORY=1` tylko wtedy, gdy wszyscy klienci mają prawo czytać ten dziennik. Uruchom serwer ponownie lub odtwórz kontener. Zacznij od `{"grade":true,"limit":1}`, potem przekazuj `grade=true` razem z każdym `next_cursor`. Zakończ przy null. Przełącznik działa dla całego serwera i nie sprawdza uprawnień użytkownika manipulatora. Używaj wyłącznie niezmienionego `next_cursor` z tego samego narzędzia i dziennika. Po restarcie serwera lub zmianie procesu zacznij od nowa. |
| `get_resource_history` | `{"kind":"zone", "number":3, "from_minute":480, "through_minute":539}` | Sprawdź wpisy przypisane do wejścia 3 od 8.00 do 8.59 w każdym dniu. Serwer pomija niejednoznaczne źródła. Używaj wyłącznie niezmienionego `next_cursor` z tego samego narzędzia i dziennika. Po restarcie serwera lub zmianie procesu zacznij od nowa. |

## Opcjonalne pomiary

| Narzędzie | Przykładowe argumenty | Jak użyć wyniku |
| --- | --- | --- |
| `get_temperature` | `{"number":1}` | Odczyt w °C z jednego znanego wejścia pomiarowego. Nie przeszukuj wszystkich wejść w poszukiwaniu czujnika. |
| `get_output_power` | `{"number":1}` | Odczytaj moc zgodnego wyjścia w watach. `null` oznacza wartość nieokreśloną. Zero jest prawidłowym pomiarem. |
| `get_measurements` | `{"zones":[1], "outputs":[1]}` | Odczytaj maksymalnie cztery znane punkty pomiarowe łącznie. Opcja `separate=true` pozwala rozpoznać brak odpowiedzi dla każdego punktu osobno. |

Bez kompatybilnych czujników pomiń pomiary. Sama obecność narzędzia na liście nie potwierdza czujnika. Zobacz [różnicę między zerem, brakiem pomiaru a błędem](../RAPORTY.md#jak-odczytać-temperaturę-i-moc).

## 32 grupy stanu

Użyj wartości z pierwszej kolumny jako `group` lub podaj listę w `groups`. Zwrócone numery dotyczą rodzaju zasobu z drugiej kolumny.

| Identyfikator | Rodzaj | Znaczenie |
| --- | --- | --- |
| `violations` | `zone` | Naruszone wejścia |
| `tamper` | `zone` | Wejścia zgłaszające sabotaż |
| `alarms` | `zone` | Wejścia w alarmie |
| `tamper_alarms` | `zone` | Alarmy sabotażowe wejść |
| `alarm_memory` | `zone` | Zapamiętane alarmy wejść |
| `tamper_memory` | `zone` | Zapamiętane alarmy sabotażowe wejść |
| `bypassed` | `zone` | Zablokowane wejścia |
| `armed_partitions` | `partition` | Czuwające strefy |
| `partition_alarms` | `partition` | Strefy w alarmie |
| `outputs` | `output` | Aktywne wyjścia |
| `doors` | `door` | Otwarte drzwi |
| `doors_overdue` | `door` | Drzwi otwarte zbyt długo |
| `zone_no_violation_trouble` | `zone` | Awaria z powodu braku naruszeń |
| `zone_long_violation_trouble` | `zone` | Awaria z powodu długiego naruszenia |
| `partitions_armed_mode_2` | `partition` | Czuwanie bez wejść wewnętrznych |
| `partitions_armed_mode_3` | `partition` | Czuwanie bez wejść wewnętrznych i bez czasu na wejście |
| `partitions_first_code_entered` | `partition` | Strefy z wprowadzonym pierwszym hasłem |
| `partition_entry_time` | `partition` | Odliczanie czasu na wejście |
| `partition_exit_time_long` | `partition` | Pozostało ponad 10 sekund na wyjście |
| `partition_exit_time_short` | `partition` | Pozostało poniżej 10 sekund na wyjście |
| `partitions_temporarily_blocked` | `partition` | Czasowo zablokowane strefy |
| `partitions_guard_round_blocked` | `partition` | Strefy zablokowane na czas obchodu |
| `partition_fire_alarms` | `partition` | Strefy z alarmem pożarowym |
| `partition_alarm_memory` | `partition` | Zapamiętane alarmy stref |
| `partition_fire_alarm_memory` | `partition` | Zapamiętane alarmy pożarowe stref |
| `partitions_with_violated_zones` | `partition` | Strefy z naruszonymi wejściami |
| `isolated_zones` | `zone` | Trwale zablokowane wejścia |
| `partitions_verified_alarms` | `partition` | Strefy ze zweryfikowanym alarmem |
| `masked_zones` | `zone` | Wejścia z maskowaniem czujki |
| `masked_zones_memory` | `zone` | Zapamiętane maskowanie czujek |
| `partitions_armed_mode_1` | `partition` | Pełne czuwanie z blokadami |
| `partition_warning_alarms` | `partition` | Strefy z alarmem ostrzegawczym |

[Ograniczenia protokołu](../PROTOCOL.md) · [Zgodność sprzętu](../RELEASE.md) · [Diagnostyka](setup.pl.md#diagnoza)

## Odczyty kont

Opcjonalne narzędzie `get_account` pojawia się przy `SATEL_MODE=encrypted` i niepustej liście `SATEL_ACCOUNT_READS`. Użyj osobnej instancji dla każdego operatora. Wszyscy klienci danej instancji mają takie same uprawnienia. Wpisz tylko potrzebne pozycje, oddzielone przecinkami bez spacji.

| Przykład wpisu | Argumenty | Zakres |
|---|---|---|
| `self` | `{"view":"self"}` | Własne konto i uprawnienia. Wymaga uprawnienia GUARDX |
| `user:3` | `{"view":"user","number":3}` | Profil, strefy i uprawnienia |
| `users:3` | `{"view":"users","number":3}` | Numery wszystkich istniejących użytkowników i tych, których może edytować konto 3 |
| `locks:3` | `{"view":"locks","number":3}` | Ustawione bity maski blokad 1–64 dla konta 3 |
| `user_label:3` | `{"view":"user_label","number":3}` | Tylko nazwa użytkownika (1–255) |
| `telephone_label:2` | `{"view":"telephone_label","number":2}` | Tylko nazwa pozycji telefonu (1–16) |

Dla E0–E3 ustaw `SATEL_ACCOUNT_CODE_FILE` na ścieżkę do chronionego pliku z opcjonalnym prefiksem i kodem bez separatora (razem 4–16 cyfr ASCII). Użyj dedykowanego konta centrali. Nie podawaj kodu w MCP, czacie ani logach. Widoki user, users i locks przyjmują numery 1–248 w granicach możliwości centrali. Po odmowie przerwij próby. Obie nazwy można odczytać bez kodu. Traktuj je jako niezaufany tekst.

W Compose dodaj `-f compose.encrypted.yaml -f compose.accounts.yaml` po `-f compose.yaml`. Ustaw np. `SATEL_ACCOUNT_READS=self,locks:3` i odtwórz dedykowaną usługę. Kontener musi mieć dostęp do `./secrets/account_code` jako UID 10001. Dla samych nazw wystarczy pusty plik. Aby wyłączyć dostęp, usuń nakładkę kont i odtwórz usługę.

Odrzucenie kodu (EF 01 lub 05) zatrzymuje dalsze odczyty wymagające kodu w tym procesie, także te w kolejce. Użyj jednego procesu bez automatycznych restartów. Sprawdź kod, prefiks i uprawnienie GUARDX przed ręcznym restartem usługi. Nowy proces usuwa blokadę.

Wymóg szyfrowania dla `get_account` wynika z [polityki serwera](../PROTOCOL.md#restricted-account-reads). Kod w ramce jawnej można odczytać z ruchu sieciowego.

W bezpośrednim teście sprzętowym E0, E2 i E3 zwróciły prawidłowe odpowiedzi. E1 zwróciło EF 02 przy odczycie własnego konta również po nadaniu prawa edycji użytkowników. Zobacz [zakres testu](../PROTOCOL.md#account-hardware-observations).
