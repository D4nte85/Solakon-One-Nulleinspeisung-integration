"""Speichermigrationen: je Speicher eine Store-Klasse, je Version ein Schritt."""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import (
    CHARGE_SESSION_KEY, CONF_EXPORT_LIMIT, CONF_GRID_SENSOR, DIST_GLOBAL_MAX, DIST_MODE, DOMAIN,
    EXPORT_LIMIT_HARD, S_EXPORT_LIMIT_MODE, S_HARD_LIMIT_Z0, S_HARD_LIMIT_Z1, S_PV_FORECAST_SENSOR,
    SESSION_AC, SESSION_GRID, SESSION_NONE, SESSION_TARIFF, STORAGE_MINOR_VERSION, STORAGE_VERSION,
    capacity_key,
)
from .schema import InvalidSettings

_LOGGER = logging.getLogger(__name__)

# Settings-Schlüssel des Kapazitätssensors bis v2.1.6; seither je Instanz in der Verteilung.
OLD_CAPACITY_SENSOR = "battery_capacity_sensor"

# Lade-Flags bis Settings 2.2 je Art der Lade-Session; zugleich Unique-ID-Suffix ihrer Binärsensoren.
OLD_SESSION_FLAGS = {
    SESSION_AC: "ac_charge_active",
    SESSION_TARIFF: "tariff_charge_active",
    SESSION_GRID: "grid_charge_active",
}

# Unique-ID-Suffix des Binärsensors der Nacht-Forcierung bis Config-Entry 1.2 und seither.
OLD_ZONE1_FORCED_KEY = "zone1_forced"
ZONE1_FORCED_KEY = "forecast_zone1_forced"


def _entry(hass: HomeAssistant, entry_id: str) -> ConfigEntry | None:
    """Config-Entry `entry_id` dieser Integration, None wenn es ihn nicht gibt."""
    return next((e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id == entry_id), None)


def _grid_groups(hass: HomeAssistant) -> set[str]:
    """Netzsensoren aller Einträge, einer je Netzgruppe."""
    return {e.data.get(CONF_GRID_SENSOR, "") for e in hass.config_entries.async_entries(DOMAIN)}


def _migrate_dist_mode(cfg: dict) -> dict:
    """Bildet das alte `capacity_weighting`-Bool auf den Drei-Wert-`distribution_mode` ab."""
    if "capacity_weighting" not in cfg:
        return cfg
    migrated = dict(cfg)
    if migrated.pop("capacity_weighting", False):
        migrated[DIST_MODE] = "capacity"
    elif migrated.get(DIST_MODE) == "weighted":
        migrated[DIST_MODE] = "soc"
    return migrated


def _settings_v2(data: dict) -> dict:
    """Settings 1 → 2: Hard-Limit auf Zone 0 und Zone 1 aufgeteilt, Forecast-Sensor umbenannt."""
    old_limit = data.pop("hard_limit", 800)
    data.setdefault(S_HARD_LIMIT_Z0, old_limit)
    data.setdefault(S_HARD_LIMIT_Z1, old_limit)

    old_forecast = data.pop("surplus_forecast_sensor", "")
    if old_forecast and not data.get(S_PV_FORECAST_SENSOR):
        data[S_PV_FORECAST_SENSOR] = old_forecast
    return data


async def _capacity_to_dist(hass: HomeAssistant, entry_id: str, data: dict) -> dict:
    """Settings 2.1 → 2.2: Kapazitätssensor der Instanz in die Verteilung ihrer Netzgruppe übernehmen.

    Ein dort schon eingetragener Sensor bleibt. Ohne Eintrag bleiben die Settings unverändert;
    ohne geladenen Gruppenspeicher bricht die Migration ab (`require_store`), statt den
    Schritt zu überspringen.
    """
    if OLD_CAPACITY_SENSOR not in data:
        return data
    from .group_store import require_store

    store = require_store(hass)
    entry = _entry(hass, entry_id)
    if entry is None:
        return data
    migrated = dict(data)
    sensor = migrated.pop(OLD_CAPACITY_SENSOR)
    grid_sensor = entry.data.get(CONF_GRID_SENSOR, "")
    key = capacity_key(entry_id)
    if sensor and not store.dist_view(grid_sensor).get(key):
        try:
            await store.save_dist(grid_sensor, {key: sensor})
        except InvalidSettings:
            _LOGGER.warning("Solakon: Kapazitätssensor %r nicht übernommen", sensor)
    return migrated


def _session_from_flags(data: dict) -> dict:
    """Settings 2.2 → 2.3: Lade-Flags zur Art der Lade-Session; mehrere gesetzte Flags ergeben keine."""
    migrated = dict(data)
    kinds = [kind for kind, key in OLD_SESSION_FLAGS.items() if migrated.pop(key, False)]
    if len(kinds) > 1:
        _LOGGER.warning("Solakon: mehrere Lade-Sessions gespeichert (%s), keine übernommen", ", ".join(kinds))
    migrated.setdefault(CHARGE_SESSION_KEY, kinds[0] if len(kinds) == 1 else SESSION_NONE)
    return migrated


