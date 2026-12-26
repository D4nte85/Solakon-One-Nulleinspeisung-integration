"""Zonenentscheidung ohne Coordinator: je Fall ein Treffer, Reihenfolge, kein Treffer."""
from __future__ import annotations

import dataclasses
import importlib

import pytest

from tests import harness as h

zones = importlib.import_module(h.PKG + ".zones")
tariff = importlib.import_module(h.PKG + ".tariff")
schema = importlib.import_module(h.PKG + ".schema")

# Ruhe in Modus '0' bei SOC in Zone 2, Nacht, keine Session: kein Fall greift.
# Die Schalter des Zielladens stehen hier ausdrücklich, damit kein Test an einem Default hängt.
BASE = zones.ZoneInputs(
    cs=schema.cycle_settings(h.const.SETTINGS_DEFAULTS)._replace(
        zone1_limit=60, zone3_limit=20, surplus_enabled=False,
        ac_enabled=False, ac_soc_target=90, ac_hysteresis=50,
        tariff_soc=80, tariff_soc_hyst=3, tariff_power=800,
        target_enabled=False, target_soc=100, battery_priority=False,
        source_ac=True, source_tariff=True, grid_charge_enabled=False, grid_charge_power=0,
    ),
    soc=40, grid=0, actual=0, total_output=0, mode="0",
    new_surplus=False, ac_offset=-50,
    tariff=tariff.TariffState(price=0.45, cheap=0.20, exp=0.40, below_exp=False,
                              below_cheap=False),
    is_night=True, zone1_forced=False,
    surplus_active=False, session="none",
    cycle_active=False, at_rest=True, charging_to_target=False,
)


_TARIFF_KEYS = ("below_exp", "below_cheap", "above_exp")


def _tarif_lage(enabled: bool, price: float) -> dict:
    """Preislage über `Tariff.assess` mit den Schwellen aus BASE."""
    cs = BASE.cs._replace(tariff_enabled=enabled)
    lage = tariff.Tariff().assess(cs, price=price, unit="ct/kWh", price_warning=None,
                                  cheap_entity=BASE.tariff.cheap, exp_entity=BASE.tariff.exp, now=0.0)
    return {"below_exp": lage.below_exp, "below_cheap": lage.below_cheap}


def _tarif_aus() -> dict:
    """Abgeschalteter Tarif bei einem Preis unter der Günstig-Schwelle: keine Preislage."""
    return _tarif_lage(False, BASE.tariff.cheap / 2)


def _zwischen_den_schwellen() -> dict:
    """Tarif an, Preis zwischen Günstig- und Teuer-Schwelle: Tarifsperre ja, Tarif-Laden nein."""
    return _tarif_lage(True, (BASE.tariff.cheap + BASE.tariff.exp) / 2)


def _decide(**kw):
    """`decide` auf BASE mit überschriebenen Feldern: Preislage, Settings-Schnappschuss, Rest.

    `at_rest` folgt ohne Vorgabe wie im Coordinator aus Modus, Ruhemodus und `resting` (Standard False).
    """
    t = {k: kw.pop(k) for k in _TARIFF_KEYS if k in kw}
    cs = BASE.cs._replace(**{k: kw.pop(k) for k in BASE.cs._fields if k in kw})
    t["pv_only"] = cs.pv_only
    resting = kw.pop("resting", False)
    kw.setdefault("at_rest", zones.at_rest(kw.get("mode", BASE.mode), cs.rest_in_discharge, resting))
    # Aufladen wie im Coordinator aus Schnappschuss und SOC, sofern nicht vorgegeben.
    kw.setdefault("charging_to_target", zones.charging_to_target(cs.target_enabled, kw.get("soc", BASE.soc), cs.target_soc))
    return zones.decide(dataclasses.replace(
        BASE, tariff=dataclasses.replace(BASE.tariff, **t), cs=cs, **kw))


def test_base_trifft_keinen_fall():
    assert zones.decide(BASE) is None


