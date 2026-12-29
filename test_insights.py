"""Cross-report joins with synthetic resources and changing status only."""

import unittest
from unittest.mock import call

import catalog
import insights
import panel
import server
from test_reports import model, module, session, slot


def mask(*ids, size=16):
    return sum(1 << (i - 1) for i in ids).to_bytes(size, "little")


def groups_for(kind, active):
    data = []
    for group, (_, width) in panel.MAPS.items():
        if catalog.GROUPS[group][0] == kind:
            data.append(mask(*active.get(group, []), size=width))
    return data


class DeviceReportTests(unittest.IsolatedAsyncioTestCase):
    async def test_current_history_and_functions(self):
        state = {"violations": [4], "tamper_memory": [7], "alarm_memory": [4],
                 "masked_zones_memory": [7]}
        masks = groups_for("zone", state)
        with session(model(), *masks, slot(5, 7, 9, b"\x03"), slot(5, 4, 6, b"\x02")) as wire:
            data = await server.get_resource_report("zone", [7, 4], details=True)
            self.assertEqual(len(data["groups_read"]), len(masks))
            self.assertEqual(wire.await_count, len(masks) + 3)
            row, second = data["items"]
            self.assertEqual(row["number"], 7)
            self.assertEqual(row["partition"], 3)
            self.assertEqual(row["current"], [])
            self.assertNotIn("name", row)
            self.assertEqual([x["group"] for x in row["memory"]], ["tamper_memory", "masked_zones_memory"])
            self.assertEqual(second["current"][0]["group"], "violations")
            self.assertEqual(second["memory"][0]["group"], "alarm_memory")
        masks = groups_for("partition", {"partition_fire_alarm_memory": [2]})
        with session(model(), *masks, slot(0, 2)):
            row = (await server.get_resource_report("partition", [2], include_names=True))["items"][0]
            self.assertEqual(row["name"], "fixture")
            self.assertEqual(row["memory"][0]["group"], "partition_fire_alarm_memory")
        self.assertEqual(insights.HISTORY, {key for key in catalog.GROUPS if "memory" in key})

    async def test_extended_and_invalid_selections(self):
        with session(model(72), module(1), mask(256, size=32), slot(4, 0, 25)) as wire:
            row = (await server.get_resource_report("output", [256]))["items"][0]
            self.assertEqual(row["current"][0]["group"], "outputs")
            self.assertEqual(wire.await_args_list[-1], call(0xEE, 19, b"\x04\x00"))
        with session() as wire:
            for ids in ([], [0], [1, 1], list(range(1, 10)), [257]):
                with self.assertRaises(ValueError):
                    await server.get_resource_report("zone", ids)
            wire.assert_not_awaited()
        with session(model(0)) as wire, self.assertRaises(ValueError):
            await server.get_resource_report("output", [25])
        wire.assert_awaited_once()

    async def test_only_active_ids_are_read(self):
        with session(model(), mask(2, 8, 15), slot(17, 8, 25, b"\x00\x64")) as wire:
            data = await server.get_active_devices("outputs", start=3, limit=1, details=True)
            self.assertEqual(data["total_active"], 3)
            self.assertEqual(data["next_start"], 15)
            self.assertFalse(data["memory"])
            self.assertEqual(data["items"][0]["duration_seconds"], 10)
            self.assertEqual(wire.await_count, 3)
            wire.assert_awaited_with(0xEE, 21, b"\x11\x08")
        with session(model(), mask(4)):
            data = await server.get_active_devices("outputs", start=15)
            self.assertEqual(data["items"], [])
            self.assertIsNone(data["next_start"])
        with session(model(), mask(9, size=4), slot(0, 9)):
            self.assertTrue((await server.get_active_devices("partition_alarm_memory"))["memory"])
        with session(model(), mask(64, size=8)) as wire:
            data = await server.get_active_devices("doors", include_names=True)
            self.assertEqual(data["items"], [{"kind": "door", "number": 64}])
            self.assertEqual(wire.await_count, 2)
        with session(model(0), mask(25)) as wire, self.assertRaises(ValueError):
            await server.get_active_devices("outputs")
        self.assertEqual(wire.await_count, 2)


