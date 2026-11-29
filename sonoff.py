#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sonoff.py - reconhece e reconfigura o SONOFF MINI (MINI, MINIR2, MINIR3)
usando o "modo DIY" oficial da SONOFF: controle 100% local, sem eWeLink e sem nuvem.

Uso
  python sonoff.py                    menu interativo (recomendado)
  python sonoff.py configurar         envia o Wi-Fi a um Sonoff em modo AP (rede ITEAD-...)
  python sonoff.py auto [--id ID]     faz o mesmo sozinho, com rede e senha lidas do .env
                                           (no macOS, com o ID, conecta o Wi-Fi à rede ITEAD-ID)
  python sonoff.py procurar           lista os Sonoff em modo DIY na rede local
  python sonoff.py info 192.168.0.50
  python sonoff.py ligar 192.168.0.50          (também: desligar, alternar)
  python sonoff.py inicial 192.168.0.50 stay   (on | off | stay)
  python sonoff.py wifi 192.168.0.50           muda a rede Wi-Fi do aparelho
  python sonoff.py diagnostico                 causas comuns de o eWeLink não achar
  python sonoff.py instrucoes                  como entrar em modo de pareamento

Opções (valem para qualquer comando)
  --id 1000a1b2c3        ID do aparelho (firmware 3.7.6+ exige; aparece no nome ITEAD-XXXXXXXXXX)
  --rede 192.168.0.0/24  faixa a varrer (padrão: a /24 deste computador)
  --porta 8081           porta da API DIY
  --sem-mdns | --sem-varredura

Requisitos: Python 3.7+, só biblioteca padrão (nada para instalar).
Tudo acontece na rede local. A senha do Wi-Fi nunca é gravada; IDs e IPs
encontrados ficam em data/sonoff_mini_dispositivos.json, e o inventário legível de cada
aparelho é mantido em mysonoff.md (ao lado deste arquivo).

Protocolo oficial: https://help.sonoff.tech/docs/DIY-MODE-API-PROTOCOL
"""

import argparse
import getpass
import http.client
import ipaddress
import json
import os
import platform
import re
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zlib
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace

VERSAO = "1.0"
AP_IP_PADRAO = "10.10.7.1"        # IP do Sonoff em modo AP (pareamento compatível)
PORTA_AP = 80                     # porta da página do modo AP (constante para os testes)
IP_ALTERNATIVO = "192.168.4.1"    # IP típico de Tasmota/ESPHome em modo AP
PORTA_DIY = 8081
MDNS_GRUPO, MDNS_PORTA = "224.0.0.251", 5353
SERVICO_MDNS = "_ewelink._tcp.local."
RE_ITEAD = re.compile(r"^ITEAD-([0-9a-f]{10})", re.I)
RE_ID = re.compile(r"^[0-9a-f]{10}$", re.I)
RE_5GHZ = re.compile(r"5\s*g(hz)?\b", re.I)
PASTA_DADOS = Path(__file__).resolve().with_name("data")                # arquivos gerados (fora do git)
ARQUIVO_DADOS = PASTA_DADOS / "sonoff_mini_dispositivos.json"
ARQUIVO_ENV = Path(__file__).resolve().with_name(".env")
ARQUIVO_MYSONOFF = Path(__file__).resolve().with_name("mysonoff.md")   # inventário legível
ARQUIVO_PAGINA_AP = PASTA_DADOS / "sonoff_ap_pagina.html"               # diagnóstico
CABECALHOS_NAVEGADOR = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                  "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9",
    "Connection": "close",
}
SENHA_AP = "12345678"             # senha padrão da rede ITEAD-XXXXXXXXXX
# nomes aceitos no .env (sem diferenciar maiúsculas)
CHAVES_SSID = ("rede_wifi2", "wifi_ssid", "sonoff_wifi_ssid", "ssid")
CHAVES_SENHA = ("pwd2_wifi2", "wifi_senha", "wifi_password", "sonoff_wifi_senha", "senha")
CHAVES_ID = ("sonoff_id", "deviceid")

ERROS_DIY = {
    400: "requisição recusada (formato inválido)",
    401: "o aparelho exige criptografia, ou seja, está em modo eWeLink e não em modo DIY",
    404: "ID do dispositivo ausente ou incorreto (o firmware 3.7.6+ exige o ID)",
    422: "parâmetro não suportado por este modelo/firmware",
    500: "erro interno do aparelho",
}
ESTADO = {"on": "LIGADO", "off": "DESLIGADO"}
INICIAL = {"on": "liga", "off": "fica desligado", "stay": "mantém o último estado"}

# --------------------------------------------------------------------------- textos

INSTRUCOES = """
COMO COLOCAR O SONOFF MINI EM PAREAMENTO COMPATÍVEL (MODO AP)

ATENÇÃO: o MINI trabalha em 127/220 V. Se ele estiver na caixa de luz, aperte
o botão sem encostar nos fios; para mexer em fiação ou jumper, desligue o disjuntor.

MINIR2, MINIR3 e MINI com firmware 3.5.0 ou superior
  1. Com o Sonoff energizado, segure o botão ~5 s até o LED piscar
     "duas curtas e uma longa". Solte.
  2. Segure de novo ~5 s até o LED piscar RÁPIDO e sem parar. Solte.
     Agora ele é um ponto de acesso: rede ITEAD-XXXXXXXXXX, senha 12345678.
     (Os X são o ID do aparelho; anote, ele é útil depois.)
  3. Conecte o computador a essa rede e use a opção 1 do menu.
     Se a página não abrir: IP manual 10.10.7.2, máscara 255.0.0.0,
     gateway 10.10.7.1.

LED depois de configurado (modo DIY)
  * piscadas duplas rápidas -> conectado ao Wi-Fi e visível na rede local
  * piscada simples rápida  -> NÃO conectou (rede 5 GHz, senha errada...).
    Depois de ~20 s ele desiste; repita o modo AP e confira os dados.

MINI antigo com firmware 3.3/3.4 (DIY 1.0, jumper "OTA" na placa)
  1. Crie um ponto de acesso 2,4 GHz: nome sonoffDiy, senha 20170618sn.
  2. Com o disjuntor DESLIGADO, coloque o jumper OTA; depois religue.
  3. Na mesma rede, use "Procurar" e depois "Trocar a rede Wi-Fi" para
     levá-lo à sua rede definitiva.

MINIR4 / MINIR4M: não constam na lista oficial do modo DIY; para esses o
caminho é o app eWeLink (pareamento por Bluetooth) ou um firmware alternativo.

Voltar ao eWeLink depois: modo AP (5 s + 5 s) e, no app, "+" > "Pareamento
compatível". Ao trocar de modo, as configurações do aparelho são apagadas.
"""

CAUSAS_COMUNS = """
CAUSAS MAIS COMUNS DE O eWeLink NÃO ENCONTRAR MAIS O SONOFF
  * Roteador trocado ou reconfigurado: o Sonoff só usa 2,4 GHz. Redes
    "mescladas" (2,4 + 5 GHz com o mesmo nome) e WPA3 costumam falhar;
    crie uma rede 2,4 GHz separada com WPA2-PSK (AES).
  * Rede de convidados ou "isolamento de clientes" ativo: bloqueia a
    descoberta na rede local.
  * Celular em 5 GHz ou com dados móveis ligados durante o pareamento;
    permissão de localização (e Bluetooth, no MINIR3) desligada no app.
  * Aparelho adicionado em outra conta eWeLink: remova-o de lá antes de
    parear de novo.
  * Firmware trocado (Tasmota/ESPHome): o eWeLink não o enxerga mais;
    nesse caso ele cria uma rede própria e responde em 192.168.4.1.
  * Sinal fraco: abaixo de -80 dBm a conexão cai com frequência.
"""

DICAS_NAO_ACHOU = """
  Nenhum Sonoff em modo DIY apareceu. Verifique:
  * o LED: piscadas duplas rápidas = conectado em modo DIY;
  * se este computador está na MESMA rede (não na de convidados);
  * no Windows, permita o Python no firewall (redes privadas) para o mDNS;
  * se a sua rede não for /24, informe a faixa: --rede 192.168.0.0/23.
