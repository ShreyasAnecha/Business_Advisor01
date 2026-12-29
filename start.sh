#!/usr/bin/env bash
# Runs the Python API privately on port 8000 and the website on $PORT. Use one API worker: the AI
# limits are kept in memory.
set -uo pipefail

# Stop at once when the host asks. Without this the container ignores the request until it is killed.
trap 'trap "" TERM INT; kill 0; wait; exit 0' TERM INT

# If the API stops, start it again here: that is much faster than the host restarting the container,
# and the website stays up meanwhile. After 5 quick failures give up, so the host shows a failed deploy.
api() {
  local failures=0 started
  while [ "$failures" -lt 5 ]; do
    started=$SECONDS
    python -m uvicorn udyog.api:app --host 127.0.0.1 --port 8000 --workers 1
    echo "The API stopped with code $?. Starting it again."
    if [ $((SECONDS - started)) -lt 120 ]; then failures=$((failures + 1)); else failures=1; fi
    sleep 2
  done
}

api &
HOSTNAME=0.0.0.0 PORT="${PORT:-10000}" NODE_OPTIONS="--max-old-space-size=160" node web/server.js &
wait -n
exit 1
