"""Szenarien für die Charakterisierungstests.

Jedes Szenario ist ein JSON-fähiges Dict, erzeugt aus einem festen Seed. `run(spec)`
baut die Umgebung, führt die Schritte aus und liefert das Protokoll. Die Referenz
liegt in golden/<art>.jsonl.gz; `python tests/regen.py` schreibt sie neu.
"""
from __future__ import annotations

import random
from datetime import datetime, timezone

from tests import geraet, harness as h
from tests.ha_stubs import _DtState
from custom_components.solakon_nulleinspeisung.migrations import SolakonSettingsStore
from custom_components.solakon_nulleinspeisung.schema import InvalidSettings

C = h.const
REST_KEY = C.S_REST_IN_DISCHARGE

COUNTS = {"cycle": 1500, "multi": 400, "stall": 120, "tariff": 160, "settings": 200, "wiring": 1, "derive": 1, "domain": 60, "rest": 300,
          "gridcharge": 160}


# ── Bausteine ────────────────────────────────────────────────────────────────

def _pick(rng, options):
    return options[rng.randrange(len(options))]


def _chance(rng, p):
    return rng.random() < p


POWER_UNITS = ["W", "W", "W", "kW", None]


def _sensor(rng, value, units, p_unavailable=0.04):
    if _chance(rng, p_unavailable):
        return {"state": _pick(rng, ["unavailable", "unknown", None, "abc"])}
    unit = _pick(rng, units)
    if unit == "kW":
        value = round(value / 1000.0, 3)
    attrs = {} if unit is None else {"unit_of_measurement": unit}
    return {"state": value, "attrs": attrs}


# Werte, die das Schema verletzen: beim Speichern abgewiesen, beim Laden zurückgesetzt
# (Kommazahl im Ganzzahlfeld: abgeschnitten).
INVALID_SETTINGS = [
    (C.S_SURPLUS_PV_HYST, -10), (C.S_AC_POWER_LIMIT, 1500), (C.S_TARIFF_POWER, 2000),
    (C.dyn_key("z1", "max"), -20), (C.S_ZONE1_LIMIT, 150), (C.S_ZONE1_LIMIT, 50.5), (C.S_P_FACTOR, None),
    (C.S_TOLERANCE, "15"), (C.S_SURPLUS_ENABLED, 1), (C.S_PERIODIC_INTERVAL, 0),
]


def gen_settings(rng) -> dict:
    s: dict = {}
    s[C.S_REGULATION_ENABLED] = _chance(rng, 0.92)
    if _chance(rng, 0.06):  # ungültige Zonengrenzen
        s[C.S_ZONE1_LIMIT], s[C.S_ZONE3_LIMIT] = _pick(rng, [(20, 20), (20, 50)])
    else:
        s[C.S_ZONE1_LIMIT], s[C.S_ZONE3_LIMIT] = _pick(rng, [(50, 20), (50, 20), (60, 15), (40, 30)])
    s[C.S_HARD_LIMIT_Z0] = _pick(rng, [800, 600, 1200, 400])
    s[C.S_HARD_LIMIT_Z1] = _pick(rng, [800, 500, 1200, 300])
    s[C.S_TOLERANCE] = _pick(rng, [15, 5, 30])
    s[C.S_P_FACTOR] = _pick(rng, [1.3, 0.8, 2.0])
    s[C.S_I_FACTOR] = _pick(rng, [0.05, 0.0, 0.2])
    s[C.S_OFFSET_1] = _pick(rng, [30, 0, -20])
    s[C.S_OFFSET_2] = _pick(rng, [10, 50])
    s[C.S_PV_RESERVE] = _pick(rng, [50, 0, 200])
    s[C.S_DISCHARGE_MAX] = _pick(rng, [40, 25])
    s[C.S_WAIT_TIME] = _pick(rng, [3, 1, 5])
    s[C.S_SELF_ADJUST] = _chance(rng, 0.35)
    s[C.S_SELF_ADJUST_TOL] = _pick(rng, [2, 10])
    s[C.S_STDDEV_TRIM_COUNT] = _pick(rng, [0, 0, 1])
    s[C.S_NIGHT_ENABLED] = _chance(rng, 0.4)
    s[C.S_PERIODIC_ENABLED] = _chance(rng, 0.2)

    s[C.S_SURPLUS_ENABLED] = _chance(rng, 0.5)
    s[C.S_SURPLUS_SOC_THRESHOLD] = _pick(rng, [95, 95, 90, 90, 85, 45])
    s[C.S_SURPLUS_SOC_HYST] = _pick(rng, [5, 2])
    s[C.S_SURPLUS_PV_HYST] = _pick(rng, [50, 0])
    s[C.S_SURPLUS_FORECAST_ENABLED] = _chance(rng, 0.25)
    s[C.S_SURPLUS_FORECAST_THRESHOLD] = _pick(rng, [15.0, 5.0])
    s[C.S_SURPLUS_LOCK_ENABLED] = _chance(rng, 0.2)
    s[C.S_SURPLUS_LOCK_FACTOR] = _pick(rng, [1.5, 1.0])

    s[C.S_AC_ENABLED] = _chance(rng, 0.45)
    s[C.S_AC_SOC_TARGET] = _pick(rng, [90, 60])
    s[C.S_AC_POWER_LIMIT] = _pick(rng, [800, 1200, 300])
    s[C.S_AC_HYSTERESIS] = _pick(rng, [50, 10])
    s[C.S_AC_OFFSET] = _pick(rng, [-50, 0])
    s["ac_i_factor"] = _pick(rng, [0.0, 0.1])   # entfallenes Setting: bleibt als unbekannter Schlüssel, hält die Zufallsfolge

    s[C.S_TARIFF_ENABLED] = _chance(rng, 0.4)
    s[C.S_TARIFF_CHEAP_THRESHOLD] = _pick(rng, [10.0, 20.0, 0.1])
    s[C.S_TARIFF_EXP_THRESHOLD] = _pick(rng, [25.0, 30.0])
    s[C.S_TARIFF_SOC_TARGET] = _pick(rng, [90, 50])
    s[C.S_TARIFF_POWER] = _pick(rng, [800, 400, 1200])
    s[C.S_PV_FORECAST_ENABLED] = _chance(rng, 0.25)
    s[C.S_PV_FORECAST_THRESHOLD] = _pick(rng, [15.0, 3.0])
    s[C.S_ZONE1_FORCE_ENABLED] = _chance(rng, 0.25)
    s[C.S_ZONE1_FORCE_THRESHOLD] = _pick(rng, [15.0, 2.0])
    s[C.S_ZONE1_FORCE_MIN_SOC] = _pick(rng, [35, 35, 35, 25, 45, 10])

    for z in ("z1", "z2", "ac"):
        s[C.dyn_key(z, "enabled")] = _chance(rng, 0.25)
        s[C.dyn_key(z, "negative")] = _chance(rng, 0.2)
        s[C.dyn_key(z, "min")] = _pick(rng, [30, 0, 100])
        s[C.dyn_key(z, "max")] = _pick(rng, [250, 20, 400])

    # Sensorzuordnung lokal, global oder gar nicht
    for key, local in (
        ("pv_today", C.S_PV_FORECAST_SENSOR),
        ("z1_tomorrow", C.S_ZONE1_FORCE_SENSOR),
        ("lock", C.S_SURPLUS_LOCK_SENSOR),
        ("price", C.S_TARIFF_PRICE_SENSOR),
        ("cheap", C.S_TARIFF_CHEAP_ENTITY),
        ("exp", C.S_TARIFF_EXP_ENTITY),
    ):
        s[local] = f"sensor.local_{key}" if _chance(rng, 0.45) else ""
    return s