"""

INSTRUCOES_AP_CURTA = """\
  1. Segure o botão do Sonoff ~5 s até o LED piscar "duas curtas e uma longa". Solte.
  2. Segure de novo ~5 s até o LED piscar RÁPIDO sem parar (modo AP). Solte.
  3. Conecte ESTE computador à rede Wi-Fi ITEAD-XXXXXXXXXX (senha 12345678).
     Dica: desative a conexão automática da sua rede para o PC não voltar a ela."""

SUCESSO_AP = """
[OK] O Sonoff saiu do modo AP e está entrando na rede "{ssid}".
  1. Reconecte este computador à sua rede Wi-Fi normal.
  2. Olhe o LED: piscadas DUPLAS rápidas = conectado em modo DIY.
     Piscada SIMPLES rápida = não conectou (2,4 GHz? senha?). Nesse caso,
     repita o modo AP (5 s + 5 s) e confira os dados.
  3. Use "Procurar Sonoff na minha rede"."""


# --------------------------------------------------------------------------- utilidades

def titulo(texto):
    print("\n" + "=" * 66)
    print(" " + texto)
    print("=" * 66)


def ok(texto):
    print(f"  [OK] {texto}")


def aviso(texto):
    print(f"  [!] {texto}")


def perguntar(texto, padrao=""):
    try:
        resposta = input(texto)
    except EOFError:
        raise KeyboardInterrupt from None
    return resposta.strip() or padrao


def sim(texto, padrao=False):
    resposta = perguntar(texto).lower()
    if not resposta:
        return padrao
    return resposta in ("s", "sim", "y", "yes")


def perguntar_senha(texto):
    try:
        return getpass.getpass(texto)
    except EOFError:
        raise KeyboardInterrupt from None


class _SemRedirecionamento(urllib.request.HTTPRedirectHandler):
    """Não segue redirecionamentos: o Sonoff nunca redireciona, e um aparelho falso poderia
    usar isso para mandar o script a outro endereço."""
    def redirect_request(self, *args, **kwargs):
        return None


_SEM_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SemRedirecionamento())
LIMITE_RESPOSTA = 1024 * 1024           # 1 MB: a página do modo AP tem poucos KB; a API DIY, menos de 1 KB
LIMITE_DESCOMPACTADO = 4 * 1024 * 1024  # proteção contra "bomba" de gzip
RE_ID_APARELHO = re.compile(r"^[0-9a-f]{10}$")
_CONTROLE = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def limpo(texto):
    """Texto vindo de um aparelho, sem caracteres de controle (evita códigos de escape no terminal)."""
    return _CONTROLE.sub("", str(texto))


def id_valido(texto):
    return bool(RE_ID_APARELHO.match(str(texto or "")))


def endereco_local(ip):
    """IP de rede local (privado/link-local). Endereços públicos nunca recebem os IDs conhecidos."""
    try:
        end = ipaddress.ip_address(str(ip))
    except ValueError:
        return False
    return end.is_private or end.is_link_local


def gravar_privado(caminho, conteudo):
    """Grava com permissão 600 (só o seu usuário lê) e troca o arquivo de uma vez.
    Se o destino for um link simbólico, ele é substituído por um arquivo comum, sem seguir o link."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    dados = conteudo.encode("utf-8") if isinstance(conteudo, str) else conteudo
    temporario = caminho.with_name(f".{caminho.name}.{os.getpid()}.tmp")
    fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(dados)
        os.chmod(temporario, 0o600)
        os.replace(temporario, caminho)
    except BaseException:
        try:
            os.unlink(temporario)
        except OSError:
            pass
        raise


def _ler_limitado(resp):
    bruto = resp.read(LIMITE_RESPOSTA + 1)
    if len(bruto) > LIMITE_RESPOSTA:
        raise OSError("resposta grande demais para um Sonoff")
    return bruto


def requisicao_http(metodo, url, corpo=None, tipo="application/json", timeout=5.0, navegador=False):
    """Requisição HTTP que ignora proxies do sistema (o Sonoff está na rede local).
    navegador=True usa cabeçalhos de navegador (a página do modo AP é feita para eles)."""
    dados = corpo.encode("utf-8") if isinstance(corpo, str) else corpo
    cabecalhos = dict(CABECALHOS_NAVEGADOR) if navegador else {"User-Agent": f"sonoff-mini-tool/{VERSAO}"}
    if dados is not None:
        cabecalhos["Content-Type"] = tipo
    req = urllib.request.Request(url, data=dados, headers=cabecalhos, method=metodo)
    try:
        with _SEM_PROXY.open(req, timeout=timeout) as resp:
            return resp.status, _descompactar(_ler_limitado(resp))
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read(LIMITE_RESPOSTA) or b""
        except Exception:
            return e.code, b""
    except http.client.HTTPException as e:
        raise OSError(f"resposta HTTP inválida: {e}") from e


def _descompactar(bruto):
    """A página do modo AP vem em gzip (o navegador descompacta sozinho; o urllib não)."""
    if bruto[:2] == b"\x1f\x8b":
        try:
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            saida = d.decompress(bruto, LIMITE_DESCOMPACTADO)
            if d.unconsumed_tail:
                raise OSError("página compactada grande demais")
            return saida
        except zlib.error:
            pass
    return bruto


def url_ap(ip_ap, caminho="/"):
    """URL da página do Sonoff em modo AP."""
    porta = "" if PORTA_AP == 80 else f":{PORTA_AP}"
    return f"http://{ip_ap}{porta}{caminho}"


def motivo(erro):
    razao = getattr(erro, "reason", None)
    return str(razao if razao is not None else erro)


def porta_aberta(ip, porta, timeout=0.6):
    try:
        with socket.create_connection((ip, porta), timeout=timeout):
            return True
    except OSError:
        return False


def ip_local(destino="8.8.8.8"):
    """IP que este computador usaria para chegar ao destino (nada é enviado)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((destino, 80))
        ip = s.getsockname()[0]
        return None if ip.startswith("0.") else ip
    except OSError:
        return None
    finally:
        s.close()


def ssid_atual():
    """Nome da rede Wi-Fi em que o computador está (melhor esforço; None se não souber)."""
    sistema = platform.system()
    if sistema == "Windows":
        comandos = [["netsh", "wlan", "show", "interfaces"]]
    elif sistema == "Darwin":
        comandos = [["networksetup", "-getairportnetwork", "en0"],
                    ["networksetup", "-getairportnetwork", "en1"]]
    else:
        comandos = [["iwgetid", "-r"], ["nmcli", "-t", "-f", "active,ssid", "dev", "wifi"]]
    for cmd in comandos:
        try:
            saida = subprocess.run(cmd, capture_output=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        texto = saida.decode("utf-8", "replace")
        if sistema == "Windows":
            achado = re.search(r"^\s*SSID\s*:\s*(.+?)\s*$", texto, re.M)
        elif sistema == "Darwin":
            achado = re.search(r"Network:\s*(.+?)\s*$", texto, re.M)
        elif cmd[0] == "nmcli":
            achado = re.search(r"^(?:yes|sim):(.+)$", texto, re.M)
        else:
            achado = re.search(r"^(.+?)\s*$", texto)
        if achado and achado.group(1).strip():
            return achado.group(1).strip()
    return None


def qualidade_sinal(dbm):
    if not isinstance(dbm, (int, float)):
        return "desconhecido"
    if dbm >= -60:
        nota = "ótimo"
    elif dbm >= -70:
        nota = "bom"
    elif dbm >= -80:
        nota = "fraco"
    else:
        nota = "muito fraco: aproxime o roteador ou um repetidor"
    return f"{dbm} dBm ({nota})"


def validar_wifi(ssid, senha):
    """Retorna (avisos, valido)."""
    if not ssid:
        return ["o nome da rede não pode ficar vazio"], False
    if len(ssid.encode("utf-8")) > 32:
        return ["o nome da rede passa de 32 bytes"], False
    avisos = []
    if senha and not 8 <= len(senha) <= 64:
        avisos.append("senhas WPA2 têm de 8 a 63 caracteres; confira se digitou certo")
    if RE_5GHZ.search(ssid):
        avisos.append("o nome sugere uma rede 5 GHz; o Sonoff só funciona em 2,4 GHz")
    if any(ord(c) > 126 or ord(c) < 32 for c in ssid + senha):
        avisos.append("acentos e caracteres especiais podem não ser aceitos pelo Sonoff")
    return avisos, True


def pedir_wifi():
    print("\n  Rede em que o Sonoff deve entrar (precisa ser 2,4 GHz):")
    ssid = perguntar("  Nome da rede (SSID): ")
    for _ in range(3):
        senha = perguntar_senha("  Senha do Wi-Fi (não aparece ao digitar): ")
        if senha == perguntar_senha("  Repita a senha: "):
            break
        aviso("as senhas não conferem; digite de novo.")
    else:
        return None, None
    avisos, valido = validar_wifi(ssid, senha)
    for texto in avisos:
        aviso(texto)
    if not valido or (avisos and not sim("  Continuar mesmo assim? [s/N] ")):
        return None, None
    return ssid, senha


# --------------------------------------------------------------------------- dados locais

def carregar_dados():
    try:
        with open(ARQUIVO_DADOS, encoding="utf-8") as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def salvar_dispositivo(deviceid, **campos):
    """Guarda ID/IP/rede do aparelho (nunca a senha)."""
    if not deviceid:
        return
    dados = carregar_dados()
    lista = dados.setdefault("dispositivos", {})
    registro = lista.setdefault(deviceid.lower(), {})
    registro.update({k: v for k, v in campos.items() if v not in (None, "")})
    registro["visto_em"] = time.strftime("%d/%m/%Y %H:%M")
    try:
        gravar_privado(ARQUIVO_DADOS, json.dumps(dados, ensure_ascii=False, indent=2))
    except OSError:
        pass


def ids_conhecidos(ip=None):
    """IDs salvos: (os vistos neste IP, os demais)."""
    lista = carregar_dados().get("dispositivos", {})
    do_ip = [i for i, d in lista.items() if ip and isinstance(d, dict) and d.get("ip") == ip]
    return do_ip, [i for i in lista if i not in do_ip]


# ---- inventário mysonoff.md (bloco ```json com a lista "dispositivos")

RE_BLOCO_JSON = re.compile(r"(```json[ \t]*\n)(.*?)(\n```[ \t]*$)", re.S | re.M)
CAMPOS_DO_USUARIO = "apelido, local, observacoes, mac, ip_reservado_no_roteador, home_assistant.adicionado"

MODELO_MYSONOFF = """# Meus Sonoff

- **Data-base dos dados:** {data}
- **Fonte:** leitura direta dos aparelhos (`sonoff.py info <IP>`, endpoint `/zeroconf/info` da API DIY) e registros da configuração feita com `sonoff.py auto`
- **Senhas:** este arquivo **não** guarda senhas. A senha do Wi-Fi fica só no `.env`.

## Atualização automática