class DeltaAndMeasurementTests(unittest.IsolatedAsyncioTestCase):
    async def test_baseline_round_trip(self):
        with session(model(), mask(1, 4), mask(6), model(), mask(4, 7), mask(6),
                     model(), mask(4, 7), mask(6)) as wire:
            first = await server.get_status_report(["alarm_memory", "outputs"])
            second = await server.get_status_delta(first["baseline"])
            self.assertTrue(second["changed"])
            self.assertEqual(set(second["differences"]), {"alarm_memory"})
            diff = second["differences"]["alarm_memory"]
            self.assertTrue(diff["memory"])
            self.assertEqual(diff["added"], [7])
            self.assertEqual(diff["removed"], [1])
            second["baseline"]["alarm_memory"].reverse()
            third = await server.get_status_delta(second["baseline"])
            self.assertEqual(third, {"changed": False, "differences": {},
                                     "baseline": {"outputs": [6], "alarm_memory": [4, 7]}})
            self.assertEqual(wire.await_count, 9)

    async def test_invalid_baselines(self):
        with session() as wire:
            for previous in [{}, {"bogus": [1]}, {"outputs": [1, 1]}, {"outputs": [0]},
                             {"outputs": list(range(257))}]:
                with self.assertRaises(ValueError):
                    await server.get_status_delta(previous)
            wire.assert_not_awaited()
        with session(model()) as wire, self.assertRaises(ValueError):
            await server.get_status_delta({"doors": [65]})
        wire.assert_awaited_once()

    async def test_telemetry_null_zero_and_failures(self):
        with session(model(), b"\x01\x00\x00", b"\x02\xff\xff", b"\x01\x00\x00") as wire:
            result = await server.get_measurements(zones=[1, 2], outputs=[1])
            self.assertEqual(result["temperatures"], [{"zone": 1, "celsius": -55},
                                                      {"zone": 2, "celsius": None}])
            self.assertEqual(result["output_powers"], [{"output": 1, "watts": 0}])
            self.assertEqual(result["undetermined"], 1)
            self.assertEqual(wire.await_count, 4)
        with session(model(72), module(1), b"\x00\xff\xff") as wire:
            data = await server.get_measurements(outputs=[256])
            self.assertEqual(data["undetermined"], 1)
            wire.assert_awaited_with(0x7B, 3, b"\x00")
        with session(model(), TimeoutError()) as wire, self.assertRaisesRegex(server.ToolError, "ETHM_TIMEOUT"):
            await server.get_measurements(zones=[1], outputs=[2])
        self.assertEqual(wire.await_count, 2)
        with session() as wire:
            for zones in ([], [1, 2, 3, 4, 5], [1, 1]):
                with self.assertRaises(ValueError):
                    await server.get_measurements(zones=zones)
            wire.assert_not_awaited()


