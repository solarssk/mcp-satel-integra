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