O `sonoff.py` atualiza este arquivo sempre que encontra ou configura um Sonoff
(`auto`, `configurar`, `procurar`, `info`, `ligar`...). Ele renova os dados técnicos
e **nunca** sobrescreve: {campos}.

## Dados

```json
{{}}
```
"""


def _no_inventario(sonoff):
    """Dados técnicos de um aparelho, no formato do mysonoff.md."""
    info, devid = sonoff.info, sonoff.deviceid
    registro = carregar_dados().get("dispositivos", {}).get(devid, {})
    dados = {
        "fabricante": "SONOFF",
        "modelo": sonoff.modelo(),
        "firmware": info.get("fwVersion"),
        "modo": "DIY",
        "rede_ap_pareamento": f"ITEAD-{devid}",
        "rede": {
            "ssid": info.get("ssid"),
            "ip": sonoff.ip,
            "porta_api": sonoff.porta,
            "bssid_ponto_de_acesso": info.get("bssid"),
            "sinal_dbm": next((info[c] for c in ("signalStrength", "rssi")
                               if isinstance(info.get(c), (int, float))), None),
            "mdns": f"eWeLink_{devid}._ewelink._tcp.local.",
        },
        "rele": {
            "estado_na_leitura": sonoff.estado(),
            "ao_voltar_energia": sonoff.estado_inicial(),
            "pulso": info.get("pulse"),
            "pulso_duracao_ms": info.get("pulseWidth"),
        },
        "ota_desbloqueado": info.get("otaUnlock"),
        "home_assistant": {"integracao": "sonoff_diy", "entidade_rele": f"switch.sonoff_{devid}"},
        "api_local": {
            "info": f'POST http://{sonoff.ip}:{sonoff.porta}/zeroconf/info  '
                    f'{{"deviceid":"{devid}","data":{{}}}}',
            "ligar": f'POST http://{sonoff.ip}:{sonoff.porta}/zeroconf/switch  '
                     f'{{"deviceid":"{devid}","data":{{"switch":"on"}}}}',
            "desligar": f'POST http://{sonoff.ip}:{sonoff.porta}/zeroconf/switch  '
                        f'{{"deviceid":"{devid}","data":{{"switch":"off"}}}}',
        },
        "ultima_leitura": time.strftime("%d/%m/%Y %H:%M"),
    }
    if registro.get("configurado_em"):
        dados["configuracao"] = {"data": registro["configurado_em"],
                                 "metodo": registro.get("metodo_configuracao")}
    return dados


def _mesclar(atual, novo):
    """Atualiza 'atual' com 'novo' sem apagar campos que só existem em 'atual'."""
    for chave, valor in novo.items():
        if isinstance(valor, dict) and isinstance(atual.get(chave), dict):
            _mesclar(atual[chave], valor)
        else:
            atual[chave] = valor
    return atual


def atualizar_mysonoff(sonoff, arquivo=None):
    """Grava/atualiza o aparelho no mysonoff.md. Preserva o texto e os campos do usuário.
    Retorna True se gravou. Nunca grava se o JSON do arquivo estiver inválido."""
    if not sonoff.deviceid:
        return False
    arquivo = Path(arquivo or ARQUIVO_MYSONOFF)
    agora = time.strftime("%d/%m/%Y %H:%M")
    try:
        texto = arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""
    except OSError:
        return False
    if not texto.strip():
        texto = MODELO_MYSONOFF.format(data=agora, campos=CAMPOS_DO_USUARIO)
    bloco = RE_BLOCO_JSON.search(texto)
    if not bloco:
        texto = texto.rstrip() + "\n\n## Dados\n\n```json\n{}\n```\n"
        bloco = RE_BLOCO_JSON.search(texto)
    try:
        dados = json.loads(bloco.group(2) or "{}")
        if not isinstance(dados, dict) or not isinstance(dados.setdefault("dispositivos", []), list):
            raise ValueError("estrutura inesperada")
    except ValueError as e:
        aviso(f"{arquivo.name} tem um erro no bloco JSON ({e}); não atualizei o arquivo.")
        return False

    lista = dados["dispositivos"]
    item = next((d for d in lista if isinstance(d, dict) and str(d.get("id", "")).lower() == sonoff.deviceid), None)
    if item is None:
        item = {"id": sonoff.deviceid, "apelido": None, "local": None}
        lista.append(item)
    _mesclar(item, _no_inventario(sonoff))
    for chave, padrao in (("observacoes", None),):
        item.setdefault(chave, padrao)
    item["rede"].setdefault("mac", None)
    item["rede"].setdefault("ip_reservado_no_roteador", False)
    item["home_assistant"].setdefault("adicionado", False)

    dados["atualizado_em"] = agora
    if item["rede"].get("ssid"):
        dados.setdefault("rede_padrao", item["rede"]["ssid"])
    ordem = ["atualizado_em", "rede_padrao", "dispositivos"]
    dados = {**{k: dados[k] for k in ordem if k in dados}, **{k: v for k, v in dados.items() if k not in ordem}}

    # crase escapada (\u0060): um valor vindo do aparelho nunca fecha o bloco ```json
    novo_json = json.dumps(dados, ensure_ascii=False, indent=2).replace("`", "\\u0060")
    texto = texto[:bloco.start(2)] + novo_json + texto[bloco.end(2):]
    texto = re.sub(r"(\*\*Data-base dos dados:\*\*\s*).*", lambda m: m.group(1) + agora, texto, count=1)
    try:
        gravar_privado(arquivo, texto)
        return True
    except OSError:
        return False


def carregar_env(caminho):
    """Lê um arquivo .env simples (CHAVE=valor). Chaves em minúsculas; nada é impresso."""
    valores = {}
    try:
        with open(caminho, encoding="utf-8") as f:
            linhas = f.read().splitlines()
    except OSError:
        return None
    for linha in linhas:
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        chave = chave.strip().lower()
        if chave.startswith("export "):
            chave = chave[7:].strip()
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        valores[chave] = valor
    return valores


def wifi_do_env(valores):
    """(ssid, senha, id_sonoff) a partir do .env, aceitando alguns nomes de chave comuns."""
    def primeiro(*chaves):
        return next((valores[c] for c in chaves if valores.get(c)), "")
    return (primeiro(*CHAVES_SSID), primeiro(*CHAVES_SENHA), primeiro(*CHAVES_ID).lower())


# --------------------------------------------------------------------------- API DIY

class ErroSonoff(Exception):
    def __init__(self, mensagem, codigo=None, parece_sonoff=True, sem_resposta=False):
        super().__init__(mensagem)
        self.codigo = codigo
        self.parece_sonoff = parece_sonoff
        self.sem_resposta = sem_resposta


class SonoffDIY:
    """Cliente da API REST do modo DIY: POST JSON em http://IP:8081/zeroconf/<comando>."""

    def __init__(self, ip, porta=PORTA_DIY, deviceid=""):
        self.ip, self.porta = ip, int(porta)
        self.deviceid = (deviceid or "").lower()
        self.info = {}
        self._ultima = 0.0

    def chamar(self, comando, dados=None, timeout=5.0):
        espera = 0.25 - (time.monotonic() - self._ultima)   # o aparelho pede >= 200 ms entre chamadas
        if espera > 0:
            time.sleep(espera)
        url = f"http://{self.ip}:{self.porta}/zeroconf/{comando}"
        corpo = json.dumps({"deviceid": self.deviceid, "data": dados or {}})
        try:
            status, bruto = requisicao_http("POST", url, corpo, timeout=timeout)
        except OSError as e:
            raise ErroSonoff(f"sem resposta de {self.ip}:{self.porta} ({motivo(e)})",
                             parece_sonoff=False, sem_resposta=True) from None
        finally:
            self._ultima = time.monotonic()
        try:
            resposta = json.loads(bruto.decode("utf-8", "replace"))
        except (ValueError, RecursionError):
            resposta = None
        if not isinstance(resposta, dict) or not ("error" in resposta or "seq" in resposta):
            raise ErroSonoff(f"{self.ip}:{self.porta} respondeu, mas não como um Sonoff (HTTP {status})",
                             parece_sonoff=False)
        try:
            codigo = int(resposta.get("error", 0))
        except (TypeError, ValueError):
            codigo = -1
        if codigo != 0:
            raise ErroSonoff(f"o Sonoff recusou /{comando}: erro {codigo} "
                             f"({ERROS_DIY.get(codigo, 'erro desconhecido')})", codigo=codigo)
        dados_resp = resposta.get("data", {})
        if isinstance(dados_resp, str):        # o firmware 3.3.0 devolve "data" como texto JSON
            try:
                dados_resp = json.loads(dados_resp)
            except (ValueError, RecursionError):
                dados_resp = {}
        return dados_resp if isinstance(dados_resp, dict) else {}

    # ---- leitura
    def obter_info(self, timeout=5.0):
        self.info = self.chamar("info", timeout=timeout)
        if self.info.get("deviceid"):
            informado = str(self.info["deviceid"]).lower()
            if not id_valido(informado):       # o ID vai para comandos, URLs e arquivos: só o formato oficial
                raise ErroSonoff(f"{self.ip}:{self.porta} informou um ID fora do formato do Sonoff",
                                 parece_sonoff=False)
            self.deviceid = informado
        return self.info

    @property
    def multicanal(self):            # o MINIR3 usa o protocolo de 4 canais (o relé é o canal 0)
        return isinstance(self.info.get("switches"), list)

    def _canal0(self, chave_lista, chave):
        for item in self.info.get(chave_lista) or []:
            if isinstance(item, dict) and item.get("outlet") == 0:
                return item.get(chave)
        return None

    def estado(self):
        return self._canal0("switches", "switch") if self.multicanal else self.info.get("switch")

    def estado_inicial(self):
        return self._canal0("configure", "startup") if self.multicanal else self.info.get("startup")

    def modelo(self):
        return "MINIR3 (protocolo multicanal)" if self.multicanal else "MINI / MINIR2 (diy_plug)"

    def sinal(self):
        for chave in ("signalStrength", "rssi"):
            if isinstance(self.info.get(chave), (int, float)):
                return self.info[chave]
        try:
            return self.chamar("signal_strength").get("signalStrength")
        except ErroSonoff:
            return None

    # ---- comandos
    def definir(self, ligar):
        valor = "on" if ligar else "off"
        if self.multicanal:
            self.chamar("switches", {"switches": [{"switch": valor, "outlet": 0}]})
        else:
            self.chamar("switch", {"switch": valor})

    def alternar(self):
        self.obter_info()
        self.definir(self.estado() != "on")

    def definir_estado_inicial(self, valor):
        if valor not in INICIAL:
            raise ValueError("use on, off ou stay")
        if self.multicanal:          # a API exige os 4 canais; mantém os outros como estão
            atual = {c.get("outlet"): c.get("startup", "off")
                     for c in self.info.get("configure") or [] if isinstance(c, dict)}
            config = [{"startup": valor if canal == 0 else atual.get(canal, "off"), "outlet": canal}
                      for canal in range(4)]
            self.chamar("startups", {"configure": config})
        else:
            self.chamar("startup", {"startup": valor})

    def trocar_wifi(self, ssid, senha):
        """True = confirmado; False = sem confirmação (o aparelho pode reiniciar antes de responder)."""
        try:
            self.chamar("wifi", {"ssid": ssid, "password": senha}, timeout=8)
            return True
        except ErroSonoff as e:
            if e.sem_resposta:
                return False
            raise


