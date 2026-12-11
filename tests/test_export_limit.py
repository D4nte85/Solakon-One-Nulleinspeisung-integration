"""Export-Limit-Abgleich im Regelzyklus: Warnung ohne zugeordnete Export-Limit-Entität."""
from __future__ import annotations

import pytest

from tests import repro


def _zustand(modus: str) -> dict:
    szenario = {
        "titel": "Export-Limit-Abgleich ohne Entität",
        "netz": 100,
        "instanzen": [{"prefix": "a", "export_limit": False,
                       "settings": {"regulation_enabled": True, "export_limit_mode": modus},
                       "sensoren": {"soc": 60, "modus": "1"}}],
        "schritte": [{"nach": 0}],
        "erwartet": [{"kein_log": "Fehler in Regelschleife"}],
    }
    rec, ergebnisse = repro.spiele(szenario)
    assert all(ok for ok, _ in ergebnisse), ergebnisse
    return rec["steps"][-1]["state"]["a"]


@pytest.mark.parametrize("modus, warnt", [("off", False), ("fixed", True), ("hard_limits", True)])
def test_warnung_ohne_export_limit_entitaet(modus, warnt):
    msgs = [msg[0] for msg in _zustand(modus)["last_error_msgs"]]
    assert ("warn_export_limit_unassigned" in msgs) is warnt
