# Changelog

## [0.1.0]

First read-only preview of the SATEL INTEGRA MCP server for explicitly selected plaintext
on an already isolated network. Scoped hardware and gateway staging validation
must be recorded before stable publication. Encrypted hardware remains experimental.

### ✨ Added

- [English](README.md) and [Polish](README.pl.md) setup guides, offline and HTTP examples,
  client configurations and a reference for all 27 read-only tools.

- Trace zone assignments, read current and stored alarm indicators separately,
  group basic faults and narrow the event log to a specific zone or output.
  Filter by local minutes and count distinct event variants on each page.
- Check reported IDs against model limits before returning multi-group reports.
- Resolve active device functions, combine each selected resource with its
  current and historical indicators, compare status baselines and read
  known sensor measurements in bounded batches.

- Seven report tools for inventory, partition options, filtered event history,
  status selection, diagnostics, changed-data indicators and offline Polish search.
- Capability checks and typed current and stored trouble reports for blocks 6–8.
- Polish [operator guide](RAPORTY.md) with synthetic examples.

- Offline Polish code lookup and opt-in reading explanations for inventory,
  events, devices, status groups, system flags and trouble blocks.
- Single-resource reads for bus devices, zone and partition assignments and output duration.

- Read-only ETHM integration for panel inventory, zones, partitions, outputs,
  doors, device labels, event history and selected trouble flags.
- Additional documented zone/partition report groups and historical trouble blocks 1–5.
  Historical numeric CME codes are separated from fault flags.
- Typed read-only RTC/basic status, compatible zone temperature and output power reports.
  Undetermined values are distinct from transport errors.
- Experimental encrypted transport, secret-file configuration and extended-resource
  capability checks; physical encrypted compatibility is not claimed.
- STDIO and authenticated Streamable HTTP, with local report profiles and
  Docker Compose examples for private gateways.
- Synthetic protocol, MCP, gateway and container tests on both supported
  architectures, including all read-only tools over plaintext and encrypted loopback peers.
- Release candidates with vulnerability scanning, CycloneDX SBOMs and
  digest verification before GHCR publication.
- Immutable staging image candidates from verified main pushes for deployment and
  rollback checks, with explicit promotion of the accepted index digest after fresh checks.

### 🛠️ Fixed

- Report fixed, privacy-preserving MCP diagnostics for busy, timeout and
  unavailable reads rather than masking these expected failures as generic errors.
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
- Pin the Python base image to a verified multi-platform digest; track updates
  with Dependabot.

### 📋 Adopter action

- Consult the [compatibility and staging checklist](RELEASE.md) before enabling
  panel access. Verify plaintext responses, supported firmware and connectivity on an
  isolated bench using the existing integration settings. Never disable encryption
  to use this server. Keep the existing ETHM client's access available.
- Use the published image digest and the private gateway configuration. See
  [HTTP guide](docs/http.md) for setup and credential rotation and [Contributing](CONTRIBUTING.md) for rollback.
