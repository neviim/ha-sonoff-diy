"""Testes da integração Sonoff DIY com um Sonoff simulado na camada HTTP."""

from __future__ import annotations

import asyncio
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

    def registrar(self, aioclient_mock: AiohttpClientMocker, base: str = BASE) -> None:
        for cmd in ("info", "switch", "switches", "startup", "startups"):
            aioclient_mock.post(f"{base}/{cmd}", side_effect=self._responder(cmd))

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
    """Se o roteador der outro IP ao Sonoff, a descoberta corrige a configuração (depois de confirmar o ID)."""
    SonoffFalso().registrar(aioclient_mock, f"http://192.168.0.200:{PORT}/zeroconf")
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
    assert sonoff.chamadas[-1][0] == ("switches" if multicanal else "switch")  # estado já veio do comando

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


# ---------------------------------------------------------------- segurança

async def test_descoberta_falsa_nao_troca_o_ip(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Um aparelho que anuncia o ID de outro, mas responde com ID diferente, não sequestra a configuração."""
    impostor = SonoffFalso(exige_id=False)
    impostor.estado["deviceid"] = "1000ffffff"
    impostor.registrar(aioclient_mock, f"http://192.168.0.66:{PORT}/zeroconf")
    entrada = _entrada()
    entrada.add_to_hass(hass)
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_descoberta("192.168.0.66")
    )
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "device_id_mismatch"
    assert entrada.data[CONF_HOST] == HOST


async def test_descoberta_sem_resposta_nao_troca_o_ip(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(f"http://192.168.0.67:{PORT}/zeroconf/info", exc=TimeoutError())
    entrada = _entrada()
    entrada.add_to_hass(hass)
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_descoberta("192.168.0.67")
    )
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "device_id_mismatch"
    assert entrada.data[CONF_HOST] == HOST


async def test_descoberta_com_id_invalido(hass: HomeAssistant) -> None:
    r = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_ZEROCONF}, data=_descoberta(id="1000abcdef'$(x)")
    )
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "not_sonoff"


async def test_fluxo_manual_id_invalido(hass: HomeAssistant) -> None:
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: HOST, CONF_DEVICE_ID: "nao-e-id"})
    assert r["type"] is FlowResultType.FORM and r["errors"] == {"base": "invalid_device_id"}


async def test_resposta_enorme_e_recusada(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(f"{BASE}/info", text='{"error":0,"data":{"x":"' + "a" * 200_000 + '"}}')
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_HOST: HOST, CONF_DEVICE_ID: DEVID})
    assert r["errors"] == {"base": "not_sonoff"}


def test_valores_estranhos_do_aparelho() -> None:
    from custom_components.sonoff_diy.api import SonoffDiyState

    e = SonoffDiyState({"deviceid": "x'; rm", "signalStrength": float("nan"), "fwVersion": {"a": 1}, "ssid": 5})
    assert e.device_id == "" and e.rssi is None
    assert isinstance(e.firmware, str) and e.ssid == "5"


# ---------------------------------------------------------------- resposta rápida (Alexa/Google via Matter)

async def _rele(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, monkeypatch, multicanal=False):
    from homeassistant.helpers import entity_registry as er

    from custom_components.sonoff_diy import const

    monkeypatch.setattr(const, "CONFIRMACAO_APOS", 0.05)
    sonoff = SonoffFalso(multicanal=multicanal)
    sonoff.registrar(aioclient_mock)
    entrada = _entrada()
    await _iniciar(hass, entrada)
    rele = er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{DEVID}_relay")
    return sonoff, entrada, rele


@pytest.mark.parametrize("multicanal", [False, True], ids=["MINIR2", "MINIR3"])
async def test_estado_muda_antes_da_releitura(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, monkeypatch,
                                              multicanal: bool) -> None:
    sonoff, entrada, rele = await _rele(hass, aioclient_mock, monkeypatch, multicanal)
    leituras = sum(1 for c, _ in sonoff.chamadas if c == "info")
    await hass.services.async_call("switch", "turn_on", {"entity_id": rele}, blocking=True)
    assert hass.states.get(rele).state == "on"                         # na hora, sem esperar o aparelho
    assert sum(1 for c, _ in sonoff.chamadas if c == "info") == leituras  # nenhuma leitura ainda
    if multicanal:
        assert entrada.runtime_data.data.info["switches"][1]["switch"] == "off"   # só o canal 0
    await asyncio.sleep(0.6)            # 0,05 s de espera + intervalo mínimo de 0,25 s entre chamadas ao aparelho
    await hass.async_block_till_done()
    assert sum(1 for c, _ in sonoff.chamadas if c == "info") == leituras + 1  # confirmou em segundo plano
    assert hass.states.get(rele).state == "on"
    assert await hass.config_entries.async_unload(entrada.entry_id)


async def test_comando_recusado_nao_muda_o_estado(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker,
                                                  monkeypatch) -> None:
    from homeassistant.exceptions import HomeAssistantError

    sonoff, entrada, rele = await _rele(hass, aioclient_mock, monkeypatch)
    sonoff.erro = 400
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_on", {"entity_id": rele}, blocking=True)
    assert hass.states.get(rele).state == "off"
    assert entrada.runtime_data._confirmacao is None
    assert await hass.config_entries.async_unload(entrada.entry_id)


async def test_muitos_comandos_uma_unica_releitura_pendente(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker,
                                                            monkeypatch) -> None:
    sonoff, entrada, rele = await _rele(hass, aioclient_mock, monkeypatch)
    coord = entrada.runtime_data
    tarefas = set()
    for i in range(10):
        await hass.services.async_call("switch", "turn_on" if i % 2 == 0 else "turn_off", {"entity_id": rele},
                                       blocking=True)
        tarefas.add(coord._confirmacao)
    assert len(tarefas) == 1 and hass.states.get(rele).state == "off"
    await asyncio.sleep(0.8)
    await hass.async_block_till_done()
    assert coord._confirmacao.done() and hass.states.get(rele).state == "off"
    assert await hass.config_entries.async_unload(entrada.entry_id)


async def test_descarregar_cancela_a_releitura(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker,
                                               monkeypatch) -> None:
    from custom_components.sonoff_diy import const

    sonoff, entrada, rele = await _rele(hass, aioclient_mock, monkeypatch)
    monkeypatch.setattr(const, "CONFIRMACAO_APOS", 30)
    await hass.services.async_call("switch", "turn_on", {"entity_id": rele}, blocking=True)
    tarefa = entrada.runtime_data._confirmacao
    assert tarefa is not None and not tarefa.done()
    assert await hass.config_entries.async_unload(entrada.entry_id)
    await asyncio.sleep(0)
    assert tarefa.cancelled() or tarefa.done()


async def test_leitura_antiga_nao_desfaz_comando_novo(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker,
                                                      monkeypatch) -> None:
    """Se um comando chega enquanto a releitura está em andamento, o resultado antigo é descartado."""
    from custom_components.sonoff_diy.api import SonoffDiyState

    sonoff, entrada, rele = await _rele(hass, aioclient_mock, monkeypatch)
    coord = entrada.runtime_data
    leituras = []

    async def leitura_lenta():
        leituras.append(1)
        if len(leituras) == 1:            # 1ª releitura: um comando novo chega no meio dela
            coord._geracao += 1
            return SonoffDiyState({**sonoff.estado, "switch": "off"})   # valor antigo, que deve ser ignorado
        return SonoffDiyState({**sonoff.estado, "switch": "on"})

    monkeypatch.setattr(coord.client, "get_info", leitura_lenta)
    await hass.services.async_call("switch", "turn_on", {"entity_id": rele}, blocking=True)
    await asyncio.sleep(0.4)
    await hass.async_block_till_done()
    assert len(leituras) == 2                                # releu de novo em vez de aplicar a leitura antiga
    assert hass.states.get(rele).state == "on" and coord._confirmacao.done()
    assert await hass.config_entries.async_unload(entrada.entry_id)
