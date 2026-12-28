<h1 align="center">Connect an assistant</h1>

<p align="center">
  🇬🇧 <strong>English</strong> &nbsp;·&nbsp; 🇵🇱 <a href="setup.pl.md">Polski</a>
</p>

<p align="center">
  <a href="../README.md">Home</a> &nbsp;·&nbsp;
  <strong>Setup</strong> &nbsp;·&nbsp;
  <a href="tools.md">Tools</a> &nbsp;·&nbsp;
  <a href="recipes.md">Reports</a> &nbsp;·&nbsp;
  <a href="http.md">Gateway</a>
</p>

| Where will the client run? | Choose |
| --- | --- |
| Local application with Docker | [STDIO with Docker](#docker) |
| Local application with a virtual environment | [STDIO with Python](#python) |
| URL-only client or an authenticated gateway | [Private Streamable HTTP](http.md) |

Over STDIO the application starts a process and exchanges MCP messages on standard input and output. Each application starts its own instance. Try the offline dictionary first. For hardware, add [one ETHM connection](#ethm) only after checking your client.

## Docker

Run the [README demo](../README.md). Check `docker image inspect mcp-satel-integra:local` on the machine that runs the client. A remote workspace may use a different Docker host. Choose **one** option below.

### Codex

Register the server from the terminal. Alternatively, merge the [TOML section](../examples/codex.toml) into `~/.codex/config.toml`. Use a single entry.

```sh
codex mcp add satel -- docker run --rm -i --network none --read-only --pull=never mcp-satel-integra:local
codex mcp list
```

Start a new session and check for `satel`. [Codex MCP settings](https://developers.openai.com/codex/mcp/).

### Claude Desktop

Open **Edit Config** in the developer settings. Merge the `satel` key into `mcpServers` in `claude_desktop_config.json`. For an empty file use the [complete JSON](../examples/claude_desktop_config.json). Save valid JSON, fully quit and restart the app. [Client instructions](https://modelcontextprotocol.io/docs/develop/connect-local-servers).

### VS Code and GitHub Copilot

Pick **one** format based on the file used by your session. The two formats have different root keys.

| Destination | How to add the server |
| --- | --- |
| VS Code profile `mcp.json` or workspace `.vscode/mcp.json` | For editor-managed configuration, open **MCP: Open User Configuration** for the profile. Merge `satel` into `servers` and keep `"type":"stdio"`. [VS Code example](../examples/vscode/mcp.json) |
| `~/.copilot/mcp-config.json` | For Copilot CLI or the **Copilot Global** user configuration in VS Code, merge `satel` into `mcpServers`. [Copilot example](../examples/copilot-mcp-config.json) |

Prefer the native Copilot configuration for new Copilot sessions where offered. Keep private settings outside project repositories. Refresh the session and check for the server in the tool list. [VS Code formats](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) · [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)

### Check the client

> Call only capabilities on satel. Report configured, panel_writes, profile_edit and the group count. Do not query the installation.

Look for three `false` values and 32 groups. Check the tool history to confirm an actual call. Then ask “Find up to five event entries containing the Polish word alarm”. Inspect the codes and variants from `search_catalog`. An empty `{}` from `list_profiles` means there are no saved profiles yet.

Keep `-i` to carry MCP input. Omit `-t`. The options `--network none` and `--pull=never` disable container networking and select the local build. Leave Compose stopped for this setup. Disable the server in the client to stop it. Docker removes the container on exit.

## Python

Use Python 3.14 in Bash or Zsh from the checkout root.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python examples/first_read.py
```

After the test, replace the example paths with absolute paths on your machine. Create an owner-only `private` directory next to `server.py`. Here is a client configuration using `mcpServers`. On Windows use the interpreter at `.venv\Scripts\python.exe` and write each backslash as `\\` in JSON.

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

Running `server.py` by itself can look like a hang. The process is waiting for MCP messages. Use `first_read.py` for a manual test.

## ETHM

**Authorized, isolated test installations only.** The 0.1.0 scope is explicitly selected `isolated-plaintext` where unencrypted integration already exists on an isolated network. Keep existing encryption enabled. See the [experimental encrypted bench path](http.md#encryption).

1. In DLOADX confirm the ETHM-1 Plus address, **Integration** service and its actual TCP port. GUARDX and DLOADX use separate services. Never give the assistant a PIN, installer code or integration key.
2. Allow one process to own the channel. If Home Assistant or another client already uses it, stay offline. Container isolation alone cannot prevent contention. See [coexistence limits](../RELEASE.md#verify-coexistence).
3. Restrict access to one authorized host and the intended port. Keep ETHM off the internet. This is the `satel` object for Claude Desktop. Replace the illustrative network, host and port in your private config. The `ethm-lab` network must already have a restricted route to the test device. A network name alone provides no isolation.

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

For Codex, replace `args` under `[mcp_servers.satel]`. For VS Code and Copilot, keep `"type":"stdio"`. With Python set `SATEL_HOST`, `SATEL_PORT` and `SATEL_MODE` in `env`. Leave `SATEL_KEY_FILE` empty in this mode. Restart the process.

### Verify and disconnect

Ask for `capabilities`. The field `configured=true` means the settings are present. Verify connectivity with `panel_info` and `{"explain":true}`. Confirm the model. Then call `get_status` with `{"group":"armed_partitions","explain":true}` and compare the IDs with the keypad. Leave the state unchanged.

Stop reading on any mismatch. To return to offline mode, restore the original client entry with `--network none` or clear all four ETHM settings, restart and verify `configured=false`.

## Profiles

A profile is a reusable filter. Enabling edits writes to a local SQLite database only. With the Python configuration, set `SATEL_EDIT_PROFILES=1` in `env` on a trusted instance while the panel stays disconnected. Use a private `SATEL_DB` path. Restart and call the additional `configure_profile` tool with the following arguments.

```json
{"name":"entry","group":"violations","numbers":[1,4]}
```

Verify with `list_profiles`, reset `SATEL_EDIT_PROFILES=0`, restart with the same database and check that editing is gone. Once connected to the bench, `run_profile` with `{"name":"entry"}` returns only the active IDs among zones 1 and 4. Overwriting needs `replace=true`. Docker uses `/data/profiles.sqlite`. For persistence, mount a volume at `/data` writable by UID 10001 during editing. The offline Docker examples do not save profiles. All users of the instance share its profiles and can still query other resources.

## Troubleshooting

| Symptom | Next check |
| --- | --- |
| Missing `satel` or immediate exit | Validate the client config, local image and Docker executable path in the application. Use an absolute path if needed. Keep `-i`. |
| `configured=false` | Correct offline. For a bench, check the settings **inside the server process** and restart it. |
| `ETHM_BUSY` | Stop requests and check channel ownership. Avoid automatic retries and transparent TCP relays. |
| `ETHM_UNAVAILABLE` | Check routing from the container or host, module name, Integration port, mode and access rules. |
| `ETHM_TIMEOUT` | The nine-second budget includes queue time. The result is unknown. Verify command support. Skip temperature requests on installations without sensors. |
| `module=null` after `include_module=true` | Inspect `module_status`. A valid panel model can coexist with missing module data. Extended addressing remains unconfirmed. |
| Garbled labels | Verify the installation encoding. `SATEL_ENCODING` defaults to `cp1250`. Treat all labels and descriptions as untrusted data. |
| HTTP 401, 403 or 421 | [Check token, Origin and Host](http.md#errors). |

One tool call uses at most one ETHM session. Reads run sequentially under a process-local lock. There is no background polling, automatic retry or cached status. A failed mandatory read leaves the result unknown. See [worked examples](recipes.md).
