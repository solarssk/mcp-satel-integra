"""Local read-only explanations. Never interpolate installation labels or panel text."""

import catalog

FUNCTIONS = {
    "zone": catalog.ZONES,
    "output": catalog.OUTPUTS,
    "expander": catalog.EXPANDERS,
    "keypad": catalog.KEYPADS,
    # EE option bits explicitly identify partition type 1. Do not infer the
    # remaining wire values from the order of the manual's unnumbered list.
    "partition": {0: "Typ 0 (sprawdź rodzaj strefy w DLOADX)", 1: "Strefa z blokadą czasową"},
    "model": catalog.MODELS,
    "language": catalog.LANGUAGES,
    "result": catalog.RESULTS,
}
KINDS = {
    "zone": "Wejście", "output": "Wyjście", "partition": "Strefa",
    "timer": "Timer", "object": "Partycja", "expander": "Ekspander",
    "keypad": "Urządzenie magistrali manipulatorów",
}
SPECIAL_USERS = {
    249: "INT-AV", 250: "ACCO NET", 251: "SMS", 252: "Timer",
    253: "Wejście funkcyjne", 254: "Szybkie czuwanie", 255: "Serwis",
}


# Appendix 3, least significant bit first (wire order MrIRoDnT gtwmkues).
SHORT_FIELDS = (
    "partition", "zone_or_expander_or_keypad", "user", "expander", "lcd_keypad",
    "output_or_expander", "timer", "card_reader", "telephone", "ram_error_number",
    "data_bus", "callback", "telephone_relay", "tcp_ip_pair", "abax_io", "monitoring",
)


def description_meta(code, restore, kind, mask):
    expected = catalog.EVENTS.get((code, restore))
    return {
        "long_kind": kind,
        "long_label": catalog.CONTEXTS.get(kind),
        "catalog_match": None if expected is None else expected[0] == kind,
        "short_mask": mask,
        "short_fields": [name for bit, name in enumerate(SHORT_FIELDS) if mask & (1 << bit)],
    }


def event_code(code, restore):
    kind, title = catalog.EVENTS.get((code, restore), (None, None))
    return {"restore": restore, "label": title, "context_code": kind,
            "context": None if kind is None else catalog.CONTEXTS[kind]}


def lookup(domain, code, restore=None):
    if domain == "event":
        if not 0 <= code <= 1023:
            raise ValueError("Event code must fit ten bits")
        variants = (False, True) if restore is None else (restore,)
        return {"domain": domain, "code": code,
                "variants": [event_code(code, flag) for flag in variants]}
    if restore is not None or not 0 <= code <= 255:
        raise ValueError("Expected one byte without an event flag")
    return {"domain": domain, "code": code, "label": FUNCTIONS[domain].get(code)}


def inventory(report):
    return {"model": catalog.MODELS.get(report["model_code"]),
            "language_version": catalog.LANGUAGES.get(report["language"]),
            "settings": "Zapisane w FLASH" if report["saved"] else "Niezapisane w FLASH"}


def device(report):
    kind = report["kind"]
    return {"resource": KINDS[kind],
            "function": FUNCTIONS.get(kind, {}).get(report["function"])}


def status(report):
    kind, label = catalog.GROUPS[report["group"]]
    return {"kind": kind, "label": label, "count": len(report["active"])}


def system(report):
    return {
        "troubles": "Centrala sygnalizuje awarię" if report["troubles"] else "Brak sygnalizacji awarii",
        "troubles_memory": "Opcja pamięci awarii włączona" if report["troubles_memory"]
        else "Opcja pamięci awarii wyłączona",
        "service_mode": "Tryb serwisowy włączony" if report["service_mode"] else "Tryb serwisowy wyłączony",
        "grade_2_or_3": "Opcja Grade 2/3 włączona" if report["grade_2_or_3"] else "Opcja Grade 2/3 wyłączona",
    }


def user_source(number):
    if 1 <= number <= 240:
        return {"role": "Użytkownik", "number": number}
    if 241 <= number <= 248:
        return {"role": "Administrator", "number": number}
    return {"role": SPECIAL_USERS.get(number)}


def resource_source(kind, number, extension):
    output = kind in (12, 13)
    if 1 <= number <= 128:
        # Appendix 1 assigns u=1 to the upper bank of the 256 Plus.
        result = {"role": "Wyjście" if output else "Wejście",
                  "number": number if extension == 0 else None}
        if extension == 1:
            result["number_if_256_plus"] = number + 128
        return result
    if 129 <= number <= 192:
        return {"role": "Zasilanie ekspandera" if output else "Ekspander",
                "address": number - 129}
    if not output and 193 <= number <= 210:
        return {"role": "Manipulator lub interfejs", "device_id": number}
    return None


