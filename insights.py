"""Join selected live reports by typed ID without caching installation data."""

import catalog
import panel
import reports


MEASUREMENTS = 4
HISTORY = {"alarm_memory", "tamper_memory", "partition_alarm_memory",
           "partition_fire_alarm_memory", "masked_zones_memory"}


def check_numbers(numbers, maximum):
    if len(set(numbers)) != len(numbers):
        raise ValueError("Resource IDs must be unique within a kind")
    for number in numbers:
        reports.bounded(number, 1, maximum)


def indicators(groups, number, stored):
    return [{"group": key, "label": group["label"]} for key, group in groups.items()
            if (key in HISTORY) == stored and number in group["active"]]


async def resource_report(kind, numbers, labels, details):
    """Fetch one set of status masks for the whole selection."""
    reports.bounded(len(numbers), 1, reports.PAGE_SIZE)
    check_numbers(numbers, panel.DEVICES[kind][1])
    keys = [key for key, (resource, _) in catalog.GROUPS.items() if resource == kind]
    async with panel.query_session() as request:
        info = await reports.identity(request)
        check_numbers(numbers, reports.capacity(info, kind))
        groups = await reports.read_groups(request, info, keys)
        rows = []
        for number in numbers:
            row = await reports.slot(request, kind, number, details, labels, info["max_objects"])
            row["current"] = indicators(groups, number, False)
            row["memory"] = indicators(groups, number, True)
            rows.append(row)
    return {"kind": kind, "groups_read": keys, "items": rows, "sequential": True}


async def active_devices(group, start, limit, labels, details):
    """Page by absolute ID. Membership is read again on every page."""
    kind, label = catalog.GROUPS[group]
    reports.bounded(limit, 1, reports.PAGE_SIZE)
    reports.bounded(start, 1, 256)
    async with panel.query_session() as request:
        info = await reports.identity(request)
        reports.bounded(start, 1, reports.capacity(info, kind))
        reports_by_id = await reports.read_groups(request, info, [group])
        active = reports_by_id[group]["active"]
        selected = [n for n in active if n >= start]
        items = []
        for number in selected[:limit]:
            if kind == "door":
                # Status 18/19 addresses access-control doors. EE has no matching resource type.
                items.append({"kind": kind, "number": number})
            else:
                items.append(await reports.slot(request, kind, number, details, labels, info["max_objects"]))
    return {"group": group, "label": label, "kind": kind, "memory": group in HISTORY,
            "total_active": len(active), "items": items, "sequential": True,
            "next_start": selected[limit] if len(selected) > limit else None}


async def point(operation, key, field, number):
    try:
        reading = await operation(number)
    except panel.SilentReplyTimeout:
        return {key: number, "status": "timeout"}
    return {**reading, "status": "undetermined" if reading[field] is None else "measured"}


async def measurements(zones, outputs, separate=False):
    """Only sensors selected by the caller. Never probe for telemetry support."""
    ids = zones + outputs
    reports.bounded(len(ids), 1, MEASUREMENTS)
    check_numbers(zones, 256)
    check_numbers(outputs, 256)
    async with panel.query_session() as request:
        info = await reports.identity(request)
        check_numbers(zones, info["max_zones"])
        check_numbers(outputs, info["max_outputs"])
        if max(ids) > 128:
            await panel.require_masks(request)
        if not separate:
            temperatures = [await panel.temperature(n, request) for n in zones]
            powers = [await panel.output_power(n, request) for n in outputs]
    if separate:
        # A late reply cannot be consumed by the next measurement.
        temperatures = [await point(panel.temperature, "zone", "celsius", n) for n in zones]
        powers = [await point(panel.output_power, "output", "watts", n) for n in outputs]
    return {"temperatures": temperatures, "output_powers": powers, "sequential": True,
            "timeouts": sum(item.get("status") == "timeout" for item in temperatures + powers),
            "undetermined": sum("celsius" in item and item["celsius"] is None for item in temperatures)
            + sum("watts" in item and item["watts"] is None for item in powers)}


def difference(group, previous, current):
    before, after = set(previous), set(current)
    return {"label": catalog.GROUPS[group][1], "memory": group in HISTORY,
            "added": sorted(after - before), "removed": sorted(before - after)}


async def status_delta(previous):
    """Only caller-supplied baselines, with no background watchers or persistence."""
    reports.validate_groups(list(previous))
    for ids in previous.values():
        reports.bounded(len(ids), 0, 256)
        check_numbers(ids, 256)
    async with panel.query_session() as request:
        info = await reports.identity(request)
        for group, ids in previous.items():
            check_numbers(ids, reports.capacity(info, catalog.GROUPS[group][0]))
        data = await reports.read_groups(request, info, previous)
    current = reports.baseline(data)
    delta = {group: difference(group, ids, current[group])
             for group, ids in previous.items() if sorted(ids) != current[group]}
    return {"changed": bool(delta), "differences": delta, "baseline": current}


