"""Fluxo de configuração: manual (IP) ou descoberta automática por mDNS (_ewelink._tcp)."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import SonoffDiyClient, SonoffDiyConnectionError, SonoffDiyEncryptedError, SonoffDiyError
from .const import CONF_DEVICE_ID, DEFAULT_PORT, DOMAIN

RE_ID_NOME = re.compile(r"ewelink_([0-9a-f]{10})", re.I)


class SonoffDiyConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._descoberto: dict[str, Any] = {}

    async def _validar(self, host: str, port: int, device_id: str) -> str:
        """Lê /zeroconf/info. Devolve o ID do aparelho ou levanta SonoffDiyError."""
        client = SonoffDiyClient(async_get_clientsession(self.hass), host, port, device_id)
        estado = await client.get_info()
        return estado.device_id or device_id.lower()

    # ---- manual
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        erros: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            device_id = (user_input.get(CONF_DEVICE_ID) or "").strip().lower()
            try:
                device_id = await self._validar(host, port, device_id)
            except SonoffDiyConnectionError:
                erros["base"] = "cannot_connect"
            except SonoffDiyEncryptedError:
                erros["base"] = "ewelink_mode"
            except SonoffDiyError as err:
                erros["base"] = "device_id_required" if err.codigo == 404 else "not_sonoff"
            else:
                if not device_id:
                    erros["base"] = "device_id_required"
                else:
                    await self.async_set_unique_id(device_id)
                    self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: port})
                    return self.async_create_entry(
                        title=f"Sonoff {device_id}",
                        data={CONF_HOST: host, CONF_PORT: port, CONF_DEVICE_ID: device_id},
                    )

        padrao = user_input or {}
        esquema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=padrao.get(CONF_HOST, "")): str,
                vol.Optional(CONF_PORT, default=padrao.get(CONF_PORT, DEFAULT_PORT)): int,
                vol.Optional(CONF_DEVICE_ID, default=padrao.get(CONF_DEVICE_ID, "")): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=esquema, errors=erros)

    # ---- descoberta automática
    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        props = {str(k).lower(): v for k, v in (discovery_info.properties or {}).items()}
        if str(props.get("encrypt", "")).lower() == "true":
            return self.async_abort(reason="ewelink_mode")  # modo eWeLink: não é DIY
        device_id = str(props.get("id") or "").lower()
        if not device_id:
            achado = RE_ID_NOME.search(discovery_info.name or "")
            device_id = achado.group(1).lower() if achado else ""
        if not device_id:
            return self.async_abort(reason="not_sonoff")

        host, port = discovery_info.host, discovery_info.port or DEFAULT_PORT
        await self.async_set_unique_id(device_id)
        self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: port})

        self._descoberto = {CONF_HOST: host, CONF_PORT: port, CONF_DEVICE_ID: device_id}
        self.context["title_placeholders"] = {"name": f"Sonoff {device_id}"}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        dados = self._descoberto
        if user_input is not None:
            try:
                await self._validar(dados[CONF_HOST], dados[CONF_PORT], dados[CONF_DEVICE_ID])
            except SonoffDiyConnectionError:
                return self.async_abort(reason="cannot_connect")
            except SonoffDiyError:
                return self.async_abort(reason="not_sonoff")
            return self.async_create_entry(title=f"Sonoff {dados[CONF_DEVICE_ID]}", data=dados)

        self._set_confirm_only()
        return self.async_show_form(
            step_id="zeroconf_confirm",
            description_placeholders={"device_id": dados[CONF_DEVICE_ID], "host": dados[CONF_HOST]},
        )
