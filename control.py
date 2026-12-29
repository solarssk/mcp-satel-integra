"""One target, one operator, at most one write. Excluded from the MCP image."""

import argparse
import asyncio
from collections import Counter
import getpass
import ipaddress
import os
import sys
import time
import warnings

import catalog
import insights
import panel
import reports

COMMANDS = {"arm_mode_0": 0x80, "arm_mode_1": 0x81, "arm_mode_2": 0x82,
            "arm_mode_3": 0x83, "disarm": 0x84}
RESOURCES = {
    "zone_bypass": (0x86, "zone", "bypassed", True),
    "zone_unbypass": (0x87, "zone", "bypassed", False),
    "output_on": (0x88, "output", "outputs", True),
    "output_off": (0x89, "output", "outputs", False),
}
RESOURCE_RIGHTS = {"zone": "bypass_zones", "output": "control_outputs"}
ZONE_CHECKS = ("isolated_zones", "violations", "tamper", "alarms", "tamper_alarms", "masked_zones")
MODES = tuple(f"partitions_armed_mode_{i}" for i in range(1, 4))
CHECKS = (*insights.PARTITION_CHECKS, "partitions_verified_alarms", "partition_warning_alarms")
REFUSALS = {0x01, 0x02}
ARM_REFUSALS = REFUSALS | {0x11, 0x12}
ARMED = "armed_partitions"
ALARMS = {"partition_alarms", "partition_fire_alarms", "partitions_verified_alarms",
          "partition_warning_alarms"}
MAX_READS = 31
VERIFY_SECONDS = 90
DELAY = {"partition_exit_time_long", "partition_exit_time_short"}


def endpoint(allow_plaintext):
    host = ipaddress.ip_address(os.environ["SATEL_HOST"])
    mode = os.environ["SATEL_MODE"]
    if mode != "encrypted" and not (mode == "isolated-plaintext" and allow_plaintext):
        raise ValueError("Explicit transport required")
    return f"{host} {int(os.environ['SATEL_PORT'])} {mode}"


def authorize(target):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("Interactive terminal required")
    print("LIVE control. Confirm the site, occupants and monitoring arrangements.")
    if input(f"Type exactly '{target}' to proceed: ") != target:
        raise ValueError("Cancelled")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        digits = getpass.getpass("Panel code including any prefix: ")
    if not (4 <= len(digits) <= 16 and digits.isascii() and digits.isdigit()):
        raise ValueError("Invalid credential format")
    return bytes.fromhex(digits.ljust(16, "F"))


async def observe(request, number):
    info = await reports.identity(request)
    reports.bounded(number, 1, info["max_partitions"])
    key = bytes([19, number])
    config = await request(0xEE, 28, key)
    panel.decode_device("partition", number, key, config, True, info["max_objects"])
    system = panel.decode_system(await request(0x1A, 9))
    groups = await reports.read_groups(request, info, CHECKS)
    active = {name for name, group in groups.items() if number in group["active"]}
    return info, config, system["service_mode"], system["troubles"], active


def refusal(snapshot, action):
    _, config, service, troubles, active = snapshot
    disarm = action == "disarm"
    if service or (troubles and not disarm):
        return "service_or_trouble"
    if config[20] & (2 if disarm else 1):
        return "two_codes_required"
    if (ARMED in active) != disarm:
        return "already_armed" if not disarm else "already_disarmed"
    allowed = {ARMED, *MODES, "partitions_with_violated_zones"} if disarm else set()
    if active - allowed:
        return "active_indicators"
    return None


def observed(active, action):
    if active & ALARMS:
        return "alarm_active"
    if active & DELAY:
        return "exit_delay"
    if action == "disarm":
        matches = not active.intersection({ARMED, *MODES})
    else:
        expected = set() if action == "arm_mode_0" else {f"partitions_armed_mode_{action[-1]}"}
        matches = ARMED in active and active.intersection(MODES) == expected
    return "target_observed" if matches else "unconfirmed"


