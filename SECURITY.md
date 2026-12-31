# Security

<p align="center">
  <a href="README.md"><strong>Home</strong></a> &nbsp;·&nbsp;
  <a href="ROADMAP.md"><strong>Release plan</strong></a> &nbsp;·&nbsp;
  <a href="RELEASE.md"><strong>Compatibility</strong></a> &nbsp;·&nbsp;
  <a href="PROTOCOL.md"><strong>Protocol</strong></a> &nbsp;·&nbsp;
  <a href="GATEWAY.md"><strong>Gateway</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

## Report a security issue

Check [GitHub private reporting](https://github.com/solarssk/mcp-satel-integra/security/advisories/new) first. If the form is unavailable, contact the [maintainer](https://github.com/solarssk) privately to arrange a reporting channel. Wait for a private channel before sharing technical details.

Keep credentials, addresses, alarm states, floor plans, live logs and packet captures out of public issues and pull requests. Use synthetic examples in tests and bug reports.

## Supported scope

Only the development branch receives fixes before the first release. The plaintext adapter is for isolated labs. Keep production encryption enabled.

Keep account reads disabled on shared instances. Use a separate instance and token per authorized operator and a dedicated least-privilege panel account. Grant only required selectors. A users selector reveals two lists of IDs. Keep the panel credential file separate from the ETHM key and MCP token. Disable request tracing. Stop after a rejected credential to avoid repeated failed attempts. EF 01 and 05 latch a process-wide stop for E0–E3. Disable automatic restarts and use a single worker. Confirm the credential and permissions before manually restarting. The stop does not survive process replacement. Do not send credentials or account results to public services.

A bearer token grants read access to all data offered by its instance. Use a separate instance per trust boundary. After suspected disclosure, pause access, [rotate the token](docs/http.md#errors) and verify that the old credential fails before restoring traffic.
