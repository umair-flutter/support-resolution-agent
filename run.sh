#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { python3 -m venv .venv; .venv/bin/python -m pip install -q -r requirements-dev.txt; }
case "$1" in
  test) exec .venv/bin/python -m pytest -q ;;
  eval) exec .venv/bin/python eval/run_eval.py ;;
  *) exec .venv/bin/python -m uvicorn app.main:factory --factory --host 127.0.0.1 --port 8101 ;;
esac
