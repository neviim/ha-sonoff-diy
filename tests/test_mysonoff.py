"""Inventário mysonoff.md: criação, atualização e preservação do que o usuário editou."""

import json

import sonoff
from auxiliares import ler_inventario


def conectado(sim):
    s = sonoff.SonoffDIY("127.0.0.1", sim.porta, sim.deviceid)
    s.obter_info()
    return s


def test_cria_o_arquivo_a_partir_do_modelo(fabrica_diy, isolado):
    arq = isolado / "mysonoff.md"
    assert sonoff.atualizar_mysonoff(conectado(fabrica_diy()), arq)
    texto = arq.read_text()
    assert "# Meus Sonoff" in texto and "Data-base dos dados" in texto
    item = ler_inventario(arq)["dispositivos"][0]
    assert item["id"] == "1000abcdef"
    assert item["apelido"] is None and item["rede"]["mac"] is None
    assert item["rede"]["ip_reservado_no_roteador"] is False
    assert item["home_assistant"]["adicionado"] is False


def test_preserva_os_campos_do_usuario_e_renova_os_tecnicos(fabrica_diy, isolado):
    sim = fabrica_diy()
    arq = isolado / "mysonoff.md"
    sonoff.atualizar_mysonoff(conectado(sim), arq)

    dados = ler_inventario(arq)                             # o usuário edita
    item = dados["dispositivos"][0]
    item.update(apelido="Luz da sala", local="Sala", observacoes="nota")
    item["rede"].update(mac="AA:BB:CC:00:11:22", ip_reservado_no_roteador=True, sinal_dbm=-99)
    item["home_assistant"]["adicionado"] = True
    item["campo_extra_meu"] = 42
    texto = arq.read_text()
    inicio, fim = texto.index("```json") + len("```json\n"), texto.rindex("```")
    arq.write_text(texto[:inicio] + json.dumps(dados, ensure_ascii=False, indent=2) + "\n" + texto[fim:])

    sim.estado["switch"] = "on"
    sonoff.atualizar_mysonoff(conectado(sim), arq)
    item = ler_inventario(arq)["dispositivos"][0]
    assert (item["apelido"], item["local"], item["observacoes"]) == ("Luz da sala", "Sala", "nota")
    assert item["rede"]["mac"] == "AA:BB:CC:00:11:22" and item["rede"]["ip_reservado_no_roteador"] is True
    assert item["home_assistant"]["adicionado"] is True and item["campo_extra_meu"] == 42
    assert item["rede"]["sinal_dbm"] == -55                  # renovado
    assert item["rele"]["estado_na_leitura"] == "on"          # renovado


def test_preserva_o_texto_fora_do_json(fabrica_diy, isolado):
    arq = isolado / "mysonoff.md"
    arq.write_text("# Meus aparelhos\n\nTexto meu.\n\n- **Data-base dos dados:** antiga\n\n"
                   "```json\n{}\n```\n\nRodapé meu.\n")
    sonoff.atualizar_mysonoff(conectado(fabrica_diy()), arq)
    texto = arq.read_text()
    assert texto.startswith("# Meus aparelhos\n\nTexto meu.") and texto.rstrip().endswith("Rodapé meu.")
    assert "antiga" not in texto                              # data-base renovada


def test_varios_aparelhos_sem_duplicar(fabrica_diy, isolado):
    arq = isolado / "mysonoff.md"
    a, b = fabrica_diy(deviceid="1000aaaaaa"), fabrica_diy(deviceid="1000bbbbbb", modelo="r3")
    for sim in (a, b, a, b):
        sonoff.atualizar_mysonoff(conectado(sim), arq)
    itens = ler_inventario(arq)["dispositivos"]
    assert [i["id"] for i in itens] == ["1000aaaaaa", "1000bbbbbb"]
    assert itens[1]["modelo"].startswith("MINIR3")


def test_json_com_erro_nao_e_sobrescrito(fabrica_diy, isolado, capsys):
    arq = isolado / "mysonoff.md"
    arq.write_text('# x\n\n```json\n{"dispositivos": [ {"id": "1" ]}\n```\n')
    antes = arq.read_text()
    assert sonoff.atualizar_mysonoff(conectado(fabrica_diy()), arq) is False
    assert arq.read_text() == antes
    assert "erro no bloco JSON" in capsys.readouterr().out


def test_arquivo_sem_bloco_json_ganha_um(fabrica_diy, isolado):
    arq = isolado / "mysonoff.md"
    arq.write_text("# Só texto\n")
    sonoff.atualizar_mysonoff(conectado(fabrica_diy()), arq)
    assert arq.read_text().startswith("# Só texto")
    assert ler_inventario(arq)["dispositivos"][0]["id"] == "1000abcdef"


def test_registra_data_e_metodo_da_configuracao(fabrica_diy, isolado):
    sim = fabrica_diy()
    sonoff.salvar_dispositivo(sim.deviceid, configurado_em="01/12/2026 10:00", metodo_configuracao="teste")
    sonoff.atualizar_mysonoff(conectado(sim), isolado / "mysonoff.md")
    assert ler_inventario(isolado / "mysonoff.md")["dispositivos"][0]["configuracao"] == {
        "data": "01/12/2026 10:00", "metodo": "teste"}
