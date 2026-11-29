"""Estrutura do repositório: formato aceito pelo HACS, arquivos gerados fora da raiz e .gitignore seguro.

Só lê arquivos; não altera nada.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import sonoff

RAIZ = Path(__file__).resolve().parents[1]
_executar = subprocess.run          # guardado antes da trava dos testes, que bloqueia subprocess.run
INTEGRACAO = RAIZ / "custom_components" / "sonoff_diy"
REPOSITORIO = "https://github.com/neviim/ha-sonoff-diy"


# ------------------------------------------------------------------ HACS

def test_hacs_json_na_raiz():
    dados = json.loads((RAIZ / "hacs.json").read_text(encoding="utf-8"))
    assert dados["name"]
    assert re.fullmatch(r"\d{4}\.\d+\.\d+", dados["homeassistant"])
    assert not dados.get("content_in_root"), "a integração fica em custom_components/, não na raiz"


def test_uma_unica_integracao_em_custom_components():
    pastas = [p.name for p in (RAIZ / "custom_components").iterdir() if p.is_dir() and p.name != "__pycache__"]
    assert pastas == ["sonoff_diy"]


def test_manifest_valido_para_hacs_e_hassfest():
    m = json.loads((INTEGRACAO / "manifest.json").read_text(encoding="utf-8"))
    for chave in ("domain", "name", "version", "documentation", "issue_tracker", "codeowners", "iot_class"):
        assert m.get(chave), chave
    assert m["domain"] == INTEGRACAO.name
    assert list(m)[:2] == ["domain", "name"] and list(m)[2:] == sorted(list(m)[2:]), "ordem exigida pelo hassfest"
    assert m["documentation"] == REPOSITORIO and m["issue_tracker"] == REPOSITORIO + "/issues"
    assert "OWNER" not in json.dumps(m)
    assert re.fullmatch(r"\d+\.\d+\.\d+", m["version"])
    assert all(c.startswith("@") for c in m["codeowners"])


def test_arquivos_da_integracao():
    for nome in ("__init__.py", "config_flow.py", "const.py", "strings.json", "translations/en.json",
                 "translations/pt-BR.json"):
        assert (INTEGRACAO / nome).is_file(), nome
    for arq in [INTEGRACAO / "strings.json", *(INTEGRACAO / "translations").glob("*.json")]:
        json.loads(arq.read_text(encoding="utf-8"))
    const = (INTEGRACAO / "const.py").read_text(encoding="utf-8")
    assert re.search(r'DOMAIN\s*=\s*"sonoff_diy"', const)


def test_pasta_antiga_removida():
    assert not (RAIZ / "ha-sonoff-diy" / "custom_components").exists()


# ------------------------------------------------------------------ arquivos gerados

def test_script_grava_em_data():
    assert sonoff.PASTA_DADOS == RAIZ / "data"
    assert not (RAIZ / "sonoff_mini_dispositivos.json").exists()
    assert not (RAIZ / "sonoff_ap_pagina.html").exists()


def test_salvar_cria_a_pasta_de_dados(isolado, monkeypatch):
    destino = isolado / "nova" / "sub" / "dispositivos.json"
    monkeypatch.setattr(sonoff, "ARQUIVO_DADOS", destino)
    sonoff.salvar_dispositivo("1000abcdef", ip="127.0.0.1")
    assert json.loads(destino.read_text())["dispositivos"]["1000abcdef"]["ip"] == "127.0.0.1"


def test_pagina_ap_cria_a_pasta_de_dados(isolado, monkeypatch):
    destino = isolado / "nova" / "pagina.html"
    monkeypatch.setattr(sonoff, "ARQUIVO_PAGINA_AP", destino)
    assert sonoff.guardar_pagina_ap(b"<html>") == destino and destino.read_bytes() == b"<html>"


# ------------------------------------------------------------------ .gitignore

PROTEGIDOS = [".env", ".env.local", "mysonoff.md", "plan/notas.md", "data/sonoff_mini_dispositivos.json",
              "data/sonoff_ap_pagina.html", "frontend/data/sonoff.db", "frontend/data/studio.log",
              "frontend/data/studio.pid", "frontend/data/sonoff_mini_dispositivos.json", "frontend/data/home_assistant.json",
              "sonoff_mini_dispositivos.json", ".venv/bin/python", ".venv-ha/bin/python",
              "tests/__pycache__/x.pyc", ".claude/settings.local.json", ".DS_Store",
              "matter/.env", "matter/data/credenciais.json"]
PUBLICOS = ["sonoff.py", "hacs.json", "README.md", ".env.exemplo", ".gitignore",
            "custom_components/sonoff_diy/manifest.json", "custom_components/sonoff_diy/__init__.py",
            "frontend/server.py", "frontend/firmware_referencia.json", "frontend/studio.sh",
            "tests/conftest.py", "tests_ha/test_sonoff_diy.py", "requirements-ha-test.txt",
            ".github/workflows/validar.yml", "docs/home-assistant.md", "scripts/testar.sh",
            "matter/docker-compose.yml", "matter/.env.exemplo", "matter/README.md", "matter/tests/test_matter.py"]


@pytest.fixture(scope="module")
def ignorado():
    if not shutil.which("git") or not (RAIZ / ".git").exists():
        pytest.skip("repositório git ainda não iniciado")

    def checar(caminho):
        r = _executar(["git", "-C", str(RAIZ), "check-ignore", "-q", "--no-index", caminho])
        return r.returncode == 0
    return checar


@pytest.mark.parametrize("caminho", PROTEGIDOS)
def test_gitignore_protege(ignorado, caminho):
    assert ignorado(caminho), f"{caminho} iria para o GitHub"


@pytest.mark.parametrize("caminho", PUBLICOS)
def test_gitignore_nao_esconde_o_projeto(ignorado, caminho):
    assert not ignorado(caminho), f"{caminho} ficaria fora do repositório"


def test_exemplo_de_env_sem_segredo():
    texto = (RAIZ / ".env.exemplo").read_text(encoding="utf-8")
    valores = dict(l.split("=", 1) for l in texto.splitlines() if "=" in l and not l.startswith("#"))
    assert set(valores) >= {sonoff.CHAVES_SSID[0], sonoff.CHAVES_SENHA[0]}
    real = sonoff.carregar_env(RAIZ / ".env") or {}
    vazados = [chave for chave, valor in real.items() if valor and len(valor) > 3 and valor in texto]
    assert not vazados, "o .env.exemplo não pode conter valores do .env real"   # mostra só as chaves


# ------------------------------------------------------------------ ícone (marca)

def _png(caminho):
    """(largura, altura, tipo de cor) lidos do cabeçalho PNG."""
    import struct
    dados = caminho.read_bytes()[:33]
    assert dados[:8] == b"\x89PNG\r\n\x1a\n", f"{caminho.name} não é PNG"
    largura, altura = struct.unpack(">II", dados[16:24])
    return largura, altura, dados[25]


@pytest.mark.parametrize("nome,tamanho", [("icon.png", 256), ("icon@2x.png", 512)])
def test_icone_da_integracao(nome, tamanho):
    """O Home Assistant lê custom_components/<domínio>/brand/: PNG quadrado com transparência (RGBA)."""
    largura, altura, cor = _png(INTEGRACAO / "brand" / nome)
    assert (largura, altura) == (tamanho, tamanho)
    assert cor == 6, "precisa de canal alfa (fundo transparente)"


def test_icone_no_projeto():
    assert (RAIZ / "docs" / "marca" / "icone.svg").is_file()
    assert _png(RAIZ / "docs" / "marca" / "icone.png")[:2] == (512, 512)
    assert (RAIZ / "frontend" / "static" / "img" / "icone.svg").read_bytes() == (RAIZ / "docs" / "marca" / "icone.svg").read_bytes()