def conectar(ip, porta=PORTA_DIY, deviceid=None, timeout=5.0):
    """Abre a conversa com o Sonoff, testando IDs conhecidos quando o firmware exige (3.7.6+)."""
    do_ip, outros = ids_conhecidos(ip)
    if not endereco_local(ip):     # IDs funcionam como senha no firmware 3.7.6+: nunca para fora da rede local
        outros = []
    candidatos = []
    for cand in [deviceid, *do_ip, "", *outros]:
        if cand is None:
            continue
        cand = cand.strip().lower()
        if cand not in candidatos:
            candidatos.append(cand)
    ultimo = None
    for cand in candidatos:
        sonoff = SonoffDIY(ip, porta, cand)
        try:
            sonoff.obter_info(timeout=timeout)
        except ErroSonoff as e:
            if e.sem_resposta or not e.parece_sonoff or e.codigo == 401:
                raise
            ultimo = e
            continue
        if sonoff.deviceid:
            salvar_dispositivo(sonoff.deviceid, ip=ip, porta=porta,
                               firmware=sonoff.info.get("fwVersion"), rede=sonoff.info.get("ssid"))
            atualizar_mysonoff(sonoff)
        return sonoff
    raise ErroSonoff("o Sonoff respondeu, mas recusou os IDs testados. Informe o ID com --id "
                     "(10 caracteres: aparece no nome da rede ITEAD-XXXXXXXXXX e no app eWeLink).",
                     codigo=getattr(ultimo, "codigo", None))


# --------------------------------------------------------------------------- descoberta mDNS

def _nome_dns(nome):
    saida = b""
    for parte in nome.strip(".").split("."):
        bruto = parte.encode("utf-8")
        saida += bytes([len(bruto)]) + bruto
    return saida + b"\x00"


def _consulta_mdns(servico=SERVICO_MDNS):
    # cabeçalho (id 0, 1 pergunta) + pergunta PTR (tipo 12), classe IN (1)
    return struct.pack("!6H", 0, 0, 1, 0, 0, 0) + _nome_dns(servico) + struct.pack("!2H", 12, 1)


def _ler_nome(pac, pos):
    rotulos, fim, saltos = [], None, 0
    while True:
        if pos >= len(pac):
            raise ValueError("nome truncado")
        tam = pac[pos]
        if tam & 0xC0 == 0xC0:                    # ponteiro de compressão
            if pos + 1 >= len(pac):
                raise ValueError("ponteiro truncado")
            if fim is None:
                fim = pos + 2
            pos = ((tam & 0x3F) << 8) | pac[pos + 1]
            saltos += 1
            if saltos > 32:
                raise ValueError("ponteiros em laço")
            continue
        if tam == 0:
            return ".".join(rotulos).lower() + ".", (fim if fim is not None else pos + 1)
        rotulos.append(pac[pos + 1:pos + 1 + tam].decode("utf-8", "replace"))
        pos += 1 + tam


def _registros_mdns(pac):
    """Extrai registros PTR/SRV/TXT/A de uma resposta mDNS."""
    if len(pac) < 12:
        return []
    _, flags, qd, an, ns, ar = struct.unpack("!6H", pac[:12])
    if not flags & 0x8000:                        # é pergunta, não resposta
        return []
    pos = 12
    for _ in range(qd):
        _, pos = _ler_nome(pac, pos)
        pos += 4
    registros = []
    for _ in range(an + ns + ar):
        nome, pos = _ler_nome(pac, pos)
        if pos + 10 > len(pac):
            break
        tipo, _classe, _ttl, tam = struct.unpack("!HHIH", pac[pos:pos + 10])
        ini, fim = pos + 10, pos + 10 + tam
        pos = fim
        if fim > len(pac):
            break
        if tipo == 12:
            registros.append(("PTR", nome, _ler_nome(pac, ini)[0]))
        elif tipo == 33 and tam >= 6:
            porta = struct.unpack("!H", pac[ini + 4:ini + 6])[0]
            registros.append(("SRV", nome, (_ler_nome(pac, ini + 6)[0], porta)))
        elif tipo == 16:
            txt, i = {}, ini
            while i < fim:
                n = pac[i]
                item = pac[i + 1:i + 1 + n]
                i += 1 + n
                if b"=" in item:
                    chave, valor = item.split(b"=", 1)
                    txt[chave.decode("utf-8", "replace").lower()] = valor.decode("utf-8", "replace")
            registros.append(("TXT", nome, txt))
        elif tipo == 1 and tam == 4:
            registros.append(("A", nome, socket.inet_ntoa(pac[ini:fim])))
    return registros


def _interpretar_mdns(pacotes):
    """Junta os pacotes recebidos [(bytes, ip_origem)] numa lista de aparelhos."""
    ptr, srv, txt, enderecos, origem = set(), {}, {}, {}, {}
    for pac, ip_origem in pacotes:
        try:
            registros = _registros_mdns(pac)
        except (ValueError, IndexError, struct.error):
            continue
        for tipo, nome, valor in registros:
            if tipo == "PTR" and nome == SERVICO_MDNS:
                ptr.add(valor)
                origem.setdefault(valor, ip_origem)
            elif tipo in ("SRV", "TXT"):
                (srv if tipo == "SRV" else txt)[nome] = valor
                origem.setdefault(nome, ip_origem)
            elif tipo == "A":
                enderecos[nome] = valor
    aparelhos = []
    instancias = ptr | {n for n in list(srv) + list(txt) if n.endswith("." + SERVICO_MDNS)}
    for inst in sorted(instancias):
        t = txt.get(inst, {})
        host, porta = srv.get(inst, (None, PORTA_DIY))
        ip = enderecos.get(host) or origem.get(inst)
        if not ip or not endereco_local(ip):
            continue
        bruto = "".join(t.get(f"data{i}", "") for i in range(1, 5))
        try:
            dados = json.loads(bruto) if bruto else {}
        except (ValueError, RecursionError):
            dados = {}
        achado = re.search(r"ewelink_([0-9a-f]{10})", inst)
        aparelhos.append({
            "ip": ip,
            "porta": porta or PORTA_DIY,
            "deviceid": (lambda i: i if id_valido(i) else "")(
                str(t.get("id") or (achado.group(1) if achado else "")).lower()),
            "tipo": t.get("type", ""),
            "criptografado": t.get("encrypt", "").lower() == "true",
            "dados_txt": dados if isinstance(dados, dict) else {},
            "origem": "mDNS",
        })
    return aparelhos


