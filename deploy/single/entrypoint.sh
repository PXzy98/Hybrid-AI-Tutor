#!/bin/bash
# Starts the three processes of the single container (task V10): the api first (it applies the database
# migrations), then the worker and the web server, as in Compose. When any of them stops, the others are
# stopped too and the container exits, so Docker (--restart) or ECS starts it again.
set -u
pids=()
stop() { kill -TERM "${pids[@]}" 2>/dev/null; }
trap stop TERM INT

# only Caddy reaches the api, and it sends one X-Forwarded-For value: the client address it resolved
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1 &
api=$!
pids+=("$api")
until python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)" \
    2>/dev/null; do
  if ! kill -0 "$api" 2>/dev/null; then
    echo "entrypoint: the api stopped while starting" >&2
    exit 1
  fi
  sleep 2
done

python -m app.worker &
pids+=("$!")
caddy run --config /etc/caddy/Caddyfile --adapter caddyfile &
pids+=("$!")
echo "entrypoint: api, worker and web server are running (site ${SITE_ADDRESS})"

wait -n
status=$?
echo "entrypoint: a process stopped (status $status); stopping the others" >&2
stop
wait
exit $(( status == 0 ? 1 : status ))