def _export_limit_mode(hass: HomeAssistant, entry_id: str, data: dict) -> dict:
    """Settings 2.3 → 2.4: Modus `hard_limits` des Export-Limit-Abgleichs, wenn die Instanz eine
    Export-Limit-Entität zugeordnet hat; sonst gilt der Standard `off`. Ein schon gespeicherter Modus bleibt.
    """
    if S_EXPORT_LIMIT_MODE in data:
        return data
    entry = _entry(hass, entry_id)
    if entry is None or not entry.data.get(CONF_EXPORT_LIMIT):
        return data
    return {**data, S_EXPORT_LIMIT_MODE: EXPORT_LIMIT_HARD}


class SolakonStore(Store):
    """Store, dessen ausstehender `async_delay_save` sich vor dem Abräumen sofort schreiben lässt."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._queued = None

    def async_delay_save(self, data_func, delay: float = 0) -> None:
        """Wie `Store.async_delay_save`; merkt den Auftrag bis zu seinem Schreiben vor."""

        def write():
            """Auftrag als geschrieben vermerken und die Daten liefern."""
            self._queued = None
            return data_func()

        self._queued = write
        super().async_delay_save(write, delay)

    async def async_save(self, data) -> None:
        """Wie `Store.async_save`; ein ausstehender Auftrag ist damit überholt."""
        self._queued = None
        await super().async_save(data)

    async def async_remove(self) -> None:
        """Wie `Store.async_remove`; ein ausstehender Auftrag entfällt mit der Datei."""
        self._queued = None
        await super().async_remove()

    async def async_write_pending(self) -> None:
        """Ausstehenden Auftrag jetzt schreiben; ohne Auftrag nichts."""
        if self._queued is not None:
            await self.async_save(self._queued())


class SolakonSettingsStore(SolakonStore):
    """Settings-Speicher der Instanz `entry_id` unter `<DOMAIN>_<entry_id>`, in der aktuellen Speicherversion."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        super().__init__(hass, STORAGE_VERSION, f"{DOMAIN}_{entry_id}", minor_version=STORAGE_MINOR_VERSION)
        self.entry_id = entry_id

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict
    ) -> dict:
        """Schritte von der gespeicherten Version bis 2.4; neuere Stände bleiben unverändert."""
        if old_major_version < 2:
            old_data = _settings_v2(old_data)
        if (old_major_version, old_minor_version) < (2, 2):
            old_data = await _capacity_to_dist(self.hass, self.entry_id, old_data)
        if (old_major_version, old_minor_version) < (2, 3):
            old_data = _session_from_flags(old_data)
        if (old_major_version, old_minor_version) < (2, 4):
            old_data = _export_limit_mode(self.hass, self.entry_id, old_data)
        return old_data


class SolakonDistStore(SolakonStore):
    """Verteilungsspeicher aller Netzgruppen."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict
    ) -> dict:
        """Hebt Version 1 auf 2: flache Form verschachteln, Zwei-Feld-Modus auflösen."""
        if old_major_version >= 2 or not old_data:
            return old_data

        if DIST_MODE in old_data or DIST_GLOBAL_MAX in old_data:
            flat = _migrate_dist_mode(old_data)
            return {gk: dict(flat) for gk in _grid_groups(self.hass)}
        return {gk: _migrate_dist_mode(cfg) for gk, cfg in old_data.items()}


class SolakonSocSwitchStore(SolakonStore):
    """Speicher des `soc_switch`-Zustands aller Netzgruppen."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict
    ) -> dict:
        """Hebt Version 1 auf 2: der flache Zustand gilt für jede vorhandene Netzgruppe."""
        if old_major_version >= 2 or not old_data:
            return old_data
        return {gk: dict(old_data) for gk in _grid_groups(self.hass)}


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Config-Entry-Schritte in der Entitätsregistrierung.

    1.1 → 1.2: Binärsensoren der Lade-Flags entfernen. 1.2 → 1.3: unique_id der
    Nacht-Forcierung auf `forecast_zone1_forced`; die Entity-ID bleibt.
    """
    if entry.version == 1 and entry.minor_version < 2:
        registry = er.async_get(hass)
        for key in OLD_SESSION_FLAGS.values():
            if entity_id := registry.async_get_entity_id("binary_sensor", DOMAIN, f"{entry.entry_id}_{key}"):
                registry.async_remove(entity_id)
        hass.config_entries.async_update_entry(entry, minor_version=2)
    if entry.version == 1 and entry.minor_version < 3:
        registry = er.async_get(hass)
        old, new = (f"{entry.entry_id}_{key}" for key in (OLD_ZONE1_FORCED_KEY, ZONE1_FORCED_KEY))
        if entity_id := registry.async_get_entity_id("binary_sensor", DOMAIN, old):
            registry.async_update_entity(entity_id, new_unique_id=new)
        hass.config_entries.async_update_entry(entry, minor_version=3)
    return True
