"""Textbausteine für Zonen-, Modus-, Aktions- und Fehlermeldungen in DE und EN."""
from __future__ import annotations

import json
import logging
from pathlib import Path

DEFAULT_LANGUAGE = "en"

_LOGGER = logging.getLogger(__name__)
# Schlüssel, zu denen schon eine Warnung im Log steht.
_WARNED: set[str] = set()

# Textbaustein als (Schlüssel, Parameter), erst beim Anzeigen übersetzt.
Msg = tuple[str, dict[str, object]]

_TEXTS: dict[str, dict[str, str]] = {
    # ── Zonen-Label ──────────────────────────────────────────────────────────
    # Langform, geht als Attribut zone_label an die Entitäten.
    "zone_init": {
        "de": "Initialisierung…",
        "en": "Initialising…",
    },
    "zone_0": {
        "de": "Zone 0 — Surplus",
        "en": "Zone 0 — Surplus export",
    },
    "zone_1": {
        "de": "Zone 1 — Aggressive Entladung",
        "en": "Zone 1 — Aggressive discharge",
    },
    "zone_2": {
        "de": "Zone 2 — Batterieschonend",
        "en": "Zone 2 — Battery-friendly",
    },
    "zone_3": {
        "de": "Zone 3 — Sicherheitsstopp",
        "en": "Zone 3 — Safety stop",
    },

    # ── Letzte Aktion ────────────────────────────────────────────────────────
    "act_integral_reset": {
        "de": "Integral manuell zurückgesetzt",
        "en": "Integral reset manually",
    },
    "act_output_rewritten": {
        "de": "Ausgang {actual:.0f} W statt {limit:.0f} W — neu geschrieben",
        "en": "Output {actual:.0f} W instead of {limit:.0f} W — rewritten",
    },
    "act_output_recovery": {
        "de": "Ausgang {actual:.0f} W statt {limit:.0f} W — zurück in den Ruhezustand",
        "en": "Output {actual:.0f} W instead of {limit:.0f} W — back to rest",
    },
    "act_zone0_output": {
        "de": "Zone 0: Ausgangsleistung → {power:.0f} W",
        "en": "Zone 0: output → {power:.0f} W",
    },
    "act_ac_setpoint": {
        "de": "AC-Laden: {frm:.0f} → {to:.0f} W",
        "en": "AC charging: {frm:.0f} → {to:.0f} W",
    },
    "act_tariff_power": {
        "de": "Tarif-Laden: {power:.0f} W",
        "en": "Tariff charging: {power:.0f} W",
    },
    "act_grid_charge_power": {
        "de": "Netz-Laden: {power:.0f} W",
        "en": "Grid charging: {power:.0f} W",
    },
    "act_pi": {
        "de": "PI: {frm:.0f} → {to:.0f} W",
        "en": "PI: {frm:.0f} → {to:.0f} W",
    },
    "act_pi_sister_charging": {
        "de": "Zone 1: Batterieentladung gesperrt — Schwesterinstanz lädt (PI: {frm:.0f} → {to:.0f} W)",
        "en": "Zone 1: battery discharge blocked — sister instance charging (PI: {frm:.0f} → {to:.0f} W)",
    },
    "act_discharge_setpoint": {
        "de": "Stellwert: {frm:.0f} → {to:.0f} W",
        "en": "Setpoint: {frm:.0f} → {to:.0f} W",
    },
    "act_discharge_setpoint_sister_charging": {
        "de": "Zone 1: Batterieentladung gesperrt — Schwesterinstanz lädt (Stellwert: {frm:.0f} → {to:.0f} W)",
        "en": "Zone 1: battery discharge blocked — sister instance charging (setpoint: {frm:.0f} → {to:.0f} W)",
    },
    "act_zone1_sister_charging": {
        "de": "Zone 1: Batterieentladung gesperrt — Schwesterinstanz lädt",
        "en": "Zone 1: battery discharge blocked — sister instance charging",
    },
    "act_pi_house_priority": {
        "de": "Zone 1: auf PV gedeckelt — Zielladen mit Hausvorrang (PI: {frm:.0f} → {to:.0f} W)",
        "en": "Zone 1: capped to PV — target charging with house priority (PI: {frm:.0f} → {to:.0f} W)",
    },
    "act_discharge_setpoint_house_priority": {
        "de": "Zone 1: auf PV gedeckelt — Zielladen mit Hausvorrang (Stellwert: {frm:.0f} → {to:.0f} W)",
        "en": "Zone 1: capped to PV — target charging with house priority (setpoint: {frm:.0f} → {to:.0f} W)",
    },
    "act_zone1_house_priority": {
        "de": "Zone 1: auf PV gedeckelt — Zielladen mit Hausvorrang",
        "en": "Zone 1: capped to PV — target charging with house priority",
    },
    "act_surplus_on": {
        "de": "Zone 0: Surplus aktiviert",
        "en": "Zone 0: surplus activated",
    },
    "act_surplus_off": {
        "de": "Zone 0: Surplus beendet",
        "en": "Zone 0: surplus ended",
    },
    "act_fall_a_forced": {
        "de": "Fall A: Zone 1 Start forciert (SOC {soc:.0f}%, PV-Vorhersage gut)",
        "en": "Case A: Zone 1 start forced (SOC {soc:.0f}%, good PV forecast)",
    },
    "act_fall_a": {
        "de": "Fall A: Zone 1 Start (SOC {soc:.0f}%)",
        "en": "Case A: Zone 1 start (SOC {soc:.0f}%)",
    },
    "act_fall_b": {
        "de": "Fall B: Zone 3 Stop (SOC {soc:.0f}%)",
        "en": "Case B: Zone 3 stop (SOC {soc:.0f}%)",
    },
    "act_fall_c": {
        "de": "Fall C: Zone 3 Absicherung",
        "en": "Case C: Zone 3 safeguard",
    },
    "act_fall_d": {
        "de": "Fall D: Recovery",
        "en": "Case D: recovery",
    },
    "act_fall_e": {
        "de": "Fall E: Zone 2 Start",
        "en": "Case E: Zone 2 start",
    },
    "act_fall_f": {
        "de": "Fall F: Nachtabschaltung",
        "en": "Case F: night shutdown",
    },
    "act_fall_g": {
        "de": "Fall G: AC Laden Start",
        "en": "Case G: AC charging start",
    },
    "act_fall_h": {
        "de": "Fall H: AC Laden Ende",
        "en": "Case H: AC charging end",
    },
    "act_fall_i": {
        "de": "Fall I: Safety-Korrektur (Modus 3 ohne Lade-Session)",
        "en": "Case I: safety correction (mode 3 without charging session)",
    },
    "act_fall_i_session": {
        "de": "Fall I: Safety-Korrektur (Lade-Session ohne Modus 3)",
        "en": "Case I: safety correction (charging session without mode 3)",
    },
    "act_fall_gt": {
        "de": "Fall GT: Tarif-Laden (Preis {price:.4g})",
        "en": "Case GT: tariff charging (price {price:.4g})",
    },
    "act_fall_ht": {
        "de": "Fall HT: Tarif-Laden beendet",
        "en": "Case HT: tariff charging ended",
    },
    "act_fall_tm": {
        "de": "Fall TM: Tarifsperre (Preis {price:.4g})",
        "en": "Case TM: tariff lock (price {price:.4g})",
    },
    "act_fall_pv": {
        "de": "Fall PV: Zyklus beendet — Nur PV-Direktnutzung (SOC {soc:.0f}%)",
        "en": "Case PV: cycle ended — PV direct use only (SOC {soc:.0f}%)",
    },
    "act_fall_ze": {
        "de": "Fall ZE: Ziel-SOC erreicht (SOC {soc:.0f}%) — Entladepause",
        "en": "Case ZE: target SOC reached (SOC {soc:.0f}%) — discharge pause",
    },
    "act_fall_gn": {
        "de": "Fall GN: Netz-Laden Start (SOC {soc:.0f}%)",
        "en": "Case GN: grid charging start (SOC {soc:.0f}%)",
    },
    "act_fall_hn": {
        "de": "Fall HN: Netz-Laden beendet",
        "en": "Case HN: grid charging ended",
    },
    "act_fall_zb": {
        "de": "Fall ZB: Batterievorrang (SOC {soc:.0f}%)",
        "en": "Case ZB: battery priority (SOC {soc:.0f}%)",
    },

    # ── Harte Fehler ─────────────────────────────────────────────────────────
    "err_soc_zone1_zone3": {
        "de": "SOC-Limits ungültig (Zone1 muss > Zone3)",
        "en": "SOC limits invalid (Zone 1 must be > Zone 3)",
    },
    "err_soc_surplus_zone1": {
        "de": "SOC-Limits ungültig (Überschuss-Schwelle muss > Zone1)",
        "en": "SOC limits invalid (surplus threshold must be > Zone 1)",
    },
    "err_soc_zone1_force": {
        "de": "SOC-Limits ungültig (Nacht-Forcierung-Mindest-SOC muss zwischen Zone3 und Zone1 liegen)",
        "en": "SOC limits invalid (Night forcing minimum SOC must lie between Zone 3 and Zone 1)",
    },
    "err_core_sensor": {
        "de": "Sensor {sensor!r} nicht verfügbar oder ohne Zahlenwert",
        "en": "Sensor {sensor!r} unavailable or not numeric",
    },
    "err_mode_select": {
        "de": "Modus-Selektor nicht verfügbar",
        "en": "Mode selector unavailable",
    },

    # ── Weiche Fehler ────────────────────────────────────────────────────────
    "err_surplus_forecast_no_sensor": {
        "de": "Surplus-Forecast: Kein Vorhersage-Sensor konfiguriert — Funktion inaktiv",
        "en": "Surplus forecast: no forecast sensor configured — function inactive",
    },
    "err_surplus_forecast_sensor_unavailable": {
        "de": "Surplus-Forecast: Sensor {sensor!r} nicht verfügbar",
        "en": "Surplus forecast: sensor {sensor!r} unavailable",
    },
    "err_surplus_forecast_sensor_not_numeric": {
        "de": "Surplus-Forecast: Sensor {sensor!r} liefert keinen Zahlenwert — Funktion inaktiv",
        "en": "Surplus forecast: sensor {sensor!r} has no numeric value — function inactive",
    },
    "err_surplus_forecast_sensor_wrong_domain": {
        "de": "Surplus-Forecast: Sensor {sensor!r} liefert keinen Zahlenwert (erlaubt sind sensor, input_number, number) — Funktion inaktiv",
        "en": "Surplus forecast: sensor {sensor!r} has no numeric value (allowed are sensor, input_number, number) — function inactive",
    },
    "err_exit_lock_no_sensor": {
        "de": "Austritts-Sperre: Kein Leistungs-Vorhersage-Sensor konfiguriert — Funktion inaktiv",
        "en": "Exit lock: no power forecast sensor configured — function inactive",
    },
    "err_exit_lock_sensor_unavailable": {
        "de": "Austritts-Sperre: Sensor {sensor!r} nicht verfügbar",
        "en": "Exit lock: sensor {sensor!r} unavailable",
    },
    "err_exit_lock_sensor_not_numeric": {
        "de": "Austritts-Sperre: Sensor {sensor!r} liefert keinen Zahlenwert — Funktion inaktiv",
        "en": "Exit lock: sensor {sensor!r} has no numeric value — function inactive",
    },
    "err_exit_lock_sensor_wrong_domain": {
        "de": "Austritts-Sperre: Sensor {sensor!r} liefert keinen Zahlenwert (erlaubt sind sensor, input_number, number) — Funktion inaktiv",
        "en": "Exit lock: sensor {sensor!r} has no numeric value (allowed are sensor, input_number, number) — function inactive",
    },
    "err_pv_forecast_no_sensor": {
        "de": "PV-Vorhersage: Kein Sensor konfiguriert — Funktion inaktiv",
        "en": "PV forecast: no sensor configured — function inactive",
    },
    "err_pv_forecast_sensor_unavailable": {
        "de": "PV-Vorhersage: Sensor {sensor!r} nicht verfügbar",
        "en": "PV forecast: sensor {sensor!r} unavailable",
    },
    "err_pv_forecast_sensor_not_numeric": {
        "de": "PV-Vorhersage: Sensor {sensor!r} liefert keinen Zahlenwert — Funktion inaktiv",
        "en": "PV forecast: sensor {sensor!r} has no numeric value — function inactive",
    },
    "err_pv_forecast_sensor_wrong_domain": {
        "de": "PV-Vorhersage: Sensor {sensor!r} liefert keinen Zahlenwert (erlaubt sind sensor, input_number, number) — Funktion inaktiv",
        "en": "PV forecast: sensor {sensor!r} has no numeric value (allowed are sensor, input_number, number) — function inactive",
    },
    "err_zone1_force_no_sensor": {
        "de": "Nacht-Forcierung: Kein PV-Vorhersage-Sensor konfiguriert — Funktion inaktiv",
        "en": "Night forcing: no PV forecast sensor configured — function inactive",
    },
    "err_zone1_force_sensor_unavailable": {
        "de": "Nacht-Forcierung: Sensor {sensor!r} nicht verfügbar",
        "en": "Night forcing: sensor {sensor!r} unavailable",
    },
    "err_zone1_force_sensor_not_numeric": {
        "de": "Nacht-Forcierung: Sensor {sensor!r} liefert keinen Zahlenwert — Funktion inaktiv",
        "en": "Night forcing: sensor {sensor!r} has no numeric value — function inactive",
    },
    "err_zone1_force_sensor_wrong_domain": {
        "de": "Nacht-Forcierung: Sensor {sensor!r} liefert keinen Zahlenwert (erlaubt sind sensor, input_number, number) — Funktion inaktiv",
        "en": "Night forcing: sensor {sensor!r} has no numeric value (allowed are sensor, input_number, number) — function inactive",
    },
    "err_tariff_no_sensor": {
        "de": "Tarif: Kein Preis-Sensor konfiguriert — Tarif-Funktion inaktiv",
        "en": "Tariff: no price sensor configured — tariff function inactive",
    },
    "err_tariff_sensor_unavailable": {
        "de": "Tarif: Preis-Sensor {sensor!r} nicht verfügbar",
        "en": "Tariff: price sensor {sensor!r} unavailable",
    },
    "err_tariff_sensor_not_numeric": {
        "de": "Tarif: Preis-Sensor {sensor!r} liefert keinen Zahlenwert — Tarif-Funktion inaktiv",
        "en": "Tariff: price sensor {sensor!r} has no numeric value — tariff function inactive",
    },
    "err_tariff_sensor_wrong_domain": {
        "de": "Tarif: Preis-Sensor {sensor!r} liefert keinen Zahlenwert (erlaubt sind sensor, input_number, number) — Tarif-Funktion inaktiv",
        "en": "Tariff: price sensor {sensor!r} has no numeric value (allowed are sensor, input_number, number) — tariff function inactive",
    },
    "err_tariff_cheap_sensor_unavailable": {
        "de": "Tarif: Günstig-Schwelle {sensor!r} nicht verfügbar — es gilt der Wert aus den Einstellungen",
        "en": "Tariff: cheap threshold {sensor!r} unavailable — the value from the settings applies",
    },
    "err_tariff_cheap_sensor_not_numeric": {
        "de": "Tarif: Günstig-Schwelle {sensor!r} liefert keinen Zahlenwert — es gilt der Wert aus den Einstellungen",
        "en": "Tariff: cheap threshold {sensor!r} has no numeric value — the value from the settings applies",
    },
    "err_tariff_cheap_sensor_wrong_domain": {
        "de": "Tarif: Günstig-Schwelle {sensor!r} liefert keinen Zahlenwert (erlaubt sind sensor, input_number, number) — es gilt der Wert aus den Einstellungen",
        "en": "Tariff: cheap threshold {sensor!r} has no numeric value (allowed are sensor, input_number, number) — the value from the settings applies",
    },
    "err_tariff_exp_sensor_unavailable": {
        "de": "Tarif: Teuer-Schwelle {sensor!r} nicht verfügbar — es gilt der Wert aus den Einstellungen",
        "en": "Tariff: expensive threshold {sensor!r} unavailable — the value from the settings applies",
    },
    "err_tariff_exp_sensor_not_numeric": {
        "de": "Tarif: Teuer-Schwelle {sensor!r} liefert keinen Zahlenwert — es gilt der Wert aus den Einstellungen",
        "en": "Tariff: expensive threshold {sensor!r} has no numeric value — the value from the settings applies",
    },
    "err_tariff_exp_sensor_wrong_domain": {
        "de": "Tarif: Teuer-Schwelle {sensor!r} liefert keinen Zahlenwert (erlaubt sind sensor, input_number, number) — es gilt der Wert aus den Einstellungen",
        "en": "Tariff: expensive threshold {sensor!r} has no numeric value (allowed are sensor, input_number, number) — the value from the settings applies",
    },

    # ── Warnungen aus Ausgangs-, Verteilungs- und Tarifprüfung ───────────────
    "warn_output_zero_unconfirmed": {
        "de": "Nullung der Ausgangsleistung nach {attempts} Versuchen nicht bestätigt (Ist: {actual:.0f} W)",
        "en": "Output zeroing not confirmed after {attempts} attempts (actual: {actual:.0f} W)",
    },
    "warn_write_failed": {
        "de": "Schreibbefehl {entity} = {value} gescheitert: {error}",
        "en": "Write command {entity} = {value} failed: {error}",
    },
    "warn_export_limit_unassigned": {
        "de": "Export-Limit-Abgleich nicht auf Aus, aber keine Export-Limit-Entität zugeordnet oder verfügbar",
        "en": "Export limit sync not set to off, but no export limit entity assigned or available",
    },
    "warn_output_stuck": {
        "de": "Ausgang bleibt bei {actual:.0f} W statt {limit:.0f} W — zurück in den Ruhezustand",
        "en": "Output stays at {actual:.0f} W instead of {limit:.0f} W — back to rest",
    },
    "warn_dist_soc_switch_sensor": {
        "de": "Verteilung (SOC-Switch): SOC-Sensor einer Instanz nicht verfügbar — auf Gleichverteilung zurückgefallen",
        "en": "Distribution (SOC switch): SOC sensor of one instance unavailable — fell back to equal distribution",
    },
    "warn_dist_capacity_sensor": {
        "de": "Verteilung: Kapazitätssensor einer Instanz nicht verfügbar — auf SOC-Gewichtung zurückgefallen",
        "en": "Distribution: capacity sensor of one instance unavailable — fell back to SOC weighting",
    },
    "warn_dist_soc_sensor": {
        "de": "Verteilung: SOC-Sensor einer anderen Instanz nicht verfügbar — auf Gleichverteilung zurückgefallen",
        "en": "Distribution: SOC sensor of another instance unavailable — fell back to equal distribution",
    },
    "warn_ac_dist_capacity_sensor": {
        "de": "AC-Verteilung: Kapazitätssensor einer Instanz nicht verfügbar — auf SOC-Gewichtung zurückgefallen",
        "en": "AC distribution: capacity sensor of one instance unavailable — fell back to SOC weighting",
    },
    "warn_ac_dist_soc_sensor": {
        "de": "AC-Verteilung: SOC-Sensor einer anderen Instanz nicht verfügbar — auf Gleichverteilung zurückgefallen",
        "en": "AC distribution: SOC sensor of another instance unavailable — fell back to equal distribution",
    },
    "warn_tariff_unit": {
        "de": "Tarif: Preis {price:g} passt nicht zur Günstig-Schwelle {cheap:g} ct/kWh — Sensor liefert vermutlich €/kWh",
        "en": "Tariff: price {price:g} does not match the cheap threshold {cheap:g} ct/kWh — sensor probably reports €/kWh",
    },

    # ── Benachrichtigung beim Laden ──────────────────────────────────────────
    "settings_reset_title": {
        "de": "Solakon ONE: Einstellungen zurückgesetzt ({scope})",
        "en": "Solakon ONE: settings reset ({scope})",
    },
    "settings_reset_body": {
        "de": "Ungültige gespeicherte Werte wurden auf den Standardwert gesetzt: {items}",
        "en": "Invalid stored values were reset to their default: {items}",
    },
    "dist_scope": {
        "de": "Verteilung {grid}",
        "en": "distribution {grid}",
    },
}