@pytest.mark.parametrize("kw, name", [
    (dict(surplus_enabled=True, new_surplus=True), "0A"),
    (dict(surplus_active=True, cycle_active=True, mode="1", at_rest=False), "0B"),
    (dict(soc=70), "A"),
    (dict(zone1_forced=True), "A"),
    (dict(soc=15, cycle_active=True, mode="1", at_rest=False), "B"),
    (dict(soc=15, mode="1", at_rest=False), "C"),
    (dict(cycle_active=True), "D"),
    (dict(below_cheap=True, below_exp=True), "GT"),
    (dict(session="tariff_charge", mode="3", at_rest=False), "HT"),
    (dict(below_exp=True, mode="1", at_rest=False), "TM"),
    (dict(ac_enabled=True, grid=-200), "G"),
    (dict(ac_enabled=True, session="ac_charge", mode="3", at_rest=False, soc=95), "H"),
    (dict(ac_enabled=True, session="ac_charge", mode="3", at_rest=False, grid=10, actual=0), "H"),
    # Options-Austritt: abgeschaltete Option beendet die Session unabhängig vom Wert
    (dict(session="ac_charge", mode="3", at_rest=False), "H"),
    (dict(session="tariff_charge", mode="3", at_rest=False, **_tarif_aus()), "HT"),
    (dict(mode="3", at_rest=False), "I"),
    # Fall I: Session ohne Modus '3'
    (dict(session="ac_charge", ac_enabled=True, mode="1", at_rest=False), "I"),
    (dict(is_night=False), "E"),
    (dict(mode="1", at_rest=False), "F"),
])
def test_je_fall_ein_treffer(kw, name):
    assert _decide(**kw).name == name


@pytest.mark.parametrize("below_exp, cycle, rest", [(False, True, False), (True, False, True)])
def test_0b_in_tarifsperre_ruht(below_exp, cycle, rest):
    """Issue #57: 0B startet in der Tarifsperre keinen Zyklus und führt in den Ruhezustand."""
    d = _decide(surplus_active=True, cycle_active=True, mode="1", at_rest=False, soc=96, below_exp=below_exp)
    assert d.name == "0B"
    assert d.transition.flags.cycle_active is cycle
    assert d.transition.rest is rest


@pytest.mark.parametrize("kw, name", [
    # 0A vor A: Überschuss-Eintritt und Zone-1-SOC zugleich
    (dict(surplus_enabled=True, new_surplus=True, soc=70), "0A"),
    # GT vor G: Tarif-Laden hat Vorrang vor AC-Laden
    (dict(below_cheap=True, below_exp=True, ac_enabled=True, grid=-200,
          mode="1"), "GT"),
    # TM vor G: Tarifsperre vor AC-Laden bei Einspeisung in Modus 1
    (dict(below_exp=True, ac_enabled=True, grid=-200, mode="1"), "TM"),
])
def test_reihenfolge(kw, name):
    assert _decide(**kw).name == name


def test_0a_ohne_moduswechsel_in_laufendem_modus_1():
    d = _decide(surplus_enabled=True, new_surplus=True, mode="1", at_rest=False)
    assert d.transition == zones.Transition(flags=zones.FlagUpdate(surplus_active=True, cycle_active=True),
                                            mode=None)


def test_0b_leitet_zyklus_aus_soc_ab():
    d = _decide(surplus_active=True, soc=70)
    assert d.transition.flags == zones.FlagUpdate(surplus_active=False, cycle_active=True)


def test_a_erzwungen_unter_zone1():
    d = _decide(zone1_forced=True)
    assert (d.action, d.params) == ("act_fall_a_forced", {"soc": 40})


def test_d_session_kehrt_unter_zone3_in_modus_3_zurueck():
    d = _decide(ac_enabled=True, session="ac_charge", soc=15)
    assert (d.name, d.transition) == ("D", zones.Transition(mode="3"))


@pytest.mark.parametrize("soc, hyst, gt", [
    (76, 3, True), (77, 3, False), (79, 3, False), (79, 0, True), (80, 0, False),
])
def test_gt_erst_unter_ladeziel_minus_hysterese(soc, hyst, gt):
    d = _decide(below_cheap=True, below_exp=True, soc=soc, tariff_soc_hyst=hyst)
    assert (d is not None and d.name == "GT") == gt


