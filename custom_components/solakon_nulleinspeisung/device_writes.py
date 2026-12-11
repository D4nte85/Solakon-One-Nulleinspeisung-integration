"""Schreibbefehle an die Geräteintegration: eine Methode je Stelle, Guard bei ausgeschalteter Regelung, Totband, Schreibfehler."""
from __future__ import annotations

import logging
from typing import Any, Callable, Mapping

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import (
    CONF_ACTIVE_POWER, CONF_DISCHARGE_CURRENT, CONF_EXPORT_LIMIT, CONF_GRID_SENSOR, CONF_MODE_SELECT,
    CONF_TIMEOUT_SET, WRITE_DEADBAND,
)
from .messages import WriteFailed
from .readings import read_number, valid_state

_LOGGER = logging.getLogger(__name__)


class DeviceWrites:
    """Schreibbefehle einer Instanz an die Entitäten der Geräteintegration.

    Je Stelle steht fest, was ein Schreibfehler bedeutet: Ausgangsleistung und Modus beenden
    den Regelzyklus (`WriteFailed`), Entladestrom und Export-Limit melden nur, der Timer
    wartet nicht auf das Schreiben. Jeder Schreibfehler erscheint als Schreibwarnung.
    `cfg` liefert die Entity-Zuordnung, `regulating` den Guard „Regelung aktiv“,
    `warn(key, params)` meldet in die Fehlerkette.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        cfg: Callable[[], Mapping[str, Any]],
        regulating: Callable[[], bool],
        warn: Callable[[str, dict], None],
    ) -> None:
        self._hass = hass
        self._cfg = cfg
        self._regulating = regulating
        self._warn = warn
        # Meldezeitpunkt des Netzsensors beim letzten gelungenen Moduswechsel (Unix-Sekunden)
        self._mode_ts: float = 0.0

    async def power(self, value: float) -> bool:
        """Ausgangsleistung schreiben; True wenn geschrieben. Ein Schreibfehler beendet den Regelzyklus."""
        return await self._number(self._cfg()[CONF_ACTIVE_POWER], value, ends_cycle=True)

    async def timer(self, value: float) -> None:
        """Timer-Wert des Fernsteuerungs-Timeouts schreiben, ohne auf das Schreiben zu warten."""
        await self._number(self._cfg()[CONF_TIMEOUT_SET], value, blocking=False)

    async def mode(self, mode: str) -> None:
        """Modus schreiben; ein gelungener Moduswechsel merkt den Meldezeitpunkt des Netzsensors.

        Ein Schreibfehler beendet den Regelzyklus, der Zeitpunkt bleibt dann der alte.
        """
        if not self._regulating():
            return
        cfg = self._cfg()
        grid_ts: float | None = None
        current = valid_state(self._hass, cfg[CONF_MODE_SELECT])
        if (current.state if current else "unknown") != mode:
            grid_state = self._hass.states.get(cfg[CONF_GRID_SENSOR])
            grid_ts = grid_state.last_reported.timestamp() if grid_state is not None else 0.0
        await self._call(
            "select", "select_option", {"entity_id": cfg[CONF_MODE_SELECT], "option": mode}, ends_cycle=True,
        )
        if grid_ts is not None:
            self._mode_ts = grid_ts

    async def discharge(self, amps: float) -> None:
        """Entladestrom setzen, nur wenn der aktuelle Wert abweicht; ein Schreibfehler meldet nur."""
        await self._number(self._cfg()[CONF_DISCHARGE_CURRENT], amps, only_if_changed=True)

    async def export_limit(self, target: int) -> bool:
        """Export-Limit auf `target` korrigieren, wenn es abweicht; ein Schreibfehler meldet nur.

        False, wenn keine Entität zugeordnet ist oder sie keine Zahl liefert.
        """
        export_entity = self._cfg().get(CONF_EXPORT_LIMIT, "")
        if not export_entity:
            return False
        current = read_number(self._hass, export_entity).value
        if current is None:
            return False
        if await self._number(export_entity, target, only_if_changed=True, current=current):
            _LOGGER.info("Solakon: Export-Limit korrigiert %d → %d W", int(current), target)
        return True

    def reported_after_mode(self, ts: float) -> bool:
        """True, wenn die Netzmeldung mit Zeitpunkt `ts` nach dem letzten gelungenen Moduswechsel kam."""
        return ts > self._mode_ts

    def _read_number(self, entity_id: str) -> float:
        """Zahl der Entität, -1 ohne Zahl."""
        value = read_number(self._hass, entity_id).value
        return -1 if value is None else value

    async def _number(
        self, entity_id: str, value: float, only_if_changed: bool = False,
        current: float | None = None, *, ends_cycle: bool = False, blocking: bool = True,
    ) -> bool:
        """number.set_value — nur wenn die Regelung aktiv ist; True wenn geschrieben.

        `only_if_changed` schreibt nur bei verfügbarer Entität und Abweichung über WRITE_DEADBAND
        vom Ist-Wert. Der Ist-Wert ist `current` oder wird gelesen. Ohne `blocking` erreicht ein
        Schreibfehler den Aufrufer nicht.
        """
        if not self._regulating():
            return False
        if only_if_changed:
            if valid_state(self._hass, entity_id) is None:
                return False
            if current is None:
                current = self._read_number(entity_id)
            if abs(current - value) <= WRITE_DEADBAND:
                return False
        return await self._call(
            "number", "set_value", {"entity_id": entity_id, "value": value},
            ends_cycle=ends_cycle, blocking=blocking,
        )

    async def _call(
        self, domain: str, service: str, data: dict[str, Any], *, ends_cycle: bool, blocking: bool = True,
    ) -> bool:
        """Schreibbefehl absetzen; True wenn geschrieben.

        Einen Schreibfehler der Geräteintegration (`HomeAssistantError`) meldet sie als Schreibwarnung.
        Mit `ends_cycle` (Ausgangsleistung, Modus) folgt `WriteFailed`, sonst False.
        """
        try:
            await self._hass.services.async_call(domain, service, data, blocking=blocking)
        except HomeAssistantError as err:
            value = data.get("value", data.get("option"))
            self._warn("warn_write_failed", {"entity": data["entity_id"], "value": value, "error": str(err)})
            if ends_cycle:
                raise WriteFailed(data["entity_id"]) from err
            return False
        return True
