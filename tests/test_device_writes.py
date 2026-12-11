"""Schreibmodul: Fehlerregel je Stelle, Guard bei ausgeschalteter Regelung, Zeitpunkt des Moduswechsels."""
from __future__ import annotations

import asyncio
import importlib

import pytest

from tests import geraet, harness as h

C = h.const
device_writes = importlib.import_module(h.PKG + ".device_writes")
messages = importlib.import_module(h.PKG + ".messages")


def _modul(regelung: bool = True):
    hass = h.FakeHass("de")
    data = h.entry_data("a")
    geraet.registrieren(hass, data)
    for eid in data.values():
        if "." in eid:
            hass.states.set(eid, "1" if eid.startswith("select.") else 0)
    warnungen: list = []
    writes = device_writes.DeviceWrites(
        hass, lambda: data, lambda: regelung, lambda key, params: warnungen.append((key, params)),
    )
    return hass, data, writes, warnungen


def _aufrufe(hass):
    return [(ev[3], ev[4]) for ev in hass.events if ev[0] == "call"]


@pytest.mark.parametrize("stelle", ["power", "mode"])
def test_leistung_und_modus_beenden_den_regelzyklus(stelle):
    hass, data, writes, warnungen = _modul()
    ziel, wert = (data[C.CONF_ACTIVE_POWER], 300) if stelle == "power" else (data[C.CONF_MODE_SELECT], "3")
    hass.write_failures[ziel] = True
    with pytest.raises(messages.WriteFailed):
        asyncio.run(getattr(writes, stelle)(wert))
    assert [w[0] for w in warnungen] == ["warn_write_failed"]


@pytest.mark.parametrize("stelle, ziel, wert", [
    ("discharge", C.CONF_DISCHARGE_CURRENT, 10),
    ("export_limit", C.CONF_EXPORT_LIMIT, 600),
])
def test_entladestrom_und_export_limit_melden_nur(stelle, ziel, wert):
    hass, data, writes, warnungen = _modul()
    hass.write_failures[data[ziel]] = True
    asyncio.run(getattr(writes, stelle)(wert))
    assert [w[0] for w in warnungen] == ["warn_write_failed"]


def test_timer_wartet_nicht_auf_das_schreiben():
    hass, data, writes, warnungen = _modul()
    hass.write_failures[data[C.CONF_TIMEOUT_SET]] = True
    asyncio.run(writes.timer(3599))
    assert warnungen == []
    assert _aufrufe(hass) == [(data[C.CONF_TIMEOUT_SET], 3599)]


@pytest.mark.parametrize("stelle, wert", [
    ("power", 300), ("timer", 3599), ("mode", "3"), ("discharge", 10), ("export_limit", 600),
])
def test_ohne_regelung_kein_schreibbefehl(stelle, wert):
    hass, _, writes, _ = _modul(regelung=False)
    asyncio.run(getattr(writes, stelle)(wert))
    assert _aufrufe(hass) == []


def test_gescheiterter_moduswechsel_verschiebt_den_zeitpunkt_nicht():
    """F4 aus Review 16: Nur ein gelungener Moduswechsel gilt für die PI-Basis und die Frische der Netzmeldung."""
    hass, data, writes, _ = _modul()
    hass.states.set(data[C.CONF_GRID_SENSOR], "100")
    meldung = hass.states.get(data[C.CONF_GRID_SENSOR]).last_reported.timestamp()
    hass.write_failures[data[C.CONF_MODE_SELECT]] = True
    with pytest.raises(messages.WriteFailed):
        asyncio.run(writes.mode("3"))
    assert writes.reported_after_mode(meldung)

    hass.write_failures.clear()
    asyncio.run(writes.mode("3"))
    assert not writes.reported_after_mode(meldung)
