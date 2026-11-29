"""API de gerenciamento: estado, cadastro, comandos, edição, monitor e segurança do servidor."""

import json
from pathlib import Path

import sonoff
from simuladores import SENHA_TESTE, SSID_TESTE


def cadastrar(c, sim):
    status, d, _ = c.post("/api/dispositivos", {"ip": "127.0.0.1", "porta": sim.porta, "id": sim.deviceid})
    assert status == 200, d
    return d


# ------------------------------------------------------------------ estado e interface

def test_estado_mostra_o_env_sem_a_senha(servidor, env):
    c = servidor()
    status, e, _ = c.get("/api/estado")
    assert status == 200
    assert e["env"]["ssid"] == SSID_TESTE and e["env"]["tem_senha"] is True
    assert SENHA_TESTE not in str(e)


def test_serve_a_interface(servidor):
    c = servidor()
    status, html, cab = c.get("/", bruto=True)
    assert status == 200 and b"Sonoff DIY Studio" in html
    assert "default-src 'self'" in cab["Content-Security-Policy"]
    for arq in ("/css/app.css", "/js/app.js", "/js/paginas/configurar.js"):
        status, _, cab = c.get(arq, bruto=True)
        assert status == 200, arq
    assert "javascript" in c.get("/js/app.js", bruto=True)[2]["Content-Type"]


# ------------------------------------------------------------------ segurança

def test_bloqueia_host_externo(servidor):
    c = servidor()
    assert c.get("/api/estado", cabecalhos={"Host": "evil.example"})[0] == 403
    assert c.get("/", cabecalhos={"Host": "evil.example"}, bruto=True)[0] == 403


def test_bloqueia_comando_de_outra_origem(servidor, sims):
    c = servidor()
    status, _, _ = c.post("/api/dispositivos/procurar", cabecalhos={"Origin": "http://evil.example"})
    assert status == 403


def test_exige_json_nos_comandos(servidor):
    c = servidor()
    status, _, _ = c.req("POST", "/api/dispositivos", None, {"Content-Type": "text/plain"})
    import urllib.request
    r = urllib.request.Request(c.base + "/api/dispositivos", data=b"ip=1", method="POST",
                               headers={"Content-Type": "application/x-www-form-urlencoded",
                                        "X-Studio-Chave": c.app.chave})
    try:
        urllib.request.urlopen(r)
        assert False, "deveria recusar"
    except urllib.error.HTTPError as e:
        assert e.code == 415


def test_nao_vaza_arquivos_fora_da_pasta_static(servidor, isolado):
    c = servidor()
    import http.client
    con = http.client.HTTPConnection(c.base.split("//")[1])
    for caminho in ("/../../.env", "/..%2f..%2f.env", "/../backend/api.py", "/../../sonoff.py"):
        con.request("GET", caminho)
        r = con.getresponse()
        corpo = r.read()
        assert b"pwd2_wifi2" not in corpo and b"def criar_servidor" not in corpo and b"import argparse" not in corpo, caminho


def test_rotas_desconhecidas_e_metodo_errado(servidor):
    c = servidor()
    assert c.get("/api/nada")[0] == 404
    assert c.req("PUT", "/api/estado", {})[0] in (404, 405, 501)
    assert c.req("DELETE", "/api/estado")[0] == 405


# ------------------------------------------------------------------ cadastro e comandos

def test_adicionar_pelo_ip_e_listar(servidor, sims):
    sim = sims.diy()
    c = servidor()
    d = cadastrar(c, sim)
    assert d["id"] == sim.deviceid and d["online"] == 1 and d["rssi"] == -55
    status, lista, _ = c.get("/api/dispositivos")
    assert [x["id"] for x in lista["dispositivos"]] == [sim.deviceid]


def test_adicionar_sem_resposta(servidor, porta_fechada):
    status, r, _ = servidor().post("/api/dispositivos", {"ip": "127.0.0.1", "porta": porta_fechada})
    assert status == 502 and "sem resposta" in r["erro"]


