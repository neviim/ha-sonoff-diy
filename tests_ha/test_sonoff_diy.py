"""Testes da integração Sonoff DIY com um Sonoff simulado na camada HTTP."""

from __future__ import annotations

import json

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sonoff_diy.const import CONF_DEVICE_ID, DOMAIN

HOST, PORT, DEVID = "192.168.0.181", 8081, "1000abcdef"
BASE = f"http://{HOST}:{PORT}/zeroconf"


class SonoffFalso:
    """Simula o firmware: exige o ID (como o 3.7.6+), guarda o estado e registra as chamadas."""

    def __init__(self, multicanal: bool = False, exige_id: bool = True, erro: int = 0) -> None:
        self.multicanal, self.exige_id, self.erro = multicanal, exige_id, erro
        self.chamadas: list[tuple[str, dict]] = []
        if multicanal:
            self.estado = {
                "switches": [{"switch": "off", "outlet": i} for i in range(4)],
                "configure": [{"startup": "off", "outlet": i} for i in range(4)],
            }
        else:
            self.estado = {"switch": "off", "startup": "off"}
        self.estado.update(deviceid=DEVID, fwVersion="3.5.0", ssid="RedeTeste", signalStrength=-54)

    def registrar(self, aioclient_mock: AiohttpClientMocker) -> None:
        for cmd in ("info", "switch", "switches", "startup", "startups"):
            aioclient_mock.post(f"{BASE}/{cmd}", side_effect=self._responder(cmd))

    def _responder(self, cmd: str):
        async def responder(method, url, data):
            from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

            corpo = data if isinstance(data, dict) else json.loads(data or "{}")
            self.chamadas.append((cmd, corpo))
            resp: dict = {"seq": len(self.chamadas), "error": 0}
            d = corpo.get("data", {})
            if self.erro:
                resp["error"] = self.erro
            elif self.exige_id and corpo.get("deviceid") != DEVID:
                resp["error"] = 404
            elif cmd == "info":
                resp["data"] = self.estado
            elif cmd == "switch":
                self.estado["switch"] = d["switch"]
            elif cmd == "switches":
                for s in d["switches"]:
                    self.estado["switches"][s["outlet"]]["switch"] = s["switch"]
            elif cmd == "startup":
                self.estado["startup"] = d["startup"]
            elif cmd == "startups":
                assert len(d["configure"]) == 4
                self.estado["configure"] = d["configure"]
            return AiohttpClientMockResponse(method, url, json=resp)

        return responder


def _entrada() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=DEVID,
        title=f"Sonoff {DEVID}",
        data={CONF_HOST: HOST, CONF_PORT: PORT, CONF_DEVICE_ID: DEVID},
    )


async def _iniciar(hass: HomeAssistant, entrada: MockConfigEntry) -> None:
    entrada.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()


# ---------------------------------------------------------------- fluxo manual

async def test_fluxo_manual_com_id(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    SonoffFalso().registrar(aioclient_mock)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] is FlowResultType.FORM
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT, CONF_DEVICE_ID: DEVID.upper()}
    )
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["result"].unique_id == DEVID
    assert r["data"] == {CONF_HOST: HOST, CONF_PORT: PORT, CONF_DEVICE_ID: DEVID}


async def test_fluxo_manual_sem_id_pede_id(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    SonoffFalso(exige_id=True).registrar(aioclient_mock)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT})
    assert r["type"] is FlowResultType.FORM
    assert r["errors"] == {"base": "device_id_required"}