async def inspect_target(request, number, action):
    if action not in RESOURCES:
        return await observe(request, number)
    _, kind, group, _ = RESOURCES[action]
    info = await reports.identity(request)
    reports.bounded(number, 1, info[reports.LIMITS[kind]])
    system = panel.decode_system(await request(0x1A, 9))
    checks = (group, *ZONE_CHECKS) if kind == "zone" else (group,)
    groups = await reports.read_groups(request, info, (*checks, *CHECKS))
    item = await reports.slot(request, kind, number, True, True)
    if kind == "zone":
        reports.bounded(item["partition"], 1, info["max_partitions"])
    active = {key for key in checks if number in groups[key]["active"]}
    active.update(key for key in CHECKS if groups[key]["active"])
    return info, item, system["service_mode"], system["troubles"], active


def resource_blocker(state, action):
    _, item, service, trouble, active = state
    _, kind, group, _ = RESOURCES[action]
    if service or trouble:
        return "service_or_trouble"
    allowed = {3, 5} if kind == "zone" else {25}
    if item["function"] not in allowed:
        return "unsupported_function"
    if active - {group}:
        return "active_indicators"
    return None


def resource_ready(state, action):
    _, _, group, desired = RESOURCES[action]
    return (group in state[-1]) == desired


async def sample(number, action, original):
    async with panel.query_session() as request:
        current = await inspect_target(request, number, action)
    if current[:2] != original[:2]:
        return "identity_or_settings_changed"
    if action in RESOURCES:
        return resource_blocker(current, action) or (
            "target_observed" if resource_ready(current, action) else "unconfirmed")
    if current[2] or (current[3] and action != "disarm"):
        return "service_or_trouble"
    return observed(current[-1], action)


async def readback(number, action, original):
    # The deadline includes sleep, connection setup and the complete status reads.
    state = "unconfirmed"
    remaining = 3
    async with asyncio.timeout(VERIFY_SECONDS):
        for attempt in range(MAX_READS):
            if attempt:
                await asyncio.sleep(3 if state == "exit_delay" else 1)
            state = await sample(number, action, original)
            if state == "exit_delay" and action != "disarm":
                remaining = 3
                continue
            remaining -= 1
            if state != "unconfirmed" or not remaining:
                return state
    return state


async def check_partition(number, allow_plaintext=False):
    reports.bounded(number, 1, 32)
    endpoint(allow_plaintext)
    async with panel.query_session() as request:
        state = await observe(request, number)
    return {
        "sent": False,
        "result": "checked",
        "indicators": sorted(state[-1]),
        "actions": {name: refusal(state, name) or "no_local_blocker" for name in COMMANDS},
    }


def resource_refusal(state, action):
    return resource_blocker(state, action) or ("already_target" if resource_ready(state, action) else None)


async def check_resource(kind, number, allow_plaintext=False):
    endpoint(allow_plaintext)
    actions = [name for name, spec in RESOURCES.items() if spec[1] == kind]
    async with panel.query_session() as request:
        state = await inspect_target(request, number, actions[0])
    return {
        "sent": False,
        "result": "checked",
        "function": state[1]["function"],
        "right_to_check": RESOURCE_RIGHTS[kind],
        "rights_checked": False,
        "indicators": sorted(state[-1]),
        "actions": {name: resource_refusal(state, name) or "no_local_blocker" for name in actions},
    }


async def execute(action, number, allow_plaintext=False):
    if action not in (*COMMANDS, *RESOURCES) or type(number) is not int:
        raise ValueError("Invalid action or partition")
    reports.bounded(number, 1, 256 if action in RESOURCES else 32)
    address = endpoint(allow_plaintext)
    async with panel.query_session() as request:
        original = await inspect_target(request, number, action)
    if action in RESOURCES:
        reason = resource_refusal(original, action)
        width = 32 if original[0]["max_zones"] == 256 else 16
    else:
        reason = refusal(original, action)
        width = 4
    if reason:
        return {"sent": False, "result": reason}
    expires = time.monotonic() + 60
    code = authorize(f"{address} {action} {number}")
    payload = code + (1 << (number - 1)).to_bytes(width, "little")
    return await send_once(action, number, original, address, allow_plaintext, expires, payload)


