"""Configuração de um Sonoff novo pela API: etapas, formatos de página, cancelamento, Wi-Fi e senha."""

import sonoff
from simuladores import SENHA_TESTE, SSID_TESTE


def iniciar(c, **k):
    dados = {"id": "1000abcdef", "usar_env": True, "espera": 30}
    dados.update(k)
    return c.post("/api/configuracoes", dados)


def estados(t):
    return {e["id"]: e["estado"] for e in t["etapas"]}


def test_configuracao_completa_formato_real(servidor, sims, env, monkeypatch, isolado):
    ap = sims.ap(monkeypatch, modo="diy")
    diy = sims.diy()
    c = servidor(porta_diy=diy.porta)
    status, t, _ = iniciar(c)
    assert status == 200 and t["status"] == "executando"
    t = c.esperar_tarefa(t["id"])
    assert t["status"] == "sucesso", t
    assert estados(t) == {"credenciais": "ok", "conectar_ap": "ok", "ler_pagina": "ok", "enviar": "ok",
                          "confirmar": "ok", "restaurar": "pulado", "localizar": "ok", "registrar": "ok"}
    assert t["progresso"] == 100
    assert ap.recebido == {"ssid": SSID_TESTE, "senha": SENHA_TESTE, "via": "ap_diy"}
    assert t["resultado"]["id"] == "1000abcdef"
    d = c.get("/api/dispositivos/1000abcdef")[1]
    assert d["online"] == 1 and d["configurado_em"] and "ap_diy" in d["metodo_configuracao"]
    assert any(e["tipo"] == "configuracao" for e in d["eventos"])
    # histórico gravado
    hist = c.get("/api/configuracoes")[1]["configuracoes"]
    assert hist[0]["id"] == t["id"] and hist[0]["status"] == "sucesso"


def test_senha_nunca_sai_da_memoria(servidor, sims, env, monkeypatch, isolado):
    sims.ap(monkeypatch, modo="diy")
    diy = sims.diy()
    c = servidor(porta_diy=diy.porta)
    t = c.esperar_tarefa(iniciar(c)[1]["id"])
    assert SENHA_TESTE not in str(t)
    assert SENHA_TESTE not in str(c.get("/api/configuracoes")[1])
    for arq in isolado.iterdir():
        if arq.is_file() and arq.name != ".env":
            assert SENHA_TESTE.encode() not in arq.read_bytes(), arq.name


def test_rede_digitada_em_vez_do_env(servidor, sims, monkeypatch):
    ap = sims.ap(monkeypatch, modo="form")
    diy = sims.diy()
    c = servidor(porta_diy=diy.porta)
    t = c.esperar_tarefa(iniciar(c, usar_env=False, ssid="RedeDigitada", senha="senha-digitada-1")[1]["id"])
    assert t["status"] == "sucesso"
    assert ap.recebido["ssid"] == "RedeDigitada" and ap.recebido["senha"] == "senha-digitada-1"
    assert "senha-digitada-1" not in str(t)


def test_formato_desconhecido_espera_o_usuario(servidor, sims, env, monkeypatch, isolado):
    ap = sims.ap(monkeypatch, modo="desconhecido")
    diy = sims.diy()
    c = servidor(porta_diy=diy.porta)
    tid = iniciar(c)[1]["id"]
    t = c.esperar_tarefa(tid, lambda t: t["status"] == "aguardando_usuario")
    assert t["url_manual"] == sonoff.url_ap("127.0.0.1")
    assert (isolado / "sonoff_ap_pagina.html").exists()
    ap.sair_do_ap()                                            # o usuário salvou na página
    t = c.esperar_tarefa(tid)
    assert t["status"] == "sucesso" and t["url_manual"] is None
    assert estados(t)["enviar"] == "pulado"


def test_nunca_chama_device_e_faz_uma_leitura(servidor, sims, env, monkeypatch):
    ap = sims.ap(monkeypatch, modo="diy")
    diy = sims.diy()
    c = servidor(porta_diy=diy.porta)
    c.esperar_tarefa(iniciar(c)[1]["id"])
    assert [p.split(" ")[0] + " " + p.split(" ")[1] for p in ap.pedidos] == ["GET /", "POST /ap_diy"]


