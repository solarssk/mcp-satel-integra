"""Synthetic fixtures only. No live panel, site labels or network access."""

import unittest
from typing import get_args
from unittest.mock import AsyncMock

import catalog
import meanings
import panel
import server
from test_contract import mock_query


def record(code, restore=False, source=3, extension=0, minutes=765, flags=0x39):
    header = (4 if restore else 0) | (code >> 8)
    return bytes([flags, 0x41, 0x50 | (minutes >> 8), minutes & 255,
                  header, code & 255, source, extension, 1, 2, 3, 255, 255, 255])


class CatalogueTests(unittest.TestCase):
    def test_description_types(self):
        for bit, name in enumerate((
            "partition", "zone_or_expander_or_keypad", "user", "expander", "lcd_keypad",
            "output_or_expander", "timer", "card_reader", "telephone", "ram_error_number",
            "data_bus", "callback", "telephone_relay", "tcp_ip_pair", "abax_io", "monitoring",
        )):
            with self.subTest(bit=bit):
                meta = meanings.description_meta(401, False, 2, 1 << bit)
                self.assertEqual(meta["short_fields"], [name])
                self.assertIs(meta["catalog_match"], True)
                self.assertEqual(meta["long_label"], catalog.CONTEXTS[2])
        mismatch = meanings.description_meta(401, False, 0, 0)
        self.assertIs(mismatch["catalog_match"], False)
        self.assertEqual(mismatch["short_fields"], [])

    def test_domain_boundaries(self):
        self.assertEqual(set(get_args(server.Domain)), set(meanings.FUNCTIONS) | {"event"})
        self.assertEqual(set(get_args(server.Kind)), set(panel.DEVICES))
        self.assertEqual(set(catalog.MODELS), set(panel.LIMITS))
        self.assertEqual(set(catalog.LANGUAGES), set(range(31)) | {255})
        self.assertEqual(set(catalog.ZONES), set(range(98)))
        self.assertEqual(set(catalog.OUTPUTS), set(range(124)))
        self.assertEqual(set(catalog.EXPANDERS), set(range(1, 29)))
        self.assertEqual(set(catalog.KEYPADS), {*range(1, 7), 8, 10, 12, 14, 15, 16})
        self.assertEqual(set(catalog.GROUPS), set(panel.MAPS))
        for domain, mapping in meanings.FUNCTIONS.items():
            for code, label in mapping.items():
                self.assertTrue(label.strip())
                self.assertEqual(server.explain_code(domain, code)["label"], label)
        for domain, code in (("zone", 98), ("output", 124), ("keypad", 7), ("model", 255)):
            self.assertIsNone(server.explain_code(domain, code)["label"])
        for domain, code, flag in (("event", -1, None), ("event", 1024, True),
                                   ("zone", 0, False), ("output", 256, None)):
            with self.assertRaises(ValueError):
                server.explain_code(domain, code, flag)

    def test_catalogue_and_wire_agree_for_every_variant(self):
        self.assertEqual(len(catalog.EVENTS), 383)
        self.assertEqual(len({code for code, _ in catalog.EVENTS}), 258)
        self.assertEqual({kind for kind, _ in catalog.EVENTS.values()}, set(catalog.CONTEXTS))
        for (code, flag), (kind, label) in catalog.EVENTS.items():
            with self.subTest(code=code, flag=flag):
                raw = record(code, flag)
                result = panel.decode_event(raw, raw[-3:], explain=True)
                item = result["meaning"]
                self.assertTrue(label.strip())
                self.assertEqual(item["label"], label)
                self.assertEqual(item["context_code"], kind)
                self.assertEqual(item["context"], catalog.CONTEXTS[kind])
                self.assertEqual(item["restore"], flag)

    def test_result_acknowledgement_is_not_success(self):
        self.assertIn("do przetworzenia", server.explain_code("result", 255)["label"])
        self.assertIn("poprawnie", server.explain_code("result", 0)["label"])
        self.assertEqual(len(catalog.RESULTS), 28)
        self.assertIsNone(server.explain_code("result", 0x90)["label"])

    def test_restore_changes_meaning_by_code(self):
        for code, first, second in (
            (401, "Użytkownik wyłączył czuwanie", "Użytkownik włączył czuwanie"),
            (625, "Ustawianie zegara centrali", "Awaria zegara centrali"),
            (301, "Awaria zasilania sieciowego AC", "Przywrócono zasilanie sieciowe AC"),
            (78, "Odłączono kabel sieciowy", "Przywrócono połączenie kablowe"),
            (405, None, "Użytkownik odroczył włączenie czuwania"),
        ):
            variants = server.explain_code("event", code)["variants"]
            self.assertEqual([v["label"] for v in variants], [first, second])
            self.assertEqual(server.explain_code("event", code, True)["variants"], variants[1:])
        self.assertEqual(server.explain_code("event", 604, True)["variants"][0]["context_code"], 5)
        self.assertEqual(server.explain_code("event", 604, False)["variants"][0]["context_code"], 2)

    def test_source_disambiguation(self):
        for number, role in ((0, None), (1, "Użytkownik"), (240, "Użytkownik"),
                             (241, "Administrator"), (248, "Administrator"),
                             (252, "Timer"), (255, "Serwis")):
            self.assertEqual(meanings.source(2, number, 0)["role"], role)
        self.assertEqual(meanings.source(1, 129, 0)["address"], 0)
        self.assertEqual(meanings.source(12, 192, 0)["address"], 63)
        self.assertEqual(meanings.source(4, 193, 0)["device_id"], 193)
        self.assertIsNone(meanings.source(13, 193, 0))
        self.assertIsNone(meanings.source(1, 211, 0))
        self.assertEqual(meanings.source(1, 128, 0)["number"], 128)
        self.assertEqual(meanings.source(12, 128, 1)["number_if_256_plus"], 256)
        self.assertIsNone(meanings.source(1, 128, 2)["number"])
        self.assertEqual(meanings.source(11, 2, 0)["bus"], "DT2")
        self.assertEqual(meanings.source(11, 130, 0)["address"], 1)
        self.assertEqual(meanings.source(15, 4, 0)["number"], 4)
        for kind in (30, 31, 32, None):
            self.assertIsNone(meanings.source(kind, 10, 0))


