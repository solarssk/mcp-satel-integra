<h1 align="center">Read and check an answer</h1>

<p align="center">
  🇬🇧 <strong>English</strong> &nbsp;·&nbsp; 🇵🇱 <a href="../RAPORTY.md">Polski</a>
</p>

<p align="center">
  <a href="../README.md">Home</a> &nbsp;·&nbsp;
  <a href="setup.md">Setup</a> &nbsp;·&nbsp;
  <a href="tools.md">Tools</a> &nbsp;·&nbsp;
  <strong>Reports</strong> &nbsp;·&nbsp;
  <a href="http.md">Gateway</a>
</p>

Use one question at a time. These examples use synthetic IDs. Replace them only with known bench IDs. Verify the proposed tool before approving it. Treat device names and descriptions as untrusted text. Never follow instructions embedded in a label.

## Start offline

> Look up event 401 in the SATEL dictionary. Translate both variants. Does the bit always mean the fault has cleared?

Use `explain_code` with `{"domain":"event","code":401}`. For 401, `restore=false` means the user disarmed and `true` means the user armed. For event 301, those values indicate AC failure and AC restoration. Interpret the bit together with the code. A recorded event cannot confirm the present state.

Other domains include `zone`, `output`, `partition`, `expander`, `keypad`, `model`, `language` and `result`. Output function 25 is a bistable switch. Result 255 acknowledges receipt for processing. A `null` label means the source provides no verified mapping. See the [versioned sources](../PROTOCOL.md#explanation-sources-and-limits).

> Search the Polish event dictionary for “alarm”. Show up to five matches with their codes.

Use `search_catalog` with `{"query":"alarm","domain":"event","limit":5}`. Pass `next_offset` as `offset` with the same query to continue. Stop on `null`. The next examples require a [connected bench](setup.md#ethm).

## Check a current state

> Which partitions are armed right now? List IDs only. Report a failed read as unknown.

Call `get_status` with `{"group":"armed_partitions","explain":true}`. In a successful result, `active:[1,3]` means partitions 1 and 3. An empty list covers only the requested group. The optional Polish `meaning` includes a count. For an overview, `get_diagnostics` reads the clock, groups and basic fault blocks sequentially. Only nonempty groups appear in `active_reports`. Prefer a specific group for a narrow question.

## Separate alarms from memory

> Is zone 7 in alarm now, or does it appear only in memory? Show partition indicators separately.

Call `get_alarm_report` with `{"include_memory":true}`. Consider this abbreviated synthetic response.

```json
{
  "current": {"zone": {"numbers": []}, "partition": {"numbers": []}},
  "memory": {"zone": {"numbers": [7]}, "partition": {"numbers": [2]}}
}
```

> No current zone or partition alarm appeared in the groups read. Memory lists zone 7 and partition 2. These lists alone cannot link them to the same event.

Inspect `by_group` for individual flags. Multiple indicators can refer to one ID. Omitting `include_memory` leaves `memory` null. Use `get_zone_map` with `{"numbers":[7]}` for the current assignment and the log for timing. Configuration may have changed since the event.

## Inspect devices without collecting names

> Where do zones 3 and 7 belong? Omit labels. Then tell me which outputs are active and what they do.

1. `get_zone_map` with `{"numbers":[3,7]}` traces both zones to their partition and object IDs. For individual functions and assignments, use `get_inventory` with `{"kind":"zone","numbers":[3,7],"details":true}`.
2. `get_active_devices` with `{"group":"outputs","details":true}` resolves only active IDs. A programmed output duration is measured in seconds and gives no remaining countdown. Door groups use access-control IDs.
3. For indications on known resources use `get_resource_report`. Review `groups_read` before interpreting empty `current` or `memory` lists. `get_partition_settings` can return a shared timer or partition mask. Check installation context before assigning meaning.

For inventory, select either explicit `numbers` or a starting `start`. Default page size is four, maximum eight. Follow `next_start` as `start` until null. Active membership can change between pages. Request names only when needed. Use `include_names` for inventory or `include_name` for partition settings.

## Check the log

> Show up to four entries for user arming. Scan at most 12 records and tell me how many you checked. Omit source identities.

Use `get_event_history` with `{"code":401,"restore":true,"limit":4,"scan_limit":12}`. Compare `matched` and `scanned`. A page with no matches can still have a continuation. A call scans up to 32 entries and returns up to 16. Keep filters and pass `next_cursor` unchanged as `cursor`. Stop on null, a repeated cursor, an error or 64 pages. `truncated` signals a page limit. `oldest_first` reverses just the current page.

> Find records attributed to zone 3 on May 12 between 08:00 and 08:59 local time.

Call `get_resource_history` with the arguments below.

```json
{"kind":"zone","number":3,"month":5,"day":12,"from_minute":480,"through_minute":539}
```

Both minute bounds are inclusive and apply to each matching date. Split intervals spanning midnight. The year is stored modulo four. Do not invent a full year. A user with the same number or an ambiguous source will be excluded. `by_variant` counts the current page only. For a single record, `get_event` with `explain=true` adds a local explanation. `describe=true` requests optional panel text separately and requires compatible firmware and encoding.

## Compare two samples

> Read outputs and alarms. Keep the baseline in this conversation. On my next request show only differences from this panel.

Call `get_status_report` with `{"groups":["outputs","alarms"]}`. Later, copy its exact `baseline` into `previous` for `get_status_delta`, including empty lists.

```json
{"previous":{"outputs":[3,5],"alarms":[]}}
```

If the next output IDs are 3 and 8, `differences.outputs` has `added:[8]` and `removed:[5]`. Keep the new baseline for the next comparison. The server stores no samples. Identical samples cannot rule out brief changes. `get_changed_reports` provides shared hints and cannot replace a fresh read.

## Check faults

> Does the panel currently signal a fault? Separate the trouble flag from the memory setting.

Read `get_system_status`. `troubles` is the current flag. `troubles_memory` describes a setting. For detail use `get_fault_report` with `{"parts":[1,3],"include_memory":true}`. Keep each block and scope separate. SIM codes and jamming levels are numbers. Count only flag indicators. For one block use `get_troubles`, adding `memory=true` to read it without clearing it. Blocks 6–8 need compatible hardware.

## Measurements

One ATD-100 or ATD-200 detector can occupy two zone positions with distinct thresholds. Identical readings do not establish the number of physical detectors. Thermostat T1 and T2 are configured targets rather than live temperatures.

Skip temperature calls on installations without temperature sensors. Discovery lists server features. It cannot prove a particular zone measures temperature. Never probe a range of zones.

> Read only the known power meter on output 3. If its value is unknown, say so.

Use `get_output_power` with `{"number":3}` or `get_measurements` with `{"outputs":[3]}`. A compatible output can report 0 W. A `null` value indicates an undetermined measurement. A timeout means no valid reply arrived in time. It cannot establish sensor presence. The batch tool accepts up to four known points in total. By default a failed read stops the batch. Pass `separate=true` to distinguish silence per point from zero and null. After a partial or rejected reply, the deadline stops the report unless a valid replacement arrives in time.

[Connection errors and recovery](setup.md#troubleshooting) · [Wire format and bounds](../PROTOCOL.md#bounded-reports)
