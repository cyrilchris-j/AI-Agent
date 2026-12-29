#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PYTHONPATH=backend
export PYTHONDONTWRITEBYTECODE=1
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
if ! cmp -s backend/requirements.txt .venv/traceroot-requirements; then
    .venv/bin/python -m pip install -r backend/requirements.txt
    cp backend/requirements.txt .venv/traceroot-requirements
fi
if ! cmp -s package-lock.json node_modules/.traceroot-lock; then
    npm ci
    cp package-lock.json node_modules/.traceroot-lock
fi
npm run build
exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
