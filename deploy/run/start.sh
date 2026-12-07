#!/bin/bash
# The backend container (task Z28): the api and the worker in one container, next to the frontend container
# and the database. The api starts first (it applies the database migrations), the worker once the api answers.
# When either stops, the other is stopped too and the container exits, so Docker (--restart unless-stopped) or
# the orchestrator starts it again.
set -u
pids=()
stop() { kill -TERM "${pids[@]}" 2>/dev/null; }
trap stop TERM INT

# Port 8000 must be reachable from the frontend container only, which sets X-Forwarded-For to the one client
# address it resolved; FORWARDED_ALLOW_IPS narrows the addresses trusted for it (for example the frontend's
# subnet) where other hosts share the network.
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers \
  --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}" &
api=$!
pids+=("$api")
until python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)" \
    2>/dev/null; do
  if ! kill -0 "$api" 2>/dev/null; then
    echo "start: the api stopped while starting" >&2
    exit 1
  fi
  sleep 2
done

python -m app.worker &
pids+=("$!")
echo "start: api and worker are running"

wait -n
status=$?
echo "start: a process stopped (status $status); stopping the other" >&2
stop
wait
exit $(( status == 0 ? 1 : status ))
