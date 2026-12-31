"""Netzgruppe: Instanzen am selben Netzsensor, ihr geteilter Zustand und die Leistungsverteilung."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from .const import (
    DIST_GLOBAL_MAX, DIST_MODE, DIST_SOC_SWITCH_DIVERGENCE, DOMAIN, SESSION_AC, SESSION_NONE,
    capacity_key,
)
from .dynamic_offset import Sigma

# Warnschlüssel bei Rückfall des Verteilungsmodus, je Grund: (Entlade-Pool, AC-Pool).
# soc_switch kommt nur im Entlade-Pool vor.
DIST_WARNINGS = {
    "soc_switch": ("warn_dist_soc_switch_sensor", ""),
    "capacity": ("warn_dist_capacity_sensor", "warn_ac_dist_capacity_sensor"),
    "soc": ("warn_dist_soc_sensor", "warn_ac_dist_soc_sensor"),
}


class Member(Protocol):
    """Lesefläche einer Instanz für ihre Netzgruppe; Sensoren werden erst beim Aufruf gelesen."""

    surplus_active: bool
    charge_session: str
    allocated_power: float | None

    @property
    def member_id(self) -> str: ...
    @property
    def grid_sensor(self) -> str: ...
    @property
    def regulating(self) -> bool: ...
    def in_discharge_pool(self) -> bool: ...
    def soc_reading(self) -> float | None: ...
    def hard_limit(self) -> float: ...
    def zone3_limit(self) -> float: ...
    def ac_soc_target(self) -> float: ...
    def capacity_kwh(self, entity_id: str) -> float | None: ...
    def actual_power(self) -> float: ...
    def output_setpoint(self) -> float: ...
    def setpoint_at(self, ts: float) -> float: ...
    def exit_power(self, ts: float) -> float | None: ...


class GroupState(Protocol):
    """Gespeicherter Zustand einer Netzgruppe: Verteilung, ihre Revision und `soc_switch`-Zustand."""

    def dist(self) -> dict: ...
    def dist_rev(self) -> int: ...
    def soc_switch(self) -> dict: ...
    def soc_switch_changed(self, state: dict) -> None: ...


def in_ac_pool(m: Member) -> bool:
    """Regelt und lädt per AC-Laden."""
    return m.regulating and m.charge_session == SESSION_AC


@dataclass(frozen=True)
class Shares:
    """Anteile je Instanz, dazu der angewandte Verteilungsmodus (leer: keiner) und ein Warnschlüssel."""

    values: dict[str, float]
    mode: str = ""
    warning: str = ""


@dataclass(frozen=True)
class PoolPosition:
    """Verteilungslage einer Instanz: Pool-Zugehörigkeit, Surplus-Flag, Fehler-Anteile, Zuteilung und Anteile.

    `share` gilt im Entlade-Pool, `ac_share` im AC-Pool, außerhalb ist der Anteil null. `allocated`
    ist die Zuteilung im Entlade-Pool, auch im Surplus; None im Einzelbetrieb und außerhalb.
    `shares` sind die Anteile des AC-Pools, sonst die des Entlade-Pools; None ohne Anteile
    (Einzelbetrieb, außerhalb, allein im Pool). Modus und Warnung kommen aus `shares`.
    """

    pools: tuple[bool, bool]
    surplus: bool
    share: float
    allocated: float | None
    ac_share: float
    shares: Shares | None

    def stale(self, me: Member) -> bool:
        """Hat sich seit der Lage geändert, wovon die Zuteilung abhängt: Pool-Zugehörigkeit oder Surplus-Flag."""
        return (me.in_discharge_pool(), in_ac_pool(me)) != self.pools or me.surplus_active != self.surplus

    @property
    def mode(self) -> str:
        """Angewandter Verteilungsmodus; leer ohne Anteile."""
        return self.shares.mode if self.shares else ""

    @property
    def warning(self) -> str:
        """Warnschlüssel des Ausweichens; leer ohne Anteile oder ohne Ausweichen."""
        return self.shares.warning if self.shares else ""


def instance_capacity_kwh(dist: dict, entry_id: str, member: Member) -> float | None:
    """Kapazität der Instanz `entry_id` in kWh aus ihrem Kapazitätssensor in `dist`; None ohne Sensor oder Zahl."""
    sensor = str(dist.get(capacity_key(entry_id)) or "")
    return member.capacity_kwh(sensor) if sensor else None


def pool_sum(
    pool: dict[str, Member], me: Member, own_value: float, reader: Callable[[Member], float],
) -> float:
    """`own_value` plus `reader(m)` aller übrigen Mitglieder in `pool`; der eigene Wert zählt immer."""
    return own_value + sum(reader(m) for m in pool.values() if m is not me)


def discharge_estimate(m: Member, actual: float, setpoint: float) -> float:
    """Abgabe einer entladenden Instanz: max(Ist-Leistung, Sollwert), im Surplus die Ist-Leistung, solange sie nicht negativ ist."""
    # Im Surplus steht der Sollwert fest auf dem Zone-0-Limit, das Gerät gibt nur ab,
    # was PV und Entladestrom hergeben. Eine negative Ist-Leistung in Modus '1' ist ein
    # veralteter Ladewert, dann gilt wieder der Sollwert.
    if m.surplus_active and actual >= 0:
        return actual
    return max(actual, setpoint)


def _socs(active: dict[str, Member], me: Member, own_soc: float) -> dict[str, float] | None:
    """SOC je Mitglied in `active`, eigener Wert `own_soc`; `None` beim ersten nicht verfügbaren."""
    socs: dict[str, float] = {}
    for eid, m in active.items():
        if m is me:
            socs[eid] = own_soc
            continue
        soc = m.soc_reading()
        if soc is None:
            return None
        socs[eid] = soc
    return socs


def waterfill(active: dict[str, Member], shares: dict[str, float], global_max: float) -> dict[str, float]:
    """Verteilt `global_max` nach `shares`, gekappt am Hard-Limit jedes Mitglieds.

    Der Rest gekappter Mitglieder geht iterativ an die übrigen; terminiert, weil jede Runde
    mindestens ein Mitglied endgültig zuteilt. Abgerundet, damit die Summe `global_max`
    nicht übersteigt.
    """
    caps = {eid: m.hard_limit() for eid, m in active.items()}

    remaining_ids = set(shares.keys())
    allocations: dict[str, float] = {}
    remaining_power = global_max

    while remaining_ids:
        share_sum = sum(shares[eid] for eid in remaining_ids)
        if share_sum <= 0:
            for eid in remaining_ids:
                allocations[eid] = 0.0
            break

        portion = {eid: remaining_power * (shares[eid] / share_sum) for eid in remaining_ids}
        newly_capped = [eid for eid in remaining_ids if portion[eid] >= caps[eid] - 0.01]

        if not newly_capped:
            allocations.update(portion)
            break

        for eid in newly_capped:
            allocations[eid] = caps[eid]
            remaining_power -= caps[eid]
        remaining_ids -= set(newly_capped)

    return {eid: math.floor(v) for eid, v in allocations.items()}


class NetGroup:
    """Alle Instanzen an einem Netzsensor. Mitglieder werden bei jedem Aufruf neu bestimmt,
    Anteile je Aufruf neu gerechnet; gehalten wird der σ-Puffer.
    Verteilung, Revision und `soc_switch`-Zustand liest sie über `state`."""

    def __init__(self, hass: Any, grid_sensor: str, state: GroupState) -> None:
        self.hass = hass
        self.grid_sensor = grid_sensor
        self.sigma = Sigma()
        self._state = state

    # ── Lesen: Mitglieder, Pools, Verteilungs-Config ─────────────────────────

    def members(self) -> dict[str, Member]:
        """Instanzen mit diesem Netzsensor, in Reihenfolge der Registrierung."""
        return {
            eid: m for eid, m in self.hass.data.get(DOMAIN, {}).items()
            if m.grid_sensor == self.grid_sensor
        }

    def pool(self, pred: Callable[[Member], bool]) -> dict[str, Member]:
        """Mitglieder, für die `pred` gilt."""
        return {eid: m for eid, m in self.members().items() if pred(m)}

    def leader(self) -> Member:
        """Kleinste entry_id unter den regelnden Mitgliedern, sonst unter allen."""
        active = self.pool(lambda m: m.regulating) or self.members()
        return active[min(active)]

    def discharge_pool(self) -> dict[str, Member]:
        """Regelnde Mitglieder in Modus '1', die nicht darin ruhen."""
        return self.pool(lambda m: m.in_discharge_pool())

    def regulating_pool(self, me: Member) -> dict[str, Member]:
        """Entlade-Pool ohne Schwestern im Surplus; deren Abgabe steckt im Netzwert."""
        return {eid: m for eid, m in self.discharge_pool().items() if m is me or not m.surplus_active}

    def ac_pool(self) -> dict[str, Member]:
        """Regelnde Mitglieder mit aktivem AC-Laden."""
        return self.pool(in_ac_pool)

    def discharge_actual(self, me: Member, own_actual: float) -> float:
        """Summe der Ist-Leistung im Entlade-Pool; der eigene Wert zählt immer."""
        return pool_sum(self.discharge_pool(), me, own_actual, lambda m: m.actual_power())

    def discharge_output(self, me: Member, own_actual: float, own_setpoint: float) -> float:
        """Summe der Abgabe im Entlade-Pool laut `discharge_estimate`; die eigene Ist-Leistung zählt immer, der eigene Sollwert nur im Pool."""
        own = discharge_estimate(me, own_actual, own_setpoint) if me.in_discharge_pool() else own_actual
        return pool_sum(
            self.discharge_pool(), me, own,
            lambda m: discharge_estimate(m, m.actual_power(), m.output_setpoint()),
        )

    def regulating_actual(self, me: Member, own_actual: float) -> float:
        """Summe der Ist-Leistung in `regulating_pool`; der eigene Wert zählt immer."""
        return pool_sum(self.regulating_pool(me), me, own_actual, lambda m: m.actual_power())

    def regulating_share(self, me: Member, pos: PoolPosition) -> float:
        """Fehler-Anteil von `me` unter den Mitgliedern in `regulating_pool`; im Surplus und ohne deren Anteile der aus `pos`."""
        if me.surplus_active or pos.shares is None or pos.pools != (True, False):
            return pos.share
        total = sum(pos.shares.values.get(eid, 0.0) for eid in self.regulating_pool(me))
        return pos.share / total if total > 0 else pos.share

    def ac_actual(self, me: Member, own_actual: float) -> float:
        """Summe der Ist-Leistung im AC-Pool; der eigene Wert zählt immer."""
        return pool_sum(self.ac_pool(), me, own_actual, lambda m: m.actual_power())

    def pi_base(self, me: Member, own_setpoint: float, share: float, grid_ts: float) -> float:
        """Grundwert des PI-Schritts: Summe der Sollwerte in `regulating_pool` zum Zeitpunkt der Netzmeldung `grid_ts` mal `share`.

        Mit Schwestern im Entlade-Pool zählt für `me` nach dem Surplus-Austritt `exit_power`.
        """
        if len(self.discharge_pool()) > 1 and (released := me.exit_power(grid_ts)) is not None:
            own_setpoint = released
        return pool_sum(self.regulating_pool(me), me, own_setpoint, lambda m: m.setpoint_at(grid_ts)) * share

    def sister_charging(self, me: Member) -> bool:
        """Ein anderes regelndes Mitglied lädt (AC, Tarif oder Netz-Laden)."""
        return bool(self.pool(
            lambda m: m is not me and m.regulating and m.charge_session != SESSION_NONE
        ))

    def dist_cfg(self) -> dict:
        """Verteilungs-Config dieser Gruppe, mit Defaults aufgefüllt."""
        return self._state.dist()

    @property
    def dist_rev(self) -> int:
        """Revision der Verteilung, erhöht mit jedem Speichern."""
        return self._state.dist_rev()

    # ── Ableiten: Verteilung ─────────────────────────────────────────────────

    def all_shares(self, active: dict[str, Member], me: Member, own_soc: float, ac: bool = False) -> Shares:
        """Anteile aller Mitglieder in `active` nach Verteilungsmodus.

        Gewicht im Entlade-Pool ist der SOC über der Zone-3-Grenze, mit `ac` der Platz bis
        zum Ladeziel; `soc_switch` wirkt im AC-Pool wie `soc`, `Shares.mode` bleibt `soc_switch`. Fehlt ein Fremdsensor (SOC
        oder Kapazität), weicht der Modus aus: capacity → soc, soc/soc_switch → equal;
        `Shares.mode` und `Shares.warning` tragen das. Der Warnschlüssel kommt aus
        DIST_WARNINGS, mit `ac` der des AC-Pools.
        """
        n = len(active)
        if n == 0:
            return Shares({})
        dist = self.dist_cfg()
        mode = effective = dist[DIST_MODE]
        if ac and mode == "soc_switch":
            mode = "soc"
        warning = ""

        if n <= 1:
            return Shares({eid: 1.0 for eid in active}, effective)

        equal = {eid: 1.0 / n for eid in active}

        def to_equal(reason: str) -> Shares:
            """Rückfall auf Gleichverteilung mit dem Warnschlüssel des Grundes."""
            return Shares(equal, "equal", DIST_WARNINGS[reason][ac])

        if mode == "equal":
            return Shares(equal, effective)

        if mode == "soc_switch":
            shares = self.soc_switch_shares(active, me, own_soc)
            return Shares(shares, effective) if shares is not None else to_equal("soc_switch")

        # Modus "soc": reine SOC-Prozentpunkt-Gewichtung; "capacity" gewichtet zusätzlich mit der Kapazität.
        caps = {eid: 1.0 for eid in active}
        if mode == "capacity":
            # Sobald eine Kapazität fehlt, zählen alle neutral 1.0 (reine SOC-Gewichtung).
            measured = {eid: instance_capacity_kwh(dist, eid, m) for eid, m in active.items()}
            if any(cap is None for cap in measured.values()):
                effective, warning = "soc", DIST_WARNINGS["capacity"][ac]
            else:
                caps = measured

        socs = _socs(active, me, own_soc)
        if socs is None:
            return to_equal("soc")

        # SOC-Gewichte: nutzbare bzw. fehlende kWh (mode "capacity"), sonst SOC-Punkte
        def headroom(eid: str, m: Member) -> float:
            """Gewichtungsbasis in SOC-Punkten: Abstand zum AC-Ziel bzw. zur Zone-3-Grenze."""
            if ac:
                return m.ac_soc_target() - socs[eid]
            return socs[eid] - m.zone3_limit()

        soc_weights = {
            eid: max(0.0, headroom(eid, m) / 100.0 * caps[eid])
            for eid, m in active.items()
        }
        total_soc = sum(soc_weights.values())
        if total_soc <= 0:
            return Shares(equal, "equal", warning)
        return Shares({eid: w / total_soc for eid, w in soc_weights.items()}, effective, warning)

    def soc_switch_shares(self, active: dict[str, Member], me: Member, own_soc: float) -> dict[str, float] | None:
        """Anteile für Modus `soc_switch`; `None`, wenn ein Fremd-SOC unsicher ist.

        Genau ein Mitglied erhält vollen Anteil, bis sein SOC seit Übernahme um
        `soc_switch_divergence` Punkte gefallen ist; dann das mit dem höchsten SOC.
        Zone 0 übernimmt bedingungslos, mehrere Zone-0-Mitglieder gleichmäßig; beim
        Rückgang in die Rotation wird `start_soc` neu verankert.
        """
        socs = _socs(active, me, own_soc)
        if socs is None:
            return None

        zone0 = {eid for eid, m in active.items() if m.surplus_active}

        state = self._state.soc_switch()

        was_zone0 = bool(state.get("was_zone0", False))
        active_id = state.get("active_id")
        changed = False
        rebase = False

        if len(zone0) > 1:
            result = {eid: (1.0 / len(zone0) if eid in zone0 else 0.0) for eid in socs}
        else:
            divergence = float(self.dist_cfg()[DIST_SOC_SWITCH_DIVERGENCE])

            if zone0:
                z0_leader = next(iter(zone0))
                if active_id != z0_leader:
                    active_id, rebase = z0_leader, True
            elif was_zone0 and active_id in socs:
                # Zone 0 gerade verlassen — Baseline für die Rotation neu setzen
                rebase = True
            elif active_id not in socs:
                active_id = max(socs, key=socs.get)
                rebase = True
            elif state.get("start_soc") is None:
                rebase = True
            elif state["start_soc"] - socs[active_id] >= divergence:
                remaining = {eid: s for eid, s in socs.items() if eid != active_id}
                active_id = max(remaining, key=remaining.get) if remaining else active_id
                rebase = True

            if rebase:
                state["start_soc"] = socs[active_id]
                changed = True

            result = {eid: (1.0 if eid == active_id else 0.0) for eid in socs}

        if bool(zone0) != was_zone0:
            state["was_zone0"] = bool(zone0)
            changed = True

        if changed:
            state["active_id"] = active_id
            self._state.soc_switch_changed(state)

        return result

    def distribution(
        self, me: Member, own_soc: float, active: dict[str, Member],
    ) -> tuple[float, float | None, Shares | None]:
        """Fehler-Anteil, zugeteilte Leistung und Anteile von `me` im Entlade-Pool `active` (Modus '1').

        Einzelbetrieb oder `me` nicht im Pool: (1.0 bzw. 0.0, None, None). Allein im Pool einer
        Netzgruppe: (1.0, `global_max_power` gekappt am Hard-Limit, None). Angehoben wird
        höchstens bis zu dem, was die veröffentlichten Limits der übrigen Mitglieder im
        Entlade-Pool von `global_max_power` freilassen; Senken wirkt sofort. Mitglieder
        außerhalb des Pools zählen nicht, auch wenn ihr letztes Limit noch steht.
        """
        if me.member_id not in active:
            return 0.0, None, None
        if len(self.members()) <= 1:
            return 1.0, None, None
        global_max = float(self.dist_cfg()[DIST_GLOBAL_MAX])
        if len(active) == 1:
            return 1.0, waterfill(active, {me.member_id: 1.0}, global_max)[me.member_id], None

        shares = self.all_shares(active, me, own_soc)
        allocations = waterfill(active, shares.values, global_max)
        others = sum(m.allocated_power or 0 for m in active.values() if m is not me)
        own = allocations.get(me.member_id)
        if own is not None:
            own = min(own, max(0, math.floor(global_max - others)))
        return shares.values.get(me.member_id, 0.0), own, shares

    def ac_share(self, me: Member, own_soc: float, active: dict[str, Member]) -> tuple[float, Shares | None]:
        """Fehler-Anteil von `me` im AC-Pool `active`; 0.0 ohne Anteile, wenn nicht im Pool."""
        if me.member_id not in active:
            return 0.0, None
        shares = self.all_shares(active, me, own_soc, ac=True)
        return shares.values.get(me.member_id, 0.0), shares

    def position(self, me: Member, own_soc: float) -> PoolPosition:
        """Verteilungslage von `me` aus Entlade-Pool und AC-Pool."""
        discharge, ac = self.discharge_pool(), self.ac_pool()
        share, allocated, discharge_shares = self.distribution(me, own_soc, discharge)
        ac_share, ac_shares = self.ac_share(me, own_soc, ac)
        pools = (me.member_id in discharge, me.member_id in ac)
        return PoolPosition(pools, me.surplus_active, share, allocated, ac_share, ac_shares or discharge_shares)
