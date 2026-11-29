"""Base dos testes do frontend: servidor real numa porta livre, banco temporário,
Sonoff simulados (os mesmos de tests/simuladores.py) e nada fora do teste é tocado."""

from __future__ import annotations

import hashlib
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

FRONT = Path(__file__).resolve().parent.parent
RAIZ = FRONT.parent
for p in (RAIZ, RAIZ / "tests", FRONT):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import sonoff  # noqa: E402
from backend.api import Aplicacao, criar_servidor  # noqa: E402
from backend.servicos import Config, Servicos  # noqa: E402
from simuladores import SENHA_TESTE, SSID_TESTE, SonoffApSimulado, SonoffDiySimulado  # noqa: E402,F401

ARQUIVOS_REAIS = [RAIZ / n for n in ("mysonoff.md", ".env", "data/sonoff_mini_dispositivos.json", "data/sonoff_ap_pagina.html",
                                     "frontend/data/sonoff_mini_dispositivos.json", "frontend/data/sonoff_ap_pagina.html")]
# O banco real (frontend/data/sonoff.db) não entra na comparação por conteúdo: o Studio pode estar
# rodando durante os testes e o monitor dele grava ali. Em vez disso, abrir esse arquivo nos testes falha.
BANCO_REAL = (FRONT / "data" / "sonoff.db").resolve()


def _impressao(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


@pytest.fixture(scope="session", autouse=True)
def arquivos_reais_intactos():
    import backend.db as db
    original = db.Banco.__init__

    def vigiado(self, caminho, *a, **k):
        assert Path(caminho).resolve() != BANCO_REAL, "um teste tentou abrir o banco real do Studio"
        original(self, caminho, *a, **k)
    db.Banco.__init__ = vigiado
    antes = {p: _impressao(p) for p in ARQUIVOS_REAIS}
    yield
    db.Banco.__init__ = original
    alterados = [p.name for p in ARQUIVOS_REAIS if _impressao(p) != antes[p]]
    assert not alterados, f"os testes alteraram arquivos reais: {alterados}"


@pytest.fixture(autouse=True)
def isolado(tmp_path, monkeypatch):
    monkeypatch.setattr(sonoff, "ARQUIVO_DADOS", tmp_path / "sonoff_mini_dispositivos.json")
    monkeypatch.setattr(sonoff, "ARQUIVO_MYSONOFF", tmp_path / "mysonoff.md")
    monkeypatch.setattr(sonoff, "ARQUIVO_PAGINA_AP", tmp_path / "sonoff_ap_pagina.html")
    monkeypatch.setattr(sonoff, "ARQUIVO_ENV", tmp_path / ".env")
    monkeypatch.setattr(sonoff, "ssid_atual", lambda: None)

    def bloqueado(cmd, *a, **k):
        raise AssertionError(f"teste tentou executar comando do sistema: {cmd[:2]}")

    monkeypatch.setattr(sonoff.subprocess, "run", bloqueado)
    # por padrão finge não ser macOS: nenhum teste tenta trocar o Wi-Fi real. Os testes de
    # macOS trocam isto por "Darwin" e simulam entrar_wifi_mac/restaurar_wifi_mac.
    monkeypatch.setattr(sonoff.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sonoff.webbrowser, "open", lambda *a, **k: (_ for _ in ()).throw(AssertionError("navegador")))
    original = time.sleep
    monkeypatch.setattr(sonoff.time, "sleep", lambda s: original(min(s, 0.02)))
    return tmp_path


@pytest.fixture
def env(isolado):
    (isolado / ".env").write_text(f"rede_wifi2={SSID_TESTE}\npwd2_wifi2={SENHA_TESTE}\n", encoding="utf-8")
    return isolado / ".env"


@pytest.fixture
def sims():
    criados = []

    class Fabrica:
        def diy(self, **k):
            s = SonoffDiySimulado(**k)
            criados.append(s)
            return s

        def ap(self, monkeypatch, **k):
            s = SonoffApSimulado(**k)
            monkeypatch.setattr(sonoff, "PORTA_AP", s.porta)
            criados.append(s)
            return s

    yield Fabrica()
    for s in criados:
        s.servidor.parar()


@pytest.fixture
def porta_fechada():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


class Cliente:
    def __init__(self, base, app):
        self.base, self.app = base, app

    def req(self, metodo, caminho, corpo=None, cabecalhos=None, bruto=False):
        dados = json.dumps(corpo).encode() if corpo is not None else None
        h = {"Content-Type": "application/json"} if corpo is not None else {}
        if metodo != "GET":
            h["X-Studio-Chave"] = self.app.chave          # como a página do Studio faz
        h.update(cabecalhos or {})
        h = {k: v for k, v in h.items() if v is not None}  # cabecalhos={"X": None} remove um cabeçalho
        r = urllib.request.Request(self.base + caminho, data=dados, headers=h, method=metodo)
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                conteudo = resp.read()
                return resp.status, (conteudo if bruto else json.loads(conteudo or b"{}")), dict(resp.headers)
        except urllib.error.HTTPError as e:
            conteudo = e.read()
            try:
                return e.code, json.loads(conteudo or b"{}"), dict(e.headers)
            except ValueError:
                return e.code, conteudo, dict(e.headers)

    def get(self, c, **k):
        return self.req("GET", c, **k)

    def post(self, c, corpo=None, **k):
        return self.req("POST", c, corpo if corpo is not None else {}, **k)

    def esperar_tarefa(self, tid, condicao=lambda t: t["terminado_em"], limite=20):
        fim = time.time() + limite
        while time.time() < fim:
            _, t, _ = self.get(f"/api/configuracoes/{tid}")
            if condicao(t):
                return t
            time.sleep(0.05)
        raise AssertionError(f"tarefa não chegou à condição: {t['status']} {t['etapas']}")


@pytest.fixture
def servidor(isolado, sims):
    """Sobe o servidor real. Use servidor(porta_diy=...) para apontar a busca a um simulador."""
    ativos = []

    def criar(porta_diy=sonoff.PORTA_DIY, **extra):
        cfg = Config(banco=isolado / "teste.db", ip_ap="127.0.0.1", rede="127.0.0.1/32", porta_diy=porta_diy,
                     usar_mdns=False, intervalo_monitor=3600, tentativas_localizar=3, intervalo_localizar=0.05, **extra)
        app = Aplicacao(Servicos(cfg))
        srv = criar_servidor(app, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        ativos.append(srv)
        return Cliente(f"http://127.0.0.1:{srv.server_address[1]}", app)

    yield criar
    for srv in ativos:
        srv.shutdown()
        srv.server_close()