def test_sonoff_nao_aparece_em_modo_ap(servidor, env, monkeypatch, porta_fechada):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    c = servidor()
    t = c.app.provisionador.iniciar("1000abcdef", espera=1)
    t = c.esperar_tarefa(t.id)
    assert t["status"] == "falha" and "modo AP" in t["erro"]
    assert estados(t)["conectar_ap"] == "erro"


def test_sem_env(servidor, porta_fechada, monkeypatch):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    c = servidor()
    t = c.esperar_tarefa(iniciar(c)[1]["id"])
    assert t["status"] == "falha" and ".env" in t["erro"] and estados(t)["credenciais"] == "erro"


def test_cancelar_e_uma_por_vez(servidor, env, monkeypatch, porta_fechada):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    c = servidor()
    tid = iniciar(c, espera=300)[1]["id"]
    assert iniciar(c)[0] == 409                                # só uma configuração por vez
    assert c.get("/api/estado")[1]["configuracao_ativa"] == tid
    c.post(f"/api/configuracoes/{tid}/cancelar")
    t = c.esperar_tarefa(tid)
    assert t["status"] == "cancelado"
    assert c.get("/api/estado")[1]["configuracao_ativa"] is None
    assert iniciar(c, espera=30)[0] == 200                     # liberou


def test_id_invalido(servidor, env):
    status, r, _ = iniciar(servidor(), id="xyz")
    assert status == 400 and "10 caracteres" in r["erro"]


def test_aceita_id_com_prefixo_itead(servidor, env, monkeypatch, porta_fechada):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    c = servidor()
    status, t, _ = iniciar(c, id="ITEAD-1000ABCDEF")
    assert status == 200 and t["deviceid"] == "1000abcdef"
    c.post(f"/api/configuracoes/{t['id']}/cancelar")
    c.esperar_tarefa(t["id"])


def test_troca_e_devolve_o_wifi_do_mac(servidor, sims, env, monkeypatch, porta_fechada):
    """Com o ID no macOS: entra na rede ITEAD, configura e devolve o Wi-Fi (com a senha do .env)."""
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    monkeypatch.setattr(sonoff.platform, "system", lambda: "Darwin")
    entradas, restauros = [], []

    def entrar(rede, senha=None):
        entradas.append(rede)
        sims.ap(monkeypatch, modo="diy")                       # o Sonoff "aparece" ao entrar na rede dele
        return True

    monkeypatch.setattr(sonoff, "entrar_wifi_mac", entrar)
    monkeypatch.setattr(sonoff, "restaurar_wifi_mac", lambda orig, senhas: restauros.append(senhas) or True)
    diy = sims.diy()
    c = servidor(porta_diy=diy.porta)
    t = c.esperar_tarefa(iniciar(c)[1]["id"])
    assert t["status"] == "sucesso", t
    assert entradas == ["ITEAD-1000abcdef"]
    assert restauros == [{SSID_TESTE: SENHA_TESTE}] and estados(t)["restaurar"] == "ok"


def test_cancelar_depois_de_trocar_o_wifi_devolve_o_wifi(servidor, sims, env, monkeypatch, porta_fechada):
    monkeypatch.setattr(sonoff, "PORTA_AP", porta_fechada)
    monkeypatch.setattr(sonoff.platform, "system", lambda: "Darwin")
    restauros = []
    monkeypatch.setattr(sonoff, "entrar_wifi_mac",
                        lambda rede, senha=None: bool(sims.ap(monkeypatch, modo="desconhecido")))
    monkeypatch.setattr(sonoff, "restaurar_wifi_mac", lambda orig, senhas: restauros.append(senhas) or True)
    c = servidor()
    tid = iniciar(c)[1]["id"]
    c.esperar_tarefa(tid, lambda t: t["status"] == "aguardando_usuario")
    c.post(f"/api/configuracoes/{tid}/cancelar")
    t = c.esperar_tarefa(tid)
    assert t["status"] == "cancelado" and len(restauros) == 1  # nunca deixa o Mac na rede do Sonoff
