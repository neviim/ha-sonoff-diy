"""O botão "Adicionar ao Home Assistant" do Studio contra a API REST de um Home Assistant real (em memória).

Roda o mesmo ClienteHA do Studio (frontend/backend/homeassistant.py); só o transporte HTTP é trocado pelo
cliente de testes do Home Assistant, autenticado como administrador. Assim as rotas, os campos enviados e a
leitura das respostas são conferidos contra o código verdadeiro do Home Assistant.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sonoff_diy.const import DOMAIN

from .test_sonoff_diy import BASE, DEVID, HOST, PORT, SonoffFalso

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "frontend"))
from backend.homeassistant import ClienteHA  # noqa: E402


class ClienteNoHAReal(ClienteHA):
    """ClienteHA do Studio falando com o Home Assistant do teste."""

    def __init__(self, http, loop) -> None:
        super().__init__("http://homeassistant.teste:8123", "token-de-teste-com-mais-de-20-caracteres")
        self.http, self.loop = http, loop

    def _req(self, metodo, caminho, corpo=None):
        async def chamar():
            resp = await self.http.request(metodo, caminho, json=corpo)
            texto = await resp.text()
            return resp.status, (json.loads(texto) if texto.strip() else {})
        return asyncio.run_coroutine_threadsafe(chamar(), self.loop).result(20)


async def _cliente(hass: HomeAssistant, hass_client) -> ClienteNoHAReal:
    assert await async_setup_component(hass, "api", {})
    assert await async_setup_component(hass, "config", {})
    await hass.async_block_till_done()
    return ClienteNoHAReal(await hass_client(), asyncio.get_running_loop())


async def test_testar_conexao(hass: HomeAssistant, hass_client) -> None:
    cliente = await _cliente(hass, hass_client)
    r = await hass.async_add_executor_job(cliente.testar)
    assert r["conectado"] is True and r["versao"]
    assert r["integracao_instalada"] is True          # a integração personalizada aparece nos fluxos disponíveis
    assert r["adicionados"] == []


async def test_adicionar_e_reconhecer_depois(hass: HomeAssistant, hass_client, aioclient_mock: AiohttpClientMocker) -> None:
    SonoffFalso().registrar(aioclient_mock)
    cliente = await _cliente(hass, hass_client)

    r = await hass.async_add_executor_job(cliente.adicionar, HOST, PORT, DEVID)
    assert r["situacao"] == "adicionado", r
    entradas = hass.config_entries.async_entries(DOMAIN)
    assert len(entradas) == 1 and entradas[0].unique_id == DEVID
    assert entradas[0].data == {"host": HOST, "port": PORT, "device_id": DEVID}

    assert await hass.async_add_executor_job(cliente.ids_adicionados) == {DEVID}
    r = await hass.async_add_executor_job(cliente.adicionar, HOST, PORT, DEVID)
    assert r["situacao"] == "ja_existe"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_sonoff_inacessivel_fecha_o_fluxo(hass: HomeAssistant, hass_client, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(f"{BASE}/info", exc=TimeoutError())
    cliente = await _cliente(hass, hass_client)
    r = await hass.async_add_executor_job(cliente.adicionar, HOST, PORT, DEVID)
    assert r["situacao"] == "erro" and "mesma rede" in r["mensagem"]
    assert hass.config_entries.flow.async_progress() == []    # nenhum fluxo ficou aberto no HA
    assert hass.config_entries.async_entries(DOMAIN) == []
