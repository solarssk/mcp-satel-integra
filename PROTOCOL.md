# Protocol coverage and configuration boundaries

## Wire format

The integration service exchanges binary TCP frames. Two FE bytes synchronize the receiver. The command and payload precede a big-endian two-byte SATEL checksum. FE 0D ends the frame. Escape any FE inside the body or checksum as FE F0 after calculating the checksum. For example, the basic violation request is FE FE 00 D7 E2 FE 0D. TCP read boundaries do not identify frames. Validate size, command and checksum before interpreting bits.

The pinned `satel-integra` library supplies the checksum and wire constants. Synthetic conformance tests compare requests with its encoder while retaining the bounded, command-matching stream decoder for the full documented read-only command set. This does not require Home Assistant or its monitoring loop.

| MCP operation | Commands (hex) | Interpretation |
|---|---|---|
| panel_info | 7E, optionally 7C | Physical resource limits, panel firmware, optional module version and support for 32-byte masks. Unknown limits are null. Optional module availability is reported separately. |
| get_status | 00–08, 0A–19, 25–2B | One-based IDs, least significant bit first. Extended requests and IDs above 128 require both a 256-resource panel and an extended module. Two extra read requests verify support on the same connection before each such operation. Capacity does not equal configured count |
| get_system_status | 1A | Local wall-clock time encoded in BCD and basic status flags; invalid clock is null, not an inferred date |
| get_temperature | 7D | Celsius from one compatible zone, 0xFFFF is undetermined. A non-temperature zone may return no reply |
| get_output_power | 7B | Watts from one compatible output, 0xFFFF is undetermined |
| get_device | EE | Label and function for one partition, zone, output, timer or object. ID 256 encodes as zero |
| get_troubles | 1B–1F, 20–24 | Current or historical blocks 1–5 according to `memory`. Part 1 names selected system faults; unmapped bit positions remain explicit. Historical block 2 separates its numeric CME codes from bitmap flags |
| get_event | 8C, optionally 8F | Enable describe=true only after verifying 8F support and SATEL_ENCODING on the target firmware. If the optional lookup fails, description is null and the original record and previous cursor remain available. The optional lookup uses the same connection when requested. One record per call. Standard log, newest first. Stop at end=true. Year is modulo four. Do not infer the full date from this field alone |
| configure_profile, list_profiles, run_profile | local SQLite | Only run_profile contacts the panel |

## Additional status and trouble history

The existing group names retain their meanings. Discover the supported report names via `capabilities`; this includes additional zone faults, partition modes and alarm history. Commands 28–2B are firmware-dependent and may reply with a delay. A tool error is unknown, not an empty bitmap. Command 09 is deliberately not duplicated because its arming semantics depend on panel firmware.

`get_troubles(part=1, memory=false)` retains current-fault behavior. Select `memory=true` to read historical faults without clearing them. Parts 2 and 5 have different historical block lengths. Bit numbering is local to the selected block, not a zone ID. For historical part 2, `sim_cme_error` and `sim_cme_error_memory` are numeric BCD codes (zero or nonapplicable, null if invalid); their bytes are excluded from `set_bits`. Parts 6–8 are not exposed because additional module capabilities need hardware verification.

## Optional module information

Each panel-backed MCP tool holds one serialized TCP connection, one encryption
handler when encrypted, and a nine-second overall request budget including queue
time. Compound reads send commands sequentially on that connection; if it closes,
the operation does not reconnect or retry. Socket cleanup is also bounded.
The public SATEL command reference marks module-version queries as firmware-dependent.
A successful panel inventory is not proof that the module supports the optional query.
With `include_module=true`, `panel_info` returns the inventory together with:

| module_status | module |
| --- | --- |
| ok | Decoded module information |
| busy | null; explicit competing-session response |
| timeout | null; the optional request exceeded its budget |
| unavailable | null; connection failed or reply was interrupted |
| invalid_response | null; invalid or rejected protocol response |

These are outcomes of the optional request, not health or capability values.
A mandatory inventory failure still returns an MCP tool error. A missing module
reply never grants extended access; the extended operations still require a
successful positive capability check. Neither explicit Busy nor connection
interruption triggers an automatic retry. An interrupted connection alone does
not prove a competing session.

## Mandatory read diagnostics

