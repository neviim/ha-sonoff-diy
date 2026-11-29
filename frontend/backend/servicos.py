"""Operações sobre os Sonoff: leitura ao vivo, comandos, busca na rede, cadastro e monitor.

Usa o sonoff.py (na pasta acima de frontend/) como núcleo: API DIY, descoberta e inventário.
"""

from __future__ import annotations

import ipaddress
import json
import re
import shlex
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
if str(RAIZ_PROJETO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROJETO))
import sonoff  # noqa: E402

from . import firmware  # noqa: E402
from .homeassistant import ConfigHA, ErroHA  # noqa: E402
from .db import Banco  # noqa: E402

RE_ID = re.compile(r"^[0-9a-f]{10}$")
MANIFESTO = RAIZ_PROJETO / "custom_components" / "sonoff_diy" / "manifest.json"
RE_VERSAO = re.compile(r"^\d+\.\d+\.\d+$")


def versao_projeto(caminho: Path = MANIFESTO) -> str | None:
    """Versão publicada do projeto: a mesma do manifest.json da integração (fonte das releases).
    Lida a cada chamada, então muda sozinha quando o arquivo muda."""
    try:
        v = json.loads(Path(caminho).read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError, AttributeError):
        return None
    return v if isinstance(v, str) and RE_VERSAO.match(v) else None


class ErroServico(Exception):
    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.status = status


@dataclass
class Config:
    banco: Path
    ip_ap: str = sonoff.AP_IP_PADRAO
    rede: str | None = None                 # faixa para varredura (None = /24 do computador)
    porta_diy: int = sonoff.PORTA_DIY
    usar_mdns: bool = True
    intervalo_monitor: float = 15.0
    tentativas_localizar: int = 6
    intervalo_localizar: float = 10.0
    firmware_referencia: Path = firmware.ARQUIVO_REFERENCIA
    extras: dict = field(default_factory=dict)


def _data_br(texto):
    """'28/11/2026 15:01' -> timestamp (None se não der para ler)."""
    try:
        return time.mktime(time.strptime(str(texto), "%d/%m/%Y %H:%M"))
    except (TypeError, ValueError):
        return None


def _numero(valor):
    """Número de verdade ou None (o mysonoff.md pode ter sido editado à mão)."""
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) and abs(valor) < 1e6 else None


def _porta(valor):
    return valor if isinstance(valor, int) and not isinstance(valor, bool) and 1 <= valor <= 65535 else None


def tecnicos_de(s: "sonoff.SonoffDIY") -> dict:
    """Dados técnicos de um cliente já com info lida, no formato do banco."""
    info = s.info
    rssi = next((info[c] for c in ("signalStrength", "rssi") if isinstance(info.get(c), (int, float))), None)
    return {
        "modelo": s.modelo(), "firmware": info.get("fwVersion"), "ip": s.ip, "porta": s.porta,
        "ssid": info.get("ssid"), "bssid": info.get("bssid"), "rssi": rssi, "estado": s.estado(),
        "inicial": s.estado_inicial(), "pulso": info.get("pulse"), "pulso_ms": info.get("pulseWidth"),
        "multicanal": 1 if s.multicanal else 0, "online": 1, "ultimo_erro": None, "ultimo_contato": time.time(),
    }