def descobrir_mdns(meu_ip=None, tempo=4.0):
    """Pergunta na rede quem anuncia _ewelink._tcp (Sonoff em modo DIY ou eWeLink local)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    pacotes = []
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        try:
            sock.bind(("", MDNS_PORTA))          # recebe as respostas enviadas ao grupo
        except OSError:
            sock.bind(("", 0))                   # porta própria: só respostas diretas
        try:
            mreq = socket.inet_aton(MDNS_GRUPO) + socket.inet_aton(meu_ip or "0.0.0.0")
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        except OSError:
            pass
        if meu_ip:
            try:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(meu_ip))
            except OSError:
                pass
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        consulta = _consulta_mdns()
        limite = time.monotonic() + tempo
        proximo, enviados = 0.0, 0
        while True:
            agora = time.monotonic()
            if agora >= limite:
                break
            if enviados < 3 and agora >= proximo:
                try:
                    sock.sendto(consulta, (MDNS_GRUPO, MDNS_PORTA))
                except OSError:
                    pass
                enviados, proximo = enviados + 1, agora + 1.0
            sock.settimeout(max(0.05, min(0.5, limite - agora)))
            try:
                pac, remetente = sock.recvfrom(9000)
            except socket.timeout:
                continue
            except OSError:
                time.sleep(0.05)
                continue
            pacotes.append((pac, remetente[0]))
    finally:
        sock.close()
    return _interpretar_mdns(pacotes)


def varrer_porta(rede, porta=PORTA_DIY, timeout=0.6, limite=1024):
    """Lista os IPs da faixa com a porta aberta (plano B quando o mDNS é bloqueado)."""
    hosts = [str(h) for h in rede.hosts()] or [str(rede.network_address)]
    if len(hosts) > limite:
        raise ValueError(f"a faixa {rede} tem {len(hosts)} endereços; use uma menor (ex.: /24)")
    with ThreadPoolExecutor(max_workers=min(128, len(hosts))) as executor:
        abertos = list(executor.map(lambda h: porta_aberta(h, porta, timeout), hosts))
    return [h for h, aberto in zip(hosts, abertos) if aberto]


def procurar(rede=None, porta=PORTA_DIY, usar_mdns=True, usar_varredura=True):
    """mDNS + varredura da porta 8081; depois consulta cada candidato."""
    meu_ip = ip_local()
    achados = {}
    if usar_mdns:
        try:
            lista = descobrir_mdns(meu_ip)
        except OSError as e:
            lista = []
            aviso(f"mDNS indisponível neste computador ({e}); sigo com a varredura.")
        for registro in lista:
            achados[registro["ip"]] = registro
        print(f"  mDNS (_ewelink._tcp): {len(lista)} anúncio(s)")
    if usar_varredura:
        alvo = rede or (f"{meu_ip}/24" if meu_ip else None)
        if not alvo:
            aviso("não identifiquei a rede deste computador; informe com --rede 192.168.0.0/24")
        else:
            try:
                faixa = ipaddress.ip_network(alvo, strict=False)
                abertos = varrer_porta(faixa, porta)
                print(f"  Varredura da porta {porta} em {faixa}: {len(abertos)} IP(s) com a porta aberta")
            except ValueError as e:
                aviso(f"faixa de rede inválida: {e}")
                abertos = []
            for ip in abertos:
                achados.setdefault(ip, {"ip": ip, "porta": porta, "deviceid": "", "origem": "varredura"})
    resultados = []
    for registro in sorted(achados.values(), key=lambda r: ipaddress.ip_address(r["ip"])):
        if registro.get("criptografado"):
            registro.update(situacao="ewelink", cliente=None)
        else:
            try:
                sonoff = conectar(registro["ip"], registro.get("porta", porta),
                                  registro.get("deviceid") or None, timeout=3.0)
                registro.update(situacao="diy", cliente=sonoff,
                                deviceid=sonoff.deviceid or registro.get("deviceid", ""))
            except ErroSonoff as e:
                if e.codigo == 401:
                    situacao = "ewelink"
                elif e.sem_resposta:
                    situacao = "sem_resposta"
                elif not e.parece_sonoff:
                    situacao = "nao_sonoff"
                else:
                    situacao = "precisa_id"
                registro.update(situacao=situacao, cliente=None, detalhe=str(e))
        resultados.append(registro)
    return resultados


def imprimir_resultados(resultados):
    diy = [r for r in resultados if r["situacao"] == "diy"]
    for n, r in enumerate(diy, 1):
        s = r["cliente"]
        estado = ESTADO.get(s.estado(), s.estado() or "?")
        sinal = s.info.get("signalStrength", s.info.get("rssi"))
        print(f"\n  [{n}] Sonoff {s.deviceid or '(ID não informado)'} em {s.ip}:{s.porta}"
              f"  - modo DIY, achado por {r['origem']}")
        print(f"      Estado: {limpo(estado)} | Firmware {limpo(s.info.get('fwVersion', '?'))} | "
              f"Wi-Fi: {limpo(s.info.get('ssid', '?'))} | Sinal: {limpo(qualidade_sinal(sinal))}")
    for r in resultados:
        local = f"{r['ip']}:{r.get('porta', PORTA_DIY)}"
        if r["situacao"] == "ewelink":
            print(f"\n  [-] {local}: Sonoff em modo eWeLink (comunicação local criptografada).\n"
                  "      Ele está na rede, mas preso a uma conta eWeLink; para controlá-lo aqui,\n"
                  "      coloque-o em modo DIY (opção 1 do menu).")
        elif r["situacao"] == "precisa_id":
            print(f"\n  [-] {local}: Sonoff em modo DIY que exige o ID (firmware 3.7.6+).\n"
                  "      Use a opção 3 do menu ou --id 1000xxxxxx.")
        elif r["situacao"] == "sem_resposta":
            print(f"\n  [-] {local}: anunciou-se como Sonoff, mas não respondeu ({r.get('detalhe', '')}).")
    estranhos = [r["ip"] for r in resultados if r["situacao"] == "nao_sonoff"]
    if estranhos:
        print(f"\n  Com a porta 8081 aberta, mas sem resposta de Sonoff: {', '.join(estranhos)}")
    if not any(r["situacao"] in ("diy", "ewelink", "precisa_id", "sem_resposta") for r in resultados):
        aviso("nenhum Sonoff encontrado.")
    return diy


# --------------------------------------------------------------------------- modo AP (ITEAD-xxxx)

class _LeitorFormulario(HTMLParser):
    """Lê os <form> e campos da página de configuração do Sonoff em 10.10.7.1."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.formularios = []
        self._atual = None

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if tag == "form":
            self._atual = {"action": a.get("action", ""),
                           "method": (a.get("method") or "get").lower(), "campos": []}
            self.formularios.append(self._atual)
        elif tag in ("input", "select", "textarea") and self._atual is not None:
            self._atual["campos"].append({
                "nome": a.get("name", ""),
                "tipo": (a.get("type") or ("text" if tag == "input" else tag)).lower(),
                "valor": a.get("value", ""),
                "marcado": "checked" in a,
            })

    def handle_endtag(self, tag):
        if tag == "form":
            self._atual = None


def enviar_ap_diy(ip_ap, ssid, senha):
    """Envia a rede como a página do modo DIY faz (firmware 3.5+): POST JSON em /ap_diy.
    Retorna (descricao, deviceid) em caso de sucesso, ou (None, motivo)."""
    corpo = json.dumps({"ssid": ssid, "password": senha})
    try:
        status, bruto = requisicao_http("POST", url_ap(ip_ap, "/ap_diy"), corpo, timeout=10, navegador=True)
    except OSError as e:
        return None, f"sem resposta ({motivo(e)})"
    if status == 404:
        return None, "este firmware não tem /ap_diy"
    try:
        resposta = json.loads(bruto.decode("utf-8", "replace"))
    except ValueError:
        resposta = None
    if status != 200 or not isinstance(resposta, dict):
        return None, f"resposta inesperada (HTTP {status})"
    if resposta.get("error"):
        return None, f"o Sonoff recusou os dados (erro {resposta.get('error')})"
    return "API da página DIY (/ap_diy)", str(resposta.get("deviceid") or "").lower()


def enviar_formulario(ip_ap, ssid, senha, html=None):
    """Preenche e envia o formulário da página do Sonoff. Retorna uma descrição ou None.
    Recebe o HTML já lido para não pedir a página de novo (o servidor do modo AP é frágil)."""
    base = url_ap(ip_ap)
    if html is None:
        try:
            _, html = requisicao_http("GET", base, timeout=6, navegador=True)
        except OSError:
            return None
    leitor = _LeitorFormulario()
    try:
        leitor.feed(html.decode("utf-8", "replace"))
    except Exception:
        return None
    for form in leitor.formularios:
        campos, nome_ssid, nome_senha = [], None, None
        for c in form["campos"]:
            nome, tipo, minusculo = c["nome"], c["tipo"], c["nome"].lower()
            if not nome or tipo in ("button", "reset", "image", "file"):
                continue
            if tipo == "submit":
                campos.append((nome, c["valor"]))
            elif nome_senha is None and (tipo == "password" or re.search(r"pass|pwd|psw|senha", minusculo)):
                nome_senha = nome
                campos.append((nome, senha))
            elif nome_ssid is None and ("ssid" in minusculo or (
                    tipo in ("text", "select") and not re.search(r"ip|mask|gate|dns|host|server|port", minusculo))):
                nome_ssid = nome
                campos.append((nome, ssid))
            elif tipo in ("checkbox", "radio"):
                if c["marcado"]:
                    campos.append((nome, c["valor"] or "on"))
            else:
                campos.append((nome, c["valor"]))
        if not (nome_ssid and nome_senha):
            continue
        destino = urllib.parse.urljoin(base, form["action"] or base)
        alvo, origem = urllib.parse.urlsplit(destino), urllib.parse.urlsplit(base)
        if alvo.scheme != "http" or alvo.netloc.lower() != origem.netloc.lower():
            # a senha do Wi-Fi só vai para o próprio aparelho, nunca para outro endereço indicado pela página
            aviso(f"a página pediu para enviar a senha a outro endereço ({limpo(alvo.netloc) or '?'}); recusei.")
            return None
        corpo = urllib.parse.urlencode(campos)
        try:
            if form["method"] == "post":
                requisicao_http("POST", destino, corpo, tipo="application/x-www-form-urlencoded",
                                timeout=8, navegador=True)
            else:
                requisicao_http("GET", destino + ("&" if "?" in destino else "?") + corpo,
                                timeout=8, navegador=True)
        except OSError:
            pass                                  # normal: o Sonoff pode reiniciar antes de responder
        return f"formulário da página, campos '{nome_ssid}' e '{nome_senha}'"
    return None


