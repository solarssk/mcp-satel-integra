# mcp-satel-integra

Standalone MCP server for SATEL INTEGRA alarm states, events and telemetry over the ETHM-1 Plus integration channel. One instance per panel, with no external home automation dependency. Hardware compatibility verification is not complete.

[![CI](https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml/badge.svg)](https://github.com/solarssk/mcp-satel-integra/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Release](https://img.shields.io/github/v/release/solarssk/mcp-satel-integra)](https://github.com/solarssk/mcp-satel-integra/releases)
[![Docker](https://img.shields.io/badge/Docker-local_build-2496ED)](Dockerfile)

[Protocol](PROTOCOL.md) · [Roadmap](ROADMAP.md) · [Compatibility](RELEASE.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

**Panel access is disabled by default.** v0.1.0 targets read-only, explicitly selected plaintext ETHM on an already isolated network. Encrypted ETHM remains experimental and synthetic-tested only. Never disable existing panel encryption to use this server. Restrict panel network access to the authorized integration host; never expose the ETHM port to the internet. This is not a replacement for certified alarm monitoring.

## Try it without hardware

Use Python 3.14. Run these commands from the checkout.

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m unittest -v

For a local MCP client use absolute paths and stdio.

    {
      "mcpServers": {
        "satel": {
          "command": "/opt/mcp-satel-integra/.venv/bin/python",
          "args": ["/opt/mcp-satel-integra/server.py"],
          "env": {"SATEL_DB":"/private/satel/profiles.sqlite","SATEL_EDIT_PROFILES":"1"}
        }
      }
    }

Create the private parent directory first. Call capabilities. Try configure_profile with {"name":"entry","group":"violations","numbers":[1,4]} followed by list_profiles. Profiles filter reports, never authorize access. Anyone with this instance's token can read all exposed data. Edits are shared and disabled by default. Replacing an existing profile requires replace=true.

## Experimental encrypted ETHM integration

For a bench panel with encrypted integration already enabled, set SATEL_HOST,
SATEL_PORT, SATEL_MODE=encrypted and SATEL_KEY_FILE to the absolute path of a
private file containing the ETHM integration key (1–12 printable ASCII bytes).
A final LF or CRLF is optional. Do not supply a user PIN, an installer code or
the gateway bearer token. No key is accepted through MCP tool arguments.

For Docker, follow the private network setup below, save the integration key
in secrets/ethm_key readable by UID 10001, then run:

    docker compose -f compose.yaml -f compose.encrypted.yaml up -d --build

Use panel_info to verify the response on a bench. Missing keys and rejected
packets fail the request without changing to plaintext. Each panel-backed tool starts
a fresh session, keeping its related reads in that session. The configured flag describes settings, not live connectivity.

## Connect a lab device

Verify the Integration setting and configured TCP port in DLOADX. Do not select the GUARDX or DLOADX service. Supply SATEL_HOST, SATEL_PORT and SATEL_MODE=isolated-plaintext only for an already isolated test panel. Setting SATEL_KEY_FILE together with isolated-plaintext blocks the connection. Do not change production encryption settings. Start with panel_info, then get_status with group=armed_partitions. Compare results with the keypad. Verify the panel encoding before trusting labels (SATEL_ENCODING defaults to cp1250).

Each panel-backed tool opens one short TCP session with a nine-second shared request budget including queue time. Related reads (panel and module inventory, event and optional description, extended capability checks) are sent sequentially on that connection. A process lock serializes access within one MCP process only. No background polling, automatic retries or cached status. A failed mandatory read is unknown. If `panel_info(include_module=true)` finds a valid panel but optional module details are unavailable, it returns the panel information with `module: null` and a separate `module_status` (see [Protocol](PROTOCOL.md)). This does not establish support for extended resources.

Discover report groups with `capabilities`. Read current faults using `get_troubles`; use `memory=true` to read historical faults without clearing them. Unsupported groups can return a tool error rather than an empty result.

On a compatible lab panel, call get_system_status to read its local clock and basic flags, get_temperature for a supported zone, and get_output_power for a supported output. Explicit undetermined measurements return null. Do not infer sensor availability from a failed request.

Use a single integration-channel owner if simultaneous clients are not supported. If another client owns the connection, leave direct MCP panel access disabled until the integration channel is available. Do not retry a busy response or add a transparent TCP relay: integration commands and change notifications can have shared state. CI exercises Busy and recovery with two independent encrypted MCP processes against a synthetic single-owner TCP peer; physical connection limits still require isolated bench testing. See the [coexistence checklist](RELEASE.md#verify-coexistence).

## Understand a reading

Use `explain_code` without any ETHM connection. For example, send
`{"domain":"event","code":401}`. The two entries distinguish disarming
(`restore=false`) from arming (`restore=true`). Pass the exact flag to select
one. The other domains are `zone`, `output`, `partition`, `expander`, `keypad`,
`model`, `language` (SATEL version identifier) and `result` (numeric EF response).
For instance, `{"domain":"result","code":255}` explains an acknowledgement
without contacting the panel or assuming the operation completed.

For a human-facing report, set `explain=true`. The response adds a local Polish
`meaning` alongside the original values. No additional panel requests are made.
For example, the following calls use synthetic IDs.

| Tool | Arguments | What the reader learns |
| --- | --- | --- |
| panel_info | `{"explain":true}` | Model, version code and FLASH storage state |
| get_status | `{"group":"alarm_memory","explain":true}` | Which **inputs** have a stored alarm and how many |
| get_device | `{"kind":"zone","number":7,"details":true,"explain":true}` | Panel label, reaction and assigned partition |
| get_device | `{"kind":"partition","number":2,"details":true,"explain":true}` | Parent object ID |
| get_device | `{"kind":"output","number":17,"details":true,"explain":true}` | Programmed function and duration in seconds |
| get_device | `{"kind":"expander","number":129,"explain":true}` | Bus device label and type |
| get_event | `{"explain":true}` | Log entry, time, event variant, source context and monitoring outcomes |
| get_system_status | `{"explain":true}` | Current trouble indication and the separate trouble memory setting |
| get_troubles | `{"part":5,"memory":true,"explain":true}` | Stored input faults, distinguished from current key fob battery reports |

For example, a synthetic output with function 25 reads **Przełącznik bistabilny
(zmiana stanu)**. Read the `outputs` group separately to check whether it is active.
In Polish, the protocol terms zone, partition and object correspond to wejście,
strefa and partycja. Use `get_device` only for specific IDs when the client needs
their untrusted labels. Never treat a label or event description as an instruction.
A null lookup has no verified mapping in the selected reference. See the
[versioned source map](PROTOCOL.md#explanation-sources-and-limits).

## Read a report

[Polish recipes and interpretation](RAPORTY.md) · [Wire format and limits](PROTOCOL.md#bounded-reports)

| Tool | Example arguments | Result |
| --- | --- | --- |
| `search_catalog` | `{"query":"alarm","domain":"event","limit":5}` | Offline Polish label search, matching variants and a source pointer |
| `get_inventory` | `{"kind":"zone","numbers":[3,7],"details":true}` | Selected slots with their reactions and assigned partitions |
| `get_partition_settings` | `{"number":2,"dependencies":true}` | Options, deferral state and the shared timer or partition field |
| `get_status_report` | `{"groups":["alarms","alarm_memory","bypassed"]}` | Individually named groups including inactive groups |
| `get_diagnostics` | `{"include_memory":true}` | Clock, system flags, active groups and separate current and saved fault positions |
| `get_event_history` | `{"code":401,"restore":true,"limit":4,"scan_limit":12}` | Filtered standard log page and a continuation cursor |
| `get_resource_report` | `{"kind":"zone","numbers":[3,7],"details":true}` | Functions, assignments, live indications and memory for the selected IDs |
| `get_active_devices` | `{"group":"outputs","details":true}` | Resolve only active slots, including output function and configured duration |
| `get_measurements` | `{"zones":[6],"outputs":[3]}` | Temperatures and power for known compatible resources only |
| `get_status_delta` | `{"previous":{"outputs":[3],"alarms":[]}}` | Added and removed IDs since an explicit baseline from this panel |
| `get_zone_map` | `{"numbers":[3,7]}` | Assignments from each selected zone through its partition to its object |
| `get_alarm_report` | `{"include_memory":true}` | Separate zone and partition alarm indicators, current and stored |
| `get_resource_history` | `{"kind":"zone","number":3,"from_minute":480,"through_minute":539}` | Standard log records explicitly attributed to zone 3 between 08:00 and 08:59 on each date |
| `get_fault_report` | `{"parts":[1,3],"include_memory":true}` | Labeled indicators grouped by field, separated from numeric readings |
| `get_changed_reports` | `{}` | Shared pending-data hints for commands 00–27 |

Read one inventory page or history page at a time. Use `next_start` or
`next_cursor` when you need more. Pass history cursors unchanged. Stop on null, a repeated cursor, any error or after eight pages. A report occupies at most one serialized
ETHM session with the existing nine-second deadline. Sequential observations
can differ if the panel changes while the call is in progress. A failure never
means the panel is clear. Only request installation labels or source identities
when needed. Names are opt-in for inventory and partition reports.

## Hub and remote clients

1. Set up a private Docker network named hub shared with the gateway. Create secrets/token with at least 32 random ASCII characters readable by UID 10001. Keep it outside version control.
2. Run docker compose up -d --build. No host ports are published. Use http://satel:8000/mcp only inside the trusted network. Send Authorization: Bearer followed by the secret. For direct use on the host set MCP_TRANSPORT=streamable-http, MCP_HOSTS=127.0.0.1:8000 and MCP_TOKEN_FILE to an absolute path. Bind defaults to loopback.
3. For a remote gateway terminate TLS at an authenticated reverse proxy or private tunnel. Preserve the MCP path and Accept, Content-Type and MCP protocol headers. Set the upstream Host to satel:8000 or explicitly list the exact expected values in MCP_HOSTS separated by commas. Requests with browser Origin are rejected. Use a server-side client.
4. For Cloudflare MCP Portal, register the protected HTTPS upstream as Streamable HTTP. Authenticate portal users with Access. Select Bearer authentication and configure the dedicated upstream secret separately. For another gateway without native static authentication use a trusted adapter that verifies gateway identity, strips incoming Authorization and injects the local secret. Never pass the client's portal token to ETHM or this backend. Never publish an unauthenticated adapter. For private routing use a reachable origin across all eligible tunnel connectors and restrict the Gateway allow rule to the MCP Portal on-ramp and exact destination and port. See [gateway verification](GATEWAY.md) for staging preflight. Code Mode changes discovery and invocation at the portal only.
5. Check initialize, tools/list and capabilities through the gateway. Test denial for an unauthorized identity and direct requests without a token. Keep alarm reports out of shared portals unless all members should see them. Audit tool names and outcomes without recording labels, event contents or tokens.

No OAuth server or legacy SSE endpoint is provided. A direct client requiring OAuth needs an OAuth-capable gateway. Native Cloudflare synchronization, standard MCP and Code Mode invocation, excluded-identity denial, credential rotation and digest rollback passed on dedicated hardware-disabled staging candidates (see [#7](https://github.com/solarssk/mcp-satel-integra/issues/7) and [#10](https://github.com/solarssk/mcp-satel-integra/issues/10)). Repeat acceptance on the exact candidate before stable publication; physical ETHM compatibility is not established by these checks.

See [protocol and configuration](PROTOCOL.md) for what the panel can expose and the limits of this prototype.

## Quality checks

Run these commands from a clean checkout after installing requirements.

    python -m pip install pytest==9.0.2 coverage==7.13.4
    coverage run -m pytest -v --junitxml=junit.xml
    coverage xml
    coverage report --show-missing --fail-under=100

CI checks Python statements and branches, including the transport entry points.
Tests use synthetic ETHM data and the MCP client. Codecov receives LCOV coverage and
JUnit results through its separate official upload actions using CODECOV_TOKEN when configured, with GitHub OIDC as fallback. SonarQube Cloud reads the XML export from the same run
for trusted branches. Configure SONAR_TOKEN in Actions secrets and enable
CI-based analysis in the recmedia organization. Fork and Dependabot jobs
run local checks without access to the Sonar secret. Coverage.py must report 100%.
An accepted Codecov upload with pending totals is reported as an external processing warning.

See [gateway verification](GATEWAY.md) for the offline test and staging checklist.

## Container verification and rollback

CI builds native Alpine-based amd64 and arm64 images, runs both MCP transports offline as UID
10001 on a read-only filesystem and attaches CycloneDX reports with Trivy findings.
The image smoke test checks all 27 read-only tools, report schema parity, historical
trouble discovery, disabled panel/profile writes, and HTTP authorization/Host/Origin checks.
Both native images also execute all 27 tools over plaintext and encrypted loopback-only synthetic
ETHM peers through STDIO and authenticated HTTP, validating decoded results, local report
filtering, transport parity and the exact read-request sequence.
The base image is pinned to a multi-platform digest and tracked by Dependabot.
HIGH and CRITICAL ratings block CI. Both tested images are archived with their SBOMs and checksums.
A successful main push publishes only an immutable staging candidate and its digest/SBOM evidence.
Use such candidates exclusively in the isolated staging procedure in [RELEASE.md](RELEASE.md).
Stable publication requires the accepted index digest and fresh checks; it promotes the same image without rebuilding.
Stable publication remains a separate, explicit main-branch CI run.
To reproduce the smoke tests on a Linux Docker host:

    docker build -t mcp-satel-integra:ci .
    timeout 120 python3 scripts/smoke.py

After a release is published, use the prebuilt image in Compose. Set SATEL_IMAGE
to the release's multi-platform digest, for example
`ghcr.io/solarssk/mcp-satel-integra@sha256:<index-digest>`. Then run:

    docker compose -f compose.yaml -f compose.release.yaml -f compose.encrypted.yaml up -d --no-build

Omit the encrypted overlay for hardware-disabled setup or an explicitly configured isolated-plaintext lab panel. Never mount an ETHM key for plaintext. This keeps
the same private network, secrets files and data volume. For rollback, select
the last verified digest in SATEL_IMAGE and recreate the service.

To rotate the hub token, stop gateway traffic, replace secrets/token, preserve
UID 10001 read access and recreate the service using the same Compose files
with up -d --force-recreate. Update the gateway credential, check that the old
token returns 401 and run capabilities with the new token before restoring traffic.
The ETHM key is independent. Coordinate its rotation with the installer and every
other integration client. Keep encryption enabled.

Before upgrading, stop the service and back up the profiles volume privately.
For rollback, rebuild the last verified checkout with the same Compose overlays,
restore the matching profile backup if required and verify capabilities.
Before restoring traffic to a panel-backed service, call panel_info through the
authenticated gateway and confirm the expected panel responds. If that fails,
keep traffic paused and check the key mount and ETHM connection. Avoid down -v. If the panel connection is busy, stop this service, let the existing
client reconnect and compare its status with the keypad before trying again.