def gen_settings_ext(rng) -> dict:
    """Settings aus eigenem Zufallsstrom: Pfad ohne PI und Nacht-Offset der Zone 1.
    Der Hauptstrom bleibt dadurch unverändert."""
    s: dict = {
        C.S_PI_ENABLED: _chance(rng, 0.85),
        C.S_Z1_NIGHT_ENABLED: _chance(rng, 0.35),
        C.S_OFFSET_1_NIGHT: _pick(rng, [30, 0, -20, 80]),
    }
    s[C.dyn_key("z1_night", "enabled")] = _chance(rng, 0.25)
    s[C.dyn_key("z1_night", "negative")] = _chance(rng, 0.2)
    s[C.dyn_key("z1_night", "min")] = _pick(rng, [30, 0, 100])
    s[C.dyn_key("z1_night", "max")] = _pick(rng, [250, 20, 400])
    return s


def gen_dist(rng) -> dict:
    d = {
        "distribution_mode": _pick(rng, ["equal", "soc", "capacity", "soc_switch"]),
        "global_max_power": _pick(rng, [800, 1600, 500]),
        "soc_switch_divergence": _pick(rng, [5, 10]),
    }
    for key in ("pv_forecast_today_sensor", "pv_forecast_tomorrow_sensor", "surplus_lock_sensor",
                "tariff_price_sensor", "tariff_cheap_entity", "tariff_exp_entity"):
        short = {"pv_forecast_today_sensor": "pv_today", "pv_forecast_tomorrow_sensor": "z1_tomorrow",
                 "surplus_lock_sensor": "lock", "tariff_price_sensor": "price",
                 "tariff_cheap_entity": "cheap", "tariff_exp_entity": "exp"}[key]
        d[f"global_{key}"] = f"sensor.global_{short}" if _chance(rng, 0.5) else ""
    for prefix in "abc":
        if _chance(rng, 0.85):
            d[f"inst_entry_{prefix}_capacity_sensor"] = f"sensor.{prefix}_capacity"
    return d


def gen_shared_sensors(rng) -> dict:
    kwh_units = ["kWh", "kWh", "Wh", "MWh", "wh", None]
    states = {}
    for scope in ("local", "global"):
        states[f"sensor.{scope}_pv_today"] = _sensor(rng, _pick(rng, [2.0, 20.0, 18000.0, 0.02]), kwh_units)
        states[f"sensor.{scope}_z1_tomorrow"] = _sensor(rng, _pick(rng, [1.0, 16.0, 30000.0]), kwh_units)
        states[f"sensor.{scope}_lock"] = _sensor(rng, _pick(rng, [500.0, 1500.0, 2.0]), ["W", "kW", "kWh", None])
        price = _pick(rng, [5.0, 12.0, 26.0, 0.2, 0.35, -1.0, "on"])
        states[f"sensor.{scope}_price"] = _sensor(
            rng, price, ["ct/kWh", "EUR/kWh", "€/kWh", None, "Cent"], 0.06)
        states[f"sensor.{scope}_cheap"] = _sensor(rng, _pick(rng, [8.0, 15.0, "on"]), [None, "ct"], 0.1)
        states[f"sensor.{scope}_exp"] = _sensor(rng, _pick(rng, [20.0, 28.0]), [None], 0.1)
    return states


