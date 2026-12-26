"""Settings-Schema: Prüfung beim Speichern, Rücksetzen beim Laden, WebSocket-Antworten."""
from __future__ import annotations

import asyncio
import importlib
import json

import pytest

from tests import harness as h

schema = importlib.import_module(h.PKG + ".schema")
const = h.const
C = h.const
S = C.SETTINGS_SCHEMA
DIST = (C.DIST_SCHEMA, C.DIST_INST_FIELDS)


@pytest.mark.parametrize("key, value, reason", [
    (C.S_HARD_LIMIT_Z0, 0, None),
    (C.S_HARD_LIMIT_Z0, 50, None),
    (C.S_HARD_LIMIT_Z0, 1200, None),
    (C.S_HARD_LIMIT_Z0, 1201, "range"),
    (C.S_HARD_LIMIT_Z0, -1, "range"),
    (C.S_HARD_LIMIT_Z0, 810, None),
    (C.S_DISCHARGE_MAX, 40, None),
    (C.S_DISCHARGE_MAX, 41, "range"),
    (C.S_ZONE1_LIMIT, 101, "range"),
    (C.S_SURPLUS_PV_HYST, 0, None),
    (C.S_SURPLUS_PV_HYST, 5000, None),
    (C.S_SURPLUS_PV_HYST, -10, "range"),
    (C.S_PERIODIC_INTERVAL, 5, None),
    (C.S_PERIODIC_INTERVAL, 3, "range"),
    (C.S_PERIODIC_INTERVAL, 0, "range"),
    (C.S_OFFSET_1, -10000, None),
    (C.S_TARIFF_CHEAP_THRESHOLD, -5.0, None),
    (C.S_P_FACTOR, -0.1, "range"),
    (C.S_ZONE1_LIMIT, 50.0, None),
    (C.S_ZONE1_LIMIT, 50.5, "integer"),
    (C.S_P_FACTOR, 1.35, None),
    (C.S_P_FACTOR, 2, None),
    (C.S_P_FACTOR, None, "type"),
    (C.S_TOLERANCE, "15", "type"),
    (C.S_TOLERANCE, True, "type"),
    (C.S_AC_OFFSET, -501, None),
    (C.S_SURPLUS_ENABLED, True, None),
    (C.S_SURPLUS_ENABLED, 1, "type"),
    (C.S_TARIFF_PRICE_SENSOR, "sensor.preis", None),
    (C.S_TARIFF_PRICE_SENSOR, None, "type"),
    (C.S_EXPORT_LIMIT_MODE, C.EXPORT_LIMIT_OFF, None),
    (C.S_EXPORT_LIMIT_MODE, C.EXPORT_LIMIT_FIXED, None),
    (C.S_EXPORT_LIMIT_MODE, C.EXPORT_LIMIT_HARD, None),
    (C.S_EXPORT_LIMIT_MODE, "aus", "type"),
    (C.S_EXPORT_LIMIT_MODE, 1, "type"),
    (C.S_EXPORT_LIMIT_VALUE, 0, None),
    (C.S_EXPORT_LIMIT_VALUE, 1200, None),
    (C.S_EXPORT_LIMIT_VALUE, -1, "range"),
    (C.S_EXPORT_LIMIT_VALUE, 1201, "range"),
    (C.S_REMOTE_TIMEOUT, 299, "range"),
    (C.S_REMOTE_TIMEOUT, 300, None),
    (C.S_REMOTE_TIMEOUT, 3599, None),
    (C.S_REMOTE_TIMEOUT, 3600, "range"),
    ("gibt_es_nicht", 1, "unknown"),
])
def test_check_settings(key, value, reason):
    findings = schema.check({key: value}, S)
    assert [f["reason"] for f in findings] == ([reason] if reason else [])
    if reason == "range":
        assert (findings[0]["min"], findings[0]["max"]) == (S[key].min, S[key].max)


@pytest.mark.parametrize("key, value, reason", [
    ("distribution_mode", "soc_switch", None),
    ("distribution_mode", "weighted", "type"),
    ("global_max_power", 20000, None),
    ("global_max_power", -1, "range"),
    ("soc_switch_divergence", 0, None),
    ("soc_switch_divergence", 101, "range"),
    ("inst_entry_a_capacity_sensor", "sensor.a_capacity", None),
    ("inst_entry_a_capacity_sensor", 5, "type"),
    ("inst_entry_a_soc_sensor", "sensor.a_soc", "unknown"),
])
def test_check_dist(key, value, reason):
    assert [f["reason"] for f in schema.check({key: value}, *DIST)] == ([reason] if reason else [])


