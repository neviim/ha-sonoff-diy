"""Funções auxiliares dos testes do sonoff.py (importáveis sem depender do conftest)."""

from __future__ import annotations

import json
from pathlib import Path

import sonoff
from simuladores import SENHA_TESTE, SSID_TESTE  # noqa: F401  (reexporta para os testes)


def opcoes(**k):
    """Opções do script (o mesmo objeto que main() monta)."""
    from types import SimpleNamespace

    base = dict(deviceid="", rede="127.0.0.1/32", porta=sonoff.PORTA_DIY, sem_mdns=True,
                sem_varredura=False, ip_ap="127.0.0.1")
    base.update(k)
    return SimpleNamespace(**base)


def ler_inventario(caminho: Path) -> dict:
    import re

    texto = caminho.read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\s*\n(.*?)\n?```", texto, re.S).group(1))
