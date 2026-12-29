# Changelog

<p align="center">
  <a href="README.md"><strong>Home</strong></a> &nbsp;·&nbsp;
  <a href="ROADMAP.md"><strong>Release plan</strong></a> &nbsp;·&nbsp;
  <a href="RELEASE.md"><strong>Compatibility</strong></a> &nbsp;·&nbsp;
  <a href="PROTOCOL.md"><strong>Protocol</strong></a> &nbsp;·&nbsp;
  <a href="GATEWAY.md"><strong>Gateway</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

## [0.1.0]

Use SATEL INTEGRA from an MCP client over STDIO or authenticated Streamable HTTP. Start with the [offline demo](README.md) or the [Polish guide](README.pl.md). Panel access is disabled by default.

### ✨ Added

- **28 read-only tools** covering 32 status groups, panel information, assignments, partition settings, active devices, alarm indications, trouble blocks and event history. Compare two samples with an explicit baseline.
- **Polish explanations** for codes and supported readings, including event variants. Search the local dictionary without a panel.
- **Reports** with bounded inventory and history pages, filters for local time and resource, current and stored indicators, and optional measurements on compatible devices.
- **Client examples** for Codex, Claude Desktop, VS Code and Copilot. The [gateway guide](docs/http.md) covers ChatGPT, private routing and token rotation. Local report profiles are shared and read-only by default.
- **Linux images** for amd64 and arm64 with per-platform scans, CycloneDX SBOMs and digest checks. Staging and stable publication are separate steps.

### Compatibility

Use one ETHM-1 Plus client on an isolated network with existing plaintext integration. Encrypted ETHM remains experimental. The automated tests use synthetic peers. Simultaneous physical clients and optional measurements require separate verification. See [hardware scope](RELEASE.md) and [protocol coverage](PROTOCOL.md).

### 🛠️ Fixed

- Distinguish a busy channel, an unavailable connection and a timeout without disclosing the endpoint.
- Preserve valid responses and busy errors during socket cleanup. Normalize
  network errors and keep event cursors available when optional text fails.
- Reject conflicting plaintext and encryption settings, including in Compose.
- Preserve successful panel inventory when optional module information is
  unavailable and report a separate diagnostic outcome. Extended operations
  continue to require confirmed module capabilities.
- Keep compound read-only operations within one bounded TCP session and reuse the
  encrypted session handler; close after the tool call without reconnecting.

### 🔒 Security

- Disable panel access by default. Keep panel writes, alarm codes and installer
  programming outside the supported tool set.
- Run the container without root or published host ports, and require a bearer
  token on the HTTP endpoint. Reject untrusted hosts and browser origins.
- Keep credentials in files and require independent authentication at the gateway.
- Pin the Python base image by digest and track updates with Dependabot.

### 📋 Adopter action

- Consult the [compatibility and staging checklist](RELEASE.md) before enabling
  panel access. Verify plaintext responses, supported firmware and connectivity on an
  isolated bench using the existing integration settings. Never disable encryption
  to use this server. Keep the existing ETHM client's access available.
- Use the published image digest and the private gateway configuration. See
  [HTTP guide](docs/http.md) for setup and credential rotation and [Contributing](CONTRIBUTING.md) for rollback.
