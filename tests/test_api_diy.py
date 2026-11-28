"""API local do modo DIY: leitura, comandos, ID exigido e erros."""

import pytest

import sonoff
from auxiliares import SSID_TESTE


def cliente(sim, deviceid=None):
    return sonoff.SonoffDIY("127.0.0.1", sim.porta, sim.deviceid if deviceid is None else deviceid)


# ------------------------------------------------------------------ leitura

@pytest.mark.parametrize("modelo, esperado", [("r2", "MINI / MINIR2 (diy_plug)"),
                                              ("r3", "MINIR3 (protocolo multicanal)")])
def test_info_interpreta_os_dois_formatos(fabrica_diy, modelo, esperado):
    sim = fabrica_diy(modelo=modelo)
    s = cliente(sim)
    s.obter_info()
    assert s.modelo() == esperado
    assert s.multicanal is (modelo == "r3")
    assert s.estado() == "off" and s.estado_inicial() == "off"
    assert s.sinal() == -55
    assert s.info["ssid"] == SSID_TESTE


def test_firmware_antigo_devolve_data_como_texto(fabrica_diy):
    """O firmware 3.3.0 manda "data" como texto JSON."""
    sim = fabrica_diy(data_como_texto=True)
    s = cliente(sim)
    s.obter_info()
    assert s.estado() == "off" and s.deviceid == sim.deviceid


def test_id_do_aparelho_e_normalizado_em_minusculas(fabrica_diy):
    sim = fabrica_diy()
    s = cliente(sim, deviceid=sim.deviceid.upper())
    s.obter_info()
    assert s.deviceid == sim.deviceid


# ------------------------------------------------------------------ comandos

def test_ligar_desligar_minir2(fabrica_diy):
    sim = fabrica_diy(modelo="r2")
    s = cliente(sim)
    s.obter_info()
    s.definir(True)
    assert sim.estado["switch"] == "on" and sim.chamadas[-1][0] == "switch"
    s.definir(False)
    assert sim.estado["switch"] == "off"


def test_ligar_desligar_minir3_usa_canal_0(fabrica_diy):
    sim = fabrica_diy(modelo="r3")
    s = cliente(sim)
    s.obter_info()
    s.definir(True)
    assert sim.chamadas[-1][0] == "switches"
    assert [c["switch"] for c in sim.estado["switches"]] == ["on", "off", "off", "off"]


def test_alternar_inverte_o_estado(fabrica_diy):
    sim = fabrica_diy()
    s = cliente(sim)
    s.alternar()
    assert sim.estado["switch"] == "on"
    s.alternar()
    assert sim.estado["switch"] == "off"


def test_estado_inicial_minir2(fabrica_diy):
    sim = fabrica_diy(modelo="r2")
    s = cliente(sim)
    s.obter_info()
    s.definir_estado_inicial("stay")
    assert sim.estado["startup"] == "stay"


def test_estado_inicial_minir3_preserva_os_outros_canais(fabrica_diy):
    sim = fabrica_diy(modelo="r3")
    sim.estado["configure"][2]["startup"] = "on"        # canal 2 já configurado
    s = cliente(sim)
    s.obter_info()
    s.definir_estado_inicial("stay")
    assert [c["startup"] for c in sim.estado["configure"]] == ["stay", "off", "on", "off"]


def test_estado_inicial_invalido_e_recusado(fabrica_diy):
    s = cliente(fabrica_diy())
    with pytest.raises(ValueError):
        s.definir_estado_inicial("talvez")


def test_respeita_intervalo_minimo_entre_chamadas(fabrica_diy):
    """O aparelho pede pelo menos 200 ms entre chamadas."""
    sim = fabrica_diy()
    s = cliente(sim)
    s.obter_info()
    s.definir(True)
    s.definir(False)
    tempos = [t for _, _, t in sim.chamadas]
    assert all(b - a >= 0.2 for a, b in zip(tempos, tempos[1:]))


def test_trocar_wifi(fabrica_diy, porta_fechada):
    sim = fabrica_diy()
    assert cliente(sim).trocar_wifi("OutraRede", "x" * 10) is True
    assert sim.estado["ssid"] == "OutraRede"
    # sem resposta: o aparelho pode reiniciar antes de responder -> False, sem exceção
    assert sonoff.SonoffDIY("127.0.0.1", porta_fechada, "1000abcdef").trocar_wifi("R", "x" * 10) is False


# ------------------------------------------------------------------ erros

def test_sem_resposta(porta_fechada):
    with pytest.raises(sonoff.ErroSonoff) as e:
        sonoff.SonoffDIY("127.0.0.1", porta_fechada, "x").obter_info()
    assert e.value.sem_resposta and not e.value.parece_sonoff


def test_servidor_que_nao_e_sonoff(nao_sonoff):
    with pytest.raises(sonoff.ErroSonoff) as e:
        sonoff.SonoffDIY("127.0.0.1", nao_sonoff.porta, "x").obter_info()
    assert not e.value.parece_sonoff and not e.value.sem_resposta


def test_modo_ewelink_erro_401(fabrica_diy):
    sim = fabrica_diy(erro=401)
    with pytest.raises(sonoff.ErroSonoff) as e:
        cliente(sim).obter_info()
    assert e.value.codigo == 401 and "eWeLink" in str(e.value)


def test_id_errado_erro_404(fabrica_diy):
    sim = fabrica_diy(exige_id=True)
    with pytest.raises(sonoff.ErroSonoff) as e:
        cliente(sim, deviceid="").obter_info()
    assert e.value.codigo == 404


# ------------------------------------------------------------------ conectar() e IDs conhecidos

def test_conectar_sem_id_em_firmware_que_exige_explica_o_problema(fabrica_diy):
    sim = fabrica_diy(exige_id=True)
    with pytest.raises(sonoff.ErroSonoff) as e:
        sonoff.conectar("127.0.0.1", sim.porta)
    assert "--id" in str(e.value)


def test_conectar_lembra_o_id_depois_do_primeiro_uso(fabrica_diy):
    sim = fabrica_diy(exige_id=True)
    s = sonoff.conectar("127.0.0.1", sim.porta, sim.deviceid)
    assert s.deviceid == sim.deviceid
    registro = sonoff.carregar_dados()["dispositivos"][sim.deviceid]
    assert registro["ip"] == "127.0.0.1" and registro["porta"] == sim.porta
    # da segunda vez, sem informar o ID
    assert sonoff.conectar("127.0.0.1", sim.porta).deviceid == sim.deviceid


def test_conectar_firmware_sem_exigencia_descobre_o_id(fabrica_diy):
    sim = fabrica_diy(exige_id=False)
    assert sonoff.conectar("127.0.0.1", sim.porta).deviceid == sim.deviceid


def test_registro_local_nunca_guarda_senha(fabrica_diy, isolado):
    sim = fabrica_diy()
    sonoff.conectar("127.0.0.1", sim.porta, sim.deviceid)
    texto = (isolado / "dispositivos.json").read_text()
    assert "senha" not in texto.lower() and "password" not in texto.lower()
