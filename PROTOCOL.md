# Protocol coverage and configuration boundaries

<p align="center">
  <a href="README.md"><strong>Home</strong></a> &nbsp;·&nbsp;
  <a href="ROADMAP.md"><strong>Release plan</strong></a> &nbsp;·&nbsp;
  <a href="RELEASE.md"><strong>Compatibility</strong></a> &nbsp;·&nbsp;
  <a href="GATEWAY.md"><strong>Gateway</strong></a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md"><strong>Contributing</strong></a>
</p>

## Wire format

The integration service exchanges binary TCP frames. Two FE bytes synchronize the receiver. The command and payload precede a big-endian two-byte SATEL checksum. FE 0D ends the frame. Escape any FE inside the body or checksum as FE F0 after calculating the checksum. For example, the basic violation request is FE FE 00 D7 E2 FE 0D. TCP read boundaries do not identify frames. Validate size, command and checksum before interpreting bits.

The pinned `satel-integra` library supplies the checksum and wire constants. Synthetic conformance tests compare requests with its encoder while retaining the bounded, command-matching stream decoder for the full documented read-only command set. This does not require Home Assistant or its monitoring loop.

| MCP operation | Commands (hex) | Interpretation |
|---|---|---|
| panel_info | 7E, optionally 7C | Programmable resource limits, panel firmware, optional module version and support for 32-byte masks. Unknown limits are null. Optional module availability is reported separately. |
| get_status | 00–08, 0A–19, 25–2B | One-based IDs, least significant bit first. Extended requests and IDs above 128 require both a 256-resource panel and an extended module. Two extra read requests verify support on the same connection before each such operation. Capacity does not equal configured count |
| get_system_status | 1A | Local wall-clock time encoded in BCD and basic status flags; invalid clock is null, not an inferred date |
| get_temperature | 7D | Celsius from one compatible zone, 0xFFFF is undetermined. A non-temperature zone may return no reply |
| get_output_power | 7B | Watts from one compatible output, 0xFFFF is undetermined |
| get_device | EE | One label and function. Also accepts expander and keypad bus IDs. ID 256 encodes as zero only for zones and outputs |
| explain_code | local | Look up a single numeric code by domain without using a panel session |
| get_troubles | 1B–1F, 20–24, 2C–31 | Current or historical blocks 1–8 according to `memory`. Part 1 names selected system faults; unmapped bit positions remain explicit. Historical block 2 separates its numeric CME codes from bitmap flags |
| get_event | 8C, optionally 8F | Enable describe=true only after verifying 8F support and SATEL_ENCODING on the target firmware. If the optional lookup fails, description is null and the original record and previous cursor remain available. The optional lookup uses the same connection when requested. One record per call. Standard log, newest first. Stop at end=true. Year is modulo four. Do not infer the full date from this field alone |
| configure_profile, list_profiles, run_profile | local SQLite | Only run_profile contacts the panel |

## Additional status and trouble history

The existing group names retain their meanings. Discover the supported report names via `capabilities`; this includes additional zone faults, partition modes and alarm history. Commands 28–2B are firmware-dependent and may reply with a delay. A tool error is unknown, not an empty bitmap. Only get_status with armed_partitions and suppressed=true selects 09. The response includes suppressed_requested=true. Use default 0A for actual arming state.

