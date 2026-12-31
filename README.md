<h1 align="center"><img src="docs/assets/satel-integra.webp" alt="SATEL INTEGRA MCP Server" width="100%"></h1>

<p align="center">
  🇬🇧 <strong>English</strong> &nbsp;·&nbsp; 🇵🇱 <a href="README.pl.md">Polski</a>
</p>

<p align="center">
  <strong>Ask your assistant which partitions are armed and what triggered an alarm.</strong><br>
  This MCP server reads SATEL INTEGRA panel data through ETHM-1 Plus.<br>
  The Polish event dictionary also works without a panel.
</p>

<p align="center">
  <a href="https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml"><img src="https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://sonarcloud.io/summary/new_code?id=solarssk_mcp-satel-integra"><img src="https://sonarcloud.io/api/project_badges/measure?project=solarssk_mcp-satel-integra&amp;metric=alert_status" alt="SonarQube Quality Gate"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/solarssk/mcp-satel-integra?color=066fd1" alt="MIT license"></a>
  <a href="https://securityscorecards.dev/viewer/?uri=github.com/solarssk/mcp-satel-integra"><img src="https://api.securityscorecards.dev/projects/github.com/solarssk/mcp-satel-integra/badge" alt="OpenSSF Scorecard"></a>
  <a href="https://github.com/solarssk/mcp-satel-integra/pkgs/container/mcp-satel-integra"><img src="https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&amp;logoColor=white" alt="Docker · amd64 / arm64"></a>
</p>

<p align="center">
  <a href="#-quick-start"><strong>Start</strong></a> &nbsp;·&nbsp;
  <a href="#-configuration"><strong>Clients</strong></a> &nbsp;·&nbsp;
  <a href="#-examples"><strong>Examples</strong></a> &nbsp;·&nbsp;
  <a href="#-documentation"><strong>Guides</strong></a>
</p>

> [!NOTE]
> **[Release 0.1.0](https://github.com/solarssk/mcp-satel-integra/releases/tag/v0.1.0)** Panel access starts disabled. [Release plan](ROADMAP.md)

## 🚀 Quick start

Try the server without a panel, AI account or API keys. Use Git, Docker with Linux containers and a Bash or Zsh terminal. Only the checkout and image build need internet access.

```sh
git clone https://github.com/solarssk/mcp-satel-integra.git
cd mcp-satel-integra
docker build -t mcp-satel-integra:local .
docker run --rm --network none --read-only -i \
  --entrypoint python mcp-satel-integra:local - < examples/first_read.py
```

The [sample client](examples/first_read.py) starts the server with networking disabled. It should find **28 tools and 32 status groups**, then look up both meanings of event 401.

<details>
<summary>Expected output with the original Polish labels</summary>

```text
tools=28
groups=32
configured=false
panel_writes=false
profile_edit=false
401 restore=false  Użytkownik wyłączył czuwanie
401 restore=true  Użytkownik włączył czuwanie
```

</details>

`configured=false` confirms that this demo has no panel connection configured. For event 401, `restore=false` means the user disarmed and `restore=true` means the user armed. Neither line describes your installation.

## 🔌 Configuration

Choose where to ask questions. Local applications start the server for you. For ChatGPT, set up a private MCP gateway first.

| Application | Guide | Sample file |
| --- | --- | --- |
| ChatGPT | [Connect through a gateway](docs/http.md#chatgpt) | [Docker Compose](compose.yaml) |
| Codex | [Register the server](docs/setup.md#codex) | [config.toml](examples/codex.toml) |
| Claude Desktop | [Developer settings](docs/setup.md#claude-desktop) | [claude_desktop_config.json](examples/claude_desktop_config.json) |
| VS Code | [Editor profile](docs/setup.md#vs-code-and-github-copilot) | [mcp.json](examples/vscode/mcp.json) |
| GitHub Copilot | [User configuration](docs/setup.md#vs-code-and-github-copilot) | [mcp-config.json](examples/copilot-mcp-config.json) |

You can also [run the server with Python](docs/setup.md#python) without Docker. After setup, refresh the tools in your client and select **satel** in a new conversation.

## 💬 Examples

**First question without a panel**

> Explain both variants of event 401 in English. Can you tell from the code alone whether the partition is armed now?

Expect a call to `explain_code`. A log entry describes a past event. To confirm the current state, read the `armed_partitions` group separately.

**Questions for a [connected test bench](docs/setup.md#ethm)**

| Ask your assistant | Tool |
| --- | --- |
| Which partitions are armed now? List IDs only. | `get_status` |
| Is zone 7 still in alarm or does it appear only in memory? | `get_alarm_report` |
| Which partitions contain zones 3 and 7? Omit labels. | `get_zone_map` |
| Show current power faults separately from stored indications. | `get_fault_report` |

These IDs are fictional. [Read the sample answers](docs/recipes.md) to see how to distinguish a failed read from an empty result.

## 📚 Documentation

- [Installation and troubleshooting](docs/setup.md) covers ETHM setup, profiles and connection errors.
- [Tool reference](docs/tools.md) lists arguments for all 28 tools and explains 32 status groups.
- [Reading reports](docs/recipes.md) covers alarms, history, measurements and comparisons.
- [Private MCP gateway](docs/http.md) covers HTTP, tokens and connecting ChatGPT.

[Local alarm control](docs/control.md) is a separate experimental terminal client. It can change alarm state. The MCP image remains read-only.

## 🔒 Security

- The server provides read-only panel access. It cannot change arming, control outputs or clear memory.
- Use an isolated test bench with a single ETHM client. If Home Assistant owns the channel, use the offline dictionary. Keep encryption enabled.
- Readings can reveal occupancy. Check who can access chat history and review the [security policy](SECURITY.md). Keep independent alarm monitoring in place.

## Development

[Roadmap](ROADMAP.md) · [Hardware compatibility](RELEASE.md) · [Protocol](PROTOCOL.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

## License

[MIT](LICENSE)
