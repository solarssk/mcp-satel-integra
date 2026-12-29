"""Exercise the candidate image with a loopback-only ETHM peer in either mode."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
from unittest.mock import patch

import httpx
import panel
from satel_integra.encryption import EncryptedCommunicationHandler as Handler

INIT = {
    "protocolVersion": "2025-11-25",
    "capabilities": {},
    "clientInfo": {"name": "synthetic-image-smoke", "version": "1"},
}
RESPONSES = {
    b"\x7e": b"\x7e\x03" + b"12320230101" + b"\x00\xff",
    b"\x7c": b"\x7c" + b"20520250101\x01",
    b"\x09": bytes.fromhex("09 01 00 00 00"),
    bytes.fromhex("8c00ffff"): bytes.fromhex("8c 10 41 c2 00 0d 02 07 00 01 02 03 00 ff ff"),
    b"\x0a": b"\x0a\x01\x02\x00\x00",
    b"\xee\x05\x01": b"\xee\x05\x01\x07" + b"Demo sensor".ljust(16) + b"\x02",
    b"\x8c\xff\xff\xff": b"\x8c" + bytes.fromhex("30 41 c2 00 0d 02 07 00 03 02 01 ff ff ff"),
    b"\x8f\x85\x02": b"\x8f\x85\x02" + bytes.fromhex("02 0005") + b"Demo event".ljust(46),
    b"\x1b": b"\x1b" + bytes(47),
    b"\x1a": b"\x1a" + bytes.fromhex("20320229123456 00 00"),
    b"\x7d\x01": b"\x7d\x01\x00\x87",
    b"\x7b\x01": b"\x7b\x01\x00\x64",
}
PARTITION = b"\xee\x13\x02"
RESPONSES[PARTITION] = PARTITION + b"\x01" + b"Fixture".ljust(16) + bytes.fromhex("01 14 03 8001 01000080")
RESPONSES[b"\x7f"] = b"\x7f\x01" + bytes(4)
RESPONSES[b"\x8c\x01\x02\x03"] = b"\x8c" + bytes(11) + b"\x01\x02\x03"
STATUS_IDS = [*range(7), 10, 19, 23, 24, 25, 7, 8, *range(11, 19), 20, 21, 22, *range(37, 44)]
for cmd in STATUS_IDS:
    length = 16 if cmd in {*range(9), 23, 38, 40, 41} else 8 if cmd in (24, 25) else 4
    RESPONSES.setdefault(bytes([cmd]), bytes([cmd]) + bytes(length))
for cmd, length in enumerate([47, 26, 60, 30, 31, 47, 39, 60, 30, 48], 27):
    RESPONSES[bytes([cmd])] = bytes([cmd]) + bytes(length)
RESPONSES[b"\x17"] = b"\x17\x04" + bytes(15)
RESPONSES[b"\xee\x11\x03"] = b"\xee\x11\x03\x19" + b"Fixture".ljust(16) + b"\x00\x64"
RESPONSES[b"\xee\x10\x02"] = b"\xee\x10\x02\x01" + b"Fixture".ljust(16) + b"\x01"
RESPONSES[b"\x8c\x03\x02\x01"] = b"\x8c" + bytes.fromhex("30 41 c2 00 08 82 01 00 01 02 03 03 02 01")
CALLS = {
    "capabilities": {},
    "explain_code": {"domain": "output", "code": 25},
    "panel_info": {"include_module": True, "explain": True},
    "get_status": {"group": "armed_partitions", "explain": True},
    "get_device": {"kind": "zone", "number": 1, "details": True, "explain": True},
    "get_event": {"cursor": "ffffff", "describe": True, "explain": True},
    "get_troubles": {"part": 1, "memory": False, "explain": True},
    "get_system_status": {"explain": True},
    "get_temperature": {"number": 1},
    "get_output_power": {"number": 1},
    "list_profiles": {},
    "run_profile": {"name": "demo_report"},
    "search_catalog": {"query": "masked_zones", "domain": "status"},
    "get_inventory": {"kind": "zone", "start": 1, "limit": 1, "details": True},
    "get_partition_settings": {"number": 2, "dependencies": True},
    "get_event_history": {"code": 258, "restore": True},
    "get_status_report": {"groups": ["armed_partitions", "doors"]},
    "get_diagnostics": {"include_memory": True},
    "get_changed_reports": {},
    "get_resource_report": {"kind": "output", "numbers": [3], "details": True},
    "get_active_devices": {"group": "outputs", "details": True},
    "get_measurements": {"zones": [1], "outputs": [1]},
    "get_status_delta": {"previous": {"outputs": [5]}},
    "get_resource_history": {"kind": "zone", "number": 1, "from_minute": 510},
    "get_zone_map": {"numbers": [1]},
    "get_alarm_report": {"include_memory": True},
    "get_fault_report": {"parts": [2, 3], "include_memory": True},
    "preview_partition_control": {"action": "disarm", "partitions": [1]},
}
PROFILE = {"group": "armed_partitions", "numbers": [1], "extended": False}
EXPECTED = {
    "capabilities": {"configured": True, "panel_writes": False, "profile_edit": False},
    "explain_code": {"label": "Przełącznik bistabilny (zmiana stanu)"},
    "panel_info": {"max_zones": 128, "module_status": "ok"},
    "get_status": {"active": [1, 10], "bit_capacity": 32},
    "get_device": {"name": "Demo sensor", "function": 7, "partition": 2},
    "get_event": {"code": 258, "description": "Demo event"},
    "get_troubles": {"conditions": [], "set_bits": []},
    "get_system_status": {"clock_valid": True, "local_time": "2032-02-29T12:34:56"},
    "get_temperature": {"celsius": 12.5},
    "get_output_power": {"watts": 10.0},
    "list_profiles": {"demo_report": PROFILE},
    "run_profile": {"active": [1]},
    "search_catalog": {"total": 2},
    "get_inventory": {"count": 1, "next_start": 2},
    "get_partition_settings": {"object": 1, "timer_or_partition_bits": [1, 32]},
    "get_event_history": {"matched": 1, "scanned": 2, "end": True},
    "get_status_report": {},
    "get_diagnostics": {"reports_read": 32, "sequential": True},
    "get_changed_reports": {"changes": [{"command": "0x00", "report": "violations"}]},
    "get_resource_report": {"kind": "output", "groups_read": ["outputs"]},
    "get_active_devices": {"kind": "output", "total_active": 1},
    "get_measurements": {"temperatures": [{"zone": 1, "celsius": 12.5}],
                         "output_powers": [{"output": 1, "watts": 10.0}]},
    "get_status_delta": {"changed": True, "baseline": {"outputs": [3]}},
    "get_resource_history": {"kind": "zone", "number": 1, "matched": 1, "end": True},
    "get_zone_map": {"object_ids": [1], "object_details": []},
    "get_alarm_report": {"sequential": True},
    "get_fault_report": {"parts_read": [2, 3]},
    "preview_partition_control": {"preview_only": True, "executed": False},
}


class Peer:
    """Only reply to the fixed, synthetic read requests."""

    def __init__(self, mode):
        self.mode = mode
        self.requests = []
        self.sessions = []
        self.errors = []

    async def handle(self, reader, writer):
        requests = []
        self.sessions.append(requests)
        try:
            handler = None
            if self.mode == "encrypted":
                # One handler and rolling sequence per TCP connection.
                with patch.object(Handler, "next_id_s", 0):
                    handler = Handler("synthetic")
            while True:
                decoded = await self.read_request(reader, handler)
                if decoded is None:
                    break
                matches = [(request, response) for request, response in RESPONSES.items()
                           if (decoded.startswith(panel.frame(request)) if handler
                               else decoded == panel.frame(request))]
                if len(matches) != 1:
                    raise ValueError("Unexpected synthetic request")
                request, response = matches[0]
                self.requests.append(request)
                requests.append(request)
                wire = panel.frame(response)
                if handler:
                    pdu = handler.prepare_pdu(wire)
                    wire = bytes([len(pdu)]) + pdu
                writer.write(wire[:4])
                await writer.drain()
                await asyncio.sleep(0)
                writer.write(wire[4:])
                await writer.drain()
        except Exception as error:
            self.errors.append(type(error).__name__)
        finally:
            writer.close()
            await writer.wait_closed()

    @staticmethod
    async def read_request(reader, handler):
        if handler:
            size = await reader.read(1)
            if not size:
                return None
            return handler.extract_data_from_pdu(await reader.readexactly(size[0]))
        try:
            # Consume the header first. Command 0D next to the second FE
            # otherwise looks like a terminator to readuntil().
            header = await reader.readexactly(2)
            if header != panel.FRAME_START:
                raise ValueError("Missing request header")
            return header + await reader.readuntil(panel.FRAME_END)
        except asyncio.IncompleteReadError as error:
            if error.partial:
                raise
            return None


def request(method, params=None, number=None):
    value = {"jsonrpc": "2.0", "method": method}
    if params is not None:
        value["params"] = params
    if number is not None:
        value["id"] = number
    return value


ACCOUNT_ARGS = [
    {"view": "self"}, {"view": "user", "number": 1}, {"view": "users", "number": 1},
    {"view": "locks", "number": 1}, {"view": "user_label", "number": 1},
    {"view": "telephone_label", "number": 1},
]
FIXTURE_CODE = bytes.fromhex("1234ffffffffffff")
ACCOUNT_RESPONSES = {
    bytes([224]) + FIXTURE_CODE: bytes.fromhex("e0 01 9876") + bytes(9) + b"Fixture".ljust(16) + bytes(1),
    bytes([225]) + FIXTURE_CODE + bytes([1]): bytes([225, 1]) + bytes(10) + b"Fixture".ljust(16) + bytes(1),
    bytes([226]) + FIXTURE_CODE + bytes([1]): bytes([226, 1, 1]) + bytes(59),
    bytes([227]) + FIXTURE_CODE + bytes([1]): bytes([227, 1, 1]) + bytes(7),
    bytes([238, 2, 1]): bytes([238, 2, 1, 0]) + b"Fixture".ljust(16) + bytes([128]),
    bytes([238, 7, 1]): bytes([238, 7, 1, 0]) + b"Fixture".ljust(16),
}


async def exercise(call, restricted):
    result = await call(request("initialize", INIT, 1))
    assert "serverInfo" in result["result"]
    await call(request("notifications/initialized"))
    result = await call(request("tools/list", {}, 2))
    tools = result["result"]["tools"]
    expected = set(CALLS) | ({"get_account"} if restricted else set())
    assert len(tools) == len(expected)
    assert {tool["name"] for tool in tools} == expected
    assert all(tool["annotations"]["readOnlyHint"] for tool in tools)
    payloads = {}
    for number, (name, arguments) in enumerate(CALLS.items(), 3):
        reply = await call(request("tools/call", {"name": name, "arguments": arguments}, number))
        result = reply["result"]
        assert not result.get("isError"), name
        payload = result.get("structuredContent") or json.loads(result["content"][0]["text"])
        assert all(payload.get(key) == value for key, value in EXPECTED[name].items()), name
        payloads[name] = payload
    assert payloads["get_device"]["meaning"]["resource"] == "Wejście"
    assert payloads["get_status"]["meaning"]["label"] == "Czuwające strefy"
    meta = payloads["get_event"]["description_meta"]
    assert meta["long_kind"] == 2 and meta["catalog_match"] is None
    assert meta["short_fields"] == ["partition", "user"]
    assert payloads["get_event"]["meaning"]["time"] == "08:32"
    assert payloads["get_event"]["meaning"]["label"] is None
    assert payloads["panel_info"]["meaning"]["model"] == "INTEGRA 128"
    assert payloads["get_troubles"]["meaning"]["items"] == []
    assert payloads["get_system_status"]["meaning"]["troubles"] == "Brak sygnalizacji awarii"
    assert "name" not in payloads["get_inventory"]["items"][0]
    assert payloads["get_partition_settings"]["auto_arm_deferral"]["state"] == "running"
    assert payloads["get_status_report"]["reports"]["armed_partitions"]["active"] == [1, 10]
    assert "source" not in payloads["get_event_history"]["items"][0]["meaning"]
    assert len(payloads["get_diagnostics"]["stored_faults"]) == 5
    assert set(payloads["get_diagnostics"]["active_reports"]) == {"armed_partitions", "outputs"}
    assert payloads["get_resource_report"]["items"][0]["current"][0]["group"] == "outputs"
    assert payloads["get_active_devices"]["items"][0]["duration_seconds"] == 10.0
    assert payloads["get_status_delta"]["differences"]["outputs"]["removed"] == [5]
    assert payloads["get_resource_history"]["items"][0]["meaning"]["label"] == "Alarm włamaniowy"
    assert payloads["get_zone_map"]["zones"][0]["object"] == 1
    assert payloads["get_alarm_report"]["memory"]["zone"]["numbers"] == []
    assert payloads["get_fault_report"]["current"]["indicators"] == 0
    assert payloads["capabilities"]["grade_history_enabled"]
    for index, (name, args) in enumerate((
        ("get_status", {"group": "armed_partitions", "suppressed": True}),
        ("get_event_history", {"grade": True}),
    ), 100):
        reply = await call(request("tools/call", {"name": name, "arguments": args}, index))
        result = reply["result"]
        assert not result.get("isError"), name
        payloads[index] = result.get("structuredContent") or json.loads(result["content"][0]["text"])
    assert payloads[100]["active"] == [1] and payloads[100]["suppressed_requested"]
    assert payloads[101]["log"] == "grade_2_3" and payloads[101]["matched"] == 1 and payloads[101]["end"]
    # Each transport launches a separate process with its own cursor key.
    assert payloads["get_event"].pop("previous").startswith("030201:")
    if restricted:
        for index, args in enumerate(ACCOUNT_ARGS, 110):
            reply = await call(request("tools/call", {"name": "get_account", "arguments": args}, index))
            result = reply["result"]
            assert not result.get("isError") and "9876" not in json.dumps(result)
            payloads[index] = result.get("structuredContent") or json.loads(result["content"][0]["text"])
        assert payloads[110]["name"] == payloads[111]["name"] == "Fixture"
        assert payloads[112]["existing"] == payloads[113]["lock_bits"] == [1]
        assert payloads[114]["name"] == payloads[115]["name"] == "Fixture"
    return payloads


async def stop(process):
    if process.returncode is None:
        process.terminate()
        try:
            await asyncio.wait_for(process.wait(), 4)
        except TimeoutError:
            process.kill()
            await process.wait()


async def stdio(env):
    process = await asyncio.create_subprocess_exec(
        sys.executable, "server.py", env=env,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
    )

    async def call(value):
        process.stdin.write((json.dumps(value) + "\n").encode())
        await process.stdin.drain()
        if "id" not in value:
            return None
        reply = json.loads(await process.stdout.readline())
        assert reply["id"] == value["id"]
        return reply

    try:
        return await exercise(call, env["SATEL_MODE"] == "encrypted")
    finally:
        await stop(process)


async def http(env, token_file):
    token_file.write_text(secrets.token_urlsafe(36))
    process = await asyncio.create_subprocess_exec(
        sys.executable, "server.py",
        env={**env, "MCP_TRANSPORT": "streamable-http",
             "MCP_TOKEN_FILE": str(token_file), "MCP_BIND": "127.0.0.1",
             "MCP_HOSTS": "127.0.0.1:8000"},
    )
    headers = {"Accept": "application/json, text/event-stream"}
    try:
        async with httpx.AsyncClient(base_url="http://127.0.0.1:8000",
                                    trust_env=False, timeout=8) as client:
            for _ in range(50):
                try:
                    denied = await client.post("/mcp", headers=headers,
                                               json=request("initialize", INIT, 1))
                except httpx.ConnectError:
                    await asyncio.sleep(0.1)
                    continue
                assert denied.status_code == 401
                break
            else:
                raise TimeoutError("HTTP server did not start")
            headers["Authorization"] = "Bearer " + token_file.read_text()

            async def call(value):
                response = await client.post("/mcp", headers=headers, json=value)
                response.raise_for_status()
                if "id" not in value:
                    return None
                reply = response.json()
                assert reply["id"] == value["id"]
                return reply

            return await exercise(call, env["SATEL_MODE"] == "encrypted")
    finally:
        await stop(process)


async def main(mode):
    peer = Peer(mode)
    listener = await asyncio.start_server(peer.handle, "127.0.0.1", 0)
    async with listener:
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            database = directory / "profiles.sqlite"
            connection = sqlite3.connect(database)
            try:
                connection.execute("CREATE TABLE profiles(name TEXT PRIMARY KEY, config TEXT)")
                connection.execute("INSERT INTO profiles VALUES (?,?)", ("demo_report", json.dumps(PROFILE)))
                connection.commit()
            finally:
                connection.close()
            env = {
                **os.environ, "SATEL_HOST": "127.0.0.1",
                "SATEL_PORT": str(listener.sockets[0].getsockname()[1]),
                "SATEL_MODE": mode, "SATEL_GRADE_HISTORY": "1",
                "SATEL_EDIT_PROFILES": "0", "SATEL_DB": str(database),
                "MCP_TRANSPORT": "stdio",
            }
            if mode == "encrypted":
                env["SATEL_KEY_FILE"] = "/run/ethm-key"
                RESPONSES.update(ACCOUNT_RESPONSES)
                fixture = directory / "code"
                fixture.write_bytes(b"1234")
                env["SATEL_ACCOUNT_CODE_FILE"] = str(fixture)
                env["SATEL_ACCOUNT_READS"] = "self,user:1,users:1,locks:1,user_label:1,telephone_label:1"
            else:
                env.pop("SATEL_KEY_FILE", None)
            first = await stdio(env)
            second = await http(env, directory / "token")
            assert first == second, "Transport payload mismatch"
    assert not peer.errors, peer.errors
    expected_sessions = [
        [b"\x7e", b"\x7c"], [b"\x0a"], [b"\xee\x05\x01"],
        [b"\x8c\xff\xff\xff", b"\x8f\x85\x02"], [b"\x1b"],
        [b"\x1a"], [b"\x7d\x01"], [b"\x7b\x01"], [b"\x0a"],
        [b"\x7e", b"\xee\x05\x01"], [b"\x7e", PARTITION],
        [b"\x8c\xff\xff\xff", b"\x8c\x03\x02\x01", b"\x8c\x01\x02\x03"], [b"\x7e", b"\x0a", b"\x18"],
        [bytes([c]) for c in [0x7E, 0x1A, *STATUS_IDS, *range(27, 37)]],
        [b"\x7f"],
        [b"\x7e", b"\x17", b"\xee\x11\x03"], [b"\x7e", b"\x17", b"\xee\x11\x03"],
        [b"\x7e", b"\x7d\x01", b"\x7b\x01"], [b"\x7e", b"\x17"],
        [b"\x7e", b"\x8c\xff\xff\xff", b"\x8c\x03\x02\x01", b"\x8c\x01\x02\x03"],
        [b"\x7e", b"\xee\x05\x01", b"\xee\x10\x02"],
        [bytes([c]) for c in (126, 2, 3, 19, 20, 39, 43, 4, 5, 21, 22)],
        [bytes([c]) for c in (28, 29, 33, 34)],
        [bytes([c]) for c in (126, 10, 42, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 37)],
        [bytes([9])], [bytes.fromhex("8c00ffff"), bytes.fromhex("8c010203")],
    ]
    if mode == "encrypted":
        expected_sessions.extend([key] for key in ACCOUNT_RESPONSES)
    expected_sessions *= 2
    expected_requests = [request for session in expected_sessions for request in session]
    assert peer.requests == expected_requests, "Unexpected ETHM request sequence"
    assert peer.sessions == expected_sessions, "Unexpected ETHM session grouping"
    print(f"{mode} image smoke passed: {len(CALLS) + int(mode == 'encrypted')} tools per transport, "
          f"{len(peer.requests)} synthetic read exchanges over {len(peer.sessions)} sessions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("isolated-plaintext", "encrypted"),
                        default="encrypted")
    asyncio.run(asyncio.wait_for(main(parser.parse_args().mode), 25))
