"""Constants for Solakon ONE Nulleinspeisung."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, NamedTuple

DOMAIN = "solakon_nulleinspeisung"
STORAGE_VERSION = 2
STORAGE_MINOR_VERSION = 4
VERSION = json.loads((Path(__file__).parent / "manifest.json").read_text())["version"]

# -- Config-Entry Keys --------------------------------------------------------
CONF_INSTANCE_NAME    = "instance_name"
CONF_GRID_SENSOR      = "grid_power_sensor"
CONF_ACTUAL_SENSOR    = "actual_power_sensor"
CONF_SOLAR_SENSOR     = "solar_power_sensor"
CONF_SOC_SENSOR       = "soc_sensor"
CONF_TIMEOUT_COUNTDOWN = "remote_timeout_countdown_sensor"
CONF_ACTIVE_POWER     = "active_power_number"
CONF_DISCHARGE_CURRENT = "max_discharge_current_number"
CONF_TIMEOUT_SET      = "remote_timeout_set_number"
CONF_MODE_SELECT      = "mode_select"
CONF_EXPORT_LIMIT     = "export_power_limit_number"

# -- Geräteintegration ---------------------------------------------------------
# Domain und Schlüssel ihrer Entitäten (unique_id `<config_entry_id>_<key>`) je Feld.
DEVICE_DOMAIN = "solakon_one"
DEVICE_KEYS = {
    CONF_ACTUAL_SENSOR:      "active_power",
    CONF_SOLAR_SENSOR:       "total_pv_power",
    CONF_SOC_SENSOR:         "battery_soc",
    CONF_TIMEOUT_COUNTDOWN:  "remote_timeout_countdown",
    CONF_ACTIVE_POWER:       "remote_active_power",
    CONF_DISCHARGE_CURRENT:  "battery_max_discharge_current",
    CONF_TIMEOUT_SET:        "remote_timeout_set",
    CONF_MODE_SELECT:        "remote_control_mode",
    CONF_EXPORT_LIMIT:       "grid_export_power_limit",
}

PLATFORMS = ["sensor", "switch", "binary_sensor", "number", "select"]

# -- Gerätegrenze -------------------------------------------------------------
# Maximale Ein- und Ausgangsleistung des Solakon ONE laut Datenblatt. Deckelt jeden
# Sollwert.
DEVICE_MAX_POWER = 1200
# Maximaler Entladestrom in A, Grenze der Geräte-Entity.
DEVICE_MAX_CURRENT = 40
# Kleinste Abweichung in W, ab der ein Sollwert neu geschrieben wird.
WRITE_DEADBAND = 0.5

# -- Ausgangs-Stillstandserkennung --------------------------------------------
# Greift nur in der gesättigten Entladeregelung (`paths.py`, Gate SATURATED). Weicht die
# Ist-Leistung um mehr als OUTPUT_STALL_DEVIATION vom Limit ab und steht der Messwert
# dabei länger als OUTPUT_STALL_SECONDS unverändert, wird der Sollwert neu geschrieben,
# bei Fortbestand führt `coordinator.py::_handle_output_stall` in den Ruhezustand.
# Unter OUTPUT_STALL_MIN_LIMIT findet keine Prüfung statt.
OUTPUT_STALL_SECONDS = 300
OUTPUT_STALL_DEVIATION = 0.05
OUTPUT_STALL_MIN_LIMIT = 15

# -- Nullbestätigung ----------------------------------------------------------
# Eine Meldung des Ist-Sensors belegt die Nullung erst ab OUTPUT_ZERO_REACTION Sekunden nach
# dem Schreibbefehl (Reaktionszeit des Geräts). Gewartet wird höchstens bis dahin plus das
# gemessene Meldeintervall des Ist-Sensors, gedeckelt auf OUTPUT_REPORT_INTERVAL_MAX.
OUTPUT_ZERO_REACTION = 5.0
OUTPUT_REPORT_INTERVAL_MAX = 30.0

# -- Tarif-Einheitenplausibilität ---------------------------------------------
# Die Preisschwellen sind ct/kWh. Liegt der Preis im Fenster
# [0, TARIFF_UNIT_SUSPECT_PRICE) bei einer Günstig-Schwelle ab
# TARIFF_UNIT_SUSPECT_THRESHOLD und hält das länger als
# TARIFF_UNIT_SUSPECT_SECONDS an, liefert der Sensor vermutlich EUR/kWh.
# Gemeldet wird nur, umgerechnet nichts.
TARIFF_UNIT_SUSPECT_PRICE = 1.0
TARIFF_UNIT_SUSPECT_THRESHOLD = 3.0
TARIFF_UNIT_SUSPECT_SECONDS = 21600

# -- Betriebszustände ---------------------------------------------------------
# Zusammengefasster Zustand der Instanz, abgeleitet aus den Zustandsflags, nicht aus
# dem zuletzt ausgeführten Fall. Die Schlüssel müssen mit den Übersetzungen
# (translations) übereinstimmen; die Auswertungsfolge steht in `display.update_state`.
OPERATING_STATES = [
    "disabled",
    "discharge_pause",
    "blocked",
    "target_charging",
    "exporting",
    "tariff_charging",
    "ac_charging",
    "discharge_locked",
    "night_off",
    "battery_supply",
    "safety_stop",
    "pv_direct",
]

# Zustände des Sensors active_fall: Fall-Schlüssel des Regelzyklus kleingeschrieben,
# weil HA in Übersetzungsschlüsseln nur [a-z0-9-_] erlaubt. Reihenfolge der Falltabelle in der README,
# nicht die Prüfreihenfolge von `zones.decide`.
FALL_KEYS = [
    "0a", "0b",
    "a", "b", "c", "d", "e", "f",
    "g", "h", "i",
    "gt", "ht", "tm",
    "ze", "gn", "hn", "zb",
    "pv",
]

# Modus-Schlüssel des Betriebsmodus-Sensors.
MODE_KEYS = [
    "waiting",
    "disabled",
    "discharge",
    "ac_charge",
    "disabled_regulation_off",
    "rest_discharge",
    "unknown",
]

# Art der Lade-Session einer Instanz; höchstens eine zugleich. Zustände des Sensors charge_session.
SESSION_NONE   = "none"
SESSION_AC     = "ac_charge"
SESSION_TARIFF = "tariff_charge"
SESSION_GRID   = "grid_charge"
CHARGE_SESSIONS = [SESSION_NONE, SESSION_AC, SESSION_TARIFF, SESSION_GRID]
# Speicherschlüssel der Art der Lade-Session in den Settings einer Instanz.
CHARGE_SESSION_KEY = "charge_session"

# Regelzustände laut `zones.control_state`: Surplus, eine Art der Lade-Session (SESSION_*),
# Zyklus, sonst PV-Betrieb.
STATE_SURPLUS = "surplus"
STATE_CYCLE   = "cycle"
STATE_PV      = "pv"

# -- Inverter Mode Values -----------------------------------------------------
MODE_DISABLED  = "0"
MODE_DISCHARGE = "1"
MODE_AC_CHARGE = "3"

# -- Settings Keys (Panel / Storage) ------------------------------------------
S_REGULATION_ENABLED = "regulation_enabled"

# Entladen über den Entlade-PI; aus: Stellwertrechnung auf Ist-Basis.
S_PI_ENABLED = "pi_enabled"
S_P_FACTOR   = "p_factor"
S_I_FACTOR   = "i_factor"
S_TOLERANCE  = "tolerance"
S_WAIT_TIME  = "wait_time"
S_STDDEV_WINDOW = "stddev_window"
S_STDDEV_TRIM_COUNT = "stddev_trim_count"

S_ZONE1_LIMIT   = "zone1_limit"
S_ZONE3_LIMIT   = "zone3_limit"
S_DISCHARGE_MAX  = "discharge_max"
S_HARD_LIMIT_Z0  = "hard_limit_z0"
S_HARD_LIMIT_Z1  = "hard_limit_z1"
# Export-Limit-Abgleich: Modus aus EXPORT_LIMIT_MODES und fester Wert für Modus `fixed`.
S_EXPORT_LIMIT_MODE  = "export_limit_mode"
S_EXPORT_LIMIT_VALUE = "export_limit_value"
EXPORT_LIMIT_OFF, EXPORT_LIMIT_FIXED, EXPORT_LIMIT_HARD = "off", "fixed", "hard_limits"
EXPORT_LIMIT_MODES = (EXPORT_LIMIT_OFF, EXPORT_LIMIT_FIXED, EXPORT_LIMIT_HARD)
S_OFFSET_1      = "offset_1"
S_OFFSET_2      = "offset_2"
S_Z1_NIGHT_ENABLED = "z1_night_enabled"
S_OFFSET_1_NIGHT   = "offset_1_night"
S_PV_RESERVE    = "pv_reserve"

S_SURPLUS_ENABLED       = "surplus_enabled"
S_SURPLUS_SOC_THRESHOLD = "surplus_soc_threshold"
S_SURPLUS_SOC_HYST      = "surplus_soc_hyst"
S_SURPLUS_PV_HYST       = "surplus_pv_hyst"
S_SURPLUS_FORECAST_ENABLED   = "surplus_forecast_enabled"
# Schwelle in kWh Tagesertrag.
S_SURPLUS_FORECAST_THRESHOLD = "surplus_forecast_threshold"
S_SURPLUS_LOCK_ENABLED = "surplus_lock_enabled"
S_SURPLUS_LOCK_SENSOR  = "surplus_lock_sensor"
S_SURPLUS_LOCK_FACTOR  = "surplus_lock_factor"

S_AC_ENABLED     = "ac_enabled"
S_AC_SOC_TARGET  = "ac_soc_target"
S_AC_POWER_LIMIT = "ac_power_limit"
S_AC_HYSTERESIS  = "ac_hysteresis"
S_AC_MIN_POWER   = "ac_min_power"
S_AC_OFFSET      = "ac_offset"

S_TARIFF_ENABLED          = "tariff_enabled"
S_TARIFF_PRICE_SENSOR     = "tariff_price_sensor"
S_TARIFF_CHEAP_THRESHOLD  = "tariff_cheap_threshold"
S_TARIFF_EXP_THRESHOLD    = "tariff_exp_threshold"
S_TARIFF_SOC_TARGET       = "tariff_soc_target"
S_TARIFF_SOC_HYST         = "tariff_soc_hyst"
S_TARIFF_POWER            = "tariff_power"
S_TARIFF_CHEAP_ENTITY     = "tariff_cheap_entity"
S_TARIFF_EXP_ENTITY       = "tariff_exp_entity"

S_PV_FORECAST_ENABLED    = "pv_forecast_enabled"
S_PV_FORECAST_SENSOR     = "pv_forecast_sensor"
# Schwelle in kWh Tagesertrag.
S_PV_FORECAST_THRESHOLD  = "pv_forecast_threshold"

# Zone-1-Nacht-Forcierung. Sensor ist zeitabhängig "heute" (S_PV_FORECAST_SENSOR
# + globaler Fallback) oder "morgen" (S_ZONE1_FORCE_SENSOR + globaler Fallback) — siehe
# effective_sensor() in feature_sensors.py.
S_ZONE1_FORCE_ENABLED   = "zone1_force_enabled"
S_ZONE1_FORCE_SENSOR    = "zone1_force_sensor"
S_ZONE1_FORCE_THRESHOLD = "zone1_force_threshold"
S_ZONE1_FORCE_MIN_SOC   = "zone1_force_min_soc"

# Nur PV-Direktnutzung: hält die Instanz in Zone 2, außer im Surplus und bei Preis ab der Teuer-Schwelle.
S_PV_ONLY_ENABLED = "pv_only_enabled"

S_NIGHT_ENABLED = "night_enabled"
# Einschaltschwelle der Nacht = PV-Ladereserve + Hysterese.
S_NIGHT_HYSTERESIS = "night_hysteresis"

# Ruhezustand in Modus '1' mit 0 W statt Modus '0'.
S_REST_IN_DISCHARGE = "rest_in_discharge"

S_PERIODIC_ENABLED  = "periodic_enabled"
S_PERIODIC_INTERVAL = "periodic_interval"

# Fernsteuerungs-Timeout T in s; der Timer-Toggle wechselt zwischen T und T − 1.
S_REMOTE_TIMEOUT = "remote_timeout"
# Timeout-Reset bei einem Countdown unter diesem Wert in s.
TIMEOUT_RESET_BELOW = 120

# Zielladen: Aufladen bis zum Ziel-SOC, danach Entladepause (Regelung aus).
S_TARGET_CHARGE_ENABLED   = "target_charge_enabled"
S_TARGET_SOC              = "target_soc"
# Aus: Hausvorrang (Ausgang auf PV − Reserve gedeckelt); an: Batterievorrang (Fall ZB).
S_TARGET_BATTERY_PRIORITY = "target_battery_priority"
S_TARGET_SOURCE_AC        = "target_source_ac"
S_TARGET_SOURCE_TARIFF    = "target_source_tariff"
# Netz-Laden mit der Netz-Ladeleistung, Fälle GN/HN.
S_TARGET_GRID_CHARGE      = "target_grid_charge"
S_TARGET_GRID_POWER       = "target_grid_power"

S_SELF_ADJUST     = "self_adjust_enabled"
S_SELF_ADJUST_TOL = "self_adjust_tolerance"

# Zonen des Dynamic Offset; ihre Settings heißen `dyn_<zone>_<teil>`.
DYN_ZONES = ("z1", "z1_night", "z2", "ac")

# Harte Grenzen (min, max) je Gruppe; None heißt offen.
POWER = (0, DEVICE_MAX_POWER)
CURRENT = (0, DEVICE_MAX_CURRENT)
PERCENT = (0, 100)
AMOUNT = (0, None)
SIGNED = (None, None)

DIST_MODES = ("equal", "soc", "capacity", "soc_switch")

# Schlüssel der Verteilung einer Netzgruppe.
DIST_MODE = "distribution_mode"
DIST_GLOBAL_MAX = "global_max_power"
DIST_SOC_SWITCH_DIVERGENCE = "soc_switch_divergence"
# Feld je Instanz in der Verteilung, gespeichert unter `capacity_key(entry_id)`.
CAPACITY_FIELD = "capacity_sensor"
CAPACITY_KEY = re.compile(rf"inst_(.+)_{CAPACITY_FIELD}")


def capacity_key(entry_id: str) -> str:
    """Schlüssel des Kapazitätssensors der Instanz `entry_id` in der Verteilung ihrer Netzgruppe."""
    return f"inst_{entry_id}_{CAPACITY_FIELD}"


class Field(NamedTuple):
    """Ein Setting: Standardwert, Typ, harte Grenzen und Anzeigebereich des Panels.

    `min` und `max` folgen aus Gerät, Einheit oder Vorzeichen; nur sie prüfen
    Speichern und Laden. `ui` ist (min, max, step) des Panelfelds.
    """

    default: Any
    kind: str                       # int | float | bool | str | enum
    min: float | None = None
    max: float | None = None
    ui: tuple[float, float, float] | None = None
    choices: tuple[str, ...] = ()


def _int(default: int, hard: tuple, lo: int, hi: int, step: int) -> Field:
    """Ganzzahl-Setting mit harten Grenzen und Anzeigebereich."""
    return Field(default, "int", *hard, (lo, hi, step))


def _float(default: float, hard: tuple, lo: float, hi: float, step: float) -> Field:
    """Kommazahl-Setting mit harten Grenzen und Anzeigebereich."""
    return Field(default, "float", *hard, (lo, hi, step))


def _bool(default: bool = False) -> Field:
    """Schalter-Setting."""
    return Field(default, "bool")


def _str() -> Field:
    """Entity-Setting, leer heißt nicht zugeordnet."""
    return Field("", "str")


def dyn_key(zone: str, part: str) -> str:
    """Settings-Schlüssel `dyn_<zone>_<part>` des Dynamic Offset."""
    return f"dyn_{zone}_{part}"


def _dyn_offset(zone: str) -> dict[str, Field]:
    """Felder eines dynamischen Offsets `dyn_<zone>_*`."""
    return {
        dyn_key(zone, "enabled"):  _bool(),
        dyn_key(zone, "min"):      _int(30, AMOUNT, 0, 500, 1),
        dyn_key(zone, "max"):      _int(250, AMOUNT, 50, 1000, 10),
        dyn_key(zone, "noise"):    _int(15, AMOUNT, 0, 100, 1),
        dyn_key(zone, "factor"):   _float(1.5, AMOUNT, 0.5, 5, 0.1),
        dyn_key(zone, "negative"): _bool(),
    }


SETTINGS_SCHEMA: dict[str, Field] = {
    S_REGULATION_ENABLED: _bool(),

    S_PI_ENABLED: _bool(True),
    S_P_FACTOR:   _float(1.3, AMOUNT, 0.1, 5, 0.1),
    S_I_FACTOR:   _float(0.05, AMOUNT, 0, 0.5, 0.01),
    S_TOLERANCE:  _int(15, AMOUNT, 0, 200, 1),
    S_WAIT_TIME:  _int(3, AMOUNT, 0, 30, 1),
    S_STDDEV_WINDOW:     _int(60, AMOUNT, 30, 300, 10),
    S_STDDEV_TRIM_COUNT: _int(0, AMOUNT, 0, 10, 1),

    S_PV_ONLY_ENABLED: _bool(),
    S_ZONE1_LIMIT:   _int(50, PERCENT, 0, 100, 1),
    S_ZONE3_LIMIT:   _int(20, PERCENT, 0, 100, 1),
    S_DISCHARGE_MAX: _int(40, CURRENT, 1, DEVICE_MAX_CURRENT, 1),
    S_HARD_LIMIT_Z0: _int(800, POWER, 100, DEVICE_MAX_POWER, 50),
    S_HARD_LIMIT_Z1: _int(800, POWER, 100, DEVICE_MAX_POWER, 50),
    S_EXPORT_LIMIT_MODE:  Field(EXPORT_LIMIT_OFF, "enum", choices=EXPORT_LIMIT_MODES),
    S_EXPORT_LIMIT_VALUE: _int(800, POWER, 100, DEVICE_MAX_POWER, 50),
    S_OFFSET_1:      _int(30, SIGNED, -200, 300, 1),
    S_OFFSET_2:      _int(10, SIGNED, -200, 300, 1),
    S_Z1_NIGHT_ENABLED: _bool(),
    S_OFFSET_1_NIGHT:   _int(30, SIGNED, -200, 300, 1),
    S_PV_RESERVE:    _int(50, AMOUNT, 0, 500, 10),

    S_SURPLUS_ENABLED:            _bool(),
    S_SURPLUS_SOC_THRESHOLD:      _int(95, PERCENT, 0, 100, 1),
    S_SURPLUS_SOC_HYST:           _int(5, PERCENT, 1, 20, 1),
    S_SURPLUS_PV_HYST:            _int(50, AMOUNT, 10, 200, 10),
    S_SURPLUS_FORECAST_ENABLED:   _bool(),
    S_SURPLUS_FORECAST_THRESHOLD: _float(15.0, AMOUNT, 0, 100, 0.5),
    S_SURPLUS_LOCK_ENABLED:       _bool(),
    S_SURPLUS_LOCK_SENSOR:        _str(),
    S_SURPLUS_LOCK_FACTOR:        _float(1.5, AMOUNT, 1.0, 3.0, 0.1),

    S_AC_ENABLED:     _bool(),
    S_AC_SOC_TARGET:  _int(90, PERCENT, 0, 100, 1),
    S_AC_POWER_LIMIT: _int(800, POWER, 100, DEVICE_MAX_POWER, 50),
    S_AC_HYSTERESIS:  _int(50, AMOUNT, 10, 500, 10),
    S_AC_MIN_POWER:   _int(50, POWER, 0, 300, 10),
    S_AC_OFFSET:      _int(-50, SIGNED, -500, 200, 5),

    S_TARIFF_ENABLED:         _bool(),
    S_TARIFF_PRICE_SENSOR:    _str(),
    S_TARIFF_CHEAP_THRESHOLD: _float(10.0, SIGNED, 0, 100, 0.5),
    S_TARIFF_EXP_THRESHOLD:   _float(25.0, SIGNED, 0, 100, 0.5),
    S_TARIFF_SOC_TARGET:      _int(90, PERCENT, 0, 100, 1),
    S_TARIFF_SOC_HYST:        _int(3, PERCENT, 0, 20, 1),
    S_TARIFF_POWER:           _int(800, POWER, 100, DEVICE_MAX_POWER, 50),
    S_TARIFF_CHEAP_ENTITY:    _str(),
    S_TARIFF_EXP_ENTITY:      _str(),

    S_PV_FORECAST_ENABLED:   _bool(),
    S_PV_FORECAST_SENSOR:    _str(),
    S_PV_FORECAST_THRESHOLD: _float(15.0, AMOUNT, 0, 50, 0.5),

    S_ZONE1_FORCE_ENABLED:   _bool(),
    S_ZONE1_FORCE_SENSOR:    _str(),
    S_ZONE1_FORCE_THRESHOLD: _float(15.0, AMOUNT, 0, 50, 0.5),
    S_ZONE1_FORCE_MIN_SOC:   _int(20, PERCENT, 0, 100, 1),

    S_NIGHT_ENABLED:     _bool(),
    S_NIGHT_HYSTERESIS:  _int(0, AMOUNT, 0, 500, 10),
    S_REST_IN_DISCHARGE: _bool(),

    S_PERIODIC_ENABLED:  _bool(),
    S_PERIODIC_INTERVAL: _int(10, (5, None), 5, 300, 5),

    S_REMOTE_TIMEOUT: _int(3599, (300, 3599), 300, 3599, 1),

    S_TARGET_CHARGE_ENABLED:   _bool(),
    S_TARGET_SOC:              _int(70, PERCENT, 10, 100, 1),
    S_TARGET_BATTERY_PRIORITY: _bool(),
    S_TARGET_SOURCE_AC:        _bool(True),
    S_TARGET_SOURCE_TARIFF:    _bool(True),
    S_TARGET_GRID_CHARGE:      _bool(),
    S_TARGET_GRID_POWER:       _int(800, POWER, 100, DEVICE_MAX_POWER, 50),

    S_SELF_ADJUST:     _bool(),
    S_SELF_ADJUST_TOL: _int(2, AMOUNT, 1, 50, 1),

    **{key: field for zone in DYN_ZONES for key, field in _dyn_offset(zone).items()},
}
SETTINGS_DEFAULTS: dict = {key: field.default for key, field in SETTINGS_SCHEMA.items()}

DIST_SCHEMA: dict[str, Field] = {
    DIST_GLOBAL_MAX: _int(800, AMOUNT, 0, 9600, 10),
    DIST_MODE:       Field("equal", "enum", choices=DIST_MODES),
    # Divergenz-Schwelle (Prozentpunkte) für Modus `soc_switch`: exklusiv
    # aktive Instanz gibt ab, sobald ihr SOC seit Aktivierung um diesen Wert
    # gefallen ist — Rotation an die Instanz mit dem höchsten verbleibenden SOC.
    DIST_SOC_SWITCH_DIVERGENCE: _int(5, PERCENT, 1, 50, 1),
    # Instanzübergreifende Sensor-Vorgaben — jede Instanz kann
    # diese optional lokal überschreiben (S_PV_FORECAST_SENSOR, S_ZONE1_FORCE_SENSOR,
    # S_SURPLUS_LOCK_SENSOR, S_TARIFF_PRICE_SENSOR, S_TARIFF_CHEAP_ENTITY,
    # S_TARIFF_EXP_ENTITY); lokal gewinnt, sonst greift dieser globale Wert. Nur bei
    # >1 Instanz im Panel sichtbar, siehe feature_sensors.py effective_sensor().
    "global_pv_forecast_today_sensor":    _str(),
    "global_pv_forecast_tomorrow_sensor": _str(),
    "global_surplus_lock_sensor":         _str(),
    "global_tariff_price_sensor":         _str(),
    "global_tariff_cheap_entity":         _str(),
    "global_tariff_exp_entity":           _str(),
}
DIST_DEFAULTS: dict = {key: field.default for key, field in DIST_SCHEMA.items()}
# Werte je Instanz in der Verteilung: Muster der Schlüssel und ihr Feld.
CAPACITY_SCHEMA = _str()
DIST_INST_FIELDS = (CAPACITY_KEY, CAPACITY_SCHEMA)
