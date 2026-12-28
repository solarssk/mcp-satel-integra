# Release and compatibility

<p align="center">
  <a href="README.md"><strong>Home</strong></a> &nbsp;·&nbsp;
  <a href="ROADMAP.md"><strong>Release plan</strong></a> &nbsp;·&nbsp;
  <a href="PROTOCOL.md"><strong>Protocol</strong></a> &nbsp;·&nbsp;
  <a href="GATEWAY.md"><strong>Gateway</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

## v0.1.0

[Open work by release criterion](ROADMAP.md) · [Staging checks](#deploy-the-staging-candidate) · [Publication](#prepare-a-draft-release)

This is the first planned read-only release. The containers and MCP transports
have synthetic test coverage. Dedicated earlier staging candidates passed deployed
Cloudflare synchronization, standard MCP and Code Mode, excluded-identity denial,
credential rotation and digest rollback with the panel disabled. See issues
[#7](https://github.com/solarssk/mcp-satel-integra/issues/7),
[#8](https://github.com/solarssk/mcp-satel-integra/issues/8) and
[#10](https://github.com/solarssk/mcp-satel-integra/issues/10).
The release covers read-only, explicitly selected plaintext ETHM on an already
isolated network. The encrypted transport remains experimental. Physical encrypted
interoperability is deferred to a later release. Never disable existing
panel encryption to use this server. Repeat staging acceptance on the exact release
candidate. Compatibility is limited to the hardware and operations actually tested.

| Area | Validated in CI | Remaining verification |
| --- | --- | --- |
| Python and containers | Python 3.14; native linux/amd64 and linux/arm64; prior staging host smoke | Exact release candidate deployment verification |
| ETHM integration | Plaintext and encrypted fixtures, wrong/missing keys, fragmented frames, failures and both transport modes through both native images | Confirm read-only plaintext interoperability and decoding on the intended isolated hardware; encrypted hardware is deferred |
| MCP | STDIO, authenticated Streamable HTTP, mocked gateway, rejected requests; all 27 read-only tools exercised end-to-end through both MCP transports and both ETHM modes; prior deployed gateway checks | Repeat deployed gateway and Cloudflare Access/Code Mode checks for the accepted index |
| Simultaneous ETHM clients | Serialized queries within one process; two independent encrypted STDIO clients against a synthetic single-owner TCP peer, including Busy and recovery | Conservative single-owner operation; simultaneous physical clients are not supported until separately verified |
| RTC and telemetry | Synthetic valid, invalid and undetermined readings; checked resource IDs | Verify supported basic clock status; separately verify optional temperature and power hardware before claiming compatibility |
| Status and trouble history | Synthetic report groups, extended masks, historical block lengths and BCD values | Verify supported commands and read-only outcomes against known bench observations |
| Configuration | Named report profiles, read-only by default | Installer programming is outside the release |

See [GATEWAY.md](GATEWAY.md) and [PROTOCOL.md](PROTOCOL.md) for the staging
checks and supported protocol scope. For v0.1.0, record successful basic plaintext
read-only hardware responses, exact-image staging, gateway identity denial,
credential rotation and rollback before publishing. Report optional functions
as unverified when compatible hardware is unavailable; do not imply support for
simultaneous clients or encrypted hardware. Keep actual panel data out of public
release notes.

## Verify coexistence

The synthetic encrypted TCP test (`test_independent_stdio_clients_recover_from_busy`)
checks that two independent MCP processes do not retry a Busy response, that the
first client's pending read is unaffected, and that the second client can read
again after the first connection closes. This deliberately models a single-owner
peer; it does not determine the connection limit of actual ETHM firmware.

Use a non-production panel with the intended firmware and existing integration
settings. Never change those settings for this test. Physical simultaneous-client
verification is a follow-up, not a prerequisite for the single-owner v0.1.0 scope.

1. With only an independent integration client connected, confirm its normal read updates.
2. With the test MCP instance as sole integration client, compare sequential
   panel_info and get_status results to the keypad.
3. On the bench only, restore the other integration client and attempt a single
   MCP read. Record whether the module accepts both or returns Busy. Stop the
   MCP service if the existing client loses connectivity.
4. Verify that the other client resumes its normal updates with MCP stopped.
   Where simultaneous access is unsupported, use one integration client at
   a time. If another client owns the connection, leave direct MCP access disabled.
   An application-specific companion, separate poller or shared connection broker is not shipped.

Keep installation-specific model, module and firmware identifiers, transport,
results and exact candidate identity in a private acceptance record.
A public issue may describe generic synthetic test coverage and outstanding
acceptance criteria only. Never publish installation details or raw replies.

The standalone server has no Home Assistant or other automation-platform dependency.
An application-specific backend is not part of this project. A future generic broker
needs a single upstream owner, explicit authorization, command/response
correlation, change-notification semantics and isolated bench verification;
a transparent TCP relay alone is insufficient.

## Deploy the staging candidate

After Required CI passes on a main push in the upstream repository, the **Publish staging candidate** job
publishes the two scanned images and a verified multi-platform index to GHCR.
Its unique tag is `candidate-<full-commit>-<run-id>-<attempt>`. It never
updates `latest`, a version tag or a GitHub Release. The job summary and
`staging-evidence` artifact contain the index and per-platform digests,
SBOMs and checksums. Registry access may require authentication.

For an isolated staging deployment, set SATEL_IMAGE to the index digest
from that job and use the release Compose overlay, with no ETHM host, port,
mode or key configured. Record the deployed digest. Verify direct and portal
discovery, denied identities, the credential rotation and rollback checklist
in GATEWAY.md, keeping the previous verified image digest available. Only
enable an isolated bench panel when the identity checks pass, using an
already configured integration transport. Never use a staging candidate on a
production alarm. Physical plaintext checks do not authorize any settings changes.

## Prepare a draft release

Bump VERSION and add a matching `## [X.Y.Z]` section to CHANGELOG.md in a
labeled release PR. The release candidate job checks the notes and reloads
both exact image archives after the native tests and Trivy vulnerability gate.
It also tests release orchestration against synthetic registry and GitHub responses.

After the release PR is merged and the scoped plaintext hardware and gateway checks have passed, run
the **CI** workflow manually on upstream **main** with **publish_release**
selected and **accepted_index** set to the exact `sha256:<index-digest>`
recorded in the bench and gateway acceptance results (not a tag or image URL).
The digest must identify the current main revision; if main changes, stage
and accept the new candidate before publishing. Main pushes can publish only
staging candidates; PRs, forks and scheduled checks never publish packages.

The explicit publishing run pulls that exact accepted index for both native
platforms instead of rebuilding. It repeats Required CI, including native
smoke tests and a fresh Trivy vulnerability gate, checks the image archives,
configuration digests, platforms and revision against the remote manifests,
and promotes the accepted index without pushing rebuilt images. It verifies
that the version tag resolves to the same index digest before creating a
draft GitHub Release tied to the checked commit, with fresh SBOMs, per-platform
and index digests, and checksums attached. Review and publish that draft in
GitHub. Retain the prior image digest for rollback.

The version tag must be new. If publishing fails after pushing the version
index, inspect that exact candidate and its digest before resuming the draft;
the workflow deliberately refuses to overwrite an existing version. Inspect
the Actions log before retrying. No deployment happens as part of release CI.

Codecov processing may be unavailable even when uploads succeed. Check the
external result separately from the independently enforced coverage.py threshold.
See issues #26 and #27 for the tracked external service limitations.
