"""Schreibfehler der Geräteintegration: Schreibwarnung, Zyklusende bei Leistung und Modus, Nachschreiben beim Nullen."""
from __future__ import annotations

import asyncio
import importlib

import pytest

from tests import harness as h
from tests import repro

output_mod = importlib.import_module(h.PKG + ".output")
messages_mod = importlib.import_module(h.PKG + ".messages")

# Zone 1 mit laufendem Zyklus in Modus '1' und Netzbezug: die PI-Phase schreibt die Ausgangsleistung.
ENTLADEN = {"soc": 60, "modus": "1", "leistung": 100, "ist": 100}
# SOC über der Zone-1-Schwelle in Modus '0': Fall A startet den Zyklus mit Timer-Toggle und Modus '1'.
ZYKLUSSTART = {"soc": 90, "modus": "0", "leistung": 0, "ist": 0}
# SOC unter der Zone-3-Schwelle bei laufendem Zyklus: Fall B schreibt 0 W, Timer und Modus '0'.
ZONE3 = {"soc": 10, "modus": "1", "leistung": 300, "ist": 300}


def _spiele(sensoren: dict, schreibfehler: dict | list, flags: dict | None = None, settings: dict | None = None,
            ereignisse: list | None = None):
    """Ein Regelzyklus von Instanz `a`; liefert Schreibbefehle und Zustand, `ereignisse` sammelt alle Ereignisse."""
    schritt: dict = {"nach": 0, "schreibfehler": schreibfehler}
    if settings:
        schritt["settings"] = settings
    szenario = {
        "titel": "Schreibfehler",
        "netz": 300,
        "instanzen": [{"prefix": "a", "settings": {"regulation_enabled": True},
                       "flags": flags or {}, "sensoren": sensoren}],
        "schritte": [schritt],
        "erwartet": [{"kein_log": "Fehler in Regelschleife"}],
    }
    rec, ergebnisse = repro.spiele(szenario)
    assert all(ok for ok, _ in ergebnisse), ergebnisse
    schritt_rec = rec["steps"][-1]
    if ereignisse is not None:
        ereignisse.extend(schritt_rec["events"])
    aufrufe = [(ev[3], ev[4]) for ev in schritt_rec["events"] if ev[0] == "call"]
    return aufrufe, schritt_rec["state"]["a"]


def _warnung(zustand: dict) -> list:
    return [msg for msg in zustand["last_error_msgs"] if msg[0] == "warn_write_failed"]


def test_leistung_scheitert_meldet_und_beendet_den_zyklus():
    ereignisse: list = []
    aufrufe, zustand = _spiele(ENTLADEN, {"entity": "a.leistung"}, flags={"cycle_active": True},
                               ereignisse=ereignisse)
    assert [eid for eid, _ in aufrufe] == ["number.a_power"]
    assert [ev[0] for ev in ereignisse if ev[0] in ("call", "sleep")] == ["call"]  # kein Warten nach dem Fehler
    assert _warnung(zustand)[0][1]["entity"] == "number.a_power"


@pytest.mark.parametrize("schreibfehler, integral_bleibt", [({"entity": "a.leistung"}, True), ([], False)])
def test_entladeregelung_scheitert_integral_bleibt_auf_dem_stand_vor_dem_schritt(schreibfehler, integral_bleibt):
    """F5 aus Review 16: Ein gescheiterter PI-Schritt darf das Integral nicht fortschreiben."""
    aufrufe, zustand = _spiele(ENTLADEN, schreibfehler, flags={"cycle_active": True})
    assert aufrufe and aufrufe[0][0] == "number.a_power"
    assert (zustand["integral"] == 0.0) is integral_bleibt


def test_modus_scheitert_flags_bleiben_auf_altem_stand():
    aufrufe, zustand = _spiele(ZYKLUSSTART, {"entity": "a.modus"})
    assert ("select.a_mode", "1") in aufrufe
    assert zustand["cycle_active"] is False
    assert zustand["resting"] is False
    assert _warnung(zustand)[0][1] == {
        "entity": "select.a_mode", "value": "1", "error": "Schreiben auf select.a_mode gescheitert"}


@pytest.mark.parametrize("schreibfehler, resting", [({"entity": "a.modus"}, False), ([], True)])
def test_ruhemodus_scheitert_resting_bleibt_auf_altem_stand(schreibfehler, resting):
    """Fall B schreibt den Ruhemodus mit `rest`; scheitert der Modus, bleibt `resting` wie vorher."""
    aufrufe, zustand = _spiele(ZONE3, schreibfehler, flags={"cycle_active": True})
    assert ("select.a_mode", "0") in aufrufe
    assert zustand["resting"] is resting
    assert zustand["cycle_active"] is not resting


def test_modus_gelingt_flags_folgen():
    aufrufe, zustand = _spiele(ZYKLUSSTART, [])
    assert ("select.a_mode", "1") in aufrufe
    assert zustand["cycle_active"] is True
    assert not _warnung(zustand)


@pytest.mark.parametrize("entity, eid", [("a.entladestrom", "number.a_discharge"), ("a.export", "number.a_export")])
def test_nebenstelle_scheitert_zyklus_laeuft_weiter(entity, eid):
    sensoren = {**ENTLADEN, "entladestrom": 0, "export": 0}
    aufrufe, zustand = _spiele(sensoren, {"entity": entity}, flags={"cycle_active": True},
                               settings={"export_limit_mode": "hard_limits"})
    assert eid in [e for e, _ in aufrufe]
    assert aufrufe[-1][0] == "number.a_power"
    assert _warnung(zustand)[0][1]["entity"] == eid


def test_nullen_scheitert_einmal_wird_nachgeschrieben():
    aufrufe, zustand = _spiele(ZONE3, {"entity": "a.leistung", "anzahl": 1}, flags={"cycle_active": True})
    assert aufrufe == [("number.a_power", 0), ("number.a_power", 0),
                       ("number.a_timeout", 3598.0), ("select.a_mode", "0")]
    assert zustand["active_fall"] == "B"
    assert zustand["cycle_active"] is False


def test_nullen_scheitert_dreimal_beendet_den_zyklus():
    aufrufe, zustand = _spiele(ZONE3, {"entity": "a.leistung", "anzahl": 3}, flags={"cycle_active": True})
    assert aufrufe == [("number.a_power", 0)] * 3
    assert zustand["cycle_active"] is True
    assert _warnung(zustand)


def test_abschaltsequenz_laeuft_nach_schreibfehler_weiter():
    aufrufe, zustand = _spiele({**ENTLADEN, "entladestrom": 0}, {"entity": "a.leistung"},
                               flags={"cycle_active": True}, settings={"regulation_enabled": False})
    assert aufrufe[0] == ("number.a_power", 0)
    assert ("number.a_discharge", 40.0) in aufrufe
    assert aufrufe[-1] == ("select.a_mode", "0")
    assert _warnung(zustand)


def test_abschaltsequenz_nullung_wird_nachgeschrieben():
    """F2 aus Review 16: Scheitert das 0 W der Abschaltsequenz, folgt sofort ein Nachschreibversuch."""
    aufrufe, _ = _spiele({**ENTLADEN, "entladestrom": 0}, {"entity": "a.leistung", "anzahl": 1},
                         flags={"cycle_active": True}, settings={"regulation_enabled": False})
    assert aufrufe[:2] == [("number.a_power", 0), ("number.a_power", 0)]
    assert aufrufe[-1] == ("select.a_mode", "0")


@pytest.mark.parametrize("fehler, folgt", [
    ("a.modus", ("number.a_discharge", 40.0)),
    ("a.entladestrom", ("select.a_mode", "0")),
])
def test_abschaltsequenz_laeuft_nach_spaeterem_schreibfehler_weiter(fehler, folgt):
    aufrufe, zustand = _spiele({**ENTLADEN, "entladestrom": 0}, {"entity": fehler},
                               flags={"cycle_active": True}, settings={"regulation_enabled": False})
    assert aufrufe[0] == ("number.a_power", 0)
    assert folgt in aufrufe
    assert _warnung(zustand)


