# Deployment (task Z8)

One Docker Compose stack (guide 4.2): `proxy` (Caddy), `api`, `worker` (the same image as `api`, started as
`python -m app.worker`) and `db` (PostgreSQL). The local model (vLLM) runs elsewhere and is reached by URL
(`VLLM_BASE_URL`, `VLLM_KEY`).

Without Compose: one container (task V10) or two containers with `docker run` (task Z28), both below.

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
  `.env`, then run the main file with `docker-compose.prod.yml` and without the development override, so the
  database is not exposed, the session cookie is `Secure` and API v1 is off (`/api/v1/health` still answers):

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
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

## Two containers with docker run (task Z28)

For hosts that run plain `docker run`: a **frontend** container (Caddy with the built frontend) and a
**backend** container (the api and the worker), next to a **PostgreSQL 16** database (a `postgres:16`
container or a managed one such as Amazon RDS). Compose is not used; the images are built from the same
Dockerfiles as the stack, plus two thin ones in `deploy/run/`.

```
browser ──HTTPS──► [load balancer] ──► frontend :80   Caddy: frontend, security headers, /api → backend
                                         └──► backend :8000   api (applies the migrations) + worker
                                                 ├──► PostgreSQL 16 :5432
                                                 └──► vLLM (VLLM_BASE_URL), cloud model API
```

**Build** (repository root; the backend image takes 15 to 25 minutes the first time):

```bash
docker build -f backend/Dockerfile -t scholarmind-api .
docker build -f deploy/run/backend.Dockerfile -t scholarmind-backend .
docker build -f deploy/run/frontend.Dockerfile -t scholarmind-frontend .
```

**Run** on one host, with the database as a container (a managed database: leave out the `db` lines and point
`DATABASE_URL` at it):

```bash
docker network create scholarmind
docker run -d --name db --network scholarmind --restart unless-stopped \
  -e POSTGRES_USER=tutor -e POSTGRES_DB=tutor -e POSTGRES_PASSWORD=<password> \
  -v /srv/scholarmind/db:/var/lib/postgresql/data postgres:16-alpine
docker run -d --name backend --network scholarmind --restart unless-stopped \
  --env-file backend.env -v /srv/scholarmind/data:/app/var scholarmind-backend
docker run -d --name frontend --network scholarmind --restart unless-stopped \
  -p 8080:80 -e SITE_ADDRESS=:80 -e TRUSTED_PROXIES=private_ranges scholarmind-frontend
```

Only the frontend publishes a port. The backend and the database are reached by name on the `scholarmind`
network and publish none.

**Settings of the backend container** (`--env-file backend.env`; `.env.example` explains each):

| Variable | Value |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://tutor@db:5432/tutor` (no password in the URL) |
| `PGPASSWORD` | the database password |
| `VLLM_BASE_URL`, `VLLM_KEY` | the local model server (trusted local: it receives the original question text) |
| `CLOUD_BASE_URL`, `CLOUD_API_KEY`, `CLOUD_MODEL` | the cloud model (sanitized questions only); empty key: local only |
| `WEBSEARCH__PROVIDER` and its key | `openai` (`OPENAI_API_KEY`), `api` (`TAVILY_API_KEY`) or `off`; not `searxng` (Compose only) |
| `SETTINGS_ENCRYPTION_KEY` | encrypts API keys stored in the app; keep it with the database backups |
| `INSTRUCTOR_USERNAME`, `INSTRUCTOR_INITIAL_PASSWORD` | first account, created at the first start; changed at first login |
| `FORWARDED_ALLOW_IPS` | optional: addresses allowed to set `X-Forwarded-For` (default every address, see rule 2 below) |
| `LLM__CONNECTIONS__TRUSTED_LOCAL_HOSTS` | optional: hosts a trusted local model connection may use, as JSON (`["gpu.lab.example"]`); default the host of `VLLM_BASE_URL` |
| `LLM__CONNECTIONS__BLOCKED_NETWORKS` | optional: networks no model connection may reach, as JSON, e.g. the VPC range of the database (`["10.0.0.0/16"]`) |

**Writing `backend.env`** (found in the acceptance test of 2026-12-07):

- One `NAME=value` per line, **without quotes**. `docker run --env-file` keeps quotes as part of the value, so a
  value copied from a `.env` written as `VLLM_BASE_URL="http://..."` must lose its quotes.
