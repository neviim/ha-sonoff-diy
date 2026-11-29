"""Servidor HTTP local: API JSON em /api/* e os arquivos da interface (static/).

Segurança: escuta só em 127.0.0.1; recusa Host diferente de localhost (DNS rebinding);
comandos (POST/PATCH/DELETE) exigem a chave secreta desta execução no cabeçalho X-Studio-Chave
(ela só é entregue dentro da página do próprio Studio), origem igual à do Studio (com a porta) e JSON.
"""

from __future__ import annotations

import hmac
import json
import mimetypes
import re
import secrets
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .provisionamento import Provisionador
from .servicos import ErroServico, Servicos, sonoff

PASTA_STATIC = Path(__file__).resolve().parent.parent / "static"
HOSTS_LOCAIS = ("127.0.0.1", "localhost", "[::1]")
LIMITE_CORPO = 64 * 1024
MARCA_CHAVE = b"__CHAVE_STUDIO__"
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
       "frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")


class Rotas:
    def __init__(self):
        self.lista = []

    def __call__(self, metodo, padrao):
        def registrar(func):
            self.lista.append((metodo, re.compile(f"^{padrao}$"), func))
            return func
        return registrar

    def achar(self, metodo, caminho):
        permitido = False
        for m, rx, func in self.lista:
            achado = rx.match(caminho)
            if achado:
                if m == metodo:
                    return func, achado.groupdict()
                permitido = True
        return (None, 405) if permitido else (None, 404)


rota = Rotas()
ID = r"(?P<devid>[0-9a-fA-F]{10})"


# ------------------------------------------------------------------ rotas da API

@rota("GET", "/api/estado")
def _estado(app, corpo, **_):
    e = app.servicos.estado()
    ativa = app.provisionador.ativa()
    e["configuracao_ativa"] = ativa.id if ativa else None
    return e


@rota("GET", "/api/dispositivos")
def _listar(app, corpo, **_):
    return {"dispositivos": app.servicos.listar()}


@rota("POST", "/api/dispositivos")
def _adicionar(app, corpo, **_):
    return app.servicos.adicionar_manual(corpo.get("ip"), corpo.get("porta"), corpo.get("id"))


@rota("POST", "/api/dispositivos/procurar")
def _procurar(app, corpo, **_):
    return app.servicos.procurar()


@rota("GET", f"/api/dispositivos/{ID}")
def _obter(app, corpo, devid):
    return app.servicos.dispositivo(devid.lower(), detalhes=True)


@rota("PATCH", f"/api/dispositivos/{ID}")
def _editar(app, corpo, devid):
    return app.servicos.editar(devid.lower(), corpo)


@rota("DELETE", f"/api/dispositivos/{ID}")
def _remover(app, corpo, devid):
    app.servicos.remover(devid.lower())
    return {"removido": devid.lower()}


@rota("POST", f"/api/dispositivos/{ID}/atualizar")
def _atualizar(app, corpo, devid):
    return app.servicos.atualizar(devid.lower())


@rota("POST", f"/api/dispositivos/{ID}/rele")
def _rele(app, corpo, devid):
    if corpo.get("acao") == "alternar":
        return app.servicos.alternar(devid.lower())
    if not isinstance(corpo.get("ligar"), bool):
        raise ErroServico('envie {"ligar": true|false} ou {"acao": "alternar"}')
    return app.servicos.definir_rele(devid.lower(), corpo["ligar"])


@rota("POST", f"/api/dispositivos/{ID}/inicial")
def _inicial(app, corpo, devid):
    return app.servicos.definir_inicial(devid.lower(), corpo.get("valor", ""))


@rota("POST", f"/api/dispositivos/{ID}/wifi")
def _wifi(app, corpo, devid):
    return app.servicos.trocar_rede(devid.lower(), corpo.get("ssid", ""), corpo.get("senha", ""))


@rota("GET", "/api/home-assistant")
def _ha_estado(app, corpo, **_):
    return app.servicos.ha_estado()


@rota("POST", "/api/home-assistant")
def _ha_salvar(app, corpo, **_):
    return app.servicos.ha_salvar(str(corpo.get("url") or ""), corpo.get("token"))


@rota("DELETE", "/api/home-assistant")
def _ha_apagar(app, corpo, **_):
    return app.servicos.ha_apagar()


@rota("POST", "/api/home-assistant/testar")
def _ha_testar(app, corpo, **_):
    return app.servicos.ha_testar()


@rota("POST", "/api/home-assistant/adicionar")
def _ha_adicionar(app, corpo, **_):
    ids = corpo.get("ids")
    if ids is not None and (not isinstance(ids, list) or not all(isinstance(i, str) for i in ids)):
        raise ErroServico('envie {"ids": ["1000xxxxxx", ...]} ou {} para todos')
    return app.servicos.ha_adicionar(ids)


@rota("GET", "/api/eventos")
def _eventos(app, corpo, **_):
    return {"eventos": app.servicos.banco.eventos(limite=60)}


@rota("POST", "/api/configuracoes")
def _configurar(app, corpo, **_):
    t = app.provisionador.iniciar(deviceid=corpo.get("id", ""), usar_env=bool(corpo.get("usar_env", True)),
                                  ssid=corpo.get("ssid", ""), senha=corpo.get("senha", ""),
                                  espera=max(30, min(int(corpo.get("espera") or 300), 900)))
    return t.publico()