Expected transport failures return an MCP tool error (`isError: true`) with a
fixed diagnostic code: `ETHM_BUSY` for an explicit busy response, `ETHM_TIMEOUT`
when the request budget expires, or `ETHM_UNAVAILABLE` for a failed or
interrupted connection. The codes do not prove which client owns the channel
or whether a sensor exists. Unexpected and invalid-protocol errors retain the
SDK's generic message. No raw exception, host, port, response or key is copied
into these diagnostics. Do not retry failed reads automatically.

## RTC and telemetry reads

The clock is reported as an ISO local wall-clock timestamp with no inferred time
zone or UTC offset. An invalid BCD date/time has `clock_valid: false` and
`local_time: null`; the remaining flags are decoded independently. Failure of
the mandatory protocol request still produces a tool error.

Measurement calls validate the returned resource ID and permit 1–256, with
extended-resource checks above 128. The temperature encoding is in half-degree
increments starting at −55 °C; output power is in tenths of a watt.
An explicit undetermined value is null, whereas a timeout, competing session,
unsupported command or malformed response is a tool error. A non-temperature
zone may not reply at all; do not infer a missing sensor solely from a timeout.
Firmware and attached-device support must be verified on an isolated bench.
The advertised tools describe implementation support, not hardware capability.

## Profile storage

With SATEL_EDIT_PROFILES unset or set to 0, the server opens the SQLite database
in read-only mode. A missing file returns an empty profile list without creating
anything. Set SATEL_EDIT_PROFILES=1 on a trusted instance to create profiles.
After saving, restart without that setting to remove the editing tool.
Resource selections are filters. They never restrict access to get_status.

## Configuration roadmap

| Area | Documented capability | Implementation gate |
|---|---|---|
| Read inventory | EE extended assignments | Verify module capability bits, regional encoding and firmware |
| Clock | 8E sets panel date and time | Use the read-only RTC tool first; a future write requires preview, authenticated approval and verification afterwards |
| Users | E0–E3 identity, users and locks. E4–E7 lock changes, removal, creation and modification | Dedicated least-privilege panel account, encrypted transport, user-specific authorization and read-back |
| Credentials | E8–EA credentials and codes | Keep secrets outside prompts, tool arguments, logs and tool results |
| Alarm operations | Arming, disarming, bypass and output control | Separate from administration. Require independently authenticated human approval and resource restrictions |
| Installer settings | ETHM network setup, wiring, zone definitions, response types and output logic | No verified general write interface in reviewed integration commands. Keep DLOADX as the supported setup path |

No panel writes or generic command passthrough are exposed. A future configuration transaction should read current values, validate a proposed diff, bind approval to identity, target and expiry, recheck state, write once and read back. If a timeout occurs after sending, mark outcome unknown and reconcile before retrying. Do not rely on a boolean supplied by the model for authorization.

## Verification before a release

Use an isolated test installation. Verify the selected existing plaintext integration and read-only responses before enabling panel access. Encrypted hardware interoperability is experimental and deferred; never disable existing encryption. Check behavior with loss of network. Verify behavior with a second client separately on a non-production bench. If the module permits only one session, use one owner and a shared upstream service. Do not assume a process lock coordinates with other independent ETHM clients. Test small and 256-zone panels, unsupported commands, module busy responses, event rollover and code pages. Verify gateway policy using two distinct identities.

## Sources

- [SATEL ETHM-1 Plus product and protocol downloads](https://www.satel.eu/en/product/678/ETHM-1%20Plus/index.html) lists INT-RS v2.21. The download required JavaScript and its contents have not been verified.
- [SATEL integration protocol, 2023-02-22, mirror](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf) was used for frame layout and command definitions.
- [ETHM-1 Plus manual](https://www.satel.eu/en/download/instrukcje/ethm1_plus_en_76066256.pdf)
- [Home Assistant integration](https://www.home-assistant.io/integrations/satel_integra/) and [Python library](https://pypi.org/project/satel-integra/)
- [MCP transports](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports)
- [Cloudflare portal Code Mode](https://developers.cloudflare.com/changelog/post/2026-03-26-mcp-portal-code-mode/) and [service tokens](https://developers.cloudflare.com/changelog/post/2026-06-26-mcp-portal-service-tokens/)
