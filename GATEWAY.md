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

The offline fixture does not exercise Cloudflare Access, Code Mode or a physical panel.
Use a dedicated staging instance and test identities. Leave profile editing disabled.
Use the verified staging image digest described in [RELEASE.md](RELEASE.md),
not an independently rebuilt or floating image. Record only non-sensitive results.

1. With panel access disabled, connect a server-side client directly over the private
   network. Initialize MCP, list tools and call capabilities. Expect 27 read-only
   tools and panel_writes=false. Call explain_code locally with domain=event
   and code=401. Verify the two variants work with panel access disabled.
2. Configure the gateway as described in [the private HTTP guide](docs/http.md). Restrict the portal
   to the test group. Keep the upstream bearer credential on the gateway.
3. With an excluded identity, confirm denial before any upstream invocation.
   With an allowed identity, discover capabilities through Code Mode and compare the
   result with the direct call. Code Mode can present a different discovery interface.
4. After the identity checks pass, and only on an isolated bench with an existing
   verified plaintext configuration and no competing client, temporarily enable just
   `panel_info` and `get_status` in addition to `capabilities` for the restricted
   test group. Refresh discovery if needed. Compare sequential calls to
   `panel_info` and `get_status` (armed_partitions) through both routes with
   the keypad. Stop on Busy. Treat any failed read as unknown. Encrypted hardware
   interoperability is a separate follow-up; never change existing encryption.
5. Revoke the two temporary tool grants and remove test access even if the bench
   test fails or is interrupted. Record the revision, deployed index digest, transport, firmware versions
   and pass/fail outcomes in a private acceptance record. Keep installation
   details, credentials, hostnames, raw payloads, alarm states and user
   identities out of public issues and logs.

## Staging rotation and rollback

With ETHM disabled, pause test gateway access and record the current verified
index digest. Replace the mounted synthetic token, recreate the service and
confirm the previous token is rejected. Update only the staging upstream
credential and verify native synchronization and allowed Code Mode discovery.
Keep access paused if either fails. Before resuming, verify excluded access is
still denied.

Recreate the same staging service using the preceding verified digest, keeping
profile editing and ETHM disabled and retaining the rotated token. Check both
direct and gateway discovery and verify the image digest. Restore the intended
candidate and repeat the checks. Remove temporary staging credentials, grants,
server and network resources when done. Do not treat either registry publication
or a successful upstream sync alone as deployed acceptance.
