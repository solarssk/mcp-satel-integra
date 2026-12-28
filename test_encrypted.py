"""Synthetic ETHM exchanges, including loopback TCP. No real panel credentials."""

import asyncio
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

from mcp import Client, StdioServerParameters

import panel
import server


class EncryptedTransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "fixture"
        self.path.write_bytes(b"synthetic\r\n")
        self.enterContext(patch.dict(
            os.environ, SATEL_MODE="encrypted", SATEL_HOST="panel.invalid",
            SATEL_PORT="7094", SATEL_KEY_FILE=str(self.path),
        ))

    async def test_round_trip_and_reconnect(self):
        self.assertTrue(server.capabilities()["configured"])
        for _ in range(2):
            reader = asyncio.StreamReader()
            writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
            handler = panel.EncryptedCommunicationHandler
            with patch.object(handler, "next_id_s", 0):
                peer = handler("synthetic")

            def respond(request):
                self.assertEqual(request[0], len(request) - 1)
                decoded = peer.extract_data_from_pdu(request[1:])
                self.assertTrue(decoded.startswith(panel.frame(bytes([10]))))
                answer = peer.prepare_pdu(panel.frame(bytes([10, 4, 0, 0, 0])))
                reader.feed_data(bytes([len(answer)]) + answer[:3])
                asyncio.get_running_loop().call_soon(reader.feed_data, answer[3:])

            writer.write.side_effect = respond
            with patch.object(asyncio, "open_connection", AsyncMock(return_value=(reader, writer))):
                result = await panel.status("armed_partitions")
            self.assertEqual(result["active"], [3])
            writer.wait_closed.assert_awaited_once()

    async def test_missing_and_invalid_secret(self):
        self.path.unlink()
        with patch.object(asyncio, "open_connection") as connect:
            with self.assertRaisesRegex(RuntimeError, "Cannot load"):
                await panel.status("doors")
            for value in (b"", b"x" * 13, b" ", b"a\nb", b"\xff"):
                self.path.write_bytes(value)
                with self.assertRaisesRegex(ValueError, "Invalid ETHM"):
                    await panel.status("doors")
            connect.assert_not_called()

    async def test_rejection_closes_without_retry(self):
        reader = asyncio.StreamReader()
        reader.feed_data(bytes([16]) + bytes(16))
        writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
        with (
            patch.object(asyncio, "open_connection", AsyncMock(return_value=(reader, writer))) as connect,
            patch.object(panel.EncryptedCommunicationHandler, "extract_data_from_pdu",
                         side_effect=RuntimeError("private packet bytes")),
            self.assertRaisesRegex(ValueError, "^Encrypted ETHM response rejected$"),
        ):
            await panel.status("doors")
        connect.assert_awaited_once()
        writer.write.assert_called_once()
        writer.wait_closed.assert_awaited_once()

    async def test_invalid_length(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"\x07")
        with self.assertRaisesRegex(ValueError, "packet size"):
            await panel.encrypted_reply(reader, panel.session())

    async def test_other_key_no_plaintext_retry(self):
        peer = panel.EncryptedCommunicationHandler("other")
        answer = peer.prepare_pdu(panel.frame(bytes([10, 4, 0, 0, 0])))
        reader = asyncio.StreamReader()
        reader.feed_data(bytes([len(answer)]) + answer)
        reader.feed_eof()
        writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
        with (
            patch.object(asyncio, "open_connection", AsyncMock(return_value=(reader, writer))) as connect,
            self.assertRaises((ValueError, ConnectionError)),
        ):
            await panel.status("armed_partitions")
        connect.assert_awaited_once()
        writer.write.assert_called_once()
        writer.wait_closed.assert_awaited_once()

    async def test_conflicting_transport_settings(self):
        with patch.dict(os.environ, SATEL_MODE="isolated-plaintext"):
            self.assertFalse(server.capabilities()["configured"])
            with patch.object(asyncio, "open_connection") as connect:
                with self.assertRaisesRegex(ValueError, "SATEL_KEY_FILE"):
                    await panel.status("doors")
                connect.assert_not_called()

    async def test_network_failure_does_not_disclose_endpoint(self):
        error = OSError(101, "Network unreachable at panel.invalid")
        with patch.object(asyncio, "open_connection", side_effect=error):
            with self.assertRaisesRegex(ConnectionError, "^ETHM unavailable or response interrupted$"):
                await panel.status("doors")

    async def test_busy_survives_network_error_translation(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"Busy")
        writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
        with patch.object(asyncio, "open_connection", AsyncMock(return_value=(reader, writer))):
            with self.assertRaisesRegex(panel.BusyError, "busy"):
                await panel.status("doors")
        writer.wait_closed.assert_awaited_once()

    async def test_independent_stdio_clients_recover_from_busy(self):
        # A local, synthetic peer enforces one active integration connection.
        # Both MCP clients use real TCP and independent encrypted sessions.
        first_received = asyncio.Event()
        release_first = asyncio.Event()
        owner_closed = asyncio.Event()
        busy_closed = asyncio.Event()
        occupied = False
        received = []
        rejected = []
        failures = []

        async def handler(reader, writer):
            nonlocal occupied
            owner = not occupied
            if owner:
                occupied = True
            try:
                length = (await reader.readexactly(1))[0]
                packet = await reader.readexactly(length)
                # A fresh synthetic peer uses receiver ID zero for the first
                # packet, just as the client initializes its receiver ID.
                handler_type = panel.EncryptedCommunicationHandler
                with patch.object(handler_type, "next_id_s", 0):
                    peer = handler_type("synthetic")
                request = peer.extract_data_from_pdu(packet)
                received.append(request)
                if not owner:
                    rejected.append(request)
                    writer.write(b"Busy")
                    await writer.drain()
                    return
                if len(received) == 1:
                    first_received.set()
                    await release_first.wait()
                reply = peer.prepare_pdu(panel.frame(bytes([10, 4, 0, 0, 0])))
                # Deliver the length and part of the encrypted payload separately.
                writer.write(bytes([len(reply)]) + reply[:3])
                await writer.drain()
                await asyncio.sleep(0)
                writer.write(reply[3:])
                await writer.drain()
            except Exception as error:
                failures.append(error)
                first_received.set()
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                finally:
                    if owner:
                        occupied = False
                        owner_closed.set()
                    else:
                        busy_closed.set()

        listener = await asyncio.start_server(handler, "127.0.0.1", 0)
        async with asyncio.timeout(30), listener:
            port = listener.sockets[0].getsockname()[1]
            params = StdioServerParameters(
                command=sys.executable,
                args=["server.py"],
                env=dict(
                    PYTHONPATH=os.getenv("PYTHONPATH", ""),
                    SATEL_MODE="encrypted", SATEL_HOST="127.0.0.1",
                    SATEL_PORT=str(port), SATEL_KEY_FILE=str(self.path),
                    SATEL_EDIT_PROFILES="0",
                ),
            )
            async with Client(params) as first, Client(params) as second:
                arguments = {"group": "armed_partitions"}
                async with asyncio.TaskGroup() as tasks:
                    pending = tasks.create_task(first.call_tool("get_status", arguments))
                    try:
                        await first_received.wait()
                        self.assertEqual(failures, [])
                        busy = await second.call_tool("get_status", arguments)
                        self.assertTrue(busy.is_error)
                        self.assertIn("ETHM_BUSY", str(busy))
                        self.assertEqual(len(received), 2)
                        self.assertEqual(len(rejected), 1)
                        await busy_closed.wait()
                        self.assertFalse(pending.done())
                    finally:
                        release_first.set()
                success = pending.result()
                self.assertFalse(success.is_error)
                payload = success.structured_content or json.loads(success.content[0].text)
                self.assertEqual(payload["active"], [3])
                await owner_closed.wait()
                owner_closed.clear()
                recovered = await second.call_tool("get_status", arguments)
                self.assertFalse(recovered.is_error)
                payload = recovered.structured_content or json.loads(recovered.content[0].text)
                self.assertEqual(payload["active"], [3])
                await owner_closed.wait()
        self.assertEqual(failures, [])
        self.assertEqual(len(received), 3)
        self.assertEqual(len(rejected), 1)
        for request in received:
            self.assertTrue(request.startswith(panel.frame(b"\x0a")))