async def zone_map(numbers, labels):
    """Read zone -> partition -> object relationships once per distinct ID."""
    reports.bounded(len(numbers), 1, reports.PAGE_SIZE)
    check_numbers(numbers, 256)
    async with panel.query_session() as request:
        info = await reports.identity(request)
        check_numbers(numbers, info["max_zones"])
        if max(numbers) > 128:
            await panel.require_masks(request)
        zones = [await reports.slot(request, "zone", n, True, labels) for n in numbers]
        partition_ids = sorted({zone["partition"] for zone in zones})
        check_numbers(partition_ids, info["max_partitions"])
        partitions = [await reports.slot(request, "partition", n, True, labels, info["max_objects"])
                      for n in partition_ids]
        object_ids = sorted({item["object"] for item in partitions})
        objects = [await reports.slot(request, "object", n, False, True) for n in object_ids] if labels else []
    owners = {item["number"]: item["object"] for item in partitions}
    for zone in zones:
        zone["object"] = owners[zone["partition"]]
    return {"zones": zones, "partitions": partitions, "object_ids": object_ids,
            "object_details": objects, "sequential": True}


ALARM_GROUPS = ("alarms", "tamper_alarms", "partition_alarms", "partition_fire_alarms",
                "partitions_verified_alarms", "partition_warning_alarms")
ALARM_MEMORY = ("alarm_memory", "tamper_memory", "partition_alarm_memory",
                "partition_fire_alarm_memory")


def alarm_ids(data, kind, stored):
    # Many indicators can concern one resource. Keep zone and partition IDs separate.
    selected = {k: v for k, v in data.items() if v["kind"] == kind and (k in HISTORY) == stored}
    ids = sorted({n for group in selected.values() for n in group["active"]})
    return {"numbers": ids, "by_group": {k: {"active": g["active"], "label": g["label"]}
                                         for k, g in selected.items() if g["active"]}}


def alarm_scope(data, stored):
    return {kind: alarm_ids(data, kind, stored) for kind in ("zone", "partition")}


async def alarm_report(memory):
    """Read only alarm indicators. No link inferred between independent status groups."""
    keys = ALARM_GROUPS + (ALARM_MEMORY if memory else ())
    async with panel.query_session() as request:
        info = await reports.identity(request)
        data = await reports.read_groups(request, info, keys)
    return {"groups_read": list(keys), "current": alarm_scope(data, False),
            "memory": alarm_scope(data, True) if memory else None, "sequential": True}


def grouped_faults(block):
    fields: dict[str | None, dict] = {}
    decoded = block["meaning"]
    for entry in decoded["items"]:
        group = fields.setdefault(entry["label"], {"label": entry["label"], "bits": [], "indices": []})
        group["bits"].append(entry["bit"])
        if "index" in entry:
            group["indices"].append(entry["index"])
    return {"part": block["part"], "count": len(decoded["items"]), "fields": list(fields.values()),
            "jam_levels": decoded["jam_levels"],
            "codes": {k: block[k] for k in ("sim_cme_error", "sim_cme_error_memory") if k in block}}


async def fault_scope(request, parts, memory):
    blocks = [grouped_faults(await reports.fault_block(request, part, memory)) for part in parts]
    return {"indicators": sum(item["count"] for item in blocks), "blocks": blocks}


async def fault_report(parts, memory):
    """Reconcile only within one scope and one block. The two formats differ."""
    reports.bounded(len(parts), 1, 5)
    check_numbers(parts, 5)
    async with panel.query_session() as request:
        current = await fault_scope(request, parts, False)
        saved = await fault_scope(request, parts, True) if memory else None
    return {"current": current, "memory": saved, "parts_read": parts, "sequential": True}


PARTITION_CHECKS = (
    "armed_partitions", "partitions_armed_mode_1", "partitions_armed_mode_2",
    "partitions_armed_mode_3", "partitions_first_code_entered", "partition_entry_time",
    "partition_exit_time_long", "partition_exit_time_short", "partitions_temporarily_blocked",
    "partitions_guard_round_blocked", "partition_alarms", "partition_fire_alarms",
    "partitions_with_violated_zones",
)
PARTITION_ACTIONS = {"arm_mode_0", "arm_mode_1", "arm_mode_2", "arm_mode_3", "disarm"}


async def partition_preview(action, partitions):
    """Compare intent with observations. Never authorize, encode or send a control command."""
    if action not in PARTITION_ACTIONS or not 1 <= len(partitions) <= 32:
        raise ValueError("Select an action and 1 to 32 partitions")
    if any(type(number) is not int for number in partitions):
        raise ValueError("Expected integer partition IDs")
    check_numbers(partitions, 32)
    async with panel.query_session() as request:
        info = await reports.identity(request)
        check_numbers(partitions, info["max_partitions"])
        groups = await reports.read_groups(request, info, PARTITION_CHECKS)
    rows = []
    for number in partitions:
        active = [name for name, group in groups.items() if number in group["active"]]
        armed = "armed_partitions" in active
        rows.append({"partition": number, "armed": armed, "indicators": active,
                     "armed_bit_differs": armed != (action != "disarm")})
    return {"action": action, "preview_only": True, "executed": False, "sequential": True,
            "items": rows}