async def test_fluxo_manual_firmware_antigo_sem_id(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Firmware que não exige ID: o ID vem do próprio /info."""
    SonoffFalso(exige_id=False).registrar(aioclient_mock)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: HOST, CONF_PORT: PORT})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["data"][CONF_DEVICE_ID] == DEVID


async def test_fluxo_manual_sem_resposta(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(f"{BASE}/info", exc=TimeoutError())
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: HOST, CONF_DEVICE_ID: DEVID})
    assert r["errors"] == {"base": "cannot_connect"}


async def test_fluxo_manual_modo_ewelink(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    SonoffFalso(erro=401).registrar(aioclient_mock)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: HOST, CONF_DEVICE_ID: DEVID})
    assert r["errors"] == {"base": "ewelink_mode"}


# ---------------------------------------------------------------- descoberta (mDNS)

def _descoberta(host: str = HOST, **props) -> ZeroconfServiceInfo:
    from ipaddress import ip_address

    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        hostname=f"eWeLink_{DEVID}.local.",
        name=f"eWeLink_{DEVID}._ewelink._tcp.local.",
        port=PORT,
        type="_ewelink._tcp.local.",
        properties={"id": DEVID, "type": "diy_plug", "txtvers": "1", **props},
    )


async def test_descoberta_e_confirmacao(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    SonoffFalso().registrar(aioclient_mock)
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_descoberta()
    )
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "zeroconf_confirm"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["data"] == {CONF_HOST: HOST, CONF_PORT: PORT, CONF_DEVICE_ID: DEVID}


async def test_descoberta_modo_ewelink_ignorada(hass: HomeAssistant) -> None:
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_descoberta(encrypt="true")
    )
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "ewelink_mode"


async def test_descoberta_atualiza_ip(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Se o roteador der outro IP ao Sonoff, a descoberta corrige a configuração."""
    SonoffFalso().registrar(aioclient_mock)
    entrada = _entrada()
    entrada.add_to_hass(hass)
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_descoberta("192.168.0.200")
    )
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"
    assert entrada.data[CONF_HOST] == "192.168.0.200"


# ---------------------------------------------------------------- entidades

@pytest.mark.parametrize("multicanal", [False, True], ids=["MINIR2", "MINIR3"])
async def test_entidades_e_controle(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, multicanal: bool
) -> None:
    sonoff = SonoffFalso(multicanal=multicanal)
    sonoff.registrar(aioclient_mock)
    entrada = _entrada()
    await _iniciar(hass, entrada)
    assert entrada.state is ConfigEntryState.LOADED

    # procura as entidades pelo unique_id (o entity_id depende do idioma)
    from homeassistant.helpers import entity_registry as er

    reg = er.async_get(hass)
    rele = reg.async_get_entity_id("switch", DOMAIN, f"{DEVID}_relay")
    inicial = reg.async_get_entity_id("select", DOMAIN, f"{DEVID}_startup")
    sinal = reg.async_get_entity_id("sensor", DOMAIN, f"{DEVID}_rssi")
    assert rele and inicial and sinal

    assert hass.states.get(rele).state == "off"
    assert hass.states.get(inicial).state == "off"
    assert hass.states.get(sinal).state == "-54"

    await hass.services.async_call("switch", "turn_on", {"entity_id": rele}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(rele).state == "on"
    assert sonoff.chamadas[-2][0] == ("switches" if multicanal else "switch")

    await hass.services.async_call("switch", "turn_off", {"entity_id": rele}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(rele).state == "off"

    await hass.services.async_call(
        "select", "select_option", {"entity_id": inicial, "option": "stay"}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(inicial).state == "stay"
    if multicanal:  # só o canal 0 muda
        assert [c["startup"] for c in sonoff.estado["configure"]] == ["stay", "off", "off", "off"]

    assert await hass.config_entries.async_unload(entrada.entry_id)
    assert entrada.state is ConfigEntryState.NOT_LOADED


async def test_aparelho_fora_do_ar_tenta_depois(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(f"{BASE}/info", exc=TimeoutError())
    entrada = _entrada()
    entrada.add_to_hass(hass)
    await hass.config_entries.async_setup(entrada.entry_id)
    await hass.async_block_till_done()
    assert entrada.state is ConfigEntryState.SETUP_RETRY