def test_standardwerte_im_bereich():
    for s in (S, C.DIST_SCHEMA):
        assert schema.check({k: f.default for k, f in s.items()}, s) == []


def test_sanitize_setzt_standard_und_behaelt_fremde_schluessel():
    stored = {C.S_TARIFF_POWER: 2000, C.S_TOLERANCE: 20, "cycle_active": True}
    clean, reset = schema.sanitize(stored, S)
    assert clean == {C.S_TARIFF_POWER: 800, C.S_TOLERANCE: 20, "cycle_active": True}
    assert reset == [(C.S_TARIFF_POWER, 2000, 800)]
    assert stored[C.S_TARIFF_POWER] == 2000


def test_sanitize_schneidet_kommazahl_in_ganzzahlfeld_ab():
    clean, reset = schema.sanitize({C.S_HARD_LIMIT_Z0: 805.7, C.S_HARD_LIMIT_Z1: 1500.5}, S)
    assert clean == {C.S_HARD_LIMIT_Z0: 805, C.S_HARD_LIMIT_Z1: 800}
    assert reset == [(C.S_HARD_LIMIT_Z1, 1500.5, 800)]


def _coord(hass, stored=None):
    """Coordinator mit Gruppenspeicher ohne HA-Store, falls keiner liegt."""
    if h.group_store_mod.store_for(hass) is None:
        h.install_groups(hass)
    return h.make_coord(hass, stored=stored)


def test_laden_setzt_zurueck_meldet_und_speichert():
    hass = h.FakeHass("de")
    coord = _coord(hass, {C.S_AC_POWER_LIMIT: 1500, C.S_ZONE1_LIMIT: 60, "cycle_active": True})
    asyncio.run(coord.async_setup())
    assert coord.settings[C.S_AC_POWER_LIMIT] == 800
    assert coord.settings[C.S_ZONE1_LIMIT] == 60
    assert coord.cycle_active is True
    kinds = [e[0] for e in hass.events]
    assert kinds.count("notify") == 1 and kinds.count("store_save") == 1
    notify = next(e for e in hass.events if e[0] == "notify")
    assert notify[1] == f"{C.DOMAIN}_settings_reset_entry_a"
    assert "ac_power_limit (1500 → 800)" in notify[3]


def test_laden_meldet_unbekannte_art_der_lade_session():
    hass = h.FakeHass("de")
    coord = _coord(hass, {C.S_ZONE1_LIMIT: 60, "cycle_active": True, "charge_session": "solar_charge"})
    asyncio.run(coord.async_setup())
    assert coord.charge_session == "none" and coord.cycle_active is True
    notify = [e for e in hass.events if e[0] == "notify"]
    assert [n[1] for n in notify] == [f"{C.DOMAIN}_settings_reset_entry_a"]
    assert "charge_session ('solar_charge' → 'none')" in notify[0][3]
    saved = next(e for e in hass.events if e[0] == "store_save")
    assert h.stored(hass, f"{C.DOMAIN}_entry_a")["charge_session"] == "none", saved


def test_laden_uebernimmt_gueltige_art_der_lade_session_ohne_meldung():
    hass = h.FakeHass("de")
    coord = _coord(hass, {"charge_session": "tariff_charge"})
    asyncio.run(coord.async_setup())
    assert coord.charge_session == "tariff_charge"
    assert [e for e in hass.events if e[0] in ("notify", "store_save")] == []


def test_laden_ohne_befund_ohne_meldung():
    hass = h.FakeHass("de")
    coord = _coord(hass, {C.S_ZONE1_LIMIT: 60})
    asyncio.run(coord.async_setup())
    assert [e for e in hass.events if e[0] in ("notify", "store_save")] == []


def test_speichern_weist_ganze_menge_ab():
    hass = h.FakeHass("de")
    coord = _coord(hass, {C.S_REGULATION_ENABLED: True})
    asyncio.run(coord.async_setup())
    before = dict(coord.settings)
    hass.events = []
    changes = {C.S_REGULATION_ENABLED: False, C.S_ZONE1_LIMIT: 60, C.S_HARD_LIMIT_Z0: 5000}
    with pytest.raises(schema.InvalidSettings) as err:
        asyncio.run(coord.async_update_settings(changes))
    assert err.value.findings == [{"key": C.S_HARD_LIMIT_Z0, "reason": "range", "min": 0, "max": 1200}]
    assert coord.settings == before
    assert hass.events == []


