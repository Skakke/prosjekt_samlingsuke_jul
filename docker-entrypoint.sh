#!/bin/sh
# Oppstart av app-containeren:
#   1. oppdater databaseskjemaet (Alembic)
#   2. fyll inn startdata hvis SEED_DATA=1 (trygt å kjøre flere ganger)
#   3. start webserveren
set -e

echo "Kjører databasemigreringer ..."
alembic upgrade head

if [ "${SEED_DATA:-1}" = "1" ]; then
    echo "Fyller inn startdata ..."
    python -m avvik_banenor.seed
fi

echo "Starter appen på port 8000 ..."
exec fastapi run src/avvik_banenor/main.py --host 0.0.0.0 --port 8000
