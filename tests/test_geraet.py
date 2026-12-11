"""Geräteseite der Attrappe gegen die Tabelle aus `geraet.py`."""
from __future__ import annotations

import asyncio

import pytest

from tests import geraet, harness as h

C = h.const


def _hass():
    hass = h.FakeHass("de")
    data = h.entry_data("a")
    geraet.registrieren(hass, data)
    for eid in data.values():
        if "." in eid:
            hass.states.set(eid, "1" if eid.startswith("select.") else 0)
    return hass, data


def _set(hass, eid, value, blocking=False):
    domain, service, key = ("select", "select_option", "option") if eid.startswith("select.") else ("number", "set_value", "value")
    asyncio.run(hass.services.async_call(domain, service, {"entity_id": eid, key: value}, blocking=blocking))
    return hass.states.get(eid)


def test_geraete_schluessel():
    assert {k: e.key for k, e in geraet.ENTITIES.items()} == C.DEVICE_KEYS


def test_attribute_an_zustaenden():
    hass, data = _hass()
    leistung = hass.states.get(data[C.CONF_ACTIVE_POWER]).attributes
    assert (leistung["min"], leistung["max"], leistung["step"]) == (-1200, 1200, 10)
    assert hass.states.get(data[C.CONF_MODE_SELECT]).attributes["options"] == ["0", "1", "3"]
    assert hass.states.get(data[C.CONF_SOC_SENSOR]).attributes["unit_of_measurement"] == "%"


def test_ausserhalb_min_max_ohne_wirkung():
    hass, data = _hass()
    assert _set(hass, data[C.CONF_DISCHARGE_CURRENT], 41).state == "0"
    assert _set(hass, data[C.CONF_TIMEOUT_SET], 65536).state == "0"


def test_ausserhalb_min_max_blockierend_abgewiesen():
    hass, data = _hass()
    with pytest.raises(h.ServiceValidationError):
        _set(hass, data[C.CONF_DISCHARGE_CURRENT], 41, blocking=True)
    assert hass.states.get(data[C.CONF_DISCHARGE_CURRENT]).state == "0"


def test_grenzen_aus_den_attributen_am_zustand():
    """Wie HA prüft der Dienst gegen `min`/`max` der Entität, auch wenn ein Szenario sie überschreibt."""
    hass, data = _hass()
    eid = data[C.CONF_DISCHARGE_CURRENT]
    hass.states.set(eid, 0, {**hass.states.get(eid).attributes, "max": 20})
    assert _set(hass, eid, 30).state == "0"
    assert _set(hass, eid, 20).state == "20"


def test_ganzzahl_ohne_step_rundung():
    hass, data = _hass()
    assert _set(hass, data[C.CONF_TIMEOUT_SET], 3599).state == "3599"
    assert _set(hass, data[C.CONF_ACTIVE_POWER], 743.9).state == "743"


def test_unbekannte_option_ohne_wirkung():
    hass, data = _hass()
    assert _set(hass, data[C.CONF_MODE_SELECT], "2").state == "1"
    assert _set(hass, data[C.CONF_MODE_SELECT], "3").state == "3"


def test_unbekannte_option_blockierend_abgewiesen():
    hass, data = _hass()
    with pytest.raises(h.ServiceValidationError):
        _set(hass, data[C.CONF_MODE_SELECT], "2", blocking=True)
    assert hass.states.get(data[C.CONF_MODE_SELECT]).state == "1"


@pytest.mark.parametrize("zustand", ["unavailable", None])
def test_nicht_verfuegbare_entitaet_wird_uebersprungen(zustand):
    """Wie HA: Der Dienst überspringt eine nicht verfügbare oder fehlende Entität ohne Fehler, auch blockierend."""
    hass, data = _hass()
    eid = data[C.CONF_ACTIVE_POWER]
    hass.states.set(eid, zustand)
    assert _set(hass, eid, 300, blocking=True) == hass.states.get(eid)
    assert (hass.states.get(eid).state if hass.states.get(eid) else None) == zustand


def test_geraetegrenzen_der_integration_wie_geraeteseite():
    """DEVICE_MAX_CURRENT und DEVICE_MAX_POWER folgen den Grenzen der Geräte-Entitäten."""
    assert C.DEVICE_MAX_CURRENT == geraet.ENTITIES[C.CONF_DISCHARGE_CURRENT].max
    assert C.DEVICE_MAX_POWER == geraet.ENTITIES[C.CONF_EXPORT_LIMIT].max


def test_fernsteuerungs_timeout_liegt_im_bereich_der_geraeteseite():
    """T und T − 1 aus den Grenzen des Settings nimmt `remote_timeout_set` an."""
    feld = C.SETTINGS_SCHEMA[C.S_REMOTE_TIMEOUT]
    timer = geraet.ENTITIES[C.CONF_TIMEOUT_SET]
    assert timer.min <= feld.min - 1 and feld.max <= timer.max