class Servicos:
    def __init__(self, config: Config):
        self.config = config
        # Arquivos que o sonoff.py gera durante uma configuração feita pelo Studio ficam junto do banco
        # (frontend/data/), e não na raiz do projeto, que é a pasta do script de linha de comando.
        pasta = Path(config.banco).parent
        sonoff.ARQUIVO_DADOS = pasta / "sonoff_mini_dispositivos.json"
        sonoff.ARQUIVO_PAGINA_AP = pasta / "sonoff_ap_pagina.html"
        self.banco = Banco(config.banco)
        self.ha = ConfigHA(pasta / "home_assistant.json")    # endereço e token do Home Assistant (600)
        self.ocupado_wifi = threading.Event()     # ligado enquanto uma configuração mexe no Wi-Fi
        self._monitor: threading.Thread | None = None
        self._parar = threading.Event()

    # ------------------------------------------------------------ apresentação
    def dispositivo(self, devid: str, detalhes: bool = False) -> dict:
        d = self.banco.obter(devid)
        if not d:
            raise ErroServico("aparelho não cadastrado", 404)
        d["nome"] = d.get("apelido") or f"Sonoff {d['id']}"
        d["firmware_info"] = self._firmware().get(d["id"])
        if detalhes:
            d["leituras"] = self.banco.leituras(devid)
            d["eventos"] = self.banco.eventos(devid, 30)
            base = f"http://{d['ip']}:{d['porta']}/zeroconf"

            def comando(cmd, dados):       # pronto para colar no terminal: tudo entre aspas seguras
                corpo = json.dumps({"deviceid": d["id"], "data": dados}, separators=(",", ":"))
                return f"curl -X POST {shlex.quote(f'{base}/{cmd}')} -d {shlex.quote(corpo)}"
            d["api_local"] = {
                "info": comando("info", {}),
                "ligar": comando("switch", {"switch": "on"}),
                "desligar": comando("switch", {"switch": "off"}),
            }
            d["home_assistant"] = {"integracao": "sonoff_diy", "entidade": f"switch.sonoff_{d['id']}"}
        return d

    def _firmware(self, lista: list[dict] | None = None) -> dict[str, dict]:
        lista = self.banco.listar() if lista is None else lista
        return firmware.avaliar(lista, firmware.carregar_referencia(self.config.firmware_referencia))

    def _anotar_firmware(self, devid: str, anterior: str | None, novo: str | None) -> None:
        if anterior and novo and anterior != novo:
            self.banco.evento("firmware", f"firmware mudou de {anterior} para {novo}", devid)

    def listar(self) -> list[dict]:
        saida = []
        dispositivos = self.banco.listar()
        fw = self._firmware(dispositivos)
        for d in dispositivos:
            d["nome"] = d.get("apelido") or f"Sonoff {d['id']}"
            d["firmware_info"] = fw.get(d["id"])
            d["leituras"] = self.banco.leituras(d["id"], 40)
            saida.append(d)
        return saida

    # ------------------------------------------------------------ cadastro
    def registrar_cliente(self, s: "sonoff.SonoffDIY", evento: str | None = None, **extras) -> dict:
        """Grava no banco (e no mysonoff.md) um aparelho com info lida."""
        antes = self.banco.obter(s.deviceid)
        novo = antes is None
        tec = tecnicos_de(s)
        tec.update({k: v for k, v in extras.items() if v is not None})
        self.banco.salvar_tecnico(s.deviceid, **tec)
        self.banco.registrar_leitura(s.deviceid, tec["rssi"], tec["estado"], True)
        sonoff.atualizar_mysonoff(s)
        self._anotar_firmware(s.deviceid, (antes or {}).get("firmware"), tec.get("firmware"))
        if novo:
            self.banco.evento("cadastro", f"aparelho cadastrado ({tec['ip']})", s.deviceid)
        if evento:
            self.banco.evento("info", evento, s.deviceid)
        return self.dispositivo(s.deviceid)

    def importar_mysonoff(self) -> int:
        """Traz para o banco os aparelhos já listados no mysonoff.md (inclusive apelido e local)."""
        arquivo = sonoff.ARQUIVO_MYSONOFF
        if not Path(arquivo).exists():
            return 0
        bloco = sonoff.RE_BLOCO_JSON.search(Path(arquivo).read_text(encoding="utf-8"))
        try:
            itens = json.loads(bloco.group(2)).get("dispositivos", []) if bloco else []
        except ValueError:
            return 0
        n = 0
        for it in itens:
            devid = str(it.get("id") or "").lower()
            if not RE_ID.match(devid) or self.banco.obter(devid):
                continue
            rede, rele = it.get("rede") or {}, it.get("rele") or {}
            rede = dict(rede, sinal_dbm=_numero(rede.get("sinal_dbm")), porta_api=_porta(rede.get("porta_api")))
            self.banco.salvar_tecnico(
                devid, modelo=it.get("modelo"), firmware=it.get("firmware"), ip=rede.get("ip"),
                porta=rede.get("porta_api") or sonoff.PORTA_DIY, ssid=rede.get("ssid"),
                bssid=rede.get("bssid_ponto_de_acesso"), rssi=rede.get("sinal_dbm"),
                estado=rele.get("estado_na_leitura"), inicial=rele.get("ao_voltar_energia"),
                pulso=rele.get("pulso"), pulso_ms=rele.get("pulso_duracao_ms"),
                multicanal=1 if "MINIR3" in str(it.get("modelo")) else 0, online=0,
                metodo_configuracao=(it.get("configuracao") or {}).get("metodo"),
                configurado_em=_data_br((it.get("configuracao") or {}).get("data")))
            self.banco.salvar_usuario(devid, apelido=it.get("apelido"), local=it.get("local"),
                                      observacoes=it.get("observacoes"), mac=rede.get("mac"),
                                      ip_reservado=bool(rede.get("ip_reservado_no_roteador")))
            self.banco.evento("cadastro", "importado do mysonoff.md", devid)
            n += 1
        return n

    def adicionar_manual(self, ip: str, porta: int | None, devid: str | None) -> dict:
        ip = (ip or "").strip()
        if not ip:
            raise ErroServico("informe o IP do aparelho")
        try:
            ip = str(ipaddress.ip_address(ip))
        except ValueError:
            raise ErroServico("IP inválido: use o formato 192.168.0.50") from None
        try:
            porta = int(porta or self.config.porta_diy)
        except (TypeError, ValueError):
            porta = 0
        if not 1 <= porta <= 65535:
            raise ErroServico("porta inválida (1 a 65535)")
        devid = (devid or "").strip().lower() or None
        if devid and not RE_ID.match(devid):
            raise ErroServico("o ID tem 10 caracteres, de 0-9 e a-f (ex.: 1000a1b2c3)")
        try:
            s = sonoff.conectar(ip, porta, devid, timeout=4)
        except sonoff.ErroSonoff as e:
            raise ErroServico(str(e), 502) from None
        return self.registrar_cliente(s, "adicionado manualmente pelo IP")

    def editar(self, devid: str, campos: dict) -> dict:
        antes = self.banco.obter(devid)
        if not antes:
            raise ErroServico("aparelho não cadastrado", 404)
        if campos.get("mac") and not re.match(r"^([0-9a-f]{2}[:-]){5}[0-9a-f]{2}$", str(campos["mac"]).strip(), re.I):
            raise ErroServico("MAC inválido (use o formato AA:BB:CC:DD:EE:FF)")
        self.banco.salvar_usuario(devid, **campos)
        mudou = [k for k in campos if k in ("apelido", "local", "observacoes", "mac", "ip_reservado")
                 and antes.get(k) != self.banco.obter(devid).get(k)]
        if mudou:
            self.banco.evento("edicao", "dados editados: " + ", ".join(mudou), devid)
        return self.dispositivo(devid, detalhes=True)

    def remover(self, devid: str) -> None:
        if not self.banco.remover(devid):
            raise ErroServico("aparelho não cadastrado", 404)
        self.banco.evento("remocao", f"aparelho {devid} removido do cadastro (o Sonoff não foi alterado)")

    # ------------------------------------------------------------ operações ao vivo
    def _cliente(self, devid: str) -> "sonoff.SonoffDIY":
        d = self.banco.obter(devid)
        if not d:
            raise ErroServico("aparelho não cadastrado", 404)
        if not d.get("ip"):
            raise ErroServico("o aparelho ainda não tem IP conhecido; use Procurar", 409)
        return sonoff.SonoffDIY(d["ip"], d["porta"] or sonoff.PORTA_DIY, d["id"])

    def _executar(self, devid: str, acao, mensagem: str | None) -> dict:
        s = self._cliente(devid)
        try:
            s.obter_info(timeout=4)
            if acao:
                acao(s)
                s.obter_info(timeout=4)
        except sonoff.ErroSonoff as e:
            self.banco.salvar_tecnico(devid, online=0, ultimo_erro=str(e))
            self.banco.registrar_leitura(devid, None, None, False)
            raise ErroServico(f"o Sonoff não respondeu: {e}", 502) from None
        self.registrar_cliente(s, mensagem)
        return self.dispositivo(devid, detalhes=True)

    def atualizar(self, devid: str) -> dict:
        return self._executar(devid, None, None)

    def definir_rele(self, devid: str, ligar: bool) -> dict:
        return self._executar(devid, lambda s: s.definir(ligar), "relé " + ("ligado" if ligar else "desligado"))

    def alternar(self, devid: str) -> dict:
        return self._executar(devid, lambda s: s.definir(s.estado() != "on"), "relé alternado")

    def definir_inicial(self, devid: str, valor: str) -> dict:
        if valor not in sonoff.INICIAL:
            raise ErroServico("use on, off ou stay")
        return self._executar(devid, lambda s: s.definir_estado_inicial(valor),
                              f"estado ao voltar a energia: {sonoff.INICIAL[valor]}")

    def trocar_rede(self, devid: str, ssid: str, senha: str) -> dict:
        avisos, valido = sonoff.validar_wifi(ssid or "", senha or "")
        if not valido:
            raise ErroServico("; ".join(avisos))
        s = self._cliente(devid)
        try:
            confirmado = s.trocar_wifi(ssid, senha)
        except sonoff.ErroSonoff as e:
            raise ErroServico(f"o Sonoff recusou: {e}", 502) from None
        self.banco.salvar_tecnico(devid, ssid=ssid, online=0)
        self.banco.evento("wifi", f"rede Wi-Fi trocada para {ssid}", devid)
        return {"confirmado": confirmado, "avisos": avisos}

    def procurar(self) -> dict:
        resultados = sonoff.procurar(self.config.rede, self.config.porta_diy, self.config.usar_mdns, True)
        encontrados, pendentes = [], []
        for r in resultados:
            if r.get("situacao") == "diy" and r.get("cliente"):
                self.registrar_cliente(r["cliente"])
                encontrados.append(r["cliente"].deviceid)
            else:
                pendentes.append({"ip": r["ip"], "situacao": r.get("situacao"), "detalhe": r.get("detalhe")})
        self.banco.evento("busca", f"busca na rede: {len(encontrados)} Sonoff em modo DIY")
        return {"encontrados": encontrados, "outros": pendentes, "dispositivos": self.listar()}

    # ------------------------------------------------------------ monitor
    def ler_todos(self) -> None:
        """Lê todos os aparelhos (sem gravar no mysonoff.md) e registra quem caiu ou voltou."""
        for d in self.banco.listar():
            if self._parar.is_set() or self.ocupado_wifi.is_set() or not d.get("ip"):
                continue
            s = sonoff.SonoffDIY(d["ip"], d["porta"] or sonoff.PORTA_DIY, d["id"])
            try:
                s.obter_info(timeout=3)
            except sonoff.ErroSonoff as e:
                if d.get("online"):
                    self.banco.evento("offline", "parou de responder", d["id"])
                self.banco.salvar_tecnico(d["id"], online=0, ultimo_erro=str(e))
                self.banco.registrar_leitura(d["id"], None, None, False)
                continue
            if not d.get("online"):
                self.banco.evento("online", "voltou a responder", d["id"])
            tec = tecnicos_de(s)
            self._anotar_firmware(d["id"], d.get("firmware"), tec.get("firmware"))
            self.banco.salvar_tecnico(d["id"], **tec)
            self.banco.registrar_leitura(d["id"], tec["rssi"], tec["estado"], True)

    def iniciar_monitor(self) -> None:
        def laco():
            while not self._parar.wait(self.config.intervalo_monitor):
                try:
                    self.ler_todos()
                except Exception as e:      # o monitor nunca derruba o servidor
                    print(f"  [monitor] {e}")
        self._monitor = threading.Thread(target=laco, name="monitor-sonoff", daemon=True)
        self._monitor.start()

    def parar(self) -> None:
        self._parar.set()

    # ------------------------------------------------------------ Home Assistant
    def _cliente_ha(self):
        try:
            return self.ha.cliente()
        except ErroHA as e:
            raise ErroServico(str(e)) from None

    def ha_estado(self) -> dict:
        return self.ha.publico()

    def ha_salvar(self, url: str, token: str | None) -> dict:
        try:
            self.ha.salvar(url, token)
        except ErroHA as e:
            raise ErroServico(str(e)) from None
        self.banco.evento("home_assistant", "conexão com o Home Assistant configurada")
        return self.ha_testar()

    def ha_apagar(self) -> dict:
        self.ha.apagar()
        self.banco.evento("home_assistant", "conexão com o Home Assistant removida")
        return self.ha.publico()

    def ha_testar(self) -> dict:
        saida = self.ha.publico()
        try:
            saida.update(self._cliente_ha().testar())
        except ErroHA as e:
            saida.update(conectado=False, erro=str(e))
        return saida

    def ha_adicionar(self, ids: list[str] | None = None) -> dict:
        cliente = self._cliente_ha()
        lista = self.banco.listar()
        if ids:
            pedidos = {str(i).lower() for i in ids}
            desconhecidos = pedidos - {d["id"] for d in lista}
            if desconhecidos:
                raise ErroServico(f"aparelho não cadastrado: {', '.join(sorted(desconhecidos))}", 404)
            lista = [d for d in lista if d["id"] in pedidos]
        resultados = []
        for d in lista:
            if not d.get("ip"):
                r = {"situacao": "erro", "mensagem": "o Studio não sabe o IP deste aparelho (use Ler agora)"}
            else:
                try:
                    r = cliente.adicionar(d["ip"], d.get("porta") or sonoff.PORTA_DIY, d["id"])
                except ErroHA as e:
                    raise ErroServico(str(e), 502) from None
            r["id"] = d["id"]
            r["nome"] = d.get("apelido") or f"Sonoff {d['id']}"
            if r["situacao"] == "adicionado":
                self.banco.evento("home_assistant", "adicionado ao Home Assistant", d["id"])
            resultados.append(r)
        return {"resultados": resultados}

    # ------------------------------------------------------------ estado geral
    def estado(self) -> dict:
        valores = sonoff.carregar_env(sonoff.ARQUIVO_ENV) or {}
        ssid, senha, devid = sonoff.wifi_do_env(valores)
        lista = self.banco.listar()
        return {
            "versao": sonoff.VERSAO,
            "versao_projeto": versao_projeto(),
            "macos": sonoff.platform.system() == "Darwin",
            "env": {"existe": bool(valores), "ssid": ssid or None, "tem_senha": bool(senha),
                    "sonoff_id": devid or None, "chaves_ssid": list(sonoff.CHAVES_SSID),
                    "chaves_senha": list(sonoff.CHAVES_SENHA)},
            "dispositivos": {"total": len(lista), "online": sum(1 for d in lista if d.get("online")),
                             "firmware_desatualizado": sum(1 for f in self._firmware(lista).values()
                                                           if f["situacao"] == "desatualizado")},
            "ocupado_wifi": self.ocupado_wifi.is_set(),
        }