- Make `SETTINGS_ENCRYPTION_KEY` with the built image (its entrypoint is not Python, so name it):
  ```bash
  docker run --rm --entrypoint python scholarmind-backend     -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- Keep `backend.env` readable by the deploying user only (`chmod 600`); never commit, paste or send it.

Set in the image, do not override: `DATA_DIR=/app/var`, `RAG__MATERIALS_DIR=/app/var/topics`,
`AUTH__COOKIE_SECURE=true`, `API__V1_ENABLED=false` (the production values of `docker-compose.prod.yml`).

**Settings of the frontend container** (`-e`):

| Variable | Value |
|---|---|
| `API_UPSTREAM` | where the backend is reached; default `backend:8000` (its container name on the network) |
| `SITE_ADDRESS` | `:80` (default): plain HTTP behind a load balancer that terminates HTTPS. A domain name: Caddy obtains the certificate itself; publish `-p 80:80 -p 443:443` and add `-v /srv/scholarmind/caddy:/data` |
| `TRUSTED_PROXIES` | `private_ranges` behind a load balancer in a private network (its `X-Forwarded-For` is read right to left, so the login limits count real clients); default `127.0.0.1/32`: the peer's address is the client's |

**Ports and volumes**

| Container | Port | Volume |
|---|---|---|
| frontend | 80 (and 443 with a domain name) | `/data` (certificates; only with a domain name) |
| backend | 8000, never published | `/app/var` (uploaded course files, indexes, exports), owned by user 10001 |
| db | 5432, never published | `/var/lib/postgresql/data` |

**Rules for whoever deploys it**

1. **The database is reachable from the backend only.** Compose ensured it with an internal network; here it is
   the user-defined network (no `-p` on the database) or, for a managed database, its security group.
2. **Port 8000 of the backend is reachable from the frontend only.** The api trusts `X-Forwarded-For`, which
   the frontend sets to the one client address it resolved; a client that reaches port 8000 directly could set
   it and get around the login limits. Where other hosts share the network, set `FORWARDED_ALLOW_IPS` to the
   frontend's address or subnet.
3. **Behind a load balancer** set `TRUSTED_PROXIES=private_ranges` on the frontend; without it every request
   seems to come from the load balancer and the login limits count all users together. The load balancer's idle
   timeout must be at least 180 s (streamed answers) and its health check `GET /api/v1/health`.
4. **Exactly one backend container per database**: no second replica and no auto scaling (login limits, the
   model gateway's queue and the web search cache live in the process; docs/OPERATIONS.md section 1).
5. **`/app/var` of the backend must persist** (a host folder, an EBS volume, or EFS on ECS). Without it the
   uploaded course material is lost at the next restart.
6. **Secrets only in the env file** given at run time (`--env-file`), never in an image or the repository
   (guide rule 6): `PGPASSWORD`, `VLLM_KEY`, `CLOUD_API_KEY`, the web search key, `SETTINGS_ENCRYPTION_KEY`.
7. **HTTPS is required**: the session cookie is `Secure`, so logins work only over HTTPS (at the load balancer
   or in the frontend with a domain name).
8. **The backend must reach the local model** at `VLLM_BASE_URL`. The deployment may use the lab's vLLM server
   as its trusted local connection (decision of Z, 2026-12-07; guide section 9); the network path to it is set
   up by the lab and the deployer.
9. **Backups**: the database (a `pg_dump`, or the managed database's snapshots) and `/app/var` together, with
   `SETTINGS_ENCRYPTION_KEY` kept apart. `scripts/backup.sh` and `restore.sh` are for the Compose stack only.

**After the first start** (checked in the acceptance test):

- `curl -fsS <address>/api/v1/health` answers; `<address>/` serves the web app and its response has a
  `Content-Security-Policy` header.
- `docker ps` shows a published port only on `frontend`.
- `docker logs backend | grep deployment` prints nothing (docs/OPERATIONS.md: no deployment warning about the
  model address or key).
- Log in with `INSTRUCTOR_USERNAME` over HTTPS and choose the new password. A browser accepts the `Secure` cookie
  on `http://localhost` for a trial on one machine, but scripts such as `scripts/build_demo.py` do not (403
  `csrf_failed`): run them against the HTTPS address.

**Health and logs**: the backend is healthy when the api answers and the worker's heartbeat is fresh
(`deploy/run/healthcheck.sh`); if either process stops, the container exits and `--restart` starts it again.
`docker logs backend` shows both (never question text). Metrics: `http://backend:8000/metrics` inside the
network (section below); Prometheus, Grafana and SearXNG are not part of this deployment.

**No SearXNG without Compose**: the self-hosted search (`WEBSEARCH__PROVIDER=searxng`) is only available in the
full Compose deployment (`--profile searxng`, below). With two containers, web search uses `openai` or `api`, or
is `off`.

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
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile monitoring up -d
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

`docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile searxng up -d` adds a self-hosted
SearXNG (`searxng`, settings in `deploy/searxng/settings.yml`, pinned image). It publishes no port and only
the api calls it. Set `SEARXNG_SECRET` and `WEBSEARCH__PROVIDER=searxng` in `.env`; the other modes (`off`,
`api`) and the allowed sites are in [docs/WEB_SEARCH.md](../docs/WEB_SEARCH.md).
