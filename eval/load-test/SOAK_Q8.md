# Q8 soak test: one hour at a low rate (2026-12-05, Jira G1-195)

Does the stack stay healthy when it answers questions for an hour: no errors, no growing response times, no
growing memory, no leaking database connections?

## Setup

- The local Compose stack (`docker-compose.yml`, project `scholarmind-q5`) at `main` b9c1af9 with the demo data
  of the Q5 retest; the local model is the lab vLLM (Qwen3.5-9B). The cloud key was emptied for the run, as
  `app_load.py` asks, so no course text left the machine and every answer is local.
- Load: `app_load.py --levels 3 --minutes 60 --pause 20` (new soak mode): three demo students, each asking the
  S11 questions of one open course (CS50x, MIT 6.006, MIT 6.002) one after the other, 20 s after each answer;
  10 % of the questions ask for a long answer.
- Monitor: `soak_monitor.py --minutes 62 --every 30`: memory and CPU of every container, database
  connections by state (`pg_stat_activity`). After the run, the container logs were searched for `ERROR`,
  `Traceback` and `CRITICAL`.

```
python eval/load-test/soak_monitor.py --project scholarmind-q5 --minutes 62 --every 30 --label soak-60
python eval/load-test/app_load.py --base http://localhost:8090 --accounts var/demo_accounts.json \
    --levels 3 --minutes 60 --pause 20 --label soak-60
```

Results: `results/app_load_soak-60*.json*` and `results/soak_soak-60*.json*` (counts, durations and sizes only).

## Results

| | Result |
|---|---|
| questions | 328 in 60 min (5.4 per minute), **328 answered**, 0 busy, 0 other errors, 0 cut off |
| container logs | 0 error lines and 0 warnings in api, worker, proxy and db; no container restarted |
| api memory | 1,898 MiB at the start, 1,955 to 1,989 MiB from minute 6 to the end (no growth after warm-up) |
| worker memory | 1,074 MiB at the start and at the end (max 1,100) |
| database | 37 to 42 MiB; **5 to 6 connections** the whole hour (1 active, 4 to 5 idle) |
| response time | median 4.5 s in the first 10 minutes, then 11 to 15 s, flat from minute 20 (p95 at most 31 s, max 40 s, none over 60 s) |

Per 10 minutes (all questions, from `app_load_soak-60_summary.json`):

| Minutes | Answered | Median | p95 | Max |
|---|---|---|---|---|
| 0–10 | 66 | 4.6 s | 18.9 s | 36.8 s |
| 10–20 | 59 | 11.3 s | 24.3 s | 28.7 s |
| 20–30 | 49 | 14.9 s | 26.5 s | 30.3 s |
| 30–40 | 50 | 14.4 s | 31.1 s | 40.1 s |
| 40–50 | 51 | 14.7 s | 25.4 s | 30.4 s |
| 50–60 | 52 | 14.1 s | 20.7 s | 23.8 s |

### Why the answers took longer after ten minutes

Not the stack: the time outside the model stayed at 0.5 to 0.7 s (median per 5 minutes), the prompts stayed at
about 880 tokens and the vLLM at about 42 tokens per second. The answers got longer: 172 completion tokens on
average in the first 5 minutes, about 630 from minute 20.

The cause is the implicit presentation preference (`app/pipeline/steps/update_learner.py`,
`app/learner/preference/simple.py`): three questions with "in detail" switch a student to detailed answers.
The long-answer suffix of `app_load.py` ("Explain it in detail ...") is such a hint, so the three students
switched at minutes 4, 11 and 18 of the run, and every later answer was a detailed one. This is the designed
behaviour, and it is also what a real class would see once students prefer detailed answers: plan the
model's capacity for answers of about 600 tokens, not 200.

For later runs that should keep answer lengths constant: reset the preferences of the load-test accounts
(or use new accounts) before the run.

## Verdict

**Pass.** No errors, no memory growth after warm-up, a constant number of database connections, and response
times that follow the answer length only.

## Re-run after the deployment

On the server, with the demo accounts of the deployed database and the cloud key left as deployed (open course
questions only), in a quiet hour:

- [ ] `soak_monitor.py` with the production project name, then `app_load.py --levels 3 --minutes 60 --pause 20`
  against the site address.
- [ ] Expected: every question answered; api and worker memory flat after the first minutes; database
  connections constant (Amazon RDS: the `DatabaseConnections` metric); no `ERROR` in the logs.
- [ ] Afterwards reset the preferences of the accounts used, so the demo starts with concise answers.
