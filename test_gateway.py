"""Offline gateway contract. All identities and ETHM replies are synthetic."""

import asyncio
import json
import os
import secrets
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

import panel
import server


PATH = "/mcp"
STATUS = {"name": "get_status", "arguments": {"group": "armed_partitions"}}
ACCEPT = "application/json, text/event-stream"
VERSION = "2025-11-25"


def gateway(upstream, identity):
    """Model the trusted proxy with a separate credential and an explicit header list."""
    async def forward(request):
        if request.headers.get("authorization") != identity:
            return httpx.Response(403)
        headers = {key: request.headers[key] for key in
                   ("accept", "content-type", "mcp-protocol-version") if key in request.headers}
        return await upstream.post(request.url.path, content=request.content, headers=headers)

    return httpx.MockTransport(forward)


async def rpc(client, method, params):
    response = await client.post(
        PATH, json=dict(jsonrpc="2.0", id=1, method=method, params=params)
    )
    response.raise_for_status()
    return response.json()["result"]


async def discover(client):
    result = await rpc(client, "initialize", dict(
        protocolVersion=VERSION, capabilities={}, clientInfo=dict(name="offline", version="1")
    ))
    client.headers["MCP-Protocol-Version"] = result["protocolVersion"]
    initialized = await client.post(
        PATH, json=dict(jsonrpc="2.0", method="notifications/initialized")
    )
    initialized.raise_for_status()
    return (await rpc(client, "tools/list", {}))["tools"]


def connection(wire):
    reader = asyncio.StreamReader()
    reader.feed_data(wire)
    reader.feed_eof()
    return reader, Mock(drain=AsyncMock(), wait_closed=AsyncMock())


class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def test_access_and_reads(self):
        token = secrets.token_hex(32)
        identity = "Bearer " + secrets.token_hex(32)
        app = server.http_app(token, ["satel:8000"])
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://satel:8000",
                headers={"Authorization": "Bearer " + token, "Accept": ACCEPT},
            ) as direct,
            httpx.AsyncClient(
                transport=gateway(direct, identity), base_url="https://portal.invalid",
                headers={"Accept": ACCEPT},
            ) as portal,
        ):
            with (
                patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                           SATEL_HOST="panel.invalid", SATEL_PORT="7094"),
                patch.object(asyncio, "open_connection", new_callable=AsyncMock) as connect,
            ):
                await self.check_denials(direct, portal, identity)
                connect.assert_not_awaited()
                portal.headers["Authorization"] = identity
                self.assertEqual(await discover(direct), await discover(portal))
                connect.assert_not_awaited()
                await self.check_reads(direct, portal, connect)
                await self.check_optional_module(direct, portal, connect)
                await self.check_telemetry(direct, portal, connect)
                await self.check_errors(portal, connect)

    async def check_denials(self, direct, portal, identity):
        call = dict(jsonrpc="2.0", id=1, method="tools/call", params=STATUS)
        for client, headers, expected in (
            (portal, {}, 403),
            (portal, {"Authorization": "Bearer restricted"}, 403),
            (direct, {"Authorization": identity}, 401),
            (direct, {"Origin": "https://portal.invalid"}, 403),
            (direct, {"Host": "unexpected.invalid"}, 421),
        ):
            response = await client.post(PATH, json=call, headers=headers)
            self.assertEqual(response.status_code, expected)

    async def check_reads(self, direct, portal, connect):
        reply = panel.frame(bytes([10, 1, 2, 0, 0]))
        connect.side_effect = [connection(reply), connection(reply)]
        local = await rpc(direct, "tools/call", STATUS)
        remote = await rpc(portal, "tools/call", STATUS)
        self.assertEqual(local, remote)
        self.assertFalse(remote.get("isError"), remote)
        payload = remote.get("structuredContent") or json.loads(remote["content"][0]["text"])
        self.assertEqual(payload["active"], [1, 10])
        self.assertEqual(connect.await_count, 2)

    async def check_optional_module(self, direct, portal, connect):
        request = {"name": "panel_info", "arguments": {"include_module": True}}
        version = panel.frame(b"\x7e\x01" + b"99920250101" + b"\x00\xff")
        for wire, expected in (
            (b"Busy!", "busy"),
            (b"", "unavailable"),
            (panel.frame(b"\xef\x02"), "invalid_response"),
        ):
            with self.subTest(expected=expected):
                before = connect.await_count
                connect.side_effect = [connection(version + wire), connection(version + wire)]
                local = await rpc(direct, "tools/call", request)
                remote = await rpc(portal, "tools/call", request)
                self.assertEqual(local, remote)
                self.assertFalse(remote.get("isError"), remote)
                payload = remote.get("structuredContent") or json.loads(
                    remote["content"][0]["text"]
                )
                self.assertEqual(payload["firmware"], "999")
                self.assertIsNone(payload["module"])
                self.assertEqual(payload["module_status"], expected)
                self.assertEqual(connect.await_count - before, 2)

    async def check_telemetry(self, direct, portal, connect):
        for name, arguments, wire, key, expected in (
            ("get_system_status", {}, "1a20320229123456c0f0", "local_time", "2032-02-29T12:34:56"),
            ("get_temperature", {"number": 1}, "7d01006e", "celsius", 0.0),
            ("get_output_power", {"number": 1}, "7b01007b", "watts", 12.3),
            ("get_temperature", {"number": 1}, "7d01ffff", "celsius", None),
            ("get_status", {"group": "zone_no_violation_trouble"}, "07" + "01" + "00" * 15, "active", [1]),
            ("get_troubles", {"part": 5, "memory": True}, "24" + "00" * 47 + "80", "set_bits", [384]),
        ):
            with self.subTest(name=name, wire=wire):
                reply = panel.frame(bytes.fromhex(wire))
                connect.side_effect = [connection(reply), connection(reply)]
                request = {"name": name, "arguments": arguments}
                local = await rpc(direct, "tools/call", request)
                remote = await rpc(portal, "tools/call", request)
                self.assertEqual(local, remote)
                self.assertFalse(remote.get("isError"), remote)
                payload = remote.get("structuredContent") or json.loads(
                    remote["content"][0]["text"]
                )
                self.assertEqual(payload[key], expected)

    async def check_errors(self, portal, connect):
        for request, failure, expected in (
            (STATUS, connection(b"Busy"), "ETHM_BUSY"),
            (STATUS, connection(panel.frame(bytes([239, 2]))), "Error executing tool get_status"),
            (STATUS, connection(b""), "ETHM_UNAVAILABLE"),
            (STATUS, OSError("panel.invalid"), "ETHM_UNAVAILABLE"),
            (STATUS, TimeoutError("panel.invalid"), "ETHM_TIMEOUT"),
            ({"name": "get_temperature", "arguments": {"number": 1}},
             TimeoutError("panel.invalid"), "ETHM_TIMEOUT"),
        ):
            with self.subTest(expected=expected):
                connect.side_effect = [failure]
                result = await rpc(portal, "tools/call", request)
                self.assertTrue(result["isError"])
                self.assertIsNone(result.get("structuredContent"))
                self.assertIn(expected, str(result["content"]))
                self.assertNotIn("panel.invalid", str(result))
                self.assertNotIn("ETHM result 0x02", str(result))