async def send_once(action, number, original, address, allow_plaintext, expires, payload):
    result = {"sent": False, "result": "state_changed_or_expired"}
    refusals = ARM_REFUSALS if action.startswith("arm_mode_") else REFUSALS
    command = RESOURCES[action][0] if action in RESOURCES else COMMANDS[action]
    try:
        async with panel.query_session() as request:
            current = await inspect_target(request, number, action)
            if current != original or endpoint(allow_plaintext) != address or time.monotonic() >= expires:
                return result
            result = {"sent": None, "result": "unknown"}
            try:
                # The decoder surfaces every checksum-verified EF as PanelResultError.
                await request(command, 1, payload)
            except panel.PanelResultError as reply:
                result.update(sent=True, ef=f"{reply.code:02X}")
                if reply.code in refusals:
                    result["result"] = "refused"
                    return result
    except (OSError, ValueError, RuntimeError):
        if result["sent"] is False:
            raise
    try:
        result["observation"] = await readback(number, action, original)
    except (OSError, ValueError, RuntimeError):
        result["observation"] = "unavailable"
    if result.get("ef") in ("00", "FF") and result["observation"] == "target_observed":
        result["result"] = "confirmed"
    return result


# Only documented (code, restore) pairs get a hint. Events are panel-wide.
EVENT_HINTS = {
    (83, False): "invalid_codes", (461, False): "invalid_codes",
    (421, False): "access_denied", (421, True): "access_denied",
    (454, False): "arming_failed", (988, False): "arming_aborted",
    (1003, False): "arming_aborted",
}
CONTROL_EVENTS = {
    **EVENT_HINTS,
    (985, False): "exit_delay_started", (1007, False): "exit_delay_started",
    (1008, False): "exit_delay_started",
    (401, True): "armed", (401, False): "disarmed",
    (407, True): "armed_remotely", (407, False): "disarmed_remotely",
    (441, True): "armed_without_interior",
    (570, False): "zone_bypassed", (570, True): "zone_unbypassed",
}
REFUSAL_HINTS = {
    "01": "Verify the user code and prefix locally. Do not retry by guessing.",
    "02": "Check the account rights and assigned resources.",
    "11": "Review arming blockers at the keypad. The client never forces arming.",
    "12": "Check partition readiness, affected zones and troubles at the keypad.",
}
LOCAL_HINTS = {
    "active_indicators": "Review active indicators with the matching read-only check.",
    "service_or_trouble": "Check service mode and current faults.",
    "two_codes_required": "This client cannot complete a two-code operation.",
    "state_changed_or_expired": "The approval expired or the target changed. Inspect the current state.",
    "unsupported_function": "Check the device function against the supported types.",
}


def control_timeline(items):
    # Reverse log order, never sort by a minute-resolution panel clock.
    timeline = []
    for index in reversed(range(len(items))):
        item = items[index]
        kind = CONTROL_EVENTS.get((item["code"], item["restore"]))
        if kind:
            timeline.append({"item_index": index, "event": kind, "time": item["time"]})
    return timeline


def transport_reason(error):
    if isinstance(error, panel.BusyError):
        return "busy"
    if isinstance(error, panel.SilentReplyTimeout):
        return "no_reply"
    if isinstance(error, TimeoutError):
        return "timeout"
    return "connection_interrupted"


class EventReadFailure(Exception):
    def __init__(self, page, reason, retries):
        super().__init__(reason)
        self.detail = {"result": "read_failed", "page": page, "reason": reason, "retries": retries}


async def event_page(cursor, size, retries):
    # One extra session across the entire read. Discard any partial page.
    number = 1 if cursor is None else 2
    while True:
        try:
            return await reports.history(cursor, size, size, {}, False, False)
        except (ConnectionError, TimeoutError) as error:
            reason = transport_reason(error)
            if retries:
                raise EventReadFailure(number, reason, retries) from None
            retries.append({"page": number, "reason": reason})
            await asyncio.sleep(1)