class InvestigationTests(unittest.IsolatedAsyncioTestCase):
    async def test_zone_parents_read_once_and_optional_names(self):
        zones = (slot(5, 6, 9, b"\x02"), slot(5, 7, 0, b"\x02"), slot(5, 8, 3, b"\x01"))
        parents = (slot(16, 1, 0, b"\x03"), slot(16, 2, 1, b"\x03"))
        with session(model(), *zones, *parents) as wire:
            data = await server.get_zone_map([6, 7, 8])
            self.assertEqual([x["object"] for x in data["zones"]], [3, 3, 3])
            self.assertEqual([x["partition"] for x in data["zones"]], [2, 2, 1])
            self.assertEqual(data["object_ids"], [3])
            self.assertNotIn("fixture", str(data))
            self.assertEqual(wire.await_count, 6)
        with session(model(), *zones, *parents, slot(15, 3)) as wire:
            data = await server.get_zone_map([6, 7, 8], include_names=True)
            self.assertEqual(data["object_details"][0]["name"], "fixture")
            wire.assert_awaited_with(0xEE, 19, b"\x0f\x03")
        with session(model(72), module(1), slot(5, 0, 7, b"\x02"), *parents[1:]) as wire:
            self.assertEqual((await server.get_zone_map([256]))["zones"][0]["number"], 256)
            self.assertEqual(wire.await_args_list[2], call(0xEE, 20, b"\x05\x00"))

    async def test_invalid_assignments_and_capacity_abort_the_report(self):
        with session() as wire:
            for ids in ([], [1, 1], list(range(1, 10)), [0], [257]):
                with self.assertRaises(ValueError):
                    await server.get_zone_map(ids)
            wire.assert_not_awaited()
        with session(model(0), slot(5, 10, 4, b"\x05")) as wire, self.assertRaises(ValueError):
            await server.get_zone_map([10])
        self.assertEqual(wire.await_count, 2)
        with session(model(0), mask(25)) as wire, self.assertRaises(ValueError):
            await server.get_status_report(["alarms", "bypassed"])
        self.assertEqual(wire.await_count, 2)
        with session(model(0), slot(5, 2, 7, b"\x03"), TimeoutError()) as wire:
            with self.assertRaisesRegex(server.ToolError, "ETHM_TIMEOUT"):
                await server.get_zone_map([2])
            self.assertEqual(wire.await_count, 3)

    async def test_distinct_alarm_resources_and_optional_memory(self):
        groups = insights.ALARM_GROUPS + insights.ALARM_MEMORY
        state = {"alarms": [3, 4], "tamper_alarms": [3], "partition_fire_alarms": [3],
                 "tamper_memory": [4, 6], "partition_alarm_memory": [4]}
        frames = [mask(*state.get(group, []), size=panel.MAPS[group][1]) for group in groups]
        with session(model(), *frames) as wire:
            report = await server.get_alarm_report(True)
            self.assertEqual(report["current"]["zone"]["numbers"], [3, 4])
            self.assertEqual(report["current"]["partition"]["numbers"], [3])
            self.assertEqual(report["memory"]["zone"]["numbers"], [4, 6])
            self.assertEqual(report["memory"]["partition"]["numbers"], [4])
            self.assertEqual(report["current"]["zone"]["by_group"]["tamper_alarms"]["active"], [3])
            self.assertEqual(wire.await_count, len(groups) + 1)
        with session(model(), *frames) as wire:
            self.assertIsNone((await server.get_alarm_report())["memory"])
            self.assertEqual(wire.await_count, len(insights.ALARM_GROUPS) + 1)

    async def test_grouped_faults_separate_decoding_and_reserved_bits(self):
        current = [mask(2, 4, 328, size=47), bytes(26), bytes([42] * 15) + bytes(45)]
        saved = [bytes(47), bytes(35) + b"\x00\x01\xff\xff", mask(15, 16, 121, size=60)]
        with session(*current, *saved) as wire:
            report = await server.get_fault_report([1, 2, 3], True)
            self.assertEqual(report["current"]["indicators"], 3)
            one, _, three = report["current"]["blocks"]
            self.assertEqual(one["fields"][0]["indices"], [2, 4])
            self.assertEqual(one["fields"][1]["label"], "Awaria zasilania AC centrali")
            self.assertEqual(three["jam_levels"], [42] * 15)
            self.assertEqual(three["fields"], [])
            _, two, three = report["memory"]["blocks"]
            self.assertEqual(two["codes"], {"sim_cme_error": 1, "sim_cme_error_memory": None})
            self.assertEqual(three["fields"][0], {"label": None, "bits": [15, 16], "indices": []})
            self.assertEqual(three["fields"][1]["indices"], [1])
            self.assertEqual(wire.await_count, 6)
        with session(*(bytes(n) for n in panel.TROUBLE_SIZES)) as wire:
            self.assertIsNone((await server.get_fault_report())["memory"])
            self.assertEqual(wire.await_count, 5)
        with session() as wire:
            for parts in ([], [0], [6], [1, 1], [1, 2, 3, 4, 5, 1]):
                with self.assertRaises(ValueError):
                    await server.get_fault_report(parts)
            wire.assert_not_awaited()


class PartitionPreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_status_reads(self):
        commands = [10, 42, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 37]
        replies = [mask(1, 2, size=4), mask(1, size=4)] + [bytes(4)] * 10 + [mask(32, size=4)]
        for action in ("arm_mode_0", "arm_mode_1", "arm_mode_2", "arm_mode_3", "disarm"):
            with self.subTest(action=action), session(model(), *replies) as wire:
                preview = await server.preview_partition_control(action, [32, 1])
                self.assertEqual(wire.await_args_list, [call(126, 14)] +
                                 [call(cmd, 4, b"") for cmd in commands])
                self.assertTrue(preview["preview_only"])
                self.assertFalse(preview["executed"])
                self.assertEqual(preview["items"], [
                    {"partition": 32, "armed": False, "armed_bit_differs": action != "disarm",
                     "indicators": ["partitions_with_violated_zones"]},
                    {"partition": 1, "armed": True, "armed_bit_differs": action == "disarm",
                     "indicators": ["armed_partitions", "partitions_armed_mode_1"]},
                ])

    async def test_reject_invalid_targets(self):
        with session() as wire:
            for ids in ([], [0], [33], [True], [1, 1], list(range(1, 34))):
                with self.assertRaises(ValueError):
                    await server.preview_partition_control("disarm", ids)
            with self.assertRaises(ValueError):
                await server.preview_partition_control("force_arm", [1])
            wire.assert_not_awaited()
        with session(model(0)) as wire, self.assertRaises(ValueError):
            await server.preview_partition_control("arm_mode_0", [5])
        wire.assert_awaited_once_with(126, 14)
        with session(model(), TimeoutError()), self.assertRaises(server.ToolError):
            await server.preview_partition_control("disarm", [1])
