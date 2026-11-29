"""Coordenador: lê /zeroconf/info periodicamente e compartilha com as entidades."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SonoffDiyClient, SonoffDiyError, SonoffDiyState
from . import const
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
        self._confirmacao: asyncio.Task | None = None   # no máximo uma releitura pendente por aparelho
        self._geracao = 0                               # muda a cada comando: descarta leituras antigas

    async def _async_update_data(self) -> SonoffDiyState:
        try:
            return await self.client.get_info()
        except SonoffDiyError as err:
            raise UpdateFailed(str(err)) from err

    def async_rele_confirmado(self, ligar: bool) -> None:
        """O aparelho aceitou o comando: publica o novo estado na hora (Alexa/Google/Matter recebem
        imediatamente) e relê o aparelho em segundo plano para confirmar."""
        self._geracao += 1
        self.async_set_updated_data(self.data.com_rele(ligar))
        if self._confirmacao is None or self._confirmacao.done():
            # tarefa ligada à entrada: o HA a cancela sozinho ao descarregar/remover a integração
            self._confirmacao = self.config_entry.async_create_background_task(
                self.hass, self._confirmar(), f"{DOMAIN} confirmar {self.client.device_id}"
            )

    async def _confirmar(self) -> None:
        await asyncio.sleep(const.CONFIRMACAO_APOS)
        while True:
            geracao = self._geracao
            try:
                estado = await self.client.get_info()
            except SonoffDiyError:
                await self.async_request_refresh()
                return
            if geracao == self._geracao:      # nenhum comando novo durante a leitura
                self.async_set_updated_data(estado)
                return
            await asyncio.sleep(const.CONFIRMACAO_APOS)   # chegou outro comando: confirma de novo depois

    async def async_refresh_after_command(self) -> None:
        """Lê o estado logo após um comando. O async_request_refresh tem espera de 10 s
        entre chamadas, o que deixaria a tela errada ao ligar e desligar em seguida."""
        try:
            self.async_set_updated_data(await self.client.get_info())
        except SonoffDiyError:
            await self.async_request_refresh()
