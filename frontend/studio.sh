#!/usr/bin/env bash
# Sonoff DIY Studio — controle do servidor local.
#
# Uso:  frontend/studio.sh {start|stop|restart|status|kill}
#
#   start    inicia em segundo plano e espera responder
#   stop     encerra de forma limpa (SIGTERM; espera até 10 s)
#   restart  stop + start
#   status   mostra se está rodando, PID, endereço, tempo no ar e aparelhos
#   kill     força o encerramento (SIGKILL), inclusive de processos órfãos na porta
#
# Variáveis opcionais:
#   STUDIO_PORTA=8765        porta local
#   STUDIO_BANCO=caminho     arquivo SQLite (padrão: frontend/data/sonoff.db)
#   STUDIO_ABRIR=1           abre o navegador ao iniciar
#   STUDIO_ARGS="--rede 192.168.15.0/24"   opções extras do server.py

set -u

PASTA="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(dirname "$PASTA")"
DADOS="$PASTA/data"
PIDFILE="$DADOS/studio.pid"
LOG="$DADOS/studio.log"
PORTA="${STUDIO_PORTA:-8765}"
URL="http://127.0.0.1:$PORTA/"

if [ -x "$RAIZ/.venv/bin/python" ]; then PY="$RAIZ/.venv/bin/python"; else PY="$(command -v python3)"; fi

cor() { if [ -t 1 ]; then printf '\033[%sm%s\033[0m' "$1" "$2"; else printf '%s' "$2"; fi; }
ok()    { echo "  $(cor '32' '●') $*"; }
aviso() { echo "  $(cor '33' '●') $*"; }
erro()  { echo "  $(cor '31' '●') $*" >&2; }

# processo é mesmo o servidor do Studio: um python rodando ESTE frontend/server.py
e_studio() {
  ps -p "$1" -o command= 2>/dev/null | grep -Eiq "python[0-9.]*[^ ]* .*${PASTA}/server\.py( |$)"
}

