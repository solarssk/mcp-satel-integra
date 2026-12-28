"""Join selected live reports by typed ID without caching installation data."""

import catalog
import panel
import reports


MEASUREMENTS = 4
HISTORY = {"alarm_memory", "tamper_memory", "partition_alarm_memory",
           "partition_fire_alarm_memory", "masked_zones_memory"}


def capacity(info, kind):
    return 64 if kind == "door" else info[reports.LIMITS[kind]]


def check_numbers(numbers, maximum):
    if len(set(numbers)) != len(numbers):
        raise ValueError("Resource IDs must be unique within a kind")
    for number in numbers:
        reports.bounded(number, 1, maximum)


def validate_masks(info, groups):
    for group in groups.values():
        check_numbers(group["active"], capacity(info, group["kind"]))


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
        check_numbers(numbers, capacity(info, kind))
        groups = await reports.read_groups(request, info, keys)
        validate_masks(info, groups)
        rows = []
        for number in numbers:
            row = await reports.slot(request, kind, number, details, labels)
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
        reports.bounded(start, 1, capacity(info, kind))
        reports_by_id = await reports.read_groups(request, info, [group])
        validate_masks(info, reports_by_id)
        active = reports_by_id[group]["active"]
        selected = [n for n in active if n >= start]
        items = []
        for number in selected[:limit]:
            if kind == "door":
                # Status 18/19 addresses access-control doors. EE has no matching resource type.
                items.append({"kind": kind, "number": number})
            else:
                items.append(await reports.slot(request, kind, number, details, labels))
    return {"group": group, "label": label, "kind": kind, "memory": group in HISTORY,
            "total_active": len(active), "items": items, "sequential": True,
            "next_start": selected[limit] if len(selected) > limit else None}


async def measurements(zones, outputs):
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
        temperatures = [await panel.temperature(n, request) for n in zones]
        powers = [await panel.output_power(n, request) for n in outputs]
    return {"temperatures": temperatures, "output_powers": powers, "sequential": True,
            "undetermined": sum(item["celsius"] is None for item in temperatures)
            + sum(item["watts"] is None for item in powers)}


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
            check_numbers(ids, capacity(info, catalog.GROUPS[group][0]))
        data = await reports.read_groups(request, info, previous)
        validate_masks(info, data)
    current = reports.baseline(data)
    delta = {group: difference(group, ids, current[group])
             for group, ids in previous.items() if sorted(ids) != current[group]}
    return {"changed": bool(delta), "differences": delta, "baseline": current}
