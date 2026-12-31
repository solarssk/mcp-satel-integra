<h1 align="center">28 read-only tools</h1>

<p align="center">
  🇬🇧 <strong>English</strong> &nbsp;·&nbsp; 🇵🇱 <a href="tools.pl.md">Polski</a>
</p>

<p align="center">
  <a href="../README.md">Home</a> &nbsp;·&nbsp;
  <a href="setup.md">Setup</a> &nbsp;·&nbsp;
  <strong>Tools</strong> &nbsp;·&nbsp;
  <a href="recipes.md">Reports</a> &nbsp;·&nbsp;
  <a href="http.md">Gateway</a>
</p>

Ask in natural language. If your client shows a tool call, use these tables to check its name and arguments. `{}` means no required arguments. All IDs are fictional. Pick the **one** operation needed for your question.

The first four tools are local. The rest need an [ETHM bench](setup.md#ethm) and compatible hardware. An additional `configure_profile` tool appears only when [local profile editing](setup.md#profiles) is enabled. It is separate from the 28.

A zone is an input. A partition groups zones and belongs to an object. Access-control doors use separate IDs. For supported readings `explain=true` adds Polish `meaning` without another panel query. `get_device` returns a panel label. For a lookup without names choose `get_inventory` with its defaults.

## Offline

| Tool | Example arguments | How to use the result |
| --- | --- | --- |
| `capabilities` | `{}` | Discover report groups and limits. `configured` reflects settings only. |
| `explain_code` | `{"domain":"output", "code":25}` | Look up a Polish meaning in the specified domain. For events omit `restore` to see both variants. |
| `search_catalog` | `{"domain":"event", "query":"alarm", "limit":5}` | Search Polish descriptions or status keys. Pass `next_offset` as `offset` for another page. |
| `list_profiles` | `{}` | List local shared report definitions. An empty object is valid. |

## Status and changes

| Tool | Example arguments | How to use the result |
| --- | --- | --- |
| `panel_info` | `{"include_module":true, "explain":true}` | Inspect model, capacity and `module_status`. Capacity includes unused slots. Compare `max_partitions` with `max_objects` (subsystems). Partition and object lookups check the model first. |
| `get_system_status` | `{"explain":true}` | Check the panel clock and trouble and service flags. The memory setting alone cannot confirm a fault. |
| `get_status` | `{"group":"armed_partitions", "explain":true}` | List active IDs in one group. Pick a key below. For older firmware, `suppressed=true` on `armed_partitions` requests 09. Hidden partitions may still be armed. From 1.12 it matches default 0A. |
| `get_status_report` | `{"groups":["outputs", "alarms"]}` | Read up to 32 distinct groups and retain `baseline` for comparison. |
| `get_status_delta` | `{"previous":{"outputs":[5]}}` | Pass `baseline` from the same panel in `previous`. Short changes between samples may be missed. |
| `get_changed_reports` | `{}` | Check shared pending-data hints. Read the indicated group to confirm its state. |
| `get_diagnostics` | `{}` | Read clock, flags, 32 status groups and five basic fault blocks sequentially. |
| `run_profile` | `{"name":"entry"}` | Run an existing profile and return only selected active IDs. Create `entry` first. |

## Alarms and faults

| Tool | Example arguments | How to use the result |
| --- | --- | --- |
| `preview_partition_control` | `{"action":"arm_mode_0","partitions":[1]}` | Read 13 indicators for each selected partition. Use `arm_mode_0` through `arm_mode_3` or `disarm`. No state change. `armed_bit_differs` ignores mode. |
| `get_alarm_report` | `{"include_memory":true}` | Separate zone and partition IDs for current and stored indicators. Multiple indicators can refer to one ID. |
| `get_fault_report` | `{"parts":[2, 3], "include_memory":true}` | Choose blocks 1–5. Read flags separately from SIM codes and numeric interference levels. |
| `get_troubles` | `{"part":1, "memory":false, "explain":true}` | Read one current or stored block. The meaning depends on `part` and `memory`. Blocks 6–8 require compatible hardware. |

## Devices and assignments

| Tool | Example arguments | How to use the result |
| --- | --- | --- |
| `get_device` | `{"kind":"zone", "number":1, "details":true, "explain":true}` | Reads a label, function and, with details, an assignment or output duration. Treat labels as private data. |
| `get_inventory` | `{"kind":"zone", "start":1, "limit":1, "details":true}` | Select up to eight slots. Check `partial` and `errors` before following `next_start`. Names are hidden by default. |
| `get_partition_settings` | `{"number":2, "dependencies":true}` | Read options, deferral and optional timer or partition bits. Their shared field needs installation context. |
| `get_zone_map` | `{"numbers":[3, 7]}` | Trace selected zones to partitions and objects. Shared partitions are read once. |
| `get_resource_report` | `{"kind":"output", "numbers":[3], "details":true}` | Combine assignments, functions and current and stored indications for selected IDs. |
| `get_active_devices` | `{"group":"outputs", "details":true}` | Fetch details only for active IDs. Membership may change between pages. |

## Event log

| Tool | Example arguments | How to use the result |
| --- | --- | --- |
| `get_event` | `{"cursor":"ffffff", "explain":true}` | Read the latest record once. For multiple entries use `get_event_history` with a limit. The year is modulo four. Use `describe=true` with `text_format="short"` for short panel text. Both formats include `description_meta` with the long context and short flags. If `catalog_match` is false, verify the source on the panel. Null means the local catalog lacks this event pair. Only pass the signed `previous` from `get_event` back to `get_event`. Raw continuation indices are rejected. Restart from the latest event after a server restart or worker change. |
| `get_event_history` | `{"code":401, "restore":true, "limit":4, "scan_limit":12}` | Filter standard log entries. Preserve filters and pass `next_cursor` unchanged. Grade 2/3 history is disabled by default. Set `SATEL_GRADE_HISTORY=1` only if every client is authorized to read this log. Restart the server or recreate its container. Start with `{"grade":true,"limit":1}`, then pass `grade=true` with each `next_cursor`. Stop on null. The switch applies to the whole server and does not check keypad roles. Use only the unchanged `next_cursor` from this tool and log. Restart the walk after a server restart or worker change. |
| `get_resource_history` | `{"kind":"zone", "number":3, "from_minute":480, "through_minute":539}` | Read records explicitly attributed to zone 3 from 08:00 through 08:59 on each date. Ambiguous sources are excluded. Use only the unchanged `next_cursor` from this tool and log. Restart the walk after a server restart or worker change. |

## Optional measurements

| Tool | Example arguments | How to use the result |
| --- | --- | --- |
| `get_temperature` | `{"number":1}` | Read °C for one known, supported zone. Never scan for sensors. |
| `get_output_power` | `{"number":1}` | Read watts for one supported output. Zero is a value. `null` means undetermined. |
| `get_measurements` | `{"zones":[1], "outputs":[1]}` | Read up to four known measurement points in total. By default a failed read stops the batch. Pass `separate=true` to distinguish timeouts per point from zero and null. |

Skip measurements without compatible hardware. Discovery alone cannot confirm a sensor. See [zero, unknown and failed measurements](recipes.md#measurements).

## 32 status groups

Pass the first column as `group` or supply a list in `groups`. Read returned IDs in the context of the second column.

| Key | Resource | Meaning |
| --- | --- | --- |
| `violations` | `zone` | Violated zones |
| `tamper` | `zone` | Zone tamper indications |
| `alarms` | `zone` | Zones in alarm |
| `tamper_alarms` | `zone` | Zone tamper alarms |
| `alarm_memory` | `zone` | Stored zone alarms |
| `tamper_memory` | `zone` | Stored zone tamper alarms |
| `bypassed` | `zone` | Bypassed zones |
| `armed_partitions` | `partition` | Armed partitions |
| `partition_alarms` | `partition` | Partitions in alarm |
| `outputs` | `output` | Active outputs |
| `doors` | `door` | Open access-control doors |
| `doors_overdue` | `door` | Doors open too long |
| `zone_no_violation_trouble` | `zone` | No violation for too long |
| `zone_long_violation_trouble` | `zone` | Prolonged violation |
| `partitions_armed_mode_2` | `partition` | Armed without interior zones |
| `partitions_armed_mode_3` | `partition` | Armed without interior zones or entry delay |
| `partitions_first_code_entered` | `partition` | First code entered |
| `partition_entry_time` | `partition` | Entry delay running |
| `partition_exit_time_long` | `partition` | Exit delay over 10 seconds |
| `partition_exit_time_short` | `partition` | Exit delay under 10 seconds |
| `partitions_temporarily_blocked` | `partition` | Temporarily blocked partitions |
| `partitions_guard_round_blocked` | `partition` | Blocked for guard round |
| `partition_fire_alarms` | `partition` | Fire alarms |
| `partition_alarm_memory` | `partition` | Stored partition alarms |
| `partition_fire_alarm_memory` | `partition` | Stored fire alarms |
| `partitions_with_violated_zones` | `partition` | Partitions with violated zones |
| `isolated_zones` | `zone` | Isolated zones |
| `partitions_verified_alarms` | `partition` | Verified alarms |
| `masked_zones` | `zone` | Masked detectors |
| `masked_zones_memory` | `zone` | Stored detector masking |
| `partitions_armed_mode_1` | `partition` | Full arming with bypasses |
| `partition_warning_alarms` | `partition` | Warning alarms |

[Protocol limits](../PROTOCOL.md) · [Compatibility](../RELEASE.md) · [Troubleshooting](setup.md#troubleshooting)

## Account reads

The optional `get_account` tool appears only with `SATEL_MODE=encrypted` and a nonempty `SATEL_ACCOUNT_READS`. Use a separate instance per operator. Every client of that instance shares its permissions. Set only the exact selectors needed, separated by commas without spaces. No wildcard is supported.

| Selector example | Arguments | Scope |
|---|---|---|
| `self` | `{"view":"self"}` | Current panel identity and rights. Requires GUARDX permission |
| `user:3` | `{"view":"user","number":3}` | Profile, partitions and rights |
| `users:3` | `{"view":"users","number":3}` | All existing user IDs and IDs editable by account 3 |
| `locks:3` | `{"view":"locks","number":3}` | Set lock bits 1–64 for account 3 |
| `user_label:3` | `{"view":"user_label","number":3}` | User label only (1–255) |
| `telephone_label:2` | `{"view":"telephone_label","number":2}` | Telephone slot label only (1–16) |

For E0–E3 set `SATEL_ACCOUNT_CODE_FILE` to a protected file with the optional prefix followed immediately by the code (4–16 ASCII digits total). Use a dedicated panel account. Never put the code in MCP arguments, chat or logs. User, users and locks take 1–248, subject to panel capacity. Stop after a denial. The two label views need no panel code. Labels are untrusted text.

With Compose, add `-f compose.encrypted.yaml -f compose.accounts.yaml` after `-f compose.yaml` and set e.g. `SATEL_ACCOUNT_READS=self,locks:3` before recreating the dedicated service. The overlay mounts `./secrets/account_code` (readable by UID 10001). For labels alone use an empty file. Remove the overlay and recreate the service to disable account access.

A credential rejection (EF 01 or 05) blocks further authenticated reads in this process, including queued calls. Run a single worker without automatic restart. Verify the code, prefix and GUARDX permission before manually restarting the service. A new process clears this block.

Encryption for `get_account` is a [server policy](../PROTOCOL.md#restricted-account-reads). A plaintext frame exposes the code on the network.

A direct hardware test returned valid E0, E2 and E3 responses. E1 returned EF 02 for the requesting account even with Users editing enabled. See [the scope of the test](../PROTOCOL.md#account-hardware-observations).
