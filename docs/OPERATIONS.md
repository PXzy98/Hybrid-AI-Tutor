# Deployment and operations (task Z14)

For whoever deploys and runs the tutor. It links to the detailed documents instead of repeating them:
[deploy/README.md](../deploy/README.md) (containers, proxy, metrics, CI scans), [DATABASE.md](DATABASE.md),
[MODEL_CONNECTIONS.md](MODEL_CONNECTIONS.md), [PRIVACY_PROFILES.md](PRIVACY_PROFILES.md); the state of the work and the open tasks: [HANDOVER.md](HANDOVER.md). Status:
2026-11-17; the last section lists what is not built yet.

## 1. What runs

| Service | What | Reached by |
|---|---|---|
| `proxy` | Caddy: serves the frontend, forwards `/api/*` to `api`, HTTPS with a domain name | the browser (ports 80/443) |
| `api` | FastAPI on port 8000: API v2 (the frontend) and the frozen API v1; applies the database migrations at startup | the proxy; Prometheus at `/metrics` |
| `worker` | background jobs and the live settings switch | nothing (health check only) |
| `db` | PostgreSQL 16 | `api` and `worker` only (internal network) |

**Not in the stack**: the local model server (vLLM). It runs on a machine that the course controls and is
reached by URL (`VLLM_BASE_URL` with `VLLM_KEY`, or a model connection marked trusted local). Original student text and learner
profiles go only to such a connection (guide rule 2).

Volumes: `db-data` (database), `tutor-data` (uploaded materials and indexes), `caddy-data` (certificates).

**One api process per database.** Login limits, the model gateway's queue and the web search cache are kept in
the process, so do not start the api with several uvicorn workers, a second replica or auto scaling. One worker
is enough; a second one would only share the jobs. Without Compose, `deploy/single/` runs all of it in one
container (deploy/README.md, "One container"), and `deploy/run/` in two ("Two containers with docker run").

## 2. Before the first deployment

- **Host**: Docker with Compose v2; ports 80 and 443 reachable from the internet, and a DNS name pointing to the
  host (Caddy obtains the certificate itself).
- **Local model**: a vLLM server the course controls, reachable from the host, serving the model under the
  name of `llm.local.model` (`--served-model-name Qwen3.5-9B`) and protected by `--api-key`.
- **`.env`**: copy `.env.example`. The file is git-ignored; keys and passwords live only there (rule 6).

| Variable | Needed | Notes |
|---|---|---|
| `POSTGRES_PASSWORD` | yes | database password; Compose refuses to start without it |
| `SITE_ADDRESS`, `HTTP_PORT=80`, `HTTPS_PORT=443` | production | the domain name turns on HTTPS |
| `AUTH__COOKIE_SECURE=true` | production | session cookie only over HTTPS; `docker-compose.prod.yml` sets it |
| `INSTRUCTOR_USERNAME`, `INSTRUCTOR_INITIAL_PASSWORD` | first start | creates the first account (an **admin**), which must change its password at first login; remove both afterwards |
| `SETTINGS_ENCRYPTION_KEY` | before anyone saves a model connection with an API key | Fernet key; **keep a copy**: without it stored API keys cannot be read and the api refuses to start |
| `VLLM_BASE_URL`, `VLLM_KEY` | yes | the local model server: its OpenAI-compatible API root ending in `/v1`, and its `--api-key`; without the URL no local answers |
| `LLM__LOCAL__MODEL`, `LLM__UNDERSTAND__MODEL` | optional | the model name the server lists under `/models` (default `Qwen3.5-9B`) |
| `CLOUD_BASE_URL`, `CLOUD_API_KEY`, `CLOUD_MODEL` | optional | an external model; leave the key empty for local-only |
| `SPACY_MODEL` | optional | `en_core_web_lg` (default) for production |
| `WEBSEARCH__PROVIDER`, `OPENAI_API_KEY`, `TAVILY_API_KEY`, `SEARXNG_SECRET` | optional | web search for cloud answers: `openai` (default, with `OPENAI_API_KEY`), `api` (with `TAVILY_API_KEY`), `searxng` (no key; the secret and `--profile searxng`) or `off`; [WEB_SEARCH.md](WEB_SEARCH.md) |

