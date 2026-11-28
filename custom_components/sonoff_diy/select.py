"""Seleção: o que o relé faz quando a energia volta (on / off / stay)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import STARTUP_OPTIONS, SonoffDiyError
from .coordinator import SonoffDiyConfigEntry
from .entity import SonoffDiyEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SonoffDiyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SonoffDiyStartup(entry.runtime_data, "startup")])


class SonoffDiyStartup(SonoffDiyEntity, SelectEntity):
    _attr_translation_key = "startup"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(STARTUP_OPTIONS)

    @property
    def current_option(self) -> str | None:
        valor = self.coordinator.data.startup
        return valor if valor in STARTUP_OPTIONS else None

    async def async_select_option(self, option: str) -> None:
        try:
            await self.coordinator.client.set_startup(option, self.coordinator.data)
        except SonoffDiyError as err:
            raise HomeAssistantError(f"Sonoff: {err}") from err
        await self.coordinator.async_refresh_after_command()
