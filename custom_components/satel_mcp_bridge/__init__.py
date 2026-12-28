"""Opt-in, read-only access to Home Assistant's existing INTEGRA session."""

import asyncio
from importlib.metadata import PackageNotFoundError, version

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import config_validation as cv

DOMAIN = "satel_mcp_bridge"
CONFIG_SCHEMA = cv.empty_config_schema(DOMAIN)
READ_TIMEOUT = 10
SUPPORTED_LIBRARIES = {"1.7.1", "1.8.0"}
DEVICE_LIMITS = {
    "zone_info": 256,
    "output_info": 256,
    "partition_info": 32,
    "temperature": 256,
}
NO_DEVICE = {"panel_info", "clock"}


def _status(status):
    return {"status": status}


def _valid_operation(operation, number):
    if operation in DEVICE_LIMITS:
        return type(number) is int and 1 <= number <= DEVICE_LIMITS[operation]
    return operation in NO_DEVICE and number is None


async def _panel_info(controller):
    info = await controller.read_panel_info()
    if info is None:
        return None
    return {
        "type_code": info.type_code,
        "model": info.model.name if info.model is not None else None,
        "firmware": info.firmware.version,
        "firmware_date": info.firmware.release_date,
    }


async def _device_info(controller, operation, number):
    if operation == "zone_info":
        info = await controller.read_zone_info(number)
    elif operation == "partition_info":
        info = await controller.read_partition_info(number)
    else:
        info = await controller.read_output_info(number)
    if info is None:
        return None
    return {
        "number": info.device_number,
        "name": info.name,
        "type_code": info.type_code,
    }


async def _read(controller, operation, number):
    """Call only explicit typed reads; do not expose raw frames or exceptions."""
    try:
        if not controller.monitoring_ready:
            return _status("unavailable")
        if operation == "panel_info":
            data = await _panel_info(controller)
        elif operation == "clock":
            reading = await controller.read_panel_time()
            data = {"local_time": reading.isoformat()} if reading is not None else None
        elif operation == "temperature":
            reading = await controller.read_temperature(number)
            data = {"celsius": reading} if reading is not None else None
        else:
            data = await _device_info(controller, operation, number)
        if data is None or not controller.monitoring_ready:
            return _status("unavailable")
        return {"status": "ok", "data": data}
    except Exception:
        # A controller can disappear during reload. Never send or log details
        # of a protocol exception that may contain private panel data.
        return _status("unavailable")


def _controller(hass, entry_id):
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != "satel_integra" or entry.state != ConfigEntryState.LOADED:
        return None
    try:
        return entry.runtime_data.client.controller
    except AttributeError:
        return None


async def async_setup(hass, config):
    """Register one administrator-only command, without opening a connection."""
    try:
        library_version = version("satel-integra")
        if library_version not in SUPPORTED_LIBRARIES:
            return False
    except PackageNotFoundError:
        return False

    pending: asyncio.Task | None = None

    @websocket_api.websocket_command(
        {
            "type": "satel_mcp_bridge/read",
            "entry_id": str,
            "operation": str,
            "number": int,
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def read(hass, connection, msg):
        nonlocal pending
        entry_id = msg.get("entry_id")
        operation = msg.get("operation")
        number = msg.get("number")
        if not entry_id or not _valid_operation(operation, number):
            result = _status("invalid_request")
        elif operation == "clock" and library_version == "1.7.1":
            result = _status("unsupported")
        elif pending is not None and not pending.done():
            result = _status("busy")
        elif (controller := _controller(hass, entry_id)) is None:
            result = _status("unavailable")
        else:
            # satel-integra shields the queued response from caller cancellation.
            # Keep the slot occupied until the native read actually completes,
            # even if this caller times out or disconnects.
            pending = hass.async_create_background_task(
                _read(controller, operation, number), "satel_mcp_bridge.read"
            )
            try:
                result = await asyncio.wait_for(asyncio.shield(pending), READ_TIMEOUT)
            except TimeoutError:
                result = _status("timeout")
        connection.send_result(msg["id"], result)

    websocket_api.async_register_command(hass, read)
    return True