def test_d_durch_tarif_lock_gesperrt():
    assert _decide(cycle_active=True, below_exp=True) is None


@pytest.mark.parametrize("cycle_active, mode, rest", [(False, "0", True), (True, "1", False)])
def test_end_charge_ruhe_nur_ohne_zyklus(cycle_active, mode, rest):
    d = _decide(ac_enabled=True, session="ac_charge", mode="3", at_rest=False, soc=95,
                cycle_active=cycle_active)
    assert d.transition == zones.Transition(reset_integral=True, flags=zones.FlagUpdate(session="none"),
                                            output=0, mode=mode, rest=rest)
    assert d.action == "act_fall_h"


@pytest.mark.parametrize("actual", [-1, 1, -300])
def test_h_bleibt_bei_ladeleistung_ungleich_null(actual):
    assert _decide(ac_enabled=True, session="ac_charge", mode="3", at_rest=False,
                   grid=10, actual=actual) is None


@pytest.mark.parametrize("offset, grid, fall", [
    (-50, -100, None), (-50, -101, "G"),      # symmetrisch um den Offset
    (-150, -200, None), (-150, -201, "G"),
    (100, -50, None), (100, -51, "G"),        # positiver Offset: Bezug 0
])
def test_g_eintritt_symmetrisch_zum_austritt_um_den_offset(offset, grid, fall):
    d = _decide(ac_enabled=True, ac_offset=offset, grid=grid)
    assert (d.name if d else None) == fall


def test_d_folgt_session_mit_abgeschalteter_option_nicht():
    d = _decide(session="tariff_charge", cycle_active=True, soc=70)
    assert (d.name, d.transition) == ("D", zones.Transition(mode="1"))


def test_gt_startet_nicht_neben_laufender_ac_session():
    assert _decide(ac_enabled=True, session="ac_charge", mode="1", at_rest=False,
                   below_cheap=True, below_exp=True).name == "I"


def test_i_loescht_flags_und_laesst_modus_stehen():
    d = _decide(ac_enabled=True, session="ac_charge", mode="1", at_rest=False)
    assert d.transition == zones.Transition(reset_integral=True, flags=zones.FlagUpdate(session="none"), mode=None)
    assert d.action == "act_fall_i_session"


# ── Vorstufe: Prognoseflags ──────────────────────────────────────────────────

FC_CS = schema.cycle_settings(h.const.SETTINGS_DEFAULTS)._replace(
    surplus_forecast_threshold=15, hard_limit_z0=800, zone3_limit=20, surplus_lock_factor=1.5,
    zone1_force_threshold=10, pv_reserve=50, zone1_force_min_soc=30,
)


def _flags(surplus_forecast=None, surplus_lock=None, zone1_force=None, solar=0, soc=50):
    feature = {"surplus_forecast": surplus_forecast, "surplus_lock": surplus_lock, "zone1_force": zone1_force}
    return zones.forecast_flags(FC_CS, feature, solar, soc)


def test_prognoseflags_ohne_werte_aus():
    assert _flags() == zones.ForecastFlags(False, False, False)


@pytest.mark.parametrize("kw, erwartet", [
    (dict(surplus_forecast=15, solar=801, soc=21), True),
    (dict(surplus_forecast=14.9, solar=801, soc=21), False),
    (dict(surplus_forecast=15, solar=800, soc=21), False),
    (dict(surplus_forecast=15, solar=801, soc=20), False),
])
def test_zone0_forcierung_grenzen(kw, erwartet):
    assert _flags(**kw).surplus_forced is erwartet


@pytest.mark.parametrize("kw, erwartet", [
    (dict(surplus_lock=1200, soc=21), True),
    (dict(surplus_lock=1199, soc=21), False),
    (dict(surplus_lock=1200, soc=20), False),
])
def test_austritts_sperre_grenzen(kw, erwartet):
    assert _flags(**kw).exit_lock is erwartet


