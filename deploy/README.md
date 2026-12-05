# Deployment (task Z8)

One Docker Compose stack (guide 4.2): `proxy` (Caddy), `api`, `worker` (the same image as `api`, started as
`python -m app.worker`) and `db` (PostgreSQL). The local model (vLLM) runs elsewhere and is reached by URL
(`VLLM_BASE_URL`, `VLLM_KEY`).

```
browser ──80/443──► proxy (Caddy: serves the frontend, forwards /api to api, HTTPS with a domain)
                     ├─ api      FastAPI
                     ├─ worker   live settings switch, background jobs
                     └─ db       PostgreSQL (internal network only)
```

- **Names**: the Compose project is `scholarmind` (containers `scholarmind-api-1`, ..., volumes
  `scholarmind_db-data`, ...), whatever the folder is called; the images are `scholarmind-api` (api and
  worker) and `scholarmind-proxy`. The database user and name inside the stack stay `tutor`. **An existing
  stack keeps its data only under its old project name**: set `COMPOSE_PROJECT_NAME=pact` in `.env` for a
  stack started with the PACT version (X9r, until X9s), or the folder name (for example `hybrid-ai-tutor`) for
  one started before X9; a stack started with the earlier ScholarMind version (X9, until X9r) already uses
  `scholarmind`. Check with `docker volume ls` before the first start. Without it Compose creates new, empty
  `scholarmind_*` volumes.
- **Networks**: `public` (proxy, api, worker) and `internal` (`internal: true`: db, api, worker). Only the proxy
  publishes ports; the database is not reachable from outside the stack.
- **Local**: `docker compose up --build` → <http://localhost:8080> (plain HTTP). `docker-compose.override.yml` is
  loaded automatically and exposes the database on `127.0.0.1:5432` for a backend or tests on the host.
- **Production**: set `SITE_ADDRESS=<domain>`, `HTTP_PORT=80`, `HTTPS_PORT=443` and `POSTGRES_PASSWORD` in
  `.env`, then run only the main file, so the database is not exposed:

  ```bash
  docker compose -f docker-compose.yml up -d --build
  ```

  Caddy obtains and renews the certificate itself (ports 80 and 443 must reach the host); certificates are kept
  in the `caddy-data` volume.
- **Files**: `Caddyfile` (proxy and web server; security headers; no buffering for streamed answers),
  `proxy.Dockerfile` (builds the frontend and serves it with Caddy).

## One container (task V10)

For hosts that run plain `docker run` instead of Compose: `deploy/single/` builds one image with the api, the
worker and Caddy with the frontend, started in that order by `entrypoint.sh` (the api first, it applies the
migrations). The database is outside, for example Amazon RDS for PostgreSQL 16.

```bash
docker build -f backend/Dockerfile -t scholarmind-api .
docker build -f deploy/single/Dockerfile -t scholarmind .
docker run -d --name scholarmind --restart unless-stopped -p 8080:8080 \
  -e DATABASE_URL=postgresql+psycopg://<user>@<host>:5432/<db> -e PGPASSWORD=<password> \
  --env-file .env -v /srv/scholarmind:/app/var scholarmind
```

- **Names** (X9s): the image and the container are `scholarmind`, built on `scholarmind-api`. A host that ran
  the PACT version (V10 until X9s) keeps its files only with the same host folder: keep
  `-v /srv/pact:/app/var` there (or move the folder), and remove the old `pact` container first.

- **Same behaviour as Compose**: the Caddyfile is made from `deploy/Caddyfile` at build time
  (`make_caddyfile.py`): the same headers, upload limit and streaming. The production settings of
  `docker-compose.prod.yml` are the image's defaults (`AUTH__COOKIE_SECURE=true`, `API__V1_ENABLED=false`).
- **Address**: `SITE_ADDRESS=:8080` (default) serves plain HTTP for a load balancer that terminates HTTPS; its
  idle timeout must be at least 180 s (streamed answers). A domain name makes Caddy obtain the certificate
  itself; publish ports 80 and 443 then.
- **Client address**: `X-Forwarded-For` is trusted only from private addresses (the load balancer), read right
  to left; the api listens on 127.0.0.1 and gets that one address, so the login limits count real clients.
