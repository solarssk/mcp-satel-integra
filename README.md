# ![SATEL INTEGRA MCP Server](docs/assets/satel-integra.webp)

**[Instrukcja po polsku](README.pl.md)** · **English** · [Setup](docs/setup.md) · [27 tools](docs/tools.md) · [How to read reports](docs/recipes.md)

[![CI](https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml/badge.svg)](https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Docker](https://img.shields.io/badge/Docker-local_build-2496ED)](Dockerfile)

**Which partitions are armed? Is zone 7 still in alarm? What does event 401 mean?** Ask in an MCP client. This standalone server reads SATEL INTEGRA data through ETHM-1 Plus. Its Polish code dictionary works without hardware.

**0.1.0 is a preview in development.** Panel access starts disabled. The server cannot arm, disarm, switch outputs or clear memory. Keep your alarm monitoring in place. See [verified scope and remaining hardware checks](RELEASE.md).

## Try a real MCP call without a panel

Use Git, a running Docker engine for Linux containers, and Bash or Zsh. Building the image requires internet access. The demo runs without networking, an AI account or API keys. If you already have the checkout, start at `docker build` in its root.

```sh
git clone https://github.com/solarssk/mcp-satel-integra.git
cd mcp-satel-integra
docker build -t mcp-satel-integra:local .
docker run --rm --network none --read-only -i --entrypoint python mcp-satel-integra:local - < examples/first_read.py
```

The [sample client](examples/first_read.py) starts the server, lists its tools, reads its capabilities and looks up an event code. Look for these lines.

```text
tools=27
groups=32
configured=false
panel_writes=false
profile_edit=false
401 restore=false  Użytkownik wyłączył czuwanie
401 restore=true  Użytkownik włączył czuwanie
```

`configured=false` is expected. The two Polish lines mean “User disarmed” and “User armed”. The `restore` bit selects the meaning for this code. The demo reads no installation data.

## Ask your first question

1. Choose [Codex](examples/codex.toml), [Claude Desktop](examples/claude_desktop_config.json) or [VS Code and GitHub Copilot](docs/setup.md#vs-code-and-github-copilot). Follow the [setup guide](docs/setup.md) to add the `satel` entry alongside your existing servers.
2. Restart the client or refresh its tools. Select `satel` in a new conversation and ask the following question.

> Use SATEL to explain both variants of event 401 offline. Translate the labels into English. Can you tell from the code alone whether the partition is armed now?

3. Check that the proposed call is `explain_code` with `{"domain":"event","code":401}`. Approve it if prompted. Expect two variants and a reminder that the present state requires a separate reading.

**What happens behind the scenes?** Your AI app is the client. MCP lets it discover tools and call them with arguments. The server returns data and the assistant explains it. The client starts a local Docker container on demand. You can ask questions without opening a port, running Home Assistant or writing JSON.

## Choose a task

| I want to… | Start here |
| --- | --- |
| Configure my client, look up codes or run Python without Docker | [Local setup](docs/setup.md) |
| Connect an isolated lab panel | [ETHM-1 Plus checklist](docs/setup.md#ethm) |
| Investigate an alarm, a fault, a log entry or a reading | [Worked examples](docs/recipes.md) and [tool arguments](docs/tools.md) |
| Use SATEL in ChatGPT | [Connect and try a prompt](docs/http.md#chatgpt) |
| Connect a private gateway | [Streamable HTTP and tokens](docs/http.md) |
| Fix a connection problem | [Troubleshooting](docs/setup.md#troubleshooting) |

> [!IMPORTANT]
> If another client such as Home Assistant owns the integration channel, keep using the offline demo. Do not start a second ETHM client. Keep existing encryption enabled. Before sharing panel readings, check who can view tool results and how your AI client stores conversations.

[Protocol](PROTOCOL.md) · [Security](SECURITY.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Development and tests](CONTRIBUTING.md) · [MIT license](LICENSE)
