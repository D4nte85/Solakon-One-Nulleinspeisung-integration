"""Reproduktionsszenario abspielen: python tests/repro.py <szenario.yaml> [--still]

Ein Reproduktionsszenario beschreibt Ausgangszustand, Zeitschritte und erwartete
Beobachtungen eines Fehlervorgangs in YAML (Format: tests/README.md). Die Ausgabe
zeigt je Schritt gesetzte Sensoren, Schreibbefehle und geänderte Zustände, danach
das Ergebnis jeder Erwartung. Exit 0: alle Erwartungen erfüllt · 1: mindestens eine
nicht · 2: Szenario fehlerhaft.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import yaml  # noqa: E402

from tests import geraet  # noqa: E402
from tests import harness as h  # noqa: E402
from tests import scenarios  # noqa: E402

C = h.const

# Kurzname → Config-Schlüssel der Geräteseite und Standardwert
_GERAET = {
    "soc": (C.CONF_SOC_SENSOR, 50), "solar": (C.CONF_SOLAR_SENSOR, 0), "ist": (C.CONF_ACTUAL_SENSOR, 0),
    "countdown": (C.CONF_TIMEOUT_COUNTDOWN, 3000), "leistung": (C.CONF_ACTIVE_POWER, 0),
    "entladestrom": (C.CONF_DISCHARGE_CURRENT, 40), "timeout": (C.CONF_TIMEOUT_SET, 3599),
    "modus": (C.CONF_MODE_SELECT, "1"), "export": (C.CONF_EXPORT_LIMIT, 800),
}
_MUSTER = h.entry_data("{p}")
# Kurzname → (Entity-Muster, Standardeinheit, Standardwert) je Instanz; Muster aus harness.entry_data,
# Einheiten aus tests/geraet.py; die Kapazität liefert die Geräte-Integration nicht
INSTANZ_SENSOREN = {
    **{k: (_MUSTER[c], geraet.ENTITIES[c].einheit, std) for k, (c, std) in _GERAET.items()},
    "kapazitaet":   ("sensor.{p}_capacity", "kWh", 2.0),
}
FLAGS = ("cycle_active", "surplus_active", "solar_zero_entry_armed")


class SzenarioFehler(Exception):
    """Szenariodatei entspricht nicht dem Format."""


def zustand(wert, einheit=None) -> dict:
    """Sensorangabe (Zahl, Text, null oder {wert, einheit, alter}) als State-Dict."""
    if isinstance(wert, dict):
        unbekannt = set(wert) - {"wert", "einheit", "alter"}
        if unbekannt:
            raise SzenarioFehler(f"unbekannte Sensorfelder {sorted(unbekannt)}")
        out = zustand(wert.get("wert"), wert.get("einheit", einheit))
        if "alter" in wert:
            out["age"] = wert["alter"]
        return out
    if wert is None:
        return {"state": None}
    return {"state": wert, "attrs": {"unit_of_measurement": einheit} if einheit else {}}


def entity_id(schluessel: str, prefixe: list[str]) -> tuple[str, str | None]:
    """`netz`, `<prefix>.<kurzname>` oder volle Entity-ID → (Entity-ID, Standardeinheit)."""
    if schluessel == "netz":
        return "sensor.grid", "W"
    kopf, _, kurz = schluessel.partition(".")
    if kopf in prefixe and kurz in INSTANZ_SENSOREN:
        muster, einheit, _ = INSTANZ_SENSOREN[kurz]
        return muster.format(p=kopf), einheit
    if "." in schluessel and kopf not in prefixe:
        return schluessel, None
    raise SzenarioFehler(f"unbekannter Sensorschlüssel {schluessel!r}")


SZENARIO_FELDER = {"titel", "bezug", "offen", "sprache", "stunde", "netz", "sensoren", "verteilung",
                   "verteilung_netz", "instanzen", "schritte", "erwartet"}
INSTANZ_FELDER = {"prefix", "netzsensor", "settings", "flags", "gespeichert", "sensoren", "integral",
                  "folgt_ist", "folgt_ist_nach", "export_limit", "vorheriger_ist"}
ERWARTUNG_FELDER = {"schritt", "instanz", "zustand", "zustand_nicht", "aufruf", "kein_aufruf", "log", "kein_log"}
BEDINGUNG_FELDER = {"entity", "wert", "wert_min", "wert_max"}


def _nur_bekannte(feld: dict, erlaubt: set, wo: str) -> None:
    """Unbekannte Schlüssel sind ein Szenariofehler, kein stilles Ignorieren."""
    if unbekannt := set(feld) - erlaubt:
        raise SzenarioFehler(f"{wo}: unbekannte Felder {sorted(unbekannt)}")


def _pruefe_verteilung(dist: dict, wo: str) -> None:
    """Verteilungsschlüssel müssen in `DIST_SCHEMA` stehen oder Kapazitätsschlüssel sein."""
    unbekannt = {k for k in dist if k not in C.DIST_SCHEMA and not C.CAPACITY_KEY.fullmatch(k)}
    if unbekannt:
        raise SzenarioFehler(f"{wo}: unbekannte Verteilungsschlüssel {sorted(unbekannt)}")


def spec_aus(szenario: dict) -> dict:
    """Szenario-YAML in das Spec-Format von tests/scenarios.py übersetzen."""
    _nur_bekannte(szenario, SZENARIO_FELDER, "Szenario")
    instanzen = szenario.get("instanzen") or [{"prefix": "a"}]
    for inst in instanzen:
        _nur_bekannte(inst, INSTANZ_FELDER, f"Instanz {inst.get('prefix', 'a')}")
    prefixe = [i.get("prefix", "a") for i in instanzen]
    if prefixe[0] != "a":
        raise SzenarioFehler("die erste Instanz braucht prefix a")
    _pruefe_verteilung(szenario.get("verteilung") or {}, "verteilung")
    for netz, dist in (szenario.get("verteilung_netz") or {}).items():
        _pruefe_verteilung(dist, f"verteilung_netz {netz}")
    spec = {
        "language": szenario.get("sprache", "de"),
        "hour": szenario.get("stunde", 12),
        "grid": zustand(szenario.get("netz", 0), "W"),
        "dist": szenario.get("verteilung") or {},
        "has_dist_config": "verteilung" in szenario,
        "dist_other": szenario.get("verteilung_netz") or {},
        "soc_switch_state": None,
        "shared": {},
        "instances": [],
        "steps": [],
    }
    for schluessel, wert in (szenario.get("sensoren") or {}).items():
        eid, einheit = entity_id(schluessel, prefixe)
        spec["shared"][eid] = zustand(wert, einheit)
    for inst in instanzen:
        p = inst.get("prefix", "a")
        unbekannt = set(inst.get("sensoren") or {}) - set(INSTANZ_SENSOREN)
        if unbekannt:
            raise SzenarioFehler(f"Instanz {p}: unbekannte Sensoren {sorted(unbekannt)}")
        states = {}
        for kurz, (muster, einheit, standard) in INSTANZ_SENSOREN.items():
            states[muster.format(p=p)] = zustand((inst.get("sensoren") or {}).get(kurz, standard), einheit)
        settings = {**copy.deepcopy(C.SETTINGS_DEFAULTS), **(inst.get("settings") or {})}
        unbekannt = set(inst.get("settings") or {}) - set(C.SETTINGS_DEFAULTS)
        if unbekannt:
            raise SzenarioFehler(f"Instanz {p}: unbekannte Settings {sorted(unbekannt)}")
        gespeichert = inst.get("gespeichert", True)
        if not gespeichert and inst.get("flags"):
            raise SzenarioFehler(f"Instanz {p}: flags wirken nur mit gespeichert: true")
        unbekannt = set(inst.get("flags") or {}) - {*FLAGS, "charge_session"}
        if unbekannt:
            raise SzenarioFehler(f"Instanz {p}: unbekannte Flags {sorted(unbekannt)}")
        flags = {f: False for f in FLAGS}
        flags["charge_session"] = "none"
        flags.update(inst.get("flags") or {})
        spec["instances"].append({
            "prefix": p,
            "grid_sensor": inst.get("netzsensor", "sensor.grid"),
            "export_limit": inst.get("export_limit", True),
            "settings": settings,
            "flags": flags,
            "stored": gespeichert,
            "drop_flags": [],
            "integral": float(inst.get("integral", 0.0)),
            "prev_actual": float(inst.get("vorheriger_ist", 0.0)),
            "follow_actual": inst.get("folgt_ist", 1),
            "follow_delay": float(inst.get("folgt_ist_nach", 0)),
            "states": states,
        })
    for nr, schritt in enumerate(szenario.get("schritte") or [{}], 1):
        unbekannt = set(schritt) - {"nach", "setzen", "settings", "wer", "nach_aufruf", "schreibfehler"}
        if unbekannt:
            raise SzenarioFehler(f"Schritt {nr}: unbekannte Felder {sorted(unbekannt)}")
        if schritt.get("wer", "a") not in ("a", "all"):
            raise SzenarioFehler(f"Schritt {nr}: wer ist a oder all, nicht {schritt['wer']!r}")
        setzen = {}
        for schluessel, wert in (schritt.get("setzen") or {}).items():
            eid, einheit = entity_id(schluessel, prefixe)
            setzen[eid] = zustand(wert, einheit)
        step = {"advance": schritt.get("nach", 0), "set": setzen, "who": schritt.get("wer", "a")}
        if schritt.get("settings"):
            step["changes"] = schritt["settings"]
        if nach_aufruf := schritt.get("nach_aufruf"):
            unbekannt = set(nach_aufruf) - {"entity", "setzen"}
            if unbekannt or "entity" not in nach_aufruf:
                raise SzenarioFehler(f"Schritt {nr}: nach_aufruf braucht entity und setzen, unbekannt {sorted(unbekannt)}")
            ziel, _ = entity_id(nach_aufruf["entity"], prefixe)
            step["on_call"] = {ziel: {
                eid: zustand(wert, einheit)
                for eid, einheit, wert in (
                    (*entity_id(k, prefixe), w) for k, w in (nach_aufruf.get("setzen") or {}).items())
            }}
        if schreibfehler := schritt.get("schreibfehler"):
            eintraege = schreibfehler if isinstance(schreibfehler, list) else [schreibfehler]
            step["write_failures"] = {}
            for eintrag in eintraege:
                unbekannt = set(eintrag) - {"entity", "anzahl"}
                if unbekannt or "entity" not in eintrag:
                    raise SzenarioFehler(f"Schritt {nr}: schreibfehler braucht entity, unbekannt {sorted(unbekannt)}")
                ziel, _ = entity_id(eintrag["entity"], prefixe)
                if ziel in step["write_failures"]:
                    raise SzenarioFehler(f"Schritt {nr}: schreibfehler nennt {ziel} mehrfach")
                step["write_failures"][ziel] = eintrag.get("anzahl", True)
        spec["steps"].append(step)
    return spec


def _zahl_gleich(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return a == b


def _aufrufe(schritt_rec: dict, entity: str) -> list:
    return [ev[4] for ev in schritt_rec["events"] if ev[0] == "call" and ev[3] == entity]


def pruefe(erwartung: dict, rec: dict) -> tuple[bool, str]:
    """Eine Erwartung gegen das Protokoll prüfen → (erfüllt, Beschreibung mit Istwert).

    Alle Prüfarten einer Erwartung zählen; erfüllt ist sie nur, wenn jede erfüllt ist.
    """
    schritte = rec["steps"]
    auswahl = erwartung.get("schritt", "letzter")
    if auswahl == "alle":
        nummern = list(range(1, len(schritte) + 1))
    elif auswahl == "letzter":
        nummern = [len(schritte)]
    elif isinstance(auswahl, int) and 1 <= auswahl <= len(schritte):
        nummern = [auswahl]
    else:
        raise SzenarioFehler(f"ungültiger Schritt {auswahl!r}")
    _nur_bekannte(erwartung, ERWARTUNG_FELDER, "Erwartung")
    instanz = erwartung.get("instanz", "a")
    if instanz not in schritte[0]["state"]:
        raise SzenarioFehler(f"unbekannte Instanz {instanz!r}")
    ort = f"Schritt {auswahl}" if auswahl != "alle" else "alle Schritte"
    ergebnisse: list[tuple[bool, str]] = []

    for art, zeichen in (("zustand", "="), ("zustand_nicht", "≠")):
        if art not in erwartung:
            continue
        abweichend = []
        for nr in nummern:
            ist = schritte[nr - 1]["state"][instanz]
            for attr, soll in erwartung[art].items():
                if attr not in ist:
                    raise SzenarioFehler(f"unbekanntes Zustandsattribut {attr!r}")
                if _zahl_gleich(ist[attr], soll) != (art == "zustand"):
                    abweichend.append(f"{attr}={ist[attr]!r} (Schritt {nr})")
        text = f"{ort}, Instanz {instanz}: " + ", ".join(f"{k}{zeichen}{v!r}" for k, v in erwartung[art].items())
        ergebnisse.append((not abweichend, text + ("" if not abweichend else " — ist " + ", ".join(abweichend))))

    for art in ("aufruf", "kein_aufruf"):
        if art not in erwartung:
            continue
        bed = erwartung[art]
        _nur_bekannte(bed, BEDINGUNG_FELDER, art)
        entity = entity_id(bed["entity"], list(rec["steps"][0]["state"]))[0]
        werte = [w for nr in nummern for w in _aufrufe(schritte[nr - 1], entity)]
        passend = [w for w in werte
                   if ("wert" not in bed or _zahl_gleich(w, bed["wert"]))
                   and ("wert_max" not in bed or float(w) <= bed["wert_max"])
                   and ("wert_min" not in bed or float(w) >= bed["wert_min"])]
        grenzen = ", ".join(f"{z} {bed[k]}" for k, z in (("wert", "="), ("wert_min", "≥"), ("wert_max", "≤")) if k in bed)
        text = f"{ort}: {'ein' if art == 'aufruf' else 'kein'} Schreibbefehl auf {entity}" \
               + (f" {grenzen}" if grenzen else "") + f" — geschrieben: {werte or 'nichts'}"
        ergebnisse.append(((bool(passend) if art == "aufruf" else not passend), text))

    if "log" in erwartung:
        treffer = [r for r in rec["logs"] if erwartung["log"] in r[1]]
        ergebnisse.append((bool(treffer), f"Log enthält {erwartung['log']!r}" + ("" if treffer else " — nicht gefunden")))
    if "kein_log" in erwartung:
        treffer = [r for r in rec["logs"] if erwartung["kein_log"] in r[1]]
        ergebnisse.append((not treffer, f"Log ohne {erwartung['kein_log']!r}" + ("" if not treffer else " — gefunden")))
    if ergebnisse:
        return all(ok for ok, _ in ergebnisse), "; ".join(text for _, text in ergebnisse)
    raise SzenarioFehler(f"Erwartung ohne zustand/zustand_nicht/aufruf/kein_aufruf/log/kein_log: {erwartung}")


def lade(pfad: Path) -> dict:
    try:
        szenario = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SzenarioFehler(f"YAML: {exc}") from exc
    if not isinstance(szenario, dict) or not szenario.get("erwartet"):
        raise SzenarioFehler("Szenario braucht mindestens eine Erwartung unter `erwartet`")
    return szenario


def spiele(szenario: dict) -> tuple[dict, list[tuple[bool, str]]]:
    """Szenario ausführen → (Protokoll, Ergebnis je Erwartung)."""
    spec = spec_aus(szenario)
    rec = h.jsonable(h.run(scenarios._run_cycle_spec(spec)))
    return rec, [pruefe(e, rec) for e in szenario["erwartet"]]


def bericht(szenario: dict, rec: dict) -> list[str]:
    """Lesbarer Ablauf: je Schritt gesetzte Sensoren, Schreibbefehle, geänderte Zustände."""
    spec = spec_aus(szenario)
    zeilen = [f"# {szenario.get('titel', '(ohne Titel)')}"]
    vorher = {}
    zeit = 0
    for nr, (step, srec) in enumerate(zip(spec["steps"], rec["steps"]), 1):
        zeit += step["advance"]
        zeilen.append(f"\nSchritt {nr} · t={zeit} s · regelt: {step['who']}")
        for eid, st in step["set"].items():
            einheit = (st.get("attrs") or {}).get("unit_of_measurement", "") \
                if isinstance(st["state"], (int, float)) else ""
            zeilen.append(f"  gesetzt   {eid} = {st['state']} {einheit}".rstrip())
        if "changes" in step:
            zeilen.append(f"  Settings  {step['changes']}")
        for ev in srec["events"]:
            if ev[0] == "call":
                zeilen.append(f"  schreibt  {ev[3]} = {ev[4]}")
        for prefix, st in srec["state"].items():
            alt = vorher.get(prefix, {})
            geaendert = [f"{k}: {alt[k]!r} → {v!r}" for k, v in st.items()
                         if k in alt and alt[k] != v and not k.endswith("_ts")]
            if not alt:
                geaendert = [f"{k}={st[k]!r}" for k in ("active_fall", "display.operating_state", "display.zone",
                                                        "cycle_active", "resting", "last_error")]
            for g in geaendert:
                zeilen.append(f"  {prefix}         {g}")
        vorher = srec["state"]
    if rec["logs"]:
        zeilen.append("\nLog (WARNING und höher):")
        zeilen += [f"  {lvl} {msg}" for lvl, msg, *_ in rec["logs"]]
    return zeilen


def main(argv: list[str]) -> int:
    pfade = [a for a in argv if not a.startswith("--")]
    if len(pfade) != 1:
        print(__doc__)
        return 2
    try:
        szenario = lade(Path(pfade[0]))
        rec, ergebnisse = spiele(szenario)
    except SzenarioFehler as exc:
        print(f"Szenario fehlerhaft: {exc}")
        return 2
    if "--still" not in argv:
        print("\n".join(bericht(szenario, rec)))
        print()
    for ok, text in ergebnisse:
        print(f"{'✓' if ok else '✗'} {text}")
    erfuellt = all(ok for ok, _ in ergebnisse)
    print(f"\n{'Erwartungen erfüllt' if erfuellt else 'Erwartungen NICHT erfüllt'}"
          + (" (Szenario als offen markiert)" if szenario.get("offen") else ""))
    return 0 if erfuellt else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
