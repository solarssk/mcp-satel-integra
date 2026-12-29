"""Operator control tests with a loopback-only panel and synthetic codes."""

import asyncio
import os
import runpy
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch, AsyncMock, call

import catalog
import control
import panel
from test_meanings import record
from test_reports import model, module, session, slot

ENV = dict(SATEL_MODE="isolated-plaintext", SATEL_HOST="127.0.0.1", SATEL_PORT="7094", SATEL_KEY_FILE="")
CODE = bytes.fromhex("1234ffffffffffff")


def snapshot(active=(), flags=0, service=False, trouble=False):
    return (model(), slot(19, 1, suffix=bytes([1, flags]) + bytes(7)), service, trouble, set(active))


@patch.dict(os.environ, ENV)
class LocalTests(unittest.TestCase):
    def test_operator(self):
        with self.assertRaises(ValueError):
            control.endpoint(False)
        with patch.dict(os.environ, SATEL_MODE="encrypted"):
            self.assertIn("encrypted", control.endpoint(False))
        with patch.object(sys.stdin, "isatty", return_value=False), self.assertRaises(ValueError):
            control.authorize("test")
        with patch.object(sys.stdin, "isatty", return_value=True), patch.object(sys.stdout, "isatty", return_value=True):
            with patch("builtins.input", return_value="no"), self.assertRaises(ValueError):
                control.authorize("test")
            with patch("builtins.input", return_value="test"), patch("getpass.getpass", side_effect=["x", "1234"]):
                with self.assertRaises(ValueError):
                    control.authorize("test")
                self.assertEqual(control.authorize("test"), CODE)

    def test_entry(self):
        with patch.object(sys, "argv", ["control.py", "disarm", "1"]), self.assertRaises(SystemExit) as exc:
            runpy.run_module("control", run_name="__main__")
        self.assertEqual(exc.exception.code, 2)
        with patch.object(sys, "argv", ["control.py", "disarm", "1"]), patch.object(
                control, "execute", AsyncMock(side_effect=[{"result": "confirmed"}, {"result": "unknown"}])):
            self.assertEqual(control.main(), 0)
            self.assertEqual(control.main(), 1)

    def test_check_cli(self):
        with patch.object(sys, "argv", ["control.py", "check", "1"]), patch.object(
                control, "check_partition", return_value={"result": "checked"}) as check, patch.object(
                control, "execute") as execute:
            self.assertEqual(control.main(), 0)
            check.assert_awaited_once_with(1, False)
            execute.assert_not_called()

    def test_output_check_cli(self):
        with patch.object(sys, "argv", ["control.py", "check_output", "2"]), patch.object(
                control, "check_resource", return_value={"result": "checked"}) as check:
            self.assertEqual(control.main(), 0)
            check.assert_awaited_once_with("output", 2, False)

    def test_event_cli(self):
        with patch.object(sys, "argv", ["control.py", "events", "8", "--accept-cleartext"]), patch.object(
                control, "recent_events", return_value={"result": "checked"}) as events, patch.object(
                control, "execute") as execute:
            self.assertEqual(control.main(), 0)
            events.assert_awaited_once_with(8, True, codes=[], restore=None, diagnostics=False)
            execute.assert_not_called()

    def test_event_options(self):
        flags = ["--event-code", "0", "--event-code", "421", "--restore", "0", "--diagnostics-only"]
        with patch.object(sys, "argv", ["control.py", "events", "32", *flags]), patch.object(
                control, "recent_events", return_value={}) as events:
            self.assertEqual(control.main(), 0)
            events.assert_awaited_once_with(32, False, codes=[0, 421], restore=0, diagnostics=True)
        for option in (flags[:2], flags[4:6], flags[-1:]):
            with patch.object(sys, "argv", ["control.py", "disarm", "1", *option]), patch.object(
                    control, "execute") as execute, patch("sys.stderr"), self.assertRaises(SystemExit):
                control.main()
            execute.assert_not_called()

    def test_event_failure_output(self):
        for error, reason in (
            (control.EventReadFailure(2, "timeout", [{"page": 1, "reason": "busy"}]), "timeout"),
            (ValueError("private content"), "invalid_input_response_or_interruption"),
        ):
            with patch.object(sys, "argv", ["control.py", "events", "32"]), patch.object(
                    control, "recent_events", side_effect=error), patch("builtins.print") as output:
                self.assertEqual(control.main(), 2)
                result = output.call_args.args[0]
                self.assertEqual(result["reason"], reason)
                self.assertNotIn("private", str(result))
                self.assertNotIn("items", result)

    def test_read_refusal(self):
        with patch.object(sys, "argv", ["control.py", "events", "4"]), patch.object(
                control, "recent_events", side_effect=panel.PanelResultError(2)), patch("builtins.print") as output:
            self.assertEqual(control.main(), 2)
            output.assert_called_once_with({"result": "read_failed", "ef": "02", "reason": "Brak uprawnień"})

    def test_diagnosis(self):
        for ef in ("01", "02", "11", "12"):
            result = {"result": "refused", "ef": ef, "sent": True}
            detail = control.diagnose("arm_mode_1", result)["diagnosis"]
            self.assertEqual(detail["stage"], "panel")
            self.assertNotIn("right_to_check", detail)
            self.assertTrue(detail["reason"])
        for action, right in (("zone_bypass", "bypass_zones"), ("output_off", "control_outputs")):
            detail = control.diagnose(action, {"result": "refused", "ef": "02"})["diagnosis"]
            self.assertEqual(detail["right_to_check"], right)
        local = control.diagnose("disarm", {"result": "active_indicators", "sent": False})
        self.assertEqual(local["diagnosis"]["stage"], "local")
        unknown = control.diagnose("disarm", {"result": "unknown", "ef": "FF", "observation": "unconfirmed"})
        self.assertEqual(unknown["diagnosis"]["stage"], "verification")
        self.assertIn("Receipt only", unknown["diagnosis"]["hint"])
        self.assertEqual(unknown["result"], "unknown")

    def test_guards(self):
        for state, action, reason in (
            (snapshot(service=True), "disarm", "service_or_trouble"),
            (snapshot(trouble=True), "arm_mode_1", "service_or_trouble"),
            (snapshot(flags=1), "arm_mode_0", "two_codes_required"),
            (snapshot(flags=2), "disarm", "two_codes_required"),
            (snapshot(), "disarm", "already_disarmed"),
            (snapshot([control.ARMED]), "arm_mode_0", "already_armed"),
            (snapshot(["partition_fire_alarms"]), "arm_mode_2", "active_indicators"),
        ):
            self.assertEqual(control.refusal(state, action), reason)
        self.assertEqual(control.observed({"partition_exit_time_short"}, "arm_mode_1"), "exit_delay")
        self.assertEqual(control.observed({control.ARMED}, "arm_mode_2"), "unconfirmed")