def test_procurar_cadastra_o_que_encontrar(servidor, sims):
    sim = sims.diy(exige_id=False)
    c = servidor(porta_diy=sim.porta)
    status, r, _ = c.post("/api/dispositivos/procurar")
    assert status == 200 and r["encontrados"] == [sim.deviceid]
    assert c.get(f"/api/dispositivos/{sim.deviceid}")[1]["online"] == 1


def test_rele_ligar_desligar_alternar(servidor, sims):
    sim = sims.diy(modelo="r3")
    c = servidor()
    cadastrar(c, sim)
    assert c.post(f"/api/dispositivos/{sim.deviceid}/rele", {"ligar": True})[1]["estado"] == "on"
    assert sim.estado["switches"][0]["switch"] == "on"
    assert c.post(f"/api/dispositivos/{sim.deviceid}/rele", {"ligar": False})[1]["estado"] == "off"
    assert c.post(f"/api/dispositivos/{sim.deviceid}/rele", {"acao": "alternar"})[1]["estado"] == "on"
    assert c.post(f"/api/dispositivos/{sim.deviceid}/rele", {"ligar": "sim"})[0] == 400


def test_estado_inicial(servidor, sims):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    assert c.post(f"/api/dispositivos/{sim.deviceid}/inicial", {"valor": "stay"})[1]["inicial"] == "stay"
    assert c.post(f"/api/dispositivos/{sim.deviceid}/inicial", {"valor": "talvez"})[0] == 400


def test_edicao_preserva_campos_do_usuario_apos_leituras(servidor, sims):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    status, d, _ = c.req("PATCH", f"/api/dispositivos/{sim.deviceid}",
                         {"apelido": "Luz da sala", "local": "Sala", "mac": "AA:BB:CC:00:11:22",
                          "ip_reservado": True, "observacoes": "nota"})
    assert status == 200 and d["nome"] == "Luz da sala"
    c.post(f"/api/dispositivos/{sim.deviceid}/atualizar")
    c.app.servicos.ler_todos()
    d = c.get(f"/api/dispositivos/{sim.deviceid}")[1]
    assert (d["apelido"], d["local"], d["mac"], d["ip_reservado"], d["observacoes"]) == \
        ("Luz da sala", "Sala", "AA:BB:CC:00:11:22", 1, "nota")
    assert any("editados" in e["mensagem"] for e in d["eventos"])


def test_mac_invalido_e_recusado(servidor, sims):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    assert c.req("PATCH", f"/api/dispositivos/{sim.deviceid}", {"mac": "xyz"})[0] == 400


def test_remover_do_cadastro(servidor, sims):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    assert c.req("DELETE", f"/api/dispositivos/{sim.deviceid}")[0] == 200
    assert c.get(f"/api/dispositivos/{sim.deviceid}")[0] == 404
    assert sim.estado["switch"] == "off"                      # o aparelho em si não é alterado


def test_aparelho_fora_do_ar(servidor, sims):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    sim.servidor.parar()
    status, r, _ = c.post(f"/api/dispositivos/{sim.deviceid}/rele", {"ligar": True})
    assert status == 502
    assert c.get(f"/api/dispositivos/{sim.deviceid}")[1]["online"] == 0


def test_monitor_registra_queda_e_volta(servidor, sims):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    porta = sim.porta
    sim.servidor.parar()
    c.app.servicos.ler_todos()
    d = c.get(f"/api/dispositivos/{sim.deviceid}")[1]
    assert d["online"] == 0 and d["eventos"][0]["tipo"] == "offline"
    volta = type(sim)(deviceid=sim.deviceid)                 # o aparelho volta (outra porta)
    try:
        c.app.servicos.banco.salvar_tecnico(sim.deviceid, porta=volta.porta)
        c.app.servicos.ler_todos()
        d = c.get(f"/api/dispositivos/{sim.deviceid}")[1]
        assert d["online"] == 1 and d["eventos"][0]["tipo"] == "online"
        assert len(d["leituras"]) >= 3
    finally:
        volta.servidor.parar()


