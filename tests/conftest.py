"""Base comum dos testes do sonoff.py.

Tudo roda isolado: simuladores HTTP no próprio processo (127.0.0.1, portas livres),
arquivos de dados numa pasta temporária, Wi-Fi do Mac e navegador bloqueados.
Uma trava de sessão falha a execução se algum arquivo real do projeto for alterado.
"""

from __future__ import annotations

import hashlib
import json
import socket
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sonoff  # noqa: E402

from simuladores import (SENHA_TESTE, SSID_TESTE, NaoSonoffSimulado, SonoffApSimulado,  # noqa: E402,F401
                         SonoffDiySimulado)
ARQUIVOS_REAIS = ("mysonoff.md", ".env", "data/sonoff_mini_dispositivos.json", "data/sonoff_ap_pagina.html",
                  "frontend/data/sonoff_mini_dispositivos.json", "frontend/data/sonoff_ap_pagina.html")


# ------------------------------------------------------------------ trava de integridade

def _impressao(caminho: Path):
    return hashlib.sha256(caminho.read_bytes()).hexdigest() if caminho.exists() else None


@pytest.fixture(scope="session", autouse=True)
def arquivos_reais_intactos():
    """Falha a sessão se algum teste mexer nos arquivos reais do projeto."""
    antes = {nome: _impressao(RAIZ / nome) for nome in ARQUIVOS_REAIS}
    yield
    depois = {nome: _impressao(RAIZ / nome) for nome in ARQUIVOS_REAIS}
    alterados = [nome for nome in ARQUIVOS_REAIS if antes[nome] != depois[nome]]
    assert not alterados, f"os testes alteraram arquivos reais: {alterados}"


# ------------------------------------------------------------------ isolamento por teste

class Bloqueado(AssertionError):
    pass


@pytest.fixture(autouse=True)
def isolado(tmp_path, monkeypatch):
    """Redireciona arquivos para tmp_path e bloqueia efeitos fora do teste."""
    monkeypatch.setattr(sonoff, "ARQUIVO_DADOS", tmp_path / "dispositivos.json")
    monkeypatch.setattr(sonoff, "ARQUIVO_MYSONOFF", tmp_path / "mysonoff.md")
    monkeypatch.setattr(sonoff, "ARQUIVO_PAGINA_AP", tmp_path / "pagina_ap.html")
    monkeypatch.setattr(sonoff, "ARQUIVO_ENV", tmp_path / ".env")
    monkeypatch.setattr(sonoff, "ssid_atual", lambda: None)

    def subprocess_bloqueado(cmd, *a, **k):
        raise Bloqueado(f"teste tentou executar comando do sistema: {cmd[:2]}")

    monkeypatch.setattr(sonoff.subprocess, "run", subprocess_bloqueado)
    return tmp_path


@pytest.fixture
def navegador(monkeypatch):
    """Registra as URLs que o script tentaria abrir no navegador (nada é aberto)."""
    abertas: list[str] = []
    acoes: list = []

    def abrir(url):
        abertas.append(url)
        for acao in acoes:
            acao(url)
        return True

    monkeypatch.setattr(sonoff.webbrowser, "open", abrir)
    abrir.abertas, abrir.acoes = abertas, acoes
    return abrir


@pytest.fixture
def rapido(monkeypatch):
    """Encurta as esperas do script para os testes não demorarem, nem quando falham:
    time.sleep vira no máximo 20 ms e a espera pela saída do modo AP, no máximo 3 s."""
    original = time.sleep
    monkeypatch.setattr(sonoff.time, "sleep", lambda s: original(min(s, 0.02)))
    aguardar = sonoff.aguardar_saida_ap
    monkeypatch.setattr(sonoff, "aguardar_saida_ap", lambda ip, limite=45: aguardar(ip, limite=min(limite, 3)))


@pytest.fixture
def env(isolado):
    """Cria um .env de teste e devolve o caminho."""
    caminho = isolado / ".env"
    caminho.write_text(f'rede_wifi2={SSID_TESTE}\npwd2_wifi2="{SENHA_TESTE}"\n', encoding="utf-8")
    return caminho


@pytest.fixture
def fabrica_diy():
    criados = []

    def criar(**k):
        sim = SonoffDiySimulado(**k)
        criados.append(sim)
        return sim

    yield criar
    for sim in criados:
        sim.servidor.parar()


@pytest.fixture
def fabrica_ap(monkeypatch):
    """Cria um Sonoff em modo AP simulado e aponta sonoff.PORTA_AP para ele."""
    criados = []

    def criar(**k):
        sim = SonoffApSimulado(**k)
        monkeypatch.setattr(sonoff, "PORTA_AP", sim.porta)
        criados.append(sim)
        return sim

    yield criar
    for sim in criados:
        sim.servidor.parar()


@pytest.fixture
def nao_sonoff():
    sim = NaoSonoffSimulado()
    yield sim
    sim.servidor.parar()


@pytest.fixture
def porta_fechada():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta
