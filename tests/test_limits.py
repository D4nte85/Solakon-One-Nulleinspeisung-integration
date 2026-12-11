"""Leistungsgrenzen ohne Coordinator: Zonen, PI-Phase, AC-Laden, Export-Limit."""
from __future__ import annotations

import importlib

import pytest

from tests import harness as h

limits = importlib.import_module(h.PKG + ".limits")
const = importlib.import_module(h.PKG + ".const")
schema = importlib.import_module(h.PKG + ".schema")

MAX = const.DEVICE_MAX_POWER


def _limits(allocated=None, **kw):
    args = dict(hard_limit_z0=800, hard_limit_z1=600, ac_power_limit=700, pv_reserve=50)
    args.update(kw)
    return limits.power_limits(schema.cycle_settings(const.SETTINGS_DEFAULTS)._replace(**args), allocated)


@pytest.mark.parametrize("z0, z1, allocated, zone0, zone12", [
    (800, 600, None, 800, 600),        # Einzelinstanz: Panel-Werte
    (800, 600, 700.0, 700, 600),       # Zuteilung zwischen den Panel-Werten
    (800, 600, 400.0, 400, 400),       # Zuteilung unter beiden
    (800, 600, 1000.0, 800, 600),      # Zuteilung über beiden
    (800, 600, 450.9, 450, 450),       # Zuteilung abgeschnitten, nicht gerundet
    (1500, 1400, None, MAX, MAX),      # Gerätegrenze
    (1500, 1400, 1300.0, MAX, MAX),
])
def test_zonengrenzen(z0, z1, allocated, zone0, zone12):
    lim = _limits(hard_limit_z0=z0, hard_limit_z1=z1, allocated=allocated)
    assert (lim.zone0, lim.zone12) == (zone0, zone12)
    assert type(lim.zone0) is int and type(lim.zone12) is int
    assert lim.zone_max(True) == zone0
    assert lim.zone_max(False) == zone12



@pytest.mark.parametrize("surplus, solar, actual, erwartet", [
    (True, 1000, 300, 500),     # Zone-0-Limit 800 begrenzt
    (False, 1000, 300, 300),    # Zone-1/2-Limit 600 begrenzt
    (False, 400, 300, 100),     # PV begrenzt
    (False, 200, 300, 0),       # geklemmt auf 0
])
def test_surplus_power(surplus, solar, actual, erwartet):
    assert _limits().surplus_power(surplus, solar, actual) == erwartet

@pytest.mark.parametrize("ac, erwartet", [(700, 700), (MAX, MAX), (1500, MAX)])
def test_ac_grenze_gedeckelt(ac, erwartet):
    lim = _limits(ac_power_limit=ac, allocated=300.0)
    # Die Zuteilung des Entlade-Pools begrenzt das AC-Laden nicht
    assert lim.ac == erwartet


@pytest.mark.parametrize("z0, z1, erwartet", [(800, 600, 800), (500, 900, 900), (1500, 600, 1500)])
def test_export_im_modus_hard_limits(z0, z1, erwartet):
    # Weder Zuteilung noch Gerätegrenze gehen ins Export-Limit ein
    lim = _limits(hard_limit_z0=z0, hard_limit_z1=z1, export_limit_mode="hard_limits", allocated=100.0)
    assert lim.export == erwartet


def test_export_im_modus_fester_wert():
    lim = _limits(export_limit_mode="fixed", export_limit_value=1100, allocated=100.0)
    assert lim.export == 1100


def test_export_im_modus_aus():
    assert _limits(export_limit_mode="off").export is None


def test_zone1_ohne_pv_bezug():
    lim = _limits(allocated=500.0)
    assert lim.pi_max(cycle_active=True, solar=0.0) == 500


@pytest.mark.parametrize("solar, erwartet", [
    (0.0, 0),          # PV unter der Reserve: Grenze 0 W
    (50.0, 0),         # genau an der Reserve
    (300.0, 250.0),    # PV minus Reserve unter dem Zone-1/2-Limit
    (650.0, 600),      # genau am Zone-1/2-Limit
    (2000.0, 600),     # Zone-1/2-Limit deckelt die PV-Grenze
])
def test_zone2_pv_minus_reserve(solar, erwartet):
    assert _limits().pi_max(cycle_active=False, solar=solar) == erwartet


@pytest.mark.parametrize("solar, erwartet", [(0.0, 0), (300.0, 250.0), (2000.0, 600)])
def test_zone1_bei_ladender_schwester_wie_zone2(solar, erwartet):
    lim = _limits()
    assert lim.pi_max(cycle_active=True, solar=solar, pv_capped=True) == erwartet



@pytest.mark.parametrize("sister, charging, priority, erwartet", [
    (False, False, False, ""),
    (False, False, True, ""),
    (False, True, False, "house_priority"),
    (False, True, True, ""),
    (True, False, False, "sister_charging"),
    (True, False, True, "sister_charging"),
    (True, True, False, "sister_charging"),   # Schwester vor Hausvorrang
    (True, True, True, "sister_charging"),
])
def test_pv_cap_reason(sister, charging, priority, erwartet):
    assert limits.pv_cap_reason(sister, charging, priority) == erwartet

def test_zone2_durch_zuteilung_gedeckelt():
    lim = _limits(allocated=300.0)
    assert lim.pi_max(cycle_active=False, solar=2000.0) == 300
