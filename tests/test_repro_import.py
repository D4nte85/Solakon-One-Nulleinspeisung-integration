"""Szenario-Gerüst aus einem HA-Verlauf: Regelschritte je Änderung des Netzsensors oder im Raster."""
import pytest

from tests import repro_import as ri


def test_takt_netz_behaelt_aenderungen_nach_der_letzten_netzaenderung():
    zeilen = [(0.0, "netz", 100), (10.0, "a.soc", 50), (20.0, "netz", 200), (30.0, "a.soc", 49)]
    szenario = ri.baue(zeilen, von=0.0, bis=None, takt="netz", einheiten={})
    assert [s["setzen"] for s in szenario["schritte"]] == [{"a.soc": 50, "netz": 200}, {"a.soc": 49}]


def test_takt_raster_legt_schritte_im_sekundenabstand_an():
    zeilen = [(0.0, "netz", 100), (4.0, "netz", 150), (12.0, "a.soc", 49), (13.0, "netz", 200)]
    szenario = ri.baue(zeilen, von=0.0, bis=15.0, takt="5", einheiten={})
    assert [(s["nach"], s["setzen"]) for s in szenario["schritte"]] == [
        (5.0, {"netz": 150}), (5.0, {}), (5.0, {"a.soc": 49, "netz": 200})]


def test_startwerte_werden_instanz_sensoren_und_geteilte_sensoren():
    zeilen = [(0.0, "netz", 100), (0.0, "a.soc", 60), (0.0, "b.ist", 300), (0.0, "sensor.preis", 25.0),
              (5.0, "netz", 120)]
    szenario = ri.baue(zeilen, von=1.0, bis=None, takt="netz", einheiten={"sensor.preis": "ct/kWh"})
    assert szenario["netz"] == 100
    assert [(i["prefix"], i["sensoren"]) for i in szenario["instanzen"]] == [("a", {"soc": 60}), ("b", {"ist": 300})]
    assert szenario["sensoren"] == {"sensor.preis": {"wert": 25.0, "einheit": "ct/kWh"}}


def test_doppelte_zuordnung_bricht_ab(tmp_path, capsys):
    verlauf = tmp_path / "v.csv"
    verlauf.write_text("entity_id,state,last_changed\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ri.main([str(verlauf), "--map", "netz=sensor.a", "--map", "netz=sensor.b"])
    assert "netz mehrfach" in capsys.readouterr().err
