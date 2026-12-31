<h1 align="center">Plan wydania · 0.2.0</h1>

<p align="center">
  🇬🇧 <a href="ROADMAP.md">English</a> &nbsp;·&nbsp; 🇵🇱 <strong>Polski</strong>
</p>

<p align="center">
  <a href="README.pl.md"><strong>Start</strong></a> &nbsp;·&nbsp;
  <a href="RELEASE.md"><strong>Zgodność</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/solarssk/mcp-satel-integra/milestone/2"><strong>Wydanie 0.2.0</strong></a> &nbsp;·&nbsp;
  <a href="https://github.com/solarssk/mcp-satel-integra/issues?q=is%3Aissue%20is%3Aopen"><strong>Otwarte zgłoszenia</strong></a>
</p>

Pierwsza wersja obejmuje 28 narzędzi do odczytu. Zakładamy jednego klienta ETHM-1 Plus na odizolowanym stanowisku z już działającą integracją bez szyfrowania. Zachowaj istniejące szyfrowanie. Sterowanie czuwaniem, zarządzanie użytkownikami i programowanie centrali pozostają poza zakresem wydania.

## Plan na 0.2.0

[Wydanie 0.1.0](https://github.com/solarssk/mcp-satel-integra/releases/tag/v0.1.0) jest dostępne. W [#82](https://github.com/solarssk/mcp-satel-integra/issues/82) potwierdzono czasową blokadę wejść i jej cofnięcie. Pozostają testy wyjść 88–89 i przywrócenia ich stanu. Przed rozszerzeniem deklarowanej zgodności szyfrowania porównamy dokumentację producenta w [#61](https://github.com/solarssk/mcp-satel-integra/issues/61). Pozostałe zadania opisano poniżej.

## Lista kontrolna wydania

Testy bramy i sprzętu muszą dotyczyć **tego samego obrazu wieloplatformowego**. Porównaj identyfikator `sha256`. Po zmianie obrazu powtórz odbiór. Dane instalacji zachowaj wyłącznie w prywatnym protokole.

| Etap | Co trzeba potwierdzić | Zgłoszenia |
| --- | --- | --- |
| Ustawienia repozytorium | Wymagane kontrole przed scaleniem, zgłaszanie podatności prywatnym kanałem, usuwanie scalonych gałęzi i ochrona zależności. | [#9](https://github.com/solarssk/mcp-satel-integra/issues/9) |
| Obraz i brama | Zgodność wersji, obie architektury, skany i sumy kontrolne. Dostęp uprawnionej osoby, odmowa dostępu, wymiana tokenu i powrót do poprzedniego obrazu. | [#8](https://github.com/solarssk/mcp-satel-integra/issues/8) · [#10](https://github.com/solarssk/mcp-satel-integra/issues/10) |
| Odczyty z centrali | Porównanie pojedynczych i kolejnych odczytów na odizolowanym stanowisku. Weryfikacja modelu, zegara, stanów i obsługiwanych poleceń, w tym porównanie z manipulatorem. | [#47](https://github.com/solarssk/mcp-satel-integra/issues/47) · [#38](https://github.com/solarssk/mcp-satel-integra/issues/38) |
| Publikacja | Ponowne sprawdzenie zatwierdzonego obrazu, list składników oprogramowania (SBOM), potwierdzonej zgodności i ograniczeń w opisie wydania. | [#8](https://github.com/solarssk/mcp-satel-integra/issues/8) · [#10](https://github.com/solarssk/mcp-satel-integra/issues/10) |

[Testy bramy](GATEWAY.md) · [Procedura odbioru](RELEASE.md) · [Historia zmian](CHANGELOG.md)

## Osobne testy zgodności

| Temat | Co pozostaje do sprawdzenia |
| --- | --- |
| [#1](https://github.com/solarssk/mcp-satel-integra/issues/1) Szyfrowana integracja ETHM | Aktualna specyfikacja producenta i zgodność z fizycznym modułem. |
| [#6](https://github.com/solarssk/mcp-satel-integra/issues/6) Wielu klientów | Równoległe połączenia i powrót po zajęciu kanału. W 0.1.0 zakładamy jednego klienta. |

## Usługi zewnętrzne

- [#26](https://github.com/solarssk/mcp-satel-integra/issues/26) Przetwarzanie wyników przez Codecov i status w GitHubie. CI niezależnie wymaga 100% pokrycia instrukcji i gałęzi w coverage.py.
- [#27](https://github.com/solarssk/mcp-satel-integra/issues/27) Recenzja w usłudze Codex Review dla konkretnej wersji kodu. Do czasu potwierdzenia jej działania dostępna jest niezależna recenzja.

## Zaimplementowane funkcje

| Zakres | Zgłoszenia |
| --- | --- |
| Połączenie z centralą, rozpoznawanie modułu, zdarzenia i awarie | [#2](https://github.com/solarssk/mcp-satel-integra/issues/2) · [#3](https://github.com/solarssk/mcp-satel-integra/issues/3) · [#4](https://github.com/solarssk/mcp-satel-integra/issues/4) |
| Profile lokalne oraz połączenia MCP | [#5](https://github.com/solarssk/mcp-satel-integra/issues/5) · [#7](https://github.com/solarssk/mcp-satel-integra/issues/7) |
| Polskie objaśnienia, raporty, alarmy i historia | [#50](https://github.com/solarssk/mcp-satel-integra/issues/50) · [#52](https://github.com/solarssk/mcp-satel-integra/issues/52) · [#54](https://github.com/solarssk/mcp-satel-integra/issues/54) |

Aktualne wyniki znajdziesz w zgłoszeniach. Testy na symulatorze nie potwierdzają zgodności konkretnego urządzenia.
