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
    b"\x0a": b"\x0a\x01\x02\x00\x00",
    b"\xee\x05\x01": b"\xee\x05\x01\x07" + b"Demo sensor".ljust(16) + b"\x02",
    b"\x8c\xff\xff\xff": b"\x8c" + bytes.fromhex("30 41 c2 00 0d 02 07 00 01 02 03 ff ff ff"),
    b"\x8f\x85\x02": b"\x8f\x85\x02" + bytes(3) + b"Demo event".ljust(46),
    b"\x1b": b"\x1b" + bytes(47),
    b"\x1a": b"\x1a" + bytes.fromhex("20320229123456 00 00"),
    b"\x7d\x01": b"\x7d\x01\x00\x87",
    b"\x7b\x01": b"\x7b\x01\x00\x64",
}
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
            return await reader.readuntil(panel.FRAME_END)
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


async def exercise(call):
    result = await call(request("initialize", INIT, 1))
    assert "serverInfo" in result["result"]
    await call(request("notifications/initialized"))
    result = await call(request("tools/list", {}, 2))
    tools = result["result"]["tools"]
    assert len(tools) == len(CALLS)
    assert {tool["name"] for tool in tools} == set(CALLS)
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
    assert payloads["get_event"]["meaning"]["time"] == "08:32"
    assert payloads["get_event"]["meaning"]["label"] is None
    assert payloads["panel_info"]["meaning"]["model"] == "INTEGRA 128"
    assert payloads["get_troubles"]["meaning"]["items"] == []
    assert payloads["get_system_status"]["meaning"]["troubles"] == "Brak sygnalizacji awarii"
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
        return await exercise(call)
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

            return await exercise(call)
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
                "SATEL_MODE": mode,
                "SATEL_EDIT_PROFILES": "0", "SATEL_DB": str(database),
                "MCP_TRANSPORT": "stdio",
            }
            if mode == "encrypted":
                env["SATEL_KEY_FILE"] = "/run/ethm-key"
            else:
                env.pop("SATEL_KEY_FILE", None)
            first = await stdio(env)
            second = await http(env, directory / "token")
            assert first == second, "Transport payload mismatch"
    assert not peer.errors, peer.errors
    expected_requests = [*RESPONSES, b"\x0a"] * 2
    assert peer.requests == expected_requests, "Unexpected ETHM request sequence"
    expected_sessions = [
        [b"\x7e", b"\x7c"], [b"\x0a"], [b"\xee\x05\x01"],
        [b"\x8c\xff\xff\xff", b"\x8f\x85\x02"], [b"\x1b"],
        [b"\x1a"], [b"\x7d\x01"], [b"\x7b\x01"], [b"\x0a"],
    ] * 2
    assert peer.sessions == expected_sessions, "Unexpected ETHM session grouping"
    print(f"{mode} image smoke passed: {len(CALLS)} tools per transport, "
          f"{len(peer.requests)} synthetic read exchanges over {len(peer.sessions)} sessions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("isolated-plaintext", "encrypted"),
                        default="encrypted")
    asyncio.run(asyncio.wait_for(main(parser.parse_args().mode), 25))
