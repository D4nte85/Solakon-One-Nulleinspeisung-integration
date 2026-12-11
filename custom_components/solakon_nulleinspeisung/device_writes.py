"""Schreibbefehle an die Geräteintegration: Guard bei ausgeschalteter Regelung, Totband, Schreibfehler."""
from __future__ import annotations

import logging
from typing import Any, Callable, Mapping

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import CONF_DISCHARGE_CURRENT, CONF_EXPORT_LIMIT, CONF_GRID_SENSOR, CONF_MODE_SELECT, WRITE_DEADBAND
from .messages import WriteFailed

_LOGGER = logging.getLogger(__name__)


class DeviceWrites:
    """Schreibbefehle einer Instanz an Zahlen-Entitäten und Modus-Select der Geräteintegration.

    `cfg` liefert die Entity-Zuordnung, `regulating` den Guard „Regelung aktiv“, `read_number`
    und `read_str` den Zustand einer Entität, `entity_ok` ihre Verfügbarkeit, `warn(key, params)`
    meldet eine Schreibwarnung in die Fehlerkette.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        cfg: Callable[[], Mapping[str, Any]],
        regulating: Callable[[], bool],
        read_number: Callable[[str, float], float],
        read_str: Callable[[str], str],
        entity_ok: Callable[[str], bool],
        warn: Callable[[str, dict], None],
    ) -> None:
        self._hass = hass
        self._cfg = cfg
        self._regulating = regulating
        self._read_number = read_number
        self._read_str = read_str
        self._entity_ok = entity_ok
        self._warn = warn
        # Meldezeitpunkt des Netzsensors beim letzten Modus-Schreibbefehl, der den Modus geändert hat (Unix-Sekunden)
        self.mode_grid_ts: float = 0.0

    async def number(
        self, entity_id: str, value: float, only_if_changed: bool = False,
        current: float | None = None, *, ends_cycle: bool = False, blocking: bool = True,
    ) -> bool:
        """number.set_value — nur wenn Regulation aktiviert; True wenn geschrieben.

        `only_if_changed` schreibt nur bei verfügbarer Entität und Abweichung über WRITE_DEADBAND vom
        Ist-Wert. Der Ist-Wert ist `current` oder wird gelesen. Schreibfehler siehe `_call`;
        ohne `blocking` (Timeout) erreicht ein Schreibfehler den Aufrufer nicht.
        """
        if not self._regulating():
            return False
        if only_if_changed:
            if not self._entity_ok(entity_id):
                return False
            if current is None:
                current = self._read_number(entity_id, -1)
            if abs(current - value) <= WRITE_DEADBAND:
                return False
        return await self._call(
            "number", "set_value", {"entity_id": entity_id, "value": value},
            ends_cycle=ends_cycle, blocking=blocking,
        )

    async def mode(self, mode: str) -> None:
        """select.select_option — nur wenn Regulation aktiviert; merkt bei einem Moduswechsel den Meldezeitpunkt des Netzsensors.

        Ein Schreibfehler beendet den Regelzyklus (`_call`).
        """
        if not self._regulating():
            return
        cfg = self._cfg()
        if self._read_str(cfg[CONF_MODE_SELECT]) != mode:
            grid_state = self._hass.states.get(cfg[CONF_GRID_SENSOR])
            self.mode_grid_ts = grid_state.last_reported.timestamp() if grid_state is not None else 0.0
        await self._call(
            "select", "select_option", {"entity_id": cfg[CONF_MODE_SELECT], "option": mode}, ends_cycle=True,
        )

    async def discharge(self, amps: float) -> None:
        """Entladestrom setzen — nur wenn aktueller Wert abweicht."""
        await self.number(self._cfg()[CONF_DISCHARGE_CURRENT], amps, only_if_changed=True)

    async def export_limit(self, target: int) -> bool:
        """Export-Limit auf `target` korrigieren, wenn es abweicht; False, wenn keine Entität zugeordnet ist."""
        export_entity = self._cfg().get(CONF_EXPORT_LIMIT, "")
        if not export_entity:
            return False
        current = self._read_number(export_entity, -1)
        if await self.number(export_entity, target, only_if_changed=True, current=current):
            _LOGGER.info("Solakon: Export-Limit korrigiert %d → %d W", int(current), target)
        return True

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
