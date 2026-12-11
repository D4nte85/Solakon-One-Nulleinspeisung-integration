"""Übersetzungsdateien: gleiche Schlüssel in jeder Sprache, Schlüsselform wie hassfest, ENUM-Optionen übersetzt."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests import harness as h

KOMPONENTE = Path(__file__).parent.parent / "custom_components" / "solakon_nulleinspeisung"


def _schluessel(daten: dict, praefix: str = "") -> set[str]:
    ergebnis = set()
    for k, v in daten.items():
        if isinstance(v, dict):
            ergebnis |= _schluessel(v, f"{praefix}{k}.")
        else:
            ergebnis.add(f"{praefix}{k}")
    return ergebnis


@pytest.mark.parametrize("links, rechts", [
    ("translations/de.json", "translations/en.json"),
    ("frontend/panel.de.json", "frontend/panel.en.json"),
    ("strings.json", "translations/en.json"),
])
def test_gleiche_schluessel(links, rechts):
    a = _schluessel(json.loads((KOMPONENTE / links).read_text(encoding="utf-8")))
    b = _schluessel(json.loads((KOMPONENTE / rechts).read_text(encoding="utf-8")))
    assert not a - b, f"nur in {links}: {sorted(a - b)}"
    assert not b - a, f"nur in {rechts}: {sorted(b - a)}"


# Regel aus hassfest (translations): Schlüssel nur [a-z0-9-_], nicht mit - oder _ am Rand.
SCHLUESSEL = re.compile(r"[a-z0-9]([a-z0-9_-]*[a-z0-9])?")


@pytest.mark.parametrize("datei", ["strings.json", "translations/de.json", "translations/en.json"])
def test_schluesselform(datei):
    daten = json.loads((KOMPONENTE / datei).read_text(encoding="utf-8"))
    falsch = [s for s in _schluessel(daten) if not all(SCHLUESSEL.fullmatch(t) for t in s.split("."))]
    assert not falsch, f"{datei}: {sorted(falsch)}"


@pytest.mark.parametrize("sensor, optionen", [
    ("active_fall", "FALL_KEYS"),
    ("operating_state", "OPERATING_STATES"),
    ("mode_label", "MODE_KEYS"),
    ("charge_session", "CHARGE_SESSIONS"),
])
def test_enum_optionen_uebersetzt(sensor, optionen):
    zustaende = json.loads((KOMPONENTE / "strings.json").read_text(encoding="utf-8"))
    zustaende = zustaende["entity"]["sensor"][sensor]["state"]
    assert set(getattr(h.const, optionen)) == set(zustaende)


@pytest.mark.parametrize("datei", ["strings.json", "translations/de.json", "translations/en.json"])
def test_select_optionen_uebersetzt(datei):
    """Die Zustände der Select-Entität des Export-Limit-Abgleichs decken genau `EXPORT_LIMIT_MODES` ab."""
    daten = json.loads((KOMPONENTE / datei).read_text(encoding="utf-8"))
    zustaende = daten["entity"]["select"][h.const.S_EXPORT_LIMIT_MODE]["state"]
    assert set(h.const.EXPORT_LIMIT_MODES) == set(zustaende)



@pytest.mark.parametrize("datei", ["strings.json", "translations/de.json", "translations/en.json"])
@pytest.mark.parametrize("flow", ["config", "options"])
def test_entitaeten_schritt_mit_doku_link(datei, flow):
    """Beide Flows zeigen den Schritt `entities` mit `hint` aus `description_placeholders`."""
    schritt = json.loads((KOMPONENTE / datei).read_text(encoding="utf-8"))[flow]["step"]["entities"]
    assert "{hint}" in schritt.get("description", "")
