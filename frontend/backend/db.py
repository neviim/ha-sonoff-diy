"""Banco local SQLite: cadastro dos Sonoff, leituras (sinal/estado), eventos e configurações.

A senha do Wi-Fi NUNCA é gravada aqui. Uma conexão por operação (seguro entre threads).
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS dispositivos (
    id                  TEXT PRIMARY KEY,
    apelido             TEXT,
    local               TEXT,
    observacoes         TEXT,
    modelo              TEXT,
    firmware            TEXT,
    ip                  TEXT,
    porta               INTEGER DEFAULT 8081,
    ssid                TEXT,
    bssid               TEXT,
    mac                 TEXT,
    ip_reservado        INTEGER DEFAULT 0,
    rssi                INTEGER,
    estado              TEXT,
    inicial             TEXT,
    pulso               TEXT,
    pulso_ms            INTEGER,
    multicanal          INTEGER DEFAULT 0,
    online              INTEGER DEFAULT 0,
    ultimo_erro         TEXT,
    ultimo_contato      REAL,
    configurado_em      REAL,
    metodo_configuracao TEXT,
    criado_em           REAL,
    atualizado_em       REAL
);
CREATE TABLE IF NOT EXISTS leituras (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dispositivo TEXT NOT NULL,
    rssi        INTEGER,
    estado      TEXT,
    online      INTEGER,
    criado_em   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_leituras ON leituras (dispositivo, criado_em);
CREATE TABLE IF NOT EXISTS eventos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    dispositivo TEXT,
    tipo        TEXT NOT NULL,
    mensagem    TEXT NOT NULL,
    criado_em   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_eventos ON eventos (dispositivo, criado_em);
CREATE TABLE IF NOT EXISTS configuracoes (
    id          TEXT PRIMARY KEY,
    dispositivo TEXT,
    status      TEXT NOT NULL,
    etapas      TEXT NOT NULL,
    log         TEXT NOT NULL,
    criado_em   REAL NOT NULL,
    terminado_em REAL
);
"""

CAMPOS_USUARIO = ("apelido", "local", "observacoes", "mac", "ip_reservado")
CAMPOS_TECNICOS = ("modelo", "firmware", "ip", "porta", "ssid", "bssid", "rssi", "estado", "inicial",
                   "pulso", "pulso_ms", "multicanal", "online", "ultimo_erro", "ultimo_contato",
                   "configurado_em", "metodo_configuracao")
MAX_LEITURAS = 720          # por aparelho (~3 h com leitura a cada 15 s)


