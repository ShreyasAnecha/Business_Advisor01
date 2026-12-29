#!/usr/bin/env bash
# Runs the Python API privately on port 8000 and the website on $PORT. If either stops, so does the
# container, and the host restarts it. Use one API worker: the AI limits are kept in memory.
set -euo pipefail
python -m uvicorn udyog.api:app --host 127.0.0.1 --port 8000 --workers 1 &
HOSTNAME=0.0.0.0 PORT="${PORT:-10000}" NODE_OPTIONS="--max-old-space-size=160" node web/server.js &
wait -n
exit 1