async def recent_events(limit, allow_plaintext=False, *, codes=(), restore=None, diagnostics=False):
    selected = {reports.bounded(code, 0, 1023) for code in codes}
    endpoint(allow_plaintext)
    reports.bounded(limit, 1, 2 * reports.HISTORY_SIZE)
    size = min(limit, reports.HISTORY_SIZE)
    retries: list[dict] = []
    page = await event_page(None, size, retries)
    rows = list(page["items"])
    if limit > size and not page["end"]:
        cursor = page["next_cursor"]
        if not cursor:
            raise ValueError("Missing history continuation")
        remaining = limit - size
        page = await event_page(cursor, remaining, retries)
        rows.extend(page["items"])
    items = []
    for row in rows:
        variant = row["code"], row["restore"]
        if selected and row["code"] not in selected:
            continue
        if restore is not None and row["restore"] != restore:
            continue
        if diagnostics and variant not in EVENT_HINTS:
            continue
        items.append({
            **{k: row[k] for k in ("year_mod_4", "month", "day", "code", "restore")},
            "time": row["meaning"]["time"], "label": row["meaning"]["label"],
            "hint": EVENT_HINTS.get(variant),
        })
    timeline = control_timeline(items)
    return {"sent": False, "result": "checked", "scope": "panel", "scanned": len(rows),
            "end": page["end"], "retries": retries, "matched": len(items), "items": items,
            "control_timeline": timeline, "control_counts": dict(Counter(step["event"] for step in timeline))}


def diagnose(action, result):
    status = result["result"]
    if status == "confirmed":
        return result
    if status == "refused":
        ef = result["ef"]
        detail = {"stage": "panel", "reason": catalog.RESULTS[int(ef, 16)], "hint": REFUSAL_HINTS[ef]}
        if ef == "02" and action in RESOURCES:
            detail["right_to_check"] = RESOURCE_RIGHTS[RESOURCES[action][1]]
    elif status == "unknown":
        detail = {"stage": "verification",
                  "hint": "Check actual state at the keypad. Do not repeat the command automatically."}
        if result.get("ef") == "FF" and result.get("observation") == "unconfirmed":
            detail["hint"] = "Receipt only. Check actual state and permissions. The cause is unknown."
    else:
        detail = {"stage": "local", "hint": LOCAL_HINTS.get(status, "Check the current target state.")}
    return {**result, "diagnosis": detail}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["events", "check", "check_zone", "check_output", *COMMANDS, *RESOURCES])
    parser.add_argument("number", type=int, help="Target number, or number of recent events (1–32)")
    parser.add_argument("--accept-cleartext", action="store_true", help="Code travels unencrypted")
    parser.add_argument("--event-code", type=int, action="append", default=[], help="Events only: decimal 0–1023, repeatable")
    parser.add_argument("--restore", type=int, choices=(0, 1), help="Events only: exact R flag")
    parser.add_argument("--diagnostics-only", action="store_true", help="Events only: keep entries with diagnostic hints")
    args = parser.parse_args()
    if args.action != "events" and (args.event_code or args.restore is not None or args.diagnostics_only):
        parser.error("Event filters require the events action")
    try:
        if args.action == "events":
            print(asyncio.run(recent_events(
                args.number, args.accept_cleartext, codes=args.event_code,
                restore=args.restore, diagnostics=args.diagnostics_only)))
            return 0
        if args.action.startswith("check_"):
            print(asyncio.run(check_resource(args.action[6:], args.number, args.accept_cleartext)))
            return 0
        if args.action == "check":
            print(asyncio.run(check_partition(args.number, args.accept_cleartext)))
            return 0
        result = asyncio.run(execute(args.action, args.number, args.accept_cleartext))
    except EventReadFailure as error:
        print(error.detail)
        return 2
    except panel.PanelResultError as reply:
        # A write reply is consumed inside send_once. This EF interrupted a read.
        print({"result": "read_failed", "ef": f"{reply.code:02X}",
               "reason": catalog.RESULTS.get(reply.code)})
        return 2
    except (Exception, KeyboardInterrupt):
        if args.action == "events":
            print({"result": "read_failed", "reason": "invalid_input_response_or_interruption"})
            return 2
        print("Stopped. Check the keypad before any further action. No automatic retry.")
        return 2
    print(diagnose(args.action, result))
    return 0 if result["result"] == "confirmed" else 1


if __name__ == "__main__":
    sys.exit(main())