def _ws(handler, hass, **msg):
    return asyncio.run(h.ws_call(handler, hass, **msg))


def test_ws_save_config_antwortet_mit_befunden():
    hass = h.FakeHass("de")
    coord = _coord(hass)
    asyncio.run(coord.async_setup())
    sent = _ws(h.integration._ws_save_config, hass, entry_id="entry_a", changes={"x": 1})
    assert sent[0][:3] == ("error", 1, "invalid_settings")
    assert json.loads(sent[0][3]) == [{"key": "x", "reason": "unknown", "min": None, "max": None}]


def test_ws_save_config_liefert_gekoppelte_settings():
    hass = h.FakeHass("de")
    coord = _coord(hass)
    asyncio.run(coord.async_setup())
    sent = _ws(h.integration._ws_save_config, hass, entry_id="entry_a", changes={C.S_TARGET_CHARGE_ENABLED: True})
    settings = sent[0][2]["settings"]
    assert settings[C.S_TARGET_CHARGE_ENABLED] and settings[C.S_REGULATION_ENABLED]
    assert settings == coord.settings


def test_ws_save_distribution_config_unbekannte_gruppe():
    hass = h.FakeHass("de")
    h.install_groups(hass, dist_store=h.migrations_mod.SolakonDistStore(hass, 2, "dist"))
    hass.config_entries.entries.append(h.FakeEntry("entry_a", h.entry_data("a")))
    sent = _ws(h.integration._ws_save_distribution_config, hass,
               grid_sensor="sensor.fremd", distribution={"distribution_mode": "equal"})
    assert sent[0][:3] == ("error", 1, "unknown_group")
    assert "dist" not in hass.storage


def test_ws_save_distribution_config_weist_ab():
    hass = h.FakeHass("de")
    h.install_groups(hass, dist_store=h.migrations_mod.SolakonDistStore(hass, 2, "dist"))
    hass.config_entries.entries.append(h.FakeEntry("entry_a", h.entry_data("a")))
    sent = _ws(h.integration._ws_save_distribution_config, hass,
               grid_sensor="sensor.grid", distribution={"distribution_mode": "weighted"})
    assert sent[0][:3] == ("error", 1, "invalid_settings")
    assert "dist" not in hass.storage


def test_verteilung_beim_laden_zurueckgesetzt():
    hass = h.FakeHass("en")
    store = h.install_groups(hass, dist_store=h.migrations_mod.SolakonDistStore(hass, 2, "dist"))
    stored = {"sensor.grid": {"global_max_power": -5, "inst_entry_a_capacity_sensor": "sensor.a"},
              "sensor.other": {"global_max_power": 1000}}
    groups = store._sanitize_dist(stored)
    assert groups["sensor.grid"] == {"global_max_power": 800, "inst_entry_a_capacity_sensor": "sensor.a"}
    assert groups["sensor.other"] == stored["sensor.other"]
    notify = [e for e in hass.events if e[0] == "notify"]
    assert [n[1] for n in notify] == [f"{C.DOMAIN}_dist_reset_sensor.grid"]
    assert "distribution sensor.grid" in notify[0][2]
    assert [e[0] for e in hass.events].count("store_delay_save") == 1


def test_get_schema_liefert_jeden_schluessel():
    sent = _ws(h.integration._ws_get_schema, h.FakeHass("de"))
    result = sent[0][2]
    assert set(result["settings"]) == set(C.SETTINGS_DEFAULTS)
    assert set(result["distribution"]) == set(C.DIST_DEFAULTS)
    assert result["settings"][C.S_HARD_LIMIT_Z0]["max"] == 1200
    assert list(result["settings"][C.S_HARD_LIMIT_Z0]["ui"]) == [100, 1200, 50]
    readings = importlib.import_module(h.PKG + ".readings")
    assert list(result["numeric_domains"]) == list(readings.NUMERIC_DOMAINS)


@pytest.mark.parametrize("schema_name", ["SETTINGS_SCHEMA", "DIST_SCHEMA"])
def test_anzeigebereich_innerhalb_der_harten_grenzen(schema_name):
    """Das Panel bietet keinen Wert an, den das Speichern abweist."""
    raus = []
    for key, f in getattr(C, schema_name).items():
        if not f.ui:
            continue
        lo, hi, _ = f.ui
        if (f.min is not None and lo < f.min) or (f.max is not None and hi > f.max):
            raus.append((key, f.ui, (f.min, f.max)))
    assert raus == []