class Banco:
    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self._escrita = threading.Lock()
        with self._con() as con:
            con.executescript(ESQUEMA)

    def _con(self):
        con = sqlite3.connect(self.caminho, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    # ------------------------------------------------------------ dispositivos
    def listar(self) -> list[dict]:
        with self._con() as con:
            linhas = con.execute("SELECT * FROM dispositivos ORDER BY COALESCE(apelido, id)").fetchall()
        return [dict(l) for l in linhas]

    def obter(self, devid: str) -> dict | None:
        with self._con() as con:
            linha = con.execute("SELECT * FROM dispositivos WHERE id = ?", (devid.lower(),)).fetchone()
        return dict(linha) if linha else None

    def salvar_tecnico(self, devid: str, **campos) -> dict:
        """Cria ou atualiza os dados técnicos. Nunca toca nos campos do usuário."""
        devid = devid.lower()
        campos = {k: v for k, v in campos.items() if k in CAMPOS_TECNICOS}
        agora = time.time()
        with self._escrita, self._con() as con:
            existe = con.execute("SELECT 1 FROM dispositivos WHERE id = ?", (devid,)).fetchone()
            if not existe:
                con.execute("INSERT INTO dispositivos (id, criado_em, atualizado_em) VALUES (?, ?, ?)",
                            (devid, agora, agora))
            if campos:
                sets = ", ".join(f"{k} = ?" for k in campos)
                con.execute(f"UPDATE dispositivos SET {sets}, atualizado_em = ? WHERE id = ?",
                            (*campos.values(), agora, devid))
        return self.obter(devid)

    def salvar_usuario(self, devid: str, **campos) -> dict | None:
        """Atualiza só os campos editáveis pelo usuário."""
        campos = {k: v for k, v in campos.items() if k in CAMPOS_USUARIO}
        if not self.obter(devid):
            return None
        if "ip_reservado" in campos:
            campos["ip_reservado"] = 1 if campos["ip_reservado"] else 0
        for k in ("apelido", "local", "observacoes", "mac"):
            if k in campos:
                campos[k] = (str(campos[k]).strip() or None) if campos[k] is not None else None
        if campos:
            sets = ", ".join(f"{k} = ?" for k in campos)
            with self._escrita, self._con() as con:
                con.execute(f"UPDATE dispositivos SET {sets}, atualizado_em = ? WHERE id = ?",
                            (*campos.values(), time.time(), devid.lower()))
        return self.obter(devid)

    def remover(self, devid: str) -> bool:
        with self._escrita, self._con() as con:
            n = con.execute("DELETE FROM dispositivos WHERE id = ?", (devid.lower(),)).rowcount
            con.execute("DELETE FROM leituras WHERE dispositivo = ?", (devid.lower(),))
        return n > 0

    # ------------------------------------------------------------ leituras
    def registrar_leitura(self, devid: str, rssi, estado, online: bool) -> None:
        devid = devid.lower()
        with self._escrita, self._con() as con:
            con.execute("INSERT INTO leituras (dispositivo, rssi, estado, online, criado_em) VALUES (?,?,?,?,?)",
                        (devid, rssi, estado, 1 if online else 0, time.time()))
            con.execute("""DELETE FROM leituras WHERE dispositivo = ? AND id NOT IN
                           (SELECT id FROM leituras WHERE dispositivo = ? ORDER BY id DESC LIMIT ?)""",
                        (devid, devid, MAX_LEITURAS))

    def leituras(self, devid: str, limite: int = 120) -> list[dict]:
        with self._con() as con:
            linhas = con.execute("""SELECT rssi, estado, online, criado_em FROM leituras WHERE dispositivo = ?
                                    ORDER BY id DESC LIMIT ?""", (devid.lower(), limite)).fetchall()
        return [dict(l) for l in reversed(linhas)]

    # ------------------------------------------------------------ eventos
    def evento(self, tipo: str, mensagem: str, devid: str | None = None) -> None:
        with self._escrita, self._con() as con:
            con.execute("INSERT INTO eventos (dispositivo, tipo, mensagem, criado_em) VALUES (?,?,?,?)",
                        (devid.lower() if devid else None, tipo, mensagem, time.time()))

    def eventos(self, devid: str | None = None, limite: int = 50) -> list[dict]:
        with self._con() as con:
            if devid:
                linhas = con.execute("SELECT * FROM eventos WHERE dispositivo = ? ORDER BY id DESC LIMIT ?",
                                     (devid.lower(), limite)).fetchall()
            else:
                linhas = con.execute("SELECT * FROM eventos ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
        return [dict(l) for l in linhas]

    # ------------------------------------------------------------ histórico de configurações
    def salvar_configuracao(self, job: dict) -> None:
        with self._escrita, self._con() as con:
            con.execute("""INSERT INTO configuracoes (id, dispositivo, status, etapas, log, criado_em, terminado_em)
                           VALUES (?,?,?,?,?,?,?)
                           ON CONFLICT(id) DO UPDATE SET dispositivo=excluded.dispositivo, status=excluded.status,
                           etapas=excluded.etapas, log=excluded.log, terminado_em=excluded.terminado_em""",
                        (job["id"], job.get("deviceid"), job["status"], json.dumps(job["etapas"], ensure_ascii=False),
                         json.dumps(job["log"], ensure_ascii=False), job["criado_em"], job.get("terminado_em")))

    def configuracoes(self, limite: int = 20) -> list[dict]:
        with self._con() as con:
            linhas = con.execute("SELECT * FROM configuracoes ORDER BY criado_em DESC LIMIT ?", (limite,)).fetchall()
        saida = []
        for l in linhas:
            d = dict(l)
            d["etapas"], d["log"] = json.loads(d["etapas"]), json.loads(d["log"])
            saida.append(d)
        return saida