def gen_instance(rng, prefix, grid_sensor="sensor.grid") -> dict:
    soc = _pick(rng, [5, 15, 19, 20, 21, 30, 35, 45, 49, 50, 51, 59, 60, 85, 88, 90, 93, 95, 100])
    mode = _pick(rng, ["0", "0", "1", "1", "1", "3", "3"] * 4 + ["2", None])
    power = _pick(rng, [0, 0, 150, 400, 800, 1200, 797, 403, 1202])
    actual = _pick(rng, [0, power, power, -power, power + 90, 3])
    states = {
        f"sensor.{prefix}_soc": _sensor(rng, soc, ["%"], 0.03),
        f"sensor.{prefix}_solar": _sensor(rng, _pick(rng, [0, 0, 30, 300, 900, 1500]), POWER_UNITS),
        f"sensor.{prefix}_actual": _sensor(rng, actual, POWER_UNITS, 0.03),
        f"sensor.{prefix}_countdown": _sensor(rng, _pick(rng, [3000, 100, 50]), ["s"], 0.05),
        f"number.{prefix}_power": {"state": power, "attrs": {}},
        f"number.{prefix}_discharge": {"state": _pick(rng, [40, 0, 2, 25, 39.2, 1.2, 0.4]), "attrs": {}},
        f"number.{prefix}_timeout": {"state": _pick(rng, [3599, 3598]), "attrs": {}},
        f"select.{prefix}_mode": {"state": mode} if mode else {"state": None},
        f"number.{prefix}_export": {"state": _pick(rng, [800, 1200, 0, 799.6, 1199]), "attrs": {}},
        f"sensor.{prefix}_capacity": _sensor(rng, _pick(rng, [2.0, 4000.0, 1.5]),
                                             ["kWh", "Wh", "wh", "MWh", None], 0.1),
    }
    settings = gen_settings(rng)
    stored = _chance(rng, 0.9)
    if stored and _chance(rng, 0.05):
        key, value = _pick(rng, INVALID_SETTINGS)
        settings[key] = value
    export_limit = _chance(rng, 0.8)
    if export_limit:  # Bestand mit Export-Limit-Entität nach der Migration auf Settings 2.4
        settings[C.S_EXPORT_LIMIT_MODE] = C.EXPORT_LIMIT_HARD
    cycle, surplus = _chance(rng, 0.45), _chance(rng, 0.2)
    ac, tariff = _chance(rng, 0.15), _chance(rng, 0.12)
    session = "tariff_charge" if tariff else "ac_charge" if ac else "none"
    flags = {"cycle_active": cycle, "surplus_active": surplus, "charge_session": session,
             "solar_zero_entry_armed": _chance(rng, 0.7)}
    # Ein Zug je Feld; die Art der Lade-Session fehlt im Speicherstand, wenn der Zug ihrer Art fällt.
    drop = {k: _chance(rng, 0.08) for k in ("cycle_active", "surplus_active", "ac_charge",
                                             "tariff_charge", "solar_zero_entry_armed")}
    return {
        "prefix": prefix,
        "grid_sensor": grid_sensor,
        "export_limit": export_limit,
        "settings": settings,
        "flags": flags,
        "stored": stored,
        "drop_flags": [k for k in ("cycle_active", "surplus_active", "solar_zero_entry_armed") if drop[k]]
                      + (["charge_session"] if drop.get(session) else []),
        "integral": _pick(rng, [0.0, 50.0, -30.0, 5.0]),
        "prev_actual": _pick(rng, [0.0, 100.0]),
        "follow_actual": (follow := _pick(rng, [None, 1, -1, 0])),
        # Gerät folgt nicht: die Meldung mit Wert kommt wie ein Poll nach dem Refresh
        "follow_delay": FOLLOW_DELAY if follow == 0 else 0.0,
        "states": states,
    }


# Abstand des Polls nach einem Schreibbefehl für Ist-Sensoren, die dem Sollwert nicht folgen.
FOLLOW_DELAY = 6.0


def _perturb(rng, prefix) -> dict:
    """Sensoränderungen zwischen zwei Zyklen."""
    out = {}
    if _chance(rng, 0.7):
        out["sensor.grid"] = _sensor(rng, rng.randint(-900, 900), POWER_UNITS, 0.02)
    if _chance(rng, 0.4):
        out[f"sensor.{prefix}_soc"] = _sensor(rng, _pick(rng, [18, 20, 22, 49, 51, 91, 96]), ["%"], 0.02)
    if _chance(rng, 0.4):
        out[f"sensor.{prefix}_solar"] = _sensor(rng, _pick(rng, [0, 40, 700, 1400]), POWER_UNITS, 0.02)
    if _chance(rng, 0.2):
        out["sensor.local_price"] = _sensor(rng, _pick(rng, [5.0, 12.0, 26.0]), ["ct/kWh"], 0.0)
    return out


def gen_cycle(rng, n_instances=1) -> dict:
    instances = [gen_instance(rng, "a")]
    for idx in range(1, n_instances):
        grid = "sensor.grid" if _chance(rng, 0.85) else "sensor.grid_other"
        instances.append(gen_instance(rng, "bcdef"[idx - 1], grid))
    steps = [{"advance": _pick(rng, [0, 5, 400, 5, 22000]), "set": _perturb(rng, "a") if i else {},
              "who": _pick(rng, ["a", "a", "all"]) if n_instances > 1 else "a"}
             for i in range(_pick(rng, [1, 2, 3]))]
    return {
        "language": _pick(rng, ["de", "en"]),
        "hour": _pick(rng, [3, 14, 23]),
        "grid": _sensor(rng, _pick(rng, [rng.randint(-900, 900), -400, -150, -60, 5, 60, 300]),
                        POWER_UNITS, 0.03),
        "dist": gen_dist(rng),
        "has_dist_config": _chance(rng, 0.85),
        "soc_switch_state": _pick(rng, [None, {"active_id": None, "start_soc": None},
                                        {"active_id": "entry_b", "start_soc": 70.0, "was_zone0": True},
                                        {"active_id": "entry_a", "start_soc": 99.0},
                                        {"active_id": "entry_a", "start_soc": None}]),
        "shared": gen_shared_sensors(rng),
        "instances": instances,
        "steps": steps,
    }


