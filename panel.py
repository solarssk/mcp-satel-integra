"""Small bounded client for the documented integration channel."""

import asyncio
import hmac
import secrets
from contextlib import asynccontextmanager, suppress
from datetime import datetime
import os
from pathlib import Path

import meanings

from satel_integra.const import (
    FRAME_END,
    FRAME_SPECIAL_BYTES,
    FRAME_SPECIAL_BYTES_REPLACEMENT,
    FRAME_START,
)
from satel_integra.encryption import EncryptedCommunicationHandler
from satel_integra.utils import checksum

MAPS = {
    "violations": (0x00, 16),
    "tamper": (0x01, 16),
    "alarms": (0x02, 16),
    "tamper_alarms": (0x03, 16),
    "alarm_memory": (0x04, 16),
    "tamper_memory": (0x05, 16),
    "bypassed": (0x06, 16),
    "armed_partitions": (0x0A, 4),
    "partition_alarms": (0x13, 4),
    "outputs": (0x17, 16),
    "doors": (0x18, 8),
    "doors_overdue": (0x19, 8),
    "zone_no_violation_trouble": (0x07, 16),
    "zone_long_violation_trouble": (0x08, 16),
    "partitions_armed_mode_2": (0x0B, 4),
    "partitions_armed_mode_3": (0x0C, 4),
    "partitions_first_code_entered": (0x0D, 4),
    "partition_entry_time": (0x0E, 4),
    "partition_exit_time_long": (0x0F, 4),
    "partition_exit_time_short": (0x10, 4),
    "partitions_temporarily_blocked": (0x11, 4),
    "partitions_guard_round_blocked": (0x12, 4),
    "partition_fire_alarms": (0x14, 4),
    "partition_alarm_memory": (0x15, 4),
    "partition_fire_alarm_memory": (0x16, 4),
    "partitions_with_violated_zones": (0x25, 4),
    "isolated_zones": (0x26, 16),
    "partitions_verified_alarms": (0x27, 4),
    "masked_zones": (0x28, 16),
    "masked_zones_memory": (0x29, 16),
    "partitions_armed_mode_1": (0x2A, 4),
    "partition_warning_alarms": (0x2B, 4),
}
DEVICES = {
    "partition": (0, 32),
    "zone": (1, 256),
    "output": (4, 256),
    "timer": (6, 64),
    "object": (15, 8),
    "expander": (3, 192),
    "keypad": (3, 210),
}
DEVICE_MIN = {"expander": 129, "keypad": 193}
DETAILS = {"zone": (5, 20), "partition": (16, 20), "output": (17, 21)}
lock = asyncio.Lock()


def crc(data):
    return checksum(data).to_bytes(2, "big")


def frame(data):
    body = (data + crc(data)).replace(
        FRAME_SPECIAL_BYTES, FRAME_SPECIAL_BYTES_REPLACEMENT
    )
    return FRAME_START + body + FRAME_END


def matching_response(body, command, size):
    return (
        len(body) == size + 3
        and body[0] == command
        and crc(body[:-2]) == body[-2:]
    )


class PanelResultError(ValueError):
    """A checksum-verified EF response, distinct from malformed frames."""

    def __init__(self, code: int):
        self.code = code
        super().__init__(f"ETHM result 0x{code:02X} instead of requested data")


class Decoder:
    """Incrementally decode a single bounded stream of ETHM frames."""

    def __init__(self, command, size):
        self.command = command
        self.size = size
        self.body = bytearray()
        self.synced = False
        self.escape = False

    def feed(self, byte):
        if self.synced and not self.body and byte == 0xFE:
            return None
        if self.escape:
            self.escape = False
            return self._escaped(byte)
        if byte == 0xFE:
            self.escape = True
        elif self.synced:
            self.body.append(byte)
        return None

    def _escaped(self, byte):
        if byte == 0xFE:
            self.synced = True
            self.body.clear()
        elif self.synced and byte == 0x0D:
            self.synced = False
            if matching_response(self.body, 0xEF, 1):
                raise PanelResultError(self.body[1])
            if matching_response(self.body, self.command, self.size):
                return bytes(self.body[1:-2])
        elif self.synced and byte == 0xF0:
            self.body.append(0xFE)
        else:
            self.body.clear()
            self.synced = False
        return None