# PID gravado, mas só se o processo ainda existir e for mesmo o server.py
pid_atual() {
  [ -f "$PIDFILE" ] || return 1
  local pid; pid="$(cat "$PIDFILE" 2>/dev/null)"
  [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && e_studio "$pid" || return 1
  echo "$pid"
}

# processos server.py ouvindo na porta (pega também os iniciados fora deste script)
pids_na_porta() {
  lsof -nP -iTCP:"$PORTA" -sTCP:LISTEN -t 2>/dev/null | while read -r p; do
    e_studio "$p" && echo "$p"
  done
}

responde() { curl -s -m 2 -o /dev/null -w '%{http_code}' "${URL}api/estado" 2>/dev/null | grep -q '^200$'; }

iniciar() {
  local pid
  if pid="$(pid_atual)"; then aviso "já está rodando (PID $pid) em $URL"; return 0; fi
  if [ -n "$(pids_na_porta)" ]; then
    erro "a porta $PORTA já tem um Sonoff DIY Studio iniciado fora deste script (PID $(pids_na_porta | tr '\n' ' '))."
    erro "use '$0 kill' para encerrá-lo, ou STUDIO_PORTA=8766 $0 start"
    return 1
  fi
  if lsof -nP -iTCP:"$PORTA" -sTCP:LISTEN >/dev/null 2>&1; then
    erro "a porta $PORTA está em uso por outro programa. Use STUDIO_PORTA=8766 $0 start"
    return 1
  fi
  mkdir -p "$DADOS"
  local args=(--porta "$PORTA")
  [ "${STUDIO_ABRIR:-0}" = "1" ] || args+=(--sem-navegador)
  [ -n "${STUDIO_BANCO:-}" ] && args+=(--banco "$STUDIO_BANCO")
  # shellcheck disable=SC2206
  [ -n "${STUDIO_ARGS:-}" ] && args+=(${STUDIO_ARGS})
  {
    echo ""
    echo "===== $(date '+%d/%m/%Y %H:%M:%S') start (porta $PORTA)"
  } >> "$LOG"
  cd "$RAIZ" || return 1
  nohup "$PY" "$PASTA/server.py" "${args[@]}" >> "$LOG" 2>&1 &
  echo $! > "$PIDFILE"
  for _ in $(seq 1 40); do                 # espera até ~10 s
    if responde; then ok "iniciado (PID $(cat "$PIDFILE")) em $(cor '36' "$URL")"; return 0; fi
    if ! kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
      erro "o servidor encerrou ao iniciar. Últimas linhas do log ($LOG):"
      tail -n 15 "$LOG" | sed 's/^/      /' >&2
      rm -f "$PIDFILE"; return 1
    fi
    sleep 0.25
  done
  aviso "processo iniciado (PID $(cat "$PIDFILE")), mas ainda não respondeu. Veja: $LOG"
  return 1
}

parar() {
  local pid
  if ! pid="$(pid_atual)"; then
    rm -f "$PIDFILE"
    if [ -n "$(pids_na_porta)" ]; then
      aviso "não iniciado por este script, mas há um servidor na porta $PORTA (PID $(pids_na_porta | tr '\n' ' ')). Use '$0 kill'."
      return 1
    fi
    aviso "não está rodando"; return 0
  fi
  kill -TERM "$pid" 2>/dev/null
  for _ in $(seq 1 40); do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$PIDFILE"; echo "===== $(date '+%d/%m/%Y %H:%M:%S') stop" >> "$LOG"
      ok "encerrado (PID $pid)"; return 0
    fi
    sleep 0.25
  done
  erro "não encerrou em 10 s (PID $pid). Use '$0 kill' para forçar."
  return 1
}

forcar() {
  local alvos; alvos="$( { pid_atual; pids_na_porta; } 2>/dev/null | sort -u)"
  if [ -z "$alvos" ]; then rm -f "$PIDFILE"; aviso "nenhum processo para encerrar"; return 0; fi
  for p in $alvos; do kill -KILL "$p" 2>/dev/null && ok "processo $p encerrado à força"; done
  rm -f "$PIDFILE"
  echo "===== $(date '+%d/%m/%Y %H:%M:%S') kill ($(echo $alvos))" >> "$LOG"
}

situacao() {
  local pid
  echo "  Sonoff DIY Studio"
  if pid="$(pid_atual)"; then
    local tempo; tempo="$(ps -p "$pid" -o etime= | tr -d ' ')"
    if responde; then
      ok "rodando · PID $pid · no ar há $tempo · $(cor '36' "$URL")"
      local e; e="$(curl -s -m 3 "${URL}api/estado")"
      "$PY" - "$e" <<'PYEOF'
import json, sys
try:
    e = json.loads(sys.argv[1])
except ValueError:
    raise SystemExit
d = e.get("dispositivos", {})
env = e.get("env", {})
print(f"    aparelhos: {d.get('online', 0)}/{d.get('total', 0)} online")
print(f"    .env: {'rede ' + env['ssid'] if env.get('ssid') else 'não encontrado'}")
if e.get("configuracao_ativa"):
    print(f"    configuração em andamento: {e['configuracao_ativa']}")
PYEOF
    else
      aviso "processo ativo (PID $pid, há $tempo), mas não responde em $URL"
    fi
  else
    if [ -n "$(pids_na_porta)" ]; then
      aviso "rodando fora deste script na porta $PORTA (PID $(pids_na_porta | tr '\n' ' '))"
    else
      erro "parado"
      [ -f "$PIDFILE" ] && rm -f "$PIDFILE"
    fi
  fi
  echo "    log: $LOG"
  return 0
}

case "${1:-}" in
  start)   iniciar ;;
  stop)    parar ;;
  restart) parar; iniciar ;;
  status)  situacao ;;
  kill)    forcar ;;
  *) echo "Uso: $0 {start|stop|restart|status|kill}"; exit 2 ;;
esac