def sonda_ap(ip_ap):
    """Confere se quem responde em ip_ap é mesmo o Sonoff em modo AP (e não um proxy ou
    portal da rede), com UM único pedido: a página inicial, como faz um navegador.
    Retorna (situacao, html), com situacao "sonoff", "outro" ou "sem_resposta".

    Não consulta /device: esse endereço é do pareamento do app eWeLink e, depois dele,
    o firmware passou a derrubar todas as conexões à página de configuração."""
    if not porta_aberta(ip_ap, PORTA_AP, timeout=3):
        return "sem_resposta", b""
    try:
        _, bruto = requisicao_http("GET", url_ap(ip_ap), timeout=8, navegador=True)
    except OSError:
        return "outro", b""
    pagina = bruto.decode("utf-8", "replace").lower()
    if any(chave in pagina for chave in ("ssid", "password", "itead", "sonoff", "ewelink", "wifi", "wi-fi")):
        return "sonoff", bruto
    return "outro", bruto


def guardar_pagina_ap(html):
    """Guarda a página do modo AP para análise (ela não contém a senha)."""
    try:
        gravar_privado(ARQUIVO_PAGINA_AP, html or b"")
        return ARQUIVO_PAGINA_AP
    except OSError:
        return None


def aguardar_saida_ap(ip_ap, limite=45):
    """True quando a rede do Sonoff some (ele aceitou os dados e reiniciou)."""
    inicio, falhas = time.monotonic(), 0
    while time.monotonic() - inicio < limite:
        if porta_aberta(ip_ap, PORTA_AP, timeout=1.5):
            falhas = 0
        else:
            falhas += 1
            if falhas >= 3:
                print()
                return True
        print(".", end="", flush=True)
        time.sleep(1.5)
    print()
    return False


def abrir_pagina(url, texto):
    print(texto)
    try:
        if not webbrowser.open(url):
            print(f"  (Não consegui abrir o navegador; acesse {url} manualmente.)")
    except Exception:
        print(f"  (Não consegui abrir o navegador; acesse {url} manualmente.)")


def verificar_firmware_alternativo(interativo=True):
    """Detecta Tasmota/ESPHome/ESPurna em modo AP (192.168.4.1)."""
    if not porta_aberta(IP_ALTERNATIVO, 80, 2):
        return None
    try:
        _, bruto = requisicao_http("GET", f"http://{IP_ALTERNATIVO}/", timeout=4)
    except OSError:
        return None
    pagina = bruto.decode("utf-8", "replace").lower()
    nome = next((rotulo for chave, rotulo in (("tasmota", "Tasmota"), ("esphome", "ESPHome"),
                                              ("espurna", "ESPurna")) if chave in pagina), None)
    if not nome:
        return None
    aviso(f"há um aparelho com firmware {nome} em {IP_ALTERNATIVO}.")
    print("      Se for o seu Sonoff, ele não roda mais o firmware original; por isso o eWeLink\n"
          "      não o reconhece. Configure o Wi-Fi pela página dele.")
    if interativo and sim(f"      Abrir http://{IP_ALTERNATIVO}/ no navegador? [S/n] ", padrao=True):
        abrir_pagina(f"http://{IP_ALTERNATIVO}/", "")
    return nome


def configurar_ap(opc, interativo=True, ssid=None, senha=None):
    """Leva o Sonoff do modo AP (rede ITEAD-...) para a sua rede, em modo DIY.
    Com ssid/senha informados (modo automático), não faz perguntas.
    Retorna "ok", "navegador" ou "falhou"."""
    if interativo:
        titulo("Colocar o Sonoff na sua rede (modo AP -> modo DIY)")
        print(INSTRUCOES_AP_CURTA)
        perguntar("\n  Quando o computador estiver na rede ITEAD-..., tecle Enter. ")
    ip_ap, deviceid = opc.ip_ap, opc.deviceid or ""

    rede = ssid_atual()
    if rede:
        print(f"\n  Rede Wi-Fi atual deste computador: {rede}")
        achado = RE_ITEAD.match(rede)
        if achado:
            deviceid = deviceid or achado.group(1).lower()
            ok(f"rede do Sonoff detectada; ID do aparelho: {achado.group(1).lower()}")
        elif re.match(r"(tasmota|esphome)", rede, re.I) or "fallback" in rede.lower():
            aviso("essa rede é de um firmware alternativo (Tasmota/ESPHome), não do original.")
        else:
            aviso("o nome da rede não começa com ITEAD-; confira se o computador está na rede do Sonoff.")

    print(f"\n  Testando {ip_ap} ...")
    situacao, html = sonda_ap(ip_ap)
    if situacao != "sonoff":
        if situacao == "outro":
            aviso(f"algo respondeu em {ip_ap}, mas não é a página do Sonoff (proxy ou portal da rede?).")
        else:
            aviso(f"não consegui falar com o Sonoff em {ip_ap}.")
        meu_ip = ip_local(ip_ap)
        if not (meu_ip or "").startswith("10.10.7."):
            print(f"      Este computador não recebeu IP da rede do Sonoff (IP atual: {meu_ip or 'nenhum'}).\n"
                  "      Se já está na rede ITEAD-..., configure IP manual 10.10.7.2, máscara\n"
                  "      255.0.0.0, gateway 10.10.7.1, e tente de novo.")
        verificar_firmware_alternativo(interativo)
        return "falhou"
    ok(f"Sonoff em modo AP respondendo em {ip_ap} (página de configuração lida)")

    if ssid is None:
        ssid, senha = pedir_wifi()
    if ssid is None:
        aviso("configuração cancelada.")
        return "falhou"

    via = None
    if porta_aberta(ip_ap, PORTA_DIY, 1.5):       # alguns firmwares já expõem a API DIY no modo AP
        try:
            SonoffDIY(ip_ap, PORTA_DIY, deviceid).trocar_wifi(ssid, senha)
            via = "API DIY (porta 8081)"
        except ErroSonoff:
            via = None
    pagina = (html or b"").decode("utf-8", "replace")
    if via is None and ("ap_diy" in pagina or not re.search(r"<form", pagina, re.I)):
        via, extra = enviar_ap_diy(ip_ap, ssid, senha)   # página DIY em JavaScript (sem <form>)
        if via and extra:
            deviceid = deviceid or extra
        elif not via:
            aviso(f"envio por /ap_diy não funcionou: {extra}")
    if via is None:
        via = enviar_formulario(ip_ap, ssid, senha, html=html)
    if via is None:
        arquivo = guardar_pagina_ap(html)
        aviso("não reconheci o formulário da página do Sonoff para preencher sozinho.")
        if arquivo:
            print(f"      A página foi guardada em {arquivo} para análise (não contém senha).")
        return _preencher_no_navegador(ip_ap, ssid, deviceid)

    print(f"  Dados enviados ({via}). Aguardando o Sonoff sair do modo AP", end="", flush=True)
    if aguardar_saida_ap(ip_ap):
        salvar_dispositivo(deviceid, rede=ssid, configurado_em=time.strftime("%d/%m/%Y %H:%M"),
                           metodo_configuracao=f"sonoff.py ({via})")
        print(SUCESSO_AP.format(ssid=ssid))
        return "ok"
    guardar_pagina_ap(html)
    aviso("o Sonoff continua em modo AP; a página dele deve usar outro formato.")
    return _preencher_no_navegador(ip_ap, ssid, deviceid)


def _preencher_no_navegador(ip_ap, ssid, deviceid, limite=300):
    """Abre a página no navegador e espera o usuário salvar (a rede do Sonoff some).
    Até lá o computador continua na rede do Sonoff, senão a página não carrega."""
    abrir_pagina(url_ap(ip_ap),
                 f"\n  Abrindo {url_ap(ip_ap)} no navegador: preencha a rede '{ssid}' e a senha e salve.\n"
                 f"  Aguardando você salvar (até {limite // 60} min)")
    if aguardar_saida_ap(ip_ap, limite=limite):
        salvar_dispositivo(deviceid, rede=ssid, configurado_em=time.strftime("%d/%m/%Y %H:%M"),
                           metodo_configuracao="página do Sonoff no navegador")
        print(SUCESSO_AP.format(ssid=ssid))
        return "ok"
    aviso("o Sonoff continua em modo AP; a configuração não foi salva.")
    return "falhou"


# --------------------------------------------------------------------------- telas

def mostrar_dispositivo(s):
    estado, inicial = s.estado(), s.estado_inicial()
    print(f"\n  Sonoff {s.deviceid or '(ID não informado)'} em {s.ip}:{s.porta}")
    print(f"    Estado agora .......... {ESTADO.get(estado, estado or '?')}")
    print(f"    Ao voltar a energia ... {INICIAL.get(inicial, inicial or '?')}")
    print(f"    Modelo / protocolo .... {s.modelo()}")
    print(f"    Firmware .............. {limpo(s.info.get('fwVersion', '?'))}")
    print(f"    Rede Wi-Fi ............ {limpo(s.info.get('ssid', '?'))}")
    print(f"    Sinal ................. {qualidade_sinal(s.sinal())}")


def trocar_wifi_interativo(s):
    print("\n  O Sonoff vai sair da rede atual e tentar a nova. Se os dados estiverem errados,\n"
          "  ele fica fora do ar e será preciso refazer o modo AP (5 s + 5 s).")
    ssid, senha = pedir_wifi()
    if ssid is None or not sim(f"  Confirmar a troca para '{ssid}'? [s/N] "):
        aviso("troca cancelada.")
        return
    try:
        confirmado = s.trocar_wifi(ssid, senha)
    except ErroSonoff as e:
        aviso(str(e))
        return
    ok("nova rede enviada" + ("." if confirmado else " (o Sonoff reiniciou antes de confirmar, o que é normal)."))
    salvar_dispositivo(s.deviceid, rede=ssid)
    print("  Conecte este computador à nova rede e use 'Procurar' para achar o novo IP.")