def gen_multi(rng) -> dict:
    """Netzgruppe mit 2–3 Instanzen, dazu gezielt die seltenen Gruppenlagen: Divergenzgrenze
    und Rotation im `soc_switch`, mehrere Zone-0-Instanzen, Fremd-SOC nicht verfügbar,
    Leaderwechsel durch Regelung aus und wieder an."""
    spec = gen_cycle(rng, _pick(rng, [2, 3, 3]))
    insts = spec["instances"]
    group = [i for i in insts if i["grid_sensor"] == "sensor.grid"]
    if _chance(rng, 0.5):
        spec["has_dist_config"] = True
        spec["dist"]["distribution_mode"] = "soc_switch"
    if _chance(rng, 0.6):
        for inst in group:
            inst["settings"][C.S_REGULATION_ENABLED] = True
            inst["states"][f"select.{inst['prefix']}_mode"] = {"state": "1"}
            inst["states"][f"sensor.{inst['prefix']}_soc"] = {
                "state": _pick(rng, [40, 55, 62, 70, 81]), "attrs": {"unit_of_measurement": "%"}}
    if _chance(rng, 0.4):
        leader = _pick(rng, group)
        start = _pick(rng, [70.0, 90.0])
        div = spec["dist"]["soc_switch_divergence"]
        spec["soc_switch_state"] = {"active_id": f"entry_{leader['prefix']}", "start_soc": start,
                                    "was_zone0": False}
        leader["states"][f"sensor.{leader['prefix']}_soc"] = {
            "state": start - div + _pick(rng, [0, 0, 1, -1]), "attrs": {"unit_of_measurement": "%"}}
    if _chance(rng, 0.3):
        for inst in group:
            inst["flags"]["surplus_active"] = True
            inst["drop_flags"] = [k for k in inst["drop_flags"] if k != "surplus_active"]
    if len(group) > 1 and _chance(rng, 0.2):
        other = _pick(rng, group[1:])
        other["states"][f"sensor.{other['prefix']}_soc"] = {"state": "unavailable"}
    if _chance(rng, 0.3):
        first = min(group, key=lambda i: i["prefix"])
        spec["steps"] = [
            {"advance": 5, "set": _perturb(rng, "a") if i else {}, "who": "all"} for i in range(2)
        ] + [
            {"advance": 5, "set": _perturb(rng, "a"), "who": "all",
             "changes_for": {first["prefix"]: {C.S_REGULATION_ENABLED: False}}},
            {"advance": 5, "set": _perturb(rng, "a"), "who": "all"},
            {"advance": 5, "set": _perturb(rng, "a"), "who": "all",
             "changes_for": {first["prefix"]: {C.S_REGULATION_ENABLED: True}}},
        ]
    return spec