def _warn_once(tag: str, msg: str, *args: object) -> None:
    """Warnung ins Log, je `tag` nur einmal."""
    if tag in _WARNED:
        return
    _WARNED.add(tag)
    _LOGGER.warning(msg, *args)


def _load_mode_texts() -> None:
    """Modus-Label aus translations/<lang>.json nach _TEXTS übernehmen.

    Die Zustandstexte des Sensors "Betriebsmodus" werden unter "mode_<key>"
    eingehängt und von translate() wie jeder andere Text aufgelöst. Fehlt eine
    Datei oder ein Schlüssel, bleibt der Rohschlüssel stehen und eine Warnung steht im Log.
    """
    ordner = Path(__file__).parent / "translations"
    for sprache in ("de", "en"):
        try:
            daten = json.loads((ordner / f"{sprache}.json").read_text(encoding="utf-8"))
            zustaende = daten["entity"]["sensor"]["mode_label"]["state"]
        except (OSError, ValueError, KeyError) as err:
            _warn_once(f"file:{sprache}", "Solakon: Modustexte aus %s.json nicht lesbar: %s", sprache, err)
            continue
        for zustand, text in zustaende.items():
            _TEXTS.setdefault(f"mode_{zustand}", {})[sprache] = text


_load_mode_texts()


def translate(language: str, key: str, **params: object) -> str:
    """Text zu `key` in `language`, mit Rückfall auf Englisch und auf den Schlüssel."""
    texts = _TEXTS.get(key)
    if texts is None:
        return key
    template = texts.get((language or "").split("-")[0].lower()) or texts[DEFAULT_LANGUAGE]
    try:
        return template.format(**params)
    except (KeyError, IndexError, ValueError) as err:
        _warn_once(key, "Solakon: Text %s nicht formatierbar (%r), Vorlage bleibt stehen", key, err)
        return template


def translate_msgs(language: str, msgs: list[Msg]) -> str:
    """Bausteine (Schlüssel, Parameter) in `language` übersetzt, mit " • " verkettet."""
    return " • ".join(translate(language, key, **params) for key, params in msgs)
