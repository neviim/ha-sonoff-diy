"""Configuração de um Sonoff novo (modo AP -> modo DIY na sua rede), etapa por etapa.

Cada tarefa roda numa thread e expõe o andamento (etapas, log, progresso) para a tela.
A senha do Wi-Fi fica só na memória da thread: não vai para o banco, o log nem a resposta.
Só uma configuração por vez: ela troca o Wi-Fi do computador.
"""

from __future__ import annotations

import re
import threading
import time
import uuid

from .servicos import RE_ID, ErroServico, Servicos, sonoff

ETAPAS = [
    ("credenciais", "Credenciais da rede", "Lê e valida o nome e a senha da rede de destino"),
    ("conectar_ap", "Conexão com o Sonoff", "Espera o modo AP e leva o Wi-Fi do computador à rede ITEAD"),
    ("ler_pagina", "Página de configuração", "Lê a página do aparelho em 10.10.7.1 (uma única vez)"),
    ("enviar", "Envio da rede", "Envia a rede e a senha ao aparelho"),
    ("confirmar", "Confirmação", "Espera o Sonoff aceitar os dados e reiniciar"),
    ("restaurar", "Wi-Fi do computador", "Devolve o Wi-Fi do computador à rede normal"),
    ("localizar", "Localização na rede", "Procura o Sonoff já conectado à sua rede"),
    ("registrar", "Cadastro", "Grava o aparelho no banco local e no mysonoff.md"),
]
PESO = {"ok": 1.0, "pulado": 1.0, "erro": 1.0, "ativo": 0.5, "pendente": 0.0}


class Falha(Exception):
    pass


class Cancelado(Exception):
    pass


class Tarefa:
    def __init__(self, deviceid: str):
        self.id = uuid.uuid4().hex[:12]
        self.deviceid = deviceid
        self.status = "executando"            # executando | aguardando_usuario | sucesso | falha | cancelado
        self.ssid: str | None = None
        self.url_manual: str | None = None
        self.resultado: dict | None = None
        self.erro: str | None = None
        self.criado_em = time.time()
        self.terminado_em: float | None = None
        self.etapas = [{"id": i, "titulo": t, "descricao": d, "estado": "pendente", "detalhe": "",
                        "inicio": None, "fim": None} for i, t, d in ETAPAS]
        self.log: list[dict] = []
        self.cancelar = threading.Event()
        self._trava = threading.Lock()

    # ---- andamento
    def _etapa(self, id_):
        return next(e for e in self.etapas if e["id"] == id_)

    def iniciar(self, id_, detalhe=""):
        with self._trava:
            e = self._etapa(id_)
            e.update(estado="ativo", detalhe=detalhe, inicio=time.time())
        self.registrar("info", f"{e['titulo']}: {detalhe}" if detalhe else e["titulo"])

    def detalhe(self, id_, texto):
        with self._trava:
            self._etapa(id_)["detalhe"] = texto

    def concluir(self, id_, estado="ok", detalhe=None):
        with self._trava:
            e = self._etapa(id_)
            e.update(estado=estado, fim=time.time())
            if detalhe is not None:
                e["detalhe"] = detalhe
        nivel = {"ok": "ok", "pulado": "info", "erro": "erro"}[estado]
        self.registrar(nivel, f"{e['titulo']}: {e['detalhe']}" if e["detalhe"] else e["titulo"])

    def registrar(self, nivel, mensagem):
        with self._trava:
            self.log.append({"t": time.time(), "nivel": nivel, "mensagem": mensagem})

    def verificar(self):
        if self.cancelar.is_set():
            raise Cancelado()

    @property
    def progresso(self) -> int:
        return round(100 * sum(PESO[e["estado"]] for e in self.etapas) / len(self.etapas))

    def publico(self) -> dict:
        with self._trava:
            return {"id": self.id, "deviceid": self.deviceid, "status": self.status, "ssid": self.ssid,
                    "progresso": self.progresso, "etapas": [dict(e) for e in self.etapas],
                    "log": list(self.log), "url_manual": self.url_manual, "resultado": self.resultado,
                    "erro": self.erro, "criado_em": self.criado_em, "terminado_em": self.terminado_em}


