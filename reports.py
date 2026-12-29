"""Bounded read-only reports, one ETHM session per request. No client state."""

import os
from collections import Counter

import catalog
import meanings
import panel


PAGE_SIZE = 8
HISTORY_SIZE = 16
SCAN_SIZE = 32
LIMITS = {"zone": "max_zones", "output": "max_outputs", "partition": "max_partitions", "object": "max_objects"}
OPTIONS = (
    "two_codes_to_arm", "two_codes_to_disarm", "timer_priority",
    "two_codes_on_two_devices", "alarm_verification", "allow_shorter_exit",
    "infinite_exit", "fixed_first_code_validity",
)
DEFER = ("inactive", "set", "running", None)


def bounded(value, low, high):
    if not low <= value <= high:
        raise ValueError(f"Expected a value between {low} and {high}")
    return value


async def identity(request):
    info = panel.decode_inventory(await request(0x7E, 14))
    if info["max_zones"] is None:
        raise ValueError("Unknown panel limits")
    return info


async def slot(request, kind, number, details, labels, max_objects=8):
    code, size = panel.DETAILS[kind] if details else (panel.DEVICES[kind][0], 19)
    key = bytes([code, number % 256])
    data = await request(0xEE, size, key)
    item = panel.decode_device(kind, number, key, data, details, max_objects)
    if not labels:
        del item["name"]
    return {**item, "meaning": meanings.device(item)}


def validate_selection(kind, start, limit, details, numbers):
    low = panel.DEVICE_MIN.get(kind, 1)
    high = panel.DEVICES[kind][1]
    bounded(limit, 1, PAGE_SIZE)
    first = low if start is None else bounded(start, low, high)
    if numbers is not None:
        if start is not None or not 1 <= len(numbers) <= limit or len(set(numbers)) != len(numbers):
            raise ValueError("Use distinct numbers within the page size, without start")
        for number in numbers:
            bounded(number, low, high)
    if details and kind not in panel.DETAILS:
        raise ValueError("Details require a zone, partition or output")
    return low, high, first


async def inventory(kind, start, limit, details, labels, numbers):
    low, high, first = validate_selection(kind, start, limit, details, numbers)
    async with panel.query_session() as request:
        max_objects = 8
        if kind in LIMITS:
            info = await identity(request)
            high = info[LIMITS[kind]]
            max_objects = info["max_objects"]
        ids = numbers if numbers is not None else list(range(first, min(first + limit, high + 1)))
        if not ids or max(ids) > high:
            raise ValueError("Selection exceeds panel capacity")
        if kind in ("zone", "output") and max(ids) > 128:
            await panel.require_masks(request)
        rows = []
        errors = []
        for n in ids:
            try:
                rows.append(await slot(request, kind, n, details, labels, max_objects))
            except panel.PanelResultError as exc:
                # EF 08 is a generic failure. It does not prove a vacant address.
                if exc.code != 8:
                    raise
                errors.append({"number": n, "result": "0x08"})
    more = numbers is None and ids[-1] < high
    return {"kind": kind, "first_allowed": low, "last_allowed": high, "count": len(rows),
            "partial": bool(errors), "errors": errors, "requested": len(ids),
            "next_start": ids[-1] + 1 if more else None, "items": rows}


def partition_options(data):
    flags, extra = data[20:22]
    delay = int.from_bytes(data[22:24], "big")
    options = {name: bool(flags & (1 << bit)) for bit, name in enumerate(OPTIONS)}
    options["allow_auto_arm_deferral"] = bool(extra & 128)
    if data[2] == 1:
        options["fixed_block_time"] = bool(extra & 1)
        options["keep_armed_on_alarm"] = bool(extra & 2)
    return {
        "option_bytes": [flags, extra], "options": options,
        "auto_arm_deferral": {"state_code": delay >> 14, "state": DEFER[delay >> 14],
                              "seconds_field": delay & 0x3FFF},
    }


async def partition_settings(number, dependencies, labels):
    bounded(number, 1, 32)
    key = bytes([19 if dependencies else 18, number])
    async with panel.query_session() as request:
        info = await identity(request)
        bounded(number, 1, info["max_partitions"])
        data = await request(0xEE, 28 if dependencies else 24, key)
    item = panel.decode_device("partition", number, key, data, True, info["max_objects"])
    if not labels:
        del item["name"]
    result = {**item, **partition_options(data), "meaning": meanings.device(item)}
    # EE/19 shares one field. Its set positions alone cannot distinguish
    # timers from partitions, or establish which direction a relation runs.
    if dependencies:
        result["timer_or_partition_bits"] = panel.bits(data[24:28])
    return result


def event_filters(code, restore, category, month, day):
    filters = {"code": code, "restore": restore, "category": category, "month": month, "day": day}
    for value, low, high in ((code, 0, 1023), (category, 0, 7), (month, 1, 12), (day, 1, 31)):
        if value is not None:
            bounded(value, low, high)
    return {k: v for k, v in filters.items() if v is not None}