Limits (usage, login failures, roster size, invitation codes, uploads) are in `config.yaml` under `limits`; any
value can be overridden in `.env` as `SECTION__FIELD`, for example `LIMITS__ACCOUNTS__LOGIN_FAILURES_PER_HOUR=20`.

## 3. Deploy

```bash
git clone https://github.com/PXzy98/Hybrid-AI-Tutor.git && cd Hybrid-AI-Tutor
cp .env.example .env   # then fill in section 2
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
docker compose ps      # all services healthy
curl -fsS https://<domain>/api/v1/health
```

Use only `docker-compose.yml` plus `docker-compose.prod.yml` in production (always `-f` both):
`docker-compose.override.yml` is the local-development file that publishes the database on `127.0.0.1:5432`.
The production file sets `AUTH__COOKIE_SECURE=true` and `API__V1_ENABLED=false` (API v1 is frozen, serves only the
demo course and is not used by the web app; `/api/v1/health` keeps answering for the health checks), and Compose
refuses to start without `SITE_ADDRESS` (the domain). Because the api starts with a log warning
(`deployment: ...`) when `SITE_ADDRESS` is a domain and the cookie is not secure, or when `VLLM_BASE_URL` points
outside the host's network without `https` or without `VLLM_KEY`, check `docker compose logs api | grep deployment`.

**Deploy checklist** (security review, M2 to M4):
- [ ] `SITE_ADDRESS` is the domain, `HTTP_PORT=80`, `HTTPS_PORT=443` (HTTPS certificate obtained: `curl -I https://<domain>`).
- [ ] Started with both Compose files; `curl -i https://<domain>/api/v1/topics` answers 404 and `https://<domain>/api/v1/health` answers 200.
- [ ] The login response sets the cookie with `Secure` (browser developer tools or `curl -i`).
- [ ] The vLLM runs with `--api-key` equal to `VLLM_KEY`, `VLLM_BASE_URL` starts with `https://`, and only the API port is open ([DEMO_VLLM.md](DEMO_VLLM.md)).
- [ ] `docker compose logs api | grep deployment` prints nothing.

**Security check** (task Q12; after the first deployment and after every upgrade). From any machine:

```bash
CHECK_USERNAME=<a test student> CHECK_PASSWORD=<its password>   python scripts/check_deployment.py https://<domain> --lockout <a throwaway account>
```

It checks the HTTP to HTTPS redirect, the security headers (HSTS, CSP, frame and type options), API v1 off and
its health check on, `/metrics` not reachable, CSRF before and after login, the session cookie (`Secure`,
`HttpOnly`, `SameSite`), the login limit, and that no database, api, metrics or model port answers. Every line
must say PASS (the throwaway account is locked for 15 minutes afterwards). Then on the server:

