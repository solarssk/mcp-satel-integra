"""Report contracts exercised with deterministic, site-independent data."""

import json
import unittest
from unittest.mock import AsyncMock, call, patch

import panel
import reports
import server
from test_contract import mock_query
from test_meanings import record


def model(code=3):
    return bytes([code]) + b"12320230101" + bytes([1, 255])


def module(flags):
    return b"20520250101" + bytes([flags])


def slot(variant, number, function=0, suffix=b"", name=b"fixture"):
    return bytes([variant, number, function]) + name.ljust(16) + suffix


def session(*replies):
    return mock_query(AsyncMock(side_effect=replies))


class InventoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_pages_and_explicit_selection(self):
        with session(model(0), slot(1, 23), slot(1, 24)) as wire:
            page = await server.get_inventory("zone", start=23)
            self.assertEqual(page["count"], 2)
            self.assertIsNone(page["next_start"])
            self.assertEqual(page["last_allowed"], 24)
            self.assertNotIn("fixture", json.dumps(page))
            self.assertEqual(wire.await_count, 3)
        with session(slot(3, 129, 2)) as wire:
            page = await server.get_inventory("expander", limit=1, include_names=True)
            self.assertEqual(page["next_start"], 130)
            self.assertEqual(page["items"][0]["name"], "fixture")
            wire.assert_awaited_once_with(0xEE, 19, b"\x03\x81")
        with session(slot(3, 210, 8), slot(3, 193, 1)):
            page = await server.get_inventory("keypad", numbers=[210, 193])
            self.assertEqual([x["number"] for x in page["items"]], [210, 193])
            self.assertIsNone(page["next_start"])
        with session(model(72), module(1), slot(17, 0, 25, b"\x01\x40")) as wire:
            page = await server.get_inventory("output", start=256, details=True)
            self.assertEqual(page["items"][0]["duration_seconds"], 32)
            wire.assert_awaited_with(0xEE, 21, b"\x11\x00")
        with session(model(), slot(5, 6, 9, b"\x04")):
            page = await server.get_inventory("zone", numbers=[6], details=True)
            self.assertEqual(page["items"][0]["partition"], 4)

    async def test_selection_validation(self):
        with session() as wire:
            for args in ({"limit": 0}, {"limit": 9}, {"start": 0}, {"numbers": []},
                         {"numbers": [1, 1]}, {"start": 1, "numbers": [3]},
                         {"limit": 1, "numbers": [1, 2]}, {"numbers": [257]}):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    await server.get_inventory("zone", **args)
            with self.assertRaises(ValueError):
                await server.get_inventory("timer", details=True)
            wire.assert_not_awaited()
        for code, args in [(255, {}), (0, {"start": 25}), (1, {"numbers": [33]})]:
            with session(model(code)) as wire, self.assertRaises(ValueError):
                await server.get_inventory("zone", **args)
            wire.assert_awaited_once()
        with session(model(72), module(0)) as wire, self.assertRaises(ValueError):
            await server.get_inventory("output", numbers=[200])
        self.assertEqual(wire.await_count, 2)

    async def test_partition_variants(self):
        for state, label in enumerate(["inactive", "set", "running", None]):
            seconds = ((state << 14) + 16383).to_bytes(2, "big")
            with session(model(), slot(18, 5, 1, b"\x03\xff\x83" + seconds)) as wire:
                item = await server.get_partition_settings(5)
                wire.assert_awaited_with(0xEE, 24, b"\x12\x05")
                self.assertEqual(item["object"], 3)
                self.assertEqual(item["auto_arm_deferral"],
                                 {"state": label, "state_code": state, "seconds_field": 16383})
                self.assertNotIn("name", item)
                self.assertNotIn("timer_or_partition_bits", item)
                self.assertEqual(len(item["options"]), 11)
                self.assertTrue(all(item["options"].values()))
        data = slot(19, 3, 0, bytes.fromhex("01 14 03 8001 01000080"))
        with session(model(), data) as wire:
            item = await server.get_partition_settings(3, dependencies=True, include_name=True)
            wire.assert_awaited_with(0xEE, 28, b"\x13\x03")
            self.assertEqual(item["name"], "fixture")
            self.assertEqual(item["timer_or_partition_bits"], [1, 32])
            self.assertNotIn("fixed_block_time", item["options"])
            self.assertTrue(item["options"]["timer_priority"])
            self.assertTrue(item["options"]["alarm_verification"])
            self.assertFalse(item["options"]["infinite_exit"])
            self.assertEqual(item["auto_arm_deferral"]["seconds_field"], 1)
        with session(model(0)) as wire, self.assertRaises(ValueError):
            await server.get_partition_settings(5)
        wire.assert_awaited_once()
        with session(model(), slot(18, 2, 1, bytes(5))), self.assertRaises(ValueError):
            await server.get_partition_settings(3)


class HistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_suppressed_status(self):
        with session(bytes.fromhex("01000080")) as wire:
            output = await server.get_status("armed_partitions", suppressed=True, explain=True)
            self.assertTrue(output["suppressed_requested"])
            self.assertEqual(output["active"], [1, 32])
            wire.assert_awaited_once_with(9, 4, b"")
        with session() as wire, self.assertRaises(ValueError):
            await server.get_status("doors", suppressed=True)
        wire.assert_not_awaited()

    async def test_grade_disabled(self):
        with patch.dict("os.environ", SATEL_GRADE_HISTORY="0"), session() as wire:
            with self.assertRaisesRegex(ValueError, "disabled"):
                await server.get_event_history(grade=True)
            wire.assert_not_awaited()

    @patch.dict("os.environ", SATEL_GRADE_HISTORY="1")
    async def test_grade_history(self):
        start = bytes.fromhex("00ffff")
        first = record(401, flags=0x10)[:11] + start
        with session(first) as wire:
            page = await server.get_event_history(grade=True, limit=1)
            wire.assert_awaited_once_with(0x8C, 14, start)
            self.assertEqual(page["log"], "grade_2_3")
            self.assertEqual(page["matched"], 1)
            self.assertNotIn("source", json.dumps(page))
            self.assertEqual(page["next_cursor"], panel.sign_cursor("00ffff.010203", "grade"))
        with session(bytes(11) + bytes.fromhex("010203")) as wire:
            end = await server.get_event_history(page["next_cursor"], grade=True)
            self.assertTrue(end["end"])
            self.assertIsNone(end["next_cursor"])
            wire.assert_awaited_once_with(0x8C, 14, bytes.fromhex("010203"))
        with session() as wire:
            for cursor, grade in [(page["next_cursor"], False), ("010203", True),
                                  ("ffffff", True), (panel.sign_cursor("ffffff.010203", "standard"), True)]:
                with self.assertRaises(ValueError):
                    await server.get_event_history(cursor, grade=grade)
            wire.assert_not_awaited()
        with self.assertRaises(ValueError):
            await server.get_event_history(panel.sign_cursor("010203", "grade"), grade=True)
        for bad in (record(401), first[:8] + start + start, first[:8] + bytes.fromhex("ffffff") + start,
                    bytes([1]) + first[1:]):
            with session(bad) as wire, self.assertRaises(ValueError):
                await server.get_event_history(grade=True)
            wire.assert_awaited_once()

    async def test_grade_replay(self):
        raw = record(401, flags=0x30)[:11] + bytes.fromhex("00ffff")
        with patch.dict("os.environ", SATEL_GRADE_HISTORY="1"), session(raw):
            token = (await server.get_event_history(grade=True, limit=1))["next_cursor"]
        with patch.dict("os.environ", SATEL_GRADE_HISTORY="0"), session(raw) as wire:
            with self.assertRaisesRegex(ValueError, "disabled"):
                await server.get_event_history(grade=True, cursor=token)
            for value in (token, "010203", "ffffff.010203", token.replace("00ffff", "ffffff"), "ź"):
                with self.assertRaises(ValueError):
                    await server.get_event(value)
                with self.assertRaises(ValueError):
                    await server.get_event_history(value)
                with self.assertRaises(ValueError):
                    await server.get_resource_history("zone", 1, cursor=value)
            wire.assert_not_awaited()

    async def test_single_cursor(self):
        with session(record(401), bytes(11) + bytes.fromhex("010203")):
            token = (await server.get_event())["previous"]
            self.assertTrue((await server.get_event(token))["end"])
        with session(record(401)[:8] + bytes.fromhex("ffffffffffff")), self.assertRaises(ValueError):
            await server.get_event()
        with patch.object(panel, "_CURSOR_KEY", bytes(32)), session() as wire:
            with self.assertRaises(ValueError):
                await server.get_event(token)
            wire.assert_not_awaited()

    async def test_order_filters_cursors_and_redaction(self):
        a = record(401, False)
        b = record(401, True)[:8] + bytes.fromhex("020304010203")
        end = bytes(11) + bytes.fromhex("020304")
        with session(a, b, end) as wire:
            page = await server.get_event_history(oldest_first=True)
            self.assertEqual([row["restore"] for row in page["items"]], [True, False])
            self.assertEqual((page["matched"], page["scanned"], page["end"]), (2, 2, True))
            self.assertEqual(sum(page["by_category"].values()), 2)
            self.assertNotIn("source", json.dumps(page))
            self.assertIsNone(page["next_cursor"])
            self.assertEqual(wire.await_args_list, [
                call(0x8C, 14, bytes.fromhex(k)) for k in ("ffffff", "010203", "020304")])
        with session(a) as wire:
            page = await server.get_event_history(code=401, restore=True, scan_limit=1)
            self.assertEqual((page["matched"], page["next_cursor"]), (0, panel.sign_cursor("ffffff.010203", "standard")))
            self.assertFalse(page["end"])
            wire.assert_awaited_once()
        with session(b) as wire:
            page = await server.get_event_history(cursor=page["next_cursor"], code=401, restore=True,
                                                  month=5, day=1, category=2, include_sources=True, limit=1)
            self.assertEqual(page["next_cursor"], panel.sign_cursor("ffffff.010203.020304", "standard"))
            self.assertEqual(page["items"][0]["meaning"]["source"]["number"], 3)
            wire.assert_awaited_once()
        with session(record(58, True, source=87)):
            page = await server.get_event_history(include_sources=True, limit=1)
            self.assertIsNone(page["items"][0]["meaning"]["source"])
            self.assertNotIn("partition_bits", page["items"][0])
            self.assertNotIn("source", page["items"][0])

    async def test_cycle_between_filtered_pages_and_page_budget(self):
        def event_at(now, previous):
            return record(71)[:8] + bytes.fromhex(previous + now)

        for settings in ({"limit": 1}, {"scan_limit": 1, "code": 2}):
            with session(event_at("ffffff", "000001"), event_at("000001", "000002"),
                         event_at("000002", "000001")) as wire:
                first = await server.get_event_history(**settings)
                second = await server.get_event_history(cursor=first["next_cursor"], **settings)
                with self.assertRaisesRegex(ValueError, "advance"):
                    await server.get_event_history(cursor=second["next_cursor"], **settings)
                self.assertEqual(wire.await_count, 3)
        cursor = "ffffff"
        for page in range(1, 65):
            start = (page - 1) * 16
            entries = [event_at(f"{n:06x}" if n else "ffffff", f"{n+1:06x}") for n in range(start, start + 16)]
            with session(*entries):
                data = await server.get_event_history(cursor=cursor, limit=16)
            self.assertEqual(data["matched"], 16)
            self.assertEqual(data["page"], page)
            self.assertFalse(data["end"])
            self.assertEqual(data["truncated"], page == 64)
            cursor = data["next_cursor"]
        self.assertIsNone(cursor)
        with session() as wire:
            for cursor in ["a" * 13000, "a" * 12400, "gggggg", "000001." * 64 + "000002", ".000001",
                           "abcdefa.000001", "000001000002.000001", "00ffff.000001"]:
                with self.assertRaises(ValueError):
                    await server.get_event_history(panel.sign_cursor(cursor, "standard"))
            wire.assert_not_awaited()

    async def test_no_retries_on_invalid_slots_or_cycles(self):
        with session() as wire:
            for k, v in (("category", 8), ("day", 0), ("month", 13), ("limit", 17),
                         ("scan_limit", 33), ("code", 1024), ("cursor", "00ffff")):
                with self.subTest(field=k), self.assertRaises(ValueError):
                    await server.get_event_history(**{k: v})
            wire.assert_not_awaited()
        a = record(71)
        b = a[:8] + bytes.fromhex("020304010203")
        c = a[:8] + bytes.fromhex("010203020304")
        for frames in ((a[:8] + bytes.fromhex("ffffffffffff"),), (a, b, c),
                       (a[:8] + bytes.fromhex("00ffffffffff"),), (record(71, flags=32),)):
            with session(*frames) as wire, self.assertRaises(ValueError):
                await server.get_event_history()
            self.assertEqual(wire.await_count, len(frames))
        with session(a, TimeoutError()) as wire, self.assertRaisesRegex(server.ToolError, "ETHM_TIMEOUT"):
            await server.get_event_history()
        self.assertEqual(wire.await_count, 2)


