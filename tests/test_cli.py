"""Linha de comando (main): os comandos de uso diário e seus códigos de saída."""

import json

import pytest

import sonoff
from auxiliares import ler_inventario


def rodar(*args):
    return sonoff.main([str(a) for a in args])


def test_ajuda_lista_os_comandos(capsys):
    with pytest.raises(SystemExit) as e:
        rodar("--help")
    assert e.value.code == 0
    saida = capsys.readouterr().out
    for comando in ("configurar", "auto", "procurar", "info", "ligar", "desligar", "alternar",
                    "wifi", "inicial", "diagnostico", "instrucoes"):
        assert comando in saida


def test_instrucoes(capsys):
    assert rodar("instrucoes") == 0
    assert "MODO AP" in capsys.readouterr().out


def test_info_mostra_dados_e_json(fabrica_diy, capsys):
    sim = fabrica_diy()
    assert rodar("--porta", sim.porta, "--id", sim.deviceid, "info", "127.0.0.1") == 0
    saida = capsys.readouterr().out
    assert "DESLIGADO" in saida
    assert json.loads(saida[saida.index("{"):])["deviceid"] == sim.deviceid


@pytest.mark.parametrize("modelo", ["r2", "r3"])
def test_ligar_desligar_alternar(fabrica_diy, capsys, modelo):
    sim = fabrica_diy(modelo=modelo)
    estado = (lambda: sim.estado["switch"]) if modelo == "r2" else (lambda: sim.estado["switches"][0]["switch"])
    assert rodar("--porta", sim.porta, "--id", sim.deviceid, "ligar", "127.0.0.1") == 0
    assert estado() == "on"
    assert rodar("--porta", sim.porta, "desligar", "127.0.0.1") == 0          # ID lembrado
    assert estado() == "off"
    assert rodar("--porta", sim.porta, "alternar", "127.0.0.1") == 0
    assert estado() == "on"
    assert "LIGADO" in capsys.readouterr().out


def test_inicial(fabrica_diy):
    sim = fabrica_diy()
    assert rodar("--porta", sim.porta, "--id", sim.deviceid, "inicial", "127.0.0.1", "stay") == 0
    assert sim.estado["startup"] == "stay"


def test_inicial_valor_invalido(fabrica_diy):
    with pytest.raises(SystemExit):
        rodar("inicial", "127.0.0.1", "talvez")


def test_comando_sem_resposta_sai_com_1(porta_fechada, capsys):
    assert rodar("--porta", porta_fechada, "ligar", "127.0.0.1") == 1
    assert "sem resposta" in capsys.readouterr().out


def test_procurar_encontra_e_atualiza_inventario(fabrica_diy, capsys, isolado):
    sim = fabrica_diy()
    sonoff.salvar_dispositivo(sim.deviceid, ip="127.0.0.1")   # ID conhecido (firmware exige)
    assert rodar("--porta", sim.porta, "--rede", "127.0.0.1/32", "--sem-mdns", "procurar") == 0
    assert sim.deviceid in capsys.readouterr().out
    assert ler_inventario(isolado / "mysonoff.md")["dispositivos"][0]["id"] == sim.deviceid


def test_procurar_sem_aparelhos_sai_com_1(porta_fechada, capsys):
    assert rodar("--porta", porta_fechada, "--rede", "127.0.0.1/32", "--sem-mdns", "procurar") == 1
    assert "nenhum Sonoff" in capsys.readouterr().out


def test_ligar_atualiza_o_estado_no_inventario(fabrica_diy, isolado):
    sim = fabrica_diy()
    rodar("--porta", sim.porta, "--id", sim.deviceid, "ligar", "127.0.0.1")
    assert ler_inventario(isolado / "mysonoff.md")["dispositivos"][0]["rele"]["estado_na_leitura"] == "on"


def test_auto_pela_linha_de_comando(env, fabrica_ap, fabrica_diy, rapido):
    ap = fabrica_ap(modo="diy")
    diy = fabrica_diy()
    codigo = rodar("auto", "--id", diy.deviceid, "--ip-ap", "127.0.0.1", "--porta", diy.porta,
                   "--rede", "127.0.0.1/32", "--sem-mdns", "--env", env, "--espera", 5)
    assert codigo == 0 and ap.recebido is not None
