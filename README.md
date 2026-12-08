# ScholarMind AI: a privacy-aware course tutor

ScholarMind AI is a course tutor for any subject (ELG 5902, Group 1). Instructors create courses, import their class list and
upload their material; students ask questions about the course. The system removes personal information
locally, then routes each question to a local model the course controls or to a cloud model. Answers cite the
course material and adapt to what the student already knows. Original questions and learner profiles never
leave the course's own servers, and question text is never stored.

What it does:
- **Courses and modules** for any subject; the course type (general, computer science, ECE, biomedical
  engineering, life science, medical science) picks the privacy rules, the routing heads and the answer
  checks. Class list import (CSV), invitation codes and join links, course announcements.
- **Ask**: privacy filter, semantic router (local or cloud; concept, logistics, course or own-learning
  question; follow-ups routed with the conversation), retrieval over the course's own material and web pages,
  optional web search for cloud answers, answer checks, a local/cloud label and cited sources on every answer.
- **Learner model** per course: one onboarding diagnostic, a course summary and topic levels on My progress,
  "Explain it another way", quizzes (AI drafts reviewed by the instructor) and an end-of-term survey.
- **Instructor dashboard**: class statistics only, with small groups hidden (no individual student data in
  this version; the code for an opt-in individual view is kept and switched off), topics the class finds hard,
  an AI assistant for drafts of course content (local model by default, cloud only for public material), local
  versus cloud evaluation, end of term (export, then delete the course's student data).
- **Administration**: instructor and student accounts from term to term, model connections, course types.
- **Interface** in English and French, keyboard and screen reader friendly
  ([docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md)).
- **Deployment**: one Docker Compose stack (Caddy, FastAPI, worker, PostgreSQL, optional monitoring), or one
  or two containers with `docker run` next to a managed PostgreSQL; the local model (vLLM) runs separately and
  is reached by URL.

## How it works

**What runs where.** Everything except the cloud model and web search runs on servers the course controls.
The cloud gate is the only way out: it lets through the question with placeholders (or a checked hypothetical
rewrite), course passages and coarse level labels, nothing else. The cloud model is any OpenAI-compatible API;
the deployment chooses the provider.

![System diagram: browsers, the web proxy, API, worker, PostgreSQL and the local model inside the privacy boundary; the cloud gate leads to the cloud model and web search outside](docs/diagrams/readme-1-system.png)

**One question, step by step.** The question is filtered first; the router sends it to the trusted local
model or, through the cloud gate, to the cloud model; the answer is restored, checked and shown with its
label and sources.

![Ask pipeline: privacy filter, understand, learner context, retrieve and check, route to the local or the cloud model, restore, verify, answer, record](docs/diagrams/readme-2-ask.png)

**What the cloud model sees.** Names, student numbers and other identifiers become numbered placeholders;
the mapping stays on the course server and the answer is restored there. A personal health detail stays with
the local model; in medical science and biomedical engineering courses the local model may instead rewrite the
question about a hypothetical person, and only a rewrite that passes the checks again goes to the cloud.

![Placeholder example: "my lab partner Maya Chen" becomes <PERSON_1> and the name is restored after the cloud answer; "i have asthma" stays local or becomes "Is it safe for someone with asthma to keep going for runs before an exam?"](docs/diagrams/readme-4-placeholders.png)

**The learning loop, and who sees what.** Students see their own progress; instructors see class
statistics only and improve the course from them.

![Learning loop: diagnostic, questions and quizzes feed the student's learner model; only class totals pass the privacy wall to the instructor, who drafts and publishes new content](docs/diagrams/readme-3-learning.png)

The diagrams are draw.io files next to the images (`docs/diagrams/readme-*.drawio`); after editing one,
export it with `python docs/diagrams/render_drawio.py <file> --width 1520 --height 960`.

## Screenshots

From the demo course built from the open Harvard CS50x pack, with fictional demo accounts. More in the
[student manual](docs/STUDENT_MANUAL.md) and the [instructor manual](docs/INSTRUCTOR_MANUAL.md).

| Student: an answer from the local model, with its source | Student: the routing steps of the same answer |
|---|---|
| ![Chat answer labelled "Local model" with a cited course file](docs/manual/student/05_chat_answer.png) | ![Routing steps: question read, material searched, passages checked, local model chosen](docs/manual/student/06_chat_routing_steps.png) |
| **Student: My progress** | **Instructor: class overview (statistics only)** |
| ![Course summary, topic levels and "Explain it another way"; the instructor sees class totals only](docs/manual/student/08_my_progress.png) | ![Class totals, questions per week and module, small groups hidden](docs/manual/instructor/02_class_overview.png) |
| **Instructor: AI assistant** | **Student: a quiz** |
| ![Drafts of course content from the course material, local model by default](docs/manual/instructor/08_ai_assistant.png) | ![A practice quiz with multiple-choice and true/false questions, not graded](docs/manual/student/11_quiz_attempt.png) |

## Status (2026-12-07)

Every task of the v4 guide and of the v5, v6 and v7 plans is merged or decided; the system was shown at
Design Day on 2026-12-03 and the fixes from the last review round (ACC) are merged. Some measured results:

- Privacy: the end-to-end audit on API v2 ran 288 questions with 0 leaks to the cloud
  ([eval/privacy-audit/](eval/privacy-audit/)); the privacy filter evaluation (E6) is re-run on every rule
  change.
- Routing: agreement 0.87 with the reference labels on the open course packs, with the evidence check
  ([eval/routing-final/](eval/routing-final/)).
- Capacity: one Qwen3.5-9B on vLLM answers 25 to 30 questions a minute for 32 students at once, none refused
  ([docs/GPU_COST.md](docs/GPU_COST.md)).

Open: production on the client's AWS account with a domain, monitoring and backups (V10 to V12), the browser
test again on the production site, the final report and the handover. Details: [TODO.md](TODO.md) and
[docs/HANDOVER.md](docs/HANDOVER.md).

## Start here

| For | Read |
|---|---|
| Everyone working on the code, and coding agents | [AGENTS.md](AGENTS.md), then [docs/v4-implementation-guide.md](docs/v4-implementation-guide.md) (rules, architecture, owners, tasks) |
| State of the work, decisions, open tasks | [docs/HANDOVER.md](docs/HANDOVER.md), [TODO.md](TODO.md); the later plans [v5](docs/v5-plan.md), [v6](docs/v6-plan.md), [v7](docs/v7-plan.md) |
| Deploying and running | [docs/OPERATIONS.md](docs/OPERATIONS.md), [deploy/README.md](deploy/README.md); GPU sizing and cost [docs/GPU_COST.md](docs/GPU_COST.md) |
| Courses, accounts, settings, data model; the HTTP API | [docs/design/course-structure.md](docs/design/course-structure.md), [docs/design/api-v2.md](docs/design/api-v2.md) |
| Web search (off, hosted API or SearXNG) | [docs/WEB_SEARCH.md](docs/WEB_SEARCH.md) |
| Privacy rules and their evaluation; security review | [docs/PRIVACY_PROFILES.md](docs/PRIVACY_PROFILES.md), [eval/privacy-filter/](eval/privacy-filter/), [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) |
| Model connections | [docs/MODEL_CONNECTIONS.md](docs/MODEL_CONNECTIONS.md) |
| Database and migrations | [docs/DATABASE.md](docs/DATABASE.md) |
| Using the tutor | [docs/STUDENT_MANUAL.md](docs/STUDENT_MANUAL.md), [docs/INSTRUCTOR_MANUAL.md](docs/INSTRUCTOR_MANUAL.md) |
| Demo and test courses | [data/demo_courses/README.md](data/demo_courses/README.md) |
| How the code came about | pull requests; the v3 build log [docs/history/IMPLEMENTATION_LOG.md](docs/history/IMPLEMENTATION_LOG.md) and other older documents in [docs/history/](docs/history/) |

## Quick start (Docker)

Requirements: Docker with Compose v2, and a local model server (vLLM) the course controls.

```bash
cp .env.example .env    # set POSTGRES_PASSWORD, VLLM_BASE_URL, VLLM_KEY, INSTRUCTOR_USERNAME, INSTRUCTOR_INITIAL_PASSWORD
docker compose up -d --build
```

- Services: `proxy` (Caddy: the web app, `/api` forwarded to `api`, HTTPS once `SITE_ADDRESS` is a domain
  name), `api` (FastAPI; applies the database migrations at startup), `worker` (indexing, AI drafts,
  evaluations, the live settings switch), `db` (PostgreSQL 16, internal network only). `--profile monitoring`
  adds Prometheus, Alertmanager and Grafana; `--profile searxng` adds a self-hosted search engine for web
  search, which is off by default ([docs/WEB_SEARCH.md](docs/WEB_SEARCH.md)).
- The first account (`INSTRUCTOR_USERNAME`) is the admin and must choose a new password at first login; it then
  creates instructor accounts and model connections. Production settings, upgrades and backups:
  [docs/OPERATIONS.md](docs/OPERATIONS.md).
- `docker-compose.override.yml` is for local development (it publishes the database on `127.0.0.1:5432`);
  production uses `docker compose -f docker-compose.yml -f docker-compose.prod.yml`.
- Without Compose: one container (`deploy/single/`) or two containers, frontend and backend (`deploy/run/`),
  with PostgreSQL 16 as a container or a managed database ([deploy/README.md](deploy/README.md)).
- Demo courses from the open course packs, built through the API: `python scripts/build_demo.py`
  ([data/demo_courses/README.md](data/demo_courses/README.md)); `--learner-content` also drafts knowledge
  components, check items, misconceptions and a practice quiz with the local model, so My progress has data.

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI app (`app/`), Alembic migrations, tests |
| `frontend/` | React 19 + TypeScript, Tailwind CSS 4, shadcn/ui, on API v2 (see [frontend/README.md](frontend/README.md)) |
| `deploy/` | Caddy, monitoring, SearXNG, and the one- and two-container builds (`single/`, `run/`) |
| `data/demo_courses/` | the eight open course packs (zips) used by evaluations, integration tests and demos |
| `data/routing/` | routing training data and weights |
| `content/` | the fictional v3 course content (YAML import format) |
| `eval/` | evaluations: privacy filter (E6), routing, retrieval, learner model, model comparison, load test |
| `scripts/` | demo build, course pack download, v3 migration, content export |
| `config.yaml` | pipeline steps, models, thresholds, hard limits; any value can be overridden in `.env` as `SECTION__FIELD` |

## Development

Requirements: Python 3.12, Node 22.12+ (the frontend tests; building alone works from Node 20.19), PostgreSQL for the backend tests. On bash use `.venv/bin/` (Linux, macOS)
or `.venv/Scripts/` (Git Bash) instead of `.venv\Scripts\`.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e "backend[dev]"
.venv\Scripts\python -m spacy download en_core_web_sm   # tests; production uses en_core_web_lg
cd backend; ..\.venv\Scripts\python -m app.routing.prepare; cd ..   # routing and evidence models, about 600 MB
Copy-Item .env.example .env                              # keys and passwords live only here
```

- **spaCy model**: the server refuses to start without the model named in `config.yaml`
  (`privacy.spacy_model`, default `en_core_web_lg`) and never downloads it by itself. For quick local work set
  `PRIVACY__SPACY_MODEL=en_core_web_sm` in `.env`.
- **Routing and evidence models** run offline (`routing.local_files_only: true`). Without them the app still
  works: the router picks the cloud with the reason in its diagnostics, and passages are marked "not checked
  for relevance".
- **Cloud model**: any OpenAI-compatible API in `.env` (`CLOUD_BASE_URL`, `CLOUD_API_KEY`, `CLOUD_MODEL`); the
  provider is chosen by the client. The cloud only receives text that passed the cloud gate; without a key the
  local model answers. Send only fictional data to hosted APIs while developing.

Run in development mode (two terminals):

```powershell
cd backend; ..\.venv\Scripts\python -m uvicorn app.main:app --reload     # http://localhost:8000/docs
cd frontend; npm install; npm run dev                                   # http://localhost:5173
```

Checks (tests need `TEST_DATABASE_URL`, see [docs/DATABASE.md](docs/DATABASE.md); they ignore the developer's
`.env`):

```powershell
cd backend
..\.venv\Scripts\python -m pytest -q
$env:TEST_LEARNER_KNOWLEDGE="rule"; ..\.venv\Scripts\python -m pytest -q; Remove-Item Env:TEST_LEARNER_KNOWLEDGE
..\.venv\Scripts\python -m ruff check . ../scripts
cd ..\frontend
npm run build; npm test
```

Tests run offline; the few that need the local model server or a cloud key are marked (`-m local_model`,
`-m cloud`). Before using the course packs: `python scripts/fetch_open_courses.py unpack` (never commit the
unpacked folders).

Accounts from the command line (from `backend/`): `..\.venv\Scripts\python -m app.auth.cli create-instructor
<username>`, and `set-password <username>` for recovery (it also clears a lockout).

## Team

| Who | Components |
|---|---|
| Zhenyan Xing | platform (accounts, courses, settings, API, database), privacy, model gateway and LLM deployment, Docker and operations |
| Siyun Tan | retrieval and course content, instructor AI tiers 1 to 3, learner model (backend) |
| Tongkai Liu | routing and web search, frontend and user experience, demo material and manuals |

Owners per component: guide section 5 and `.github/CODEOWNERS`.
