"""One partition, one operator, at most one write. Excluded from the MCP image."""

import argparse
import asyncio
import getpass
import ipaddress
import os
import sys
import time
import warnings

import insights
import panel
import reports

COMMANDS = {"arm_mode_0": 0x80, "arm_mode_1": 0x81, "arm_mode_2": 0x82,
            "arm_mode_3": 0x83, "disarm": 0x84}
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


async def sample(number, action, original):
    async with panel.query_session() as request:
        current = await observe(request, number)
    if current[:2] != original[:2]:
        return "identity_or_settings_changed"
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


async def execute(action, number, allow_plaintext=False):
    if action not in COMMANDS or type(number) is not int:
        raise ValueError("Invalid action or partition")
    reports.bounded(number, 1, 32)
    address = endpoint(allow_plaintext)
    async with panel.query_session() as request:
        original = await observe(request, number)
    reason = refusal(original, action)
    if reason:
        return {"sent": False, "result": reason}
    expires = time.monotonic() + 60
    code = authorize(f"{address} {action} {number}")
    payload = code + (1 << (number - 1)).to_bytes(4, "little")
    return await send_once(action, number, original, address, allow_plaintext, expires, payload)


async def send_once(action, number, original, address, allow_plaintext, expires, payload):
    result = {"sent": False, "result": "state_changed_or_expired"}
    refusals = REFUSALS if action == "disarm" else ARM_REFUSALS
    try:
        async with panel.query_session() as request:
            current = await observe(request, number)
            if current != original or endpoint(allow_plaintext) != address or time.monotonic() >= expires:
                return result
            result = {"sent": None, "result": "unknown"}
            try:
                # The decoder surfaces every checksum-verified EF as PanelResultError.
                await request(COMMANDS[action], 1, payload)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", *COMMANDS])
    parser.add_argument("partition", type=int)
    parser.add_argument("--accept-cleartext", action="store_true", help="Code travels unencrypted")
    args = parser.parse_args()
    try:
        if args.action == "check":
            print(asyncio.run(check_partition(args.partition, args.accept_cleartext)))
            return 0
        result = asyncio.run(execute(args.action, args.partition, args.accept_cleartext))
    except (Exception, KeyboardInterrupt):
        print("Stopped. Check the keypad before any further action. No automatic retry.")
        return 2
    print(result)
    return 0 if result["result"] == "confirmed" else 1


if __name__ == "__main__":
    sys.exit(main())