- **One volume**, `/app/var` (course files, indexes, exports, certificates), owned by user 10001.
- **Exactly one container per database** (docs/OPERATIONS.md section 1).
- Health: the api answers and the worker's heartbeat is fresh (`healthcheck.sh`). If any of the three
  processes stops, the container exits, so `--restart` or ECS starts it again.

## Monitoring and security scans (task Z13, part 1)

**Metrics.** The api container serves Prometheus metrics at `GET /metrics` (port 8000 inside the stack). The
api publishes no port on the host and the web proxy forwards only `/api/*`, so `/metrics` is not reachable from
outside. A Prometheus container in the stack scrapes `http://api:8000/metrics`:

| Metric | Labels | Meaning |
|---|---|---|
| `tutor_http_requests_total` | `method`, `route`, `status` | requests by route template (`/api/v2/courses/{course_id}`), never by ID |
| `tutor_http_request_duration_seconds` | `method`, `route` | request duration histogram |
| `tutor_component_version` | none | system settings version the process runs (course-structure.md 6.5) |
| `tutor_content_version` | none | content version of the served course |
| `tutor_process_component_version` | `process`, `kind` | settings version of every live api and worker process (from their heartbeats; the worker has no `/metrics` of its own) |

Values are per process; with several uvicorn workers, scrape each one or sum them. Prometheus, alerts and
Grafana: the next section.

**Scans in CI** (`.github/workflows/ci.yml`):

| Scan | Where | Fails the build when |
|---|---|---|
| `bandit` (code, medium and high) | backend job | a finding not in `backend/.bandit-baseline.json` |
| `pip-audit` (installed Python packages) | backend job | an advisory not in `backend/.pip-audit-ignore` |
| `npm audit` (production dependencies) | frontend job | a high or critical advisory |
| `npm audit` (development tools) | frontend job | never (report only) |
| Trivy (built images, HIGH and CRITICAL with a fix) | docker job | never (report only) |

Every entry in the baseline and the ignore list has its reason and its owner. Remove an entry when its fix is
merged.

## Prometheus, alerts and Grafana (task Z13, part 2)

Files in `deploy/monitoring/`; the services are in `docker-compose.yml` under the profile `monitoring`, so they
start only when asked:

```bash
# in .env: GRAFANA_ADMIN_PASSWORD=<a long password>   (Grafana refuses to start without it)
docker compose -f docker-compose.yml --profile monitoring up -d
ssh -L 3000:127.0.0.1:3000 <host>    # then open http://localhost:3000 (user admin)
```

| File | What |
|---|---|
| `prometheus.yml` | scrapes `api:8000/metrics` every 15 s; vLLM from `targets/vllm.yml` |
| `targets/vllm.yml` | the vLLM server(s) as `host:port` (empty until the test host exists; reloaded by itself) |
| `alerts.yml` | api down, more than 5% server errors, 95th percentile above a minute, more than 50 failed logins in 10 minutes, live processes (api and worker) on different settings versions, vLLM down, more than 10 requests waiting for vLLM |
| `alertmanager.yml` | no receiver yet: alerts show in Alertmanager and Prometheus; add e-mail or Teams there once chosen |
| `grafana/` | the Prometheus data source and the "Tutor overview" dashboard (requests, errors, durations, failed logins and limits, settings versions, vLLM queue and tokens) |

Only Grafana publishes a port, on `127.0.0.1` of the host. Prometheus keeps 30 days. CI checks the files with
`promtool` and `amtool`, and `backend/tests/test_monitoring_config.py` checks that every metric they use exists.

## Web search (task T13)

`docker compose -f docker-compose.yml --profile searxng up -d` adds a self-hosted SearXNG (`searxng`, settings in
`deploy/searxng/settings.yml`, pinned image). It publishes no port and only the api calls it. Set
`SEARXNG_SECRET` and `WEBSEARCH__PROVIDER=searxng` in `.env`; the other modes (`off`, `api`) and the allowed
sites are in [docs/WEB_SEARCH.md](../docs/WEB_SEARCH.md).