def history_row(event, sources):
    row = {k: event[k] for k in ("year_mod_4", "month", "day", "minutes", "code", "restore", "category")}
    context = event["meaning"].copy()
    if not sources:
        del context["source"]
    # No raw source/partition octets, panel text, or IP fragments in pages.
    return {**row, "meaning": context}


MAX_PAGES = 64


def history_keys(cursor, grade):
    # The final component is the next key. Earlier components are the keys
    # consumed on each prior page. No history is persisted by the server.
    if len(cursor) > MAX_PAGES * (SCAN_SIZE * 6 + 1):
        raise ValueError("Oversized history cursor")
    *pages, current = cursor.split(".")
    if len(pages) >= MAX_PAGES:
        raise ValueError("Too many history pages")
    seen: set[bytes] = set()
    for page in pages:
        if not 6 <= len(page) <= 6 * SCAN_SIZE or len(page) % 6:
            raise ValueError("Invalid history cursor")
        for i in range(0, len(page), 6):
            seen.add(next_key(page[i:i + 6], seen, grade))
    return next_key(current, seen, grade), seen, len(pages) + 1


def next_key(value, seen, grade):
    key = panel.event_cursor(value, grade)
    if grade and not seen and key != bytes.fromhex("00ffff"):
        raise ValueError("Grade history requires its start marker")
    if key in seen or (seen and key == b"\xff\xff\xff"):
        raise ValueError("Event cursor did not advance")
    return key


def continuation(cursor, keys, key, page):
    if key is None or page == MAX_PAGES:
        return None
    prefix = cursor[:-6]
    return prefix + b"".join(keys).hex() + "." + key.hex()


def time_window(first, last):
    if first is None and last is None:
        return None
    low = bounded(first if first is not None else 0, 0, 1439)
    high = bounded(last if last is not None else 1439, low, 1439)
    return low, high


def source_matches(meaning, resource):
    kind, number = resource
    valid = (1, 4) if kind == "zone" else (12, 13)
    if meaning["context_code"] not in valid:
        return False
    source = meaning["source"] or {}
    return source.get("number") == number or source.get("number_if_256_plus") == number


def event_matches(event, filters, window, resource):
    if window and not window[0] <= event["minutes"] <= window[1]:
        return False
    if resource and not source_matches(event["meaning"], resource):
        return False
    return all(event[field] == value for field, value in filters.items())


def grade_enabled():
    return os.getenv("SATEL_GRADE_HISTORY") == "1"


def history_cursor(cursor, grade):
    if grade and not grade_enabled():
        raise ValueError("Grade history disabled")
    domain = "grade" if grade else "standard"
    if cursor is None:
        cursor = "00ffff" if grade else "ffffff"
    return panel.open_cursor(cursor, domain), domain


async def history(cursor, limit, scan_limit, filters, oldest_first, sources, window=None, resource=None, grade=False):
    cursor, domain = history_cursor(cursor, grade)
    if resource:
        bounded(resource[1], 1, 256)
    bounded(limit, 1, HISTORY_SIZE)
    bounded(scan_limit, 1, SCAN_SIZE)
    key, seen, page = history_keys(cursor, grade)
    rows: list[dict] = []
    visited: list[bytes] = []
    async with panel.query_session() as request:
        if resource:
            info = await identity(request)
            bounded(resource[1], 1, info[LIMITS[resource[0]]])
        while len(rows) < limit and len(visited) < scan_limit:
            event = panel.decode_event(await request(0x8C, 14, key), key, True, grade)
            if event.get("end"):
                key = None
                break
            visited.append(key)
            seen.add(key)
            if event_matches(event, filters, window, resource):
                rows.append(history_row(event, sources))
            key = next_key(event["previous"], seen, grade)
    result = history_page(rows, visited, key, page, cursor, oldest_first)
    if result["next_cursor"] is not None:
        result["next_cursor"] = panel.sign_cursor(result["next_cursor"], domain)
    if grade:
        result["log"] = "grade_2_3"
    return result


def history_page(rows, visited, key, page, cursor, oldest_first):
    if oldest_first:
        rows.reverse()
    variants = Counter((item["code"], item["restore"]) for item in rows)
    by_variant = [{"code": code, "restore": restore, "count": freq,
                   "label": meanings.event_code(code, restore)["label"]}
                  for (code, restore), freq in variants.most_common()]
    counts = Counter(item["meaning"]["category"] for item in rows)
    return {"scanned": len(visited), "matched": len(rows), "end": key is None,
            "page": page, "truncated": key is not None and page == MAX_PAGES,
            "next_cursor": continuation(cursor, visited, key, page), "by_category": dict(counts),
            "by_variant": by_variant, "oldest_first": oldest_first, "items": rows}


def capacity(info, kind):
    return 64 if kind == "door" else info[LIMITS[kind]]


async def read_groups(request, info, groups):
    wide = info["max_zones"] == 256
    if wide and any(panel.MAPS[g][1] == 16 for g in groups):
        await panel.require_masks(request)
    reports = {}
    for group in groups:
        command, size = panel.MAPS[group]
        extended = wide and size == 16
        data = await request(command, 32 if extended else size, b"\x00" if extended else b"")
        item = {"group": group, "active": panel.bits(data), "bit_capacity": len(data) * 8}
        record = {**item, **meanings.status(item)}
        if record["active"] and record["active"][-1] > capacity(info, record["kind"]):
            raise ValueError("A status ID exceeds the panel capacity")
        reports[group] = record
    return reports


