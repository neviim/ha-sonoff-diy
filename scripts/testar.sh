#!/usr/bin/env bash
# Roda todos os testes do projeto.
#   scripts/testar.sh          script + frontend + integração do Home Assistant
#   scripts/testar.sh rapido   só script + frontend (sem o ambiente do HA)
set -u
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ" || exit 1
falhou=0

echo "== script sonoff.py + frontend (Sonoff DIY Studio) + módulo Matter"
PY="$RAIZ/.venv/bin/python"; [ -x "$PY" ] || PY="$(command -v python3)"
"$PY" -m pytest -q || falhou=1

if [ "${1:-}" != "rapido" ]; then
  echo
  echo "== integração do Home Assistant (custom_components/sonoff_diy)"
  if [ -x "$RAIZ/.venv-ha/bin/python" ]; then
    "$RAIZ/.venv-ha/bin/python" -m pytest -c tests_ha/pytest.ini --rootdir . tests_ha -q || falhou=1
  else
    echo "  ambiente .venv-ha não encontrado. Crie com:"
    echo "    uv venv --python 3.14 .venv-ha && uv pip install --python .venv-ha/bin/python -r requirements-ha-test.txt"
    falhou=1
  fi
fi

echo
[ "$falhou" = 0 ] && echo "TODOS OS TESTES PASSARAM" || echo "HÁ FALHAS (veja acima)"
exit "$falhou"