@patch.dict(os.environ, ENV)
class ExchangeTests(unittest.IsolatedAsyncioTestCase):
    async def test_check_only(self):
        for state in (snapshot(), snapshot([control.ARMED]), snapshot(["partition_alarms"], flags=1)):
            with session() as wire, patch.object(control, "observe", return_value=state) as observe:
                result = await control.check_partition(1, True)
                observe.assert_awaited_once_with(wire, 1)
                wire.assert_not_awaited()
                self.assertFalse(result["sent"])
                self.assertEqual(result["indicators"], sorted(state[-1]))
                self.assertEqual(result["actions"], {
                    name: control.refusal(state, name) or "no_local_blocker" for name in control.COMMANDS})
        self.approve.assert_not_called()

    def setUp(self):
        self.approve = self.enterContext(patch.object(control, "authorize", return_value=CODE))
        self.enterContext(patch("asyncio.sleep", AsyncMock()))

    async def test_control_timeline(self):
        self.assertLessEqual(control.CONTROL_EVENTS.keys(), catalog.EVENTS.keys())
        variants = [(570, True), (570, False), (570, False), (441, False), (401, False),
                    (441, True), (1008, False), (401, False), (401, True), (421, True)]
        frames = []
        cursor = bytes.fromhex("ffffff")
        for index, (code, restore) in enumerate(variants, 1):
            prior = index.to_bytes(3, "big")
            frames.append(record(code, restore, source=77)[:8] + prior + cursor)
            cursor = prior
        with session(*frames) as wire:
            page = await control.recent_events(len(frames), True)
            self.assertEqual(wire.await_count, len(frames))
        expected = ["access_denied", "armed", "disarmed", "exit_delay_started",
                    "armed_without_interior", "disarmed", "zone_bypassed", "zone_bypassed", "zone_unbypassed"]
        self.assertEqual(page["control_timeline"], [
            {"item_index": i, "event": kind, "time": "12:45"}
            for i, kind in zip([9, 8, 7, 6, 5, 4, 2, 1, 0], expected, strict=True)])
        self.assertEqual(page["control_counts"]["zone_bypassed"], 2)
        self.assertEqual(sum(page["control_counts"].values()), len(expected))
        self.assertEqual([(r["code"], r["restore"]) for r in page["items"]], variants)
        self.approve.assert_not_called()

    async def test_two_page_events(self):
        frames = []
        cursor = bytes.fromhex("ffffff")
        for index in range(1, 33):
            prior = index.to_bytes(3, "big")
            frames.append(record(570, index <= 16)[:8] + prior + cursor)
            cursor = prior
        for limit in (16, 17, 32):
            with self.subTest(limit=limit), session(*frames) as wire:
                page = await control.recent_events(limit, True)
                self.assertEqual(wire.await_count, limit)
                self.assertEqual(page["scanned"], limit)
                self.assertFalse(page["end"])
                self.assertNotIn("next_cursor", page)
                self.assertEqual(page["control_counts"]["zone_unbypassed"], 16)
                self.assertEqual(page["control_counts"].get("zone_bypassed", 0), limit - 16)
                self.assertEqual([x["item_index"] for x in page["control_timeline"]], list(reversed(range(limit))))
                for index, request in enumerate(wire.await_args_list):
                    key = index.to_bytes(3, "big") if index else bytes.fromhex("ffffff")
                    self.assertEqual(request, call(0x8C, 14, key))

        for count in (0, 16, 19):
            key = count.to_bytes(3, "big") if count else bytes.fromhex("ffffff")
            with session(*frames[:count], bytes(11) + key) as wire:
                page = await control.recent_events(32, True)
                self.assertTrue(page["end"])
                self.assertEqual(page["scanned"], count)
                self.assertEqual(wire.await_count, count + 1)

        cycle = frames[16][:8] + frames[1][11:] + frames[16][11:]
        with session(*frames[:16], cycle) as wire, self.assertRaisesRegex(ValueError, "did not advance"):
            await control.recent_events(32, True)
        self.assertEqual(wire.await_count, 17)
        with patch.object(control.reports, "history", return_value={"items": [], "end": False, "next_cursor": None}):
            with self.assertRaisesRegex(ValueError, "Missing history"):
                await control.recent_events(17, True)
        self.approve.assert_not_called()

    async def test_event_recovery(self):
        for error, reason in (
            (panel.BusyError(), "busy"), (panel.SilentReplyTimeout(), "no_reply"),
            (TimeoutError(), "timeout"), (ConnectionError("private"), "connection_interrupted"),
        ):
            with session(error, record(421)) as wire:
                page = await control.recent_events(1, True)
                self.assertEqual(page["retries"], [{"page": 1, "reason": reason}])
                self.assertEqual(page["matched"], 1)
                self.assertEqual(wire.await_count, 2)
        for error in (panel.PanelResultError(2), ValueError("invalid")):
            with session(error) as wire, self.assertRaises(type(error)):
                await control.recent_events(1, True)
            wire.assert_awaited_once()
        self.approve.assert_not_called()

    async def test_event_peer_disconnect(self):
        requests = []

        async def peer(reader, writer):
            try:
                requests.append(await reader.readuntil(b"\xfe\x0d"))
                if len(requests) == 2:
                    writer.write(panel.frame(b"\x8c" + record(570)))
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        async with await asyncio.start_server(peer, "127.0.0.1", 0) as listener:
            port = listener.sockets[0].getsockname()[1]
            with patch.dict(os.environ, SATEL_PORT=str(port)):
                page = await asyncio.wait_for(control.recent_events(1, True), 4)
        self.assertEqual(requests, [panel.frame(bytes.fromhex("8cffffff"))] * 2)
        self.assertEqual(page["retries"], [{"page": 1, "reason": "connection_interrupted"}])
        self.assertEqual(page["control_counts"], {"zone_bypassed": 1})
        self.approve.assert_not_called()

    async def test_event_page_budget(self):
        cursor = bytes.fromhex("ffffff")
        frames = []
        for i in range(1, 19):
            previous = i.to_bytes(3, "big")
            frames.append(record(570, True)[:8] + previous + cursor)
            cursor = previous
        with session(*frames[:17], TimeoutError(), *frames[16:]) as wire:
            page = await control.recent_events(18, True)
            self.assertEqual(page["retries"], [{"page": 2, "reason": "timeout"}])
            self.assertEqual(wire.await_args_list[16], wire.await_args_list[18])
            self.assertEqual(page["scanned"], 18)
            self.assertEqual(page["control_counts"], {"zone_unbypassed": 18})
        with session(panel.BusyError(), *frames[:16], ConnectionError("private")) as wire, self.assertRaises(
                control.EventReadFailure) as failure:
            await control.recent_events(18, True)
        self.assertEqual(wire.await_count, 18)
        self.assertEqual(failure.exception.detail, {
            "result": "read_failed", "reason": "connection_interrupted",
            "page": 2, "retries": [{"page": 1, "reason": "busy"}]})

    async def test_event_filters(self):
        frames = []
        cursor = bytes.fromhex("ffffff")
        for index, variant in enumerate([(570, False), (421, True)] * 8 + [(421, False)], 1):
            prior = index.to_bytes(3, "big")
            frames.append(record(*variant)[:8] + prior + cursor)
            cursor = prior
        for codes, restore, diagnostics, count in (
            ([421, 570], 0, True, 1), ([421], 1, False, 8), ([421, 570], 0, False, 9),
            ([0], None, False, 0), ([], None, True, 9),
        ):
            with self.subTest(codes=codes, restore=restore, diagnostics=diagnostics), session(*frames) as wire:
                page = await control.recent_events(17, True, codes=codes, restore=restore, diagnostics=diagnostics)
                self.assertEqual((page["scanned"], page["matched"], len(page["items"])), (17, count, count))
                self.assertEqual(wire.await_count, 17)
                self.assertFalse(page["end"])
                self.assertEqual(sum(page["control_counts"].values()), count)
                self.assertEqual([x["item_index"] for x in page["control_timeline"]], list(reversed(range(count))))
                if count == 1:
                    self.assertEqual(page["items"][0]["code"], 421)
                    self.assertFalse(page["items"][0]["restore"])
        for code in (-1, 1024):
            with session() as wire, self.assertRaises(ValueError):
                await control.recent_events(8, True, codes=[code])
            wire.assert_not_awaited()

    async def test_recent_events(self):
        a = record(421, True, source=87)
        b = record(454, False)[:8] + bytes.fromhex("020304010203")
        end = bytes(11) + bytes.fromhex("020304")
        with session(a, b, end) as wire:
            page = await control.recent_events(3, True)
            self.assertEqual([row["hint"] for row in page["items"]], ["access_denied", "arming_failed"])
            self.assertEqual(page["scanned"], 2)
            self.assertTrue(page["end"])
            self.assertEqual(set(page["items"][0]), {
                "code", "restore", "label", "hint", "year_mod_4", "month", "day", "time"})
            self.assertEqual(wire.await_args_list, [
                call(0x8C, 14, bytes.fromhex(k)) for k in ("ffffff", "010203", "020304")])
        with session(record(454, True)) as wire:
            page = await control.recent_events(1, True)
            self.assertFalse(page["end"])
            self.assertEqual(page["control_timeline"], [])
            self.assertEqual(page["control_counts"], {})
            self.assertIsNone(page["items"][0]["hint"])
            self.assertIsNone(page["items"][0]["label"])
            wire.assert_awaited_once()
        for limit, allowed in ((0, True), (33, True), (1, False)):
            with session() as wire, self.assertRaises(ValueError):
                await control.recent_events(limit, allowed)
            wire.assert_not_awaited()
        self.approve.assert_not_called()

    async def test_resource_check(self):
        for kind, function, expected in (
            ("output", 1, {"output_on": "unsupported_function", "output_off": "unsupported_function"}),
            ("zone", 5, {"zone_bypass": "no_local_blocker", "zone_unbypass": "already_target"}),
        ):
            state = (panel.decode_inventory(model()), {"function": function}, False, False, set())
            with session() as wire, patch.object(control, "inspect_target", return_value=state):
                result = await control.check_resource(kind, 1, True)
                self.assertEqual(result["actions"], expected)
                self.assertFalse(result["rights_checked"])
                self.assertEqual(result["right_to_check"], "bypass_zones" if kind == "zone" else "control_outputs")
                self.assertFalse(result["sent"])
                wire.assert_not_awaited()
        self.approve.assert_not_called()

    async def test_resource_wire(self):
        for action, command, number, width, status in (
            ("zone_bypass", 0x86, 128, 16, 6), ("zone_unbypass", 0x87, 256, 32, 6),
            ("output_on", 0x88, 9, 16, 0x17), ("output_off", 0x89, 129, 32, 0x17),
        ):
            mask = (1 << (number - 1)).to_bytes(width, "little")
            writes = []
            initial = command in (0x87, 0x89)

            async def reply(cmd, size, args=b""):
                if cmd == 0x7E:
                    return model(72 if width == 32 else 3)
                if cmd == 0x7C:
                    return module(1)
                if cmd == 0xEE:
                    variant = 5 if status == 6 else 17
                    self.assertEqual(args, bytes([variant, number % 256]))
                    return slot(*args, 5 if status == 6 else 25, bytes([1]) if status == 6 else bytes(2))
                if cmd >= 0x80:
                    writes.append((cmd, args))
                    raise panel.PanelResultError(255)
                if cmd == status:
                    self.assertEqual(args, b"" if width == 16 else b"\0")
                    return mask if initial != (applied and bool(writes)) else bytes(size)
                return bytes(size)

            for applied in (True, False):
                with self.subTest(action=action, applied=applied), session() as wire:
                    writes.clear()
                    wire.side_effect = reply
                    result = await control.execute(action, number, True)
                    self.assertEqual(result["ef"], "FF")
                    self.assertEqual(result["result"], "confirmed" if applied else "unknown")
                    self.assertEqual(result["observation"], "target_observed" if applied else "unconfirmed")
                    self.assertEqual(writes, [(command, CODE + mask)])

    async def test_resource_guards(self):
        def state(function=5, active=(), trouble=False):
            return panel.decode_inventory(model()), {"function": function}, False, trouble, set(active)
        for before, reason in (
            (state(9), "unsupported_function"), (state(trouble=True), "service_or_trouble"),
            (state(active=["bypassed"]), "already_target"),
            *((state(active=[key]), "active_indicators") for key in (*control.ZONE_CHECKS, *control.CHECKS)),
        ):
            with session() as wire, patch.object(control, "inspect_target", return_value=before):
                self.assertEqual(await control.execute("zone_bypass", 1, True), {"sent": False, "result": reason})
                wire.assert_not_awaited()
        self.approve.assert_not_called()
        with session(model(0)) as wire, self.assertRaises(ValueError):
            await control.execute("output_on", 25, True)
        for after, observation in (
            (state(active=["isolated_zones"]), "active_indicators"),
            (state(), "unconfirmed"), (state(3), "identity_or_settings_changed"),
        ):
            with session(TimeoutError()) as wire, patch.object(
                    control, "inspect_target", side_effect=[state(), state(), after, after, after]):
                result = await control.execute("zone_bypass", 1, True)
                self.assertEqual(result["result"], "unknown")
                self.assertEqual(result["observation"], observation)
                self.assertEqual(wire.await_count, 1)

    async def test_invalid(self):
        for action, number in (("force", 1), ("disarm", True), ("disarm", 33)):
            with self.assertRaises(ValueError):
                await control.execute(action, number, True)
        with session(model(0)), self.assertRaises(ValueError):
            await control.execute("disarm", 5, True)
        self.approve.assert_not_called()

    async def test_recheck(self):
        for values in ([snapshot([control.ARMED])], [snapshot(), snapshot(service=True)]):
            with session() as wire, patch.object(control, "observe", side_effect=values):
                self.assertFalse((await control.execute("arm_mode_0", 1, True))["sent"])
                wire.assert_not_awaited()
        with session() as wire, patch.object(control, "observe", return_value=snapshot()):
            result = await control.send_once("arm_mode_0", 1, snapshot(), control.endpoint(True), True, 0, CODE)
            self.assertFalse(result["sent"])
            wire.assert_not_awaited()
        with session() as wire, patch.object(control, "observe", side_effect=[snapshot(), TimeoutError()]):
            with self.assertRaises(TimeoutError):
                await control.execute("arm_mode_0", 1, True)
            wire.assert_not_awaited()

    async def test_verified_alarm_alone_blocks_control(self):
        for action in ("arm_mode_0", "disarm"):
            async def reply(command, size, args=b"", armed=action == "disarm"):
                if command == 126:
                    return model()
                if command == 238:
                    return slot(19, 1, suffix=bytes([1]) + bytes(8))
                active = command == 0x27 or (armed and command == 10)
                return int(active).to_bytes(size, "little")

            with session() as wire:
                wire.side_effect = reply
                result = await control.execute(action, 1, True)
                self.assertEqual(result, {"sent": False, "result": "active_indicators"})
                self.assertIn(0x27, [c.args[0] for c in wire.await_args_list])
                self.approve.assert_not_called()

    async def test_verified_alarm_read_failure_stops_before_prompt(self):
        for error in (TimeoutError(), panel.PanelResultError(8)):
            async def reply(command, size, args=b"", failure=error):
                if command == 126:
                    return model()
                if command == 238:
                    return slot(19, 1, suffix=bytes([1]) + bytes(8))
                if command == 0x27:
                    raise failure
                return bytes(size)

            with session() as wire, self.assertRaises(type(error)):
                wire.side_effect = reply
                await control.execute("arm_mode_0", 1, True)
            self.approve.assert_not_called()
            self.assertEqual(wire.await_args.args[0], 0x27)

    async def test_ambiguous_reply_never_confirms(self):
        for action, code in (("arm_mode_0", 0x08), ("arm_mode_0", 0x80), ("arm_mode_0", 0x05),
                             ("arm_mode_0", 0x77), ("disarm", 0x11), ("disarm", 0x12)):
            before, after = snapshot(), snapshot([control.ARMED])
            if action == "disarm":
                before, after = after, before
            with self.subTest(action=action, code=code), session(panel.PanelResultError(code)) as wire, \
                    patch.object(control, "observe", side_effect=[before, before, after]) as observe:
                result = await control.execute(action, 1, True)
                self.assertEqual(result, {"sent": True, "ef": f"{code:02X}", "result": "unknown",
                                          "observation": "target_observed"})
                self.assertEqual(observe.await_count, 3)
                wire.assert_awaited_once()

    async def test_exit_delay_reconciliation(self):
        countdown = [snapshot(["partition_exit_time_long"])] * 4 + [snapshot(["partition_exit_time_short"])]
        armed = snapshot([control.ARMED, "partitions_armed_mode_2"])
        for ef, tail, expected, observation in (
            (0, [armed], "confirmed", "target_observed"),
            (255, [snapshot(), armed], "confirmed", "target_observed"),
            (8, [armed], "unknown", "target_observed"),
            (0, [snapshot()] * 3, "unknown", "unconfirmed"),
            (0, [snapshot([control.ARMED])] * 3, "unknown", "unconfirmed"),
            (0, [snapshot(service=True)], "unknown", "service_or_trouble"),
            (0, [snapshot(trouble=True)], "unknown", "service_or_trouble"),
            (0, [TimeoutError()], "unknown", "unavailable"),
        ):
            samples = [snapshot(), snapshot(), *countdown, *tail]
            with session(panel.PanelResultError(ef)) as wire, patch.object(
                    control, "observe", side_effect=samples) as observe:
                result = await control.execute("arm_mode_2", 1, True)
                self.assertEqual((result["result"], result["observation"]), (expected, observation))
                self.assertEqual(observe.await_count, len(samples))
                wire.assert_awaited_once_with(130, 1, CODE + bytes([1, 0, 0, 0]))

    async def test_alarm_overrides_matching_state_and_delay(self):
        for alarm in control.ALARMS:
            for action, active in (("disarm", set()), ("arm_mode_0", {control.ARMED}),
                                   ("arm_mode_2", {"partition_exit_time_short"})):
                with self.subTest(alarm=alarm, action=action):
                    self.assertEqual(control.observed(active | {alarm}, action), "alarm_active")

    async def test_deadline_cancels_stalled_readback(self):
        async def stalled(*args):
            await asyncio.Event().wait()

        with session(panel.PanelResultError(0)) as wire, patch.object(control, "observe", return_value=snapshot()), \
                patch.object(control, "sample", stalled), patch.object(control, "VERIFY_SECONDS", 0.01):
            result = await asyncio.wait_for(control.execute("arm_mode_1", 1, True), 1)
        self.assertEqual(result["observation"], "unavailable")
        self.assertEqual(result["result"], "unknown")
        wire.assert_awaited_once()

    async def test_no_retry(self):
        for answer, after, expected, observation in (
            (TimeoutError(), [snapshot([control.ARMED])], "unknown", "target_observed"),
            (ConnectionError(), [TimeoutError()], "unknown", "unavailable"),
            (panel.PanelResultError(255), [snapshot()] * 3, "unknown", "unconfirmed"),
            (panel.PanelResultError(0), [snapshot(flags=1)], "unknown", "identity_or_settings_changed"),
            (panel.PanelResultError(0), [snapshot(["partition_exit_time_long"])] * control.MAX_READS, "unknown", "exit_delay"),
            (panel.PanelResultError(255), [snapshot(), snapshot([control.ARMED])], "confirmed", "target_observed"),
        ):
            with session(answer) as wire, patch.object(control, "observe", side_effect=[snapshot()] * 2 + after):
                result = await control.execute("arm_mode_0", 1, True)
                self.assertEqual((result["result"], result["observation"]), (expected, observation))
                wire.assert_awaited_once_with(128, 1, CODE + bytes([1, 0, 0, 0]))
        for code in (1, 2, 17, 18):
            with session(panel.PanelResultError(code)) as wire, patch.object(control, "observe", return_value=snapshot()):
                result = await control.execute("arm_mode_0", 1, True)
                self.assertEqual(result["result"], "refused")
                wire.assert_awaited_once()

    async def test_encrypted_tcp(self):
        with TemporaryDirectory() as folder:
            key = Path(folder) / "key"
            key.write_text("synthetic")
            peer = Fixture(128, encrypted=True)
            async with await asyncio.start_server(peer.handle, "127.0.0.1", 0) as listener:
                os.environ.update(SATEL_MODE="encrypted", SATEL_KEY_FILE=str(key),
                                  SATEL_PORT=str(listener.sockets[0].getsockname()[1]))
                result = await control.execute("arm_mode_0", 32)
            self.assertEqual(result["result"], "confirmed")
            self.assertEqual(len(peer.writes), 1)
            self.assertTrue(peer.writes[0].startswith(panel.frame(bytes([128]) + CODE + bytes([0, 0, 0, 128]))))

    async def test_tcp(self):
        for cmd, action in enumerate(("arm_mode_0", "arm_mode_1", "arm_mode_2", "arm_mode_3", "disarm"), 128):
            with self.subTest(action=action):
                peer = Fixture(cmd)
                async with await asyncio.start_server(peer.handle, "127.0.0.1", 0) as listener:
                    os.environ["SATEL_PORT"] = str(listener.sockets[0].getsockname()[1])
                    outcome = await control.execute(action, 32, True)
                self.assertEqual(outcome, {"sent": True, "ef": "00", "result": "confirmed",
                                           "observation": "target_observed"})
                self.assertEqual(peer.writes, [panel.frame(bytes([cmd]) + CODE + bytes([0, 0, 0, 128]))])


