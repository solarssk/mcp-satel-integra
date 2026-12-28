# Gateway verification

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
| Busy, result frame, interrupted reply, offline or timeout | MCP tool error without a status payload or private endpoint |

## Staging acceptance

The offline fixture does not exercise Cloudflare Access, Code Mode or a physical panel.
Use a dedicated staging instance and test identities. Leave profile editing disabled.

1. With panel access disabled, connect a server-side client directly over the private
   network. Initialize MCP, list tools and call capabilities. Expect eight read-only
   tools and panel_writes=false.
2. Configure the gateway as described in [the README](README.md). Restrict the portal
   to the test group. Keep the upstream bearer credential on the gateway.
3. With an excluded identity, confirm denial before any upstream invocation.
   With an allowed identity, discover capabilities through Code Mode and compare the
   result with the direct call. Code Mode can present a different discovery interface.
4. Only on an isolated bench with a verified encrypted configuration and no competing
   client, compare sequential panel_info and get_status (armed_partitions) calls
   through both routes with the keypad. Stop on Busy. Treat any failed read as unknown.
5. Remove test access. Record the revision, transport, firmware versions and pass/fail
   outcomes in the acceptance record. Keep credentials, hostnames, raw payloads,
   alarm states and user identities out of public issues and logs.
