"""Cliente assíncrono da API local do modo DIY da SONOFF (sem nuvem).

Protocolo: POST JSON em http://IP:8081/zeroconf/<comando>
corpo {"deviceid": "<id>", "data": {...}}; resposta {"seq": n, "error": 0, "data": {...}}.
https://help.sonoff.tech/docs/DIY-MODE-API-PROTOCOL
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from typing import Any

import aiohttp

DEFAULT_PORT = 8081
_INTERVALO_MINIMO = 0.25  # o aparelho pede >= 200 ms entre chamadas
_LIMITE_RESPOSTA = 64 * 1024  # a resposta do Sonoff tem menos de 1 KB
RE_DEVICE_ID = re.compile(r"^[0-9a-f]{10}$")


def device_id_valido(valor: Any) -> bool:
    return bool(RE_DEVICE_ID.match(str(valor or "")))

ERROS_DIY = {
    400: "requisição recusada (formato inválido)",
    401: "o aparelho está em modo eWeLink (criptografado), não em modo DIY",
    404: "ID do dispositivo ausente ou incorreto",
    422: "parâmetro não suportado por este modelo/firmware",
    500: "erro interno do aparelho",
}

STARTUP_OPTIONS = ("on", "off", "stay")


class SonoffDiyError(Exception):
    """Erro genérico ao falar com o Sonoff."""

    def __init__(self, mensagem: str, codigo: int | None = None) -> None:
        super().__init__(mensagem)
        self.codigo = codigo


class SonoffDiyConnectionError(SonoffDiyError):
    """Sem resposta do aparelho (desligado, IP errado, fora da rede)."""


class SonoffDiyEncryptedError(SonoffDiyError):
    """O aparelho está em modo eWeLink (exige criptografia)."""


class SonoffDiyClient:
    """Fala com um Sonoff em modo DIY. Serializa as chamadas e respeita o intervalo mínimo."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int = DEFAULT_PORT,
        device_id: str = "",
        timeout: float = 5.0,
    ) -> None:
        self._session = session
        self.host = host
        self.port = int(port)
        self.device_id = (device_id or "").lower()
        self._timeout = timeout
        self._lock = asyncio.Lock()
        self._ultima = 0.0

    async def call(self, comando: str, dados: dict[str, Any] | None = None) -> dict[str, Any]:
        """Executa um comando e devolve o campo "data" da resposta."""
        url = f"http://{self.host}:{self.port}/zeroconf/{comando}"
        corpo = {"deviceid": self.device_id, "data": dados or {}}
        async with self._lock:
            espera = _INTERVALO_MINIMO - (time.monotonic() - self._ultima)
            if espera > 0:
                await asyncio.sleep(espera)
            try:
                async with self._session.post(
                    url, json=corpo, timeout=aiohttp.ClientTimeout(total=self._timeout), allow_redirects=False
                ) as resp:
                    bruto = await resp.content.read(_LIMITE_RESPOSTA + 1)  # nunca lê uma resposta enorme
                    status = resp.status
                if len(bruto) > _LIMITE_RESPOSTA:
                    raise SonoffDiyError(f"{self.host}:{self.port} respondeu algo grande demais para um Sonoff")
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
                raise SonoffDiyConnectionError(
                    f"sem resposta de {self.host}:{self.port} ({err.__class__.__name__})"
                ) from err
            finally:
                self._ultima = time.monotonic()

        try:
            resposta = json.loads(bruto.decode("utf-8", "replace"))
        except (ValueError, RecursionError):
            resposta = None
        if not isinstance(resposta, dict) or not ("error" in resposta or "seq" in resposta):
            raise SonoffDiyError(f"{self.host}:{self.port} respondeu, mas não como um Sonoff (HTTP {status})")
        try:
            codigo = int(resposta.get("error", 0))
        except (TypeError, ValueError):
            codigo = -1
        if codigo == 401:
            raise SonoffDiyEncryptedError(ERROS_DIY[401], codigo)
        if codigo != 0:
            raise SonoffDiyError(
                f"o Sonoff recusou /{comando}: erro {codigo} ({ERROS_DIY.get(codigo, 'desconhecido')})", codigo
            )
        dados_resp = resposta.get("data", {})
        if isinstance(dados_resp, str):  # firmware 3.3.0 devolve "data" como texto JSON
            try:
                dados_resp = json.loads(dados_resp)
            except (ValueError, RecursionError):
                dados_resp = {}
        return dados_resp if isinstance(dados_resp, dict) else {}

    async def get_info(self) -> SonoffDiyState:
        info = await self.call("info")
        if info.get("deviceid"):
            informado = str(info["deviceid"]).lower()
            if not device_id_valido(informado):
                raise SonoffDiyError(f"{self.host}:{self.port} informou um ID fora do formato do Sonoff")
            self.device_id = informado
        return SonoffDiyState(info)

    async def set_switch(self, ligar: bool, multicanal: bool) -> None:
        valor = "on" if ligar else "off"
        if multicanal:  # MINIR3: protocolo de 4 canais, o relé é o canal 0
            await self.call("switches", {"switches": [{"switch": valor, "outlet": 0}]})
        else:
            await self.call("switch", {"switch": valor})

    async def set_startup(self, valor: str, estado: SonoffDiyState) -> None:
        if valor not in STARTUP_OPTIONS:
            raise ValueError(f"use um de {STARTUP_OPTIONS}")
        if estado.multicanal:  # a API exige os 4 canais; mantém os outros como estão
            atual = {
                c.get("outlet"): c.get("startup", "off")
                for c in estado.info.get("configure") or []
                if isinstance(c, dict)
            }
            config = [
                {"startup": valor if canal == 0 else atual.get(canal, "off"), "outlet": canal}
                for canal in range(4)
            ]
            await self.call("startups", {"configure": config})
        else:
            await self.call("startup", {"startup": valor})