@pytest.mark.parametrize("kw, erwartet", [
    (dict(zone1_force=10, solar=49, soc=31), True),
    (dict(zone1_force=9.9, solar=49, soc=31), False),
    (dict(zone1_force=10, solar=50, soc=31), False),
    (dict(zone1_force=10, solar=49, soc=30), False),
])
def test_zone1_forcierung_grenzen(kw, erwartet):
    assert _flags(**kw).zone1_forced is erwartet


# ── Vorstufe: Surplus ────────────────────────────────────────────────────────

# Nicht in Zone 0, PV 0, PV-0-Eintritt scharf, Lastanteil 0.
SN = dict(
    armed=True, surplus_enabled=True, surplus_active=False, forced=False, exit_lock=False,
    solar=0, soc=95, actual=0, prev_actual=0, total_actual=0, total_output=0, grid=0,
    error_share=1.0, in_pool=True, surplus_threshold=90, surplus_soc_hyst=2, surplus_pv_hyst=50,
)


def _sn(**kw):
    return zones.surplus_step(**{**SN, **kw})


@pytest.mark.parametrize("kw, erwartet", [
    # Eintritt über Lastanteil + PV-Hysterese: 200 + 100 + 50 = 350
    (dict(solar=351, total_output=200, grid=100), True),
    (dict(solar=350, total_output=200, grid=100), False),
    (dict(solar=351, total_output=200, grid=100, soc=89), False),
    # Der Eintritt rechnet mit der Ausgangsleistung, nicht mit der Ist-Leistung (Issue #50)
    (dict(solar=351, total_actual=0, total_output=200, grid=100), True),
    (dict(solar=200, total_actual=0, total_output=200, grid=100), False),
    # Außerhalb des Pools rechnet der Eintritt ungeteilt, Lastbezug mindestens 0 (Issue #57)
    (dict(solar=22, total_output=20, grid=257, error_share=0.0, in_pool=False), False),
    (dict(solar=351, total_output=200, grid=100, error_share=0.0, in_pool=False), True),
    (dict(solar=50, grid=-400, error_share=0.0, in_pool=False), False),
    (dict(solar=51, grid=-400, error_share=0.0, in_pool=False), True),
    # Eintritt bei PV 0 nur scharf und ohne Ausgang in diesem und dem vorigen Zyklus
    (dict(), True),
    (dict(armed=False), False),
    (dict(actual=5), False),
    (dict(prev_actual=5), False),
    # Forcierung tritt SOC-unabhängig ein
    (dict(forced=True, soc=30), True),
    (dict(surplus_enabled=False), False),
])
def test_ueberschuss_eintritt(kw, erwartet):
    assert _sn(**kw)[0] is erwartet


@pytest.mark.parametrize("kw, erwartet", [
    # SOC-Austritt unter Schwelle − Hysterese (88)
    (dict(soc=87, solar=1000), False),
    (dict(soc=88, solar=1000), True),
    # Verbrauchsaustritt: PV ≤ Lastanteil − PV-Hysterese (300 − 50)
    (dict(solar=250, total_actual=200, grid=100), False),
    (dict(solar=251, total_actual=200, grid=100), True),
    # Der Austritt rechnet mit der Ist-Leistung, der feste Zone-0-Sollwert zählt nicht
    (dict(solar=251, total_actual=200, total_output=800, grid=100), True),
    # Exit-Lock sperrt nur den Verbrauchsterm (Issue #7)
    (dict(solar=250, total_actual=200, grid=100, exit_lock=True), True),
    (dict(soc=87, solar=1000, exit_lock=True), False),
    # Forcierung sperrt den ganzen Austritt
    (dict(soc=50, forced=True), True),
])
def test_ueberschuss_austritt(kw, erwartet):
    assert _sn(surplus_active=True, **kw)[0] is erwartet


def test_pv0_eintritt_erst_nach_pv_wieder_scharf():
    """Issue #17: nach dem Austritt bei PV 0 kein Wiedereintritt, bis PV > 0 war."""
    new, armed = _sn(surplus_active=True, soc=87)
    assert (new, armed) == (False, False)
    new, armed = _sn(armed=armed)
    assert (new, armed) == (False, False)
    new, armed = _sn(armed=armed, solar=10)
    assert (new, armed) == (False, True)
    assert _sn(armed=armed)[0] is True


