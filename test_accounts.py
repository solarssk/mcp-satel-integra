"""Synthetic account fixtures with no installation data."""

import asyncio
import json
import os
from pathlib import Path
import unittest

import jsonschema
from unittest.mock import AsyncMock, patch

import accounts
import server
from test_contract import mock_query

PERMITTED = "self,user:248,user:0,users:1,locks:1,user_label:255,telephone_label:16,telephone_label:17"
CODE = bytes.fromhex("12345fffffffffff")
NAME = b"Example".ljust(16)


@patch.dict(os.environ, SATEL_MODE="encrypted", SATEL_ACCOUNT_READS=PERMITTED,
            SATEL_ACCOUNT_CODE_FILE="fixture")
class Accounts(unittest.IsolatedAsyncioTestCase):
    async def test_optional_examples(self):
        instance = server.MCPServer("fixture")
        with patch.object(server, "mcp", instance):
            server.register_accounts()
        tool, = await instance.list_tools()
        self.assertEqual(tool.name, "get_account")
        for path in ("docs/tools.md", "docs/tools.pl.md"):
            selectors = set()
            for row in Path(path).read_text().splitlines():
                if row.startswith("| `") and '{"view":' in row:
                    first, second, _ = row.split(" | ")
                    args = json.loads(second.strip("`"))
                    jsonschema.validate(args, tool.input_schema)
                    selector = args["view"] + (f":{args['number']}" if "number" in args else "")
                    self.assertEqual(first, f"| `{selector}`")
                    selectors.add(selector)
            self.assertEqual(len(selectors), 6)

    @patch("accounts.Path.read_bytes", return_value=b"12345")
    async def test_rejection_stops_queued_and_later_requests(self, secret):
        for code, view, number in ((1, "self", None), (5, "locks", 1)):
            entered = asyncio.Event()
            release = asyncio.Event()

            async def reject(*args):
                entered.set()
                await release.wait()
                raise accounts.panel.PanelResultError(code)

            with patch.object(accounts, "guard", accounts.AccountGuard()), mock_query(AsyncMock(side_effect=reject)) as wire:
                secret.reset_mock()
                first = asyncio.create_task(server.get_account(view, number))
                await asyncio.wait_for(entered.wait(), 1)
                queued = asyncio.create_task(server.get_account("user", 248))
                await asyncio.sleep(0)
                release.set()
                with self.assertRaisesRegex(ValueError, "Credential rejected"):
                    await first
                for attempt in (queued, server.get_account("self"), server.get_account("users", 1)):
                    with self.assertRaisesRegex(ValueError, "reads stopped"):
                        await attempt
                wire.assert_awaited_once()
                secret.assert_called_once()

    @patch("accounts.Path.read_bytes", return_value=b"12345")
    async def test_unknown_user_does_not_block(self, _):
        with patch.object(accounts, "guard", accounts.AccountGuard()), mock_query(
                AsyncMock(side_effect=[accounts.panel.PanelResultError(3), bytes([1]) + bytes(8)])):
            with self.assertRaises(accounts.panel.PanelResultError):
                await server.get_account("user", 248)
            self.assertEqual((await server.get_account("locks", 1))["lock_bits"], [])

    def test_registration(self):
        with patch.object(server.mcp, "tool") as tool:
            server.register_accounts()
            tool.return_value.assert_called_once_with(server.get_account)
        self.assertTrue(server.capabilities()["account_reads_enabled"])

    def test_credentials(self):
        for bad in (b"", b"123", b"1" * 17, b"12 34", b"1234\n\n"):
            with patch("accounts.Path.read_bytes", return_value=bad), self.assertRaises(ValueError):
                accounts.credential()
        with patch("accounts.Path.read_bytes", side_effect=OSError("private")), self.assertRaisesRegex(
                ValueError, "^Account credential unavailable$"):
            accounts.credential()

    async def test_policy(self):
        with mock_query(AsyncMock()) as wire:
            with patch.dict(os.environ, SATEL_MODE="isolated-plaintext"), self.assertRaises(ValueError):
                await server.get_account("self")
            for view, number in (("user", 2), ("user", 0), ("telephone_label", 17)):
                with self.assertRaises(ValueError):
                    await server.get_account(view, number)
            with patch.dict(os.environ, SATEL_ACCOUNT_READS="user,self:1"):
                for view, number in (("user", None), ("self", 1)):
                    with self.assertRaises(ValueError):
                        await server.get_account(view, number)
            wire.assert_not_awaited()

    async def test_labels(self):
        for view, kind, slot, suffix in (("user_label", 2, 255, bytes([129])), ("telephone_label", 7, 16, b"")):
            key = bytes([kind, slot])
            with mock_query(AsyncMock(return_value=key + bytes(1) + NAME + suffix)) as wire:
                result = await server.get_account(view, slot)
                self.assertEqual(result, {"number": slot, "name": "Example"})
                wire.assert_awaited_once_with(0xEE, 19 + len(suffix), key)
        with mock_query(AsyncMock(return_value=bytes(20))), self.assertRaises(ValueError):
            await server.get_account("user_label", 255)

    @patch("accounts.Path.read_bytes", return_value=b"12345\r\n")
    async def test_self(self, _):
        data = bytes.fromhex("01 9876 01000080 20 04 010184") + NAME + bytes([194])
        with mock_query(AsyncMock(return_value=data)) as wire:
            result = await server.get_account("self")
            wire.assert_awaited_once_with(0xE0, 29, CODE)
            self.assertNotIn("9876", json.dumps(result))
            self.assertNotIn("12345", json.dumps(result))
            self.assertEqual(result["partitions"], [1, 32])
            self.assertEqual(result["object"], 3)
            self.assertEqual(result["rights"], ["arm", "bypass_zones", "guardx", "clear_latched_outputs",
                                                "isolate_zones", "simple_user", "master"])
        with self.assertRaises(ValueError):
            accounts.profile(bytes(29), True)
        service = accounts.profile(bytes([255]) + bytes(6) + bytes([15]) + bytes(21), True)
        self.assertIsNone(service["object"])
        self.assertIsNone(service["type"])

    @patch("accounts.Path.read_bytes", return_value=b"12345")
    async def test_account_views(self, _):
        data = bytes.fromhex("f8 01000000 0a 02 03 ffffff") + NAME + bytes([7])
        with mock_query(AsyncMock(return_value=data)) as wire:
            result = await server.get_account("user", 248)
            wire.assert_awaited_once_with(0xE1, 28, CODE + bytes([248]))
            self.assertEqual(result["rights"], list(accounts.RIGHTS))
            self.assertEqual((result["type"], result["time"], result["temporary_time"]), ("schedule", 2, 3))
        with mock_query(AsyncMock(return_value=bytes([1, 1]) + bytes(58) + bytes([128]))) as wire:
            result = await server.get_account("users", 1)
            wire.assert_awaited_once_with(0xE2, 61, CODE + bytes([1]))
            self.assertEqual(result, {"number": 1, "existing": [1], "editable": [240]})
        with mock_query(AsyncMock(return_value=bytes([1, 1]) + bytes(6) + bytes([128]))) as wire:
            result = await server.get_account("locks", 1)
            wire.assert_awaited_once_with(0xE3, 9, CODE + bytes([1]))
            self.assertEqual(result["lock_bits"], [1, 64])
        with mock_query(AsyncMock(return_value=bytes(9))), self.assertRaises(ValueError):
            await server.get_account("locks", 1)


