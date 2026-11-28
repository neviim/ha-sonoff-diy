"""Simuladores HTTP usados nos testes (Sonoff em modo DIY, em modo AP e um servidor qualquer).
Rodam no próprio processo, em 127.0.0.1 e portas livres. Compartilhados com frontend/tests."""

from __future__ import annotations

import gzip
import json
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SSID_TESTE = "RedeTeste_24G"
SENHA_TESTE = "senha-de-teste-123"      # só existe nos testes


class _Servidor:
    """ThreadingHTTPServer numa porta livre de 127.0.0.1, encerrado no fim do teste."""

    def __init__(self, handler):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.httpd.daemon_threads = True
        self.porta = self.httpd.server_address[1]
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()
        self.ativo = True

    def parar(self):
        if self.ativo:
            self.ativo = False
            self.httpd.shutdown()
            self.httpd.server_close()


class SonoffDiySimulado:
    """API DIY (/zeroconf/*). modelo "r2" (MINI/MINIR2) ou "r3" (multicanal)."""

    def __init__(self, deviceid="1000abcdef", modelo="r2", exige_id=True, erro=0, data_como_texto=False):
        self.deviceid, self.modelo, self.exige_id = deviceid, modelo, exige_id
        self.erro, self.data_como_texto = erro, data_como_texto
        self.chamadas: list[tuple[str, dict, float]] = []
        if modelo == "r3":
            self.estado = {"switches": [{"switch": "off", "outlet": i} for i in range(4)],
                           "configure": [{"startup": "off", "outlet": i} for i in range(4)]}
        else:
            self.estado = {"switch": "off", "startup": "off", "pulse": "off", "pulseWidth": 500,
                           "otaUnlock": False}
        self.estado.update(deviceid=deviceid, fwVersion="3.5.0", ssid=SSID_TESTE,
                           bssid="aa:bb:cc:dd:ee:ff", signalStrength=-55)
        sim = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                cmd = self.path.rsplit("/", 1)[-1]
                sim.chamadas.append((cmd, corpo, time.monotonic()))
                resposta = sim.responder(cmd, corpo)
                bruto = json.dumps(resposta).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(bruto)))
                self.end_headers()
                self.wfile.write(bruto)

        self.servidor = _Servidor(H)
        self.porta = self.servidor.porta

    def responder(self, cmd, corpo):
        d, r = corpo.get("data", {}), {"seq": len(self.chamadas), "error": 0}
        if self.erro:
            r["error"] = self.erro
        elif self.exige_id and str(corpo.get("deviceid", "")).lower() != self.deviceid:
            r["error"] = 404
        elif cmd == "info":
            r["data"] = json.dumps(self.estado) if self.data_como_texto else self.estado
        elif cmd == "switch" and self.modelo == "r2":
            self.estado["switch"] = d["switch"]
        elif cmd == "switches" and self.modelo == "r3":
            for s in d["switches"]:
                self.estado["switches"][s["outlet"]]["switch"] = s["switch"]
        elif cmd == "startup" and self.modelo == "r2":
            self.estado["startup"] = d["startup"]
        elif cmd == "startups" and self.modelo == "r3":
            if len(d.get("configure", [])) != 4:
                r["error"] = 400
            else:
                self.estado["configure"] = d["configure"]
        elif cmd == "signal_strength":
            r["data"] = {"signalStrength": self.estado["signalStrength"]}
        elif cmd == "wifi":
            self.estado["ssid"] = d["ssid"]
        else:
            r["error"] = 422
        return r


# Página igual à do aparelho real (firmware 3.5.0): sem <form>, envio por JavaScript a /ap_diy.
PAGINA_DIY_REAL = b"""<!DOCTYPE html><html><head><title>Log In</title><script>
var r={postMsg:function(t,e){return fetch("http://10.10.7.1/ap_diy",{method:"POST",
headers:{"Content-Type":"application/json"},body:JSON.stringify({ssid:t,password:e})})},
postReport:function(t,e){return fetch("https://apia.coolkit.cn/report/ops_mode",{method:"POST"})}};
</script></head><body><div>Sonoff</div><div>Welcome to DIY mode</div>
<input type="text" id="input-net-ssid"><input type="text" id="input-net-password">
<div id="setup-save">Save</div></body></html>"""

