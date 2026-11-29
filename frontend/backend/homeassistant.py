"""Conexão do Studio com o Home Assistant: adiciona os Sonoff cadastrados à integração sonoff_diy.

Usa a API REST do Home Assistant com um token de acesso de longa duração (de um usuário administrador):
  GET  /api/                                      teste do token
  GET  /api/config                                versão e nome da instalação
  GET  /api/config/config_entries/flow_handlers   a integração sonoff_diy está instalada?
  GET  /api/config/config_entries/entry?domain=   aparelhos já adicionados
  POST /api/config/config_entries/flow            abre o fluxo "Adicionar integração"
  POST /api/config/config_entries/flow/<id>       envia IP, porta e ID (o mesmo formulário da tela do HA)
  DELETE /api/config/config_entries/flow/<id>     fecha um fluxo que ficou aberto com erro

O token fica só em frontend/data/home_assistant.json (permissão 600, fora do git) e nunca volta para a tela.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DOMINIO = "sonoff_diy"
RE_TITULO = re.compile(r"\b([0-9a-f]{10})\b", re.I)

MENSAGENS_ERRO = {
    "cannot_connect": "o Home Assistant não conseguiu falar com o Sonoff nesse IP. Ele está na mesma rede do aparelho?",
    "device_id_required": "o firmware exige o ID do aparelho",
    "ewelink_mode": "o aparelho está em modo eWeLink, não DIY",
    "not_sonoff": "o endereço respondeu, mas não parece um Sonoff em modo DIY",
}
MENSAGENS_ABORTO = {
    "already_configured": "já está no Home Assistant",
    "already_in_progress": "o Home Assistant já descobriu este aparelho: confirme em Configurações → "
                           "Dispositivos e serviços → Descobertos",
}


class ErroHA(Exception):
    pass


def normalizar_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    partes = urllib.parse.urlsplit(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ErroHA("endereço inválido: use algo como http://homeassistant.local:8123")
    if partes.path not in ("", "/") or partes.query or partes.fragment:
        raise ErroHA("informe só o endereço do Home Assistant, sem caminho (ex.: http://192.168.0.10:8123)")
    return f"{partes.scheme}://{partes.netloc}"


class ConfigHA:
    """Endereço e token guardados em um arquivo local com permissão 600."""

    def __init__(self, arquivo: Path):
        self.arquivo = Path(arquivo)

    def ler(self) -> dict:
        try:
            dados = json.loads(self.arquivo.read_text(encoding="utf-8"))
            return dados if isinstance(dados, dict) else {}
        except (OSError, ValueError):
            return {}

    def publico(self) -> dict:
        """O que pode ir para a tela: nunca o token."""
        d = self.ler()
        token = d.get("token") or ""
        return {"url": d.get("url") or "", "tem_token": bool(token),
                "token_final": token[-4:] if len(token) >= 20 else "", "salvo_em": d.get("salvo_em")}

    def salvar(self, url: str, token: str | None) -> dict:
        atual = self.ler()
        url = normalizar_url(url)
        token = (token or "").strip()
        if not token and atual.get("token") and url != atual.get("url"):
            # o token salvo só vai para o endereço onde foi configurado: mudou o endereço, informe de novo
            raise ErroHA("ao mudar o endereço do Home Assistant, informe o token novamente")
        novo = {"url": url, "token": token or atual.get("token") or "", "salvo_em": time.time()}
        if not novo["token"]:
            raise ErroHA("informe o token de acesso de longa duração")
        if any(c.isspace() for c in novo["token"]) or len(novo["token"]) < 20:
            raise ErroHA("o token parece incompleto: copie o token inteiro gerado no Home Assistant")
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        temporario = self.arquivo.with_suffix(".tmp")
        fd = os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(novo, f)
        os.chmod(temporario, 0o600)
        os.replace(temporario, self.arquivo)
        return self.publico()

    def apagar(self) -> None:
        try:
            self.arquivo.unlink()
        except FileNotFoundError:
            pass

    def cliente(self, timeout: float = 15.0) -> "ClienteHA":
        d = self.ler()
        if not d.get("url") or not d.get("token"):
            raise ErroHA("configure o endereço e o token do Home Assistant primeiro")
        return ClienteHA(d["url"], d["token"], timeout)


class ClienteHA:
    def __init__(self, url: str, token: str, timeout: float = 15.0):
        self.url = normalizar_url(url)
        self._token = token
        self.timeout = timeout

    def _req(self, metodo: str, caminho: str, corpo=None):
        dados = json.dumps(corpo).encode() if corpo is not None else None
        req = urllib.request.Request(self.url + caminho, data=dados, method=metodo, headers={
            "Authorization": f"Bearer {self._token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                texto = r.read().decode("utf-8", "replace")
                return r.status, (json.loads(texto) if texto.strip() else {})
        except urllib.error.HTTPError as e:
            texto = e.read().decode("utf-8", "replace")
            if e.code == 401:
                raise ErroHA("o Home Assistant recusou o token (401). Gere um novo token e salve de novo") from None
            if e.code == 403:
                raise ErroHA("o token não tem permissão de administrador (403). Gere o token com um usuário "
                             "administrador") from None
            try:
                return e.code, json.loads(texto)
            except ValueError:
                return e.code, {"message": texto[:200]}
        except urllib.error.URLError as e:
            motivo = getattr(e, "reason", e)
            raise ErroHA(f"não consegui acessar {self.url} ({motivo}). Confira o endereço e se este computador "
                         "alcança o Home Assistant") from None
        except (TimeoutError, OSError) as e:
            raise ErroHA(f"sem resposta de {self.url} ({e})") from None
        except ValueError:
            raise ErroHA(f"{self.url} respondeu algo que não é a API do Home Assistant") from None

    def testar(self) -> dict:
        status, dados = self._req("GET", "/api/")
        if status != 200 or "message" not in dados:
            raise ErroHA(f"{self.url} não parece ser um Home Assistant (HTTP {status})")
        _, cfg = self._req("GET", "/api/config")
        _, handlers = self._req("GET", "/api/config/config_entries/flow_handlers")
        instalada = isinstance(handlers, list) and DOMINIO in handlers
        return {"conectado": True, "versao": cfg.get("version"), "nome": cfg.get("location_name"),
                "integracao_instalada": instalada,
                "adicionados": sorted(self.ids_adicionados()) if instalada else []}

    def ids_adicionados(self) -> set[str]:
        status, entradas = self._req("GET", f"/api/config/config_entries/entry?domain={DOMINIO}")
        if status != 200 or not isinstance(entradas, list):
            return set()
        ids = set()
        for e in entradas:
            achado = RE_TITULO.search(str(e.get("title") or ""))
            if achado:
                ids.add(achado.group(1).lower())
        return ids

    def adicionar(self, host: str, porta: int, devid: str) -> dict:
        """Faz o mesmo que "Adicionar integração → Sonoff DIY (local)". Devolve {situacao, mensagem}."""
        status, fluxo = self._req("POST", "/api/config/config_entries/flow", {"handler": DOMINIO})
        if status == 404 or (status == 400 and "handler" in str(fluxo).lower()):
            return {"situacao": "erro", "mensagem": "a integração Sonoff DIY (local) não está instalada no Home "
                                                     "Assistant (instale pelo HACS e reinicie)"}
        if status >= 400 or "flow_id" not in fluxo:
            if fluxo.get("type") == "abort":
                return self._aborto(fluxo)
            return {"situacao": "erro", "mensagem": f"o Home Assistant recusou ({status}): {fluxo.get('message', fluxo)}"}
        fid = fluxo["flow_id"]
        status, r = self._req("POST", f"/api/config/config_entries/flow/{fid}",
                              {"host": host, "port": int(porta), "device_id": devid})
        tipo = r.get("type")
        if tipo == "create_entry":
            return {"situacao": "adicionado", "mensagem": "adicionado ao Home Assistant",
                    "titulo": r.get("title") or (r.get("result") or {}).get("title")}
        if tipo == "abort":
            return self._aborto(r)
        # o formulário voltou com erro: fecha o fluxo para não deixar lixo aberto no HA
        try:
            self._req("DELETE", f"/api/config/config_entries/flow/{fid}")
        except ErroHA:
            pass
        codigo = (r.get("errors") or {}).get("base") or str(status)
        return {"situacao": "erro", "mensagem": MENSAGENS_ERRO.get(codigo, f"o Home Assistant respondeu: {codigo}")}

    @staticmethod
    def _aborto(r: dict) -> dict:
        motivo = r.get("reason") or "abortado"
        situacao = "ja_existe" if motivo == "already_configured" else (
            "descoberto" if motivo == "already_in_progress" else "erro")
        return {"situacao": situacao, "mensagem": MENSAGENS_ABORTO.get(motivo, f"o Home Assistant cancelou: {motivo}")}
