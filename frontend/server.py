#!/usr/bin/env python3
"""Sonoff DIY Studio: interface web local para configurar e gerenciar os Sonoff.

Uso (na pasta do projeto):
  .venv/bin/python frontend/server.py                 abre http://127.0.0.1:8765 no navegador
  .venv/bin/python frontend/server.py --porta 9000
  .venv/bin/python frontend/server.py --sem-navegador

Só biblioteca padrão do Python. Atende apenas este computador (127.0.0.1).
O banco fica em frontend/data/sonoff.db.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
import webbrowser
from pathlib import Path

PASTA = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA))

from backend.api import Aplicacao, criar_servidor  # noqa: E402
from backend.servicos import Config, Servicos  # noqa: E402


def main(argv=None) -> int:
    os.umask(0o077)          # banco, log e arquivos gerados: só o seu usuário lê
    p = argparse.ArgumentParser(description="Sonoff DIY Studio (interface web local)")
    p.add_argument("--porta", type=int, default=8765, help="porta local (padrão 8765)")
    p.add_argument("--banco", default=str(PASTA / "data" / "sonoff.db"), help="arquivo SQLite")
    p.add_argument("--rede", default=None, help="faixa para procurar, ex.: 192.168.15.0/24")
    p.add_argument("--intervalo", type=float, default=15.0, help="segundos entre leituras do monitor")
    p.add_argument("--sem-navegador", action="store_true", help="não abrir o navegador")
    p.add_argument("--sem-monitor", action="store_true", help="não ler os aparelhos em segundo plano")
    args = p.parse_args(argv)

    servicos = Servicos(Config(banco=Path(args.banco), rede=args.rede, intervalo_monitor=args.intervalo))
    importados = servicos.importar_mysonoff()
    app = Aplicacao(servicos)
    try:
        servidor = criar_servidor(app, args.porta)
    except OSError as e:
        print(f"Não consegui usar a porta {args.porta} ({e}). Tente --porta 8766.")
        return 1
    url = f"http://127.0.0.1:{args.porta}/"
    print(f"\n  Sonoff DIY Studio em {url}")
    if importados:
        print(f"  {importados} aparelho(s) importado(s) do mysonoff.md")
    print("  Ctrl+C para encerrar.\n")
    if not args.sem_monitor:
        servicos.iniciar_monitor()
    if not args.sem_navegador:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    def ao_terminar(signum, frame):            # "studio.sh stop" envia SIGTERM: encerra como no Ctrl+C
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, ao_terminar)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\n  Encerrando...")
    finally:
        servicos.parar()
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