def test_trocar_rede_de_um_aparelho(servidor, sims):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    status, r, _ = c.post(f"/api/dispositivos/{sim.deviceid}/wifi", {"ssid": "OutraRede", "senha": "12345678"})
    assert status == 200 and r["confirmado"] is True and sim.estado["ssid"] == "OutraRede"
    assert c.post(f"/api/dispositivos/{sim.deviceid}/wifi", {"ssid": "", "senha": "x"})[0] == 400


def test_importa_o_mysonoff_com_apelido(servidor, sims, isolado):
    sim = sims.diy()
    s = sonoff.SonoffDIY("127.0.0.1", sim.porta, sim.deviceid)
    s.obter_info()
    sonoff.atualizar_mysonoff(s)
    texto = (isolado / "mysonoff.md").read_text().replace('"apelido": null', '"apelido": "Abajur"')
    (isolado / "mysonoff.md").write_text(texto)
    c = servidor()
    assert c.app.servicos.importar_mysonoff() == 1
    assert c.get(f"/api/dispositivos/{sim.deviceid}")[1]["nome"] == "Abajur"
    assert c.app.servicos.importar_mysonoff() == 0          # não duplica


def test_banco_nunca_guarda_senha(servidor, sims, env, isolado, monkeypatch):
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    c.post(f"/api/dispositivos/{sim.deviceid}/wifi", {"ssid": "OutraRede", "senha": "segredo-do-teste"})
    bruto = (isolado / "teste.db").read_bytes()
    assert b"segredo-do-teste" not in bruto and SENHA_TESTE.encode() not in bruto


# ------------------------------------------------------------------ arquivos gerados

def test_arquivos_do_script_ficam_junto_do_banco(isolado):
    """O que o sonoff.py grava durante uma configuração feita pelo Studio vai para a pasta do banco
    (frontend/data/ no uso real), nunca para a raiz do projeto."""
    from backend.servicos import Config, Servicos
    pasta = isolado / "pasta_do_banco"            # diferente da usada pela fixture de isolamento
    s = Servicos(Config(banco=pasta / "sonoff.db"))
    try:
        assert sonoff.ARQUIVO_DADOS == pasta / "sonoff_mini_dispositivos.json"
        assert sonoff.ARQUIVO_PAGINA_AP == pasta / "sonoff_ap_pagina.html"
        sonoff.salvar_dispositivo("1000abcdef", ip="127.0.0.1")
        assert (pasta / "sonoff_mini_dispositivos.json").exists()
    finally:
        s.parar()


def test_banco_padrao_fica_em_frontend_data():
    import server
    import inspect
    fonte = inspect.getsource(server.main)
    assert 'PASTA / "data" / "sonoff.db"' in fonte


# ------------------------------------------------------------------ versão publicada

def test_estado_mostra_a_versao_do_manifest(servidor):
    from backend.servicos import MANIFESTO
    esperado = json.loads(MANIFESTO.read_text())["version"]
    _, e, _ = servidor().get("/api/estado")
    assert e["versao_projeto"] == esperado


def test_versao_acompanha_o_manifest_sozinha(tmp_path):
    from backend.servicos import versao_projeto
    m = tmp_path / "manifest.json"
    m.write_text('{"version": "1.0.3"}')
    assert versao_projeto(m) == "1.0.3"
    m.write_text('{"version": "1.1.0"}')                  # nova release: sem reiniciar nada
    assert versao_projeto(m) == "1.1.0"
    for ruim in ('{"version": "<b>1</b>"}', "{", '{"version": 2}'):
        m.write_text(ruim)
        assert versao_projeto(m) is None
    assert versao_projeto(tmp_path / "nao_existe.json") is None
