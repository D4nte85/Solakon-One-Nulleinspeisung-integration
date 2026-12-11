"""Speichermigrationen: Kapazitätssensor in die Verteilung (2.2), Lade-Flags zur Lade-Session (2.3), Modus des Export-Limit-Abgleichs (2.4), Binärsensoren (Entry 1.2)."""
from __future__ import annotations

import asyncio
import importlib

from tests import harness as h

mig = importlib.import_module(h.PKG + ".migrations")
DOMAIN = h.const.DOMAIN
DIST_KEY = f"{DOMAIN}_distribution"
CAP_KEY = "inst_entry_a_capacity_sensor"


def _setup(dist=None, export_limit=False):
    """Hass mit einem Eintrag `entry_a` am Netzsensor `sensor.grid` und geladenem Verteilungsspeicher;
    mit `export_limit` ist eine Export-Limit-Entität zugeordnet.
    """
    hass = h.FakeHass("de")
    hass.config_entries.entries = [h.FakeEntry("entry_a", h.entry_data("a", export_limit=export_limit))]
    if dist is not None:
        h.put_store(hass, DIST_KEY, dist)
    asyncio.run(h.group_store_mod.async_load(hass))
    return hass, mig.SolakonSettingsStore(hass, "entry_a")


def _migrate(store, major, minor, data):
    return asyncio.run(store._async_migrate_func(major, minor, dict(data)))


def test_kapazitaetssensor_wandert_in_die_verteilung():
    hass, store = _setup()
    out = _migrate(store, 2, 1, {"zone1_limit": 50, mig.OLD_CAPACITY_SENSOR: "sensor.cap_a"})
    assert out == {"zone1_limit": 50, "charge_session": "none"}
    assert h.stored(hass, DIST_KEY)["sensor.grid"][CAP_KEY] == "sensor.cap_a"


def test_vorhandener_sensor_in_der_verteilung_bleibt():
    hass, store = _setup({"sensor.grid": {CAP_KEY: "sensor.neu"}})
    out = _migrate(store, 2, 1, {mig.OLD_CAPACITY_SENSOR: "sensor.alt"})
    assert mig.OLD_CAPACITY_SENSOR not in out
    assert h.stored(hass, DIST_KEY)["sensor.grid"][CAP_KEY] == "sensor.neu"


def test_leerer_altschluessel_wird_nur_entfernt():
    hass, store = _setup()
    out = _migrate(store, 2, 1, {mig.OLD_CAPACITY_SENSOR: ""})
    assert out == {"charge_session": "none"}
    assert DIST_KEY not in hass.storage


def test_version_1_durchlaeuft_beide_schritte():
    hass, store = _setup()
    out = _migrate(store, 1, 1, {"hard_limit": 650, mig.OLD_CAPACITY_SENSOR: "sensor.cap_a"})
    assert out == {"hard_limit_z0": 650, "hard_limit_z1": 650, "charge_session": "none"}
    assert h.stored(hass, DIST_KEY)["sensor.grid"][CAP_KEY] == "sensor.cap_a"


def test_neuere_nebenversion_bleibt_unveraendert():
    _, store = _setup()
    data = {"zone1_limit": 50, mig.OLD_CAPACITY_SENSOR: "sensor.cap_a", "ac_charge_active": True}
    assert _migrate(store, 2, 5, data) == data


def test_ohne_gruppenspeicher_bricht_die_migration_ab():
    """Der Schritt 2.1 → 2.2 wird nicht still übersprungen: HA höbe die Version sonst trotzdem an."""
    hass = h.FakeHass("de")
    store = mig.SolakonSettingsStore(hass, "entry_a")
    try:
        _migrate(store, 2, 1, {mig.OLD_CAPACITY_SENSOR: "sensor.cap_a"})
    except RuntimeError as err:
        assert "Gruppenspeicher" in str(err)
    else:
        raise AssertionError("Migration ohne Gruppenspeicher lief durch")


def test_ohne_alten_kapazitaetssensor_braucht_die_migration_keinen_gruppenspeicher():
    hass = h.FakeHass("de")
    store = mig.SolakonSettingsStore(hass, "entry_a")
    assert _migrate(store, 2, 1, {"zone1_limit": 50}) == {"zone1_limit": 50, "charge_session": "none"}