class BusyError(ConnectionError):
    """The module already has an active session."""


async def receive(reader, command, size):
    decoder = Decoder(command, size)
    prefix = bytearray()
    for index in range(1024):
        byte = (await reader.readexactly(1))[0]
        if index < 4:
            prefix.append(byte)
        if prefix == b"Busy":
            raise BusyError("ETHM session busy")
        result = decoder.feed(byte)
        if result is not None:
            return result
    raise ValueError("No valid matching response")


def session():
    mode = os.getenv("SATEL_MODE")
    if mode == "isolated-plaintext":
        if os.getenv("SATEL_KEY_FILE"):
            raise ValueError("Remove SATEL_KEY_FILE or select encrypted mode")
        return None
    if mode != "encrypted":
        raise RuntimeError("Panel disabled. Select a transport explicitly.")
    try:
        key = Path(os.environ["SATEL_KEY_FILE"]).read_bytes().removesuffix(b"\n").removesuffix(b"\r")
    except (OSError, KeyError):
        raise RuntimeError("Cannot load ETHM integration key") from None
    if not 1 <= len(key) <= 12 or not key.strip() or not all(32 <= x <= 126 for x in key):
        raise ValueError("Invalid ETHM integration key file")
    return EncryptedCommunicationHandler(key.decode("ascii"))


async def encrypted_reply(reader, handler):
    length = (await reader.readexactly(1))[0]
    # Six session bytes and at least one seven-byte integration frame.
    prefix = await reader.readexactly(3) if length == ord("B") else b""
    if prefix == b"usy":
        raise BusyError("ETHM session busy")
    if length < 13:
        raise ValueError("Invalid encrypted ETHM packet size")
    packet = prefix + await reader.readexactly(length - len(prefix))
    try:
        data = handler.extract_data_from_pdu(packet)
    except (ValueError, RuntimeError, IndexError):
        # The upstream exception can include decoded data.
        raise ValueError("Encrypted ETHM response rejected") from None
    decoded = asyncio.StreamReader()
    decoded.feed_data(data)
    decoded.feed_eof()
    return decoded


class SilentReplyTimeout(TimeoutError):
    """Deadline expired while waiting for the first byte of a sent request."""


class ReplyReader:
    """Track only the read phase of this exchange, never its wire contents."""

    def __init__(self, reader):
        self.reader = reader
        self.waiting = False
        self.started = False

    async def readexactly(self, size):
        self.waiting = True
        data = await self.reader.readexactly(size)
        self.started = True
        return data


@asynccontextmanager
async def query_session():
    """Serialize a short sequence of reads under one connection and deadline."""
    handler = session()
    host = os.environ["SATEL_HOST"]
    port = int(os.environ["SATEL_PORT"])
    reply = None
    try:
        async with asyncio.timeout(9) as deadline, lock:
            reader, writer = await asyncio.open_connection(host, port, limit=2048)

            async def request(command, size, args=b""):
                nonlocal reply
                reply = ReplyReader(reader)
                result = await exchange(reply, writer, handler, command, size, args)
                reply = None
                return result

            try:
                yield request
            finally:
                writer.close()
                with suppress(OSError):
                    await asyncio.wait_for(writer.wait_closed(), timeout=1)
    except TimeoutError:
        if deadline.expired() and reply is not None and reply.waiting:
            if reply.started:
                raise ValueError("No valid matching response before deadline") from None
            raise SilentReplyTimeout("ETHM did not respond within the query budget") from None
        raise TimeoutError("ETHM did not respond within the query budget") from None
    except BusyError:
        raise
    except (asyncio.IncompleteReadError, OSError):
        raise ConnectionError("ETHM unavailable or response interrupted") from None


async def query(command, size, args=b""):
    async with query_session() as request:
        return await request(command, size, args)


async def exchange(reader, writer, handler, command, size, args=b""):
    request = frame(bytes([command]) + args)
    if handler:
        packet = handler.prepare_pdu(request)
        request = bytes([len(packet)]) + packet
    writer.write(request)
    await writer.drain()
    if handler:
        reader = await encrypted_reply(reader, handler)
    return await receive(reader, command, size)


