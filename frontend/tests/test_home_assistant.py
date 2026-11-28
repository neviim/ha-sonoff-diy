"""Conexão com o Home Assistant: configuração (token protegido) e envio dos aparelhos para a integração.

Usa um Home Assistant simulado que responde às mesmas rotas da API REST real.
"""

import json
import os
import stat
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

TOKEN = "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.teste-do-studio.assinatura0123"


class HASimulado:
    def __init__(self, instalada=True, token=TOKEN):
        self.instalada, self.token = instalada, token
        self.entradas = []                  # títulos "Sonoff <id>"
        self.criados = []                   # dados recebidos nos fluxos concluídos
        self.fluxos_apagados = []
        self.sem_conexao = set()            # hosts que o "HA" não alcança
        self.descobertos = set()            # ids com descoberta em andamento
        self.autorizacoes = []
        sim = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _resp(self, status, dados):
                corpo = json.dumps(dados).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def _auth(self):
                sim.autorizacoes.append(self.headers.get("Authorization"))
                if self.headers.get("Authorization") != f"Bearer {sim.token}":
                    self._resp(401, {"message": "401: Unauthorized"})
                    return False
                return True

            def do_GET(self):
                if not self._auth():
                    return
                if self.path == "/api/":
                    return self._resp(200, {"message": "API running."})
                if self.path == "/api/config":
                    return self._resp(200, {"version": "2026.10.4", "location_name": "Casa"})
                if self.path == "/api/config/config_entries/flow_handlers":
                    return self._resp(200, ["hue", "sonoff_diy"] if sim.instalada else ["hue"])
                if self.path == "/api/config/config_entries/entry?domain=sonoff_diy":
                    return self._resp(200, [{"entry_id": str(i), "domain": "sonoff_diy", "title": t}
                                            for i, t in enumerate(sim.entradas)])
                self._resp(404, {"message": "Not Found"})

            def do_POST(self):
                if not self._auth():
                    return
                dados = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if self.path == "/api/config/config_entries/flow":
                    if dados.get("handler") != "sonoff_diy" or not sim.instalada:
                        return self._resp(400, {"message": "Invalid handler specified"})
                    return self._resp(200, {"type": "form", "flow_id": "fluxo1", "step_id": "user", "errors": {}})
                if self.path == "/api/config/config_entries/flow/fluxo1":
                    devid = dados.get("device_id")
                    if f"Sonoff {devid}" in sim.entradas:
                        return self._resp(200, {"type": "abort", "reason": "already_configured"})
                    if devid in sim.descobertos:
                        return self._resp(200, {"type": "abort", "reason": "already_in_progress"})
                    if dados.get("host") in sim.sem_conexao:
                        return self._resp(200, {"type": "form", "flow_id": "fluxo1", "errors": {"base": "cannot_connect"}})
                    sim.criados.append(dados)
                    sim.entradas.append(f"Sonoff {devid}")
                    return self._resp(200, {"type": "create_entry", "title": f"Sonoff {devid}",
                                            "result": {"title": f"Sonoff {devid}"}})
                self._resp(404, {"message": "Not Found"})

            def do_DELETE(self):
                if not self._auth():
                    return
                sim.fluxos_apagados.append(self.path)
                self._resp(200, {"message": "Flow aborted"})

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.servidor.server_address[1]}"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def parar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


@pytest.fixture
def ha():
    criados = []

    def criar(**k):
        s = HASimulado(**k)
        criados.append(s)
        return s
    yield criar
    for s in criados:
        s.parar()


def cadastrar(c, sim):
    status, d, _ = c.post("/api/dispositivos", {"ip": "127.0.0.1", "porta": sim.porta, "id": sim.deviceid})
    assert status == 200, d
    return d


def conectar(c, ha_sim, token=TOKEN):
    return c.post("/api/home-assistant", {"url": ha_sim.url, "token": token})


# ------------------------------------------------------------------ configuração

def test_sem_configuracao(servidor):
    c = servidor()
    status, cfg, _ = c.get("/api/home-assistant")
    assert status == 200 and cfg == {"url": "", "tem_token": False, "token_final": "", "salvo_em": None}
    status, r, _ = c.post("/api/home-assistant/adicionar", {})
    assert status == 400 and "configure" in r["erro"]


@pytest.mark.parametrize("url,token,trecho", [
    ("ftp://casa:8123", TOKEN, "endereço inválido"),
    ("http://casa:8123/lovelace", TOKEN, "sem caminho"),
    ("http://casa:8123", "", "token"),
    ("http://casa:8123", "curto", "incompleto"),
])
def test_valida_endereco_e_token(servidor, url, token, trecho):
    c = servidor()
    status, r, _ = c.post("/api/home-assistant", {"url": url, "token": token})
    assert status == 400 and trecho in r["erro"]


def test_conecta_e_nunca_devolve_o_token(servidor, ha, isolado):
    h = ha()
    c = servidor()
    status, r, _ = conectar(c, h)
    assert status == 200
    assert r["conectado"] is True and r["versao"] == "2026.10.4" and r["nome"] == "Casa"
    assert r["integracao_instalada"] is True and r["adicionados"] == []
    assert TOKEN not in json.dumps(r)
    _, cfg, _ = c.get("/api/home-assistant")
    assert cfg["url"] == h.url and cfg["tem_token"] is True and cfg["token_final"] == TOKEN[-4:]
    assert TOKEN not in json.dumps(cfg)
    assert h.autorizacoes and all(a == f"Bearer {TOKEN}" for a in h.autorizacoes)


