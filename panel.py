"""Small bounded client for the documented integration channel."""

import asyncio
import os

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
}
DEVICES = {
    "partition": (0, 32),
    "zone": (1, 256),
    "output": (4, 256),
    "timer": (6, 64),
    "object": (15, 8),
}
lock = asyncio.Lock()


def crc(data):
    value = 0x147A
    for byte in data:
        value = (((value << 1) | (value >> 15)) & 65535) ^ 65535
        value = (value + (value >> 8) + byte) & 65535
    return value.to_bytes(2, "big")


def frame(data):
    body = (data + crc(data)).replace(b"\xfe", b"\xfe\xf0")
    return b"\xfe\xfe" + body + b"\xfe\r"


async def receive(reader, command, size):
    body = bytearray()
    synced = escape = False
    for _ in range(1024):
        b = (await reader.readexactly(1))[0]
        if escape:
            escape = False
            if b == 0xFE:
                synced = True
                body.clear()
                continue
            if not synced:
                continue
            if not body and b == command:
                body.append(b)
                continue
            if b == 0x0D:
                if (
                    len(body) == size + 3
                    and body[0] == command
                    and crc(body[:-2]) == body[-2:]
                ):
                    return bytes(body[1:-2])
                synced = False
                body.clear()
                continue
            if b == 0xF0:
                body.append(0xFE)
            else:
                body.clear()
                if b != command:
                    continue
                body.append(b)
        elif b == 0xFE:
            escape = True
        elif synced:
            body.append(b)
    raise ValueError("No valid matching response")


async def query(command, size, args=b""):
    if os.getenv("SATEL_MODE") != "isolated-plaintext":
        raise RuntimeError("Panel disabled. Encrypted operation is not implemented.")
    host = os.environ["SATEL_HOST"]
    port = int(os.environ["SATEL_PORT"])
    async with asyncio.timeout(9), lock:
        reader, writer = await asyncio.open_connection(host, port, limit=2048)
        try:
            writer.write(frame(bytes([command]) + args))
            await writer.drain()
            return await receive(reader, command, size)
        finally:
            writer.close()
            await writer.wait_closed()


def bits(data):
    return [i + 1 for i in range(len(data) * 8) if data[i // 8] & (1 << (i % 8))]


async def status(group, extended=False):
    cmd, size = MAPS[group]
    if extended and size != 16:
        raise ValueError("Extended mode applies to zones and outputs only")
    data = await query(cmd, size * (2 if extended else 1), b"\0" if extended else b"")
    return dict(group=group, active=bits(data), bit_capacity=len(data) * 8)


async def device(kind, number):
    code, maximum = DEVICES[kind]
    if not 1 <= number <= maximum:
        raise ValueError("Invalid device number")
    key = bytes([code, number % 256])
    data = await query(0xEE, 19, key)
    if data[:2] != key:
        raise ValueError("Wrong device returned")
    return dict(
        kind=kind,
        number=number,
        function=data[2],
        name=data[3:]
        .decode(os.getenv("SATEL_ENCODING", "cp1250"), "replace")
        .rstrip(" \0"),
    )


async def event(cursor):
    if len(cursor) != 6 or not all(c in "0123456789abcdefABCDEF" for c in cursor):
        raise ValueError("Expected six hexadecimal digits")
    key = bytes.fromhex(cursor)
    if key == b"\x00\xff\xff":
        raise ValueError("Only standard log supported")
    d = await query(0x8C, 14, key)
    if d[11:] != key:
        raise ValueError("Wrong event returned")
    if not d[0] & 32:
        return {"end": True}
    return dict(
        year_mod_4=d[0] >> 6,
        month=d[2] >> 4,
        day=d[1] & 31,
        minutes=(d[2] & 15) * 256 + d[3],
        category=d[1] >> 5,
        partition_bits=d[4] >> 3,
        restore=bool(d[4] & 4),
        code=(d[4] & 3) * 256 + d[5],
        source=d[6],
        previous=d[8:11].hex(),
    )