class SonoffDiyState:
    """Leitura de /zeroconf/info, com os dois formatos (MINI/MINIR2 e MINIR3 multicanal)."""

    def __init__(self, info: dict[str, Any]) -> None:
        self.info = info

    @property
    def multicanal(self) -> bool:
        return isinstance(self.info.get("switches"), list)

    def com_rele(self, ligar: bool) -> SonoffDiyState:
        """Cópia do estado com o relé (canal 0 no MINIR3) já no valor confirmado pelo aparelho."""
        info = dict(self.info)
        valor = "on" if ligar else "off"
        if self.multicanal:
            info["switches"] = [
                {**c, "switch": valor} if isinstance(c, dict) and c.get("outlet") == 0 else c
                for c in self.info.get("switches") or []
            ]
        else:
            info["switch"] = valor
        return SonoffDiyState(info)

    def _canal0(self, lista: str, chave: str) -> Any:
        for item in self.info.get(lista) or []:
            if isinstance(item, dict) and item.get("outlet") == 0:
                return item.get(chave)
        return None

    @property
    def device_id(self) -> str:
        valor = str(self.info.get("deviceid") or "").lower()
        return valor if device_id_valido(valor) else ""

    @property
    def is_on(self) -> bool | None:
        valor = self._canal0("switches", "switch") if self.multicanal else self.info.get("switch")
        return None if valor is None else valor == "on"

    @property
    def startup(self) -> str | None:
        return self._canal0("configure", "startup") if self.multicanal else self.info.get("startup")

    @property
    def firmware(self) -> str | None:
        valor = self.info.get("fwVersion")
        return str(valor)[:32] if valor is not None else None

    @property
    def ssid(self) -> str | None:
        valor = self.info.get("ssid")
        return str(valor)[:64] if valor is not None else None

    @property
    def rssi(self) -> int | None:
        for chave in ("signalStrength", "rssi"):
            valor = self.info.get(chave)
            if isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor):
                return int(valor)
        return None

    @property
    def model(self) -> str:
        return "MINIR3 (multicanal)" if self.multicanal else "MINI / MINIR2"