def test_austritt_mit_pv_laesst_eintritt_scharf():
    assert _sn(surplus_active=True, soc=87, solar=10) == (False, True)


def test_verbrauchsaustritt_mit_pv_entschaerft():
    """Issue #57: Austritt über den Verbrauch bei PV > 0 entschärft den PV-0-Eintritt."""
    assert _sn(surplus_active=True, solar=46, total_actual=30, grid=300) == (False, False)


@pytest.mark.parametrize("kw, scharf", [
    (dict(solar=46, actual=0), True),
    (dict(solar=46, actual=30), False),
    (dict(solar=500, actual=0, surplus_active=True), False),
])
def test_scharf_nur_bei_pv_ohne_eigene_abgabe(kw, scharf):
    """Issue #57: Scharf nur bei PV > 0, während die Instanz ruhend nichts abgibt."""
    assert _sn(armed=False, **kw)[1] is scharf


def test_ohne_ueberschuss_bleibt_scharf_unveraendert():
    assert _sn(surplus_enabled=False, solar=10, armed=False)[1] is False


def test_surplus_objekt_haelt_zustand():
    """`prev_actual` gilt erst im nächsten Aufruf; `armed` bleibt über Aufrufe erhalten."""
    kw = {k: v for k, v in SN.items() if k not in ("armed", "prev_actual", "actual")}
    s = zones.Surplus()
    assert s.step(actual=5, **kw) is False       # actual ≠ 0 in diesem Zyklus
    assert s.prev_actual == 5
    assert s.step(actual=0, **kw) is False       # voriger Zyklus hatte Ausgang
    assert s.step(actual=0, **kw) is True
    assert s.step(actual=0, **{**kw, "surplus_active": True, "soc": 87}) is False
    assert s.armed is False
    assert s.step(actual=0, **kw) is False


# ── Vorstufe: Nacht ──────────────────────────────────────────────────────────

NT = dict(dark=False, solar=0, cycle_active=False, pv_reserve=50, night_hysteresis=20, night_enabled=True)


def _nt(**kw):
    return zones.night_step(**{**NT, **kw})


def test_nacht_hysterese_band():
    is_night, dark = _nt(solar=49)
    assert (dark, is_night) == (True, True)
    is_night, dark = _nt(dark=dark, solar=69)
    assert (dark, is_night) == (True, True)
    is_night, dark = _nt(dark=dark, solar=70)
    assert (dark, is_night) == (False, False)
    is_night, dark = _nt(dark=dark, solar=50)
    assert (dark, is_night) == (False, False)


@pytest.mark.parametrize("kw", [dict(cycle_active=True), dict(night_enabled=False)])
def test_nacht_unterdrueckt(kw):
    is_night, dark = _nt(solar=0, **kw)
    assert (dark, is_night) == (True, False)


def test_night_objekt_haelt_dunkelheit():
    kw = {k: v for k, v in NT.items() if k != "dark"}
    n = zones.Night()
    assert n.step(**{**kw, "solar": 49}) is True
    assert n.step(**{**kw, "solar": 69}) is True
    assert n.dark is True
    assert n.step(**{**kw, "solar": 70}) is False


# ── Regelzustand und Ruhezustand ─────────────────────────────────────────────

@pytest.mark.parametrize("flags, expected", [
    ((True, "tariff_charge", True), "surplus"),
    ((False, "tariff_charge", True), "tariff_charge"),
    ((False, "ac_charge", True), "ac_charge"),
    ((False, "grid_charge", True), "grid_charge"),
    ((False, "none", True), "cycle"),
    ((False, "none", False), "pv"),
])
def test_control_state_rangfolge(flags, expected):
    assert zones.control_state(*flags) == expected


@pytest.mark.parametrize("rest_in_discharge, expected", [(True, "1"), (False, "0")])
def test_rest_mode(rest_in_discharge, expected):
    assert zones.rest_mode(rest_in_discharge) == expected


