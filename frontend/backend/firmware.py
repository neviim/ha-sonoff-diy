"""Situação do firmware de cada aparelho.

A SONOFF não oferece consulta local de "versão mais nova". A referência de cada modelo é a MAIOR entre:
  - a versão do arquivo frontend/firmware_referencia.json (editável à mão);
  - a maior versão já vista nos aparelhos cadastrados do mesmo modelo.
Assim, quando um aparelho atualizado aparece, os outros do mesmo modelo passam a ser marcados sozinhos.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ARQUIVO_REFERENCIA = Path(__file__).resolve().parents[1] / "firmware_referencia.json"


def versao(texto) -> tuple[int, ...] | None:
    """'3.5.0' -> (3, 5, 0). None se não parecer versão."""
    partes = re.findall(r"\d+", str(texto or ""))
    if not partes or not re.match(r"^\s*v?\d+(\.\d+)*\s*$", str(texto)):
        return None
    t = [int(p) for p in partes]
    while len(t) > 1 and t[-1] == 0:      # 3.8 == 3.8.0
        t.pop()
    return tuple(t)


def carregar_referencia(caminho: Path | None = None) -> dict:
    try:
        dados = json.loads(Path(caminho or ARQUIVO_REFERENCIA).read_text(encoding="utf-8"))
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def avaliar(dispositivos: list[dict], referencia: dict) -> dict[str, dict]:
    """Devolve {id: situação} para cada aparelho da lista."""
    modelos = referencia.get("modelos") or {}
    maior: dict[str, tuple[tuple[int, ...], str, str]] = {}
    for modelo, item in modelos.items():
        v = versao((item or {}).get("referencia"))
        if v:
            maior[modelo] = (v, item["referencia"], "tabela")
    for d in dispositivos:
        v = versao(d.get("firmware"))
        if v and d.get("modelo") and (d["modelo"] not in maior or v > maior[d["modelo"]][0]):
            maior[d["modelo"]] = (v, d["firmware"], d["id"])

    saida = {}
    for d in dispositivos:
        atual = versao(d.get("firmware"))
        ref = maior.get(d.get("modelo"))
        if not atual or not ref:
            situacao = "desconhecido"
        elif atual < ref[0]:
            situacao = "desatualizado"
        else:
            situacao = "atual"
        saida[d["id"]] = {
            "situacao": situacao,
            "atual": d.get("firmware"),
            "referencia": ref[1] if ref else None,
            "origem": (None if not ref else "tabela de referência" if ref[2] == "tabela"
                       else f"aparelho {ref[2]}"),
            "data_base": referencia.get("data_base"),
            "exige_id": bool(atual and atual >= (3, 7, 6)),
        }
    return saida