class Provisionador:
    def __init__(self, servicos: Servicos):
        self.servicos = servicos
        self.tarefas: dict[str, Tarefa] = {}
        self._ativa: Tarefa | None = None
        self._trava = threading.Lock()

    def obter(self, id_: str) -> Tarefa:
        t = self.tarefas.get(id_)
        if not t:
            raise ErroServico("configuração não encontrada", 404)
        return t

    def ativa(self) -> Tarefa | None:
        return self._ativa if self._ativa and self._ativa.terminado_em is None else None

    def iniciar(self, deviceid: str = "", usar_env: bool = True, ssid: str = "", senha: str = "",
                espera: int = 300) -> Tarefa:
        deviceid = (deviceid or "").strip().lower()
        if deviceid.startswith("itead-"):
            deviceid = deviceid[6:]
        if deviceid and not RE_ID.match(deviceid):
            raise ErroServico("o ID tem 10 caracteres (0-9, a-f), como no nome da rede ITEAD-XXXXXXXXXX")
        with self._trava:
            if self.ativa():
                raise ErroServico("já existe uma configuração em andamento", 409)
            t = Tarefa(deviceid)
            self.tarefas[t.id] = t
            self._ativa = t
        threading.Thread(target=self._executar, args=(t, usar_env, ssid, senha, int(espera)),
                         name=f"config-{t.id}", daemon=True).start()
        return t

    def cancelar(self, id_: str) -> Tarefa:
        t = self.obter(id_)
        t.cancelar.set()
        return t

    # ------------------------------------------------------------ execução
    def _executar(self, t: Tarefa, usar_env: bool, ssid: str, senha: str, espera: int):
        cfg, sv = self.servicos.config, self.servicos
        ip_ap = cfg.ip_ap
        trocou = no_ap = False
        rede_original = None
        sv.ocupado_wifi.set()
        try:
            # 1. credenciais
            t.iniciar("credenciais")
            if usar_env:
                valores = sonoff.carregar_env(sonoff.ARQUIVO_ENV)
                if valores is None:
                    raise Falha("arquivo .env não encontrado ao lado do sonoff.py")
                ssid, senha, id_env = sonoff.wifi_do_env(valores)
                t.deviceid = t.deviceid or id_env
                if not ssid or not senha:
                    raise Falha("o .env não tem nome e senha da rede (chaves: " + ", ".join(sonoff.CHAVES_SSID[:2]) + "...)")
            avisos, valido = sonoff.validar_wifi(ssid or "", senha or "")
            for a in avisos:
                t.registrar("aviso", a)
            if not valido:
                raise Falha("; ".join(avisos))
            t.ssid = ssid
            t.concluir("credenciais", detalhe=f"rede {ssid} ({'do .env' if usar_env else 'informada'}); senha não exibida")

            # 2. conexão com o Sonoff em modo AP
            rede_original = sonoff.ssid_atual()
            pode_trocar = bool(t.deviceid) and sonoff.platform.system() == "Darwin"
            rede_ap = f"ITEAD-{t.deviceid}" if t.deviceid else "ITEAD-..."
            t.iniciar("conectar_ap", f"aguardando {rede_ap} (até {espera} s)")
            inicio, ultima = time.monotonic(), -999.0
            while True:
                t.verificar()
                na_rede = ip_ap != sonoff.AP_IP_PADRAO or (sonoff.ip_local(ip_ap) or "").startswith("10.10.7.")
                if na_rede and sonoff.porta_aberta(ip_ap, sonoff.PORTA_AP, timeout=2):
                    break
                if time.monotonic() - inicio > espera:
                    raise Falha("o Sonoff não apareceu em modo AP (LED piscando rápido?)")
                if pode_trocar and time.monotonic() - ultima > 20:
                    ultima = time.monotonic()
                    t.detalhe("conectar_ap", f"conectando o Wi-Fi do computador a {rede_ap}")
                    if sonoff.entrar_wifi_mac(rede_ap, sonoff.SENHA_AP):
                        trocou = True
                        t.registrar("info", f"Wi-Fi do computador na rede {rede_ap}")
                elif not pode_trocar:
                    t.detalhe("conectar_ap", f"conecte o computador à rede {rede_ap} (senha {sonoff.SENHA_AP})")
                time.sleep(2)
            no_ap = (sonoff.ip_local(ip_ap) or "").startswith("10.10.7.")
            t.concluir("conectar_ap", detalhe=f"Sonoff respondendo em {ip_ap}")

            # 3. página de configuração (um único pedido)
            t.iniciar("ler_pagina", f"lendo {sonoff.url_ap(ip_ap)}")
            situacao, html = sonoff.sonda_ap(ip_ap)
            if situacao != "sonoff":
                raise Falha("algo respondeu, mas não é a página do Sonoff" if situacao == "outro"
                            else "a página do Sonoff não respondeu")
            pagina = (html or b"").decode("utf-8", "replace")
            formato = "DIY via JavaScript (/ap_diy)" if "ap_diy" in pagina else (
                "formulário HTML" if re.search(r"<form", pagina, re.I) else "formato desconhecido")
            t.concluir("ler_pagina", detalhe=f"página lida: {formato}")

            # 4. envio
            t.iniciar("enviar", f"enviando a rede {ssid}")
            via = None
            if "ap_diy" in pagina or not re.search(r"<form", pagina, re.I):
                via, extra = sonoff.enviar_ap_diy(ip_ap, ssid, senha)
                if via and extra:
                    t.deviceid = t.deviceid or extra
                elif not via:
                    t.registrar("aviso", f"/ap_diy: {extra}")
            if via is None:
                via = sonoff.enviar_formulario(ip_ap, ssid, senha, html=html)
            manual = via is None
            if manual:
                sonoff.guardar_pagina_ap(html)
                t.url_manual = sonoff.url_ap(ip_ap)
                t.status = "aguardando_usuario"
                t.concluir("enviar", "pulado", "formato não reconhecido: preencha na página do Sonoff")
            else:
                t.concluir("enviar", detalhe=f"dados enviados ({via})")

            # 5. confirmação: a rede do Sonoff some quando ele aceita
            t.iniciar("confirmar", "aguardando você salvar na página do Sonoff" if manual
                      else "aguardando o Sonoff reiniciar")
            limite, inicio, falhas = (300 if manual else 45), time.monotonic(), 0
            while falhas < 3:
                t.verificar()
                if time.monotonic() - inicio > limite:
                    raise Falha("o Sonoff continua em modo AP: os dados não foram aceitos")
                falhas = 0 if sonoff.porta_aberta(ip_ap, sonoff.PORTA_AP, timeout=1.5) else falhas + 1
                time.sleep(1.5)
            t.status, t.url_manual = "executando", None
            metodo = "página do Sonoff no navegador" if manual else f"frontend ({via})"
            sonoff.salvar_dispositivo(t.deviceid, rede=ssid, configurado_em=time.strftime("%d/%m/%Y %H:%M"),
                                      metodo_configuracao=metodo)
            t.concluir("confirmar", detalhe=f"o Sonoff saiu do modo AP e está entrando em {ssid}")

            # 6. Wi-Fi do computador
            self._restaurar(t, trocou or no_ap, rede_original, ssid, senha)
            trocou = no_ap = False

            # 7. localizar na rede
            t.iniciar("localizar", "o Sonoff leva até ~1 min para entrar na rede")
            cliente = None
            for tentativa in range(1, cfg.tentativas_localizar + 1):
                t.verificar()
                time.sleep(cfg.intervalo_localizar)
                t.detalhe("localizar", f"tentativa {tentativa} de {cfg.tentativas_localizar}")
                for r in sonoff.procurar(cfg.rede, cfg.porta_diy, cfg.usar_mdns, True):
                    c = r.get("cliente")
                    if r.get("situacao") == "diy" and c and (not t.deviceid or c.deviceid == t.deviceid):
                        cliente = c
                        break
                if cliente:
                    break
            if not cliente:
                raise Falha("os dados foram enviados, mas o Sonoff não apareceu na rede (LED com piscadas duplas?)")
            t.deviceid = cliente.deviceid
            t.concluir("localizar", detalhe=f"encontrado em {cliente.ip}:{cliente.porta}")

            # 8. cadastro
            t.iniciar("registrar")
            disp = sv.registrar_cliente(cliente, f"configurado pelo frontend na rede {ssid}",
                                        configurado_em=time.time(), metodo_configuracao=metodo)
            t.resultado = disp
            t.concluir("registrar", detalhe=f"{disp['nome']} cadastrado")
            t.status = "sucesso"
            sv.banco.evento("configuracao", f"configurado com sucesso na rede {ssid}", t.deviceid)
        except Cancelado:
            t.status = "cancelado"
            t.registrar("aviso", "configuração cancelada")
        except Falha as e:
            t.status, t.erro = "falha", str(e)
        except Exception as e:                    # erro inesperado: não deixa a tarefa pendurada
            t.status, t.erro = "falha", f"erro inesperado: {e}"
        finally:
            for e in t.etapas:
                if e["estado"] == "ativo":
                    e.update(estado="erro" if t.status == "falha" else "pulado", fim=time.time(),
                             detalhe=t.erro or "cancelado")
            if trocou or no_ap:                   # nunca deixa o computador preso na rede do Sonoff
                self._restaurar(t, True, rede_original, ssid, senha)
            if t.status == "falha":
                t.registrar("erro", t.erro or "falha")
                sv.banco.evento("configuracao", f"configuração falhou: {t.erro}", t.deviceid or None)
            t.terminado_em = time.time()
            sv.ocupado_wifi.clear()
            sv.banco.salvar_configuracao(t.publico())

    def _restaurar(self, t: Tarefa, precisa: bool, rede_original, ssid, senha):
        etapa = t._etapa("restaurar")
        if etapa["estado"] in ("ok", "pulado"):
            return
        if not precisa:
            t.concluir("restaurar", "pulado", "o computador não saiu da rede normal")
            return
        t.iniciar("restaurar", "voltando à rede normal (nunca a uma rede ITEAD)")
        if sonoff.restaurar_wifi_mac(rede_original, {ssid: senha} if ssid and senha else {}):
            t.concluir("restaurar", detalhe="Wi-Fi do computador reconectado")
        else:
            t.concluir("restaurar", "erro", "volte o computador à sua rede manualmente")