class ReportTests(unittest.IsolatedAsyncioTestCase):
    async def test_report_and_model_limits(self):
        for bad in ([], ["doors", "doors"], ["undefined"], ["doors"] * 33):
            with session() as wire, self.assertRaises(ValueError):
                await server.get_status_report(bad)
            wire.assert_not_awaited()
        with session(model(72), module(1), bytes(31) + b"\x80", b"\x01" + bytes(7)) as wire:
            data = await server.get_status_report(["outputs", "doors"])
            self.assertEqual(data["reports"]["outputs"]["active"], [256])
            self.assertEqual(data["reports"]["doors"]["active"], [1])
            self.assertEqual(wire.await_args_list[-2:], [call(0x17, 32, b"\x00"), call(0x18, 8, b"")])
        with session(model(72), bytes(4)) as wire:
            await server.get_status_report(["partition_alarms"])
            self.assertEqual(wire.await_count, 2)
        with session(model(), panel.BusyError()) as wire, self.assertRaisesRegex(server.ToolError, "ETHM_BUSY"):
            await server.get_diagnostics()
        self.assertEqual(wire.await_count, 2)

    async def test_diagnostics(self):
        for memory in (False, True):
            statuses = [bytes(size) for _, size in panel.MAPS.values()]
            statuses[0] = b"\x10" + bytes(15)
            blocks = [bytes(n) for n in panel.TROUBLE_SIZES]
            blocks[2] = bytes([4] * 15) + b"\x01" + bytes(44)
            saved = [bytes(n) for n in panel.TROUBLE_MEMORY_SIZES]
            saved[1] = bytes(35) + b"\x00\x01\x12\x34"
            with session(model(), bytes.fromhex("20320229123456 00 20"),
                         *statuses, *blocks, *saved) as wire:
                data = await server.get_diagnostics(include_memory=memory)
                self.assertEqual(wire.await_count, 44 if memory else 39)
                self.assertEqual(data["reports_read"], 32)
                self.assertEqual(set(data["active_reports"]), {"violations"})
                self.assertEqual(data["active_reports"]["violations"]["active"], [5])
                self.assertEqual(data["current_faults"][2], {"part": 3, "positions": [121], "count": 1})
                self.assertFalse(data["system"]["troubles"])
                self.assertTrue(data["system"]["troubles_memory"])
                if memory:
                    self.assertEqual(data["stored_faults"][1]["sim_cme_error_memory"], 1234)
                else:
                    self.assertIsNone(data["stored_faults"])

    async def test_changed_reports(self):
        self.assertEqual(set(reports.CHANGES), set(range(50)))
        for width, flags in [(5, 0), (6, 1), (7, 2)]:
            data = b"\x01" + bytes(width - 2) + b"\x80"
            with session(*([module(flags)] if flags else []), data) as wire:
                result = await server.get_changed_reports(width)
                self.assertEqual(result["changes"][0], {"command": "0x00", "report": "violations"})
                self.assertEqual(result["changes"][1]["report"],
                                 {5: "partitions_verified_alarms", 6: "troubles_memory_7", 7: None}[width])
                wire.assert_awaited_with(0x7F, width, bytes(width - 5))
        for width in (6, 7):
            with session(module(0)) as wire, self.assertRaises(ValueError):
                await server.get_changed_reports(width)
            wire.assert_awaited_once()
        with session() as wire, self.assertRaises(ValueError):
            await server.get_changed_reports(12)
        wire.assert_not_awaited()

    def test_search(self):
        rows = list(reports.catalog_rows())
        self.assertEqual(len(rows), 748)
        self.assertTrue(all(x["reference"] for x in rows))
        page = server.search_catalog("  AlArM ", limit=2)
        later = server.search_catalog("alarm", offset=page["next_offset"])
        self.assertEqual(page["next_offset"], 2)
        self.assertEqual(later["total"], page["total"])
        self.assertNotIn(page["items"][0], later["items"])
        status = server.search_catalog("masked_zones", domain="status")
        self.assertEqual(status["total"], 2)
        self.assertIn("0x28", status["items"][0]["reference"])
        self.assertIsNone(status["next_offset"])
        self.assertEqual(server.search_catalog("absent-test-term")["items"], [])
        for bad in ({"query": " "}, {"query": "X" * 81}, {"limit": 51}, {"offset": -1}):
            with self.assertRaises(ValueError):
                server.search_catalog(**{"query": "x", **bad})


