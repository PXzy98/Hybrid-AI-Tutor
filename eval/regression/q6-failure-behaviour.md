# Q6 failure behaviour (2026-12-05, Jira G1-193)

Task Q6 of [docs/v6-plan.md](../../docs/v6-plan.md) section 2a: what students and instructors see when the local
model is down or slow, the cloud is off, the worker restarts during an index rebuild, or the database restarts.
Every case must show a clear message (never a blank page, a class name or a stack trace), and the app must recover
without a manual restart.

## Setup

The Compose stack of the Q5 retest ([q5-2026-12-05.md](q5-2026-12-05.md)): `main` at b9c1af9 with the demo data,
then the same stack rebuilt from this branch for the "after" column (database and volumes kept). Headless
Chromium with fictional accounts; a local-bound question in a one-note test course and a cloud-bound question in
CS50x. The faults were made on our own stack only; the lab vLLM was not touched:

| Case | How |
|---|---|
| local model down | admin page, *Local model URL* set to an address that refuses connections (`http://127.0.0.1:9/v1`) |
| local model slow | the same field set to a small server on the host that accepts the request and never answers |
| cloud off | `CLOUD_BASE_URL` pointed at a refusing address in the stack's `.env`, api and worker recreated |
| worker restart | `docker restart` of the worker while it rebuilds the index of CS50x after an upload |
| database restart | `docker restart` (and `docker stop` for a minute) of the database with pages open |

## Results

| Case | Before (main) | After (this branch) |
|---|---|---|
| local model down | after about 1 s: "The selected model is unavailable. Check the local server or Cloud configuration and retry." with Try again; the cloud question is still answered by the cloud | **Pass**: after about 2 s, "The tutor's model is not available right now. Please try again in a few minutes." with Try again (French: "Le modèle du tuteur n’est pas disponible pour le moment ...") |
| local model slow | 241 s of "The tutor is thinking…" (dots only), then the same operator sentence: the SDK retried the 120 s timeout once | **Pass**: "The tutor is thinking…", from 30 s "This is taking longer than usual. You can keep waiting; if no answer comes, try again in a few minutes.", at 120.3 s the sentence above (one timeout, no retry) |
| cloud off | **Pass**: the local model answers in 4.3 s with "The cloud model was unavailable, so the local model answered." | unchanged |
| worker restart | the rebuild job stays `running`; Materials shows "Rebuilding the search index…" and the new file is not used, for six hours (then the job is failed and the file must be uploaded again) | **Pass**: the new worker queues the job again about 20 s after the restart; the rebuild is done 80 s after the restart and the new file is in the index. The job left from the "before" run was picked up as soon as the new image started and finished in 61 s |
| database restart (seconds) | requests during the restart fail with a bare `Internal Server Error` (text/plain 500); the pages retry and show their data once it is back; no page breaks | requests during the restart get a 503 with the sentence of change 5; the pages show their data once it is back |
| database stopped (a minute) | every request waits about 4 s, then a text/plain 500; pages show "Loading…" for about 15 s (three tries), the login shows "Something went wrong. Please try again."; everything works again without a restart once the database is back | **Pass**: 503 `{"detail": "The service is briefly unavailable. Please try again in a minute.", "code": "unavailable"}` after about 4 s; the login and the logged-in pages show that sentence (the pages after their retries, about 15 s of "Loading…" first); everything works again without a restart |
| admin resets the local model URL | emptying *Local model URL* (the hint says "Empty: the deployment's value") is refused with 422: the URL cannot be reset from the page | **Pass**: the emptied field is saved and applied in 6 s; the deployment's model is used again |

No page was blank, and no class name or stack trace was shown in any case.

## Changes

1. **Model down, student's words** (`app/api/v2/ask.py`, `localize.py`, `fr.yaml`): API v2 replaces the v1 sentence
   for the operator with "The tutor's model is not available right now. Please try again in a few minutes." (and
   its French text). API v1 is unchanged (frozen).
2. **No retry after a timeout** (`app/llm/openai_compat.py`): the OpenAI SDK retried every failed call once,
   timeouts included, so a stalled model kept the student waiting twice `llm.local.timeout_s`. The client now
   retries once itself, only after a connection error or a 429/5xx answer, as the Ollama client already did.
3. **"Taking longer than usual"** (`MessageList.tsx`): after 30 s without a word of the answer the chat says so,
   in English and French, instead of the dots alone.
4. **Interrupted jobs run again** (`app/platform/jobs.py`, `app/worker.py`): a worker that is idle between jobs
   and is the only live worker (no other worker heartbeat in the last three settings polls) queues again every
   job left `running`, once; a job interrupted a second time fails ("interrupted twice by a worker restart").
   Every job handler saves its result only at its end, so running one again is safe. With several live workers
   the six-hour rule stays the only one.
5. **Database outage** (`app/api/v2/errors.py`, `main.py`, `common.tsx`): API v2 answers 503
   `{"detail": "The service is briefly unavailable. Please try again in a minute.", "code": "unavailable"}`
   instead of a bare 500; the pages and the logged-in shell show that sentence (French too) instead of "The
   server is not reachable". API v1 keeps its answer.
6. **Resetting the local model** (`app/platform/settings.py`): an emptied *Local model URL* or *Local model name*
   means the deployment's value, as the page says.

## Checklist for the production stack (after V10)

Run with fictional accounts on the deployed site, in a quiet hour, with the admin and one student logged in:

- [ ] Local model down: point *Local model URL* at a closed port; ask a question in a course whose questions go
  local. Expected: the sentence of change 1 within seconds, Try again works once the URL is emptied again.
- [ ] Local model slow: expected the notice of change 3 after 30 s, the error after `llm.local.timeout_s`
  (120 s), not twice that.
- [ ] Cloud off: remove the cloud key from the server's `.env`, recreate the api; a cloud-bound question is
  answered locally with the fallback note. Put the key back.
- [ ] Worker restart: upload a file, restart the container (`docker restart` of the worker, or of the single
  container) while Materials shows "Rebuilding"; expected: the rebuild finishes by itself within a minute of the
  restart.
- [ ] Database restart: restart the database (Amazon RDS: reboot) with a page open; expected: the sentence of
  change 5 or a short "Loading…", and every page works again without restarting the app.