def menu_controle(s):
    while True:
        mostrar_dispositivo(s)
        print("\n    1) Ligar    2) Desligar    3) Alternar")
        print("    4) Estado ao voltar a energia (on / off / stay)")
        print("    5) Trocar a rede Wi-Fi deste Sonoff")
        print("    6) Atualizar    0) Voltar")
        escolha = perguntar("\n    Escolha: ")
        if escolha in ("0", ""):
            return
        try:
            if escolha == "1":
                s.definir(True)
            elif escolha == "2":
                s.definir(False)
            elif escolha == "3":
                s.alternar()
            elif escolha == "4":
                valor = perguntar("    on = liga | off = fica desligado | stay = mantém o último [stay]: ",
                                  "stay").lower()
                if valor not in INICIAL:
                    aviso("use on, off ou stay.")
                    continue
                s.definir_estado_inicial(valor)
            elif escolha == "5":
                trocar_wifi_interativo(s)
                return
            s.obter_info()
        except ErroSonoff as e:
            aviso(str(e))


def escolher_e_controlar(resultados):
    diy = imprimir_resultados(resultados)
    if not diy:
        print(DICAS_NAO_ACHOU)
        return
    escolha = perguntar("\n  Número do Sonoff para controlar (Enter para voltar): ")
    if escolha.isdigit() and 1 <= int(escolha) <= len(diy):
        menu_controle(diy[int(escolha) - 1]["cliente"])


def fluxo_procurar(opc):
    print("\n  Procurando Sonoff em modo DIY (alguns segundos)...")
    escolher_e_controlar(procurar(opc.rede, opc.porta, not opc.sem_mdns, not opc.sem_varredura))


def apos_configurar(opc):
    if not sim("\n  Reconecte o computador à sua rede Wi-Fi normal. Procurar o Sonoff agora? [S/n] ",
               padrao=True):
        return
    resultados = []
    for tentativa in range(1, 4):
        print(f"\n  Procurando (tentativa {tentativa} de 3)...")
        resultados = procurar(opc.rede, opc.porta, not opc.sem_mdns, not opc.sem_varredura)
        if any(r["situacao"] == "diy" for r in resultados):
            escolher_e_controlar(resultados)
            return
        if tentativa < 3:
            print("  Ainda não apareceu; ele pode levar uns 30 s para entrar na rede. Nova tentativa em 10 s...")
            time.sleep(10)
    escolher_e_controlar(resultados)


def conectar_interativo(ip, opc):
    deviceid = opc.deviceid or None
    for _ in range(3):
        try:
            return conectar(ip, opc.porta, deviceid)
        except ErroSonoff as e:
            aviso(str(e))
            if e.sem_resposta or not e.parece_sonoff or e.codigo == 401:
                return None
            deviceid = perguntar("  ID do aparelho (10 caracteres, ex.: 1000a1b2c3; Enter cancela): ").lower()
            if not deviceid:
                return None
            if not RE_ID.match(deviceid):
                aviso("o ID costuma ter 10 caracteres hexadecimais; tentando assim mesmo.")
    return None


def fluxo_controlar_ip(opc):
    ip = perguntar("\n  IP do Sonoff (ex.: 192.168.0.50): ")
    if not ip:
        return
    sonoff = conectar_interativo(ip, opc)
    if sonoff:
        menu_controle(sonoff)


def diagnostico(opc):
    titulo("Diagnóstico rápido")
    meu_ip, rede = ip_local(), ssid_atual()
    print(f"  IP deste computador ...... {meu_ip or 'não identificado'}")
    print(f"  Rede Wi-Fi atual ......... {rede or 'não identificada (cabo, ou o sistema não informou)'}")
    if rede and RE_ITEAD.match(rede):
        ok("você está na rede do próprio Sonoff (modo AP): use a opção 1 do menu.")
    if rede and RE_5GHZ.search(rede):
        aviso("o nome da rede sugere 5 GHz; o Sonoff precisa de 2,4 GHz.")
    situacao, _ = sonda_ap(opc.ip_ap)
    texto = {"sonoff": "RESPONDE (use a opção 1 do menu)", "outro": "algo responde, mas não é o Sonoff",
             "sem_resposta": "sem resposta"}[situacao]
    print(f"  Sonoff em modo AP ({opc.ip_ap}) ... {texto}")
    verificar_firmware_alternativo(interativo=True)
    print(CAUSAS_COMUNS)


# --------------------------------------------------------------------------- modo automático (.env)

def interface_wifi_mac():
    """Nome da interface Wi-Fi no macOS (ex.: en0)."""
    try:
        saida = subprocess.run(["networksetup", "-listallhardwareports"],
                               capture_output=True, timeout=10).stdout.decode("utf-8", "replace")
        achado = re.search(r"Hardware Port:\s*(?:Wi-Fi|AirPort)\s*\nDevice:\s*(\S+)", saida)
        if achado:
            return achado.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    return "en0"


def entrar_wifi_mac(ssid, senha=None):
    """Conecta o Wi-Fi do Mac à rede indicada (sem senha: usa a salva nas Chaves).
    A senha não é exibida."""
    if platform.system() != "Darwin":
        return False
    cmd = ["networksetup", "-setairportnetwork", interface_wifi_mac(), ssid] + ([senha] if senha else [])
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=40)
    except (OSError, subprocess.SubprocessError):
        return False
    saida = (r.stdout + r.stderr).decode("utf-8", "replace").lower()
    return r.returncode == 0 and not any(p in saida for p in ("could not", "error", "failed"))


def redes_preferidas_mac():
    """Redes Wi-Fi salvas no Mac, na ordem de prioridade."""
    try:
        saida = subprocess.run(["networksetup", "-listpreferredwirelessnetworks", interface_wifi_mac()],
                               capture_output=True, timeout=10).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return []
    return [linha.strip() for linha in saida.splitlines()[1:] if linha.strip()]


def wifi_fora_do_ap():
    """True quando o Wi-Fi do Mac tem IP e não é da rede do Sonoff (10.10.7.x)."""
    try:
        ip = subprocess.run(["ipconfig", "getifaddr", interface_wifi_mac()],
                            capture_output=True, timeout=5).stdout.decode().strip()
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(ip) and not ip.startswith("10.10.7.")


def restaurar_wifi_mac(rede_original, senhas=None):
    """Devolve o Wi-Fi do Mac a uma rede normal, pulando as ITEAD-... (o macOS volta para a
    rede do Sonoff, que fica no topo das redes salvas). O networksetup não consegue usar as
    senhas das Chaves, então as redes com senha conhecida (do .env) são tentadas primeiro.
    O sucesso é conferido pelo IP do Wi-Fi: o networksetup às vezes acusa erro e conecta."""
    if platform.system() != "Darwin":
        return False
    senhas = senhas or {}
    candidatas = [rede_original] if rede_original else []
    candidatas += [r for r in redes_preferidas_mac() if r not in candidatas]
    for rede in [r for r in senhas if r not in candidatas]:
        candidatas.append(rede)
    candidatas = [r for r in candidatas if not RE_ITEAD.match(r)]
    candidatas.sort(key=lambda r: r not in senhas)          # estável: senha conhecida primeiro
    for rede in candidatas:
        senha = senhas.get(rede)
        if entrar_wifi_mac(rede, senha) or senha:
            for _ in range(10):                             # espera receber IP
                if wifi_fora_do_ap():
                    print(f"  Wi-Fi do Mac na rede {rede}")
                    return True
                time.sleep(1.5)
    if candidatas:
        return False
    interface = interface_wifi_mac()
    try:
        for estado in ("off", "on"):
            subprocess.run(["networksetup", "-setairportpower", interface, estado],
                           capture_output=True, timeout=15)
            time.sleep(2)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def aguardar_ap(opc, espera, deviceid):
    """Espera o Sonoff aparecer em modo AP. No macOS, com o ID conhecido, conecta o Wi-Fi
    à rede ITEAD-<ID> sozinho. Retorna (encontrou, trocou_wifi)."""
    rede_ap = f"ITEAD-{deviceid}" if deviceid else None
    pode_trocar = bool(rede_ap) and platform.system() == "Darwin"
    trocou, ultima_tentativa = False, -999.0
    inicio = time.monotonic()
    print(f"  Aguardando o Sonoff em modo AP ({opc.ip_ap}) por até {espera} s", end="", flush=True)
    while time.monotonic() - inicio < espera:
        # só testa a porta: cada pedido HTTP a mais arrisca travar o servidor do modo AP
        na_rede_ap = opc.ip_ap != AP_IP_PADRAO or (ip_local(opc.ip_ap) or "").startswith("10.10.7.")
        if na_rede_ap and porta_aberta(opc.ip_ap, PORTA_AP, timeout=2):
            print()
            ok(f"Sonoff em modo AP encontrado em {opc.ip_ap}")
            time.sleep(1)
            return True, trocou
        if pode_trocar and time.monotonic() - ultima_tentativa > 20:
            ultima_tentativa = time.monotonic()
            print(f"\n  Tentando conectar o Wi-Fi do Mac à rede {rede_ap} ", end="", flush=True)
            if entrar_wifi_mac(rede_ap, SENHA_AP):
                trocou = True
                print("(conectado) ", end="", flush=True)
                time.sleep(4)                       # tempo para receber IP 10.10.7.x
                continue
        print(".", end="", flush=True)
        time.sleep(3)
    print()
    return False, trocou