class ExtraTroubleTests(unittest.IsolatedAsyncioTestCase):
    async def test_guarded_blocks(self):
        for part in (6, 7):
            with session(model()) as wire, self.assertRaises(ValueError):
                await server.get_troubles(part)
            wire.assert_awaited_once_with(0x7E, 14)
        with session(module(1)) as wire, self.assertRaises(ValueError):
            await server.get_troubles(8)
        wire.assert_awaited_once_with(0x7C, 12)

    async def test_radio_and_upper_bank(self):
        for part, memory, cmd, size in [(6, False, 44, 45), (6, True, 46, 45),
                                        (7, False, 45, 47), (7, True, 47, 48)]:
            with session(model(72), module(1), b"\xff" * size) as wire:
                report = await server.get_troubles(part, memory, explain=True)
                wire.assert_awaited_with(cmd, size)
                items = report["meaning"]["items"]
                if part == 6:
                    self.assertEqual((len(items), items[-1]["index"]), (360, 120))
                elif memory:
                    self.assertEqual((len(items), items[-1]["zone"]), (384, 256))
                else:
                    self.assertEqual(report["jam_levels"], [255] * 15)
                    self.assertEqual((len(items), items[0]["zone"]), (256, 129))
                self.assertEqual(report["unmapped_bits"], [])

    async def test_gsm_fields_and_reserved_bits(self):
        data = bytes.fromhex("ff ff ff 01 0000 3456") + bytes(48) + bytes.fromhex("01 00 00 80 0001 ffff")
        for memory in (False, True):
            with session(module(2), data) as wire:
                result = await server.get_troubles(8, memory, explain=memory)
                wire.assert_awaited_with(0x31 if memory else 0x30, 64)
                self.assertEqual(result["set_bits"], [*range(1, 26), 449, 480])
                self.assertEqual(result["unmapped_bits"], [480])
                self.assertEqual(result["sim_errors"][0], {"address": 0, "sim1": 0, "sim2": 3456})
                self.assertEqual(result["sim_errors"][-1], {"address": 7, "sim1": 1, "sim2": None})
                if memory:
                    self.assertEqual(result["meaning"]["items"][-2]["address"], 7)
                    self.assertIsNone(result["meaning"]["items"][-1]["label"])
                else:
                    self.assertNotIn("meaning", result)


class HistoryFilterTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_domain_and_bank_are_both_required(self):
        for kind, number, event, matched in (
            ("zone", 3, record(130), 1),
            ("zone", 3, record(130, extension=1), 0),
            ("zone", 3, record(130, extension=2), 0),
            ("zone", 131, record(130, extension=1), 1),
            ("zone", 3, record(130, source=131), 0),
            ("zone", 3, record(401), 0),
            ("zone", 3, record(58, True), 0),
            ("zone", 3, record(130, source=0), 0),
            ("zone", 3, record(95), 0),
            ("output", 3, record(95), 1),
            ("output", 3, record(130), 0),
            ("output", 256, record(96, source=128, extension=1), 1),
        ):
            with self.subTest(kind=kind, number=number, event=event), session(model(72), event) as wire:
                page = await server.get_resource_history(kind, number, scan_limit=1)
                self.assertEqual(page["matched"], matched)
                self.assertEqual(page["next_cursor"], panel.sign_cursor("ffffff.010203", "standard"))
                self.assertNotIn("source", json.dumps(page))
                self.assertEqual(wire.await_args_list, [call(0x7E, 14), call(0x8C, 14, b"\xff\xff\xff")])
        with session(model(0)) as wire, self.assertRaises(ValueError):
            await server.get_resource_history("zone", 25)
        wire.assert_awaited_once()

    async def test_local_time_and_counts_by_variant(self):
        a = record(130, minutes=765)
        b = record(130, True, minutes=764)[:8] + bytes.fromhex("020304010203")
        c = record(130, minutes=763)[:8] + bytes.fromhex("030405020304")
        with session(a, b, c):
            data = await server.get_event_history(from_minute=763, through_minute=765, scan_limit=3)
            self.assertEqual([(v["restore"], v["count"]) for v in data["by_variant"]],
                             [(False, 2), (True, 1)])
        with session(model(), a, b, c):
            data = await server.get_resource_history("zone", 3, from_minute=764, through_minute=764,
                                                     month=5, scan_limit=3)
            self.assertEqual([x["minutes"] for x in data["items"]], [764])
        with session(record(130, minutes=1440)):
            self.assertEqual((await server.get_event_history(from_minute=0, scan_limit=1))["matched"], 0)
        with session(record(130, minutes=0)):
            self.assertEqual((await server.get_event_history(through_minute=0, limit=1))["matched"], 1)
        with session() as wire:
            for low, high in ((50, 49), (None, 1440), (-1, None)):
                with self.assertRaises(ValueError):
                    await server.get_event_history(from_minute=low, through_minute=high)
            with self.assertRaises(ValueError):
                await server.get_resource_history("output", 0)
            wire.assert_not_awaited()