class PlaintextFramingTests(unittest.IsolatedAsyncioTestCase):
    """Test the wire layer on loopback. Keep the MCP account gate intact."""

    async def test_plaintext_account_frames(self):
        # Fixed synthetic frames, including a final EF 01 for E0.
        requests = [bytes.fromhex(value) for value in (
            "fefee01234ffffffffffff9d40fe0d", "fefee11234ffffffffffff01c43cfe0d",
            "fefee21234ffffffffffff01c230fe0d", "fefee31234ffffffffffff01c028fe0d",
        )]
        replies = iter((
            bytes.fromhex("fefee00198760000000000000000004669787475726520202020202020202000e02ffe0d"),
            bytes.fromhex("fefee101000000000000000000004669787475726520202020202020202000a8eafe0d"),
            bytes.fromhex("fefee20101") + bytes(59) + bytes.fromhex("1062fe0d"),
            bytes.fromhex("fefee30101000000000000009e07fe0d"),
            bytes.fromhex("fefeef014eabfe0d"),
        ))
        received = []

        async def respond(reader, writer):
            try:
                received.append(await reader.readuntil(bytes.fromhex("fe0d")))
                writer.write(next(replies))
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        listener = await asyncio.start_server(respond, "127.0.0.1", 0)
        env = dict(SATEL_MODE="isolated-plaintext", SATEL_HOST="127.0.0.1",
                   SATEL_PORT=str(listener.sockets[0].getsockname()[1]),
                   SATEL_KEY_FILE="", SATEL_ACCOUNT_READS="self", SATEL_ACCOUNT_CODE_FILE="fixture")
        guard = accounts.AccountGuard()
        with patch.dict(os.environ, env), \
                patch("accounts.Path.read_bytes", return_value=b"1234"):
            async with listener:
                self.assertFalse(accounts.enabled())
                with self.assertRaisesRegex(ValueError, "not enabled"):
                    await server.get_account("self")
                self.assertEqual(received, [])
                own = accounts.profile(await guard.query(0xE0, 29), True)
                self.assertEqual(own["number"], 1)
                self.assertNotIn("9876", json.dumps(own))
                suffix = bytes([own["number"]])
                for cmd, size in ((0xE1, 28), (0xE2, 61), (0xE3, 9)):
                    reply = await guard.query(cmd, size, suffix)
                    self.assertEqual((len(reply), reply[0]), (size, own["number"]))
                self.assertEqual(received, requests)
                with self.assertRaisesRegex(ValueError, "Credential rejected"):
                    await guard.query(0xE0, 29)
                with self.assertRaisesRegex(ValueError, "reads stopped"):
                    await guard.query(0xE1, 28, suffix)
                self.assertEqual(received, [*requests, requests[0]])
