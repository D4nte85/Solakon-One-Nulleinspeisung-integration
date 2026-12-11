"""PI-Regler ohne Coordinator: Gate, Abklingen, Anti-Windup."""
from __future__ import annotations

import importlib

import pytest

from tests import harness as h

pi = importlib.import_module(h.PKG + ".pi")
STEP, HOLD, SATURATED = pi.STEP, pi.HOLD, pi.SATURATED


def _ctrl(integral: float = 0.0):
    c = pi.PIController()
    c.integral = integral
    return c


# grid, current, offset, limit, tolerance, erwartet
@pytest.mark.parametrize("args, expected", [
    ((30, 400, 30, 800, 25), HOLD),         # Fehler 0 im Totband
    ((80, 400, 30, 800, 25), STEP),         # Fehler über dem Totband, nach oben
    ((-20, 400, 30, 800, 25), STEP),        # Fehler über dem Totband, nach unten
    ((35, 900, 30, 800, 25), STEP),         # über dem Limit, Fehler im Totband
    ((200, 800, 30, 800, 25), SATURATED),   # am Limit, Netz will mehr
    ((-200, 800, 30, 800, 25), STEP),       # am Limit, Netz will weniger
    ((35, 800, 30, 800, 25), SATURATED),    # am Limit, kleiner positiver Fehler
    ((200, 780, 30, 800, 25), SATURATED),   # im Totband unter dem Limit, Netz will mehr
    ((200, 775, 30, 800, 25), SATURATED),   # genau Limit − Totband
    ((200, 770, 30, 800, 25), STEP),        # unter Limit − Totband
    ((-200, 780, 30, 800, 25), STEP),       # im Totband unter dem Limit, Netz will weniger
    ((200, 0, 30, 20, 25), STEP),           # bei 0 W, Limit kleiner als das Totband
    ((-200, 0, 30, 800, 25), HOLD),         # bei 0 W, Netz will weniger
    ((200, 0, 30, 800, 25), STEP),          # bei 0 W, Netz will mehr
    ((30, 0, 30, 0, 25), HOLD),             # Limit 0, Fehler 0
])
def test_gate_discharge(args, expected):
    assert pi.gate_discharge(*args) == expected


@pytest.mark.parametrize("start, expected", [
    (10.0, 10.0), (-10.0, -10.0), (11.0, 10.45), (-20.0, -19.0),
])
def test_decay_erst_ueber_10(start, expected):
    c = _ctrl(start)
    c.decay()
    assert c.integral == pytest.approx(expected)


def test_reset():
    c = _ctrl(123.0)
    c.reset()
    assert c.integral == 0.0


def test_schritt_ohne_begrenzung():
    c = _ctrl(0.0)
    out = c.calculate(pi.PiStep(400, 30, 800, 1.0, 0.1), 130)
    # Fehler 100: P 100 + I 10
    assert out == 510.0
    assert c.integral == pytest.approx(100.0)


def test_back_calculation_bei_begrenzung():
    c = _ctrl(0.0)
    out = c.calculate(pi.PiStep(700, 0, 800, 1.0, 0.1), 1000)
    # Fehler auf 100 bis zum Limit begrenzt, Ergebnis geklemmt auf 800
    assert out == 800.0
    assert c.integral == pytest.approx((800 - 700 - 100 * 1.0) / 0.1)


def test_ohne_i_faktor_bleibt_integral_null():
    c = _ctrl(0.0)
    for _ in range(5):
        c.calculate(pi.PiStep(400, 0, 800, 0.5, 0.0), 100)
    assert c.integral == 0.0
    # Erhöhen des I-Faktors: nur der Fehler dieses Schritts zählt, kein Sprung.
    out = c.calculate(pi.PiStep(400, 0, 800, 0.5, 0.5), 100)
    assert out == pytest.approx(400 + 100 * 0.5 + 100 * 0.5)


def test_limit_auf_geraetemaximum_gedeckelt():
    c = _ctrl(0.0)
    out = c.calculate(pi.PiStep(0, 0, 5000, 1.0, 0.0), 5000)
    assert out == pi.DEVICE_MAX_POWER
    assert abs(c.integral) <= pi.DEVICE_MAX_POWER


def test_integral_an_der_geraetegrenze_geklemmt():
    """Mit I-Faktor > 0 und Limit über dem Gerätemaximum klemmt die Back-Calculation an DEVICE_MAX_POWER."""
    c = _ctrl(0.0)
    out = c.calculate(pi.PiStep(0, 0, 5000, 0.0, 0.01), 5000)
    assert out == pytest.approx(pi.DEVICE_MAX_POWER * 0.01)  # Fehler auf das Gerätemaximum begrenzt
    assert c.integral == pi.DEVICE_MAX_POWER


def test_anteil_skaliert_fehler():
    out = _ctrl().calculate(pi.PiStep(400, 30, 800, 1.0, 0.0, 0.5), 130)
    assert out == 450.0
