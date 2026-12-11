"""Panel und Schema: Zahlenfelder ohne eigene Grenzen, Mock-Antwort gleich get_schema."""
from __future__ import annotations

import asyncio
import json
import re

import pytest

from tests import harness as h

PANEL = (h.ROOT / "custom_components/solakon_nulleinspeisung/frontend/solakon-panel.js").read_text(encoding="utf-8")
MOCK = (h.ROOT / "index.html").read_text(encoding="utf-8")


def _schema() -> dict:
    sent = asyncio.run(h.ws_call(h.integration._ws_get_schema, h.FakeHass("de")))
    return json.loads(json.dumps(sent[0][2]))


def _layout_keys(art: str = "[a-z]+") -> set[str]:
    """Schlüssel aller Felder der Art `art` (Regex) im Layout, Vorlagen aufgelöst."""
    keys = set(re.findall(rf'\{{ *k: *"([a-z0-9_]+)", *t: *"{art}"', PANEL))
    feature = re.findall(rf'\{{ *k: *`\$\{{prefix\}}_([a-z_]+|\$\{{k\}})`, *t: *"{art}"', PANEL)
    for prefix, k in re.findall(r'sensorFeatureFields\("([a-z0-9_]+)", "([a-z]+)"\)', PANEL):
        keys.update(f"{prefix}_{k if t == '${k}' else t}" for t in feature)
    templates = re.findall(rf'\{{ *k: *`dyn_\$\{{prefix\}}_([a-z]+)`, *t: *"{art}"', PANEL)
    for prefix in re.findall(r'dynOffSection\("[a-z0-9_]+", "([a-z0-9_]+)"', PANEL):
        keys.update(f"dyn_{prefix}_{t}" for t in templates)
    return keys


def _num_keys() -> set[str]:
    """Schlüssel aller Zahlenfelder im Layout, Vorlagen aufgelöst."""
    return _layout_keys("num")


def test_layout_ohne_grenzen():
    assert not re.search(r"\b(min|max|step): *-?[\d.]", PANEL)


def test_zahlenfelder_im_schema():
    schema = _schema()
    fields = {**schema["distribution"], **schema["settings"]}
    keys = _num_keys()
    assert len(keys) >= 40
    assert sorted(k for k in keys if fields.get(k, {}).get("kind") not in ("int", "float")) == []
    assert sorted(k for k in keys if len(fields[k].get("ui") or ()) != 3) == []


def test_verteilungsseite_fuehrt_jedes_feld_der_verteilung():
    layout = set(re.findall(r'\{ *k: *"([a-z0-9_]+)", *t: *"[a-z]+", *lk:', PANEL))
    assert layout == set(_schema()["distribution"]) | {"capacity_sensor"}


def test_mock_antwortet_wie_get_schema():
    block = re.search(r"// SCHEMA-BEGIN\n *const SCHEMA = (.*);\n *// SCHEMA-END", MOCK)
    assert block and json.loads(block.group(1)) == _schema()


def test_jeder_ws_statusschluessel_wird_im_panel_gelesen():
    status_view = __import__(h.PKG + ".status_view", fromlist=["WS_STATUS_KEYS"])
    names = [n if isinstance(n, str) else n[0] for n in status_view.WS_STATUS_KEYS]
    ungelesen = [n for n in names if not re.search(rf"\.{n}\b|\b{n}:|\"{n}\"", PANEL)]
    assert ungelesen == []


# Settings, die das Panel außerhalb des Layouts schaltet: Regelung im Kopf, Ruhen im Debug-Tab.
AUSSER_LAYOUT = {h.const.S_REGULATION_ENABLED, h.const.S_REST_IN_DISCHARGE}


def test_jedes_setting_steht_im_layout():
    fehlt = set(h.const.SETTINGS_SCHEMA) - _layout_keys() - AUSSER_LAYOUT
    assert not fehlt, sorted(fehlt)
    assert AUSSER_LAYOUT.isdisjoint(_layout_keys())


@pytest.mark.parametrize("datei", ["panel.de.json", "panel.en.json"])
def test_auswahltexte_decken_die_auswahl_ab(datei):
    """`fields.<key>.c` jedes Auswahlfelds nennt genau dessen `choices`."""
    texte = json.loads((h.ROOT / "custom_components/solakon_nulleinspeisung/frontend" / datei).read_text(encoding="utf-8"))
    auswahl = {k: f.choices for k, f in h.const.SETTINGS_SCHEMA.items() if f.choices}
    assert auswahl
    for key, choices in auswahl.items():
        assert set(texte["fields"][key]["c"]) == set(choices), key
