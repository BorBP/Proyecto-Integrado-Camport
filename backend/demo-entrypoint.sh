#!/bin/sh
set -eu

# Cada instancia parte de los datos iniciales y pierde los cambios al apagarse.
cp seed.sqlite3 /tmp/camport.sqlite3
export DATABASE_URL=sqlite:////tmp/camport.sqlite3
export SIMULATOR_API_URL="http://localhost:${PORT}/api"
export SIMULATOR_WS_URL="ws://localhost:${PORT}/ws/telemetria/"
SIMULATOR_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export SIMULATOR_PASSWORD

# Reintenta siempre: un visitante puede borrar la cuenta del simulador o sus animales.
run_simulator() {
    while true; do
        python manage.py ensure_simulator_user > /dev/null || true
        python manage.py simulate_collars > /dev/null || true
        sleep 3
    done
}
run_simulator &

exec daphne -b 0.0.0.0 -p "$PORT" ganadoproject.asgi:application
