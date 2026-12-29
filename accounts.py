"""Opt-in account reads for one authorized operator per server instance."""

import asyncio
import os
from pathlib import Path

import panel

RIGHTS = (
    "arm", "disarm", "clear_partition_alarms", "clear_object_alarms",
    "clear_system_alarms", "defer_arming", "change_code", "edit_users",
    "bypass_zones", "set_clock", "view_troubles", "view_events",
    "reset_zones", "change_options", "tests", "downloading",
    "always_disarm", "clear_voice_messages", "guardx", "access_blocked_partitions",
    "enter_first_code", "enter_second_code", "control_outputs", "clear_latched_outputs",
)
TYPES = ("normal", "single", "renewable", "nonrenewable", "duress", "mono", "bi",
         "temporary_block", "cash_machine", "guard", "schedule")
COMMANDS = {"user": (0xE1, 28), "users": (0xE2, 61), "locks": (0xE3, 9)}
LABELS = {"user_label": (2, 20, 255), "telephone_label": (7, 19, 16)}


def enabled():
    return os.getenv("SATEL_MODE") == "encrypted" and bool(os.getenv("SATEL_ACCOUNT_READS"))


def credential():
    try:
        digits = Path(os.environ["SATEL_ACCOUNT_CODE_FILE"]).read_bytes().removesuffix(b"\n").removesuffix(b"\r")
    except (OSError, KeyError):
        raise ValueError("Account credential unavailable") from None
    if not 4 <= len(digits) <= 16 or not digits.isdigit():
        raise ValueError("Invalid account credential")
    return bytes.fromhex(digits.decode("ascii").ljust(16, "F"))


class AccountGuard:
    """One credential per process. No MCP operation can clear a rejection."""

    def __init__(self):
        self.lock = asyncio.Lock()
        self.blocked = False

    async def query(self, command, size, suffix=b""):
        async with asyncio.timeout(9), self.lock:
            if self.blocked:
                raise ValueError("Account reads stopped. Operator restart required")
            args = credential() + suffix
            async with panel.query_session() as request:
                try:
                    return await request(command, size, args)
                except panel.PanelResultError as error:
                    # Latch before session cleanup, even if closing is interrupted.
                    if error.code in (0x01, 0x05):
                        self.blocked = True
                        raise ValueError("Credential rejected. Operator restart required") from None
                    raise


guard = AccountGuard()


def label(data):
    return data.decode(os.getenv("SATEL_ENCODING", "cp1250"), "replace").rstrip(" \0")


def profile(data, own):
    number = data[0]
    if not (1 <= number <= 248 or number == 255):
        raise ValueError("Invalid account number")
    # E0 bytes 1..2 may contain a telephone code. Never return them.
    offset = 3 if own else 1
    flags = data[offset + 4]
    kind = flags & 15
    rights = [RIGHTS[i - 1] for i in panel.bits(data[-20:-17])]
    for active, name in ((flags & 32, "isolate_zones"), (data[-1] & 128, "simple_user"),
                         (data[-1] & 64, "master")):
        if active:
            rights.append(name)
    return {
        "number": number, "name": label(data[-17:-1]),
        "partitions": panel.bits(data[offset:offset + 4]),
        "object": None if number == 255 else (data[-1] & 7) + 1,
        "type_code": kind, "type": TYPES[kind] if kind < len(TYPES) else None,
        "time": data[offset + 5], "temporary_time": data[7] if not own and kind == 10 else None,
        "rights": rights,
    }


async def read_label(view, number):
    kind, size, maximum = LABELS[view]
    if not 1 <= number <= maximum:
        raise ValueError("Invalid label slot")
    key = bytes([kind, number])
    data = await panel.query(0xEE, size, key)
    if data[:2] != key:
        raise ValueError("Wrong label returned")
    return {"number": number, "name": label(data[3:19])}


async def read(view, number):
    selector = view if number is None else f"{view}:{number}"
    if not enabled() or selector not in os.environ["SATEL_ACCOUNT_READS"].split(","):
        raise ValueError("Account read not enabled for this selection")
    if view == "self":
        if number is not None:
            raise ValueError("Self does not take a number")
        return profile(await guard.query(0xE0, 29), True)
    if number is None:
        raise ValueError("Slot required")
    if view in LABELS:
        return await read_label(view, number)
    if view not in COMMANDS or not 1 <= number <= 248:
        raise ValueError("Invalid account selection")
    command, size = COMMANDS[view]
    data = await guard.query(command, size, bytes([number]))
    if data[0] != number:
        raise ValueError("Wrong account returned")
    if view == "user":
        return profile(data, False)
    if view == "users":
        return {"number": number, "existing": panel.bits(data[1:31]), "editable": panel.bits(data[31:])}
    return {"number": number, "lock_bits": panel.bits(data[1:])}
