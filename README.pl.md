# ![SATEL INTEGRA MCP Server](docs/assets/satel-integra.webp)

**Polski** · [English](README.md) · [Konfiguracja](docs/setup.pl.md) · [27 narzędzi](docs/tools.pl.md) · [Jak czytać raporty](RAPORTY.md)

[![CI](https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml/badge.svg)](https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Docker](https://img.shields.io/badge/Docker-local_build-2496ED)](Dockerfile)

**Które strefy czuwają? Czy alarm na wejściu 7 nadal trwa? Co oznacza kod 401?** Możesz zadać te pytania po polsku w aplikacji obsługującej MCP. Serwer odczytuje dane z centrali SATEL INTEGRA przez ETHM-1 Plus. Słownik kodów działa też bez sprzętu.

**Wersja 0.1.0 jest w przygotowaniu.** Dostęp do centrali pozostaje domyślnie wyłączony. Serwer nie uzbraja, nie rozbraja, nie steruje wyjściami i nie kasuje pamięci. Nie zastępuje monitoringu alarmowego. Zobacz [zakres weryfikacji sprzętu](RELEASE.md).

## Pierwszy odczyt bez centrali

Potrzebujesz Gita, uruchomionego Dockera z kontenerami Linux i terminala Bash lub Zsh. Budowanie obrazu wymaga internetu. Sam test działa bez sieci, konta AI i kluczy API. Masz już repozytorium? Zacznij w jego katalogu od `docker build`.

```sh
git clone https://github.com/solarssk/mcp-satel-integra.git
cd mcp-satel-integra
docker build -t mcp-satel-integra:local .
docker run --rm --network none --read-only -i --entrypoint python mcp-satel-integra:local - < examples/first_read.py
```

[Przykładowy klient](examples/first_read.py) uruchamia serwer, pobiera listę narzędzi, sprawdza jego możliwości i pyta o kod zdarzenia. W wyniku znajdź te wiersze.

```text
tools=27
groups=32
configured=false
panel_writes=false
profile_edit=false
401 restore=false  Użytkownik wyłączył czuwanie
401 restore=true  Użytkownik włączył czuwanie
```

`configured=false` to oczekiwany wynik. Dwie ostatnie linie pokazują dwa znaczenia tego samego kodu. Dopiero bit `restore` pozwala wybrać właściwe. Ten test niczego nie odczytał z Twojej instalacji.

## Jak zadać pytanie w aplikacji

1. Wybierz [Codex](examples/codex.toml), [Claude Desktop](examples/claude_desktop_config.json) albo [VS Code i GitHub Copilot](docs/setup.pl.md#vs-code-i-github-copilot). [Instrukcja krok po kroku](docs/setup.pl.md) pokazuje, gdzie dodać wpis `satel`. Zachowaj pozostałe serwery.
2. Uruchom ponownie klienta lub odśwież jego narzędzia. W nowej rozmowie wybierz serwer `satel` i wpisz poniższe pytanie.

> Użyj SATEL. Wyjaśnij oba warianty zdarzenia 401 bez łączenia się z centralą. Czy z samego kodu wiadomo, czy strefa teraz czuwa?

3. Sprawdź propozycję wywołania `explain_code` z `{"domain":"event","code":401}`. Zaakceptuj ją w kliencie, jeśli o to poprosi. Odpowiedź powinna rozróżnić oba warianty i wskazać, że stan bieżący wymaga osobnego odczytu.

**Jak to działa?** Aplikacja AI jest klientem. MCP to sposób, w jaki klient znajduje narzędzia i wywołuje je z argumentami. Serwer zwraca dane, a asystent opisuje wynik. Docker uruchamia serwer na żądanie. W lokalnym przykładzie nie musisz otwierać portu, uruchamiać Home Assistanta ani pisać JSON-u w rozmowie.

## Co sprawdzić dalej

| Chcę… | Gdzie zacząć |
| --- | --- |
| Wyszukać kod, skonfigurować klienta albo użyć Pythona bez Dockera | [Ustawienia i pierwszy test](docs/setup.pl.md) |
| Połączyć jedną centralę na odizolowanym stanowisku | [Przygotowanie ETHM-1 Plus](docs/setup.pl.md#ethm) |
| Zapytać o czuwanie, historię, awarie lub pomiary | [Przykłady rozmów](RAPORTY.md) i [argumenty narzędzi](docs/tools.pl.md) |
| Korzystać z SATEL-a w ChatGPT | [Dodanie serwera i pierwsza rozmowa](docs/http.pl.md#chatgpt) |
| Udostępnić serwer przez prywatną bramę | [Streamable HTTP i token](docs/http.pl.md) |
| Rozwiązać problem z połączeniem | [Diagnostyka](docs/setup.pl.md#diagnoza) |

> [!IMPORTANT]
> Jeżeli kanał integracji zajmuje już np. Home Assistant, pozostań przy przykładzie bez sprzętu. Nie uruchamiaj drugiego klienta ETHM. Nie wyłączaj szyfrowania. Zanim udostępnisz odczyty, sprawdź, kto widzi wyniki narzędzi i gdzie klient AI przechowuje treść rozmów.

[Protokół](PROTOCOL.md) · [Zasady bezpieczeństwa](SECURITY.md) · [Plan prac](ROADMAP.md) · [Zmiany](CHANGELOG.md) · [Rozwój i testy](CONTRIBUTING.md) · [Licencja MIT](LICENSE)
