"""Tariflage ohne Coordinator: Schwellen, Vergleiche, Prognosesperre, Tarifsperre, Einheitenwarnung."""
from __future__ import annotations

import importlib

import pytest

from tests import harness as h

tariff = importlib.import_module(h.PKG + ".tariff")
const = importlib.import_module(h.PKG + ".const")
schema = importlib.import_module(h.PKG + ".schema")

T0 = 1_800_000_000.0


def _assess(t=None, enabled=True, suppressed=False, cheap_setting=10.0, exp_setting=25.0, pv_only=False, **kw):
    cs = schema.cycle_settings(const.SETTINGS_DEFAULTS)._replace(
        tariff_enabled=enabled, tariff_cheap=cheap_setting, tariff_exp=exp_setting, pv_forecast_threshold=10.0, pv_only=pv_only)
    t = t or tariff.Tariff()
    t.forecast(10.0 if suppressed else None, cs)
    args = dict(price=30.0, unit="ct/kwh", price_warning=None, cheap_entity=None, exp_entity=None, now=T0)
    args.update(kw)
    return t.assess(cs, **args)


def test_schwellen_aus_entitaet_sonst_setting():
    s = _assess(cheap_entity=12.0)
    assert (s.cheap, s.exp) == (12.0, 25.0)
    s = _assess(exp_entity=30.0)
    assert (s.cheap, s.exp) == (10.0, 30.0)


@pytest.mark.parametrize("price, below_exp, below_cheap", [
    (5.0, True, True),
    (10.0, True, False),     # genau an der Günstig-Schwelle
    (24.9, True, False),
    (25.0, False, False),    # genau an der Teuer-Schwelle
    (40.0, False, False),
])
def test_vergleiche_an_den_schwellen(price, below_exp, below_cheap):
    s = _assess(price=price)
    assert (s.below_exp, s.below_cheap) == (below_exp, below_cheap)
    assert s.allows_discharge is not below_exp


def test_ungueltiger_preis_sperrt_nichts():
    s = _assess(price=None)
    assert (s.price, s.below_exp, s.below_cheap) == (0.0, False, False)
    assert s.allows_discharge and s.unit_warning is None
    # Teuer-Schwelle über 0: der Ersatzwert 0.0 zählt nicht als Preis
    assert not _assess(price=None, exp_setting=50.0).below_exp


@pytest.mark.parametrize("kw", [dict(enabled=False), dict(suppressed=True)])
def test_abgeschaltet_ohne_vergleiche(kw):
    for price in (12.0, 5.0):
        s = _assess(price=price, **kw)
        assert (s.below_exp, s.below_cheap) == (False, False)


@pytest.mark.parametrize("value, threshold, expected", [
    (None, 10.0, False), (9.9, 10.0, False), (10.0, 10.0, True), (15.0, 10.0, True),
])
def test_prognose_unterdrueckung(value, threshold, expected):
    cs = schema.cycle_settings(const.SETTINGS_DEFAULTS)._replace(tariff_enabled=True, pv_forecast_threshold=threshold)
    t = tariff.Tariff()
    t.forecast(value, cs)
    assert t.suppressed is expected
    s = t.assess(cs, price=5.0, unit="ct/kwh", price_warning=None, cheap_entity=None, exp_entity=None, now=T0)
    assert s.suppressed is expected
    assert s.below_cheap is not expected


def test_meldungen_preissensor_vor_einheit():
    t = tariff.Tariff()
    s = _assess(t, price=0.25, unit="€/kwh", price_warning=("err_tariff_x", {}))
    assert s.warnings == (("err_tariff_x", {}), s.unit_warning)


@pytest.mark.parametrize("charging, surplus, expected", [
    (False, False, True), (True, False, False), (False, True, False), (True, True, False),
])
def test_tarifsperre_mit_flags(charging, surplus, expected):
    assert _assess(price=5.0).discharge_locked(charging, surplus) is expected
    assert _assess(price=12.0).discharge_locked(charging, surplus) is expected
    assert _assess(price=30.0).discharge_locked(charging, surplus) is False


def test_einheitenwarnung_erst_nach_frist():
    t = tariff.Tariff()
    suspect = dict(price=0.25, cheap_setting=10.0, unit="")
    assert _assess(t, now=T0, **suspect).unit_warning is None
    assert t.unit_suspect_since == T0
    wait = const.TARIFF_UNIT_SUSPECT_SECONDS
    assert _assess(t, now=T0 + wait - 1, **suspect).unit_warning is None
    assert _assess(t, now=T0 + wait, **suspect).unit_warning == (
        "warn_tariff_unit", {"price": 0.25, "cheap": 10.0})


def test_einheitenwarnung_setzt_verdacht_zurueck():
    t = tariff.Tariff()
    _assess(t, price=0.25, unit="")
    assert t.unit_suspect_since == T0
    _assess(t, price=30.0, unit="")
    assert t.unit_suspect_since == 0.0


@pytest.mark.parametrize("unit, warned", [("ct/kwh", False), ("€/kwh", True), ("eur/kwh", True)])
def test_einheitenwarnung_nach_einheit(unit, warned):
    s = _assess(price=0.25, unit=unit)
    assert (s.unit_warning is not None) is warned


def test_einheitenwarnung_nicht_bei_negativem_preis_oder_kleiner_schwelle():
    assert _assess(price=-0.05, unit="€/kwh").unit_warning is None
    small = const.TARIFF_UNIT_SUSPECT_THRESHOLD / 2
    assert _assess(price=0.25, cheap_setting=small, exp_setting=small * 2, unit="€/kwh").unit_warning is None


def test_unterbrechung_setzt_verdacht_zurueck():
    """Ohne Preis (auch bei abgeschaltetem Tarif liefert der Coordinator keinen) endet der Verdacht."""
    t = tariff.Tariff()
    _assess(t, price=0.25, unit="")
    _assess(t, now=T0 + 5, price=None)
    assert t.unit_suspect_since == 0.0


@pytest.mark.parametrize("kw, above_exp", [
    (dict(price=24.9), False),
    (dict(price=25.0), True),
    (dict(price=None), False),
    (dict(price=30.0, enabled=False), False),
    (dict(price=30.0, suppressed=True), False),
])
def test_teurer_preis_nur_bei_wirksamem_tarif(kw, above_exp):
    assert _assess(**kw).above_exp is above_exp


@pytest.mark.parametrize("price", [5.0, 12.0, 30.0, None])
def test_nur_pv_direktnutzung_ohne_tarifsperre(price):
    s = _assess(price=price, pv_only=True)
    assert s.allows_discharge
    assert not s.discharge_locked(False, False)
    assert s.below_cheap is (price == 5.0)
