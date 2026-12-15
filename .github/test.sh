#!/bin/sh
# Corre localmente las mismas pruebas que CI: backend con cobertura mínima y frontend.
set -eu
cd "$(dirname "$0")/.."

PYTHON=python
[ -x backend/.venv/bin/python ] && PYTHON=.venv/bin/python
export SECRET_KEY="${SECRET_KEY:-local-test-only-not-for-production}"
export DEBUG=False ALLOWED_HOSTS=localhost,127.0.0.1

cd backend
"$PYTHON" -m ruff check .
"$PYTHON" -m coverage run manage.py test
"$PYTHON" -m coverage report --fail-under=80 | tail -1
cd ../frontend
npm test
