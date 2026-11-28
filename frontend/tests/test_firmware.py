"""Situação do firmware: comparação de versões, referência por modelo e destaque na API."""

import json

import pytest

from backend import firmware

MODELO = "MINI / MINIR2 (diy_plug)"


def tabela(caminho, referencia="3.8.0", modelo=MODELO):
    caminho.write_text(json.dumps({"data_base": "28/11/2026", "modelos": {modelo: {"referencia": referencia}}}))
    return caminho


@pytest.mark.parametrize("texto,esperado", [
    ("3.5.0", (3, 5)), ("3.8.0", (3, 8)), ("3.8", (3, 8)), ("3.7.10", (3, 7, 10)), ("v3.6.1", (3, 6, 1)),
    (None, None), ("", None), ("abc", None), ("3.5.0-beta", None),
])
def test_versao(texto, esperado):
    assert firmware.versao(texto) == esperado


def test_ordem_numerica_e_nao_alfabetica():
    assert firmware.versao("3.7.10") > firmware.versao("3.7.9")
    assert firmware.versao("3.8") == firmware.versao("3.8.0")


def test_avaliar_pela_tabela(tmp_path):
    ref = firmware.carregar_referencia(tabela(tmp_path / "r.json"))
    r = firmware.avaliar([{"id": "a", "modelo": MODELO, "firmware": "3.5.0"},
                          {"id": "b", "modelo": MODELO, "firmware": "3.8.0"},
                          {"id": "c", "modelo": "outro", "firmware": "1.0"},
                          {"id": "d", "modelo": MODELO, "firmware": None}], ref)
    assert r["a"]["situacao"] == "desatualizado" and r["a"]["referencia"] == "3.8.0"
    assert r["b"]["situacao"] == "atual"
    assert r["c"]["situacao"] == "atual"            # único do modelo: ele mesmo é a referência
    assert r["d"]["situacao"] == "desconhecido"
    assert r["a"]["exige_id"] is False and r["b"]["exige_id"] is True


def test_aparelho_mais_novo_vira_referencia(tmp_path):
    ref = firmware.carregar_referencia(tabela(tmp_path / "r.json", referencia="3.6.0"))
    r = firmware.avaliar([{"id": "a", "modelo": MODELO, "firmware": "3.6.0"},
                          {"id": "b", "modelo": MODELO, "firmware": "3.9.1"}], ref)
    assert r["a"]["situacao"] == "desatualizado"
    assert r["a"]["referencia"] == "3.9.1" and r["a"]["origem"] == "aparelho b"


def test_tabela_ausente_ou_invalida(tmp_path):
    assert firmware.carregar_referencia(tmp_path / "nao_existe.json") == {}
    (tmp_path / "ruim.json").write_text("{")
    assert firmware.carregar_referencia(tmp_path / "ruim.json") == {}
    r = firmware.avaliar([{"id": "a", "modelo": MODELO, "firmware": "3.5.0"}], {})
    assert r["a"]["situacao"] == "atual"


def test_tabela_do_projeto_e_valida():
    ref = firmware.carregar_referencia()
    assert ref.get("data_base") and ref.get("fonte")
    for modelo, item in ref["modelos"].items():
        assert item["referencia"] is None or firmware.versao(item["referencia"]), modelo


# ------------------------------------------------------------------ pela API

def test_api_destaca_firmware_desatualizado(servidor, sims, tmp_path):
    sim = sims.diy()                                       # simulador responde fwVersion 3.5.0
    c = servidor(firmware_referencia=tabela(tmp_path / "r.json"))
    status, d, _ = c.post("/api/dispositivos", {"ip": "127.0.0.1", "porta": sim.porta, "id": sim.deviceid})
    assert status == 200
    assert d["firmware_info"]["situacao"] == "desatualizado"
    assert d["firmware_info"]["atual"] == "3.5.0" and d["firmware_info"]["referencia"] == "3.8.0"
    _, lista, _ = c.get("/api/dispositivos")
    assert lista["dispositivos"][0]["firmware_info"]["situacao"] == "desatualizado"
    _, e, _ = c.get("/api/estado")
    assert e["dispositivos"]["firmware_desatualizado"] == 1


def test_api_registra_quando_o_firmware_muda(servidor, sims, tmp_path):
    sim = sims.diy()
    c = servidor(firmware_referencia=tabela(tmp_path / "r.json"))
    c.post("/api/dispositivos", {"ip": "127.0.0.1", "porta": sim.porta, "id": sim.deviceid})
    sim.estado["fwVersion"] = "3.8.0"                      # "atualizado pelo eWeLink"
    status, d, _ = c.post(f"/api/dispositivos/{sim.deviceid}/atualizar", {})
    assert status == 200
    assert d["firmware_info"]["situacao"] == "atual"
    assert any(ev["tipo"] == "firmware" and "3.5.0 para 3.8.0" in ev["mensagem"] for ev in d["eventos"])
    _, e, _ = c.get("/api/estado")
    assert e["dispositivos"]["firmware_desatualizado"] == 0


def test_monitor_tambem_registra_a_mudanca(servidor, sims, tmp_path):
    sim = sims.diy()
    c = servidor(firmware_referencia=tabela(tmp_path / "r.json"))
    c.post("/api/dispositivos", {"ip": "127.0.0.1", "porta": sim.porta, "id": sim.deviceid})
    sim.estado["fwVersion"] = "3.8.0"
    c.app.servicos.ler_todos()
    _, d, _ = c.get(f"/api/dispositivos/{sim.deviceid}")
    assert d["firmware"] == "3.8.0"
    assert any(ev["tipo"] == "firmware" for ev in d["eventos"])
