"""Configuração pelo modo AP (rede ITEAD-...): página real em gzip com /ap_diy, formulário,
formato desconhecido (navegador) e a garantia de não acionar o defeito do /device."""

import pytest

import sonoff
from auxiliares import SENHA_TESTE, SSID_TESTE, opcoes


def configurar(**k):
    return sonoff.configurar_ap(opcoes(deviceid="1000abcdef", **k), interativo=False,
                                ssid=SSID_TESTE, senha=SENHA_TESTE)


# ------------------------------------------------------------------ peças

def test_descompactar_gzip_e_texto_puro():
    import gzip

    assert sonoff._descompactar(gzip.compress(b"<html>oi</html>")) == b"<html>oi</html>"
    assert sonoff._descompactar(b"<html>oi</html>") == b"<html>oi</html>"
    assert sonoff._descompactar(b"\x1f\x8bquebrado") == b"\x1f\x8bquebrado"   # gzip inválido: devolve como veio


def test_url_ap_omite_a_porta_80(monkeypatch):
    monkeypatch.setattr(sonoff, "PORTA_AP", 80)
    assert sonoff.url_ap("10.10.7.1", "/ap_diy") == "http://10.10.7.1/ap_diy"
    monkeypatch.setattr(sonoff, "PORTA_AP", 8080)
    assert sonoff.url_ap("10.10.7.1") == "http://10.10.7.1:8080/"


def test_sonda_reconhece_a_pagina_real_compactada(fabrica_ap):
    ap = fabrica_ap(modo="diy")
    situacao, html = sonoff.sonda_ap("127.0.0.1")
    assert situacao == "sonoff"
    assert b"Welcome to DIY mode" in html                 # já descompactada
    assert len(ap.pedidos) == 1 and ap.pedidos[0].startswith("GET / ")


def test_sonda_usa_cabecalho_de_navegador(fabrica_ap):
    ap = fabrica_ap(modo="diy")
    sonoff.sonda_ap("127.0.0.1")
    assert "Mozilla/5.0" in ap.pedidos[0]


def test_sonda_sem_resposta(monkeypatch, porta_fechada):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    assert sonoff.sonda_ap("127.0.0.1") == ("sem_resposta", b"")


def test_sonda_outro_servidor(monkeypatch, nao_sonoff):
    monkeypatch.setattr(sonoff, "PORTA_AP", nao_sonoff.porta)
    assert sonoff.sonda_ap("127.0.0.1")[0] == "outro"


def test_enviar_ap_diy_sucesso_e_recusa(fabrica_ap):
    ap = fabrica_ap(modo="diy")
    via, devid = sonoff.enviar_ap_diy("127.0.0.1", SSID_TESTE, SENHA_TESTE)
    assert via and devid == "1000abcdef"
    assert ap.recebido == {"ssid": SSID_TESTE, "senha": SENHA_TESTE, "via": "ap_diy"}

    ap2 = fabrica_ap(modo="diy", erro_ap_diy=1)
    via, motivo = sonoff.enviar_ap_diy("127.0.0.1", SSID_TESTE, SENHA_TESTE)
    assert via is None and "recusou" in motivo and ap2.recebido is None


def test_enviar_ap_diy_em_firmware_sem_o_endereco(fabrica_ap):
    fabrica_ap(modo="desconhecido")
    via, motivo = sonoff.enviar_ap_diy("127.0.0.1", SSID_TESTE, SENHA_TESTE)
    assert via is None and "/ap_diy" in motivo


# ------------------------------------------------------------------ fluxo completo

def test_configura_o_formato_real_automaticamente(fabrica_ap, rapido):
    ap = fabrica_ap(modo="diy")
    assert configurar() == "ok"
    assert ap.recebido == {"ssid": SSID_TESTE, "senha": SENHA_TESTE, "via": "ap_diy"}
    registro = sonoff.carregar_dados()["dispositivos"]["1000abcdef"]
    assert registro["rede"] == SSID_TESTE and "ap_diy" in registro["metodo_configuracao"]


def test_configura_pagina_com_formulario(fabrica_ap, rapido):
    ap = fabrica_ap(modo="form")
    assert configurar() == "ok"
    assert ap.recebido["ssid"] == SSID_TESTE and ap.recebido["senha"] == SENHA_TESTE
    assert {"extra", "save"} <= set(ap.recebido["campos"])     # campos ocultos e botão preservados


@pytest.mark.parametrize("modo", ["diy", "form"])
def test_faz_so_uma_leitura_e_um_envio_e_nunca_chama_device(fabrica_ap, rapido, modo):
    """O servidor do modo AP é frágil: /device derrubava todas as conexões no aparelho real."""
    ap = fabrica_ap(modo=modo)
    configurar()
    assert not any("/device" in p or p.startswith("RESET") for p in ap.pedidos), ap.pedidos
    assert [p.split(" ")[0] for p in ap.pedidos] == ["GET", "POST"], ap.pedidos


def test_formato_desconhecido_abre_navegador_e_espera_salvar(fabrica_ap, rapido, navegador, isolado):
    ap = fabrica_ap(modo="desconhecido")
    navegador.acoes.append(lambda url: ap.sair_do_ap())       # o "usuário" salva na página
    assert configurar() == "ok"
    assert navegador.abertas == [sonoff.url_ap("127.0.0.1")]
    assert (isolado / "pagina_ap.html").read_bytes().startswith(b"<html>")   # guardada para análise
    assert sonoff.carregar_dados()["dispositivos"]["1000abcdef"]["metodo_configuracao"].startswith("página")


def test_formato_desconhecido_sem_salvar_falha_sem_travar(fabrica_ap, rapido, navegador, monkeypatch):
    fabrica_ap(modo="desconhecido")
    original = sonoff._preencher_no_navegador
    monkeypatch.setattr(sonoff, "_preencher_no_navegador",
                        lambda ip, ssid, devid, limite=300: original(ip, ssid, devid, limite=1))
    assert configurar() == "falhou"


def test_sem_sonoff_em_modo_ap(monkeypatch, porta_fechada, rapido):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    assert configurar() == "falhou"


def test_senha_nao_aparece_na_saida(fabrica_ap, rapido, capsys):
    fabrica_ap(modo="diy")
    configurar()
    assert SENHA_TESTE not in capsys.readouterr().out
