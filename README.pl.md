<h1 align="center"><img src="docs/assets/satel-integra.webp" alt="SATEL INTEGRA MCP Server" width="100%"></h1>

<p align="center">
  🇬🇧 <a href="README.md">English</a> &nbsp;·&nbsp; 🇵🇱 <strong>Polski</strong>
</p>

<p align="center">
  <strong>Zapytaj asystenta, które strefy czuwają i co wywołało alarm.</strong><br>
  Serwer MCP odczytuje dane z centrali SATEL INTEGRA przez ETHM-1 Plus.<br>
  Słownik zdarzeń działa również bez centrali.
</p>

<p align="center">
  <a href="https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml"><img src="https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=solarssk_mcp-satel-integra"><img src="https://sonarcloud.io/api/project_badges/measure?project=solarssk_mcp-satel-integra&amp;metric=alert_status" alt="SonarQube Quality Gate"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/solarssk/mcp-satel-integra?color=066fd1" alt="Licencja MIT"></a>
  <a href="https://securityscorecards.dev/viewer/?uri=github.com/solarssk/mcp-satel-integra"><img src="https://api.securityscorecards.dev/projects/github.com/solarssk/mcp-satel-integra/badge" alt="OpenSSF Scorecard"></a>
  <a href="https://github.com/solarssk/mcp-satel-integra/pkgs/container/mcp-satel-integra"><img src="https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&amp;logoColor=white" alt="Docker · amd64 / arm64"></a>
</p>

<p align="center">
  <a href="#-szybki-start"><strong>Start</strong></a> &nbsp;·&nbsp;
  <a href="#-konfiguracja"><strong>Aplikacje</strong></a> &nbsp;·&nbsp;
  <a href="#-przykłady"><strong>Przykłady</strong></a> &nbsp;·&nbsp;
  <a href="#-dokumentacja"><strong>Poradniki</strong></a>
</p>

> [!NOTE]
> **[Wydanie 0.1.0](https://github.com/solarssk/mcp-satel-integra/releases/tag/v0.1.0)** Dostęp do centrali jest domyślnie wyłączony. [Plan wydania](ROADMAP.pl.md)

## 🚀 Szybki start

Wypróbuj serwer bez centrali, konta AI i kluczy API. Potrzebujesz Gita, Dockera z kontenerami Linux i terminala Bash lub Zsh. Internet jest potrzebny tylko do pobrania kodu i zbudowania obrazu.

```sh
git clone https://github.com/solarssk/mcp-satel-integra.git
cd mcp-satel-integra
docker build -t mcp-satel-integra:local .
docker run --rm --network none --read-only -i \
  --entrypoint python mcp-satel-integra:local - < examples/first_read.py
```

[Przykładowy klient](examples/first_read.py) uruchomi serwer bez dostępu do sieci. Powinien znaleźć **28 narzędzi i 32 grupy stanów**, a potem wyjaśnić oba znaczenia kodu 401.

```text
tools=28
groups=32
configured=false
panel_writes=false
profile_edit=false
401 restore=false  Użytkownik wyłączył czuwanie
401 restore=true  Użytkownik włączył czuwanie
```

`configured=false` potwierdza, że w tym przykładzie połączenie z centralą jest wyłączone. Znaczenie kodu 401 zależy od wartości `restore`. Żadna z powyższych linii nie opisuje stanu Twojego alarmu.

## 🔌 Konfiguracja

Wybierz aplikację, w której chcesz zadawać pytania. W trybie lokalnym aplikacja sama uruchamia serwer. Jeśli korzystasz z ChatGPT, zacznij od prywatnej bramy MCP.

| Aplikacja | Instrukcja | Plik przykładowy |
| --- | --- | --- |
| ChatGPT | [Połączenie przez bramę](docs/http.pl.md#chatgpt) | [Docker Compose](compose.yaml) |
| Codex | [Dodanie serwera](docs/setup.pl.md#codex) | [config.toml](examples/codex.toml) |
| Claude Desktop | [Ustawienia deweloperskie](docs/setup.pl.md#claude-desktop) | [claude_desktop_config.json](examples/claude_desktop_config.json) |
| VS Code | [Profil edytora](docs/setup.pl.md#vs-code-i-github-copilot) | [mcp.json](examples/vscode/mcp.json) |
| GitHub Copilot | [Konfiguracja użytkownika](docs/setup.pl.md#vs-code-i-github-copilot) | [mcp-config.json](examples/copilot-mcp-config.json) |

Możesz też [uruchomić serwer w Pythonie](docs/setup.pl.md#python) bez Dockera. Po dodaniu serwera odśwież narzędzia w aplikacji i wybierz **satel** w nowej rozmowie.

## 💬 Przykłady

**Pierwsze pytanie bez centrali**

> Wyjaśnij oba warianty zdarzenia 401. Czy z samego kodu wiadomo, czy strefa teraz czuwa?

Asystent powinien użyć `explain_code`. Wpis w historii mówi, co się wydarzyło. Bieżące czuwanie można sprawdzić osobnym odczytem grupy `armed_partitions`.

**Pytania po [podłączeniu stanowiska testowego](docs/setup.pl.md#ethm)**

| Zapytaj asystenta | Narzędzie |
| --- | --- |
| Które strefy teraz czuwają? Podaj tylko numery. | `get_status` |
| Czy alarm na wejściu 7 nadal trwa, czy został tylko w pamięci? | `get_alarm_report` |
| Do jakich stref przypisano wejścia 3 i 7? Pomiń nazwy. | `get_zone_map` |
| Pokaż awarie zasilania oddzielnie od wpisów w pamięci. | `get_fault_report` |

Numery w przykładach są fikcyjne. [Zobacz przykładowe odpowiedzi](RAPORTY.md) i sprawdź, jak odróżnić brak danych od poprawnego odczytu.

## 📚 Dokumentacja

- [Instalacja i diagnostyka](docs/setup.pl.md) opisuje połączenie z ETHM, profile i błędy.
- [Katalog narzędzi](docs/tools.pl.md) zawiera argumenty wszystkich 28 narzędzi i znaczenie 32 grup stanów.
- [Czytanie raportów](RAPORTY.md) wyjaśnia alarmy, historię, pomiary i porównywanie odczytów.
- [Prywatna brama MCP](docs/http.pl.md) opisuje dostęp przez HTTP, tokeny i połączenie z ChatGPT.

[Lokalne sterowanie centralą](docs/control.pl.md) to osobny eksperymentalny program terminalowy. Może zmienić stan alarmu. Obraz MCP pozostaje tylko do odczytu.

## 🔒 Bezpieczeństwo

- Serwer pozwala wyłącznie na odczyt z centrali. Nie steruje czuwaniem ani wyjściami i nie kasuje pamięci.
- Do testów używaj odizolowanego stanowiska z jednym klientem ETHM. Jeśli kanał zajmuje Home Assistant, pozostań przy słowniku offline. Nie wyłączaj szyfrowania.
- Odczyty mogą ujawniać obecność domowników. Sprawdź dostęp do historii rozmów i [zasady bezpieczeństwa](SECURITY.md). Zachowaj niezależny monitoring alarmowy.

## Rozwój projektu

[Plan wydania](ROADMAP.pl.md) · [Zgodność sprzętu](RELEASE.md) · [Protokół](PROTOCOL.md) · [Historia zmian](CHANGELOG.md) · [Współtworzenie](CONTRIBUTING.md)

## Licencja

[MIT](LICENSE)
