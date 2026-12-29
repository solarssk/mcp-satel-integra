<h1 align="center">Prywatna brama MCP przez HTTP</h1>

<p align="center">
  🇬🇧 <a href="http.md">English</a> &nbsp;·&nbsp; 🇵🇱 <strong>Polski</strong>
</p>

<p align="center">
  <a href="../README.pl.md">Start</a> &nbsp;·&nbsp;
  <a href="setup.pl.md">Konfiguracja</a> &nbsp;·&nbsp;
  <a href="tools.pl.md">Narzędzia</a> &nbsp;·&nbsp;
  <a href="../RAPORTY.md">Raporty</a> &nbsp;·&nbsp;
  <strong>Brama MCP</strong>
</p>

Użyj tej ścieżki, gdy klient łączy się z serwerem przez adres URL. Do samego słownika na swoim komputerze wystarczy [STDIO](setup.pl.md). W obu przypadkach korzystasz z tych samych narzędzi.

**Kto może odczytywać dane?** Każdy posiadacz tokenu może czytać wszystkie dane dostępne w danej instancji. Przeznacz osobną instancję dla każdej grupy z innymi uprawnieniami. Narzędzia mogą ujawniać obecność domowników, nazwy pomieszczeń i historię zdarzeń. Sprawdź też, kto widzi historię rozmów i jak długo aplikacja ją przechowuje.

## 1. Przygotuj sieć i token

Przykład zakłada świeżą kopię repozytorium, Linux, standardowy Docker z uprawnieniami roota bez mapowania UID, Docker Compose, OpenSSL i powłokę Bash. Pracuj w katalogu repozytorium. Wybierz osobny projekt Compose, w którym nie działa jeszcze usługa `satel`. Sprawdź, czy `.env` i zmienne powłoki nie wprowadzają obcych ustawień.

[compose.yaml](../compose.yaml) korzysta z zewnętrznej sieci `hub`. Sprawdź ją poleceniem `docker network inspect hub`. Jeśli jej nie ma, utwórz ją poleceniem `docker network create --internal hub` do testu bez sprzętu. Użyj wyłącznie sieci z zaufanymi usługami. Brama musi mieć dostęp do niej. Usługa nie publikuje portów na hoście.

Utwórz nowy sekret. Poniższe polecenia celowo zatrzymują się, jeśli plik już istnieje. Po błędzie przerwij konfigurację i sprawdź przyczynę. Na systemie z mapowaniem użytkowników dopasuj uprawnienia do UID 10001 **wewnątrz** kontenera. Nie udostępniaj pliku wszystkim użytkownikom.

```sh
(
  set -euC
  umask 077
  mkdir -p secrets
  openssl rand -hex 32 > secrets/token
  sudo chown 10001:10001 secrets/token
  sudo chmod 0400 secrets/token
)
```

Serwer czyta `/run/secrets/token`. Wymaga co najmniej 32 znaków ASCII. Nie umieszczaj sekretu w repozytorium, historii poleceń, adresie URL ani rozmowie.

## 2. Uruchom bez centrali

Wyczyść ustawienia sprzętu na czas próby w osobnej powłoce. Poczekaj na start procesu przed ostatnim poleceniem.

```sh
export SATEL_HOST= SATEL_PORT= SATEL_MODE= SATEL_KEY_FILE=
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml up -d --build
docker compose -f compose.yaml ps
docker compose -f compose.yaml exec -T satel python - < examples/check_http.py
```

[Klient testowy](../examples/check_http.py) działa wewnątrz kontenera, sprawdza odmowę bez tokenu, następnie inicjuje sesję MCP i wywołuje `tools/list` oraz `capabilities`. Nie wypisuje tokenu. Oczekuj poniższego wyniku.

```text
unauthenticated=401
tools=28
groups=32
configured=false
panel_writes=false
profile_edit=false
```

Ten test obejmuje sam serwer. Aby zatrzymać usługę, użyj `docker compose -f compose.yaml stop satel`. Zachowaj wolumen profili.

## 3. Podłącz i sprawdź bramę

| Ustawienie | Wartość |
| --- | --- |
| Transport | Streamable HTTP, klient po stronie serwera |
| Adres w prywatnej sieci Docker | `http://satel:8000/mcp` |
| Nagłówek Host | `satel:8000` zgodnie z `MCP_HOSTS` |
| Uwierzytelnienie do serwera | Nagłówek `Authorization: Bearer <token>` z magazynu sekretów bramy |
| Połączenie spoza sieci | Uwierzytelniona brama HTTPS lub prywatny tunel z kontrolą tożsamości |

Nazwa `satel` działa w sieci Compose. Nie wpisuj tego adresu w publicznej aplikacji. Jeśli klient wymaga OAuth, podaj mu adres bramy z OAuth. Serwer nie obsługuje logowania OAuth ani starszego transportu SSE. Proxy powinno zachować ścieżkę `/mcp`, nagłówki `Accept`, `Content-Type` oraz nagłówki MCP. Uwierzytelnij użytkownika osobno od połączenia bramy z serwerem. Nie przekazuj tokenu użytkownika do ETHM ani do serwera SATEL MCP.