class ReadCoverageTests(unittest.IsolatedAsyncioTestCase):
    async def test_partial_slots(self):
        with session(model(), slot(1, 4), panel.PanelResultError(8), slot(1, 6)):
            page = await server.get_inventory("zone", start=4, limit=3)
            self.assertEqual([x["number"] for x in page["items"]], [4, 6])
            self.assertEqual(page["errors"], [{"number": 5, "result": "0x08"}])
            self.assertEqual((page["requested"], page["count"], page["next_start"]), (3, 2, 7))
        with session(panel.PanelResultError(8)):
            page = await server.get_inventory("timer", numbers=[54])
            self.assertTrue(page["partial"])
            self.assertEqual(page["items"], [])
        for exc in (panel.PanelResultError(2), ValueError(), panel.BusyError(), TimeoutError()):
            with session(exc) as wire, self.assertRaises((ValueError, server.ToolError)):
                await server.get_inventory("timer")
            wire.assert_awaited_once()

    async def test_independent_readings(self):
        with session(model(), panel.SilentReplyTimeout(), b"\x05\xff\xff", b"\x07\0\0"):
            result = await server.get_measurements([3, 5], [7], separate=True)
        self.assertEqual(result["temperatures"], [{"zone": 3, "status": "timeout"},
                                                  {"zone": 5, "status": "undetermined", "celsius": None}])
        self.assertEqual(result["output_powers"], [{"output": 7, "watts": 0, "status": "measured"}])
        self.assertEqual((result["timeouts"], result["undetermined"]), (1, 1))
        with session(model(), panel.BusyError()) as wire, self.assertRaises(server.ToolError):
            await server.get_measurements([3, 5], separate=True)
        self.assertEqual(wire.await_count, 2)

    def test_wire_type_hints(self):
        self.assertIn("DLOADX", server.explain_code("partition", 0)["label"])
        self.assertIn("model niepotwierdzony", server.explain_code("expander", 12)["label"])
        self.assertIsNone(panel.decode_system(bytes(7) + bytes([7, 0]))["weekday_monday_zero"])
        self.assertEqual(panel.decode_system(bytes(7) + bytes([0x83, 0xF8]))["panel_type_nibble"], 8)

    async def test_short_description(self):
        reply = bytes.fromhex("0401") + bytes.fromhex("ff 8001") + b"Fixture".ljust(16)
        with session(record(1, True), reply) as wire:
            event = await server.get_event(describe=True, text_format="short")
            self.assertEqual(event["description"], "Fixture")
            self.assertEqual(event["description_meta"], {
                "long_kind": 255, "long_label": None, "catalog_match": None,
                "short_mask": 32769, "short_fields": ["partition", "monitoring"],
            })
            self.assertEqual(wire.await_count, 2)
            wire.assert_awaited_with(0x8F, 21, bytes.fromhex("0401"))
        with session(record(1, True), bytes(21)):
            event = await server.get_event(describe=True, text_format="short")
            self.assertIsNone(event["description"])
            self.assertIsNone(event["description_meta"])
            self.assertEqual(event["previous"], panel.sign_cursor("010203", "single"))


class ObjectLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_boundaries(self):
        for code, maximum in [(0, 1), (1, 4), (2, 8), (3, 8), (4, 8), (132, 8)]:
            with session(model(code), slot(15, maximum)) as wire:
                page = await server.get_inventory("object", start=maximum, limit=8)
                self.assertIsNone(page["next_start"])
                self.assertEqual(page["last_allowed"], maximum)
                self.assertEqual(wire.await_count, 2)
            with session(model(code), slot(15, maximum)):
                self.assertEqual((await server.get_device("object", maximum))["number"], maximum)
        for code in (0, 1, 255):
            with session(model(code)) as wire, self.assertRaises(ValueError):
                await server.get_inventory("object", numbers=[5])
            wire.assert_awaited_once_with(0x7E, 14)
            with session(model(code)) as wire, self.assertRaises(ValueError):
                await server.get_device("object", 5)
            wire.assert_awaited_once_with(0x7E, 14)

    async def test_reject_impossible_parent_before_followup(self):
        wrong = slot(16, 1, suffix=b"\x02")
        with session(model(0), wrong), self.assertRaisesRegex(ValueError, "assignment"):
            await server.get_device("partition", 1, details=True)
        with session(model(0), wrong), self.assertRaisesRegex(ValueError, "assignment"):
            await server.get_inventory("partition", limit=1, details=True)
        with session(model(0), slot(18, 1, suffix=b"\x02" + bytes(4))), self.assertRaisesRegex(ValueError, "assignment"):
            await server.get_partition_settings(1)
        with session(model(0), slot(5, 1, suffix=b"\x01"), wrong) as wire, self.assertRaisesRegex(ValueError, "assignment"):
            await server.get_zone_map([1], include_names=True)
        self.assertEqual(wire.await_count, 3)