def fluxo_auto(opc, caminho_env, espera):
    """Configura o Sonoff em modo AP com a rede e a senha do .env, sem perguntas."""
    titulo("Configuração automática (rede e senha do .env)")
    valores = carregar_env(caminho_env)
    if valores is None:
        aviso(f"não encontrei o arquivo {caminho_env}.")
        return 1
    ssid, senha, id_env = wifi_do_env(valores)
    if not ssid or not senha:
        aviso("o .env precisa ter o nome da rede e a senha. Chaves aceitas:\n"
              f"      rede:  {', '.join(CHAVES_SSID)}\n      senha: {', '.join(CHAVES_SENHA)}")
        return 1
    avisos, valido = validar_wifi(ssid, senha)
    for texto in avisos:
        aviso(texto)
    if not valido:
        return 1
    deviceid = opc.deviceid or id_env
    print(f"  Rede de destino ......... {ssid}")
    print(f"  Senha ................... carregada do {Path(caminho_env).name} (não é exibida)")
    print(f"  ID do Sonoff ............ {deviceid or 'não informado (conecte o Wi-Fi à rede ITEAD-... manualmente)'}")
    print()
    print(INSTRUCOES_AP_CURTA if not deviceid else
          "  Coloque o Sonoff em modo AP (5 s até 'duas curtas e uma longa', solte, mais 5 s\n"
          "  até piscar rápido). O Wi-Fi do Mac será levado à rede do Sonoff sozinho.")
    print()

    rede_original = ssid_atual()
    achou, trocou = aguardar_ap(opc, espera, deviceid)
    no_ap = (ip_local(opc.ip_ap) or "").startswith("10.10.7.")
    if not achou:
        aviso("o Sonoff não apareceu em modo AP dentro do tempo.")
        print("      Confira o LED (piscando rápido sem parar) e se o Wi-Fi está na rede ITEAD-...")
        if trocou and restaurar_wifi_mac(rede_original, {ssid: senha}):
            ok("Wi-Fi do Mac devolvido à rede anterior")
        return 1

    opc.deviceid = opc.deviceid or deviceid
    resultado = configurar_ap(opc, interativo=False, ssid=ssid, senha=senha)

    if trocou or no_ap:
        print("\n  Devolvendo o Wi-Fi do Mac à rede anterior ...")
        if restaurar_wifi_mac(rede_original, {ssid: senha}):
            ok("Wi-Fi do Mac reconectado")
        else:
            aviso("não consegui reconectar o Wi-Fi sozinho; volte o Mac à sua rede manualmente.")
    if resultado != "ok":
        return 1

    print("\n  Procurando o Sonoff na sua rede (ele leva até ~1 min para entrar)...")
    for tentativa in range(1, 7):
        time.sleep(10)
        resultados = procurar(opc.rede, opc.porta, not opc.sem_mdns, not opc.sem_varredura)
        if any(r["situacao"] == "diy" for r in resultados):
            imprimir_resultados(resultados)
            ok("pronto: o Sonoff está na sua rede, em modo DIY.")
            return 0
        print(f"  ainda não apareceu (tentativa {tentativa} de 6)...")
    aviso("os dados foram enviados, mas o Sonoff não apareceu na rede.")
    print(DICAS_NAO_ACHOU)
    return 1


def menu(opc):
    while True:
        titulo(f"SONOFF MINI - ferramenta local (modo DIY)  v{VERSAO}")
        print("  1) Colocar o Sonoff na minha rede  (LED piscando rápido / rede ITEAD-...)")
        print("  2) Procurar Sonoff na minha rede")
        print("  3) Controlar um Sonoff pelo IP")
        print("  4) Como colocar o Sonoff em modo de pareamento")
        print("  5) Diagnóstico: por que o eWeLink não encontra o Sonoff")
        print("  6) Configuração automática com a rede e a senha do .env")
        print("  0) Sair")
        escolha = perguntar("\n  Escolha: ")
        if escolha == "1":
            if configurar_ap(opc) in ("ok", "navegador"):
                apos_configurar(opc)
        elif escolha == "2":
            fluxo_procurar(opc)
        elif escolha == "3":
            fluxo_controlar_ip(opc)
        elif escolha == "4":
            print(INSTRUCOES)
        elif escolha == "5":
            diagnostico(opc)
        elif escolha == "6":
            fluxo_auto(opc, ARQUIVO_ENV, 300)
            perguntar("  Tecle Enter para voltar ao menu. ")
        elif escolha in ("0", "q", "sair"):
            return
        if escolha in ("4", "5"):
            perguntar("  Tecle Enter para voltar ao menu. ")


# --------------------------------------------------------------------------- linha de comando

def executar(comando, args, opc):
    if comando == "menu":
        menu(opc)
        return 0
    if comando == "instrucoes":
        print(INSTRUCOES)
        return 0
    if comando == "diagnostico":
        diagnostico(opc)
        return 0
    if comando == "configurar":
        return 0 if configurar_ap(opc) == "ok" else 1
    if comando == "auto":
        return fluxo_auto(opc, args.env, args.espera)
    if comando == "procurar":
        print("  Procurando Sonoff em modo DIY...")
        diy = imprimir_resultados(procurar(opc.rede, opc.porta, not opc.sem_mdns, not opc.sem_varredura))
        if not diy:
            print(DICAS_NAO_ACHOU)
        return 0 if diy else 1

    try:                                          # comandos que recebem um IP
        sonoff = conectar(args.ip, opc.porta, opc.deviceid or None)
    except ErroSonoff as e:
        aviso(str(e))
        return 1
    try:
        if comando == "wifi":
            trocar_wifi_interativo(sonoff)
            return 0
        if comando == "ligar":
            sonoff.definir(True)
        elif comando == "desligar":
            sonoff.definir(False)
        elif comando == "alternar":
            sonoff.alternar()
        elif comando == "inicial":
            sonoff.definir_estado_inicial(args.valor)
        if comando != "info":
            sonoff.obter_info()
            atualizar_mysonoff(sonoff)
    except ErroSonoff as e:
        aviso(str(e))
        return 1
    mostrar_dispositivo(sonoff)
    if comando == "info":
        print("\n  Resposta completa de /zeroconf/info:")
        print(json.dumps(sonoff.info, indent=2, ensure_ascii=False))
    return 0


def main(argv=None):
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    comum = argparse.ArgumentParser(add_help=False)
    comum.add_argument("--id", dest="deviceid", default=argparse.SUPPRESS,
                       help="ID do aparelho (10 caracteres, ex.: 1000a1b2c3)")
    comum.add_argument("--rede", default=argparse.SUPPRESS, help="faixa a varrer, ex.: 192.168.0.0/24")
    comum.add_argument("--porta", type=int, default=argparse.SUPPRESS, help="porta da API DIY (padrão 8081)")
    comum.add_argument("--sem-mdns", action="store_true", default=argparse.SUPPRESS, help="não usar mDNS")
    comum.add_argument("--sem-varredura", action="store_true", default=argparse.SUPPRESS,
                       help="não varrer a porta 8081")
    comum.add_argument("--ip-ap", default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    parser = argparse.ArgumentParser(
        prog="sonoff.py", parents=[comum],
        description="Reconhece e reconfigura o Sonoff MINI pelo modo DIY (rede local, sem nuvem).")
    sub = parser.add_subparsers(dest="comando", metavar="comando")
    sub.add_parser("menu", parents=[comum], help="menu interativo (padrão)")
    sub.add_parser("configurar", parents=[comum], help="envia o Wi-Fi a um Sonoff em modo AP (ITEAD-...)")
    sp = sub.add_parser("auto", parents=[comum],
                        help="configura sozinho um Sonoff em modo AP com a rede e a senha do .env")
    sp.add_argument("--env", default=str(ARQUIVO_ENV), help="arquivo .env (padrão: ao lado do script)")
    sp.add_argument("--espera", type=int, default=300,
                    help="segundos esperando o Sonoff entrar em modo AP (padrão 300)")
    sub.add_parser("procurar", parents=[comum], help="lista os Sonoff em modo DIY na rede")
    for nome, ajuda in (("info", "mostra os dados do aparelho"), ("ligar", "liga o relé"),
                        ("desligar", "desliga o relé"), ("alternar", "inverte o estado do relé"),
                        ("wifi", "muda a rede Wi-Fi do aparelho")):
        sp = sub.add_parser(nome, parents=[comum], help=ajuda)
        sp.add_argument("ip")
    sp = sub.add_parser("inicial", parents=[comum], help="estado ao voltar a energia")
    sp.add_argument("ip")
    sp.add_argument("valor", choices=("on", "off", "stay"))
    sub.add_parser("diagnostico", parents=[comum], help="causas comuns de o eWeLink não achar o Sonoff")
    sub.add_parser("instrucoes", parents=[comum], help="como entrar em modo de pareamento")
    args = parser.parse_args(argv)

    opc = SimpleNamespace(
        deviceid=(getattr(args, "deviceid", "") or "").strip().lower(),
        rede=getattr(args, "rede", None),
        porta=getattr(args, "porta", PORTA_DIY),
        sem_mdns=getattr(args, "sem_mdns", False),
        sem_varredura=getattr(args, "sem_varredura", False),
        ip_ap=getattr(args, "ip_ap", AP_IP_PADRAO),
    )
    if opc.deviceid and not RE_ID.match(opc.deviceid):
        aviso("o ID costuma ter 10 caracteres hexadecimais (ex.: 1000a1b2c3); usando assim mesmo.")
    try:
        return executar(args.comando or "menu", args, opc)
    except KeyboardInterrupt:
        print("\n  Encerrado.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
