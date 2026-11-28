"""Sonoff DIY: controle local de Sonoff em modo DIY (MINI, MINIR2, MINIR3), sem nuvem."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SonoffDiyClient
from .const import CONF_DEVICE_ID, DEFAULT_PORT
from .coordinator import SonoffDiyConfigEntry, SonoffDiyCoordinator

PLATFORMS: list[Platform] = [Platform.SWITCH, Platform.SELECT, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: SonoffDiyConfigEntry) -> bool:
    client = SonoffDiyClient(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        entry.data.get(CONF_PORT, DEFAULT_PORT),
        entry.data.get(CONF_DEVICE_ID, ""),
    )
    coordinator = SonoffDiyCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()  # sem resposta -> HA tenta de novo depois
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SonoffDiyConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
