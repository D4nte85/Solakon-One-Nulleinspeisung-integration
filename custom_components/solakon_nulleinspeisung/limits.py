"""Leistungsgrenzen einer Instanz: Zonen, PI-Phase, AC-Laden, Export-Limit."""
from __future__ import annotations

from dataclasses import dataclass

from .const import DEVICE_MAX_POWER, EXPORT_LIMIT_FIXED, EXPORT_LIMIT_HARD
from .schema import CycleSettings


@dataclass(frozen=True)
class PowerLimits:
    """Grenzen eines Zyklus in W.

    `zone0` und `zone12` sind die Hard-Limits, gedeckelt auf Gerätegrenze und
    zugeteilte Leistung. `ac` ist die AC-Ladegrenze auf Gerätegrenze, `export` der
    Sollwert des Export-Limit-Abgleichs (None im Modus `off`), `pv_reserve` die
    PV-Ladereserve für den PV-Deckel der PI-Phase.
    """

    zone0: int
    zone12: int
    ac: int
    export: int | None
    pv_reserve: int

    def zone_max(self, surplus_active: bool) -> int:
        """Hard-Limit der aktuellen Zone: Zone 0 bei Überschuss, sonst Zone 1/2."""
        return self.zone0 if surplus_active else self.zone12

    def surplus_power(self, surplus_active: bool, solar: float, actual: float) -> float:
        """Verwertbarer PV-Überschuss: Minimum aus Hard-Limit der Zone und PV minus Ist-Leistung, geklemmt auf ≥0."""
        return max(0.0, min(self.zone_max(surplus_active), solar) - actual)

    def pi_max(self, cycle_active: bool, solar: float, pv_capped: bool = False) -> float:
        """Obergrenze der Entladeregelung: Zone-1/2-Limit mit Zyklus, sonst zusätzlich PV minus Reserve.

        Mit `pv_capped` gilt auch mit Zyklus der Deckel PV minus Reserve: wenn eine
        Schwesterinstanz lädt oder das Zielladen mit Hausvorrang auflädt.
        """
        if cycle_active and not pv_capped:
            return self.zone12
        return min(self.zone12, max(0, solar - self.pv_reserve))


def pv_cap_reason(sister_charging: bool, charging_to_target: bool, battery_priority: bool) -> str:
    """Grund des PV-Deckels: `sister_charging`, wenn eine Schwesterinstanz lädt, sonst
    `house_priority` beim Aufladen des Zielladens mit Hausvorrang, sonst leer.
    """
    if sister_charging:
        return "sister_charging"
    if charging_to_target and not battery_priority:
        return "house_priority"
    return ""


def export_target(cs: CycleSettings) -> int | None:
    """Sollwert des Export-Limit-Abgleichs: fester Wert, `max(Zone-0-Limit, Zone-1/2-Limit)`
    oder None im Modus `off`.
    """
    if cs.export_limit_mode == EXPORT_LIMIT_FIXED:
        return int(cs.export_limit_value)
    if cs.export_limit_mode == EXPORT_LIMIT_HARD:
        return max(cs.hard_limit_z0, cs.hard_limit_z1)
    return None


def power_limits(cs: CycleSettings, allocated: float | None) -> PowerLimits:
    """Grenzen aus dem Schnappschuss und der zugeteilten Leistung; `None` ohne Zuteilung."""
    def cap(limit: int) -> int:
        """`limit` gedeckelt auf Gerätemaximum und, falls vorhanden, auf die Zuteilung."""
        if allocated is None:
            return int(min(limit, DEVICE_MAX_POWER))
        return int(min(int(allocated), limit, DEVICE_MAX_POWER))

    return PowerLimits(
        zone0=cap(cs.hard_limit_z0),
        zone12=cap(cs.hard_limit_z1),
        ac=int(min(cs.ac_power_limit, DEVICE_MAX_POWER)),
        export=export_target(cs),
        pv_reserve=cs.pv_reserve,
    )