class Fixture:
    def __init__(self, cmd, encrypted=False):
        self.encrypted = encrypted
        self.cmd = cmd
        self.writes = []

    async def handle(self, reader, writer):
        handler = None
        if self.encrypted:
            with patch.object(panel.EncryptedCommunicationHandler, "next_id_s", 0):
                handler = panel.EncryptedCommunicationHandler("synthetic")
        try:
            while True:
                if handler:
                    length = (await reader.readexactly(1))[0]
                    data = handler.extract_data_from_pdu(await reader.readexactly(length))
                else:
                    data = await reader.readexactly(2) + await reader.readuntil(panel.FRAME_END)
                cmd = data[2]
                if cmd == 126:
                    reply = bytes([126]) + model()
                elif cmd == 238:
                    reply = bytes([238]) + slot(19, 32, suffix=bytes([1]) + bytes(8))
                elif cmd == 26:
                    reply = bytes.fromhex("1a 20320229123456 00 00")
                elif cmd == self.cmd:
                    self.writes.append(data)
                    reply = bytes([239, 0])
                else:
                    active = {10} if self.cmd == 132 else set()
                    if self.writes:
                        active = {128: {10}, 129: {10, 42}, 130: {10, 11}, 131: {10, 12}, 132: set()}[self.cmd]
                    reply = bytes([cmd, 0, 0, 0, 128 if cmd in active else 0])
                wire = panel.frame(reply)
                if handler:
                    packet = handler.prepare_pdu(wire)
                    wire = bytes([len(packet)]) + packet
                writer.write(wire)
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()
            await writer.wait_closed()
