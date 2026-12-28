"""Synthetic ETHM exchanges. No sockets or real panel credentials."""

import asyncio
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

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
