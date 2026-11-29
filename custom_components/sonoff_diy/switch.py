"""Interruptor: o relé do Sonoff."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import SonoffDiyError
from .coordinator import SonoffDiyConfigEntry
from .entity import SonoffDiyEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: SonoffDiyConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([SonoffDiyRelay(entry.runtime_data, "relay")])


class SonoffDiyRelay(SonoffDiyEntity, SwitchEntity):
    _attr_name = None  # usa o nome do dispositivo
    _attr_translation_key = "relay"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.is_on

    async def _definir(self, ligar: bool) -> None:
        try:
            await self.coordinator.client.set_switch(ligar, self.coordinator.data.multicanal)
        except SonoffDiyError as err:
            raise HomeAssistantError(f"Sonoff: {err}") from err
        self.coordinator.async_rele_confirmado(ligar)   # estado na hora; releitura em segundo plano

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._definir(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._definir(False)