PAGINA_FORM = b"""<html><body><h3>Sonoff</h3><form method="post" action="/">
SSID <input type="text" name="ssid"> Password <input type="password" name="password">
<input type="hidden" name="extra" value="1"><input type="submit" name="save" value="Save"></form></body></html>"""

PAGINA_DESCONHECIDA = b"""<html><body><h3>Wi-Fi setup</h3><input id="a"><input id="b">
<button onclick="enviar()">Save</button></body></html>"""


class SonoffApSimulado:
    """Sonoff em modo AP. modo: "diy" (formato real, gzip + /ap_diy), "form" ou "desconhecido".
    Reproduz o defeito visto no aparelho real: depois de GET /device, derruba as conexões.
    Ao aceitar os dados, encerra o servidor (a rede ITEAD some)."""

    def __init__(self, modo="diy", erro_ap_diy=0, deviceid="1000abcdef"):
        self.modo, self.erro_ap_diy, self.deviceid = modo, erro_ap_diy, deviceid
        self.pedidos: list[str] = []
        self.recebido: dict | None = None
        self.envenenado = False
        sim = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _resetar(self):
                sim.pedidos.append(f"RESET {self.command} {self.path}")
                self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                                           b"\x01\x00\x00\x00\x00\x00\x00\x00")
                self.connection.close()

            def _enviar(self, bruto, tipo="text/html", status=200):
                self.send_response(status)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(bruto)))
                self.end_headers()
                self.wfile.write(bruto)

            def do_GET(self):
                if sim.envenenado:
                    return self._resetar()
                sim.pedidos.append(f"GET {self.path} UA={self.headers.get('User-Agent', '')}")
                if self.path == "/device":
                    sim.envenenado = True
                    return self._enviar(json.dumps({"deviceid": sim.deviceid}).encode(), "application/json")
                if sim.modo == "diy":
                    return self._enviar(gzip.compress(PAGINA_DIY_REAL))     # sem Content-Encoding, como o real
                return self._enviar(PAGINA_FORM if sim.modo == "form" else PAGINA_DESCONHECIDA)

            def do_POST(self):
                if sim.envenenado:
                    return self._resetar()
                sim.pedidos.append(f"POST {self.path}")
                bruto = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
                if self.path == "/ap_diy" and sim.modo == "diy":
                    if sim.erro_ap_diy:
                        return self._enviar(json.dumps({"error": sim.erro_ap_diy}).encode(), "application/json")
                    j = json.loads(bruto)
                    sim.recebido = {"ssid": j.get("ssid"), "senha": j.get("password"), "via": "ap_diy"}
                    self._enviar(json.dumps({"error": 0, "deviceid": sim.deviceid, "sign": "x"}).encode(),
                                 "application/json")
                elif self.path == "/" and sim.modo == "form":
                    d = urllib.parse.parse_qs(bruto)
                    sim.recebido = {"ssid": d.get("ssid", [""])[0], "senha": d.get("password", [""])[0],
                                    "via": "form", "campos": sorted(d)}
                    self._enviar(b"ok")
                else:
                    return self._enviar(b"", status=404)
                threading.Thread(target=sim.sair_do_ap, daemon=True).start()

        self.servidor = _Servidor(H)
        self.porta = self.servidor.porta

    def sair_do_ap(self):
        time.sleep(0.1)
        self.servidor.parar()


class NaoSonoffSimulado:
    """Servidor qualquer (ex.: portal ou proxy) que responde HTML a tudo."""

    def __init__(self):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _html(self):
                bruto = b"<html><body>Portal da rede</body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(bruto)))
                self.end_headers()
                self.wfile.write(bruto)

            do_GET = do_POST = _html

        self.servidor = _Servidor(H)
        self.porta = self.servidor.porta