@rota("GET", "/api/configuracoes")
def _historico(app, corpo, **_):
    return {"configuracoes": app.servicos.banco.configuracoes()}


@rota("GET", r"/api/configuracoes/(?P<tid>[0-9a-f]{12})")
def _andamento(app, corpo, tid):
    return app.provisionador.obter(tid).publico()


@rota("POST", r"/api/configuracoes/(?P<tid>[0-9a-f]{12})/cancelar")
def _cancelar(app, corpo, tid):
    return app.provisionador.cancelar(tid).publico()


# ------------------------------------------------------------------ servidor

class Aplicacao:
    def __init__(self, servicos: Servicos):
        self.servicos = servicos
        self.provisionador = Provisionador(servicos)
        # chave nova a cada execução: sem ela, nenhum comando é aceito (outro site, outra porta local
        # ou outro programa do computador não a conhecem)
        self.chave = secrets.token_urlsafe(32)


def criar_servidor(app: Aplicacao, porta: int = 8765) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "SonoffDIY"
        sys_version = ""

        def log_message(self, formato, *args):
            if not self.path.startswith("/api/") or self.command != "GET":
                super().log_message(formato, *args)

        # ---- respostas
        def _json(self, status, dados):
            bruto = json.dumps(dados, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(bruto)))
            self.send_header("Cache-Control", "no-store")
            self._cabecalhos_seguranca()
            self.end_headers()
            self.wfile.write(bruto)

        def _cabecalhos_seguranca(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")

        def _host_local(self):
            host = (self.headers.get("Host") or "").strip().lower()
            if host.startswith("["):
                host = host.split("]", 1)[0] + "]"
            else:
                host = host.rsplit(":", 1)[0]
            return host in HOSTS_LOCAIS

        def _origem_local(self):
            origem = self.headers.get("Origin")
            if origem is None:                   # chamadas sem navegador (protegidas pela chave)
                return True
            porta = self.server.server_address[1]
            return origem.lower() in {f"http://127.0.0.1:{porta}", f"http://localhost:{porta}",
                                      f"http://[::1]:{porta}"}

        def _chave_ok(self):
            recebida = self.headers.get("X-Studio-Chave") or ""
            return hmac.compare_digest(recebida.encode(), app.chave.encode())

        # ---- despacho
        def _api(self, metodo):
            if not self._host_local():
                return self._json(403, {"erro": "acesso permitido só por localhost"})
            caminho = urlparse(self.path).path.rstrip("/") or "/"
            corpo = {}
            if metodo != "GET":
                if not self._origem_local():
                    return self._json(403, {"erro": "origem não permitida"})
                if not self._chave_ok():
                    return self._json(403, {"erro": "chave do Studio ausente ou inválida (recarregue a página)"})
                try:
                    tamanho = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    return self._json(400, {"erro": "Content-Length inválido"})
                if tamanho < 0:
                    return self._json(400, {"erro": "Content-Length inválido"})
                if tamanho > LIMITE_CORPO:
                    return self._json(413, {"erro": "corpo grande demais"})
                if tamanho:
                    if "application/json" not in (self.headers.get("Content-Type") or ""):
                        return self._json(415, {"erro": "envie JSON (Content-Type: application/json)"})
                    try:
                        corpo = json.loads(self.rfile.read(tamanho) or b"{}")
                    except ValueError:
                        return self._json(400, {"erro": "JSON inválido"})
                    if not isinstance(corpo, dict):
                        return self._json(400, {"erro": "o corpo deve ser um objeto JSON"})
            func, extra = rota.achar(metodo, caminho)
            if func is None:
                return self._json(extra, {"erro": "rota não encontrada" if extra == 404 else "método não permitido"})
            try:
                self._json(200, func(app, corpo, **extra))
            except ErroServico as e:
                self._json(e.status, {"erro": str(e)})
            except Exception as e:
                traceback.print_exc()
                self._json(500, {"erro": f"erro interno: {e}"})

        def _estatico(self):
            if not self._host_local():
                return self._json(403, {"erro": "acesso permitido só por localhost"})
            caminho = urlparse(self.path).path
            if caminho in ("", "/"):
                caminho = "/index.html"
            alvo = (PASTA_STATIC / caminho.lstrip("/")).resolve()
            if PASTA_STATIC.resolve() not in alvo.parents or not alvo.is_file():
                alvo = PASTA_STATIC / "index.html"          # rotas da interface (#/...) caem no index
            bruto = alvo.read_bytes()
            if alvo.name == "index.html":
                bruto = bruto.replace(MARCA_CHAVE, app.chave.encode())
            self.send_response(200)
            self.send_header("Content-Type", (mimetypes.guess_type(alvo.name)[0] or "application/octet-stream")
                             + ("; charset=utf-8" if alvo.suffix in (".html", ".css", ".js", ".svg") else ""))
            self.send_header("Content-Length", str(len(bruto)))
            self.send_header("Cache-Control", "no-store" if alvo.name == "index.html" else "no-cache")
            self.send_header("Content-Security-Policy", CSP)
            self._cabecalhos_seguranca()
            self.end_headers()
            self.wfile.write(bruto)

        def do_GET(self):
            if self.path.startswith("/api/"):
                return self._api("GET")
            self._estatico()

        def do_POST(self):
            self._api("POST")

        def do_PATCH(self):
            self._api("PATCH")

        def do_DELETE(self):
            self._api("DELETE")

    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Handler)
    servidor.daemon_threads = True
    return servidor
