import json
from pathlib import Path
import subprocess
import tomllib
import jsonschema
import os
import sys
import socket
import asyncio
import unittest
from unittest.mock import patch, AsyncMock
from tempfile import TemporaryDirectory
import httpx
from mcp import Client, StdioServerParameters
import panel
import server


class Tests(unittest.IsolatedAsyncioTestCase):
    def test_vector(self):
        self.assertEqual(panel.frame(b"\0").hex(), "fefe00d7e2fe0d")
        self.assertEqual(
            panel.bits(bytes([4, 32]) + bytes(13) + bytes([128])), [3, 14, 128]
        )

    async def test_resync(self):
        reader = asyncio.StreamReader()
        data = bytes([0, 254, 1])
        reader.feed_data(b"junk\xfe\xfe\x00" + panel.frame(data) + panel.frame(data))
        self.assertEqual(await panel.receive(reader, 0, 2), data[1:])
        self.assertEqual(await panel.receive(reader, 0, 2), data[1:])

    async def test_corruption(self):
        reader = asyncio.StreamReader()
        reader.feed_data(bytes.fromhex("fefe00d7e3fe0d"))
        reader.feed_eof()
        with self.assertRaises(asyncio.IncompleteReadError):
            await panel.receive(reader, 0, 0)

    async def test_event(self):
        d = bytes.fromhex("30 41 c2 00 0d 02 07 00 01 02 03 ff ff ff")
        with patch.object(panel, "query", AsyncMock(return_value=d)):
            result = await panel.event("ffffff")
            self.assertEqual(result["previous"], panel.sign_cursor("010203", "single"))
            self.assertEqual(result["code"], 258)
            self.assertEqual(result["minutes"], 512)
            self.assertTrue(result["restore"])

    async def test_disabled(self):
        with patch.dict(os.environ, {"SATEL_MODE": ""}):
            with self.assertRaises(RuntimeError):
                await panel.status("doors")

    async def test_fake_panel(self):
        async def handler(reader, writer):
            request = await reader.readexactly(7)
            if request == panel.frame(b"\x0a"):
                writer.write(panel.frame(bytes([10, 1, 2, 0, 0])))
                await writer.drain()
            writer.close()

        left, right = socket.socketpair()
        client = await asyncio.open_connection(sock=left)
        peer = await asyncio.open_connection(sock=right)
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(handler(*peer))
            with (
                patch.dict(
                    os.environ,
                    SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                    SATEL_HOST="panel.invalid",
                    SATEL_PORT="7094",
                ),
                patch.object(
                    asyncio, "open_connection", AsyncMock(return_value=client)
                ),
            ):
                self.assertEqual(
                    (await panel.status("armed_partitions"))["active"], [1, 10]
                )

    async def test_stdio(self):
        with TemporaryDirectory() as tmp:
            params = StdioServerParameters(
                command=sys.executable,
                args=["server.py"],
                env=dict(
                    PYTHONPATH=os.getenv("PYTHONPATH", ""),
                    SATEL_DB=tmp + "/db",
                    SATEL_EDIT_PROFILES="1",
                ),
            )
            async with Client(params) as client:
                result = await client.call_tool(
                    "configure_profile",
                    {"name": "house", "group": "doors", "numbers": [2, 1]},
                )
                self.assertFalse(result.is_error)
                self.assertIn("house", str(await client.call_tool("list_profiles", {})))

    async def test_stdio_optional_module(self):
        requests = []

        async def handler(reader, writer):
            try:
                request = await reader.readexactly(7)
                requests.append(request)
                if request == panel.frame(b"\x7e"):
                    writer.write(panel.frame(b"\x7e\x01" + b"99920250101" + b"\x00\xff"))
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        listener = await asyncio.start_server(handler, "127.0.0.1", 0)
        async with listener:
            port = listener.sockets[0].getsockname()[1]
            params = StdioServerParameters(
                command=sys.executable,
                args=["server.py"],
                env=dict(
                    PYTHONPATH=os.getenv("PYTHONPATH", ""),
                    SATEL_HOST="127.0.0.1", SATEL_PORT=str(port),
                    SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                    SATEL_EDIT_PROFILES="0",
                ),
            )
            async with Client(params) as client:
                result = await client.call_tool("panel_info", {"include_module": True})
                self.assertFalse(result.is_error)
                self.assertIn("module_status", str(result))
                self.assertIn("unavailable", str(result))
        # A peer that closes after inventory is not reconnected automatically.
        self.assertEqual(requests, [panel.frame(b"\x7e")])

    async def test_stdio_compound_module_same_session(self):
        sessions = []

        async def handler(reader, writer):
            requests = []
            sessions.append(requests)
            try:
                requests.append(await reader.readexactly(7))
                writer.write(panel.frame(b"\x7e\x01" + b"99920250101" + b"\x00\xff"))
                await writer.drain()
                requests.append(await reader.readexactly(7))
                reply = panel.frame(b"\x7c" + b"20520250101\x01")
                # An unrelated frame and a fragmented matching reply.
                writer.write(panel.frame(b"\x00" + bytes(16)) + reply[:4])
                await writer.drain()
                await asyncio.sleep(0.01)
                writer.write(reply[4:])
                await writer.drain()
                await reader.read()
            finally:
                writer.close()
                await writer.wait_closed()

        listener = await asyncio.start_server(handler, "127.0.0.1", 0)
        async with asyncio.timeout(15), listener:
            params = StdioServerParameters(
                command=sys.executable,
                args=["server.py"],
                env=dict(
                    PYTHONPATH=os.getenv("PYTHONPATH", ""),
                    SATEL_HOST="127.0.0.1", SATEL_PORT=str(listener.sockets[0].getsockname()[1]),
                    SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="", SATEL_EDIT_PROFILES="0",
                ),
            )
            async with Client(params) as client:
                result = await client.call_tool("panel_info", {"include_module": True})
                self.assertFalse(result.is_error)
                payload = result.structured_content or json.loads(result.content[0].text)
                self.assertEqual(payload["module_status"], "ok")
                self.assertEqual(payload["module"]["firmware"], "205")
        self.assertEqual(sessions, [[panel.frame(b"\x7e"), panel.frame(b"\x7c")]])

    async def test_stdio_telemetry(self):
        replies = {
            panel.frame(b"\x1a"): panel.frame(b"\x1a" + bytes.fromhex("20320229123456 c0 f0")),
            panel.frame(b"\x7d\x01"): panel.frame(b"\x7d\x01\x00\x87"),
            panel.frame(b"\x7b\x01"): panel.frame(b"\x7b\x01\x00\x64"),
            panel.frame(b"\x7d\x02"): b"Busy",
            panel.frame(b"\x7b\x02"): b"",
            panel.frame(b"\x07"): panel.frame(b"\x07\x01" + bytes(15)),
            panel.frame(b"\x24"): panel.frame(b"\x24" + bytes(47) + b"\x80"),
        }
        requests = []

        async def handler(reader, writer):
            try:
                request = await reader.readuntil(b"\xfe\r")
                requests.append(request)
                writer.write(replies[request])
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        listener = await asyncio.start_server(handler, "127.0.0.1", 0)
        async with listener:
            params = StdioServerParameters(
                command=sys.executable,
                args=["server.py"],
                env=dict(
                    PYTHONPATH=os.getenv("PYTHONPATH", ""),
                    SATEL_HOST="127.0.0.1", SATEL_PORT=str(listener.sockets[0].getsockname()[1]),
                    SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="", SATEL_EDIT_PROFILES="0",
                ),
            )
            async with Client(params) as client:
                for tool, arguments, value in (
                    ("get_system_status", {}, "2032-02-29T12:34:56"),
                    ("get_temperature", {"number": 1}, "12.5"),
                    ("get_output_power", {"number": 1}, "10.0"),
                ):
                    result = await client.call_tool(tool, arguments)
                    self.assertFalse(result.is_error)
                    self.assertIn(value, str(result))
                for name, code in (
                    ("get_temperature", "ETHM_BUSY"),
                    ("get_output_power", "ETHM_UNAVAILABLE"),
                ):
                    result = await client.call_tool(name, {"number": 2})
                    self.assertTrue(result.is_error)
                    self.assertIn(code, str(result))
                for name, arguments, field, value in (
                    ("get_status", {"group": "zone_no_violation_trouble"}, "active", [1]),
                    ("get_troubles", {"part": 5, "memory": True}, "set_bits", [384]),
                ):
                    result = await client.call_tool(name, arguments)
                    self.assertFalse(result.is_error)
                    payload = result.structured_content or json.loads(result.content[0].text)
                    self.assertEqual(payload[field], value)
        self.assertEqual(requests, list(replies))

    async def test_http(self):
        token = "x" * 40
        app = server.http_app(token, ["test"])
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client:
                self.assertEqual((await client.post("/mcp")).status_code, 401)
                client.headers.update(
                    {
                        "Authorization": "Bearer " + token,
                        "Accept": "application/json, text/event-stream",
                    }
                )
                self.assertEqual(
                    (
                        await client.post(
                            "/mcp", headers={"Origin": "https://other.invalid"}
                        )
                    ).status_code,
                    403,
                )
                for method, params in [
                    (
                        "initialize",
                        dict(
                            protocolVersion="2025-11-25",
                            capabilities={},
                            clientInfo=dict(name="test", version="1"),
                        ),
                    ),
                    ("tools/list", {}),
                    ("tools/call", dict(name="capabilities", arguments={})),
                ]:
                    res = await client.post(
                        "/mcp",
                        json=dict(jsonrpc="2.0", id=1, method=method, params=params),
                    )
                    self.assertIn("result", res.json(), res.text)
                    if method == "tools/list":
                        tools = res.json()["result"]["tools"]
                        self.check_read_only_tools(tools)
                        self.check_documented_examples(tools)

    def check_read_only_tools(self, tools):
        expected = {
            "capabilities", "explain_code", "panel_info", "get_status", "get_device",
            "get_event", "get_troubles", "list_profiles", "run_profile",
            "get_inventory", "get_partition_settings", "get_event_history",
            "get_status_report", "get_diagnostics", "get_changed_reports", "search_catalog",
            "get_resource_report", "get_active_devices", "get_measurements", "get_status_delta",
            "get_resource_history", "get_zone_map", "get_alarm_report", "get_fault_report", "preview_partition_control",
            "get_system_status", "get_temperature", "get_output_power",
        }
        self.assertEqual({tool["name"] for tool in tools}, expected)
        self.assertEqual(len(tools), len(expected))
        for tool in tools:
            with self.subTest(tool=tool["name"]):
                self.assertTrue(tool["annotations"]["readOnlyHint"])
                self.assertEqual(tool["inputSchema"]["type"], "object")
                self.assertTrue(tool["description"].strip())

    def check_documented_examples(self, tools):
        schemas = {tool["name"]: tool["inputSchema"] for tool in tools}
        for path in ("docs/tools.md", "docs/tools.pl.md"):
            with self.subTest(path=path):
                rows = [
                    line.split(" | ") for line in Path(path).read_text(encoding="utf-8").splitlines()
                    if line.startswith("| `") and '{"view":' not in line
                ]
                examples = {}
                groups = set()
                for first, second, _ in rows:
                    name = first.removeprefix("| ").strip("`")
                    value = second.strip("`")
                    if value.startswith("{"):
                        self.assertNotIn(name, examples)
                        arguments = json.loads(value)
                        schema = schemas[name]
                        self.assertLessEqual(arguments.keys(), schema.get("properties", {}).keys())
                        jsonschema.validate(arguments, schema)
                        examples[name] = arguments
                    else:
                        self.assertNotIn(name, groups)
                        groups.add(name)
                self.assertEqual(examples.keys(), schemas.keys())
                self.assertEqual(groups, set(panel.MAPS))

    def test_offline_client_files(self):
        examples = Path("examples")
        codex = tomllib.loads((examples / "codex.toml").read_text(encoding="utf-8"))
        command = codex["mcp_servers"]["satel"]
        self.assertEqual(command["command"], "docker")
        self.assertEqual(command["args"], [
            "run", "--rm", "-i", "--network", "none", "--read-only",
            "--pull=never", "mcp-satel-integra:local",
        ])
        stdio = {"type": "stdio", **command}
        for name, key, expected in (
            ("claude_desktop_config.json", "mcpServers", command),
            ("copilot-mcp-config.json", "mcpServers", stdio),
            ("vscode/mcp.json", "servers", stdio),
        ):
            with self.subTest(config=name):
                config = json.loads((examples / name).read_text(encoding="utf-8"))
                self.assertEqual(config, {key: {"satel": expected}})

    def test_readme_demo(self):
        demo = subprocess.run(
            [sys.executable, "examples/first_read.py"], check=True,
            stdout=subprocess.PIPE, encoding="utf-8", timeout=30,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        self.assertIn("tools=28", demo.stdout)
        for path in ("README.md", "README.pl.md"):
            self.assertIn(demo.stdout.strip(), Path(path).read_text(encoding="utf-8"))
