# Gateway verification

<p align="center">
  <a href="README.md"><strong>Home</strong></a> &nbsp;·&nbsp;
  <a href="ROADMAP.md"><strong>Release plan</strong></a> &nbsp;·&nbsp;
  <a href="RELEASE.md"><strong>Compatibility</strong></a> &nbsp;·&nbsp;
  <a href="PROTOCOL.md"><strong>Protocol</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

## Offline contract

From a clean checkout with Python 3.14 and the dependencies in requirements.txt, run:

    python -m unittest -v test_gateway

The test starts the Streamable HTTP app in memory. An HTTPX transport models the gateway.
It uses independent random credentials, forwards only content negotiation and protocol
headers, and authenticates separately to the upstream. The ETHM connection is mocked.

| Check | Expected result |
| --- | --- |
| Missing or restricted portal identity | Denied before any ETHM connection |
| Portal credential sent directly to the server | HTTP 401 |
| Browser Origin or unexpected upstream Host | HTTP 403 or 421 respectively |
| Direct and proxied discovery | Identical tools and schemas, no panel access |
| Synthetic armed partitions | Both routes report IDs 1 and 10 |
| Mandatory read: Busy, result frame, interrupted reply, offline or timeout | MCP tool error without a status payload or private endpoint |
| Optional module request fails after successful inventory | Inventory remains valid; module is null and module_status explains the optional failure |
| RTC, zone temperature and output power | Direct and proxied readings match; explicitly undetermined measurements are null |
| Additional status and historical trouble blocks | Direct and proxied results match using synthetic replies |

## Cloudflare private-origin preflight

Cloudflare MCP Portal supports a separate upstream Bearer credential. Register
the Streamable HTTP endpoint with that credential, independently of portal
user authentication. Use an authenticated TLS origin for normal deployments.
For a private tunnel, select an origin address reachable from every eligible
tunnel connector; a Docker bridge address reachable on only one host is not
a reliable multi-connector origin. Scope the Gateway network allow rule to
the MCP Portal on-ramp and the exact private destination and port, then deny
other remote access to the origin. Do not publish an internet-facing port or
relax the backend's Host, Origin or bearer checks.

Synchronize the server before attaching it to a portal. Expect status
`ready` and 27 read-only tools with profile editing disabled. In the
restricted staging portal, expose only `capabilities` first. For a static
Bearer upstream, set `on_behalf=false` on its portal entry. Set
`default_disabled=true` and explicitly enable just that one tool. Check
the Access policies for both the portal and its MCP server destination.
Use a fresh session after policy changes. Count the upstream tools separately
from the portal management tools. Confirm that a permitted identity can invoke
the operation and an excluded identity cannot initialize a session. Refresh or
reconnect the MCP client if its existing session does not discover newly
authorized tools. A successful upstream synchronization is not evidence
that the current client's Code Mode invocation or excluded-identity test
has passed.

See [issue #7](https://github.com/solarssk/mcp-satel-integra/issues/7) and
[issue #10](https://github.com/solarssk/mcp-satel-integra/issues/10) for
earlier deployed acceptance. A hardware-disabled eight-tool candidate passed
native synchronization, independent standard MCP and Code Mode calls,
excluded-identity denial and credential rotation. Two distinct verified
candidate digests also passed rollback and restoration. The current 27-tool
candidate must repeat these checks before release. Earlier acceptance does not
establish hardware interoperability or accept a different digest.

## Staging acceptance

Use the verified [staging image](RELEASE.md#deploy-the-staging-candidate) and
dedicated test identities. Keep panel access and profile editing disabled
throughout this section and the rollback check. On failure or interruption,
stop and go straight to [cleanup](#clean-up-staging).

1. Connect a server-side client directly over the private network. Initialize
   MCP, list tools and call `capabilities`. Expect 27 read-only tools with
   `configured=false`, `panel_writes=false` and `profile_edit=false`.
   Call `explain_code` directly for event 401 and confirm both variants.
2. Follow [the gateway connection step](docs/http.md#3-connect-and-test-the-gateway)
   with the service already running. Restrict the portal to the test group
   and expose only `capabilities`. Keep the upstream bearer credential on
   the gateway.
3. With an excluded identity, confirm denial before any upstream invocation.
   With an allowed identity, call `capabilities` through standard MCP and
   Code Mode. Compare both results with the direct call. Code Mode can
   present a different discovery interface.
4. Proceed to [rotation and rollback](#staging-rotation-and-rollback) with
   the same instance and panel access still disabled.

## Staging rotation and rollback

1. Pause ordinary traffic and restrict access to the staging testers. Record
   the current verified index digest. Replace the mounted test token and
   recreate the service with the same release overlay. Check that the old
   token fails. Update only the staging upstream credential. Verify direct
   discovery, native synchronization, authorized calls through standard MCP
   and Code Mode, and denial for the excluded identity.
2. Recreate the service with the preceding verified digest. Retain the
   rotated token, keep ETHM and profile editing disabled, verify the running
   digest and repeat the direct and portal checks.
3. Restore the original candidate by digest. Repeat the checks, including
   the denied identity. Keep the candidate running for the
   [isolated comparison](RELEASE.md#compare-reads-on-the-bench).

If a check fails, the session is interrupted or no bench is available,
[clean up staging](#clean-up-staging) immediately. Record any unfinished
checks as pending.

## Clean up staging

Always perform these steps at the end of the run, including after failure
or interruption.

1. Revoke temporary tool grants and test identities' access. Confirm that
   test clients can no longer invoke the service.
2. Stop the dedicated staging service and disconnect any reference client.
   Remove temporary credentials, portal entries, services and networks
   created for this test only. Preserve shared infrastructure and existing
   panel settings. Verify the temporary resources are gone.
3. Record the revision, index digest, transport, firmware and outcomes
   privately. Keep credentials, hostnames, raw replies, alarm states and
   user identities out of public issues and logs.
