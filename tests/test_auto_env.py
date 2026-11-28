"""Modo automático (comando auto): leitura do .env, validação da rede e fluxo de ponta a ponta."""

import pytest

import sonoff
from auxiliares import SENHA_TESTE, SSID_TESTE, ler_inventario, opcoes


# ------------------------------------------------------------------ .env

def test_carregar_env_formatos_aceitos(isolado):
    arq = isolado / "x.env"
    arq.write_text(
        "# comentário\n"
        "\n"
        "REDE_WIFI2=MinhaRede\n"               # maiúsculas
        "export pwd2_wifi2 = 'com espaço'\n"   # export, espaços e aspas simples
        'outra="a=b"\n'                        # '=' dentro do valor
        "linha sem igual\n",
        encoding="utf-8",
    )
    v = sonoff.carregar_env(arq)
    assert v["rede_wifi2"] == "MinhaRede"
    assert v["pwd2_wifi2"] == "com espaço"
    assert v["outra"] == "a=b"


def test_carregar_env_inexistente(isolado):
    assert sonoff.carregar_env(isolado / "nao_existe.env") is None


@pytest.mark.parametrize("chave_ssid, chave_senha", [("rede_wifi2", "pwd2_wifi2"), ("wifi_ssid", "wifi_senha"),
                                                     ("ssid", "wifi_password")])
def test_wifi_do_env_aceita_nomes_comuns(chave_ssid, chave_senha):
    ssid, senha, devid = sonoff.wifi_do_env({chave_ssid: "R", chave_senha: "S", "sonoff_id": "1000ABCDEF"})
    assert (ssid, senha, devid) == ("R", "S", "1000abcdef")


@pytest.mark.parametrize("ssid, senha, valido, trecho", [
    ("", "12345678", False, "vazio"),
    ("x" * 33, "12345678", False, "32 bytes"),
    ("Casa", "123", True, "8 a 63"),
    ("Casa_5G", "12345678", True, "5 GHz"),
    ("Café", "12345678", True, "acentos"),
    ("Casa", "12345678", True, None),
])
def test_validar_wifi(ssid, senha, valido, trecho):
    avisos, ok = sonoff.validar_wifi(ssid, senha)
    assert ok is valido
    if trecho:
        assert any(trecho in a for a in avisos)
    else:
        assert avisos == []


# ------------------------------------------------------------------ fluxo auto

def test_auto_de_ponta_a_ponta(env, fabrica_ap, fabrica_diy, rapido, capsys, isolado):
    ap = fabrica_ap(modo="diy")
    diy = fabrica_diy(deviceid="1000abcdef")              # o aparelho "depois" de entrar na rede
    opc = opcoes(deviceid="1000abcdef", porta=diy.porta)

    assert sonoff.fluxo_auto(opc, env, espera=5) == 0
    saida = capsys.readouterr().out
    assert ap.recebido["ssid"] == SSID_TESTE and ap.recebido["senha"] == SENHA_TESTE
    assert "pronto" in saida and SENHA_TESTE not in saida

    item = ler_inventario(isolado / "mysonoff.md")["dispositivos"][0]
    assert item["id"] == "1000abcdef" and item["rede"]["porta_api"] == diy.porta
    assert "ap_diy" in item["configuracao"]["metodo"]
    for arquivo in isolado.iterdir():                      # a senha não fica em lugar nenhum
        if arquivo.name != ".env" and arquivo.is_file():
            assert SENHA_TESTE not in arquivo.read_text(errors="ignore"), arquivo.name


def test_auto_sem_env(isolado, rapido, capsys):
    assert sonoff.fluxo_auto(opcoes(), isolado / "nao_existe.env", espera=1) == 1
    assert "não encontrei" in capsys.readouterr().out


def test_auto_env_sem_as_chaves(isolado, rapido, capsys):
    arq = isolado / ".env"
    arq.write_text("OUTRA=1\n")
    assert sonoff.fluxo_auto(opcoes(), arq, espera=1) == 1
    assert "rede_wifi2" in capsys.readouterr().out          # lista as chaves aceitas


def test_auto_sonoff_nao_aparece(env, monkeypatch, porta_fechada, rapido, capsys):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    assert sonoff.fluxo_auto(opcoes(), env, espera=1) == 1
    assert "não apareceu em modo AP" in capsys.readouterr().out


def test_auto_enquanto_espera_so_testa_a_porta(env, fabrica_ap, fabrica_diy, rapido):
    """A espera não pode fazer pedidos HTTP (cada um arrisca travar o servidor do modo AP)."""
    ap = fabrica_ap(modo="diy")
    diy = fabrica_diy()
    sonoff.fluxo_auto(opcoes(deviceid="1000abcdef", porta=diy.porta), env, espera=5)
    assert sum(p.startswith("GET") for p in ap.pedidos) == 1