@pytest.mark.parametrize("mode, rest_in_discharge, resting, expected", [
    ("0", False, False, True),   # Modus '0' ist stets Ruhe
    ("0", True, True, False),    # Ruhemodus ist '1', Modus '0' zählt nicht
    ("1", True, True, True),
    ("1", True, False, False),   # Modus '1' ohne Flag: regelt
    ("1", False, True, False),   # Ruhemodus ist '0'
    ("3", True, True, False),
])
def test_at_rest(mode, rest_in_discharge, resting, expected):
    assert zones.at_rest(mode, rest_in_discharge, resting) is expected


@pytest.mark.parametrize("state, mode, expected", [
    ("surplus", "1", 2.0),
    ("tariff_charge", "3", 0.0),
    ("ac_charge", "3", 0.0),
    ("cycle", "1", 40.0),
    ("pv", "1", 0.0),
    ("pv", "0", 40.0),
    ("pv", "3", 40.0),
])
def test_required_discharge(state, mode, expected):
    assert zones.required_discharge(state, mode, 40) == expected


# ── Zielladen ────────────────────────────────────────────────────────────────

# Aufladen: Zielladen an, SOC 40 unter dem Ziel-SOC 70.
TARGET = dict(target_enabled=True, target_soc=70)


@pytest.mark.parametrize("kw, name", [
    (dict(soc=70), "ZE"),
    (dict(grid_charge_enabled=True), "GN"),
    (dict(session="grid_charge", grid_charge_enabled=False, mode="3", at_rest=False), "HN"),
    (dict(target_enabled=False, session="grid_charge", grid_charge_enabled=True, mode="3", at_rest=False), "HN"),
    (dict(battery_priority=True, mode="1", at_rest=False, is_night=False), "ZB"),
])
def test_zielladen_je_fall_ein_treffer(kw, name):
    assert _decide(**{**TARGET, **kw}).name == name


def test_ze_vor_allem_setzt_flags_zurueck_und_schaltet_regelung_ab():
    d = _decide(**TARGET, soc=80, surplus_enabled=True, new_surplus=True, surplus_active=True,
                cycle_active=True, session="tariff_charge", mode="3", at_rest=False)
    assert (d.name, d.regulation_off, d.action, d.params) == ("ZE", True, "act_fall_ze", {"soc": 80})
    assert d.transition == zones.Transition(reset_integral=True, mode=None, flags=zones.FlagUpdate(
        cycle_active=False, surplus_active=False, session="none"))


def test_gn_vor_gt_mit_max_ladeleistung():
    d = _decide(**TARGET, grid_charge_enabled=True, grid_charge_power=1000,
                below_cheap=True, below_exp=True, mode="1")
    assert d.name == "GN"
    assert d.transition == zones.Transition(flags=zones.FlagUpdate(session="grid_charge"), output=1000,
                                            ac_charge_mode=True, timer_first=True, mode="3")


def test_zb_vor_tarifsperre():
    assert _decide(**TARGET, battery_priority=True, mode="1", at_rest=False,
                   below_exp=True).name == "ZB"


def test_zb_ruht_wie_tm():
    d = _decide(**TARGET, battery_priority=True, mode="1", at_rest=False, cycle_active=True)
    assert d.transition == zones.Transition(reset_integral=True, flags=zones.FlagUpdate(cycle_active=False),
                                            output=0, mode="0", rest=True)


@pytest.mark.parametrize("kw", [
    dict(surplus_enabled=True, new_surplus=True),                         # 0A
    dict(soc=65, battery_priority=True, is_night=False),                  # A nach ZB: kein Pendeln
    dict(battery_priority=True, is_night=False),                          # E
    dict(battery_priority=True, cycle_active=True),                       # D
    dict(source_ac=False, ac_enabled=True, grid=-200),                    # G
    dict(source_tariff=False, below_cheap=True, below_exp=True),          # GT
])
def test_zielladen_sperrt(kw):
    assert _decide(**{**TARGET, **kw}) is None


@pytest.mark.parametrize("kw, name", [
    (dict(ac_enabled=True, grid=-200), "G"),
    (dict(below_cheap=True, below_exp=True), "GT"),
])
def test_zugeschaltete_quelle_startet_beim_aufladen(kw, name):
    assert _decide(**{**TARGET, "source_ac": True, "source_tariff": True, **kw}).name == name


