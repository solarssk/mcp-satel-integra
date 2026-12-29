# Local alarm control

[Polski](control.pl.md) · [Protocol](../PROTOCOL.md#partition-control-preview)

`control.py` is an experimental operator client in the source checkout. It sends
real commands. The MCP server and its release image have no execution tool.
The preview does not grant authorization. Keep sole ownership of the ETHM
connection for the operation and restore any paused client afterwards.

## Before running

Confirm the site, protected areas, occupants and monitoring arrangements.
Have a working keypad and an operator who can restore the original state.
Check the zone types first. Mode 2 can still trigger an alarm on an instant
zone. Check automatic dependencies and timers separately. Never assume that
a quiet status snapshot establishes that a building is empty.

Use a trusted local terminal, the repository dependencies and an explicit
numeric `SATEL_HOST`, `SATEL_PORT` and `SATEL_MODE`. Prefer `encrypted`
with `SATEL_KEY_FILE`. Keep existing encryption enabled. On an existing
isolated plaintext test network the additional `--accept-cleartext` flag is
required. It exposes the panel code to anyone observing that traffic.

## Read-only check

Run `python control.py check 1` for partition 1. The same transport rules apply.
One observation lists active partition indicators and the first local blocker
for each action. Exit 0 means the check completed, even when all actions are
blocked. `no_local_blocker` does not verify user rights, occupancy or panel
acceptance. This check never requests a user code, sends a control command
or approves a later operation. Live operations repeat all checks.

## One operation

Run `python control.py --help` for syntax. Supply one action and one partition
number. The [SATEL integration protocol, page 11](https://www.fonex.pl/media/products/files/opis-protokolu-ethm-1-plus-satel.pdf#page=11)
defines these commands.

| Action | Command | Request |
| --- | --- | --- |
| `arm_mode_0` | 80 | Full arming |
| `arm_mode_1` | 81 | Full arming with configured bypasses |
| `arm_mode_2` | 82 | Without interior zones |
| `arm_mode_3` | 83 | Without interior zones or entry delay |
| `disarm` | 84 | Disarm |

The client checks the panel model, EE/19 partition data, service and trouble
flags and 15 partition masks, including verified alarms (27 hex). It refuses incompatible initial states,
two-code operations and active alarm or countdown indications. It does not
change modes on an armed partition. Type the displayed destination, transport,
action and target exactly. Enter the panel code with any required prefix at the
hidden prompt only. The client repeats the reads and cancels on change or
after 60 seconds. A race remains between the last read and transmission.

## Results

- `sent=false` means the client stopped before the write.
- `refused` covers EF 01 and 02, plus EF 11 and 12 for arming only.
  No automatic force arming or retry.
- Other EF codes outside 00 and FF trigger readback and remain `unknown`
  even if the requested state is later observed.
- `confirmed` requires EF 00 or FF and observation of the requested state
  and mode. FF alone only acknowledges receipt. Mode 0 is inferred from
  armed status with all three alternate mode masks clear.
- `unknown`, interruption or missing acknowledgement requires a keypad
  check. Even if the target is observed, a missing reply leaves command
  attribution unknown. An exit delay may still end in arming. Never resend
  solely because a reply is missing.

The client normally checks up to three times. If it sees an exit delay while
arming, it waits three seconds between observations and allows up to three
checks after the countdown clears. Verification ends after 31 samples or
90 seconds, whichever comes first. A deadline reports `unavailable`. An
active alarm overrides a matching armed state. A service transition, arming
trouble, changed settings or a read failure also stops verification.
The client never cancels pending arming or clears alarms. A single target bit cannot prevent linked automation
from affecting other devices. For live control, exit status 0 denotes confirmation, 1 a
nonconfirmed result and 2 an error. Verify the final state independently.

## Hardware results for 80–84

All four normal arming requests returned EF 00. Readback showed armed with
no alternate mode flag for 80 and the matching flag for 81, 82 and 83.
Each cycle ended with 84. All four replies were EF FF and independent
reads confirmed disarming. A pre-authorized local harness exercised the
execution path. This test did not cover interactive input, encrypted
transport, detector response, denials or connection loss.

## Temporary zone bypass and output control

Start with `python control.py check_zone 1` or `python control.py check_output 1`.
These read-only checks show the function, indicators and first blocker per action.
Partition indicators here cover **all** partitions. Confirm the wiring, linked
devices and recovery plan independently. Bypassing a zone reduces protection.
A BI switch may operate physical equipment. The CLI never restores a target
automatically. Never use a number from an example as a live selection.

| Action | Hex | Target | Verification |
|---|---|---|---|
| `zone_bypass` | 86 | One interior or instant zone (3 or 5) | 06 set, 26 clear |
| `zone_unbypass` | 87 | Same types | 06 and 26 clear |
| `output_on` | 88 | One BI switch (25) | 17 set |
| `output_off` | 89 | Same type | 17 clear |

For live use supply the action and the target number instead of the partition.
The same transport and interactive approval rules apply. The client refuses
service mode, trouble, any monitored partition indicator (including arming),
an already matching target, and isolated, violated, tampered, alarmed or
masked zones. Recheck after each change. Restore protection with an explicit
unbypass and verify independently. No permanent isolation, toggle or door
operation is available. Hardware verification of 88 and 89 is still pending.

The checks report `right_to_check` (`bypass_zones` for zones or
`control_outputs` for outputs) and `rights_checked: False`. They never
request a code or read the user profile. Verify the specific right separately.
The Administrator flag alone does not establish zone bypass permission.

## Hardware results for 86–87

Both commands returned EF FF. With the bypass right present, an independent
read after 86 showed only the selected bit set **relative to the baseline**
in 06. The full isolation mask 26 stayed unchanged. After 87 both masks
matched their original values. The paused client recovered.

An earlier 86 without the bypass right also returned EF FF, but the bit
never changed during verification. The result was `unknown` with observation
`unconfirmed`. This alone cannot identify the cause. Check the actual state
and permissions before any further action. Never resend based on FF alone.

## Recent events and refusals

Run `python control.py events 8` to read up to eight recent standard log
records, newest first. The number is a limit (1–32), independent of any
target. The same transport flags apply. No user code is requested. The
client reads 8C only and omits sources, panel text and raw frames. Labels
come from the local Polish catalog. Interpret the decimal event code
together with `restore`. The year is modulo four. `end=False` means the
end marker was not seen within the limit. Use MCP history for paging.

For 17–32 entries the CLI requests a second page only if the first
page has not reached the end. It resumes with the signed cursor and builds
one timeline across both pages. If continuation fails, the command fails
without printing a partial timeline. The log can change between reads.
Filter the records already read with `--event-code` (decimal 0–1023),
`--restore 0` or `--restore 1`, and `--diagnostics-only` for entries with
diagnostic hints. Repeated codes are alternatives. Other filters must
all match. Keep the transport flags required by your connection.

    python control.py events 32 --event-code 570 --restore 1
    python control.py events 32 --event-code 454 --event-code 988 --event-code 1003
    python control.py events 32 --diagnostics-only

`scanned` counts records examined and `matched` counts records retained.
Filters do not fetch older entries to fill the limit. The timeline and
counts use the filtered list. Zero matches say nothing about older pages.
These options apply only to `events`.

### Interrupted event reads

The CLI waits one second and retries the interrupted page once per
`events` invocation, even when reading two pages. It reports the page
and transport category in `retries` (empty on a clean read). Categories
are `busy`, `no_reply` (no first byte), `timeout` and
`connection_interrupted`. A second transport error returns `read_failed`
and exit status 2 without partial records. Check for competing clients
and verify connectivity before starting another read.

The retry discards the incomplete page and reuses its starting cursor.
The first page starts at the latest record, which may have changed.
`scanned` counts records from completed pages. EF replies, rejected frames
and invalid cursors do not trigger recovery. This policy applies only to
the local event reader. It never repeats a control command.

Hints highlight access denial (421), failed or interrupted arming (454,
988, 1003) and invalid-code events (83, 461). Missing hints are normal.
The log covers the whole panel. Timing alone cannot link a record to a
command. The client never reads events automatically after a write.

| Result or diagnosis stage | Interpretation |
|---|---|
| `local` | No command sent. Review current indicators or target configuration. |
| `panel` | EF 01 means unrecognized code, 02 means denied access. For arming only, 11 and 12 indicate refusal. The client never forces arming. |
| `verification` | Outcome unknown. Inspect actual state before any further action. Even a matching state cannot resolve a lost acknowledgement. |
| `read_failed` | An EF reply interrupted a read. Exit status 2. This does not establish a write refusal. |

EF codes are hexadecimal. A hint about a right indicates what to inspect.
The client does not infer a missing right from a log entry or from EF FF.

## Standard event log hardware check

The CLI read 16 recent records over 8C. A separate history walk returned
32 records across two pages. All 16 overlapping entries agreed in order,
date fields, time, code, restore flag and label. All 32 entries had local
catalog labels. The CLI omitted source identifiers and raw frames. Both
paths share a decoder, so this checks consistency. The paused client
recovered after the test.

The sample included exit delay, arming, disarming, bypass and unbypass.
There were no refusal hints in the sample. This cannot exclude a refusal
or establish which command produced an event. The test covered the
standard log only.

A follow-up hardware run of `events 32` matched a second 8C walk at all
32 positions. The check verified distinct keys and their echoes and decoded
the date fields, time, code and R flag separately. Timeline order, indices
and counts matched across both pages using the same classification catalog.
The CLI returned no cursor or source identifiers.

Hardware filter checks matched an unfiltered reference for multiple codes
across pages and both R values. One diagnostics-only invocation failed
before transport diagnostics were available. A separate run returned zero
matches, consistent with a fresh reference. The original cause remains
unknown. Positive diagnostic matches and automatic recovery have synthetic
coverage only.

### Reading the control timeline

`events` keeps `items` newest first. `control_timeline` shows selected
events oldest first in log order, preserving repeated entries even within
one minute. Each `item_index` points into `items` starting at zero. Use it
to look up the date and code. `control_counts` counts those entries by
event within the requested window. Both fields reuse the same read.

The timeline includes the diagnostic hints above, exit delay (985, 1007,
1008), arming and disarming (401, 407), arming without interior zones
(441 with R set) and zone bypass changes (570). For 570, R clear means
bypass and R set means unbypass. Other records remain in `items`.
Adjacent entries may refer to different targets. Verify current state
separately before acting.