def gen_stall(rng) -> dict:
    spec = gen_cycle(rng, 1)
    inst = spec["instances"][0]
    s = inst["settings"]
    s.update({C.S_REGULATION_ENABLED: True, C.S_SURPLUS_ENABLED: False, C.S_AC_ENABLED: False,
              C.S_TARIFF_ENABLED: False, C.S_NIGHT_ENABLED: False, C.S_PV_FORECAST_ENABLED: False,
              C.S_ZONE1_FORCE_ENABLED: False, C.S_SURPLUS_FORECAST_ENABLED: False})
    inst["flags"] = {"cycle_active": True, "surplus_active": False, "charge_session": "none",
                     "solar_zero_entry_armed": True}
    limit = min(s[C.S_HARD_LIMIT_Z1], 1200)
    inst["states"]["sensor.a_soc"] = {"state": 70, "attrs": {}}
    inst["states"]["select.a_mode"] = {"state": "1"}
    inst["states"]["number.a_power"] = {"state": limit, "attrs": {}}
    inst["states"]["sensor.a_actual"] = {"state": _pick(rng, [limit, limit // 2, 0]), "attrs": {"unit_of_measurement": "W"},
                                         "age": _pick(rng, [0, 350, 1000])}
    inst["follow_actual"] = None
    spec["grid"] = {"state": _pick(rng, [200, 500]), "attrs": {"unit_of_measurement": "W"}}
    spec["steps"] = [{"advance": _pick(rng, [0, 310, 100]), "set": {}, "who": "a"} for _ in range(_pick(rng, [2, 3, 4]))]
    return spec


def gen_tariff(rng) -> dict:
    """Tarifpfade gezielt: Preis auf, unter und über den Schwellen, mit und ohne Forecast-Sperre."""
    spec = gen_cycle(rng, 1)
    inst = spec["instances"][0]
    s = inst["settings"]
    cheap, exp = _pick(rng, [(10.0, 25.0), (20.0, 30.0)])
    s.update({C.S_REGULATION_ENABLED: True, C.S_TARIFF_ENABLED: True,
              C.S_TARIFF_CHEAP_THRESHOLD: cheap, C.S_TARIFF_EXP_THRESHOLD: exp,
              C.S_TARIFF_PRICE_SENSOR: "sensor.local_price", C.S_TARIFF_CHEAP_ENTITY: "",
              C.S_TARIFF_EXP_ENTITY: "", C.S_PV_FORECAST_ENABLED: _chance(rng, 0.5),
              C.S_PV_FORECAST_SENSOR: "sensor.local_pv_today", C.S_PV_FORECAST_THRESHOLD: 15.0})
    spec["has_dist_config"] = False
    price = _pick(rng, [cheap - 1.0, cheap, cheap + 1.0, exp, exp + 1.0, "nan"])
    spec["shared"]["sensor.local_price"] = {"state": price, "attrs": {"unit_of_measurement": "ct/kWh"}}
    spec["shared"]["sensor.local_pv_today"] = {"state": _pick(rng, [2.0, 20.0]), "attrs": {"unit_of_measurement": "kWh"}}
    if _chance(rng, 0.5):
        inst["flags"]["charge_session"] = "tariff_charge"
    elif inst["flags"]["charge_session"] == "tariff_charge":
        inst["flags"]["charge_session"] = "none"
    inst["states"]["sensor.a_soc"] = {"state": _pick(rng, [30, 45, 55, 70, 95]), "attrs": {"unit_of_measurement": "%"}}
    return spec


def gen_grid_charge(rng) -> dict:
    """Netz-Laden gezielt: Aufladen des Zielladens mit SOC um den Ziel-SOC, mit und ohne laufende Lade-Session.

    Die Art der Lade-Session steht direkt im Speicherstand (auch `grid_charge`), nicht als Lade-Flag.
    """
    spec = gen_cycle(rng, 1)
    inst = spec["instances"][0]
    target = _pick(rng, [60, 80, 100])
    inst["settings"].update({
        C.S_REGULATION_ENABLED: True, C.S_TARGET_CHARGE_ENABLED: _chance(rng, 0.9), C.S_TARGET_SOC: target,
        C.S_TARGET_GRID_CHARGE: _chance(rng, 0.8), C.S_TARGET_GRID_POWER: _pick(rng, [400, 800, 1200]),
        C.S_TARGET_BATTERY_PRIORITY: _chance(rng, 0.3), C.S_TARGET_SOURCE_AC: _chance(rng, 0.5),
        C.S_TARGET_SOURCE_TARIFF: _chance(rng, 0.5),
    })
    session = _pick(rng, ["grid_charge", "grid_charge", "none", "none", "ac_charge"])
    inst["flags"]["charge_session"] = session
    inst["stored"] = True
    inst["drop_flags"] = []
    spec["has_dist_config"] = False
    soc = [target - 15, target - 1, target, min(100, target + 2)]
    inst["states"]["sensor.a_soc"] = {"state": _pick(rng, soc), "attrs": {"unit_of_measurement": "%"}}
    inst["states"]["select.a_mode"] = {"state": _pick(rng, ["3", "3", "0", "1"] if session != "none" else ["0", "1", "3"])}
    for step in spec["steps"][1:]:
        step["set"]["sensor.a_soc"] = {"state": _pick(rng, soc), "attrs": {"unit_of_measurement": "%"}}
    return spec


def gen_domain(rng) -> dict:
    """Tarifschwellen und PV-Vorhersage auf Entitäten mit und ohne Zahlen-Domain."""
    spec = gen_tariff(rng)
    s = spec["instances"][0]["settings"]
    candidates = {
        "sensor.local_cheap": _pick(rng, [8.0, 15.0]),
        "input_number.cheap": _pick(rng, [8.0, 15.0]),
        "number.cheap": 12.0,
        "input_boolean.cheap": _pick(rng, ["on", "off"]),
        "switch.cheap": "on",
        "binary_sensor.cheap": "on",
    }
    for key in (C.S_TARIFF_CHEAP_ENTITY, C.S_TARIFF_EXP_ENTITY):
        eid = _pick(rng, [""] + sorted(candidates))
        s[key] = eid
        if eid:
            spec["shared"][eid] = {"state": candidates[eid], "attrs": {}}
    pv = _pick(rng, ["sensor.local_pv_today", "binary_sensor.pv_today", "input_boolean.pv_today"])
    s[C.S_PV_FORECAST_SENSOR] = pv
    s[C.S_PV_FORECAST_ENABLED] = True
    if pv not in spec["shared"]:
        spec["shared"][pv] = {"state": "on", "attrs": {}}
    return spec


def gen_rest(rng) -> dict:
    """Ruhezustand in Modus '1': Zyklus-, Mehrinstanz-, Stall- und Tarifpfade, mit Umschalten."""
    variant = _pick(rng, ["cycle", "cycle", "multi", "stall", "tariff"])
    if variant == "multi":
        spec = gen_cycle(rng, _pick(rng, [2, 3]))
    else:
        spec = {"cycle": gen_cycle, "stall": gen_stall, "tariff": gen_tariff}[variant](rng)
    for inst in spec["instances"]:
        inst["settings"][REST_KEY] = True
    multi = len(spec["instances"]) > 1
    for _ in range(_pick(rng, [1, 2, 3])):
        spec["steps"].append({"advance": _pick(rng, [5, 400]), "set": _perturb(rng, "a"),
                              "who": _pick(rng, ["a", "all"]) if multi else "a"})
    if _chance(rng, 0.35) and len(spec["steps"]) > 1:
        step = spec["steps"][rng.randrange(1, len(spec["steps"]))]
        step["changes"] = _pick(rng, [{REST_KEY: False}, {REST_KEY: False},
                                      {C.S_REGULATION_ENABLED: False}])
    return spec


def gen_settings_change(rng) -> dict:
    spec = gen_cycle(rng, 1)
    base = spec["instances"][0]["settings"]
    changes = {}
    # Ohne den Modus des Export-Limit-Abgleichs, den gen_cycle nur bei zugeordneter Entität setzt.
    for key in rng.sample(sorted(k for k in base if k != C.S_EXPORT_LIMIT_MODE), rng.randint(1, 6)):
        val = base[key]
        if isinstance(val, bool):
            changes[key] = not val
        elif isinstance(val, str):
            changes[key] = "" if val else "sensor.changed"
        else:
            changes[key] = val
    changes.pop("ac_i_factor", None)
    if _chance(rng, 0.3):
        changes[C.S_REGULATION_ENABLED] = False
    if _chance(rng, 0.2):
        changes[C.S_PERIODIC_INTERVAL] = _pick(rng, [3, 30])
    if _chance(rng, 0.05):
        key, value = _pick(rng, INVALID_SETTINGS)
        changes[key] = value
    spec["changes"] = changes
    spec["dist_save"] = _chance(rng, 0.3)
    return spec


def generate(kind: str) -> list[dict]:
    rng = random.Random(f"solakon-{kind}")
    ext = random.Random(f"solakon-{kind}-ext")
    out = []
    for idx in range(COUNTS[kind]):
        if kind == "cycle":
            spec = gen_cycle(rng, 1)
        elif kind == "multi":
            spec = gen_multi(rng)
        elif kind == "stall":
            spec = gen_stall(rng)
        elif kind == "tariff":
            spec = gen_tariff(rng)
        elif kind == "settings":
            spec = gen_settings_change(rng)
        elif kind == "domain":
            spec = gen_domain(rng)
        elif kind == "rest":
            spec = gen_rest(rng)
        elif kind == "gridcharge":
            spec = gen_grid_charge(rng)
        else:
            spec = {}
        for inst in spec.get("instances", []):
            inst["settings"].update(gen_settings_ext(ext))
        spec["id"] = f"{kind}-{idx:04d}"
        out.append(spec)
    return out


# ── Ausführung ───────────────────────────────────────────────────────────────

def _apply_states(hass, states: dict) -> None:
    for eid, st in states.items():
        hass.states.set(eid, st.get("state"), st.get("attrs"), last_updated=h.age_ts(st))


def _setup_env(spec, dist_store: bool = False):
    h.CLOCK.now = h.Clock.START
    _DtState.now = datetime(2026, 9, 13, spec["hour"], 0, tzinfo=timezone.utc)
    hass = h.FakeHass(spec["language"])
    logs = h.capture_logs()
    switch = spec["soc_switch_state"]
    h.install_groups(
        hass,
        dist={"sensor.grid": spec["dist"], **spec.get("dist_other", {})} if spec["has_dist_config"] else None,
        soc_switch=None if switch is None else {"sensor.grid": dict(switch)},
        soc_switch_store=None if switch is None else h.migrations_mod.SolakonSocSwitchStore(hass, 1, "soc_switch"),
        dist_store=h.migrations_mod.SolakonDistStore(hass, 2, "dist") if dist_store else None,
    )
    _apply_states(hass, {"sensor.grid": spec["grid"], "sensor.grid_other": spec["grid"]})
    _apply_states(hass, spec["shared"])
    coords = {}
    for inst in spec["instances"]:
        entry = h.FakeEntry(f"entry_{inst['prefix']}",
                            h.entry_data(inst["prefix"], inst["grid_sensor"], inst["export_limit"]))
        geraet.registrieren(hass, entry.data)
        _apply_states(hass, inst["states"])
        if inst["follow_actual"] is not None:
            hass.followers[entry.data[C.CONF_ACTIVE_POWER]] = [
                (entry.data[C.CONF_ACTUAL_SENSOR], inst["follow_actual"], inst.get("follow_delay", 0))]
        if inst["stored"]:
            flags = {k: v for k, v in inst["flags"].items() if k not in inst.get("drop_flags", ())}
            h.put_store(hass, f"{C.DOMAIN}_{entry.entry_id}", {**inst["settings"], **flags})
        hass.config_entries.entries.append(entry)
        coord = h.coordinator_mod.SolakonCoordinator(hass, entry)
        hass.data.setdefault(C.DOMAIN, {})[entry.entry_id] = coord
        coords[inst["prefix"]] = coord
    return hass, logs, coords


class Lauf:
    """Ein Regelszenario: Aufbau, Setup der Instanzen, dann Schritt für Schritt.

    Gemeinsamer Ablauf für Charakterisierung (`_run_cycle_spec`) und Invarianten
    (`invarianten._lauf`). `schritte()` stellt je Schritt Uhr, Zustände und `on_call`
    bereit; Änderungen und Regelzyklen löst der Verbraucher selbst aus, weil beide
    dazwischen Verschiedenes aufzeichnen.
    """

    def __init__(self, spec):
        self.spec = spec
        self.hass, self.logs, self.coords = _setup_env(spec)

    async def start(self) -> None:
        """Instanzen einrichten; ohne Speicherstand die Settings wie geladen übernehmen."""
        for inst in self.spec["instances"]:
            coord = self.coords[inst["prefix"]]
            await coord.async_setup()
            if not inst["stored"]:
                # Wie geladene Settings vor dem Start: Trigger folgen den Settings.
                coord.settings.update(inst["settings"])
                coord.trackers.refresh_changed()
            coord.pi.integral = inst["integral"]
            coord.surplus.prev_actual = inst["prev_actual"]

    async def schritte(self):
        """Je Schritt: Uhr vor, Protokoll leer, fällige Schreibaufträge, Zustände, `on_call` und `write_failures` setzen; liefert (Index, Schritt)."""
        hass = self.hass
        for idx, step in enumerate(self.spec["steps"]):
            h.CLOCK.now += step["advance"]
            hass.events = []
            hass.write_due_stores()
            _apply_states(hass, step["set"])
            hass.on_call = {eid: dict(states) for eid, states in step.get("on_call", {}).items()}
            hass.write_failures = dict(step.get("write_failures", {}))
            yield idx, step
            hass.on_call = {}
            hass.write_failures = {}

    @staticmethod
    def aenderungen(step) -> list[tuple[str, dict]]:
        """Settings-Änderungen des Schritts je Instanz, `changes` gilt für `a`."""
        out = [("a", step["changes"])] if "changes" in step else []
        return out + list(step.get("changes_for", {}).items())

    def ziele(self, step) -> list[str]:
        """Instanzen, deren Regelzyklus der Schritt auslöst."""
        return list(self.coords) if step["who"] == "all" else ["a"]


async def _run_cycle_spec(spec) -> dict:
    lauf = Lauf(spec)
    hass, coords = lauf.hass, lauf.coords
    await lauf.start()
    rec: dict = {"setup": hass.events, "steps": []}
    async for _idx, step in lauf.schritte():
        for p, changes in lauf.aenderungen(step):
            await coords[p].async_update_settings(dict(changes))
        notify = {p: 0 for p in coords}
        for p, c in coords.items():
            c._listeners = [lambda p=p: notify.__setitem__(p, notify[p] + 1)]
        for p in lauf.ziele(step):
            await coords[p]._async_regulate()
        rec["steps"].append({
            "events": hass.events,
            "notify": notify,
            "state": {p: h.coord_state(c) for p, c in coords.items()},
            "groups": h.groups_state(hass),
        })
    hass.events = []
    hass.write_due_stores(everything=True)
    rec["writes_end"] = hass.events
    primary = coords["a"]
    rec["ws_status"] = await h.ws_status(hass, primary.entry.entry_id)
    rec["entities"] = [h.entity_state(e) for e in h.build_entities(hass, primary)]
    rec["logs"] = lauf.logs.records
    return rec


async def _run_settings_spec(spec) -> dict:
    hass, logs, coords = _setup_env(spec, dist_store=True)
    coord = coords["a"]
    await coord.async_setup()
    if not spec["instances"][0]["stored"]:
        coord.settings.update(spec["instances"][0]["settings"])
        coord.trackers.refresh_changed()
    hass.events = []
    try:
        await coord.async_update_settings(dict(spec["changes"]))
        rejected = None
    except InvalidSettings as err:
        rejected = err.findings
    rec = {"events": hass.events, "state": h.coord_state(coord),
           "settings": h.jsonable(coord.settings), "rejected": rejected}
    if spec["dist_save"]:
        hass.events = []
        sent = await h.ws_call(h.integration._ws_save_distribution_config, hass, 7,
                               grid_sensor="sensor.grid", distribution=spec["dist"])
        rec["dist_save"] = {"events": hass.events, "sent": h.jsonable(sent)}
    hass.events = []
    await coord.async_shutdown()
    await coord.async_shutdown()
    rec["shutdown"] = hass.events
    rec["logs"] = logs.records
    return rec


async def _run_wiring() -> dict:
    """Setup/Unload der Integration, WebSocket-Handler, Config-Flow, Migrationen."""
    rec: dict = {}
    h.CLOCK.now = h.Clock.START
    hass = h.FakeHass("de")
    logs = h.capture_logs()
    mod = h.integration
    entries = [h.FakeEntry("entry_a", h.entry_data("a")), h.FakeEntry("entry_b", h.entry_data("b"))]
    hass.config_entries.entries = entries
    h.put_store(hass, "solakon_nulleinspeisung_distribution", {"sensor.grid": {"distribution_mode": "soc"}})
    h.put_store(hass, "solakon_nulleinspeisung_soc_switch_state", {
        "sensor.grid": {"active_id": "entry_b", "start_soc": 55, "was_zone0": True}})
    await mod.async_setup(hass, {})
    for e in entries:
        await mod.async_setup_entry(hass, e)
    rec["setup"] = hass.events
    rec["data_keys"] = sorted(k for k in hass.data)
    rec["groups"] = h.groups_state(hass)
    rec["entities_static"] = [h.entity_state(e, static=True)
                              for e in h.build_entities(hass, hass.data[C.DOMAIN]["entry_a"])]

    handlers = {
        "get_all_instances": (mod._ws_get_all_instances, {}),
        "get_groups": (mod._ws_get_groups, {}),
        "get_config": (mod._ws_get_config, {"entry_id": "entry_a"}),
        "get_config_missing": (mod._ws_get_config, {"entry_id": "nope"}),
        "save_config": (mod._ws_save_config, {"entry_id": "entry_a", "changes": {"offset_1": 44}}),
        "save_config_missing": (mod._ws_save_config, {"entry_id": "nope", "changes": {}}),
        "get_status": (mod._ws_get_status, {"entry_id": "entry_b"}),
        "get_status_missing": (mod._ws_get_status, {"entry_id": "nope"}),
        "reset_integral": (mod._ws_reset_integral, {"entry_id": "entry_a"}),
        "reset_integral_missing": (mod._ws_reset_integral, {"entry_id": "nope"}),
        "set_cycle": (mod._ws_set_cycle, {"entry_id": "entry_a", "active": True}),
        "set_cycle_missing": (mod._ws_set_cycle, {"entry_id": "nope", "active": False}),
        "get_dist": (mod._ws_get_distribution_config, {"grid_sensor": "sensor.grid"}),
        "save_dist": (mod._ws_save_distribution_config,
                      {"grid_sensor": "sensor.grid", "distribution": {"distribution_mode": "equal"}}),
    }
    ws = {}
    for name, (handler, extra) in handlers.items():
        hass.events = []
        for c in hass.data.get(C.DOMAIN, {}).values():
            c.pi.integral = 12.5
        sent = await h.ws_call(handler, hass, 3, **extra)
        ws[name] = {"sent": h.jsonable(sent), "events": hass.events,
                    "schema": sorted(str(k) for k in getattr(handler, "ws_schema", {})),
                    "admin": bool(getattr(handler, "ws_require_admin", False)),
                    "coords": {e: h.coord_state(c) for e, c in hass.data.get(C.DOMAIN, {}).items()}}
    for name in ("get_dist", "save_dist"):
        handler, extra = handlers[name]
        rt = h.runtime_mod.runtime(hass)
        store, rt.store = rt.store, None
        ws[name + "_no_store"] = h.jsonable(await h.ws_call(handler, hass, 4, **extra))
        rt.store = store
    rec["ws"] = ws

    hass.events = []
    for e in entries:
        await mod.async_unload_entry(hass, e)
        rec.setdefault("unload_keys", []).append(sorted(hass.data))
    rec["unload"] = hass.events
    hass.events = []
    hass.config_entries.entries = []
    await mod.async_remove_entry(hass, entries[0])
    rec["remove"] = hass.events

    # Migrationen
    mig = {}
    dist_store = h.group_store_mod.SolakonDistStore(hass, 2, "x")
    hass.config_entries.entries = entries
    for name, data in {
        "flat": {"distribution_mode": "weighted", "capacity_weighting": False, "global_max_power": 900},
        "flat_cap": {"distribution_mode": "equal", "capacity_weighting": True},
        "nested": {"sensor.grid": {"capacity_weighting": True}, "sensor.x": {"distribution_mode": "weighted"}},
        "empty": {},
    }.items():
        mig["dist_" + name] = h.jsonable(await dist_store._async_migrate_func(1, 0, dict(data)))
    soc_switch_store = h.group_store_mod.SolakonSocSwitchStore(hass, 2, "z")
    for name, data in {"v1": {"active_id": "entry_b", "start_soc": 55}, "empty": {}}.items():
        mig["soc_switch_" + name] = h.jsonable(await soc_switch_store._async_migrate_func(1, 0, dict(data)))
    settings_store = SolakonSettingsStore(hass, "y")
    mig["settings_v1"] = h.jsonable(await settings_store._async_migrate_func(
        1, 0, {"hard_limit": 650, "surplus_forecast_sensor": "sensor.f"}))
    mig["settings_v1_keep"] = h.jsonable(await settings_store._async_migrate_func(
        1, 0, {"hard_limit_z0": 700, "surplus_forecast_sensor": "sensor.f", "pv_forecast_sensor": "sensor.p"}))
    rec["migrations"] = mig

    # Config-Flow
    cf = h.config_flow_mod
    stubs = h.ha_stubs
    flows = {}
    fh = h.FakeHass("de")
    fh.config_entries.entries = [h.FakeEntry("entry_a", h.entry_data("a")),
                                 h.FakeEntry("entry_b", h.entry_data("b"))]
    flow = cf.SolakonConfigFlow()
    flow.hass = fh
    flows["user_no_device"] = _schema_repr(await flow.async_step_user(None))
    flows["no_device_form"] = _schema_repr(await flow.async_step_no_device({}))
    stubs.device_registry_get(fh).devices["dev_z"] = stubs.DeviceEntry(
        "dev_z", {(C.DEVICE_DOMAIN, "ce_z")}, "Solakon ONE", "Balkon")
    domains = {key: domain for key, domain, *_ in cf.ENTITY_FIELDS}
    for field, key in C.DEVICE_KEYS.items():
        domain = domains[field]
        stubs.entity_registry_get(fh).add(stubs.RegistryEntry(
            f"{domain}.balkon_{key}", C.DEVICE_DOMAIN, f"ce_z_{key}", "ce_z", "dev_z",
            "integration" if key == "battery_max_discharge_current" else None))
    flows["user_form"] = _schema_repr(await flow.async_step_user(None))
    flows["entities_form"] = _schema_repr(await flow.async_step_user({"device": "dev_z"}))
    flows["entities_dup"] = h.jsonable(await flow.async_step_entities({"mode_select": "select.a_mode"}))
    flows["entities_new"] = h.jsonable(await flow.async_step_entities(
        {"mode_select": "select.balkon_remote_control_mode", "instance_name": "Neu", "enable_disabled": True}))
    opt = cf.SolakonConfigFlow.async_get_options_flow(fh.config_entries.entries[0])
    opt.hass = fh
    opt.config_entry = fh.config_entries.entries[0]
    flows["init_form"] = _schema_repr(await opt.async_step_init(None))
    flows["init_entities"] = _schema_repr(await opt.async_step_init({"device": "dev_z"}))
    flows["init_same"] = h.jsonable(await opt.async_step_entities(dict(fh.config_entries.entries[0].data)))
    flows["init_dup"] = h.jsonable(await opt.async_step_entities({"mode_select": "select.b_mode"}))
    flows["init_events"] = fh.events
    partial = h.entry_data("q")
    del partial[C.CONF_EXPORT_LIMIT]
    flows["schema_partial"] = _schema_repr({"data_schema": cf._schema(partial, [])})
    rec["config_flow"] = flows
    rec["logs"] = logs.records
    return h.mask_version(rec)


async def _run_derive() -> dict:
    """Erschöpfende Ableitungen aus den Zustandsflags und ein PI-Raster."""
    import itertools
    h.CLOCK.now = h.Clock.START
    hass = h.FakeHass("en")
    entry = h.FakeEntry("entry_a", h.entry_data("a"))
    coord = h.coordinator_mod.SolakonCoordinator(hass, entry)
    hass.data[C.DOMAIN] = {"entry_a": coord}
    flags = ("surplus_active", "cycle_active", "discharge_locked", "is_night", "_cycle_blocked")
    rows = []
    for combo, session in itertools.product(itertools.product((False, True), repeat=len(flags)), C.CHARGE_SESSIONS):
        for regulation in (False, True):
            for soc in (19, 20, 21, 60):
                for mode in ("0", "1", "3", "x"):
                    for name, val in zip(flags, combo):
                        setattr(coord, name, val)
                    coord.charge_session = session
                    coord.settings[C.S_REGULATION_ENABLED] = regulation
                    coord.display.operating_state = ""
                    coord.display.mode_key = "waiting"
                    coord._update_display(soc, 20, mode)
                    rows.append([int("".join("1" if v else "0" for v in combo), 2), session, regulation, soc, mode,
                                 coord.display.operating_state, coord.display.zone, coord.display.zone_label,
                                 coord.display.mode_key, coord.display.mode_label, h.zones_mod.required_discharge(coord._control_state, mode, 40)])
    rng = random.Random("solakon-pi")
    pi = []
    for _ in range(3000):
        args = (rng.choice([-900, -300, -16, 0, 14, 40, 600]), rng.choice([0, 100, 799, 800, 1200, 1300]),
                rng.choice([-50, 0, 30]), rng.choice([0, 300, 800, 1500]), rng.choice([0.3, 1.3]),
                rng.choice([0.0, 0.05, 0.3]))
        share, integ = rng.choice([1.0, 0.5, 0.0]), rng.choice([0.0, 400.0, -2000.0])
        coord.pi.integral = integ
        grid, cur, *rest = args
        out = coord.pi.calculate(h.pi_mod.PiStep(cur, *rest, share), grid)
        pi.append([list(args), share, integ, out, round(coord.integral, 6)])
    dyn = []
    for sd in (-1.0, 0.0, 10.0, 40.0, 500.0):
        for mn, mx in ((30, 250), (250, 30), (0, 0)):
            for noise, factor, neg in ((15, 1.5, False), (0, 2.0, True)):
                dyn.append([sd, mn, mx, noise, factor, neg, h.dynamic_offset_mod.dynamic_offset(sd, mn, mx, noise, factor, neg)])
    return {"derive": rows, "pi": pi, "dyn": dyn}


def _schema_repr(form) -> list:
    schema = form.get("data_schema")
    out = []
    for key, sel in schema.schema.items():
        default = key.default() if callable(getattr(key, "default", None)) else None
        suggested = key.description.get("suggested_value") if isinstance(key.description, dict) else None
        out.append([type(key).__name__, str(key), default, suggested, repr(sel)])
    return [form.get("type"), form.get("step_id"), form.get("description_placeholders"), out]


# Szenarioarten, die einen Regelzyklus laufen lassen.
CYCLE_KINDS = ("cycle", "multi", "stall", "tariff", "domain", "rest", "gridcharge")


def run(kind: str, spec: dict) -> dict:
    if kind in CYCLE_KINDS:
        coro = _run_cycle_spec(spec)
    elif kind == "settings":
        coro = _run_settings_spec(spec)
    elif kind == "derive":
        coro = _run_derive()
    else:
        coro = _run_wiring()
    return h.jsonable(h.run(coro))
