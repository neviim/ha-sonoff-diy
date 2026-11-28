"""Coordenador: lê /zeroconf/info periodicamente e compartilha com as entidades."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SonoffDiyClient, SonoffDiyError, SonoffDiyState
from .const import DOMAIN, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

type SonoffDiyConfigEntry = ConfigEntry[SonoffDiyCoordinator]


class SonoffDiyCoordinator(DataUpdateCoordinator[SonoffDiyState]):
    """Mantém o estado mais recente do aparelho."""

    config_entry: SonoffDiyConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SonoffDiyConfigEntry, client: SonoffDiyClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {client.device_id or client.host}",
            update_interval=SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> SonoffDiyState:
        try:
            return await self.client.get_info()
        except SonoffDiyError as err:
            raise UpdateFailed(str(err)) from err

    async def async_refresh_after_command(self) -> None:
        """Lê o estado logo após um comando. O async_request_refresh tem espera de 10 s
        entre chamadas, o que deixaria a tela errada ao ligar e desligar em seguida."""
        try:
            self.async_set_updated_data(await self.client.get_info())
        except SonoffDiyError:
            await self.async_request_refresh()
