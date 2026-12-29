<h1 align="center">Private MCP gateway over HTTP</h1>

<p align="center">
  🇬🇧 <strong>English</strong> &nbsp;·&nbsp; 🇵🇱 <a href="http.pl.md">Polski</a>
</p>

<p align="center">
  <a href="../README.md">Home</a> &nbsp;·&nbsp;
  <a href="setup.md">Setup</a> &nbsp;·&nbsp;
  <a href="tools.md">Tools</a> &nbsp;·&nbsp;
  <a href="recipes.md">Reports</a> &nbsp;·&nbsp;
  <strong>Gateway</strong>
</p>

Choose this path when your application connects to a URL. For a local dictionary use [STDIO](setup.md). Both offer the same tools.

**Access boundary.** Everyone holding this instance's token can read all the data it offers. Use a separate instance for each trust boundary. Reports can reveal occupancy, room names and event history. Check permissions and retention at the AI client too.

## 1. Prepare the network and token

Use a fresh checkout, Linux with standard rootful Docker without user namespace remapping, Docker Compose, OpenSSL and Bash. Run commands in the repository root in a separate Compose project with no existing `satel` service. Check for unexpected settings from the shell or `.env`.

[compose.yaml](../compose.yaml) expects an external network named `hub`. Inspect it with `docker network inspect hub`. If absent, use `docker network create --internal hub` for this offline test. Only use a network with trusted workloads. The gateway must be able to reach it. The service publishes no host ports.

Create a new secret. This subshell refuses to overwrite an existing file. Stop and investigate any error. With UID remapping, adapt file ownership for UID 10001 **inside** the container. Keep the file private.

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

The server reads `/run/secrets/token` and requires at least 32 ASCII characters. Keep the token out of version control, shell history, URLs and prompts.

## 2. Start with panel access disabled

In a dedicated shell, clear the hardware settings for this test. Let the server start before the last command.

```sh
export SATEL_HOST= SATEL_PORT= SATEL_MODE= SATEL_KEY_FILE=
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml up -d --build
docker compose -f compose.yaml ps
docker compose -f compose.yaml exec -T satel python - < examples/check_http.py
```

The [test client](../examples/check_http.py) runs inside the service, checks denial without a token, initializes MCP and calls `tools/list` and `capabilities`. It never prints the token. Look for this output.

```text
unauthenticated=401
tools=28
groups=32
configured=false
panel_writes=false
profile_edit=false
```

This checks the backend only. To stop it, run `docker compose -f compose.yaml stop satel`. Preserve the profiles volume.

## 3. Connect and test the gateway

| Setting | Value |
| --- | --- |
| Transport | Streamable HTTP from a server-side client |
| Private Docker URL | `http://satel:8000/mcp` |
| Host header | `satel:8000` as configured by `MCP_HOSTS` |
| Upstream authentication | `Authorization: Bearer <token>` from the gateway secret store |
| Outside the network | Authenticated HTTPS gateway or a private tunnel with identity checks |

The name `satel` resolves on the private network. Keep that URL internal. Clients requiring OAuth need an OAuth-capable gateway. The server offers neither OAuth nor legacy SSE. Preserve `/mcp`, `Accept`, `Content-Type` and MCP protocol headers. Verify user identity separately from gateway authentication. A trusted adapter must verify the gateway, strip incoming Authorization and inject the dedicated secret. Never send a portal credential to this backend or ETHM.

For Cloudflare MCP Portal, register the protected Streamable HTTP upstream with a dedicated Bearer secret. Limit Access to authorized users. Synchronize tools and expose only `capabilities` first. Test the authorized account and verify denial for an excluded identity. Code Mode changes discovery and invocation at the portal. See [gateway verification](../GATEWAY.md) for private routing and access checks.

Only then consider an [ETHM bench](setup.md#ethm). Pass settings through the Compose environment and recreate the service. An internal network without a route to the bench is for offline use only. Keep other direct clients disconnected from that module.

### Running directly on a host

For a private loopback endpoint with Python, use `MCP_TRANSPORT=streamable-http`, `MCP_HOSTS=127.0.0.1:8000` and `MCP_TOKEN_FILE` pointing at an absolute private file path. `MCP_BIND` defaults to loopback. Run `.venv/bin/python server.py`. Use `http://127.0.0.1:8000/mcp` from a local server-side client with the Bearer header. The supplied HTTP test uses the Compose-specific Host and secret mount.

## ChatGPT

This walkthrough assumes a working gateway that authenticates users and stores the backend secret. Custom MCP access depends on your account and workspace policy. Keep the panel disabled for the first check.

1. In **Plugins**, select **+** and **Add custom MCP server**. In the older workspace interface look for **Apps → Create**. Give the connection a name such as “SATEL test”.
2. Use the complete HTTPS MCP URL provided by your gateway, including its endpoint path. Alternatively select a preconfigured **Secure MCP Tunnel** to the protected service. The Docker URL `http://satel:8000/mcp` is private. Never enter an ETHM address.
3. Select the authentication method offered by your gateway, for example OAuth. If unavailable, check the gateway setup. Keep authentication enabled. Review the risk warning and discovered tools, then install the connection for yourself.
4. In a new conversation type `@`, select the connection and request `capabilities`. Verify `configured=false`. Once `explain_code` is available, ask about event 401. After changing tool exposure, use **Refresh** and review permissions again.

[Connection and testing](https://developers.openai.com/plugins/deploy/connect-chatgpt) · [Access and management](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

## Encryption

Gateway credentials and ETHM encryption are independent. **Encrypted ETHM is experimental.** Synthetic tests do not establish physical compatibility. On an already encrypted bench, set `SATEL_HOST` and `SATEL_PORT` and save the ETHM integration key in `secrets/ethm_key` readable by UID 10001. Use 1–12 printable ASCII bytes with optional trailing LF or CRLF. A spaces-only key is invalid. Never use a PIN or gateway token.

```sh
docker compose -f compose.yaml -f compose.encrypted.yaml up -d --build
```

The overlay sets `SATEL_MODE=encrypted` and `SATEL_KEY_FILE=/run/secrets/ethm_key`. A missing key or rejected packet fails the request without switching to plaintext. Verify with `panel_info` on the bench only.

## Errors

| Result | Next check |
| --- | --- |
| Local connection refused | Check `docker compose ps` and UID 10001 read access. After startup, repeat only the local test. |
| HTTP 401 | Expected on the first unauthenticated probe. For a real request check the Bearer header and current token. |
| HTTP 403 | The server rejects browser `Origin` headers. Use a server-side client. A gateway policy may also deny access. |
| HTTP 421 | Compare `Host` including the port against `MCP_HOSTS`. List exact hosts separated by commas without wildcards. |
| Local check passes, gateway cannot connect | Verify DNS and routing from every eligible tunnel connector, TLS and the `/mcp` path. |

**Rotation.** Pause traffic, replace the file privately, retain UID 10001 read access and recreate the service with `up -d --force-recreate` using the same Compose files. Update the gateway secret. Check denial for the old token and `capabilities` with the new one before restoring traffic. See [upgrades and rollback](../CONTRIBUTING.md#container-verification-and-rollback).