def bits(data):
    return [i + 1 for i in range(len(data) * 8) if data[i // 8] & (1 << (i % 8))]


# Type code -> programmable limits (zones/outputs, partitions, objects).
LIMITS = {
    0: (24, 4, 1), 1: (32, 16, 4), 2: (64, 32, 8), 3: (128, 32, 8), 4: (128, 32, 8),
    66: (64, 32, 8), 67: (128, 32, 8), 72: (256, 32, 8), 132: (128, 32, 8),
}


def decode_inventory(data):
    width, partitions, objects = LIMITS.get(data[0], (None, None, None))
    return {
        "model_code": data[0],
        "firmware": data[1:4].decode("ascii"),
        "build_date": data[4:12].decode("ascii"),
        "language": data[12],
        "saved": data[13] == 255,
        "max_zones": width,
        "max_outputs": width,
        "max_partitions": partitions,
        "max_objects": objects,
    }


async def inventory():
    return decode_inventory(await query(0x7E, 14))


def decode_module(data):
    return {
        "firmware": data[:3].decode("ascii"),
        "build_date": data[3:11].decode("ascii"),
        "extended_masks": bool(data[11] & 1),
        "trouble_part_8": bool(data[11] & 2),
    }


async def inventory_with_module():
    info = None
    try:
        async with query_session() as request:
            info = decode_inventory(await request(0x7E, 14))
            info["module"] = decode_module(await request(0x7C, 12))
            info["module_status"] = "ok"
    except (TimeoutError, ConnectionError, ValueError) as error:
        if info is None:
            raise
        info["module"] = None
        if isinstance(error, BusyError):
            info["module_status"] = "busy"
        elif isinstance(error, TimeoutError):
            info["module_status"] = "timeout"
        elif isinstance(error, ConnectionError):
            info["module_status"] = "unavailable"
        else:
            info["module_status"] = "invalid_response"
    return info


async def require_masks(request):
    if not decode_module(await request(0x7C, 12))["extended_masks"]:
        raise ValueError("Module does not advertise 32-byte masks")


async def require_extended(request):
    if decode_inventory(await request(0x7E, 14))["max_zones"] != 256:
        raise ValueError("Panel does not advertise 256 resources")
    await require_masks(request)


async def extended_query(command, size, args):
    async with query_session() as request:
        await require_extended(request)
        return await request(command, size, args)


async def status(group, extended=False, suppressed=False):
    cmd, size = MAPS[group]
    if suppressed:
        if group != "armed_partitions":
            raise ValueError("Suppression applies only to armed partitions")
        cmd = 0x09
    if extended and size != 16:
        raise ValueError("Extended mode applies to zones and outputs only")
    read = extended_query if extended else query
    data = await read(cmd, size * (2 if extended else 1), b"\0" if extended else b"")
    report = {"group": group, "active": bits(data), "bit_capacity": len(data) * 8}
    if suppressed:
        report["suppressed_requested"] = True
    return report


def device_details(kind, data, max_objects):
    if kind == "output":
        return {"duration_seconds": int.from_bytes(data[19:], "big") / 10}
    field, limit = ("partition", 32) if kind == "zone" else ("object", max_objects)
    if not 1 <= data[19] <= limit:
        raise ValueError("Invalid resource assignment")
    return {field: data[19]}


async def device(kind, number, details=False):
    code, maximum = DEVICES[kind]
    if not DEVICE_MIN.get(kind, 1) <= number <= maximum:
        raise ValueError("Invalid device number")
    if details and kind not in DETAILS:
        raise ValueError("Details require a zone, partition or output")
    code, size = DETAILS[kind] if details else (code, 19)
    # EE bus IDs above 128 are not extended zone/output numbers.
    read = extended_query if number > 128 and kind not in DEVICE_MIN else query
    key = bytes([code, number % 256])
    if kind in ("partition", "object"):
        async with query_session() as request:
            info = decode_inventory(await request(0x7E, 14))
            maximum = info["max_objects" if kind == "object" else "max_partitions"]
            if maximum is None or number > maximum:
                raise ValueError("Selection exceeds known panel capacity")
            data = await request(0xEE, size, key)
            return decode_device(kind, number, key, data, details, info["max_objects"])
    data = await read(0xEE, size, key)
    return decode_device(kind, number, key, data, details)


def decode_device(kind, number, key, data, details, max_objects=8):
    if data[:2] != key:
        raise ValueError("Wrong device returned")
    return {
        "kind": kind,
        "number": number,
        "function": data[2],
        **(device_details(kind, data, max_objects) if details else {}),
        "name": data[3:19]
        .decode(os.getenv("SATEL_ENCODING", "cp1250"), "replace")
        .rstrip(" \0"),
    }


async def system_status():
    return decode_system(await query(0x1A, 9))


def decode_system(data):
    try:
        # Seven BCD bytes represent local wall-clock time, not UTC.
        local_time = datetime.strptime(data[:7].hex(), "%Y%m%d%H%M%S").isoformat()
    except ValueError:
        local_time = None
    weekday = data[7] & 7
    return {
        "local_time": local_time,
        "clock_valid": local_time is not None,
        "weekday_monday_zero": weekday if weekday < 7 else None,
        "panel_type_nibble": data[8] & 15,
        "service_mode": bool(data[7] & 0x80),
        "troubles": bool(data[7] & 0x40),
        "acu_100_present": bool(data[8] & 0x80),
        "int_rx_present": bool(data[8] & 0x40),
        "troubles_memory": bool(data[8] & 0x20),
        "grade_2_or_3": bool(data[8] & 0x10),
    }


async def _measurement(command, number, request=None):
    if not 1 <= number <= 256:
        raise ValueError("Invalid resource number")
    read = request or (extended_query if number > 128 else query)
    key = number % 256
    data = await read(command, 3, bytes([key]))
    if data[0] != key:
        raise ValueError("Wrong measurement resource returned")
    value = int.from_bytes(data[1:], "big")
    return None if value == 0xFFFF else value


async def temperature(number, request=None):
    raw = await _measurement(0x7D, number, request)
    return {"zone": number, "celsius": None if raw is None else raw / 2 - 55}


async def output_power(number, request=None):
    raw = await _measurement(0x7B, number, request)
    return {"output": number, "watts": None if raw is None else raw / 10}


# Continuations are valid only in the issuing process and log domain.
_CURSOR_KEY = secrets.token_bytes(32)


def sign_cursor(value, domain):
    tag = hmac.digest(_CURSOR_KEY, f"{domain}:{value}".encode(), "sha256")
    return value + ":" + tag.hex()


def open_cursor(cursor, domain):
    if len(cursor) > 13000:
        raise ValueError("Oversized event cursor")
    start = "00ffff" if domain == "grade" else "ffffff"
    if cursor.lower() == start:
        return start
    value = cursor.partition(":")[0]
    if not cursor.isascii() or not hmac.compare_digest(cursor, sign_cursor(value, domain)):
        raise ValueError("Invalid or expired event cursor")
    return value


def event_cursor(cursor, grade=False):
    if len(cursor) != 6 or not all(c in "0123456789abcdefABCDEF" for c in cursor):
        raise ValueError("Expected six hexadecimal digits")
    key = bytes.fromhex(cursor)
    if key == (b"\xff\xff\xff" if grade else b"\x00\xff\xff"):
        raise ValueError("Wrong log marker")
    return key


async def event(cursor, describe=False, explain=False, short=False):
    key = event_cursor(open_cursor(cursor, "single"))
    if describe:
        record = await described_event(key, explain, short)
    else:
        record = decode_event(await query(0x8C, 14, key), key, explain)
    if not record.get("end"):
        previous = event_cursor(record["previous"])
        if previous in (key, b"\xff\xff\xff"):
            raise ValueError("Event cursor did not advance")
        record["previous"] = sign_cursor(record["previous"], "single")
    return record


def decode_event(d, key, explain=False, grade=False):
    if d[11:] != key:
        raise ValueError("Wrong event returned")
    if not (d[0] if grade else d[0] & 32):
        return {"end": True}
    report = {
        "year_mod_4": d[0] >> 6,
        "month": d[2] >> 4,
        "day": d[1] & 31,
        "minutes": (d[2] & 15) * 256 + d[3],
        "category": d[1] >> 5,
        "partition_bits": d[4] >> 3,
        "restore": bool(d[4] & 4),
        "code": (d[4] & 3) * 256 + d[5],
        "source": d[6],
        "previous": d[8:11].hex(),
    }
    if explain:
        if not d[0] & 16:
            raise ValueError("Event slot has no event present")
        report["meaning"] = meanings.event(report, d)
    return report


async def described_event(key, explain=False, short=False):
    record = None
    try:
        async with query_session() as request:
            record = decode_event(await request(0x8C, 14, key), key, explain)
            if not record.get("end"):
                record.update(await event_text(
                    record["code"], record["restore"], request, short
                ))
    except (ValueError, OSError, LookupError, RuntimeError):
        if record is None or record.get("end"):
            raise
        record.update(description=None, description_meta=None)
    return record


async def event_text(code, restore, request=None, short=False):
    key = ((0 if short else 0x8000) | (int(restore) << 10) | code).to_bytes(2, "big")
    read = query if request is None else request
    data = await read(0x8F, 21 if short else 51, key)
    if data[:2] != key:
        raise ValueError("Wrong event description returned")
    text = data[5:].decode(os.getenv("SATEL_ENCODING", "cp1250"), "replace").rstrip(" \0")
    meta = meanings.description_meta(code, restore, data[2], int.from_bytes(data[3:5], "big"))
    return {"description": text, "description_meta": meta}


SYSTEM_BITS = {
    325: "keypad_supply", 326: "expander_supply", 327: "panel_battery",
    328: "panel_ac", 332: "clock", 334: "battery_missing",
    343: "ram", 344: "restart_memory",
}


# The historical blocks are not always the same length or layout as current ones.
TROUBLE_SIZES = (47, 26, 60, 30, 31)
TROUBLE_MEMORY_SIZES = (47, 39, 60, 30, 48)


def bcd_code(data):
    value = data.hex()
    return int(value) if value.isdecimal() else None


EXTRA_BLOCKS = {
    6: ((0x2C, 45), (0x2E, 45)),
    7: ((0x2D, 47), (0x2F, 48)),
    8: ((0x30, 64), (0x31, 64)),
}


def gsm_errors(data):
    codes = []
    flags = bytearray(data)
    for address in range(8):
        start = address * 8 + 4
        codes.append({"address": address, "sim1": bcd_code(data[start:start + 2]),
                      "sim2": bcd_code(data[start + 2:start + 4])})
        flags[start:start + 4] = bytes(4)
    return codes, flags


async def additional_troubles(part, memory, explain):
    command, size = EXTRA_BLOCKS[part][memory]
    async with query_session() as request:
        if part == 8:
            if not decode_module(await request(0x7C, 12))["trouble_part_8"]:
                raise ValueError("Module does not advertise INT-GSM fault reports")
        else:
            await require_extended(request)
        data = await request(command, size)
    fields = {}
    if part == 8:
        fields["sim_errors"], data = gsm_errors(data)
    if part == 7 and not memory:
        fields["jam_levels"] = list(data[32:])
        data = data[:32]
    flags = bits(data)
    items = [meanings.additional_fault(part, memory, bit) for bit in flags]
    result = {"part": part, "memory": memory, "set_bits": flags, "conditions": [],
              "unmapped_bits": [v["bit"] for v in items if v["label"] is None], **fields}
    if explain:
        result["meaning"] = {"scope": "Pamięć awarii" if memory else "Bieżące awarie",
                             "items": items}
    return result


async def troubles(part, memory=False, explain=False):
    if part in EXTRA_BLOCKS:
        return await additional_troubles(part, memory, explain)
    if not 1 <= part <= 5:
        raise ValueError("Invalid trouble block")
    sizes = TROUBLE_MEMORY_SIZES if memory else TROUBLE_SIZES
    command = (0x1F if memory else 0x1A) + part
    data = await query(command, sizes[part - 1])
    return decode_troubles(part, memory, data, explain)


def decode_troubles(part, memory, data, explain):
    # Historical block 2 ends with two numeric BCD values, not fault flags.
    numeric_codes = {}
    if memory and part == 2:
        numeric_codes = {
            "sim_cme_error": bcd_code(data[-4:-2]),
            "sim_cme_error_memory": bcd_code(data[-2:]),
        }
        data = data[:-4]
    flags = bits(data)
    names = SYSTEM_BITS if part == 1 else {}
    report = {
        "part": part,
        "memory": memory,
        "set_bits": flags,
        "conditions": [names[i] for i in flags if i in names],
        "unmapped_bits": [i for i in flags if i not in names],
        **numeric_codes,
    }
    if explain:
        report["meaning"] = meanings.troubles(report, data)
    return report
