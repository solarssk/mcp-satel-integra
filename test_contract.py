"""Synthetic wire, server entry point and MCP contract tests."""

import asyncio
from contextlib import asynccontextmanager, closing, contextmanager
import os
from pathlib import Path
import runpy
import sqlite3
from tempfile import TemporaryDirectory
from typing import get_args
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx
import panel
import server
from satel_integra.commands import SatelReadCommand
from satel_integra.messages import SatelWriteMessage


@contextmanager
def mock_query(mock):
    """Provide one mocked request callback for both single and compound reads."""
    @asynccontextmanager
    async def open_session():
        yield mock

    with patch.object(panel, "query", mock), patch.object(panel, "query_session", open_session):
        yield mock


class WireTests(unittest.IsolatedAsyncioTestCase):
    def test_upstream_frame_parity(self):
        # Synthetic payloads exercise framing, not command-specific semantics.
        for command in SatelReadCommand:
            if command == SatelReadCommand.RESULT:
                continue
            for payload in (b"", b"\xfe", b"\x01\xfe\xff"):
                with self.subTest(command=command, payload=payload):
                    upstream = SatelWriteMessage(command, raw_data=bytearray(payload))
                    self.assertEqual(
                        panel.frame(bytes([command.value]) + payload),
                        bytes(upstream.encode_frame()),
                    )

    async def test_resync_and_limits(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"\xfe\x01\xfe\xfe\x00\xfe\x11" + panel.frame(b"\x01"))
        reader.feed_data(panel.frame(b"\x00\x01") + panel.frame(b"\x00"))
        self.assertEqual(await panel.receive(reader, 0, 0), b"")
        reader.feed_data(bytes(1024))
        with self.assertRaisesRegex(ValueError, "No valid"):
            await panel.receive(reader, 0, 0)

    def test_repeated_sync_bytes(self):
        decoder = panel.Decoder(0x17, 1)
        wire = bytes([254]) + panel.frame(bytes([0x17, 3]))
        for byte in wire[:-1]:
            self.assertIsNone(decoder.feed(byte))
        self.assertEqual(decoder.feed(wire[-1]), bytes([3]))

    def test_fragmented_escape(self):
        decoder = panel.Decoder(0x17, 2)
        wire = panel.frame(bytes([0x17, 254, 254]))
        for byte in wire[:-1]:
            self.assertIsNone(decoder.feed(byte))
        self.assertEqual(decoder.feed(wire[-1]), bytes([254, 254]))

    async def test_inventory(self):
        for model, count in [(0, 24), (3, 128), (72, 256), (255, None)]:
            data = bytes([model]) + b"12320230101" + bytes([1, 255])
            with mock_query(AsyncMock(side_effect=[data, b"20520250101\x01"])):
                info = await server.panel_info(include_module=True)
                self.assertEqual(info["max_zones"], count)
                self.assertEqual(info["module_status"], "ok")
                self.assertEqual(info["module"]["firmware"], "205")
                self.assertTrue(info["module"]["extended_masks"])

    async def test_optional_module_unavailable(self):
        version = b"\x01" + b"99920250101" + b"\x00\xff"
        for error, expected in (
            (panel.BusyError("internal busy detail"), "busy"),
            (TimeoutError("internal timeout detail"), "timeout"),
            (ConnectionError("panel.invalid"), "unavailable"),
            (ValueError("invalid private reply"), "invalid_response"),
        ):
            with self.subTest(expected=expected), mock_query(AsyncMock(side_effect=[version, error])
            ) as query:
                result = await server.panel_info(include_module=True)
                self.assertEqual(result["firmware"], "999")
                self.assertEqual(result["max_zones"], 32)
                self.assertIsNone(result["module"])
                self.assertEqual(result["module_status"], expected)
                self.assertNotIn(str(error), str(result))
                self.assertEqual(query.await_count, 2)

        with mock_query(AsyncMock(return_value=version)) as query:
            result = await server.panel_info()
            self.assertNotIn("module", result)
            self.assertNotIn("module_status", result)
            query.assert_awaited_once_with(0x7E, 14)

        with mock_query(AsyncMock(side_effect=panel.BusyError())) as query:
            with self.assertRaisesRegex(server.ToolError, "ETHM_BUSY"):
                await server.panel_info(include_module=True)
            query.assert_awaited_once_with(0x7E, 14)

    async def test_extended_unknown_module_fails_closed(self):
        version = b"\x48" + b"99920250101" + b"\x00\xff"
        with mock_query(AsyncMock(side_effect=[version, ConnectionError()])
        ) as query:
            with self.assertRaises(ConnectionError):
                await panel.status("outputs", True)
            self.assertEqual(query.await_count, 2)
            query.assert_awaited_with(0x7C, 12)

    async def test_extended_rejected(self):
        with mock_query(AsyncMock(return_value=bytes(14))) as query:
            with self.assertRaisesRegex(ValueError, "Panel"):
                await panel.status("outputs", True)
            query.assert_awaited_once_with(0x7E, 14)
        with mock_query(AsyncMock(side_effect=[bytes([72]) + bytes(13), bytes(12)])):
            with self.assertRaisesRegex(ValueError, "Module"):
                await panel.device("zone", 256)

    async def test_extended_status(self):
        with mock_query(AsyncMock(side_effect=[bytes([72]) + bytes(13), bytes(11) + b"\x01", bytes(31) + b"\x80"])) as query:
            report = await server.get_status("outputs", True)
            self.assertEqual(report["active"], [256])
            query.assert_awaited_with(0x17, 32, b"\x00")
        with self.assertRaisesRegex(ValueError, "Extended"):
            await server.get_status("doors", True)

    async def test_device_address(self):
        data = bytes([1, 0, 7]) + "Łazienka".encode("cp1250").ljust(16)
        with patch.dict(os.environ, SATEL_ENCODING="cp1250"), mock_query(AsyncMock(side_effect=[
                bytes([72]) + bytes(13), bytes(11) + b"\x01", data, data
            ])
        ) as query:
            result = await server.get_device("zone", 256)
            query.assert_awaited_with(0xEE, 19, bytes([1, 0]))
            self.assertEqual(result["name"], "Łazienka")
            with self.assertRaisesRegex(ValueError, "Wrong device"):
                await server.get_device("zone", 2)
            with self.assertRaisesRegex(ValueError, "Invalid device"):
                await server.get_device("partition", 33)

    async def test_event_cursor(self):
        for cursor in ["g12345", "123", "00ffff"]:
            with self.subTest(cursor=cursor), self.assertRaises(ValueError):
                await server.get_event(cursor)
        with mock_query(AsyncMock(return_value=bytes(14))):
            self.assertEqual(await server.get_event(panel.sign_cursor("000000", "single")), {"end": True})
            with self.assertRaisesRegex(ValueError, "Wrong event"):
                await server.get_event()

    async def test_additional_status_groups(self):
        for group, command, size in (
            ("zone_no_violation_trouble", 0x07, 16),
            ("zone_long_violation_trouble", 0x08, 16),
            ("partitions_armed_mode_2", 0x0B, 4),
            ("partitions_armed_mode_3", 0x0C, 4),
            ("partitions_first_code_entered", 0x0D, 4),
            ("partition_entry_time", 0x0E, 4),
            ("partition_exit_time_long", 0x0F, 4),
            ("partition_exit_time_short", 0x10, 4),
            ("partitions_temporarily_blocked", 0x11, 4),
            ("partitions_guard_round_blocked", 0x12, 4),
            ("partition_fire_alarms", 0x14, 4),
            ("partition_alarm_memory", 0x15, 4),
            ("partition_fire_alarm_memory", 0x16, 4),
            ("partitions_with_violated_zones", 0x25, 4),
            ("isolated_zones", 0x26, 16),
            ("partitions_verified_alarms", 0x27, 4),
            ("masked_zones", 0x28, 16),
            ("masked_zones_memory", 0x29, 16),
            ("partitions_armed_mode_1", 0x2A, 4),
            ("partition_warning_alarms", 0x2B, 4),
        ):
            with self.subTest(group=group), mock_query(AsyncMock(return_value=bytes(size - 1) + b"\x80")
            ) as query:
                self.assertEqual(await server.get_status(group), {
                    "group": group, "active": [size * 8], "bit_capacity": size * 8,
                })
                query.assert_awaited_once_with(command, size, b"")
        with mock_query(AsyncMock(side_effect=[
            bytes([72]) + bytes(13), bytes(11) + b"\x01", bytes(31) + b"\x80"
        ])) as query:
            self.assertEqual((await server.get_status("masked_zones", True))["active"], [256])
            query.assert_awaited_with(0x28, 32, b"\x00")

    async def test_trouble_history_lengths(self):
        with mock_query(AsyncMock()) as query:
            for invalid in (0, 9):
                with self.assertRaisesRegex(ValueError, "Invalid trouble block"):
                    await panel.troubles(invalid)
            query.assert_not_awaited()
        for part, current, previous in ((1, 47, 47), (2, 26, 39), (3, 60, 60),
                                        (4, 30, 30), (5, 31, 48)):
            for memory, command, size in ((False, 0x1A + part, current),
                                           (True, 0x1F + part, previous)):
                with self.subTest(part=part, memory=memory), mock_query(AsyncMock(return_value=b"\x01" + bytes(size - 1))
                ) as query:
                    report = await server.get_troubles(part, memory)
                    self.assertEqual(report["memory"], memory)
                    self.assertEqual(report["set_bits"], [1])
                    self.assertEqual(report["part"], part)
                    query.assert_awaited_once_with(command, size)
        with mock_query(AsyncMock(return_value=bytes(34) + b"\x80\x01\x23\xfe\xff")):
            report = await server.get_troubles(2, True)
            self.assertEqual(report["set_bits"], [280])
            self.assertEqual(report["sim_cme_error"], 123)
            self.assertIsNone(report["sim_cme_error_memory"])
        with mock_query(AsyncMock(side_effect=TimeoutError)) as query:
            with self.assertRaisesRegex(server.ToolError, "ETHM_TIMEOUT"):
                await server.get_troubles(5, True)
            query.assert_awaited_once_with(0x24, 48)

    async def test_panel_reports(self):
        version = b"\x03" + b"12320230101" + b"\x01\xff"
        with mock_query(AsyncMock(side_effect=[version, bytes([1]) + bytes(46)])):
            self.assertEqual((await server.panel_info())["firmware"], "123")
            self.assertEqual((await server.get_troubles())["set_bits"], [1])


    async def test_system_status(self):
        for wire, time, flags in (
            (bytes.fromhex("20320229123456 c0 f0"), "2032-02-29T12:34:56", True),
            (bytes.fromhex("20320230123456 00 00"), None, False),
            (bytes.fromhex("ffffffffffffff 00 00"), None, False),
        ):
            with self.subTest(wire=wire.hex()), mock_query(AsyncMock(return_value=wire)
            ) as query:
                report = await server.get_system_status()
                self.assertEqual(report, {
                    "local_time": time, "clock_valid": time is not None,
                    "weekday_monday_zero": 0, "panel_type_nibble": 0,
                    "service_mode": flags, "troubles": flags,
                    "acu_100_present": flags, "int_rx_present": flags,
                    "troubles_memory": flags, "grade_2_or_3": flags,
                })
                query.assert_awaited_once_with(0x1A, 9)

    async def test_measured_values(self):
        for read, command, key, field, raw, expected in (
            (server.get_temperature, 0x7D, "zone", "celsius", 0, -55.0),
            (server.get_temperature, 0x7D, "zone", "celsius", 110, 0.0),
            (server.get_temperature, 0x7D, "zone", "celsius", 135, 12.5),
            (server.get_temperature, 0x7D, "zone", "celsius", 65535, None),
            (server.get_output_power, 0x7B, "output", "watts", 0, 0.0),
            (server.get_output_power, 0x7B, "output", "watts", 123, 12.3),
            (server.get_output_power, 0x7B, "output", "watts", 65535, None),
        ):
            with self.subTest(command=command, raw=raw), mock_query(AsyncMock(return_value=b"\x01" + raw.to_bytes(2, "big"))
            ) as query:
                self.assertEqual(await read(1), {key: 1, field: expected})
                query.assert_awaited_once_with(command, 3, b"\x01")

    async def test_measurement_invalid_address(self):
        for number in (0, 257):
            with mock_query(AsyncMock()) as query:
                with self.assertRaisesRegex(ValueError, "Invalid resource"):
                    await server.get_temperature(number)
                query.assert_not_awaited()
        with mock_query(AsyncMock(return_value=b"\x02\x00\x6e")) as query:
            with self.assertRaisesRegex(ValueError, "Wrong measurement"):
                await server.get_temperature(1)
            query.assert_awaited_once_with(0x7D, 3, b"\x01")

    async def test_measurement_extended_address(self):
        inventory = b"\x48" + bytes(13)
        extended_module = bytes(11) + b"\x01"
        with mock_query(AsyncMock(side_effect=[
            inventory, extended_module, b"\x00\x00\x7b"
        ])) as query:
            self.assertEqual(await server.get_output_power(256), {"output": 256, "watts": 12.3})
            query.assert_awaited_with(0x7B, 3, b"\x00")
            self.assertEqual(query.await_count, 3)
        with mock_query(AsyncMock(return_value=bytes(14))) as query:
            with self.assertRaisesRegex(ValueError, "Panel"):
                await server.get_temperature(129)
            query.assert_awaited_once_with(0x7E, 14)

    async def test_measurement_missing_reply(self):
        # A non-temperature zone may return no reply. A timeout is not a
        # measurement of zero or the explicit undetermined value.
        for read, command in (
            (server.get_temperature, 0x7D),
            (server.get_output_power, 0x7B),
        ):
            with mock_query(AsyncMock(side_effect=TimeoutError)) as query:
                with self.assertRaisesRegex(server.ToolError, "ETHM_TIMEOUT"):
                    await read(1)
                query.assert_awaited_once_with(command, 3, b"\x01")


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_profiles(self):
        with TemporaryDirectory() as tmp, patch.dict(
            os.environ, SATEL_EDIT_PROFILES="1", SATEL_DB=str(Path(tmp) / "reports.db")
        ):
            module = runpy.run_module("server", run_name="editable_server")
            save = module["configure_profile"]
            self.assertEqual(save("entry", "doors", [3, 1, 3])["numbers"], [1, 3])
            with self.assertRaises(sqlite3.IntegrityError):
                save("entry", "doors", [4])
            with mock_query(AsyncMock(return_value=b"\x07" + bytes(7))):
                self.assertEqual((await module["run_profile"]("entry"))["active"], [1, 3])
            save("entry", "outputs", [256], extended=True, replace=True)
            self.assertEqual(module["list_profiles"]()["entry"]["numbers"], [256])
            for args in [("bad!", "doors", [1]), ("ok", "doors", [2], True),
                         ("ok", "doors", []), ("ok", "doors", [65])]:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    save(*args)

    def test_profile_restart_read_only(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "reports #1.sqlite"
            with patch.dict(os.environ, SATEL_DB=str(path), SATEL_EDIT_PROFILES="0"):
                initial = runpy.run_module("server", run_name="empty_instance")
                self.assertEqual(initial["list_profiles"](), {})
                self.assertFalse(path.exists())
            with patch.dict(os.environ, SATEL_DB=str(path), SATEL_EDIT_PROFILES="1"):
                editor = runpy.run_module("server", run_name="editor")
                saved = editor["configure_profile"]("entry", "doors", [1, 1, 64])
            with patch.dict(os.environ, SATEL_DB=str(path), SATEL_EDIT_PROFILES="0"):
                reader = runpy.run_module("server", run_name="reader")
                self.assertNotIn("configure_profile", reader)
                self.assertEqual(reader["list_profiles"](), {"entry": saved})
                with closing(reader["db"]()) as conn, self.assertRaisesRegex(
                    sqlite3.OperationalError, "readonly"
                ):
                    conn.execute("DELETE FROM profiles WHERE name = ?", ("entry",))

    def test_transport_selection(self):
        with patch.dict(os.environ, MCP_TRANSPORT="stdio"), patch("mcp.server.MCPServer.run") as start:
            runpy.run_module("server", run_name="__main__")
            start.assert_called_once_with()
        with patch.dict(os.environ, MCP_TRANSPORT="invalid"), self.assertRaises(ValueError):
            runpy.run_module("server", run_name="__main__")

    def test_http_startup(self):
        with TemporaryDirectory() as tmp, patch("uvicorn.run") as serve:
            token = Path(tmp) / "token"
            token.write_text("x" * 40)
            with patch.dict(os.environ, MCP_TRANSPORT="streamable-http", MCP_TOKEN_FILE=str(token),
                            MCP_HOSTS="localhost:8000", MCP_BIND="127.0.0.1"):
                runpy.run_module("server", run_name="__main__")
            self.assertEqual(serve.call_args.kwargs["host"], "127.0.0.1")
            self.assertFalse(serve.call_args.kwargs["access_log"])

    async def test_guardrails(self):
        with self.assertRaises(ValueError):
            server.http_app("short", ["localhost"])
        with self.assertRaises(ValueError):
            server.http_app("x" * 40, ["*"])
        app = server.http_app("x" * 40, ["test"])
        async with app.router.lifespan_context(app), httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.post("/mcp", headers={"Authorization": "Bearer invalid"})
            self.assertEqual(response.status_code, 401)
            rejected = await client.post(
                "/mcp", headers={"Authorization": "Bearer " + "x" * 40, "Host": "invalid.test"},
                json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            )
            self.assertEqual(rejected.status_code, 421)

    def test_capabilities(self):
        with patch.dict(os.environ, SATEL_HOST="panel.invalid", SATEL_PORT="7094",
                        SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE=""):
            caps = server.capabilities()
            self.assertTrue(caps["configured"])
            self.assertFalse(caps["panel_writes"])
            self.assertEqual(set(caps["groups"]), set(panel.MAPS))
            self.assertEqual(set(get_args(server.Group)), set(panel.MAPS))
            self.assertEqual(caps["telemetry"], ["get_system_status", "get_temperature", "get_output_power"])


class DiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    async def test_busy_and_result(self):
        for response, args in [(panel.receive, (0, 0)), (panel.encrypted_reply, (None,))]:
            reader = asyncio.StreamReader()
            reader.feed_data(b"Busy")
            with self.assertRaisesRegex(ConnectionError, "busy"):
                await response(reader, *args)
        reader = asyncio.StreamReader()
        reader.feed_data(panel.frame(b"\xef\x02"))
        with self.assertRaisesRegex(ValueError, "ETHM result 0x02"):
            await panel.receive(reader, 0, 0)

    async def test_reset_during_close(self):
        for payload in (panel.frame(b"\x00\x01"), b"Busy"):
            reader = asyncio.StreamReader()
            reader.feed_data(payload)
            writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock(side_effect=ConnectionResetError))
            with (
                patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                           SATEL_HOST="panel.invalid", SATEL_PORT="7094"),
                patch.object(asyncio, "open_connection", return_value=(reader, writer)),
            ):
                if payload == b"Busy":
                    with self.assertRaises(panel.BusyError):
                        await panel.query(0, 1)
                else:
                    result = await panel.query(0, 1)
                    self.assertEqual(result, b"\x01")
            writer.wait_closed.assert_awaited_once()

    async def test_queries_share_one_process_lock(self):
        entered = asyncio.Event()
        release = asyncio.Event()
        commands = []

        async def exchange(reader, writer, handler, command, size, args=b""):
            commands.append(command)
            if command == 0x7E:
                entered.set()
                await release.wait()
            return bytes(size)

        writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
        with (
            patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                       SATEL_HOST="panel.invalid", SATEL_PORT="7094"),
            patch.object(panel, "lock", asyncio.Lock()),
            patch.object(asyncio, "open_connection", return_value=(asyncio.StreamReader(), writer)) as connect,
            patch.object(panel, "exchange", side_effect=exchange),
        ):
            async with asyncio.TaskGroup() as tasks:
                first = tasks.create_task(panel.inventory_with_module())
                await entered.wait()
                second = tasks.create_task(panel.query(0x1A, 9))
                try:
                    await asyncio.sleep(0)
                    self.assertEqual(commands, [0x7E])
                finally:
                    release.set()
            self.assertEqual(first.result()["module_status"], "ok")
            self.assertEqual(second.result(), bytes(9))
            self.assertEqual(commands, [0x7E, 0x7C, 0x1A])
            self.assertEqual(connect.await_count, 2)

    async def test_compound_timeout_keeps_inventory_and_closes(self):
        reader = asyncio.StreamReader()
        reader.feed_data(panel.frame(b"\x7e\x01" + b"99920250101" + b"\x00\xff"))
        writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
        timeout = asyncio.timeout
        with (
            patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                       SATEL_HOST="panel.invalid", SATEL_PORT="7094"),
            patch.object(asyncio, "timeout", side_effect=lambda _: timeout(0.05)),
            patch.object(asyncio, "open_connection", return_value=(reader, writer)) as connect,
        ):
            result = await server.panel_info(include_module=True)
        self.assertEqual(result["module_status"], "timeout")
        self.assertIsNone(result["module"])
        self.assertEqual(result["max_zones"], 32)
        connect.assert_awaited_once()
        self.assertEqual(writer.write.call_count, 2)
        writer.close.assert_called_once()
        writer.wait_closed.assert_awaited_once()

    async def test_extended_capability_checks_share_socket(self):
        for supported in (False, True):
            with self.subTest(supported=supported):
                reader = asyncio.StreamReader()
                reader.feed_data(panel.frame(b"\x7e\x48" + bytes(13)))
                reader.feed_data(panel.frame(b"\x7c" + bytes(11) + bytes([int(supported)])))
                reader.feed_data(panel.frame(b"\x17" + bytes(31) + b"\x80"))
                writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
                with (
                    patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                               SATEL_HOST="panel.invalid", SATEL_PORT="7094"),
                    patch.object(asyncio, "open_connection", return_value=(reader, writer)) as connect,
                ):
                    if supported:
                        report = await panel.status("outputs", True)
                        self.assertEqual(report["active"], [256])
                    else:
                        with self.assertRaisesRegex(ValueError, "Module"):
                            await panel.status("outputs", True)
                connect.assert_awaited_once()
                expected = [panel.frame(b"\x7e"), panel.frame(b"\x7c")]
                if supported:
                    expected.append(panel.frame(b"\x17\x00"))
                self.assertEqual([call.args[0] for call in writer.write.call_args_list], expected)
                writer.close.assert_called_once()

    async def test_stalled_socket_cleanup_is_bounded(self):
        reader = asyncio.StreamReader()
        reader.feed_data(panel.frame(b"\x00\x01"))

        async def stalled():
            await asyncio.Future()

        writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock(side_effect=stalled))
        wait_for = asyncio.wait_for

        async def shorter_wait(awaitable, timeout):
            return await wait_for(awaitable, timeout=0.05 if timeout == 1 else timeout)

        with (
            patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                       SATEL_HOST="panel.invalid", SATEL_PORT="7094"),
            patch.object(asyncio, "wait_for", side_effect=shorter_wait),
            patch.object(asyncio, "open_connection", return_value=(reader, writer)) as connect,
        ):
            self.assertEqual(await panel.query(0, 1), b"\x01")
        connect.assert_awaited_once()
        writer.close.assert_called_once()
        writer.wait_closed.assert_awaited_once()

    async def test_network_errors(self):
        with patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                        SATEL_HOST="panel.invalid", SATEL_PORT="7094"):
            with patch.object(asyncio, "open_connection", side_effect=TimeoutError):
                with self.assertRaisesRegex(TimeoutError, "budget"):
                    await panel.status("doors")
            with patch.object(asyncio, "open_connection", side_effect=ConnectionRefusedError):
                with self.assertRaisesRegex(ConnectionError, "unavailable"):
                    await panel.status("doors")

    async def test_description(self):
        record = bytes.fromhex("30 41 c2 00 0d 02 07 00 01 02 03 ff ff ff")
        reply = b"\x85\x02" + bytes(3) + "Powrót".encode("cp1250").ljust(46)
        with patch.dict(os.environ, SATEL_ENCODING="cp1250"):
            with mock_query(AsyncMock(side_effect=[record, reply])) as query:
                result = await server.get_event(describe=True)
                self.assertEqual(result["description"], "Powrót")
                query.assert_awaited_with(0x8F, 51, b"\x85\x02")
        for error in (ValueError("rejected"), panel.BusyError(), TimeoutError(), LookupError()):
            with mock_query(AsyncMock(side_effect=[record, error])):
                result = await server.get_event(describe=True)
                self.assertIsNone(result["description"])
                self.assertEqual(result["previous"], panel.sign_cursor("010203", "single"))
                self.assertEqual(result["code"], 258)
        with mock_query(AsyncMock(return_value=bytes(51))):
            with self.assertRaisesRegex(ValueError, "Wrong event description"):
                await panel.event_text(1, False)
        with mock_query(AsyncMock(return_value=bytes(14))):
            self.assertEqual(await server.get_event(panel.sign_cursor("000000", "single"), True), {"end": True})
        with mock_query(AsyncMock(side_effect=ConnectionError())):
            with self.assertRaisesRegex(server.ToolError, "ETHM_UNAVAILABLE"):
                await server.get_event(describe=True)

        @asynccontextmanager
        async def interrupted_close():
            yield AsyncMock(return_value=bytes(14))
            raise ConnectionError()

        with patch.object(panel, "query_session", interrupted_close):
            with self.assertRaisesRegex(server.ToolError, "ETHM_UNAVAILABLE"):
                await server.get_event(panel.sign_cursor("000000", "single"), True)

    async def test_trouble_positions(self):
        payload = b"\x01" + bytes(39) + b"\xc0" + bytes(6)
        with mock_query(AsyncMock(side_effect=[payload, bytes(26)])):
            report = await server.get_troubles()
            self.assertEqual(report["conditions"], ["panel_battery", "panel_ac"])
            self.assertEqual(report["unmapped_bits"], [1])
            self.assertEqual(report["set_bits"], [1, 327, 328])
            self.assertEqual((await server.get_troubles(2))["conditions"], [])

    async def test_year_wrap(self):
        for first, year in [(0xE0, 3), (0x20, 0)]:
            data = bytes([first]) + bytes(10) + b"\xff\xff\xff"
            with mock_query(AsyncMock(return_value=data)):
                self.assertEqual((await server.get_event())["year_mod_4"], year)


class MeasurementDeadlineTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_silence_allows_the_next_point(self):
        valid = panel.frame(b"\x7d\x01\x00\x6e")
        corrupt = valid[:-4] + bytes([valid[-4] ^ 1]) + valid[-3:]
        cases = (
            (corrupt, "invalid"),
            (panel.frame(b"\x7b\x01\x00\x6e"), "invalid"),
            (panel.frame(b"\x7d\x01"), "invalid"),
            (valid[:3], "invalid"),
            (corrupt + valid, "measured"),
            (b"", "timeout"),
        )
        timeout = asyncio.timeout
        for payload, outcome in cases:
            streams = []
            for wire in (panel.frame(b"\x7e\x03" + bytes(13)), payload,
                         panel.frame(b"\x7d\x02\x00\x70")):
                reader = asyncio.StreamReader()
                reader.feed_data(wire)  # Keep open after the last byte.
                streams.append((reader, Mock(drain=AsyncMock(), wait_closed=AsyncMock())))
            with (
                self.subTest(outcome=outcome, length=len(payload)),
                patch.dict(os.environ, SATEL_MODE="isolated-plaintext", SATEL_KEY_FILE="",
                           SATEL_HOST="panel.invalid", SATEL_PORT="7094"),
                patch.object(asyncio, "timeout", side_effect=lambda _: timeout(0.05)),
                patch.object(asyncio, "open_connection", side_effect=streams) as connect,
            ):
                if outcome == "invalid":
                    with self.assertRaisesRegex(ValueError, "^No valid matching response before deadline$"):
                        await server.get_measurements([1, 2], separate=True)
                    self.assertEqual(connect.await_count, 2)
                    streams[2][1].write.assert_not_called()
                else:
                    result = await server.get_measurements([1, 2], separate=True)
                    self.assertEqual([p["status"] for p in result["temperatures"]], [outcome, "measured"])
                    self.assertEqual(connect.await_count, 3)
                streams[1][1].close.assert_called_once()
