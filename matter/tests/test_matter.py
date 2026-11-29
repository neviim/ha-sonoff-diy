"""Módulo Matter (ponte para Alexa e Google Home): arquivos de instalação seguros e completos.

Só lê arquivos; não sobe contêiner nem acessa a rede.
"""

import re
from pathlib import Path

PASTA = Path(__file__).resolve().parents[1]


def test_arquivos_do_modulo():
    for nome in ("README.md", "docker-compose.yml", ".env.exemplo"):
        assert (PASTA / nome).is_file(), nome


def test_compose_seguro_e_limitado():
    texto = (PASTA / "docker-compose.yml").read_text(encoding="utf-8")
    imagem = re.search(r"^\s*image:\s*(\S+)", texto, re.M).group(1)
    # versão fixa + digest: a imagem nunca muda por baixo
    assert re.fullmatch(r"ghcr\.io/riddix/home-assistant-matter-hub:\d+\.\d+\.\d+@sha256:[0-9a-f]{64}", imagem)
    for trecho in ("network_mode: host", "env_file: .env", "mem_limit:", "memswap_limit:", "--max-old-space-size=",
                   "max-size:", "restart: unless-stopped", "no-new-privileges:true", "./data:/data"):
        assert trecho in texto, trecho
    assert "HAMH_HOME_ASSISTANT_ACCESS_TOKEN" not in texto       # o token fica só no .env do servidor
    assert "HAMH_HTTP_AUTH_PASSWORD" not in texto


def test_limite_de_memoria_comporta_a_ponte():
    """Node + matter.js usam ~200-300 MB e o heap mínimo é 256 MB: o teto precisa ficar acima disso."""
    texto = (PASTA / "docker-compose.yml").read_text(encoding="utf-8")
    teto = int(re.search(r"mem_limit:\s*(\d+)m", texto).group(1))
    heap = int(re.search(r"--max-old-space-size=(\d+)", texto).group(1))
    assert 256 <= heap < teto <= 1024


def test_exemplo_de_env_sem_segredo():
    texto = (PASTA / ".env.exemplo").read_text(encoding="utf-8")
    valores = dict(l.split("=", 1) for l in texto.splitlines() if "=" in l and not l.startswith("#"))
    assert set(valores) == {"HAMH_HOME_ASSISTANT_URL", "HAMH_HOME_ASSISTANT_ACCESS_TOKEN",
                            "HAMH_HTTP_AUTH_USERNAME", "HAMH_HTTP_AUTH_PASSWORD"}
    assert valores["HAMH_HOME_ASSISTANT_ACCESS_TOKEN"] == "cole-o-token-aqui"
    assert valores["HAMH_HTTP_AUTH_PASSWORD"].startswith("troque")


def test_guia_aponta_para_os_arquivos_certos():
    guia = (PASTA / "README.md").read_text(encoding="utf-8")
    assert "docker-compose.yml" in guia and ".env.exemplo" in guia
    assert "docs/matter" not in guia                              # caminho antigo
    assert "5540" in guia and "chmod 600 .env" in guia