def test_token_guardado_com_permissao_restrita_e_fora_do_banco(servidor, ha, isolado):
    h = ha()
    c = servidor()
    conectar(c, h)
    arquivo = isolado / "home_assistant.json"
    assert stat.S_IMODE(os.stat(arquivo).st_mode) == 0o600
    assert json.loads(arquivo.read_text())["token"] == TOKEN
    assert TOKEN.encode() not in (isolado / "teste.db").read_bytes()
    _, ev, _ = c.get("/api/eventos")
    assert TOKEN not in json.dumps(ev)


def test_salvar_sem_token_mantem_o_anterior(servidor, ha, isolado):
    h = ha()
    c = servidor()
    conectar(c, h)
    status, r, _ = c.post("/api/home-assistant", {"url": h.url + "/", "token": None})
    assert status == 200 and r["conectado"] is True
    assert json.loads((isolado / "home_assistant.json").read_text())["token"] == TOKEN


def test_remover_conexao(servidor, ha, isolado):
    h = ha()
    c = servidor()
    conectar(c, h)
    status, r, _ = c.req("DELETE", "/api/home-assistant")
    assert status == 200 and r["tem_token"] is False
    assert not (isolado / "home_assistant.json").exists()


def test_token_recusado(servidor, ha):
    h = ha(token="outro-token-valido-mas-diferente-0000")
    c = servidor()
    status, r, _ = conectar(c, h)
    assert status == 200 and r["conectado"] is False and "401" in r["erro"]


def test_home_assistant_inacessivel(servidor, porta_fechada):
    c = servidor()
    status, r, _ = c.post("/api/home-assistant", {"url": f"http://127.0.0.1:{porta_fechada}", "token": TOKEN})
    assert status == 200 and r["conectado"] is False and "não consegui acessar" in r["erro"]


def test_integracao_nao_instalada(servidor, ha, sims):
    h = ha(instalada=False)
    c = servidor()
    cadastrar(c, sims.diy())
    _, r, _ = conectar(c, h)
    assert r["conectado"] is True and r["integracao_instalada"] is False
    _, r, _ = c.post("/api/home-assistant/adicionar", {})
    assert r["resultados"][0]["situacao"] == "erro" and "não está instalada" in r["resultados"][0]["mensagem"]


# ------------------------------------------------------------------ envio dos aparelhos

def test_adiciona_todos_com_ip_porta_e_id(servidor, ha, sims):
    h = ha()
    a, b = sims.diy(deviceid="1000aaaaaa"), sims.diy(deviceid="1000bbbbbb")
    c = servidor()
    cadastrar(c, a)
    cadastrar(c, b)
    conectar(c, h)
    status, r, _ = c.post("/api/home-assistant/adicionar", {})
    assert status == 200
    assert {x["id"]: x["situacao"] for x in r["resultados"]} == {"1000aaaaaa": "adicionado", "1000bbbbbb": "adicionado"}
    assert sorted(h.criados, key=lambda x: x["device_id"]) == [
        {"host": "127.0.0.1", "port": a.porta, "device_id": "1000aaaaaa"},
        {"host": "127.0.0.1", "port": b.porta, "device_id": "1000bbbbbb"},
    ]
    _, t, _ = c.post("/api/home-assistant/testar", {})
    assert t["adicionados"] == ["1000aaaaaa", "1000bbbbbb"]
    _, d, _ = c.get("/api/dispositivos/1000aaaaaa")
    assert any(e["tipo"] == "home_assistant" and "adicionado" in e["mensagem"] for e in d["eventos"])


def test_segunda_vez_ja_existe(servidor, ha, sims):
    h = ha()
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    conectar(c, h)
    c.post("/api/home-assistant/adicionar", {"ids": [sim.deviceid]})
    _, r, _ = c.post("/api/home-assistant/adicionar", {"ids": [sim.deviceid]})
    assert r["resultados"][0]["situacao"] == "ja_existe" and len(h.criados) == 1


def test_erro_do_formulario_fecha_o_fluxo(servidor, ha, sims):
    h = ha()
    h.sem_conexao.add("127.0.0.1")
    sim = sims.diy()
    c = servidor()
    cadastrar(c, sim)
    conectar(c, h)
    _, r, _ = c.post("/api/home-assistant/adicionar", {"ids": [sim.deviceid]})
    assert r["resultados"][0]["situacao"] == "erro" and "mesma rede" in r["resultados"][0]["mensagem"]
    assert h.fluxos_apagados == ["/api/config/config_entries/flow/fluxo1"]


def test_aparelho_ja_descoberto_pelo_home_assistant(servidor, ha, sims):
    h = ha()
    sim = sims.diy()
    h.descobertos.add(sim.deviceid)
    c = servidor()
    cadastrar(c, sim)
    conectar(c, h)
    _, r, _ = c.post("/api/home-assistant/adicionar", {"ids": [sim.deviceid]})
    assert r["resultados"][0]["situacao"] == "descoberto" and "Descobertos" in r["resultados"][0]["mensagem"]


def test_ids_invalidos(servidor, ha, sims):
    h = ha()
    c = servidor()
    cadastrar(c, sims.diy())
    conectar(c, h)
    status, r, _ = c.post("/api/home-assistant/adicionar", {"ids": ["1000ffffff"]})
    assert status == 404 and "não cadastrado" in r["erro"]
    status, _, _ = c.post("/api/home-assistant/adicionar", {"ids": "1000ffffff"})
    assert status == 400


def test_token_revogado_no_meio_do_uso(servidor, ha, sims):
    h = ha()
    c = servidor()
    cadastrar(c, sims.diy())
    conectar(c, h)
    h.token = "token-revogado-no-home-assistant-000"
    status, r, _ = c.post("/api/home-assistant/adicionar", {})
    assert status == 502 and "401" in r["erro"]