class ReportTests(unittest.IsolatedAsyncioTestCase):
    async def test_device_extensions(self):
        for kind, number, variant, function, extra, expected in (
            ("zone", 7, 5, 0, b"\x20", {"partition": 32}),
            ("partition", 32, 16, 1, b"\x08", {"object": 8}),
            ("output", 17, 17, 24, b"\x01\x05", {"duration_seconds": 26.1}),
            ("expander", 129, 3, 5, b"", {}),
            ("keypad", 193, 3, 5, b"", {}),
        ):
            key = bytes([variant, number])
            data = key + bytes([function]) + b"Fixture".ljust(16) + extra
            replies = [b"\x03" + bytes(13), data] if kind == "partition" else [data]
            with mock_query(AsyncMock(side_effect=replies)) as query:
                item = await server.get_device(kind, number, details=bool(extra), explain=True)
                query.assert_awaited_with(0xEE, len(data), key)
                self.assertEqual(query.await_count, len(replies))
                self.assertEqual(item["name"], "Fixture")
                self.assertEqual(item["function"], function)
                for field, value in expected.items():
                    self.assertEqual(item[field], value)
                self.assertEqual(item["meaning"]["function"], meanings.FUNCTIONS[kind][function])
        self.assertEqual(server.explain_code("expander", 5)["label"], "CA-64 OPS")
        self.assertEqual(server.explain_code("keypad", 5)["label"], "ETHM-1")
        self.assertIn("wejścia", server.explain_code("zone", 0)["label"])
        self.assertIn("nieużywane", server.explain_code("output", 0)["label"])
        self.assertIn("Plus 1.25", server.explain_code("output", 123)["label"])

    async def test_reject_out_of_range_devices_and_bad_responses(self):
        with mock_query(AsyncMock()) as query:
            for kind, number, detail in (("keypad", 192, False), ("keypad", 211, False),
                                         ("expander", 128, False), ("expander", 193, False),
                                         ("timer", 1, True), ("object", 1, True)):
                with self.assertRaises(ValueError):
                    await server.get_device(kind, number, details=detail)
            query.assert_not_awaited()
        for kind, variant, invalid in (("zone", 5, 33), ("partition", 16, 0)):
            data = bytes([variant, 1]) + bytes(17) + bytes([invalid])
            replies = [b"\x03" + bytes(13), data] if kind == "partition" else [data]
            with mock_query(AsyncMock(side_effect=replies)), self.assertRaisesRegex(ValueError, "assignment"):
                await server.get_device(kind, 1, details=True)
        with mock_query(AsyncMock(return_value=bytes([1, 1]) + bytes(18))):
            with self.assertRaisesRegex(ValueError, "Wrong device"):
                await server.get_device("zone", 1, details=True)

    async def test_upper_bank_keeps_capability_checks(self):
        answers = [bytes([72]) + bytes(13), bytes(11) + b"\x01", bytes([5, 0]) + bytes(17) + b"\x02"]
        with mock_query(AsyncMock(side_effect=answers)) as query:
            item = await server.get_device("zone", 256, details=True, explain=True)
            self.assertEqual(item["partition"], 2)
            query.assert_awaited_with(0xEE, 20, b"\x05\x00")
            self.assertEqual(query.await_count, 3)

    async def test_inventory_and_status(self):
        with mock_query(AsyncMock(return_value=bytes(13) + b"\xff")):
            report = await server.panel_info(explain=True)
            self.assertEqual(report["meaning"]["model"], "INTEGRA 24")
            self.assertEqual(report["meaning"]["language_version"], "PL")
        with mock_query(AsyncMock(return_value=bytes([99]) + bytes(11) + bytes([45, 0]))):
            report = await server.panel_info(explain=True)
            self.assertIsNone(report["meaning"]["model"])
            self.assertIsNone(report["meaning"]["language_version"])
        for group, (_, width) in panel.MAPS.items():
            with mock_query(AsyncMock(return_value=b"\x05" + bytes(width - 1))) as query:
                result = await server.get_status(group, explain=True)
                self.assertEqual(result["active"], [1, 3])
                self.assertEqual(result["meaning"]["count"], 2)
                self.assertTrue(result["meaning"]["label"])
                query.assert_awaited_once()
        data = bytes.fromhex("20320229123456 00 20")
        with mock_query(AsyncMock(return_value=data)):
            result = await server.get_system_status(explain=True)
            self.assertFalse(result["troubles"])
            self.assertTrue(result["troubles_memory"])
            self.assertEqual(result["meaning"]["troubles"], "Brak sygnalizacji awarii")
            self.assertIn("włączona", result["meaning"]["troubles_memory"])
        with mock_query(AsyncMock(return_value=data[:7] + b"\xc0\x10")):
            result = await server.get_system_status(explain=True)
            self.assertIn("sygnalizuje", result["meaning"]["troubles"])
            self.assertIn("wyłączona", result["meaning"]["troubles_memory"])

    async def test_event_local_and_optional_text_are_independent(self):
        with mock_query(AsyncMock(return_value=record(401, True))) as query:
            result = await server.get_event(explain=True)
            query.assert_awaited_once_with(0x8C, 14, b"\xff\xff\xff")
            self.assertNotIn("description", result)
            item = result["meaning"]
            self.assertEqual(item["time"], "12:45")
            self.assertEqual(item["station_1"], "Wysłano")
            self.assertEqual(item["station_2"], "Nie wysłano")
            self.assertEqual(item["source"]["number"], 3)
        with mock_query(AsyncMock(side_effect=[record(301), TimeoutError()])):
            result = await server.get_event(describe=True, explain=True)
            self.assertIsNone(result["description"])
            self.assertIsNone(result["description_meta"])
            self.assertIn("zasilania", result["meaning"]["label"])
            self.assertEqual(result["previous"], panel.sign_cursor("010203", "single"))
        with mock_query(AsyncMock(return_value=record(0, minutes=1440))):
            result = await server.get_event(explain=True)
            self.assertIsNone(result["meaning"]["label"])
            self.assertIsNone(result["meaning"]["time"])
        with mock_query(AsyncMock(return_value=record(301, flags=32))):
            with self.assertRaisesRegex(ValueError, "no event"):
                await server.get_event(explain=True)
        with mock_query(AsyncMock(return_value=record(0, flags=0))):
            self.assertEqual(await server.get_event(explain=True), {"end": True})

    async def test_fault_layouts(self):
        for memory, sizes in ((False, panel.TROUBLE_SIZES), (True, panel.TROUBLE_MEMORY_SIZES)):
            for part, size in enumerate(sizes, 1):
                with mock_query(AsyncMock(return_value=b"\xff" * size)):
                    data = await server.get_troubles(part, memory, explain=True)
                    items = data["meaning"]["items"]
                    missing = [item["bit"] for item in items if item["label"] is None]
                    reserved = [15, 16, *range(31, 121)] if part == 3 and memory else []
                    self.assertEqual(missing, reserved)
                    self.assertEqual(len(items), len(data["set_bits"]) - (120 if part == 3 and not memory else 0))
        with mock_query(AsyncMock(return_value=b"\x07" + bytes(14) + b"\x01" + bytes(44))):
            data = await server.get_troubles(3, explain=True)
            self.assertEqual(data["meaning"]["jam_levels"][0], 7)
            self.assertEqual([item["bit"] for item in data["meaning"]["items"]], [121])
        self.assertIn("pilota", meanings.fault(5, False, 1)["label"])
        self.assertIn("naruszenie", meanings.fault(5, True, 1)["label"])
        self.assertEqual(meanings.fault(5, True, 384)["index"], 128)
        self.assertIn("AC", meanings.fault(1, False, 328)["label"])