def test_ein_lade_flag_wird_zur_art():
    _, store = _setup()
    out = _migrate(store, 2, 2, {"cycle_active": True, "ac_charge_active": False,
                                 "tariff_charge_active": True, "grid_charge_active": False})
    assert out == {"cycle_active": True, "charge_session": "tariff_charge"}


def test_mehrere_lade_flags_ergeben_keine_session():
    _, store = _setup()
    out = _migrate(store, 2, 2, {"ac_charge_active": True, "tariff_charge_active": True})
    assert out == {"charge_session": "none"}


def test_mit_export_limit_entitaet_wird_der_modus_hard_limits():
    _, store = _setup(export_limit=True)
    assert _migrate(store, 2, 3, {"zone1_limit": 50}) == {"zone1_limit": 50, "export_limit_mode": "hard_limits"}


def test_ohne_export_limit_entitaet_bleibt_der_modus_offen():
    _, store = _setup(export_limit=False)
    assert _migrate(store, 2, 3, {"zone1_limit": 50}) == {"zone1_limit": 50}


def test_vorhandener_modus_des_export_limit_abgleichs_bleibt():
    """F6 aus Review 16: Ein schon gespeicherter Modus (etwa nach Downgrade und erneutem Update) bleibt."""
    _, store = _setup(export_limit=True)
    assert _migrate(store, 2, 3, {"export_limit_mode": "fixed"}) == {"export_limit_mode": "fixed"}


def test_ohne_eintrag_bleibt_der_modus_offen():
    hass, store = _setup(export_limit=True)
    hass.config_entries.entries = []
    assert _migrate(store, 2, 3, {"zone1_limit": 50}) == {"zone1_limit": 50}


def test_entry_migration_entfernt_die_binaersensoren_der_lade_flags():
    hass = h.FakeHass("de")
    entry = h.FakeEntry("entry_a", h.entry_data("a"))
    entry.version, entry.minor_version = 1, 1
    hass.config_entries.entries = [entry]
    reg = h.ha_stubs.entity_registry_get(hass)
    for key in ("ac_charge_active", "tariff_charge_active", "grid_charge_active", "cycle_active"):
        reg.entities[f"binary_sensor.a_{key}"] = ("binary_sensor", DOMAIN, f"entry_a_{key}")
    assert asyncio.run(mig.async_migrate_entry(hass, entry)) is True
    assert list(reg.entities) == ["binary_sensor.a_cycle_active"]
    assert entry.minor_version == 3
    assert asyncio.run(mig.async_migrate_entry(hass, entry)) is True
    assert list(reg.entities) == ["binary_sensor.a_cycle_active"]


def test_entry_migration_nacht_forcierung_neue_unique_id_gleiche_entity_id():
    hass = h.FakeHass("de")
    entry = h.FakeEntry("entry_a", h.entry_data("a"))
    entry.version, entry.minor_version = 1, 2
    hass.config_entries.entries = [entry]
    reg = h.ha_stubs.entity_registry_get(hass)
    eid = "binary_sensor.a_pv_vorhersage_zone_1_nacht_forcierung_aktiv"
    reg.entities[eid] = ("binary_sensor", DOMAIN, "entry_a_zone1_forced")
    assert asyncio.run(mig.async_migrate_entry(hass, entry)) is True
    assert reg.entities == {eid: ("binary_sensor", DOMAIN, "entry_a_forecast_zone1_forced")}
    assert reg.async_get_entity_id("binary_sensor", DOMAIN, "entry_a_zone1_forced") is None
    assert entry.minor_version == 3


def test_direktes_speichern_ueberholt_den_ausstehenden_auftrag():
    hass, store = _setup()
    store.async_delay_save(lambda: {"stand": "alt"}, 5)
    asyncio.run(store.async_save({"stand": "neu"}))
    asyncio.run(store.async_write_pending())
    assert h.stored(hass, f"{DOMAIN}_entry_a") == {"stand": "neu"}


def test_loeschen_verwirft_den_ausstehenden_auftrag():
    hass, store = _setup()
    store.async_delay_save(lambda: {"stand": "alt"}, 5)
    asyncio.run(store.async_remove())
    asyncio.run(store.async_write_pending())
    assert f"{DOMAIN}_entry_a" not in hass.storage