def test_timeout_schreibt_ohne_blocking_und_ohne_meldung():
    aufrufe, zustand = _spiele(ZYKLUSSTART, {"entity": "a.timeout"})
    assert aufrufe == [("number.a_timeout", 3598.0), ("select.a_mode", "1")]
    assert zustand["cycle_active"] is True
    assert not zustand["last_error_msgs"]


def test_schreibzeitpunkt_vor_dem_aufruf():
    async def langsam(value):
        await h.CLOCK.sleep(0.4)

    ist = output_mod.Actual(power=0.0, ok=True, updated=h.CLOCK.now, reported=h.CLOCK.now)
    out = output_mod.Output(langsam, lambda: ist, lambda: 0.0, lambda key, params: None)
    start = h.CLOCK.now
    asyncio.run(out.set(100))
    assert out.last_ts == pytest.approx(start, abs=1e-3)
    assert h.CLOCK.now - start == pytest.approx(0.4, abs=1e-3)


def test_schreibfehler_setzt_last_written_zurueck():
    async def scheitert(value):
        raise messages_mod.WriteFailed("number.a_power")

    ist = output_mod.Actual(power=0.0, ok=True, updated=h.CLOCK.now, reported=h.CLOCK.now)
    out = output_mod.Output(scheitert, lambda: ist, lambda: 0.0, lambda key, params: None)
    out.last_written = True
    with pytest.raises(messages_mod.WriteFailed):
        asyncio.run(out.set(100))
    assert out.last_written is False


@pytest.mark.parametrize("leistung, nullung", [(800, [800, 0]), (0, [0])])
def test_modus_scheitert_nach_ausgangsleistung_ueber_null_wird_genullt(leistung, nullung):
    """F1 aus Review 16: Laden-Start (GN, GT) schreibt die Ladeleistung vor Modus '3'. Scheitert der Modus,
    darf sie in Modus '1' nicht als Entladung stehen bleiben."""
    zones_mod = importlib.import_module(h.PKG + ".zones")
    hass = h.FakeHass("de")
    h.install_groups(hass)
    coord = h.make_coord(hass)
    coord.settings[h.const.S_REGULATION_ENABLED] = True
    for eid, wert in (("number.a_power", 100), ("select.a_mode", "1"), ("number.a_timeout", 3599),
                      ("sensor.grid", 300), ("sensor.a_actual", 100)):
        hass.states.set(eid, wert)
    hass.write_failures["select.a_mode"] = True
    with pytest.raises(messages_mod.WriteFailed):
        asyncio.run(coord._transition(zones_mod.Transition(
            output=leistung, ac_charge_mode=True, timer_first=True, mode="3", wait=False)))
    assert [ev[4] for ev in hass.events if ev[0] == "call" and ev[3] == "number.a_power"] == nullung



def test_uebergang_ohne_modus_setzt_flags_erst_nach_der_ausgangsleistung():
    """K1 aus Review 16: Scheitert die Nullung eines Übergangs ohne Modus (0B mit `keep_mode`),
    bleiben die Flags auf dem alten Stand."""
    zones_mod = importlib.import_module(h.PKG + ".zones")
    hass = h.FakeHass("de")
    h.install_groups(hass)
    coord = h.make_coord(hass)
    coord.settings[h.const.S_REGULATION_ENABLED] = True
    coord.surplus_active = True
    for eid, wert in (("number.a_power", 800), ("select.a_mode", "1"), ("sensor.grid", -300)):
        hass.states.set(eid, wert)
    hass.write_failures["number.a_power"] = True
    with pytest.raises(messages_mod.WriteFailed):
        asyncio.run(coord._transition(zones_mod.Transition(
            reset_integral=True, flags=zones_mod.FlagUpdate(surplus_active=False), output=0)))
    assert coord.surplus_active is True