def validate_groups(groups):
    if not groups or len(groups) > len(panel.MAPS) or len(set(groups)) != len(groups):
        raise ValueError("Select distinct status groups")
    if any(group not in panel.MAPS for group in groups):
        raise ValueError("Unknown group")


def baseline(data):
    return {group: record["active"] for group, record in data.items()}


async def status_report(groups):
    validate_groups(groups)
    async with panel.query_session() as request:
        info = await identity(request)
        data = await read_groups(request, info, groups)
    return {"reports": data, "baseline": baseline(data)}


async def fault_block(request, part, memory):
    sizes = panel.TROUBLE_MEMORY_SIZES if memory else panel.TROUBLE_SIZES
    base = 0x1F if memory else 0x1A
    return panel.decode_troubles(part, memory, await request(base + part, sizes[part - 1]), True)


async def basic_faults(request, memory):
    blocks = []
    for part in range(1, 6):
        block = await fault_block(request, part, memory)
        meaning = block["meaning"]
        summary = {"part": part, "count": len(meaning["items"]),
                   "positions": [v["bit"] for v in meaning["items"]]}
        if "sim_cme_error" in block:
            summary.update(sim_cme_error=block["sim_cme_error"],
                           sim_cme_error_memory=block["sim_cme_error_memory"])
        blocks.append(summary)
    return blocks


async def diagnostics(memory):
    async with panel.query_session() as request:
        info = await identity(request)
        system = panel.decode_system(await request(0x1A, 9))
        groups = await read_groups(request, info, panel.MAPS)
        current = await basic_faults(request, False)
        historical = await basic_faults(request, True) if memory else None
    return {
        "panel": {**info, "meaning": meanings.inventory(info)},
        "system": {**system, "meaning": meanings.system(system)},
        "reports_read": len(groups),
        "active_reports": {g: r for g, r in groups.items() if r["active"]},
        "current_faults": current, "stored_faults": historical,
        "fault_parts_read": [1, 2, 3, 4, 5], "sequential": True,
    }


CHANGES = {cmd: group for group, (cmd, size) in panel.MAPS.items()}
CHANGES.update({0x09: "arming_status_09", 0x1A: "system_status"})
for cmd, first, count, scope in (
    (0x1B, 1, 5, "current"), (0x20, 1, 5, "memory"), (0x2C, 6, 2, "current"),
    (0x2E, 6, 2, "memory"), (0x30, 8, 1, "current"), (0x31, 8, 1, "memory"),
):
    CHANGES.update({cmd + i: f"troubles_{scope}_{first + i}" for i in range(count)})


async def changes(width):
    bounded(width, 5, 7)
    async with panel.query_session() as request:
        if width > 5:
            module = await request(0x7C, 12)
            if not module[11] & (1 if width == 6 else 2):
                raise ValueError("Unsupported change map")
        # Only the read variants. 12- and 14-byte arguments configure notifications.
        data = await request(0x7F, width, bytes(width - 5))
    return {"width": width, "changes": [
        {"command": f"0x{i - 1:02X}", "report": CHANGES.get(i - 1)} for i in panel.bits(data)
    ]}


REFERENCES = {
    "zone": "INTEGRA 1.21 §4.3.5", "output": "INTEGRA / Plus §5.2, Plus 1.25 §6.2",
    "event": "INT-RS 2023-02-22, Appendix 1", "model": "INT-RS 2023-02-22, 0x7E",
    "language": "INT-RS 2023-02-22, Appendix 5", "result": "INT-RS 2023-02-22, 0xEF",
}
DEVICE_REF = "INT-RS 2023-02-22, 0xEE"


def catalog_rows():
    for domain, table in meanings.FUNCTIONS.items():
        for code, label in table.items():
            yield {"domain": domain, "code": code, "label": label,
                   "reference": REFERENCES.get(domain, DEVICE_REF)}
    for (code, flag) in catalog.EVENTS:
        yield {"domain": "event", "code": code, **meanings.event_code(code, flag),
               "reference": REFERENCES["event"]}
    for group, (kind, label) in catalog.GROUPS.items():
        yield {"domain": "status", "group": group, "kind": kind, "label": label,
               "reference": f"INT-RS 2023-02-22, 0x{panel.MAPS[group][0]:02X}"}


def search(query, domain, offset, limit):
    bounded(limit, 1, 50)
    bounded(offset, 0, 10000)
    term = query.strip().casefold()
    if not 1 <= len(term) <= 80:
        raise ValueError("Supply 1 to 80 characters")
    matches = [
        row for row in catalog_rows()
        if (domain is None or domain == row["domain"])
        and (term in row["label"].casefold() or term in row.get("group", ""))
    ]
    end = offset + limit
    return {"total": len(matches), "items": matches[offset:end],
            "next_offset": end if end < len(matches) else None}