def test_zugeschaltete_tarifquelle_haelt_tarif_laden_beim_aufladen():
    d = _decide(**TARGET, source_tariff=True, session="tariff_charge", below_cheap=True, below_exp=True,
                mode="3", at_rest=False)
    assert d is None


def test_ohne_zielladen_keine_sperre():
    assert _decide(surplus_enabled=True, new_surplus=True, source_ac=False,
                   battery_priority=True).name == "0A"


def test_hausvorrang_startet_a():
    assert _decide(**TARGET, soc=65).name == "A"


@pytest.mark.parametrize("kw, name", [
    (dict(surplus_active=True, new_surplus=True, cycle_active=True, mode="1", at_rest=False), "0B"),
    (dict(session="tariff_charge", below_cheap=True, source_tariff=False, mode="3", at_rest=False), "HT"),
    (dict(session="ac_charge", ac_enabled=True, source_ac=False, mode="3", at_rest=False), "H"),
])
def test_aufladen_beendet_laufende_zustaende(kw, name):
    assert _decide(**{**TARGET, **kw}).name == name


def test_i_faengt_netz_laden_ohne_modus_3():
    d = _decide(**TARGET, session="grid_charge", grid_charge_enabled=True, mode="1", at_rest=False)
    assert d.name == "I"


def test_d_folgt_netz_laden_auch_unter_zone3():
    d = _decide(**TARGET, session="grid_charge", grid_charge_enabled=True, soc=15)
    assert (d.name, d.transition) == ("D", zones.Transition(mode="3"))


# ── Rückkehr in Modus 1 bei Tarifsperre oder Batterievorrang ────────────────

LOCKS = [
    pytest.param(dict(**TARGET, battery_priority=True), id="batterievorrang"),
    pytest.param(dict(below_exp=True), id="tarifsperre"),
]


@pytest.mark.parametrize("lock", LOCKS)
def test_0b_gesperrt_ruht_ohne_zyklus(lock):
    d = _decide(**lock, surplus_active=True, cycle_active=True, mode="1", at_rest=False, soc=65)
    assert d.name == "0B"
    assert d.transition == zones.Transition(
        reset_integral=True, flags=zones.FlagUpdate(surplus_active=False, cycle_active=False),
        output=0, mode="0", rest=True)


@pytest.mark.parametrize("lock", LOCKS)
def test_i_modus_3_ohne_session_gesperrt_ruht_ohne_zyklus(lock):
    d = _decide(**lock, mode="3", at_rest=False, cycle_active=True, soc=65)
    assert (d.name, d.action) == ("I", "act_fall_i")
    assert d.transition == zones.Transition(
        reset_integral=True, output=0, flags=zones.FlagUpdate(cycle_active=False), mode="0", rest=True)


@pytest.mark.parametrize("lock", LOCKS)
def test_i_session_ohne_modus_3_gesperrt_ruht_ohne_zyklus(lock):
    d = _decide(**lock, ac_enabled=True, session="ac_charge", mode="1", at_rest=False,
                cycle_active=True, soc=65)
    assert (d.name, d.action) == ("I", "act_fall_i_session")
    assert d.transition == zones.Transition(
        reset_integral=True, flags=zones.FlagUpdate(session="none", cycle_active=False),
        output=0, mode="0", rest=True)


def test_i_modus_3_ohne_session_ungesperrt_kehrt_in_modus_1_zurueck():
    d = _decide(mode="3", at_rest=False, cycle_active=True, soc=65)
    assert d.transition == zones.Transition(reset_integral=True, output=0, mode="1")


END_CHARGE = [
    pytest.param(dict(ac_enabled=False, session="ac_charge"), "H", id="H"),
    pytest.param(dict(**_zwischen_den_schwellen(), session="tariff_charge"), "HT", id="HT"),
    pytest.param(dict(grid_charge_enabled=False, session="grid_charge"), "HN", id="HN"),
]