def source(kind, number, extension):
    if kind in (2, 3, 6, 7, 14):
        return user_source(number)
    if kind in (1, 4, 12, 13):
        return resource_source(kind, number, extension)
    if kind == 11:
        if 129 <= number <= 192:
            return {"role": "Ekspander", "address": number - 129}
        return {"role": "Magistrala", "bus": {0: "DTM", 1: "DT1", 2: "DT2"}.get(number)}
    if kind == 15:
        return {"role": "Timer", "number": number}
    # Includes two-record IP events. Do not reconstruct addresses or
    # reinterpret their bytes as a user, partition or sensor.
    return None


def event(report, data):
    item = event_code(report["code"], report["restore"])
    minutes = report["minutes"]
    return {
        **item,
        "category": catalog.CATEGORIES[report["category"]],
        "time": f"{minutes // 60:02d}:{minutes % 60:02d}" if minutes < 1440 else None,
        "source": source(item["context_code"], report["source"], data[7] & 31),
        "station_1": catalog.MONITORING[data[0] & 3],
        "station_2": catalog.MONITORING[(data[0] >> 2) & 3],
    }

# Part 1, bytes 41–43 and 47. Positions are one-based in the compatibility report.
SYSTEM = {
    321: "Awaria OUT1", 322: "Awaria OUT2", 323: "Awaria OUT3", 324: "Awaria OUT4",
    325: "Awaria zasilania +KPD", 326: "Awaria zasilania +EX1 lub +EX2",
    327: "Awaria akumulatora centrali", 328: "Awaria zasilania AC centrali",
    329: "Awaria DT1", 330: "Awaria DT2", 331: "Awaria DTM", 332: "Awaria zegara RTC",
    333: "Brak sygnału DTR", 334: "Brak akumulatora",
    335: "Błąd inicjalizacji modemu zewnętrznego", 336: "Błąd polecenia modemu zewnętrznego",
    337: "Brak napięcia linii telefonicznej (24/32/64/128) lub awaria procesora ST (128-WRL)",
    338: "Błędny sygnał linii telefonicznej", 339: "Brak sygnału linii telefonicznej",
    340: "Błąd monitoringu do stacji 1", 341: "Błąd monitoringu do stacji 2",
    342: "Błąd EEPROM lub dostępu do RTC", 343: "Błąd RAM", 344: "Zapamiętany restart centrali",
    369: "Brak połączenia ETHM ze stacją 1", 370: "Brak połączenia ETHM ze stacją 2",
    371: "Brak połączenia GPRS ze stacją 1", 372: "Brak połączenia GPRS ze stacją 2",
    373: "Awaria serwera czasu", 374: "Błąd inicjalizacji GSM",
    375: "Problem monitoringu IP do stacji 1", 376: "Problem monitoringu IP do stacji 2",
}