`get_troubles(part=1, memory=false)` retains current-fault behavior. Select `memory=true` to read historical faults without clearing them. Parts 2 and 5 have different historical block lengths. Bit numbering is local to the selected block, not a zone ID. For historical part 2, `sim_cme_error` and `sim_cme_error_memory` are numeric BCD codes (zero or nonapplicable, null if invalid); their bytes are excluded from `set_bits`. For blocks 6–8 see [optional fault blocks](#optional-fault-blocks).

## Explanation sources and limits

The local catalog uses **INTEGRA 1.21** as a baseline, with separate domains and original
Polish summaries. The reference revision is a decoding baseline, not a claim
that every module implements every command. See the SATEL
[integration specification (2023-02-22)](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf),
[INTEGRA programming (11/22)](https://alarmserwis.pl/instrukcje-satel/integra_p_pl_ab51eec3.pdf) and
[INTEGRA Plus programming (11/22)](https://alarmserwis.pl/instrukcje-satel/integra_plus_p_pl_a102ece7.pdf). The later
[Plus 1.25 manual, 03/26, §5.3.5 and §6.2](https://www.satel.pl/api/download/manuals/12916)
([reference copy](https://www.scribd.com/document/1100272049/INTEGRA-64-Plus-INTEGRA-128-Plus-INTEGRA-256-Plus-programming-PL-12916-pdf)) adds output 123.

| Domain | Source | Decoding rule |
| --- | --- | --- |
| Inventory | 7E, Appendix 5 | 9 panel codes and 32 country/language version identifiers. UN is universal. |
| Status | Part 1, commands 00–08, 0A–19 and 25–2B | All 32 exposed reports. Count is the number of set IDs. Alarm memory describes the past. |
| System | 1A | The trouble indicator and the trouble memory option are independent flags. Grade 2/3 is an option, not certification. |
| Device | EE, both programming manuals §4.3.5 and §5.2 | 98 zone reactions (0–97) and 124 output functions (0–123). Functions 121 and 122 are documented for Plus, and 123 for Plus 1.25. Zero is meaningful in both domains. |
| Partition | EE options and programming §4.2.3 | Only type 1 is explicitly numbered in the option definitions. Type 0 has a verification hint. Other type IDs remain raw. Timer and object function bytes have no assigned local label. |
| Bus | EE type 3 | Use protocol device IDs 129–192 for expanders, 193–210 for keypad bus devices. The dictionaries have 28 and 12 types respectively. IDs include virtual keypads. Model-specific availability is not inferred. |
| Events | 8C, 8F and Appendices 1–3 | 383 documented (code, R) pairs over 258 numbers, 8 classes and 19 description kinds. Missing pairs yield null. |
| Result | EF, page 20 | Offline only. 0xFF acknowledges receipt. Only 0x00 reports success. 0x80–0x8F share the documented general error. |
| Faults | Part 1, pages 7–10, commands 1B–24 | Use block, history selection and bit position together. Device-dependent flags list alternatives. |

For partition and object requests, `get_device` and `get_inventory` first read
7E in the same session. `panel_info.max_objects` reports subsystem capacity,
distinct from `max_partitions`. INTEGRA 24 supports 1 object and 4 partitions,
32 supports 4 and 16, and 64, 128 and 128-WRL support 8 and 32. Unknown models
return null limits and cannot be used for these lookups. A partition's object
must fit the detected capacity even when object names are omitted.

On `get_device`, `details=true` selects **one** alternate EE request. Type 5
returns the zone's partition (1–32), type 16 the partition's object (1–8) and
type 17 the output duration (big-endian tenths of a second, converted to seconds).
Names remain exactly 16 wire bytes. A response with a mismatched echo, size or
invalid assignment cannot produce a relationship. Firmware may reject optional
types. No automatic fallback or label scan is performed.

With `describe=true`, `description_meta` contains the panel's `long_kind` and
its Polish `long_label` (null if unknown). `catalog_match` compares that kind
with the local (code, restore) pair, or is null for an unknown pair.
`short_mask` is the big-endian Appendix 3 value. `short_fields` lists set
bits from low to high. These are formatting hints. They do not identify
people or reconstruct addresses. A mismatch leaves local explanations unchanged.

On `get_event`, `explain` is local and independent of `describe` (8F).
A valid record can retain a Polish explanation when the panel text times out.
An unsupported pair has no inferred source. A source number can denote a user,
a special actor, an interface or a resource. For a bank extension of 1, only
`number_if_256_plus` is supplied until the caller verifies the model. The raw
partition bits are context-dependent. IP records span two entries and the
decoder does not assemble addresses. Time is local HH:MM and the full year
cannot be recovered from a single entry. Monitoring reports the two status
fields in the log, not a current guarantee of delivery.

On `get_troubles`, the compact fields (including `unmapped_bits`) remain
unchanged for compatibility. Use `meaning.items` for interpretation. An index
counts from one within its own field, not a physical bus address. Current part 3
starts with 15 numeric jamming levels, returned separately as `jam_levels`.
Historical part 3 uses a different header, with reserved bits left unnamed.
Current part 5 concerns remotes, historical part 5 concerns zones. A single
block cannot establish the health of the whole system.

## Bounded reports

References are to part 1 of the [integration description dated 2023-02-22](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf).
Each session has a nine-second budget including queue time. Reports use one serialized session by default. No automatic reconnect, fallback, polling or persisted cursor. A mandatory failure aborts the report. Keep individual reads available for devices that lack optional commands.

| Read | Commands | Bounds and interpretation |
| --- | --- | --- |
| Inventory | 7E where applicable, 7C for upper bank, EE | 1–8 slots per call. Default 4. Use a start ID or distinct explicit numbers, never both. Respect the model's limit. EE/3 uses 129–192 for expanders and 193–210 for keypad bus devices. Slot echo and assignments must match. A blank, named or default slot cannot establish physical presence. |
| Partition settings | 7E and EE/18 or EE/19, pp. 19–20 | 24 or 28 data bytes after the command. Validate the returned type, number and object assignment. Option bits follow the two bytes immediately after the object number. The two type-1 flags appear only for that type. Keep both bytes for future extensions. |
| Standard history | 8C, p. 12, appendices 1–3 | Start at ffffff. Return at most 16 matches from at most 32 non-empty records. Default 8 matches from 16 records. End uses Z. Require E on a non-empty event. Verify each echoed key and reject repeated cursors, a return to the start marker or a switch to the Grade log. |
| Selected status | 7E, 7C if required, selected status commands | 1–32 distinct groups. On a 256-zone panel automatically require module support for 32-byte zone/output masks. A narrow-only selection needs no module query. |
| Diagnostics | 7E, 1A, status groups, 1B–1F, optional 20–24 | Read all 32 status groups. Include only groups with active IDs. Read blocks 1–5 in each requested scope. The part 3 jamming measurements do not count as fault positions. Use get_troubles for the details. |
| Changes | 7F, pp. 5–6 | Width 5 sends no arguments. Widths 6 and 7 send one or two zero bytes after a 7C capability check. Preserve unknown positions. No mode-setting variant is reachable. |

For EE/18 and EE/19 the high two bits of the big-endian deferral word represent
inactive (0), set (1), running (2), or an undocumented state (3). Return the lower
14 bits as seconds. Only the running state denotes a countdown. EE/19 returns
one additional 32-bit mask shared by timers and dependent partitions. Return
one-based set positions without inferring the relationship. EE/19 requires
compatible firmware. Choosing EE/18 deliberately omits the mask.

History applies exact code, restore, category, month and day filters together.
Only the appropriate start marker may be supplied directly. For subsequent
reads pass the complete server-issued `previous` or `next_cursor`. A process-local
HMAC binds the entire continuation to single-record reads, standard history
(including resource history) or Grade history. Raw indices and unsigned page
chains are rejected before panel access. Restart the walk after a server
restart or worker change. These tokens verify provenance without encrypting
the cursor or authenticating the caller.

The cursor always moves towards older records, including after a page with no
matches. The opaque continuation carries the bounded list of consumed keys,
grouped by page, and the next wire key. Pass it unchanged. The server rejects
repeated keys across pages without persisting installation data. Stop on a
null or repeated cursor, error or 64 pages (at most 1,024 returned matches across a walk). At the budget boundary
`truncated=true` with `end=false` distinguishes a cut-off from an observed
end record. The order switch reverses matches within one page. Category counts
cover returned matches only. Pages omit raw source and partition octets.
Optional source decoding uses the local catalog. The year remains modulo four.
Panel strings are never requested while paging.

### Correlating readings

`get_resource_report` checks the panel model, reads each applicable group once,
then reads only the selected EE slots in caller order. Choose one through eight
distinct IDs of one kind. The memory list covers 04, 05, 15, 16 and 29. Other
reports are kept separate. An empty list means no indication in the listed
groups at the instants sampled. EE/5, EE/16 or EE/17 details remain opt-in.

`get_active_devices` reads one selected status group, then resolves at most
eight matching slots. Membership is recalculated per page. Continue from the
absolute ID in `next_start` until null. Stop on errors. Access-control doors
(18 and 19) have a separate numbering domain with no supported EE lookup.
These return IDs only. Neither join implies physical presence or a simultaneous
sample. Names remain opt-in and untrusted.

`get_status_report` includes a compact `baseline` of each requested group,
including empty lists. Pass that mapping to `get_status_delta(previous=...)`
on the same panel. It validates IDs, obtains fresh reports and returns sorted
set differences by group, plus a replacement baseline. The caller owns the
baseline. No timestamps, hardware identifiers or history are stored. Comparing
two endpoints cannot detect intervening transitions.

`get_measurements` uses only explicitly selected 7D and 7B reads (part 1,
p. 4). At most four measurement points, unique per kind. IDs above 128 require
a 256 Plus and extended masks. Null means the panel supplied FFFF. On a
transport failure the default batch stops. With `separate=true`, a capacity
check precedes up to four independent read sessions. Each point reports
`measured`, `undetermined` or `timeout`. Only a timeout omits the value field.
Only expiry while waiting for the first reply byte can produce a point timeout.
The decoder can resynchronize after a bad frame. If the deadline expires after
any bytes but before a valid reply, the report fails. Connection setup and
write timeouts also stop the report. No point is retried. Busy, disconnection
and invalid responses stop the report.
Allow up to five session budgets including validation.

### Optional fault blocks

See 0x7C and 0x2C–0x31, pp. 3–4 and 8–10. These are explicit reads outside the basic diagnostic report.

| Block | Current / stored | Decoding |
| --- | --- | --- |
| 6 | 2C / 2E, 45 bytes each | Three upper radio banks of 120 flags. Report one-based positions within each field. |
| 7 | 2D, 47 bytes / 2F, 48 bytes | Current report contains live and remembered technical-zone flags for zones 129–256 followed by 15 numeric jamming levels. Stored report covers long violations, missing violations and tamper. |
| 8 | 30 / 31, 64 bytes each | Eight INT-GSM address records. Preserve address and original flag positions. Decode the two BCD SIM errors per address separately. Invalid BCD yields null. Reserved flags have no label. |

For 6 and 7 require model 256 Plus and extended masks. For 8 require bit 1
of the module feature byte, independent of extended masks. A capability check
only authorizes the attempt. A negative flag or an interrupted read cannot
produce an empty success. The pending-data map is shared by clients. Reading
the corresponding command can consume its indication. No change bit establishes
an alarm, its time, or the absence of an alarm.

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
For single-point tools an explicit undetermined value is null, whereas a timeout, competing session,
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

## Restricted account reads

Encrypted ETHM is an application requirement for `get_account`. The
[SATEL module manual](https://www.satel.eu/en/download/instrukcje/ethm1_plus_en_76066256.pdf#page=16)
describes integration encryption as a module option. The
[2023 integration protocol](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf#page=14)
specifies a code for E0–E3 and GUARDX permission for E0. Pages 14–15 do
not specify a separate encryption prerequisite for those four requests.

The loopback test exercises the four frames with synthetic data below the
MCP layer. It cannot establish acceptance by any particular firmware.
Without encryption, the packed decimal code is readable on the network
and E0 can also expose telephone code bytes before local redaction.
Never disable existing encryption for a test.

Use one dedicated instance per authorized operator. All holders of its MCP token
share the same panel identity and selectors. See [setup and examples](docs/tools.md#account-reads).
The server checks selectors before loading credentials or contacting the panel.
EE label reads return only the selected number and untrusted text. EE type 2
accepts slots 1–255 and discards the serial byte. Type 7 accepts 1–16.
E0–E3 use the eight-byte packed decimal credential with trailing F padding.
The optional prefix precedes the code. E0 requires GUARDX access. E1–E3
verify the requested ID (1–248) against the response. No automatic retries.
A verified EF 01 or 05 stops all E0–E3 reads in that process before the next
queued call can send a code. EE labels remain independent. Only a fresh
process clears the guard. Use one process per operator and disable automatic
restarts. Check the code, prefix and GUARDX permissions before restarting.

| View | Payload after command | Returned data |
|---|---|---|
| self (E0) | 29 bytes | Profile without the two telephone-code or service bytes and without code status flags |
| user (E1) | 28 bytes | Profile with temporary time only for a schedule user |
| users (E2) | 61 bytes | Two 240-bit sets for existing and editable ordinary users |
| locks (E3) | 9 bytes | Set positions 1–64. Device mapping is unverified |

Profiles expose partitions, type, raw time, name, 24 rights and the isolation,
simple-user and master flags. Object indices 0–7 are reported as 1–8.
A service profile has no object. A reported right does not enable a write tool.

### Account hardware observations

A direct plaintext ETHM protocol check returned EF 01 for E0 before GUARDX
permission was granted. E0 succeeded with that permission. E2 and E3 each
succeeded on separate connections before E0 in the same test sequence.
This does not establish whether either command requires GUARDX.

E1 returned EF 02 (access denied) for the requesting account both before and
after granting Users editing. E0 confirmed the changed permission. E1 access
to a subordinate account remains unverified. Do not infer a general access
rule from the E2 editable set. These checks do not qualify encrypted hardware,
the MCP account tool or any specific release image.

## Partition control preview

`preview_partition_control` takes explicit, unique partition IDs. It checks
model capacity with 7E, then reads 0A, 2A, 0B–14 and 25 in one session.
The result lists active indicators only for the requested partitions.
`armed_bit_differs` compares 0A with the requested armed state. It cannot
detect a requested mode change on an already armed partition. A valid slot
may be unused. Sequential readings do not establish readiness, permission
or a guaranteed outcome. No code, approval token or write frame is produced.

The [source-only operator client](docs/control.md) implements normal 80–84
operations outside the MCP process and Docker image. It uses EE/19, 1A,
the preview masks, 27 and 2B before approval, immediately before sending and
for readback. The target uses one bit in a four-byte little-endian mask.
No force or exit-delay override is available.

The operator CLI also supports 86–89 for one zone or output. The eight-byte
code precedes one little-endian bit mask (16 bytes, or 32 for a 256-zone
panel with extended mask support). EE types 5 and 17 identify the target.
Readback uses 06 and 26 for temporary bypass and 17 for output state.
Hardware checks for 86 and 87 verified the selected bit in 06 and an unchanged
26 mask. An earlier 86 also returned EF FF without changing 06. An unchanged
readback leaves the result unknown. See the [operator results](docs/control.md#hardware-results-for-8687).
Only synthetic tests cover 88 and 89. Neither 90 nor 91 is exposed.

## Configuration roadmap

| Area | Documented capability | Implementation gate |
|---|---|---|
| Read inventory | EE extended assignments | Verify module capability bits, regional encoding and firmware |
| Clock | 8E sets panel date and time | Use the read-only RTC tool first; a future write requires preview, authenticated approval and verification afterwards |
| Users | E0–E3 identity, users and locks. E4–E7 lock changes, removal, creation and modification | Dedicated least-privilege panel account, encrypted transport, user-specific authorization and read-back |
| Credentials | E8–EA credentials and codes | Keep secrets outside prompts, tool arguments, logs and tool results |
| Alarm operations | Arming, disarming, bypass and output control | Separate from administration. Require independently authenticated human approval and resource restrictions |
| Installer settings | ETHM network setup, wiring, zone definitions, response types and output logic | No verified general write interface in reviewed integration commands. Keep DLOADX as the supported setup path |

MCP exposes no panel writes or generic command passthrough. A future configuration transaction should read current values, validate a proposed diff, bind approval to identity, target and expiry, recheck state, write once and read back. If a timeout occurs after sending, mark outcome unknown and reconcile before retrying. Do not rely on a boolean supplied by the model for authorization.

## Verification before a release

Use an isolated test installation. Verify the selected existing plaintext integration and read-only responses before enabling panel access. Encrypted hardware interoperability is experimental and deferred; never disable existing encryption. Check behavior with loss of network. Verify behavior with a second client separately on a non-production bench. If the module permits only one session, use one owner and a shared upstream service. Do not assume a process lock coordinates with other independent ETHM clients. Test small and 256-zone panels, unsupported commands, module busy responses, event rollover and code pages. Verify gateway policy using two distinct identities.

## Sources

- [SATEL ETHM-1 Plus product and protocol downloads](https://www.satel.eu/en/product/678/ETHM-1%20Plus/index.html) lists INT-RS v2.21. The download required JavaScript and its contents have not been verified.
- [SATEL integration protocol, 2023-02-22, mirror](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf) was used for frame layout and command definitions.
- [ETHM-1 Plus manual](https://www.satel.eu/en/download/instrukcje/ethm1_plus_en_76066256.pdf)
- [Home Assistant integration](https://www.home-assistant.io/integrations/satel_integra/) and [Python library](https://pypi.org/project/satel-integra/)
- [MCP transports](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports)
- [Cloudflare portal Code Mode](https://developers.cloudflare.com/changelog/post/2026-03-26-mcp-portal-code-mode/) and [service tokens](https://developers.cloudflare.com/changelog/post/2026-06-26-mcp-portal-service-tokens/)

### Related resources and event selection

- `get_zone_map` checks the model (7E), module mask support when needed (7C),
  then reads EE/5 for each selected zone and EE/16 once per distinct assigned
  partition. It checks each partition against this model before following it.
  With names enabled, it also reads EE/15 once per distinct object. A bad echo,
  impossible assignment or interrupted read aborts the whole operation.
- `get_alarm_report` reads 02, 03, 13, 14, 27 and 2B. The optional memory
  selection adds 04, 05, 15 and 16. The same number in two domains has no
  implied relationship. All multi-group reports reject set bits above model
  limits before returning their results.
- `get_resource_history` checks model limits (7E) and shares the standard 8C
  pagination and cycle checks. Use only explicit zone contexts 1/4 and output
  contexts 12/13 from Appendices 1–3. Accept source IDs 1–128 with extension zero
  or, on a confirmed 256 Plus, extension one for the upper bank. Exclude ambiguous
  ABAX entries, bus devices, user IDs and other extensions. Match historical
  slot numbers independently of current labels. The minute interval is inclusive
  and applies within each day. Invalid times cannot match a specified interval.
  Counts by code and R cover the returned page only.
- `get_fault_report` reads selected basic blocks in order (1B–1F), optionally
  followed by their historical counterparts (20–24). Group labels within one
  block and one scope only. Preserve each bit position including unknowns.
  Numeric jamming levels and SIM codes are never counted as flag positions.

## Read coverage audit

This table compares the server with the [SATEL integration description dated 2023-02-22](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf), parts 1–3. It does not claim coverage of unpublished commands or later firmware additions.

| Reference | What the server can report | Gap or decision |
|---|---|---|
| 00–31, pp. 3–10 | 32 named masks, RTC and eight current/stored fault blocks | 09 is opt-in. From 1.12 it duplicates 0A. Older panels may suppress 09. Blocks 6–7 describe the upper radio and zone banks. |
| 1A, p. 7 | Local time, flags, weekday and panel family | `weekday_monday_zero` is 0–6 or null for reserved 7. `panel_type_nibble` is the low four bits. Use 7E to distinguish variants within a family. |
| 7B–7E, p. 4 | Output watts, module features, temperature and model limits | No list of measurement-capable addresses is defined here. Power requires compatible firmware (module build from 2022-01-20 and panel 1.20 from 2022-01-19 or newer). A label, function or active output bit cannot establish power consumption. |
| 7F, pp. 5–6 | Five, six or seven bytes of pending indications | A new connection can return many set bits. Use two explicit status snapshots for actual differences. Automatic notification configuration changes module behavior and is excluded. |
| 8C, p. 12 | Standard and opt-in Grade 2/3 history | Grade starts at 00ffff and ends on a zero first byte regardless of Z. Require E on nonempty slots. Verify echo before testing end. Both walks reject the opposite marker. Raw actor revision and object bits are not returned as general identifiers. |
| 8F, p. 13 | With `describe=true`, select `text_format="short"` (16 bytes) or default long (46 bytes) | After echo validation, both formats return description_meta. On lookup failure both description fields are null and the event is retained. |
| EE, pp. 19–20 | Types 0, 1, 3–6 and 15–19 | Restricted get_account reads types 2 and 7 by individual slot. General discovery excludes them. Timer labels do not give schedules. Output duration does not give the time remaining. |
| E0–E3 and E8, pp. 14–18 | Restricted get_account reads E0–E3 only | E8 remains excluded. Account views require encrypted mode and explicit authorization. Do not mix them into anonymous inventory. |
| 80–8B, 8D–8E, 90–91, A0–A3, E4–EA | No MCP control or programming tools | These include state changes and credential management. E8 mixes reads and writes. No arbitrary command passthrough is provided. |

### Incomplete inventory pages

`requested` counts attempted slots and `count` counts valid rows. A verified EF 08 in response to EE adds an entry to `errors` with the requested number and result code and sets `partial=true`. The next page starts after the last attempted address, even when every address failed. The response means a generic error (p. 20). It cannot distinguish an unused address from an unavailable request. Other result codes, invalid replies and transport errors stop the page.

Type 12 on the expander bus denotes the ACU-100 protocol type. The [ACU-280 guide, p. 31](https://alarmserwis.pl/instrukcje-satel/acu-280_pl_d3cf1b03.pdf#page=33) shows an ACU-220/280 module with an ACU-100 designation. Keep the name and type separate. EE points to DLOADX for partition types. For code 0 the catalog gives a verification hint without guessing the configured behavior from the order of the manual.

## Cross-checks against panel manuals

The [SATEL manuals catalog](https://www.satel.pl/instrukcje/) identifies each edition below. These manuals describe panel behavior. The integration reference determines the request and response bytes.

| Manual and section | Impact on readouts |
|---|---|
| INTEGRA 24/32/64/128 installer manual, PL 07/26, §2, pp. 3–4 | Separate objects from partitions. The 24 has 24 programmable outputs including four virtual positions. A returned slot does not prove a relay exists. |
| INTEGRA 128-WRL installer manual, EN 11/22, §2, pp. 3–4 | The panel supports eight objects and 32 partitions. Its 21,503-event log capacity differs from the server's 64-page walk. Grade 2 records have separate storage. |
| INTEGRA programming, EN 11/22, pp. 47–48, 89–91 | Partition behavior is described without a complete numbered EE mapping. One ATD-100/200 detector can occupy two positions with separate thresholds. Do not count readings as physical sensors. |
| INTEGRA user manual, EN 08/26, pp. 15–16 and §§5.11, 5.13 | Grade 2 event viewing is role-restricted on the panel. Enable SATEL_GRADE_HISTORY=1 only on a server restricted to authorized readers. The grade_history_enabled field of capabilities reports this server-wide switch, independent of panel support. Cursors carry the walk origin for validation and do not authenticate the caller. Only get_event_history with grade=true selects this log. Thermostat thresholds differ from live temperatures. Keypad voltage, wireless signal and module diagnostics do not establish corresponding integration commands. |