@pytest.mark.parametrize("lock", LOCKS)
@pytest.mark.parametrize("end, name", END_CHARGE)
def test_end_charge_gesperrt_ruht_ohne_zyklus(lock, end, name):
    d = _decide(**{**lock, **end}, mode="3", at_rest=False, cycle_active=True, soc=65)
    assert d.name == name
    assert d.transition == zones.Transition(
        reset_integral=True, flags=zones.FlagUpdate(session="none", cycle_active=False),
        output=0, mode="0", rest=True)


def test_0b_modus_3_ohne_session_kehrt_in_modus_1_zurueck():
    """0B bei von außen gesetztem Modus 3 ohne Lade-Session behält den Modus nicht."""
    d = _decide(surplus_active=True, cycle_active=True, mode="3", at_rest=False, soc=70)
    assert d.name == "0B"
    assert d.transition == zones.Transition(
        reset_integral=True, flags=zones.FlagUpdate(surplus_active=False, cycle_active=True),
        output=0, mode="1")


def test_0b_ungesperrt_behaelt_modus_ohne_timer():
    d = _decide(surplus_active=True, cycle_active=True, mode="1", at_rest=False, soc=70)
    assert d.transition == zones.Transition(
        reset_integral=True, flags=zones.FlagUpdate(surplus_active=False, cycle_active=True),
        output=0, mode=None)


# ── Nur PV-Direktnutzung ─────────────────────────────────────────────────────
PV_ONLY = dict(pv_only=True, mode="1", at_rest=False, is_night=False)


def test_pv_beendet_den_zyklus_ohne_modus_und_output():
    d = _decide(**PV_ONLY, cycle_active=True, soc=80)
    assert d.name == "PV"
    assert d.transition.flags == zones.FlagUpdate(cycle_active=False)
    assert (d.transition.reset_integral, d.transition.mode, d.transition.output) == (True, None, None)


@pytest.mark.parametrize("kw, name", [
    (dict(cycle_active=True, soc=20), "B"),                                          # Zone 3 vor PV
    (dict(cycle_active=True, mode="0", at_rest=True), "PV"),                         # PV vor D
    (dict(soc=100), None),                                                           # kein A
    (dict(soc=100, mode="0", at_rest=True), "E"),                                    # Zone 2 bis 100 %
    (dict(soc=80, below_exp=True), None),                                            # keine Tarifsperre
    (dict(soc=80, below_exp=True, mode="0", at_rest=True), "E"),
    (dict(soc=79, below_exp=True, below_cheap=True, tariff_soc=90), "GT"),           # Tarif-Laden bleibt
    (dict(soc=80, above_exp=True), "A"),                                             # teurer Preis
    (dict(soc=80, above_exp=True, cycle_active=True), None),
    (dict(soc=80, is_night=True), "F"),
    (dict(soc=97, surplus_enabled=True, new_surplus=True), "0A"),
    (dict(soc=97, surplus_enabled=True, new_surplus=True, surplus_active=True, cycle_active=True), None),
    (dict(cycle_active=True, session="ac_charge", mode="3", ac_enabled=True, grid=-200), None),  # Lade-Session läuft weiter
])
def test_nur_pv_direktnutzung(kw, name):
    d = _decide(**{**PV_ONLY, **kw})
    assert (d and d.name) == name


@pytest.mark.parametrize("above_exp, cycle", [(False, False), (True, True)])
def test_surplus_austritt_mit_nur_pv_direktnutzung(above_exp, cycle):
    d = _decide(**PV_ONLY, soc=96, surplus_active=True, cycle_active=True, above_exp=above_exp)
    assert d.name == "0B"
    assert d.transition.flags.cycle_active is cycle


@pytest.mark.parametrize("pv_only", [False, True])
def test_nacht_forcierung_aus_mit_nur_pv_direktnutzung(pv_only):
    cs = BASE.cs._replace(pv_only=pv_only, zone1_force_threshold=10, zone1_force_min_soc=30, pv_reserve=50)
    feature = {"surplus_forecast": None, "surplus_lock": None, "zone1_force": 20.0}
    assert zones.forecast_flags(cs, feature, solar=0, soc=40).zone1_forced is not pv_only
