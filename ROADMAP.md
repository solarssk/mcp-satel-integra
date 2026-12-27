# v0.1.0

First read-only release for ETHM-1 Plus with local STDIO and authenticated Streamable HTTP.
Release requires encrypted connectivity, bench verification, a tested gateway path and scanned images.
Panel administration, user credentials, arming and disarming remain outside this milestone.

## Support encrypted ETHM-1 Plus sessions

`type: feature`

Verify the current SATEL specification and evaluate the maintained Python client.

- [ ] Load integration keys from a mounted secret. Reject invalid keys without plaintext fallback.
- [ ] Exercise successful negotiation, wrong key and reconnect with synthetic fixtures.

## Handle busy frames, fragmented replies and timeouts

`type: bug`

Review the decoder against protocol vectors for classic and Plus firmware.

- [ ] Test split frames, repeated synchronization bytes, malformed escapes and incorrect checksums.
- [ ] Report busy, unsupported and offline separately. Never return an empty alarm list on failure.

## Discover panel and module capabilities

`type: feature`

Read firmware and capacity before requesting extended data.

- [ ] Cover 24, 128 and 256-zone fixture sets including resource 256.
- [ ] Expose firmware, capacity and unsupported operations without revealing credentials.

## Decode trouble flags and event descriptions

`type: feature`

Turn numeric fault positions and log codes into actionable reports.

- [ ] Check restoration events, end markers, year boundaries and Polish labels.
- [ ] Preserve unknown fields explicitly and bound pagination.

## Validate MCP report profiles and configuration limits

`type: feature`

Support named filtered reports and explain how server settings differ from panel programming.

- [ ] Cover duplicates, restart persistence, invalid ranges and read-only deployments.
- [ ] Provide a capability matrix for installer-only operations. Exclude panel writes from this release.

## Verify Home Assistant coexistence on an isolated bench

`type: chore`

Determine permitted simultaneous connections using a non-production panel.

- [ ] Record model and firmware plus behavior with one and two clients.
- [ ] Document single-owner fallback and verify recovery without changing alarm settings.

## Test STDIO and Streamable HTTP through a gateway

`type: chore`

Run the same discovery and read operations locally and through a staging gateway.

- [ ] Test rejected host, origin, absent or invalid token and restricted portal identity.
- [ ] Verify Cloudflare MCP Portal discovery with Code Mode and document credential separation.

## Build and verify the release container

`type: chore`

Prepare linux/amd64 and linux/arm64 candidates from the release commit.

- [ ] Smoke-test both transports as non-root with read-only filesystem and mounted secrets.
- [ ] Scan each exact candidate for HIGH and CRITICAL findings, produce an SBOM and publish verified digests to GHCR only at release.

## Verify playbook Tier 2 controls and branch rules

`type: chore`

Compare effective settings with solarssk/playbook on a real pull request.

- [ ] Verify dependency updates, private reporting, push protection where available and automatic head cleanup.
- [ ] Require observed CI gates on main. Record unavailable controls and confirm issue and PR labels.

## Publish the v0.1.0 onboarding and compatibility guide

`type: docs`

Document local stdio, Docker, HTTP gateway authentication and limitations with synthetic examples.

- [ ] Reproduce setup from a clean checkout, including rollback and secret rotation.
- [ ] Publish tested compatibility, known gaps, release notes and image references when all blockers close.
