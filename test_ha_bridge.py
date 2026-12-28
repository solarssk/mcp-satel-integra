"""Offline contract tests for the optional Home Assistant adapter.

The Home Assistant registration API is stubbed here; the ETHM controller is
never instantiated. Real Home Assistant compatibility is a separate bench gate.
"""

import asyncio
import importlib
import sys
from datetime import datetime
from functools import wraps
from importlib.metadata import PackageNotFoundError
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.fixture
def bridge(monkeypatch):
    commands = {}

    def websocket_command(schema):
        def decorate(handler):
            handler.schema = schema
            return handler
        return decorate

    def require_admin(handler):
        @wraps(handler)
        async def guarded(hass, connection, msg):
            if not connection.user.is_admin:
                raise PermissionError
            await handler(hass, connection, msg)
        return guarded

    modules = {}
    for name in (
        "homeassistant",
        "homeassistant.components",
        "homeassistant.config_entries",
        "homeassistant.helpers",
    ):
        modules[name] = ModuleType(name)
        monkeypatch.setitem(sys.modules, name, modules[name])
    modules["homeassistant.components"].websocket_api = SimpleNamespace(
        websocket_command=websocket_command,
        require_admin=require_admin,
        async_response=lambda handler: handler,
        async_register_command=lambda hass, handler: commands.update(
            {handler.schema["type"]: handler}
        ),
    )
    modules["homeassistant.config_entries"].ConfigEntryState = SimpleNamespace(
        LOADED="loaded"
    )
    modules["homeassistant.helpers"].config_validation = SimpleNamespace(
        empty_config_schema=lambda domain: domain
    )
    name = "custom_components.satel_mcp_bridge"
    monkeypatch.delitem(sys.modules, name, raising=False)
    module = importlib.import_module(name)
    monkeypatch.setattr(module, "version", lambda name: "1.8.0")
    yield module, commands
    sys.modules.pop(name, None)


def _controller():
    info = SimpleNamespace(device_number=1, name="Synthetic device", type_code=7)
    panel = SimpleNamespace(
        type_code=1, model=SimpleNamespace(name="Synthetic model"),
        firmware=SimpleNamespace(version="1.00", release_date="2000-01-01"),
    )
    return SimpleNamespace(
        monitoring_ready=True,
        read_panel_info=AsyncMock(return_value=panel),
        read_panel_time=AsyncMock(return_value=datetime(2000, 1, 1)),
        read_temperature=AsyncMock(return_value=0.0),
        read_zone_info=AsyncMock(return_value=info),
        read_partition_info=AsyncMock(return_value=info),
        read_output_info=AsyncMock(return_value=info),
    )


def _hass(controller):
    entry = SimpleNamespace(
        domain="satel_integra", state="loaded",
        runtime_data=SimpleNamespace(client=SimpleNamespace(controller=controller)),
    )
    return SimpleNamespace(
        config_entries=SimpleNamespace(async_get_entry=Mock(return_value=entry)),
        async_create_background_task=lambda coroutine, name: asyncio.create_task(
            coroutine, name=name
        ),
    )


async def _setup(bridge, hass):
    module, commands = bridge
    assert await module.async_setup(hass, {}) is True
    handler = commands["satel_mcp_bridge/read"]
    assert handler.schema == {
        "type": "satel_mcp_bridge/read",
        "entry_id": str, "operation": str, "number": int,
    }
    return handler


async def _call(handler, hass, operation=None, entry_id="test-entry", admin=True, **extra):
    connection = SimpleNamespace(
        send_result=Mock(), user=SimpleNamespace(is_admin=admin)
    )
    await handler(hass, connection, {
        "id": 42, "entry_id": entry_id, "operation": operation, **extra
    })
    connection.send_result.assert_called_once()
    assert connection.send_result.call_args.args[0] == 42
    return connection.send_result.call_args.args[1]


def test_setup_rejects_unsupported_library(bridge, monkeypatch):
    module, commands = bridge
    monkeypatch.setattr(module, "version", lambda name: "2.0.0")
    assert asyncio.run(module.async_setup(_hass(_controller()), {})) is False

    def missing(name):
        raise PackageNotFoundError(name)

    monkeypatch.setattr(module, "version", missing)
    assert asyncio.run(module.async_setup(_hass(_controller()), {})) is False
    assert not commands