# Inclusive bit ranges. Index is the one-based position within the named field,
# never a guessed physical address. Multiplexed flags retain their alternatives.
BLOCKS = {
    1: (
        (1, 128, "Awaria wejścia technicznego"),
        (129, 192, "Awaria zasilania AC ekspandera"),
        (193, 256, "Przeciążenie wyjścia ekspandera typu 10/11 lub awaria akumulatora innego typu"),
        (257, 320, "Brak akumulatora ekspandera"),
        (345, 352, "Błąd PING w ETHM-1 lub zasilania AC w PTSA"),
        (353, 360, "Identyfikacja ETHM/GSM na serwerze SATEL, BAT1 w INT-KWRL lub akumulator PTSA"),
        (361, 368, "Łączność z serwerem SATEL, BAT2 w INT-KWRL lub brak akumulatora PTSA"),
    ),
    2: (
        (1, 64, "Zależnie od ekspandera: głowica A, synchronizacja ACU, zajęty INT-TXM, KNX lub rezystancja akumulatora"),
        (65, 128, "Awaria głowicy B typu 11 lub ładowania akumulatora innego typu"),
        (129, 192, "Przeciążenie zasilania ekspandera"),
        (193, 208, "Zagłuszanie ACU lub zwarcie w ekspanderze wejść adresowalnych"),
    ),
    3: (
        (121, 240, "Słaba bateria urządzenia radiowego"),
        (241, 360, "Utrata łączności z urządzeniem radiowym"),
        (361, 480, "Utrata łączności z wyjściem radiowym"),
    ),
    4: (
        (1, 64, "Brak łączności z ekspanderem"),
        (65, 128, "Podmiana ekspandera"),
        (129, 136, "Brak łączności z manipulatorem LCD"),
        (137, 144, "Podmiana manipulatora LCD"),
        (145, 152, "Brak kabla LAN w ETHM-1 lub sygnału DSR w INT-RS"),
        (153, 216, "Sabotaż ekspandera"),
        (217, 224, "Sabotaż manipulatora LCD"),
        (225, 232, "Błąd inicjalizacji manipulatora LCD"),
        (233, 240, "Awaria pomocniczego STM w INTEGRA Plus"),
    ),
    5: (
        (1, 8, "Słaba bateria pilota administratora"),
        (9, 248, "Słaba bateria pilota użytkownika"),
    ),
}
HISTORY = {
    2: BLOCKS[2] + (
        (209, 216, "Restart manipulatora LCD"),
        (217, 280, "Restart ekspandera"),
    ),
    3: (
        (1, 14, "Zwarcie ekspandera lub zagłuszanie ACU (256 Plus, stan bieżący)"),
        (17, 30, "Zwarcie ekspandera lub zagłuszanie ACU (256 Plus, pamięć)"),
    ) + BLOCKS[3],
    5: (
        (1, 128, "Długie naruszenie wejścia"),
        (129, 256, "Brak naruszeń wejścia"),
        (257, 384, "Sabotaż wejścia"),
    ),
}


def fault(part, memory, bit):
    if part == 1 and bit in SYSTEM:
        return {"bit": bit, "label": SYSTEM[bit]}
    fields = HISTORY.get(part, BLOCKS[part]) if memory else BLOCKS[part]
    for first, last, label in fields:
        if first <= bit <= last:
            return {"bit": bit, "label": label, "index": bit - first + 1}
    return {"bit": bit, "label": None}


def troubles(report, data):
    part, memory = report["part"], report["memory"]
    # Command 1D begins with 15 jam level bytes, not 120 separate failures.
    has_levels = part == 3 and not memory
    return {
        "scope": "Pamięć awarii" if memory else "Bieżące awarie",
        "items": [fault(part, memory, bit) for bit in report["set_bits"]
                  if not has_levels or bit > 120],
        "jam_levels": list(data[:15]) if has_levels else None,
    }


# INT-RS Plus 2.21, part 1, pp. 8–10. Zero-based module addresses, one-based bit positions.
RADIO_FIELDS = (
    "Słaba bateria urządzenia radiowego",
    "Utrata łączności z urządzeniem radiowym",
    "Utrata łączności z wyjściem radiowym",
)
TECHNICAL_FIELDS = ("Awaria wejścia technicznego", "Pamięć awarii wejścia technicznego")
ZONE_MEMORY_FIELDS = ("Długie naruszenie wejścia", "Brak naruszeń wejścia", "Sabotaż wejścia")
GSM_FIELDS = (
    *(f"Brak łączności ze stacją {station} przez {channel}"
      for channel in ("ETHM", "GPRS SIM1", "GPRS SIM2", "SMS SIM1", "SMS SIM2")
      for station in (1, 2)),
    "Niepoprawny PIN SIM1", "Niepoprawny PIN SIM2",
    "Nieudana rejestracja SIM1", "Nieudana rejestracja SIM2",
    "Niski stan konta SIM1", "Niski stan konta SIM2",
    "Błąd wysyłania SMS przez SIM1", "Błąd wysyłania SMS przez SIM2",
    "Zagłuszanie GSM", "Błąd sumy kontrolnej ustawień",
    "Brak modułu INT-GSM", "Wymiana modułu INT-GSM",
    "Połączenie GSM z serwerem SATEL", "Połączenie GSM z serwerem poczty",
    "Połączenie GSM z serwerem czasu",
)


def additional_fault(part, memory, bit):
    if part == 8:
        address, offset = divmod(bit - 1, 64)
        label = GSM_FIELDS[offset] if offset < len(GSM_FIELDS) else None
        return {"bit": bit, "address": address, "label": label}
    if part == 6:
        field, slot = divmod(bit - 1, 120)
        return {"bit": bit, "index": slot + 1, "label": RADIO_FIELDS[field]}
    field, slot = divmod(bit - 1, 128)
    fields = ZONE_MEMORY_FIELDS if memory else TECHNICAL_FIELDS
    return {"bit": bit, "zone": slot + 129, "label": fields[field]}