W Cloudflare MCP Portal ustaw chroniony serwer jako Streamable HTTP z oddzielnym sekretem Bearer. Nadaj dostęp przez Access tylko wybranym osobom. Zacznij od udostępnienia `capabilities`. Zsynchronizuj narzędzia i zweryfikuj wynik przez konto uprawnione oraz odmowę dla konta wykluczonego. Przy Code Mode lista w interfejsie może być inna niż lista narzędzi samego serwera. [Procedura weryfikacji bramy](../GATEWAY.md).

Dopiero po tym teście rozważ [stanowisko ETHM](setup.pl.md#ethm). W Compose przekaż ustawienia w środowisku serwera i odtwórz usługę. Sieć z `--internal` bez trasy do stanowiska służy wyłącznie do testu offline. Nie uruchamiaj dodatkowego klienta STDIO z dostępem do tego samego modułu.

## ChatGPT

Ta ścieżka zakłada działającą bramę, która uwierzytelnia użytkownika i przechowuje token serwera. Dostępność własnych serwerów MCP zależy od konta i zasad przestrzeni roboczej. W pierwszej próbie pozostaw centralę odłączoną.

1. W **Plugins** wybierz **+** i **Add custom MCP server**. Jeśli widzisz starszy interfejs, sprawdź **Apps → Create**. Podaj nazwę, np. „SATEL test”.
2. Podaj pełny adres HTTPS usługi MCP wystawionej przez bramę, łącznie z jej ścieżką. Dla prywatnego połączenia możesz wybrać przygotowany wcześniej **Secure MCP Tunnel** prowadzący do chronionej usługi. Lokalny adres `http://satel:8000/mcp` jest osiągalny tylko wewnątrz sieci Dockera. Nigdy nie podawaj adresu ETHM.
3. Wybierz uwierzytelnienie obsługiwane przez bramę, np. OAuth. Jeśli go brakuje, wróć do konfiguracji bramy. Nie wyłączaj autoryzacji. Przejrzyj ostrzeżenie i listę wykrytych narzędzi, a następnie zainstaluj połączenie dla siebie.
4. W nowej rozmowie wpisz `@`, wybierz dodane połączenie i poproś o odczyt `capabilities`. Sprawdź `configured=false`. Po udostępnieniu `explain_code` zapytaj o zdarzenie 401. Po zmianach listy narzędzi użyj **Refresh** i ponownie zweryfikuj uprawnienia.

[Połączenie i test w ChatGPT](https://developers.openai.com/plugins/deploy/connect-chatgpt) · [Dostęp i zarządzanie](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

## Szyfrowanie

Połączenie bramy z MCP i połączenie z ETHM mają osobne zabezpieczenia. **Szyfrowany ETHM pozostaje eksperymentalny.** Testy syntetyczne nie potwierdzają zgodności fizycznego modułu. Na szyfrowanym stanowisku ustaw `SATEL_HOST` i `SATEL_PORT`, zapisz klucz integracji ETHM w prywatnym pliku `secrets/ethm_key` czytelnym dla UID 10001. Użyj od 1 do 12 drukowalnych bajtów ASCII, opcjonalnie z końcowym LF lub CRLF. Plik nie może zawierać wyłącznie spacji. Nie używaj PIN-u ani tokenu bramy.

```sh
docker compose -f compose.yaml -f compose.encrypted.yaml up -d --build
```

Nakładka ustawia `SATEL_MODE=encrypted` i `SATEL_KEY_FILE=/run/secrets/ethm_key`. Błędny klucz lub odrzucony pakiet kończy próbę. Nie ma automatycznego przejścia na połączenie jawne. Sprawdzaj `panel_info` tylko na stanowisku testowym.

## Błędy

| Wynik | Znaczenie i działanie |
| --- | --- |
| Brak połączenia w teście lokalnym | Sprawdź `docker compose ps` i prawo UID 10001 do odczytu pliku. Po starcie procesu ponów tylko test lokalny. |
| HTTP 401 | Prawidłowa odmowa pierwszego żądania testowego. Przy właściwym wywołaniu sprawdź nagłówek Bearer i aktualny sekret. |
| HTTP 403 | Serwer odrzuca nagłówek `Origin`. Użyj klienta serwerowego. Odmowa może też pochodzić z polityki bramy. |
| HTTP 421 | Porównaj nagłówek `Host` łącznie z portem z `MCP_HOSTS`. Podawaj dokładne wartości bez gwiazdek. |
| Test lokalny działa, brama nie widzi usługi | Sprawdź DNS i trasę z każdego łącznika tunelu oraz konfigurację TLS i ścieżkę `/mcp`. |

**Zmiana tokenu.** Wstrzymaj ruch, bezpiecznie zastąp plik, zachowaj prawa UID 10001, odtwórz usługę za pomocą `up -d --force-recreate` z tymi samymi plikami Compose i zaktualizuj sekret bramy. Przed przywróceniem ruchu sprawdź odmowę dla poprzedniego tokenu oraz `capabilities` z nowym. [Aktualizacja i wycofanie wersji](../CONTRIBUTING.md#container-verification-and-rollback).