_SOC = dict(zone1_limit=50, zone3_limit=20, surplus_enabled=False, surplus_threshold=90,
            zone1_force_enabled=False, zone1_force_min_soc=30)


@pytest.mark.parametrize("kw, erwartet", [
    ({}, None),
    (dict(zone1_limit=20), "err_soc_zone1_zone3"),
    (dict(zone1_limit=21), None),
    (dict(surplus_enabled=True, surplus_threshold=50), "err_soc_surplus_zone1"),
    (dict(surplus_enabled=True, surplus_threshold=51), None),
    (dict(surplus_threshold=50), None),
    (dict(zone1_force_enabled=True, zone1_force_min_soc=20), "err_soc_zone1_force"),
    (dict(zone1_force_enabled=True, zone1_force_min_soc=50), "err_soc_zone1_force"),
    (dict(zone1_force_enabled=True, zone1_force_min_soc=21), None),
    (dict(zone1_force_enabled=True, zone1_force_min_soc=49), None),
    (dict(zone1_limit=20, surplus_enabled=True, surplus_threshold=10), "err_soc_zone1_zone3"),
])
def test_soc_conflict(kw, erwartet):
    settings = {**C.SETTINGS_DEFAULTS}
    cs = schema.cycle_settings(settings)._replace(**{**_SOC, **kw})
    assert schema.soc_conflict(cs) == erwartet


# ── Kopplung Zielladen und Regelung ──────────────────────────────────────────

R, T, N = "regulation_enabled", "target_charge_enabled", "target_grid_charge"


@pytest.mark.parametrize("before, changes, after", [
    # Zielladen an → Regelung an
    ({R: False, T: False}, {T: True}, {T: True, R: True}),
    # Zielladen aus → Regelung an, Netz-Laden aus, auch während des Aufladens
    ({R: False, T: True}, {T: False}, {T: False, R: True, N: False}),
    ({R: True, T: True}, {T: False}, {T: False, R: True, N: False}),
    # Regelung an in der Entladepause → Zielladen aus, Netz-Laden aus
    ({R: False, T: True}, {R: True}, {R: True, T: False, N: False}),
    # Regelung erneut an während des Aufladens: Zielladen bleibt an
    ({R: True, T: True}, {R: True}, {R: True}),
    # Regelung aus während des Aufladens: vorgezogene Entladepause, keine Kopplung
    ({R: True, T: True}, {R: False}, {R: False}),
    # Vollständige Settings ohne Wechsel: keine Kopplung
    ({R: False, T: True}, {R: False, T: True}, {R: False, T: True}),
    # ohne Zielladen: Regelung schalten bleibt einfach
    ({R: False, T: False}, {R: True}, {R: True}),
    # Ziel-SOC ändern koppelt nicht, auch nicht in der Entladepause
    ({R: False, T: True}, {"target_soc": 100}, {"target_soc": 100}),
    ({R: True, T: True}, {"target_soc": 50}, {"target_soc": 50}),
])
def test_kopplung_einmal_aus_dem_alten_stand(before, changes, after):
    settings = {**const.SETTINGS_DEFAULTS, **before}
    assert schema.couple_target(settings, changes) == after


def test_zustandsflags_nicht_in_den_settings():
    hass = h.FakeHass("de")
    h.install_groups(hass)
    coord = h.make_coord(hass, stored={"cycle_active": True, C.CHARGE_SESSION_KEY: C.SESSION_AC})
    asyncio.run(coord.async_setup())
    assert coord.cycle_active and coord.charge_session == C.SESSION_AC
    assert "cycle_active" not in coord.settings and C.CHARGE_SESSION_KEY not in coord.settings
    sent = _ws(h.integration._ws_get_config, hass, entry_id="entry_a")
    assert "cycle_active" not in sent[0][2]


@pytest.mark.parametrize("changes", [{T: False}, {R: True}, {R: False}, {T: True}])
def test_zielladen_laesst_nur_pv_direktnutzung_stehen(changes):
    settings = {**h.const.SETTINGS_DEFAULTS, R: False, T: True, h.const.S_PV_ONLY_ENABLED: True}
    assert h.const.S_PV_ONLY_ENABLED not in schema.couple_target(settings, changes)