def test_reads_use_the_existing_controller(bridge):
    async def run():
        controller = _controller()
        hass = _hass(controller)
        handler = await _setup(bridge, hass)
        panel = await _call(handler, hass, "panel_info")
        assert panel == {"status": "ok", "data": {
            "type_code": 1, "model": "Synthetic model", "firmware": "1.00",
            "firmware_date": "2000-01-01",
        }}
        controller.read_panel_info.assert_awaited_once_with()
        assert await _call(handler, hass, "clock") == {
            "status": "ok", "data": {"local_time": "2000-01-01T00:00:00"}
        }
        assert await _call(handler, hass, "temperature", number=256) == {
            "status": "ok", "data": {"celsius": 0.0}
        }
        controller.read_panel_time.assert_awaited_once_with()
        controller.read_temperature.assert_awaited_once_with(256)
        for operation, method in (
            ("zone_info", controller.read_zone_info),
            ("partition_info", controller.read_partition_info),
            ("output_info", controller.read_output_info),
        ):
            assert await _call(handler, hass, operation, number=1) == {
                "status": "ok", "data": {
                    "number": 1, "name": "Synthetic device", "type_code": 7,
                }
            }
            method.assert_awaited_once_with(1)
        controller.read_panel_info.return_value.model = None
        assert (await _call(handler, hass, "panel_info"))["data"]["model"] is None
        hass.config_entries.async_get_entry.assert_called_with("test-entry")
    asyncio.run(run())


def test_invalid_and_non_admin_requests_do_not_read(bridge):
    async def run():
        controller = _controller()
        hass = _hass(controller)
        handler = await _setup(bridge, hass)
        for extra in (
            {"entry_id": ""},
            {"operation": "panel_info", "number": 1},
            {"operation": "raw_command"},
            {"operation": "zone_info"},
            {"operation": "zone_info", "number": True},
            {"operation": "zone_info", "number": 0},
            {"operation": "zone_info", "number": 257},
            {"operation": "partition_info", "number": 33},
        ):
            assert await _call(handler, hass, **extra) == {"status": "invalid_request"}
        with pytest.raises(PermissionError):
            await _call(handler, hass, "panel_info", admin=False)
        hass.config_entries.async_get_entry.assert_not_called()
        controller.read_panel_info.assert_not_called()
        controller.read_zone_info.assert_not_called()
    asyncio.run(run())


def test_missing_or_unloaded_entry(bridge):
    async def run():
        controller = _controller()
        hass = _hass(controller)
        handler = await _setup(bridge, hass)
        for entry in (
            None,
            SimpleNamespace(domain="other"),
            SimpleNamespace(domain="satel_integra", state="not_loaded"),
            SimpleNamespace(domain="satel_integra", state="loaded"),
        ):
            hass.config_entries.async_get_entry.return_value = entry
            assert await _call(handler, hass, "panel_info") == {"status": "unavailable"}
        controller.read_panel_info.assert_not_called()
    asyncio.run(run())


def test_unavailable_reads_are_not_zero_or_empty_success(bridge):
    async def run():
        controller = _controller()
        hass = _hass(controller)
        handler = await _setup(bridge, hass)
        controller.monitoring_ready = False
        assert await _call(handler, hass, "panel_info") == {"status": "unavailable"}
        controller.read_panel_info.assert_not_called()
        controller.monitoring_ready = True
        for operation, method in (
            ("panel_info", controller.read_panel_info),
            ("clock", controller.read_panel_time),
            ("temperature", controller.read_temperature),
            ("zone_info", controller.read_zone_info),
        ):
            method.return_value = None
            args = {"number": 1} if operation in {"temperature", "zone_info"} else {}
            assert await _call(handler, hass, operation, **args) == {"status": "unavailable"}
        controller.read_panel_info.side_effect = ValueError("private fixture")
        assert await _call(handler, hass, "panel_info") == {"status": "unavailable"}

        async def disconnect():
            controller.monitoring_ready = False
            return datetime(2000, 1, 1)

        controller.read_panel_time.side_effect = disconnect
        assert await _call(handler, hass, "clock") == {"status": "unavailable"}
    asyncio.run(run())


def test_timeout_retains_slot_until_native_read_finishes(bridge, monkeypatch):
    module, _ = bridge

    async def run():
        controller = _controller()
        hass = _hass(controller)
        handler = await _setup(bridge, hass)
        started = asyncio.Event()
        finish = asyncio.Event()

        async def wait_for_native():
            started.set()
            await finish.wait()
            return datetime(2000, 1, 1)

        controller.read_panel_time.side_effect = wait_for_native
        monkeypatch.setattr(module, "READ_TIMEOUT", 0.02)
        call = asyncio.create_task(_call(handler, hass, "clock"))
        await started.wait()
        assert await _call(handler, hass, "panel_info") == {"status": "busy"}
        assert await call == {"status": "timeout"}
        assert await _call(handler, hass, "panel_info") == {"status": "busy"}
        controller.read_panel_info.assert_not_called()
        finish.set()
        await asyncio.sleep(0)
        monkeypatch.setattr(module, "READ_TIMEOUT", 10)
        assert (await _call(handler, hass, "panel_info"))["status"] == "ok"

    asyncio.run(run())


def test_previous_supported_library_has_no_clock_read(bridge, monkeypatch):
    module, _ = bridge
    monkeypatch.setattr(module, "version", lambda name: "1.7.1")

    async def run():
        controller = _controller()
        hass = _hass(controller)
        handler = await _setup(bridge, hass)
        assert await _call(handler, hass, "clock") == {"status": "unsupported"}
        controller.read_panel_time.assert_not_called()
        assert (await _call(handler, hass, "panel_info"))["status"] == "ok"

    asyncio.run(run())
