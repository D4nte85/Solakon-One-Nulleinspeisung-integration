"""Select platform — Settings-Auswahl der Instanz."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, S_EXPORT_LIMIT_MODE, SETTINGS_SCHEMA
from .coordinator import SolakonCoordinator
from .entity_base import SolakonEntity


class SettingSelect(SolakonEntity, SelectEntity):
    """Wählt den Wert eines Auswahl-Settings der Instanz; Optionen aus dem Schema."""

    def __init__(self, coord: SolakonCoordinator, key: str, icon: str) -> None:
        super().__init__(coord, key, translation_key=key, icon=icon, entity_category=EntityCategory.CONFIG)
        self._key = key
        self._attr_options = list(SETTINGS_SCHEMA[key].choices)

    @property
    def current_option(self) -> str:
        """Wert des Settings-Eintrags."""
        return str(self._coordinator.settings[self._key])

    async def async_select_option(self, option: str) -> None:
        """Settings-Eintrag setzen."""
        await self._coordinator.async_update_settings({self._key: option})


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback
) -> None:
    """Auswahl-Settings der Instanz anlegen."""
    coord: SolakonCoordinator = hass.data[DOMAIN][entry.entry_id]
    add([SettingSelect(coord, S_EXPORT_LIMIT_MODE, "mdi:transmission-tower-export")])
