<h1 align="center">Jak podłączyć serwer do asystenta</h1>

<p align="center">
  🇬🇧 <a href="setup.md">English</a> &nbsp;·&nbsp; 🇵🇱 <strong>Polski</strong>
</p>

<p align="center">
  <a href="../README.pl.md">Start</a> &nbsp;·&nbsp;
  <strong>Konfiguracja</strong> &nbsp;·&nbsp;
  <a href="tools.pl.md">Narzędzia</a> &nbsp;·&nbsp;
  <a href="../RAPORTY.md">Raporty</a> &nbsp;·&nbsp;
  <a href="http.pl.md">Brama MCP</a>
</p>

| Sytuacja | Wybierz |
| --- | --- |
| Aplikacja na Twoim komputerze może uruchomić Dockera | [STDIO z Dockerem](#docker) |
| Wolisz uruchomić proces bez kontenera | [STDIO z Pythonem](#python) |
| Aplikacja przyjmuje tylko adres URL lub korzystasz ze wspólnej bramy | [Prywatny Streamable HTTP](http.pl.md) |

W trybie STDIO aplikacja uruchamia proces serwera i komunikuje się z nim przez standardowe wejście i wyjście. Każdy klient uruchamia własną instancję. Do pierwszych prób wystarczy słownik offline. Jeśli potrzebujesz odczytów, dodaj [jedno połączenie z ETHM](#ethm) dopiero po teście klienta.

## Docker

Wykonaj [test z README](../README.pl.md). Na komputerze, który uruchamia klienta MCP, sprawdź poleceniem `docker image inspect mcp-satel-integra:local`, czy ma dostęp do tego obrazu. Przy pracy zdalnej Docker może działać na innym hoście niż edytor. Wybierz jedną z poniższych konfiguracji.

### Codex

Dodaj serwer w terminalu. Alternatywnie wklej [sekcję TOML](../examples/codex.toml) do `~/.codex/config.toml`. Nie dodawaj tego samego wpisu dwukrotnie.

```sh
codex mcp add satel -- docker run --rm -i --network none --read-only --pull=never mcp-satel-integra:local
codex mcp list
```

W nowej sesji sprawdź obecność serwera `satel`. [Dokumentacja MCP w Codexie](https://developers.openai.com/codex/mcp/).

### Claude Desktop

W ustawieniach deweloperskich otwórz **Edit Config**. W pliku `claude_desktop_config.json` dodaj element `satel` do istniejącego obiektu `mcpServers`. Jeśli plik jest pusty, wklej [cały przykład](../examples/claude_desktop_config.json). Zapisz poprawny JSON i całkowicie zamknij aplikację, po czym otwórz ją ponownie. [Instrukcja klienta](https://modelcontextprotocol.io/docs/develop/connect-local-servers).

### VS Code i GitHub Copilot

Wybierz **jeden** format na podstawie pliku, z którego korzysta Twoja sesja. Nie przenoś całego pliku między tymi dwoma formatami.

| Plik docelowy | Jak dodać serwer |
| --- | --- |
| `mcp.json` w profilu VS Code lub `.vscode/mcp.json` w projekcie | Dla konfiguracji zarządzanej przez edytor otwórz **MCP: Open User Configuration**. Dodaj `satel` w obiekcie `servers` i zachowaj `"type":"stdio"`. [Przykład VS Code](../examples/vscode/mcp.json) |
| `~/.copilot/mcp-config.json` | Dla Copilot CLI lub konfiguracji użytkownika **Copilot Global** w VS Code dodaj `satel` w obiekcie `mcpServers`. [Przykład Copilota](../examples/copilot-mcp-config.json) |

W nowych sesjach Copilota wybierz jego własny format, jeśli jest dostępny. Zachowaj prywatne ustawienia poza repozytorium projektu. Odśwież sesję i sprawdź obecność serwera. [Formaty VS Code](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) · [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)

### Sprawdzenie klienta

> Wywołaj tylko capabilities na serwerze satel. Podaj configured, panel_writes, profile_edit i liczbę grup. Nie pobieraj danych z instalacji.

Oczekuj trzech wartości `false` i 32 grup. Sprawdź w historii narzędzi, czy asystent wykonał tę operację. Następnie zapytaj „Znajdź w katalogu do pięciu zdarzeń ze słowem alarm”. W wynikach `search_catalog` sprawdź kody i warianty. Wywołanie `list_profiles` może zwrócić `{}`. Pusta lista oznacza, że nie zapisano jeszcze profilu.

`-i` utrzymuje otwarte wejście. Nie dodawaj `-t`. `--network none` odcina sieć kontenera, `--pull=never` wybiera lokalny obraz. W tej konfiguracji nie uruchamiaj Compose. Aby zakończyć pracę, wyłącz serwer w kliencie. Docker usuwa kontener po zakończeniu procesu.

## Python

W katalogu repozytorium użyj Pythona 3.14. Polecenia zakładają powłokę Bash lub Zsh.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python examples/first_read.py
```

Po teście zastąp ścieżki bezwzględnymi ścieżkami na swoim komputerze. Utwórz prywatny katalog `private` obok `server.py` z dostępem tylko dla właściciela. Poniżej przykład dla klienta z polem `mcpServers`. Na Windows wskaż interpreter `.venv\Scripts\python.exe` i zapisz każdy ukośnik wsteczny w JSON jako `\\`.

```json
{
  "mcpServers": {
    "satel": {
      "command": "/opt/mcp-satel-integra/.venv/bin/python",
      "args": ["/opt/mcp-satel-integra/server.py"],
      "env": {
        "MCP_TRANSPORT": "stdio",
        "SATEL_HOST": "",
        "SATEL_PORT": "",
        "SATEL_MODE": "",
        "SATEL_KEY_FILE": "",
        "SATEL_EDIT_PROFILES": "0",
        "SATEL_DB": "/opt/mcp-satel-integra/private/profiles.sqlite"
      }
    }
  }
}
```

Uruchomienie samego `server.py` może wyglądać jak zawieszenie. Proces czeka na komunikaty MCP. Do ręcznego testu służy `first_read.py`.

## ETHM

**Tylko uprawnione, odizolowane stanowisko testowe.** Zakres 0.1.0 obejmuje jawnie wybrany tryb `isolated-plaintext` w sieci z już działającą integracją bez szyfrowania. Zachowaj istniejące szyfrowanie. Eksperymentalny wariant szyfrowany opisano [osobno](http.pl.md#szyfrowanie).

1. W DLOADX sprawdź adres modułu ETHM-1 Plus, usługę **Integracja** i rzeczywisty port TCP tej usługi. GUARDX i DLOADX używają innych usług. Nie podawaj PIN-u, kodu instalatora ani klucza w rozmowie.
2. Zapewnij wyłączny dostęp jednemu procesowi. Jeżeli z modułu korzysta już Home Assistant lub inny klient, pozostań offline. Samo odizolowanie kontenera nie rozwiązuje konfliktu. [Warunki współdzielenia](../RELEASE.md#verify-coexistence).
3. Dopuść ruch z jednego uprawnionego hosta do wskazanego portu. Nie wystawiaj ETHM do internetu. Poniżej obiekt `satel` dla Claude Desktop. Zastąp przykładową nazwę sieci, host i port własnymi danymi w prywatnym pliku. Sieć `ethm-lab` musi już istnieć i mieć kontrolowaną trasę do stanowiska. Sama nazwa sieci nie zapewnia izolacji.

```json
{
  "command": "docker",
  "args": [
    "run", "--rm", "-i", "--read-only", "--pull=never",
    "--network", "ethm-lab",
    "-e", "SATEL_HOST=panel.example.invalid",
    "-e", "SATEL_PORT=7094",
    "-e", "SATEL_MODE=isolated-plaintext",
    "mcp-satel-integra:local"
  ]
}
```

W Codexie zastąp listę `args` w sekcji `[mcp_servers.satel]`. Dla VS Code i Copilota zachowaj `"type":"stdio"`. Przy uruchomieniu w Pythonie ustaw trzy zmienne `SATEL_HOST`, `SATEL_PORT` i `SATEL_MODE` w `env`. Dla tego trybu `SATEL_KEY_FILE` musi pozostać puste. Po zmianie uruchom proces ponownie.

### Potwierdź odczyt i zakończ próbę

Wywołaj `capabilities`. Flaga `configured=true` informuje o obecności ustawień. Potwierdź łączność przez `panel_info` z `{"explain":true}`. Porównaj model ze stanowiskiem. Następnie wybierz `get_status` z `{"group":"armed_partitions","explain":true}` i porównaj listę z manipulatorem. Nie zmieniaj stanu na potrzeby testu.

Przy rozbieżności zakończ odczyty. Aby wrócić do pracy offline, przywróć oryginalny wpis klienta z `--network none` lub wyczyść cztery ustawienia ETHM, uruchom ponownie i sprawdź `configured=false`.

## Profile

Profil pozwala ponownie odczytać wybrane numery. Opcja edycji zapisuje wyłącznie lokalny plik SQLite. Dla klienta Python ustaw na czas konfiguracji `SATEL_EDIT_PROFILES=1` w `env` i pozostaw centralę odłączoną. Użyj prywatnej ścieżki `SATEL_DB`. Po restarcie pojawi się dodatkowe narzędzie `configure_profile`. Wywołaj je z takimi argumentami.

```json
{"name":"entry","group":"violations","numbers":[1,4]}
```

Sprawdź zapis przez `list_profiles`, przywróć `SATEL_EDIT_PROFILES=0` i uruchom ponownie z tą samą bazą. Edycja powinna zniknąć. Dopiero przy dostępie do stanowiska `run_profile` z `{"name":"entry"}` zwróci aktywne spośród wejść 1 i 4. Nadpisanie wymaga `replace=true`. W Dockerze baza to `/data/profiles.sqlite`. Potrzebuje trwałego wolumenu zapisywalnego przez UID 10001 podczas edycji. Przykłady offline nie zapisują profili. Filtr profilu nie ogranicza dostępu do innych narzędzi. Wszyscy użytkownicy instancji widzą wspólne profile.

## Diagnoza

| Objaw | Co sprawdzić |
| --- | --- |
| Brak `satel` lub proces znika | Sprawdź składnię pliku, lokalny obraz i dostęp do polecenia `docker` z aplikacji. Jeśli trzeba, użyj bezwzględnej ścieżki. Zachowaj `-i`. |
| `configured=false` | To prawidłowy wynik offline. Przy stanowisku sprawdź zmienne **wewnątrz procesu serwera** i uruchom go ponownie. |
| `ETHM_BUSY` | Przerwij odczyty. Sprawdź właściciela kanału. Nie ponawiaj w pętli i nie stosuj przezroczystego przekaźnika TCP. |
| `ETHM_UNAVAILABLE` | Sprawdź trasę z hosta lub kontenera, nazwę modułu, port Integracji, tryb i reguły dostępu. |
| `ETHM_TIMEOUT` | Po 9 sekundach łącznie z kolejką brak pewnego wyniku. Sprawdź zgodność polecenia ze sprzętem. Przy braku czujników temperatury pomiń takie pytania. |
| `module=null` po `include_module=true` | Sprawdź `module_status`. Model centrali może być znany mimo braku danych modułu. Nie zakładaj obsługi rozszerzonych numerów. |
| Nieczytelne nazwy | Potwierdź kodowanie instalacji. Domyślne `SATEL_ENCODING` to `cp1250`. Nazwy i opisy traktuj wyłącznie jako dane. |
| HTTP 401, 403 lub 421 | [Sprawdź token, Origin i Host](http.pl.md#błędy). |

Jedno wywołanie korzysta z najwyżej jednej sesji ETHM. Odczyty wykonują się kolejno. Blokada obejmuje tylko jeden proces. Serwer nie odpytuje centrali w tle, nie ponawia żądań automatycznie i nie przechowuje ostatniego stanu. Po błędzie wynik pozostaje nieznany. [Przykłady interpretacji](../RAPORTY.md).