- [ ] Only ports 80 and 443 are open to the internet (AWS security group; SSH only from the admins' addresses):
  `sudo ss -tlnp` shows nothing else on a public address (Grafana stays on `127.0.0.1:3000`).
- [ ] `docker compose -f docker-compose.yml -f docker-compose.prod.yml ps` shows ports only on `proxy`.
- [ ] No initial password is left: `grep -E '^INSTRUCTOR_(USERNAME|INITIAL_PASSWORD)=.' .env` prints nothing
  after the first login; `GRAFANA_ADMIN_PASSWORD` is set (Grafana refuses to start without it).
- [ ] Keys only in `.env`: `chmod 600 .env`, owned by the deploying user; `git status --ignored .env` lists it as
  ignored.
- [ ] Images: the Trivy step of the last CI run on `main` lists no HIGH or CRITICAL finding with a fix in
  `scholarmind-api` and `scholarmind-proxy`; run `docker compose pull db` at every upgrade (the official
  PostgreSQL image).

**First login**: sign in with `INSTRUCTOR_USERNAME` and the initial password, change the password, then remove
both variables from `.env`. This admin then:
1. creates instructor accounts (`POST /api/v2/admin/instructors`; each gets a one-time temporary password);
2. adds model connections (`/api/v2/admin/model-endpoints`; a trusted-local connection needs the "I control
   this service" confirmation) and sets the defaults in the system settings;
3. sets the enabled course types in the system settings (default: every privacy profile).

Instructors then create courses, import the class list (CSV with an `email` column), rotate the invitation code
and share it with the class. The code is shown once; rotating it again makes a new one.

## 4. Upgrade

```bash
scripts/backup.sh   # section 5
git pull
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

The api upgrades the schema to the newest migration at startup, under a lock, so several api processes can
start together (DATABASE.md). The worker waits until the api is healthy. Settings that users saved are never
overwritten by a deploy: a new `config.yaml` default applies only where nothing was saved.

## 5. Backup and restore

`scripts/backup.sh` (task Q15) writes two files: the database (`db-<time>.dump`, `pg_dump` custom format, checked
with `pg_restore --list`) and the `tutor-data` volume (`files-<time>.tar.gz`: materials and indexes, checked with
`gzip -t`). Both are readable by their owner only, and copies older than `BACKUP_KEEP_DAYS` (14) are removed.
Both are taken while the api and the worker are paused (about 8 s locally with 23 MB of files; requests
wait, nothing fails, and the containers may show `unhealthy` for up to 30 s afterwards), so the database
and the files belong together. One run at a time (a `.lock` folder in `BACKUP_DIR`; a run killed with
SIGKILL leaves it behind). Run it daily from the repository folder, and before every upgrade:

```bash
# crontab -e of the deploying user
15 3 * * *  cd /opt/tutor && BACKUP_DIR=/var/backups/tutor scripts/backup.sh >> /var/log/tutor-backup.log 2>&1
```

- **Off the host**: copy `BACKUP_DIR` to storage the course controls, encrypted (for example an S3 bucket with
  server-side encryption and a lifecycle rule of 30 days). The files hold course material and pseudonymous learner
  data (no question text in logs, but conversations keep the sanitized question).
- **Restore** (replaces everything; asks first unless `RESTORE_YES=1`):

  ```bash
  scripts/restore.sh /var/backups/tutor/db-<time>.dump /var/backups/tutor/files-<time>.tar.gz
  ```

  It stops the api and the worker, restores the database in one transaction (`--clean --single-transaction`:
  a failed restore leaves the database as it was), replaces the volume's files when an archive is given, starts
  both again and waits until the api is healthy. Tested on 2026-12-06 (local production config, 40 tables, 23 MB
  of files): a marker announcement and a marker file made after the backup were gone, and a second restore of the
  same dump into a scratch database matched the live one table by table (except `process_status`, where the
  restarted api and worker register themselves).
- **`.env`**: keep `SETTINGS_ENCRYPTION_KEY` and `POSTGRES_PASSWORD` in the course's password manager. A
  database backup without the encryption key has unreadable API keys (connections must be re-entered).
- **At rest**: the server's volumes (Docker's data, `BACKUP_DIR`) on an encrypted disk (AWS: an encrypted EBS
  volume, the default of the account set before the instance is made).
- **Retention**: backups 14 days on the host (off the host as set above); end-of-term exports 72 hours
  (`limits.courses.export_retention_hours`, section 7); container logs at most 5 files of 10 MB per container
  (`x-logging` in `docker-compose.yml`); request logs and conversations until the end of term (section 7).

## 6. Monitoring

| What | How |
|---|---|
| Up | `GET /api/v1/health` through the proxy; container health checks (`docker compose ps`) |
| Metrics | Prometheus scrapes `http://api:8000/metrics` inside the stack (requests and durations by route template, component and content versions; deploy/README.md) |
| A settings change being applied | `GET /api/v2/admin/settings/apply-status`: state, target version, live processes and their versions. A change not applied everywhere within `limits.settings.apply_timeout_seconds` is rolled back by itself |
| Logs | `docker compose logs api worker`. They never contain question text (`privacy.log_raw_text` cannot be switched on) |

Prometheus, alert rules and Grafana are ready to start (`--profile monitoring`, deploy/README.md); vLLM is scraped once its address is in `deploy/monitoring/targets/vllm.yml`. No alert receiver is chosen yet.

## 7. Routine tasks and incidents

| Situation | What to do |
|---|---|
| An instructor forgot the password | admin: `POST /api/v2/admin/instructors/{id}/reset-password` (temporary password, all sessions end) |
| The only admin is locked out | on the host: `docker compose exec api python -m app.auth.cli set-password <username>` (also clears the lockout and ends all sessions) |
| A student forgot the password | the course instructor: `POST /api/v2/courses/{id}/members/{member_id}/reset-password` |
| Someone else may have the invitation code | the instructor rotates it (`POST .../invite/rotate`); the old code stops working at once |
| The term is over | the instructor: `POST /api/v2/courses/{id}/end-term` with `{"confirm": true}`. It writes an export (ZIP: class summary; in visibility mode B also the overviews the instructor may see) and then deletes the students' memberships and their data in that course. Download: `GET .../exports/{export_id}` for `limits.courses.export_retention_hours` (72). Files: `courses/<id>/exports/` in the `tutor-data` volume |
| A student gets 429 on questions | `limits.usage` per student and course (API v2). At the daily cloud limit the answers come from the local model |
| A settings change made things worse | restore an earlier entry: `POST /api/v2/admin/settings/restore/{history_id}` (or the course's) |
| Settings show 423 `settings_applying` for long | see apply-status; it rolls back at the timeout. A process that never reports runs the old version: restart it |
| Many 429 on login | `limits.accounts.login_failures_per_hour` per client address. The api image starts uvicorn with `--proxy-headers`, so the address is the one Caddy reports; uvicorn started another way needs the same flag, or all users share the proxy's address |
| A CI security scan fails | a new advisory or finding: fix it, or add it with its reason and owner to `backend/.pip-audit-ignore` / `backend/.bandit-baseline.json` (deploy/README.md) |

## 8. Privacy duties of whoever runs it

- Only fictional data goes to hosted model APIs during development and tests; real student questions reach an
  external model only through the cloud gate (rule 2).
- After any change to privacy rules or profiles, run E6 (`eval/privacy-filter/`) and do not ship a result that is
  worse (rule 4); E4 (`eval/privacy-audit/run.py --smoke`) runs in CI and fails on any leak.
- Do not copy database dumps to personal machines; they contain learner profiles (pseudonymous) and account data.

## 9. Not built yet (2026-11-17)

| Missing | Effect for operations | Task |
|---|---|---|
| Deployment on the test host; an alert receiver; the vLLM address for scraping | the monitoring stack is ready but not started anywhere yet | Z13 part 2 |
| A database role without superuser rights | the app connects as `tutor`, which the official PostgreSQL image makes a superuser (it could create roles or run commands in the database container through `COPY ... PROGRAM`); the migrations need no superuser right, so a deployment should bootstrap a separate superuser and give the app an owner role only. To do before V10 (Q15 finding, 2026-12-06) | Q15 follow-up |
| The app under load on the real servers | the vLLM server was measured on 2026-11-20 (section 10); one full ask through the app (accounts needed) and the app's own queue under load were not | Z23 |

## 10. Capacity of the local model (Z23, measured 2026-11-20)

Lab vLLM, Qwen3.5-9B, thinking off, streaming, max_tokens 400, straight to the server (`eval/load-test/capacity.py`,
reports in `eval/load-test/results/`). Total tokens/s is generated tokens over the wall time of the run.

Short prompts (no course passages):

| At the same time | Latency p50 / p95 (s) | First token p50 / p95 (s) | Tokens/s per request | Total tokens/s | Errors |
|---|---|---|---|---|---|
| 1 | 3.1 / 3.2 | 0.06 / 0.06 | 43 | 43 | 0 |
| 4 | 9.4 / 9.4 | 0.08 / 0.09 | 42 | 142 | 0 |
| 8 | 9.8 / 9.8 | 0.12 / 0.13 | 41 | 293 | 0 |
| 16 | 10.7 / 13.7 | 0.17 / 3.7 | 37 | 423 | 0 |
| 32 | 14.2 / 21.4 | 3.8 / 10.9 | 28 | 476 | 0 |

With about 1500 words of passages in the prompt, as a real ask sends (prefill dominates; every request has its
own passages, so a server with prefix caching cannot reuse an earlier prompt):

| At the same time | Latency p50 / p95 (s) | First token p50 / p95 (s) | Tokens/s per request | Total tokens/s | Errors |
|---|---|---|---|---|---|
| 1 | 3.8 / 4.0 | 0.5 / 0.5 | 38 | 38 | 0 |
| 8 | 14.8 / 22.6 | 2.3 / 13.2 | 24 | 122 | 0 |
| 16 | 24.9 / 33.3 | 15.4 / 26.4 | 17 | 142 | 0 |
| 32 | 41.3 / 65.9 | 30.1 / 56.3 | 12 | 161 | 0 |

No request failed or timed out at any level. Findings:

- Decoding scales well: total throughput grows to about 475 tokens/s at 32 at the same time, and one answer
  never drops below 27 tokens/s (reading speed is about 5 to 10).
- Real asks are limited by reading the passages, not by writing the answer: total throughput stops at about
  120 to 160 tokens/s from 8 at the same time on, so more concurrency only makes everyone wait longer
  (first token p50 15 s at 16, 30 s at 32).
- Recommendation for the model connection: `max_concurrent` 8 (set in V13; more than 8 adds under 30% throughput and
  doubles the wait) and `queue_timeout_seconds` stays 60. With 8 slots and about 15 s per answer, the queue
  drains about 32 asks a minute: in a burst, the first 8 start at once and about 32 more get a slot within the
  60 s limit, so roughly the first 40 asks of a burst are answered and the rest get "the model is busy" and
  must ask again (a longer limit only makes them wait longer). A check-item draft of 45 to 50 s holds a slot
  for that long. V13 set it to 8 after a test through the whole app (`eval/load-test/app_load.py`, 4 to 32
  students asking at once): with 4, 7 of 96 asks were refused at 32 students and the app answered at most
  about 27 a minute; with 8, all 96 were answered, 45 a minute, the slowest after 62 s. The lab vLLM's KV
  cache holds about 26,000 tokens, about 8 answers of 3,000 tokens (prompt and answer). The limit is one deployment setting that applies to each model
  connection on its own (the admin page cannot change it per connection): set `limits.models.max_concurrent`
  (and `queue_timeout_seconds`) in the deployment's `config.yaml` and restart the app and the worker.
- One GPU (this server) serves about 8 answers at the same time with p95 under 25 s. If a student asks about
  once every 2 minutes while working, that is roughly 60 students actively working at the same time (assumption,
  not measured); if a class of 100 asks all at once, about 40 are answered within a minute and the others
  are told the model is busy (about 13 rounds of 8, over 3 minutes, to answer all of them).
  For more than that, a second GPU (two connections) is cheaper than raising the limit.
- Not measured: one full ask through the app (needs accounts; the retrieval, evidence and privacy steps add
  their own time on the app host) and the GPU model of the lab server.
