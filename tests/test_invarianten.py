"""Prüft die Verhaltensregeln aus `invarianten.py` über alle Charakterisierungsszenarien.

Gezählt werden nur Regelläufe mit konsistentem Start. Eine Regel mit offener Bugfix-Seite
steht in OFFEN und muss rot sein (strikt erwarteter Fehlschlag); wird sie grün, ist der
Eintrag zu entfernen.
"""
from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from tests import invarianten as inv

OFFEN: dict[str, str] = {}


@pytest.fixture(scope="module")
def befunde():
    return inv.pruefen()


@pytest.mark.parametrize("regel", sorted(inv.REGELN))
def test_regel(befunde, regel):
    treffer = [t[:4] for t in befunde.get(regel, []) if t[4]]
    if regel in OFFEN:
        assert treffer, f"als offen markiert, aber ohne Verstoß — Eintrag in OFFEN entfernen ({OFFEN[regel]})"
        pytest.xfail(f"offener Fehler {OFFEN[regel]}: {len(treffer)} Verstöße")
    assert not treffer, "\n".join(map(str, treffer[:10]))


def test_e3():
    treffer = inv.e3_befunde()
    assert not treffer, "\n".join(map(str, treffer[:10]))


def _gesperrtes_ladeende() -> inv.Ctx:
    """Regellauf des Repros zum Lade-Ende in der Tarifsperre, in dem Fall H feuert."""
    from tests import repro
    szenario = repro.lade(Path(__file__).parent / "repro" / "fix-2026-11-16-ladeende-in-tarifsperre-entlaedt.yaml")
    spec = {**repro.spec_aus(szenario), "id": "ladeende-tarifsperre"}
    ctx = [c for c in inv.kontexte("repro", spec) if inv._fall_neu(c, "H")]
    assert ctx, "Repro ohne Fall H"
    return ctx[0]


def test_j7_haelt_im_repro_und_schlaegt_bei_verstoss_an():
    c = _gesperrtes_ladeende()
    assert inv.j7(c) is None
    assert inv.j7(dataclasses.replace(c, flags={**c.flags, "cycle_active": True}))
    assert inv.j7(dataclasses.replace(c, flags={**c.flags, "resting": False}))
    schreiben = ("call", "number", "set_value", c.e(inv.C.CONF_ACTIVE_POWER), 300)
    assert inv.j7(dataclasses.replace(c, aufrufe=[*c.aufrufe, schreiben]))


def test_j8_haelt_im_repro_und_schlaegt_bei_verstoss_an():
    from tests import repro
    szenario = repro.lade(Path(__file__).parent / "repro" / "feat-2026-12-26-nur-pv-direktnutzung.yaml")
    spec = {**repro.spec_aus(szenario), "id": "nur-pv-direktnutzung"}
    alle = list(inv.kontexte("repro", spec))
    assert [inv._in_zone2_gehalten(c) for c in alle] == [True, True, False, True]
    for c in alle:
        for regel in inv.REGELN:
            assert inv.verstoss(regel, c) is None, regel
    for flag in ("cycle_active", "forecast.zone1_forced", "discharge_locked"):
        assert inv.j8(dataclasses.replace(alle[0], flags={**alle[0].flags, flag: True}))


def test_k5_haelt_im_modus_aus_und_schlaegt_bei_schreibbefehl_an():
    """Die Golden-Szenarien führen den Modus Aus nur ohne Export-Limit-Entität; geprüft wird am Repro."""
    from tests import repro
    szenario = repro.lade(Path(__file__).parent / "repro" / "review-2026-12-11-export-limit-abgleich-im-betrieb.yaml")
    spec = {**repro.spec_aus(szenario), "id": "export-limit-im-betrieb"}
    aus = [c for c in inv.kontexte("repro", spec) if c.settings.get(inv.C.S_EXPORT_LIMIT_MODE) == inv.C.EXPORT_LIMIT_OFF]
    assert len(aus) == 2
    for c in aus:
        assert inv.k5(c) is None
        schreiben = ("call", "number", "set_value", c.e(inv.C.CONF_EXPORT_LIMIT), 700)
        assert inv.k5(dataclasses.replace(c, aufrufe=[*c.aufrufe, schreiben]))


def _mit_flags(c: inv.Ctx, **kw) -> inv.Ctx:
    return dataclasses.replace(c, flags={**c.flags, **kw})


def _mit_zuteilung_aller(c: inv.Ctx, wert: float) -> inv.Ctx:
    alle = {p: (cfg, {**fl, "allocated_power": wert} if fl.get("allocated_power") is not None else fl, nach)
            for p, (cfg, fl, nach) in c.alle.items()}
    return dataclasses.replace(c, alle=alle)


def _erster(regel, verstoss):
    """Erster Regellauf aus `multi`, in dem `regel` hält und nach `verstoss` anschlägt."""
    from tests import scenarios
    for spec in scenarios.generate("multi"):
        for c in inv.kontexte("multi", spec):
            if inv.REGELN[regel](c) is None and inv.REGELN[regel](verstoss(c)):
                return c
    raise AssertionError(f"kein Regellauf, in dem {regel} greift")


@pytest.mark.parametrize("regel, verstoss", [
    ("f3", lambda c: _mit_zuteilung_aller(c, 10_000)),
    ("k1", lambda c: _mit_flags(c, allocated_power=10_000)),
    ("k1", lambda c: dataclasses.replace(
        _mit_flags(c, surplus_active=False, allocated_power=c.settings[inv.C.S_HARD_LIMIT_Z0]),
        flags_vorher={**c.flags_vorher, "surplus_active": True})),
    ("k2", lambda c: _mit_flags(c, resting=True, allocated_power=100)),
    ("k9", lambda c: _mit_flags(c, allocated_power=(c.flags["allocated_power"] or 0) + 50)),
])
def test_regel_schlaegt_an(regel, verstoss):
    _erster(regel, verstoss)
