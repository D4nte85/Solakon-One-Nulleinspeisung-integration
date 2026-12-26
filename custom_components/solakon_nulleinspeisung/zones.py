"""Zonenentscheidung: Regelzustand, Ruhezustand, Prognoselage, Surplus und Nachtabschaltung als Eingaben, dann welcher Fall in diesem Regelzyklus greift, ohne ihn auszuführen."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

from .const import (
    MODE_AC_CHARGE, MODE_DISABLED, MODE_DISCHARGE, SESSION_AC, SESSION_GRID, SESSION_NONE, SESSION_TARIFF,
    STATE_CYCLE, STATE_PV, STATE_SURPLUS,
)
from .schema import CycleSettings
from .tariff import TariffState

# Entladestrom in A je Regelzustand ohne Zyklus; der Zyklus nutzt den eingestellten Maximalstrom
# (`required_discharge`). Surplus: 2 A schalten den Ausgabepfad frei, der Output kommt aus der PV
# (siehe Hardware-Limitierungen im Wiki). Laden und PV-Betrieb: 0 A, die Batterie gibt nichts ab.
DISCHARGE_BY_STATE = {
    STATE_SURPLUS: 2.0, SESSION_TARIFF: 0.0, SESSION_GRID: 0.0, SESSION_AC: 0.0, STATE_PV: 0.0,
}


def control_state(surplus: bool, session: str, cycle: bool) -> str:
    """Regelzustand aus den Flags; es gilt surplus → Art der Lade-Session → cycle → pv."""
    if surplus:
        return STATE_SURPLUS
    if session != SESSION_NONE:
        return session
    if cycle:
        return STATE_CYCLE
    return STATE_PV


def charging_to_target(target_enabled: bool, soc: float, target_soc: float) -> bool:
    """Aufladen: Zielladen an und SOC unter dem Ziel-SOC."""
    return target_enabled and soc < target_soc


def rest_mode(rest_in_discharge: bool) -> str:
    """Modus des Ruhezustands: '1' mit `rest_in_discharge`, sonst '0'."""
    return MODE_DISCHARGE if rest_in_discharge else MODE_DISABLED


def at_rest(mode: str, rest_in_discharge: bool, resting: bool) -> bool:
    """True, wenn `mode` der Ruhemodus ist und die Instanz darin ruht.

    Modus '0' wird nur vom Ruhezustand geschrieben und gilt stets als Ruhe;
    in Modus '1' entscheidet `resting`.
    """
    return mode == rest_mode(rest_in_discharge) and (mode == MODE_DISABLED or resting)


def required_discharge(state: str, mode: str, discharge_max: int) -> float:
    """Entladestrom für den Regelzustand `state`.

    Im Zyklus gilt `discharge_max`. Im PV-Betrieb gilt 0 A nur in Modus '1' (Zone 2, Ruhe in
    Modus 1), in jedem anderen Modus `discharge_max`. Sonst der Wert aus DISCHARGE_BY_STATE.
    """
    if state == STATE_CYCLE or (state == STATE_PV and mode != MODE_DISCHARGE):
        return float(discharge_max)
    return DISCHARGE_BY_STATE[state]


@dataclass(frozen=True)
class ZoneInputs:
    """Messwerte, Settings-Schnappschuss, Preislage und Zustandsflags eines Regelzyklus."""

    cs: CycleSettings
    soc: float
    grid: float
    actual: float
    total_output: float
    mode: str
    new_surplus: bool
    ac_offset: float
    tariff: TariffState
    is_night: bool
    zone1_forced: bool
    surplus_active: bool
    session: str
    cycle_active: bool
    at_rest: bool
    charging_to_target: bool


@dataclass(frozen=True)
class FlagUpdate:
    """Zu setzende Zustandsflags eines Übergangs; None lässt das Flag unverändert."""

    cycle_active: bool | None = None
    surplus_active: bool | None = None
    session: str | None = None


@dataclass(frozen=True)
class Transition:
    """Zustandsübergang eines Falls für `_transition`: Integral, Flags, Output, Ziel.

    `flags` None lässt die Zustandsflags unverändert, `output` None die Ausgangsleistung;
    `wait=False` schreibt sie ohne Konvergenzwarten, 0 W mit Nachschreibversuchen.
    `mode` ist das Ziel, None schreibt keinen Modus; mit `rest` ist es der Ruhemodus und setzt
    `resting`. Der Timer schaltet genau mit einem geschriebenen Modus, mit `timer_first` vor dem Output.
    """

    reset_integral: bool = False
    flags: FlagUpdate | None = None
    output: float | None = None
    wait: bool = True
    ac_charge_mode: bool = False
    timer_first: bool = False
    mode: str | None = None
    rest: bool = False


@dataclass(frozen=True)
class FallDecision:
    """Getroffener Fall: Übergang, Aktionstext.

    `regulation_off` schaltet nach dem Übergang die Regelung über den Abschaltpfad ab.
    """

    name: str
    transition: Transition = field(default_factory=Transition)
    action: str = ""
    params: dict = field(default_factory=dict)
    regulation_off: bool = False


def _rest(inp: ZoneInputs, otherwise: str | None = None, when: bool = True) -> dict:
    """Ziel des Übergangs: Ruhemodus laut Schnappschuss, wenn `when`; sonst `otherwise` ohne Ruhezustand."""
    if when:
        return {"mode": rest_mode(inp.cs.rest_in_discharge), "rest": True}
    return {"mode": otherwise}


def _return_to_discharge(
    inp: ZoneInputs, flags: FlagUpdate | None = None, *, surplus: bool, session: bool = False,
    output: float | None = 0, keep_mode: bool = False,
) -> Transition:
    """Rückkehr in Modus 1 nach einem Fall: Übergang mit Integral-Reset, Ziel und Folgen der Sperre.

    Gesperrt bei Tarifsperre oder Batterievorrang nach dem Fall: Ruhezustand, Zyklus aus,
    Ausgangsleistung 0. Sonst mit `keep_mode` der bisherige Modus, außer Modus '3' ohne
    Lade-Session, der in Modus 1 zurückführt; ohne `keep_mode` Ruhezustand ohne Zyklus,
    mit Zyklus Modus 1.
    `flags`, `surplus` und `session` sind die Flags, Surplus und Lade-Session nach dem Fall;
    eine laufende Lade-Session sperrt nicht.
    """
    locked = not session and (
        inp.tariff.discharge_locked(False, surplus)
        or (inp.charging_to_target and inp.cs.battery_priority)
    )
    if locked:
        target = _rest(inp)
        flags = dataclasses.replace(flags or FlagUpdate(), cycle_active=False)
        output = 0
    elif keep_mode:
        stray_ac = inp.mode == MODE_AC_CHARGE and not session
        target = {"mode": MODE_DISCHARGE if stray_ac else None}
    else:
        target = _rest(inp, MODE_DISCHARGE, not inp.cycle_active)
    return Transition(reset_integral=True, flags=flags, output=output, **target)


def _end_charge(name: str, action_key: str, inp: ZoneInputs) -> FallDecision:
    """Lade-Session beenden: Rückkehr in Modus 1 mit Ausgangsleistung 0, Aktionstext."""
    return FallDecision(name, _return_to_discharge(
        inp, FlagUpdate(session=SESSION_NONE), surplus=inp.surplus_active,
    ), action_key)


@dataclass(frozen=True)
class ForecastFlags:
    """Prognoselage eines Zyklus: Zone-0-Forcierung, Austritts-Sperre, Zone-1-Nacht-Forcierung."""

    surplus_forced: bool
    exit_lock: bool
    zone1_forced: bool


def forecast_flags(cs: CycleSettings, feature: dict[str, float | None], solar: float, soc: float) -> ForecastFlags:
    """Prognoselage aus den Prognosewerten in `feature` und den Schwellen aus `cs`.

    Ein fehlender Wert (None) setzt sein Flag nicht, Nur PV-Direktnutzung die Nacht-Forcierung nie.
    """
    surplus_forecast, surplus_lock = feature["surplus_forecast"], feature["surplus_lock"]
    zone1_force = feature["zone1_force"]
    # Forcierung nur solange die PV das Ausgangslimit übersteigt und der
    # SOC über der Zone-3-Schutzgrenze liegt.
    surplus_forced = surplus_forecast is not None and (
        surplus_forecast >= cs.surplus_forecast_threshold
        and solar > cs.hard_limit_z0
        and soc > cs.zone3_limit
    )

    # Sperrt nur den PV-Austritt aus Zone 0, solange die Vorhersage über
    # dem Ausgabelimit liegt. Der SOC-Austritt bleibt ungesperrt.
    exit_lock = surplus_lock is not None and (
        surplus_lock >= cs.surplus_lock_factor * cs.hard_limit_z0
        and soc > cs.zone3_limit
    )

    # Zone-1-Nacht-Forcierung: erlaubt Entladung unter das normale
    # Zone-1-Limit, wenn der morgige PV-Ertrag die Nacht ohnehin wieder auffüllt.
    zone1_forced = zone1_force is not None and not cs.pv_only and (
        zone1_force >= cs.zone1_force_threshold
        and solar < cs.pv_reserve         # "gerade dunkel", ohne Nacht-Hysterese
        and soc > cs.zone1_force_min_soc  # eigener Floor, unabhängig von zone3_limit (Exit-Schwelle)
    )
    return ForecastFlags(surplus_forced, exit_lock, zone1_forced)


def surplus_step(
    *, armed: bool, surplus_enabled: bool, surplus_active: bool, forced: bool, exit_lock: bool,
    solar: float, soc: float, actual: float, prev_actual: float, total_actual: float,
    total_output: float, grid: float, error_share: float, in_pool: bool,
    surplus_threshold: float, surplus_soc_hyst: float, surplus_pv_hyst: float,
) -> tuple[bool, bool]:
    """Surplus-Ein- und -Austritt mit PV-0-Entprellung; liefert (new_surplus, armed).

    Im Entlade-Pool rechnen Ein- und Austritt mit `error_share`; außerhalb rechnet der
    Eintritt ungeteilt, mit einem Lastbezug von mindestens 0. Der Austritt rechnet auch
    außerhalb mit `error_share`, dort 0: Über den Verbrauch tritt die Instanz dann nur bei
    PV ≤ 0 aus (vorübergehend, bis die Verteilungslage sie wieder im Pool führt).
    Scharf wird die Entprellung bei PV über 0, während die Instanz nichts abgibt und Zone 0 nicht aktiv ist;
    entschärft bei jedem Austritt über den Verbrauch und bei jedem Austritt mit PV = 0.
    """
    if not surplus_enabled:
        return False, armed
    if solar > 0 and actual == 0 and not surplus_active:
        armed = True

    # Lastanteil dieser Instanz: (Σ + grid) × error_share. Der Eintritt summiert
    # max(Ist-Leistung, Sollwert), weil die Ist-Leistung nach einer Erhöhung noch den
    # alten Stand zeigen kann. Der Austritt summiert die Ist-Leistung: In
    # Zone 0 steht der Sollwert fest, das Gerät gibt nur ab, was PV und Entladestrom hergeben.
    if in_pool:
        entry_share = (total_output + grid) * error_share
        entry_hyst_share = surplus_pv_hyst * error_share
    else:
        entry_share = max(0.0, total_output + grid)
        entry_hyst_share = surplus_pv_hyst
    consumption_share = (total_actual + grid) * error_share
    pv_hyst_share = surplus_pv_hyst * error_share

    normal_entry = (
        soc >= surplus_threshold
        and (
            solar > (entry_share + entry_hyst_share)
            or (
                solar == 0
                and actual == 0
                and prev_actual == 0
                and armed
            )
        )
    )
    # Forcierung ist bereits an solar > hard_limit_z0 gekoppelt → SOC-unabhängiger Eintritt.
    surplus_entry = normal_entry or forced

    # Austritt: bei aktiver Forcierung gesperrt (SOC- und Verbrauchsterm ausgeklammert),
    # sonst normal über SOC- oder Verbrauchsschwelle. Der Exit-Lock sperrt nur den
    # Verbrauchsterm — der SOC-Austritt greift immer.
    soc_exit = soc < (surplus_threshold - surplus_soc_hyst)
    power_exit = solar <= (consumption_share - pv_hyst_share) and not exit_lock
    surplus_exit = not forced and (soc_exit or power_exit)
    if surplus_active:
        if surplus_exit and (solar == 0 or power_exit):
            armed = False
        return not surplus_exit, armed
    return surplus_entry, armed


def night_active(*, night_enabled: bool, dark: bool, cycle_active: bool) -> bool:
    """Nachtabschaltung wirksam: eingeschaltet, dunkel und kein Zyklus."""
    return night_enabled and dark and not cycle_active


def night_step(
    *, dark: bool, solar: float, cycle_active: bool, pv_reserve: float, night_hysteresis: float,
    night_enabled: bool,
) -> tuple[bool, bool]:
    """Nacht mit Dunkelheits-Hysterese; liefert (is_night, dark)."""
    if solar < pv_reserve:
        dark = True
    elif solar >= pv_reserve + night_hysteresis:
        dark = False
    return night_active(night_enabled=night_enabled, dark=dark, cycle_active=cycle_active), dark


class Surplus:
    """Surplus-Vorstufe mit Zustand über Regelzyklen: PV-0-Eintritt scharf, vorige Ist-Leistung."""

    def __init__(self) -> None:
        self.armed: bool = True
        self.prev_actual: float = 0.0

    def step(self, *, actual: float, **kw) -> bool:
        """`surplus_step` mit eigenem Zustand; liefert new_surplus und merkt sich `actual`."""
        new_surplus, self.armed = surplus_step(
            armed=self.armed, actual=actual, prev_actual=self.prev_actual, **kw)
        self.prev_actual = actual
        return new_surplus


class Night:
    """Nacht-Vorstufe mit Zustand über Regelzyklen: Dunkelheit."""

    def __init__(self) -> None:
        self.dark: bool = False

    def step(self, **kw) -> bool:
        """`night_step` mit eigenem Zustand; liefert is_night."""
        is_night, self.dark = night_step(dark=self.dark, **kw)
        return is_night


def held_in_zone2(inp: ZoneInputs) -> bool:
    """Nur PV-Direktnutzung hält die Instanz in Zone 2: eingeschaltet und kein Preis ab der Teuer-Schwelle."""
    return inp.cs.pv_only and not inp.tariff.above_exp


def decide(inp: ZoneInputs) -> FallDecision | None:
    """Prüft alle Falls in Reihenfolge; der erste Treffer gewinnt, sonst None.

    Während des Aufladens sind Surplus gesperrt, bei Batterievorrang auch A und E;
    G und GT starten nur mit zugeschalteter Ladequelle. In Zone 2 gehalten, reicht Zone 2
    bis 100 % SOC.
    """
    soc = inp.soc
    mode = inp.mode
    held = held_in_zone2(inp)
    zone1 = 100 if held else inp.cs.zone1_limit
    zone3 = inp.cs.zone3_limit
    charging = inp.charging_to_target
    battery_lock = charging and inp.cs.battery_priority
    session = inp.session != SESSION_NONE

    # ── Fall ZE: Ziel erreicht ───────────────────────────────────────────────
    if inp.cs.target_enabled and soc >= inp.cs.target_soc:
        return FallDecision("ZE", Transition(
            reset_integral=True,
            flags=FlagUpdate(cycle_active=False, surplus_active=False, session=SESSION_NONE),
        ), "act_fall_ze", {"soc": soc}, regulation_off=True)

    # ── Fall 0A: Surplus Entry ───────────────────────────────────────────────
    if (
        inp.cs.surplus_enabled
        and inp.new_surplus
        and not inp.surplus_active
        and not session
        and not charging
    ):
        # Zone 0 setzt immer auf einem aktiven Zone-1-Zyklus auf
        switch = mode != MODE_DISCHARGE or inp.at_rest
        return FallDecision("0A", Transition(
            flags=FlagUpdate(surplus_active=True, cycle_active=True),
            mode=MODE_DISCHARGE if switch else None,
        ), "act_surplus_on")

    # ── Fall 0B: Surplus Exit ────────────────────────────────────────────────
    # Austritt bei erfüllter Austritts-Bedingung, deaktivierter Überschuss-Option oder Aufladen.
    if inp.surplus_active and (not inp.cs.surplus_enabled or not inp.new_surplus or charging):
        # Gesperrt in den Ruhezustand, sonst Zone nach Overlay-Ende aus dem SOC ableiten
        return FallDecision("0B", _return_to_discharge(
            inp, FlagUpdate(surplus_active=False, cycle_active=soc > zone1),
            surplus=False, session=session, keep_mode=True,
        ), "act_surplus_off")

    # ── Fall A: Zone 1 Start ─────────────────────────────────────────────────
    # zone1_forced erlaubt den Eintritt auch unter dem normalen
    # Zone-1-Limit, wenn der morgige PV-Ertrag die Nacht ohnehin wieder
    # auffüllt. Reiner Einweg-Trigger für den Eintritt — der Austritt läuft
    # unabhängig davon ausschließlich über Fall B (soc < zone3).
    zone1_forced = inp.zone1_forced
    if (
        not session
        and inp.tariff.allows_discharge
        and not battery_lock
        and (soc > zone1 or zone1_forced)
        and not inp.cycle_active
    ):
        action = "act_fall_a_forced" if zone1_forced and soc <= zone1 else "act_fall_a"
        return FallDecision("A", Transition(
            reset_integral=True,
            flags=FlagUpdate(cycle_active=True, surplus_active=False),
            mode=MODE_DISCHARGE,
        ), action, {"soc": soc})

    # ── Fall B: Zone 3 Stop (Zyklus on) ──────────────────────────────────────
    if (
        not session
        and soc <= zone3
        and inp.cycle_active
    ):
        return FallDecision("B", Transition(
            reset_integral=True,
            flags=FlagUpdate(cycle_active=False, surplus_active=False),
            output=0, **_rest(inp),
        ), "act_fall_b", {"soc": soc})

    # ── Fall C: Zone 3 Absicherung ───────────────────────────────────────────
    if (
        not session
        and soc <= zone3
        and not inp.cycle_active
        and not inp.at_rest
    ):
        return FallDecision("C", Transition(
            flags=FlagUpdate(surplus_active=False),
            output=0, **_rest(inp),
        ), "act_fall_c")

    # ── Fall PV: Nur PV-Direktnutzung beendet den Zyklus ─────────────────────
    # Modus und Ausgangsleistung bleiben; Entladestrom und PV-Deckel der Zone 2 gelten im selben Regelzyklus.
    if held and inp.cycle_active and not inp.surplus_active and not session:
        return FallDecision("PV", Transition(
            reset_integral=True, flags=FlagUpdate(cycle_active=False),
        ), "act_fall_pv", {"soc": soc})

    # ── Fall D: Recovery ─────────────────────────────────────────────────────
    # Tarifsperre und Batterievorrang blockieren Recovery für normalen Discharge (Recovery einer Lade-Session bleibt erlaubt)
    # Recovery einer aktiven Lade-Session ignoriert die Zone-3-Schwelle — Laden bleibt bei jedem SOC möglich
    tariff_lock_active = inp.tariff.discharge_locked(session, inp.surplus_active)
    # Recovery folgt einer Lade-Session nur, solange deren Ladegrund noch gilt
    recovery_session = (
        (inp.session == SESSION_AC and inp.cs.ac_enabled)
        or (inp.session == SESSION_TARIFF and inp.tariff.below_cheap)
        or (inp.session == SESSION_GRID and inp.cs.grid_charge_enabled and charging)
    )
    if (
        (inp.cycle_active or recovery_session)
        and (mode not in (MODE_DISCHARGE, MODE_AC_CHARGE) or inp.at_rest)
        and (recovery_session or soc > zone3)
        and not tariff_lock_active
        and (recovery_session or not battery_lock)
    ):
        return FallDecision("D", Transition(
            mode=MODE_AC_CHARGE if recovery_session else MODE_DISCHARGE,
        ), "act_fall_d")

    # ── Fall GN: Netz-Laden Start ────────────────────────────────────────────
    if (
        charging
        and inp.cs.grid_charge_enabled
        and not session
        and not inp.surplus_active
        and mode != MODE_AC_CHARGE
    ):
        return FallDecision("GN", Transition(
            flags=FlagUpdate(session=SESSION_GRID), output=inp.cs.grid_charge_power,
            ac_charge_mode=True, timer_first=True, mode=MODE_AC_CHARGE,
        ), "act_fall_gn", {"soc": soc})

    # ── Fall HN: Netz-Laden Ende ─────────────────────────────────────────────
    # Ziel-SOC erreicht, Netz-Laden oder Zielladen ausgeschaltet.
    if inp.session == SESSION_GRID and (not charging or not inp.cs.grid_charge_enabled):
        return _end_charge("HN", "act_fall_hn", inp)

    # ── Fall GT: Tarif-Laden Start ───────────────────────────────────────────
    # Surplus hat Vorrang — kein Tarif-Laden während Zone 0 aktiv
    if (
        inp.tariff.below_cheap
        and soc < inp.cs.tariff_soc - inp.cs.tariff_soc_hyst
        and not session
        and not inp.surplus_active
        and mode != MODE_AC_CHARGE
        and (inp.cs.source_tariff or not charging)
    ):
        return FallDecision("GT", Transition(
            flags=FlagUpdate(session=SESSION_TARIFF), output=inp.cs.tariff_power,
            ac_charge_mode=True, timer_first=True, mode=MODE_AC_CHARGE,
        ), "act_fall_gt", {"price": inp.tariff.price})

    # ── Fall HT: Tarif-Laden Ende ────────────────────────────────────────────
    # Kein günstiger Preis mehr ausgewiesen — auch bei abgeschaltetem, unterdrücktem
    # oder unlesbarem Tarif —, Ladeziel erreicht oder beim Aufladen nicht zugeschaltet.
    if (
        inp.session == SESSION_TARIFF
        and (
            not inp.tariff.below_cheap
            or soc >= inp.cs.tariff_soc
            or (charging and not inp.cs.source_tariff)
        )
    ):
        return _end_charge("HT", "act_fall_ht", inp)

    # ── Fall ZB: Batterievorrang ─────────────────────────────────────────────
    # Aufladen mit Batterievorrang: Output 0 W im Ruhemodus, die ganze PV lädt die Batterie.
    if (
        battery_lock
        and not session
        and mode == MODE_DISCHARGE
        and not inp.at_rest
    ):
        return FallDecision("ZB", Transition(
            reset_integral=True, flags=FlagUpdate(cycle_active=False), output=0, **_rest(inp),
        ), "act_fall_zb", {"soc": soc})

    # ── Tarifsperre (Preis < Teuer-Schwelle) ──────────────────────────────
    # Sperrt Zone 1 und Zone 2 solange Preis < teuer (günstig UND mittel).
    if (
        tariff_lock_active
        and mode == MODE_DISCHARGE
        and not inp.at_rest
    ):
        return FallDecision("TM", Transition(
            reset_integral=True, flags=FlagUpdate(cycle_active=False), output=0, **_rest(inp),
        ), "act_fall_tm", {"price": inp.tariff.price})

    # ── Fall G: AC Laden Start ───────────────────────────────────────────────
    # Surplus hat Vorrang — kein AC Laden während Zone 0 aktiv
    # total_output summiert die Abgabe aller entladenden Instanzen: max(Ist-Leistung, Sollwert), im Surplus die Ist-Leistung (Einzelbetrieb: eigener Wert)
    # Schwelle symmetrisch zu Fall H um den Offset, bei positivem Offset Bezug 0
    if (
        inp.cs.ac_enabled
        and not session
        and not inp.surplus_active
        and (inp.cs.source_ac or not charging)
        and soc < inp.cs.ac_soc_target
        and mode != MODE_AC_CHARGE
        and (inp.grid + inp.total_output) < min(inp.ac_offset, 0) - inp.cs.ac_hysteresis
    ):
        return FallDecision("G", Transition(
            flags=FlagUpdate(session=SESSION_AC), output=0,
            ac_charge_mode=True, timer_first=True, mode=MODE_AC_CHARGE,
        ), "act_fall_g")

    # ── Fall H: AC Laden Ende ────────────────────────────────────────────────
    if (
        mode == MODE_AC_CHARGE
        and inp.session == SESSION_AC
        and (
            not inp.cs.ac_enabled
            or soc >= inp.cs.ac_soc_target
            or (charging and not inp.cs.source_ac)
            or (
                inp.grid >= (inp.ac_offset + inp.cs.ac_hysteresis)
                and inp.actual == 0
            )
        )
    ):
        return _end_charge("H", "act_fall_h", inp)

    # ── Fall I: Safety — Modus und Lade-Session widersprechen sich ───────────
    # Zwei Richtungen: Lade-Session ohne Modus '3', und Modus '3' ohne Session.
    # Bei Lade-Session ohne Modus '3' endet die Session; der Modus bleibt, außer gesperrt (Ruhezustand).
    if session and mode != MODE_AC_CHARGE:
        return FallDecision("I", _return_to_discharge(
            inp, FlagUpdate(session=SESSION_NONE), surplus=inp.surplus_active,
            output=None, keep_mode=True,
        ), "act_fall_i_session")
    if mode == MODE_AC_CHARGE and not session:
        return FallDecision("I", _return_to_discharge(inp, surplus=inp.surplus_active), "act_fall_i")

    # ── Fall E: Zone 2 Start ─────────────────────────────────────────────────
    if (
        not session
        and not battery_lock
        and inp.tariff.allows_discharge
        and zone3 < soc <= zone1
        and not inp.cycle_active
        and (mode == MODE_DISABLED or inp.at_rest)
        and not inp.is_night
    ):
        return FallDecision("E", Transition(reset_integral=True, mode=MODE_DISCHARGE), "act_fall_e")

    # ── Fall F: Nachtabschaltung ─────────────────────────────────────────────
    if (
        not session
        and inp.is_night
        and not inp.cycle_active
        and not inp.at_rest
    ):
        return FallDecision("F", Transition(reset_integral=True, output=0, **_rest(inp)), "act_fall_f")

    return None
