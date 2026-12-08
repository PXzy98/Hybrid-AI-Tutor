# Handover (task Z14)

State of the v4 work on 2026-11-17, of v5 on 2026-11-20 and of v6, v7 and the acceptance test on 2026-12-07, for whoever continues it. The rules, owners and task list are in
[v4-implementation-guide.md](v4-implementation-guide.md) (the source of truth); this page says where things
stand and where to look. Running the system: [OPERATIONS.md](OPERATIONS.md).

## 1. Where to read what

| Topic | Document |
|---|---|
| Rules, owners, tasks, workflow | [v4-implementation-guide.md](v4-implementation-guide.md), `AGENTS.md` |
| Courses, roles, enrollment, settings, data model | [design/course-structure.md](design/course-structure.md) |
| HTTP API v2 (the contract) | [design/api-v2.md](design/api-v2.md), `frontend/openapi.json` |
| Database, migrations, the demo course | [DATABASE.md](DATABASE.md) |
| Model connections and the gateway | [MODEL_CONNECTIONS.md](MODEL_CONNECTIONS.md) |
| Privacy profiles, document scanning, web search queries | [PRIVACY_PROFILES.md](PRIVACY_PROFILES.md) |
| Containers, proxy, metrics, CI scans | [../deploy/README.md](../deploy/README.md) |
| Deploying and running | [OPERATIONS.md](OPERATIONS.md) |
| Using the app (students) | [STUDENT_MANUAL.md](STUDENT_MANUAL.md) |
| Using the app (instructors, administration) | [INSTRUCTOR_MANUAL.md](INSTRUCTOR_MANUAL.md) |
| How the code came about | pull requests; the v3 build log [history/IMPLEMENTATION_LOG.md](history/IMPLEMENTATION_LOG.md) |

## 2. State per area

| Task | State | Where |
|---|---|---|
| Z1 interface contract | merged | `backend/app/platform/`, `core/schemas.py` |
| Z2 9B vs 27B | merged (#51); the speed of the whole ask pipeline on the vLLM server not measured | `eval/model-compare/` (judged in both orders: 27B 6, 9B 2, 12 ties; 9B stays the default; both fit one 24 GB GPU in 4-bit) |
| Z3 PostgreSQL + Alembic | merged | `backend/alembic/`, `app/storage/` |
| Z4 course catalog | merged | `app/catalog/` |
| Z5 settings layers, live component switch | merged | `app/platform/settings.py`, `components.py` |
| Z6 model gateway | merged; vLLM capacity measured on 2026-11-20 (Z23, Qwen3.5-9B): 43 tokens/s for one answer, 476 tokens/s in total at 32 at a time with short prompts, 120 to 160 tokens/s with course passages, no errors; `max_concurrent` 8 (set in V13), `queue_timeout_seconds` 60 (OPERATIONS.md section 10); one full ask through the app not timed (needs accounts) | `app/llm/`, `eval/load-test/` (`capacity.py`, `results/`) |
| Z7 privacy profiles | merged | `app/privacy/profiles/` |
| Z8 Docker Compose | merged | `docker-compose.yml`, `deploy/` |
| Z9 API v2 (accounts, courses, members, invitations, content, settings, admin) | merged (#42–#45); main fix #47; viewable invitation code #52; v2 ask #61; end of term and export #63 (`app/platform/end_of_term.py`) | `app/api/v2/`, `app/platform/courses.py`, `app/catalog/editor.py` |
| Z10 usage, CSRF, login limits, access tests | merged (#46) | `app/platform/usage.py`, `app/auth/csrf.py`, `tests/test_access_every_endpoint.py` |
| Z11 ECE profile, `scan_document`, `search_query`, consent text | merged (#48) | `app/privacy/recognizers/engineering.py`, `eval/privacy-filter/ece*.py` |
| Z12 instructor AI tier 4 | merged (#53); background jobs in the `job` table, run by the worker | `app/instructor_ai/eval/`, `app/platform/jobs.py` |
| Z13 CI scans, `/metrics`, Prometheus, alerts, Grafana | merged (#49, #58); not deployed on the test host, no alert receiver chosen yet | `.github/workflows/ci.yml`, `app/platform/metrics.py`, `deploy/monitoring/` |
| Z14 manual and handover | merged (#50; this page, OPERATIONS.md); load test of the app on the server outstanding | `docs/` |
| Z15 rule 14 in Z code | merged | `app/privacy/recognizers/` |
| Z16 answers by subject | merged (#97): the course's privacy profile chooses the system prompt and the checkers (no medical safety check outside medical courses) | `app/prompts/`, `app/privacy/profiles/` |
| Z17 local model calls through the gateway | merged (#96): understand, the generalize rewrite and `llm_check` use the stored trusted local connection | `app/llm/gateway.py` |
| Z18 repository cleanup | merged (#95) | `docs/history/` |
| Z19 course sources in answers | merged (#100): the evidence step kept no passage of the course retriever, so answers had no sources | `app/routing/evidence.py` |
| Z20 structured drafts on vLLM | merged (#99): the JSON schema is sent to trusted local OpenAI-compatible connections; tier 2 drafts may use 4,096 output tokens | `app/llm/openai_compat.py`, `app/instructor_ai/structure_drafts.py` |
| Q1 quizzes and the end-of-term survey (decided 2026-11-12) | merged (#66): quizzes (multiple choice and true/false, local-model drafts reviewed by the instructor, auto-grading, results under the visibility rules, `final` = post-test against the diagnostic), the end-of-term survey (window, anonymous ratings, minimum group of 3), both exported as aggregates and deleted at the end of term; migration 0013 | `app/learner/quizzes.py`, `app/api/v2/quizzes.py`, `app/api/v2/survey.py`, `app/instructor_ai/quiz_drafts.py`, `tests/test_quizzes_v2.py`; api-v2.md 3.9, 3.10; course-structure.md 4.6, 4.7 |
| S (learner data per course, S9) | merged (#60, #62, #77): learner tables per course, export and delete one course, visibility choices, overview, learning plan, answer style in the overview | `app/learner/course_data.py`, `course_views.py`, `visibility_policy.py`, `app/api/v2/learner.py` |
| S4 materials on API v2 | merged (#67): upload scanned before storing, delete, index rebuild job | `app/api/v2/`, `app/rag/index_jobs.py` |
| S5 open course packs | merged (#64, #65 for the scan false positives) | `data/demo_courses/`, `scripts/fetch_open_courses.py` |
| S6, S7, S10 instructor AI tiers 1 to 3 on API v2 | merged (#70): drafts as background jobs, accept into course content, class insights | `app/instructor_ai/draft_jobs.py`, `insights_source.py`, `app/api/v2/` |
| S8 course-level knowledge model | merged (#87): `learner.knowledge: course` is the default; course ability replayed from the evidence log, a starting estimate shifted by it, prerequisites cap what is shown (the stored estimate stays raw BKT); the whole suite passes with `bkt`, `rule` and `course` | `app/learner/knowledge/course.py`, `course_core.py`, `eval/learner-sim/results/course_model.md` |
| S11 retrieval evaluation | merged (#72): all eight packs | `eval/course-rag-packs/` |
| T4 ECE and CS routing evaluation | merged (#75); retrained candidates not adopted | `eval/routing-ece/` |
| T5 question type (concept / logistics) | merged (#80): own weight file, set by the route step; logistics questions search course-level files first | `app/routing/question_type.py`, `app/rag/course_retriever.py` |
| S14 course retrieval: paraphrases and misspellings | merged (#136): stemming, typo correction, logistics synonyms, course-wide weight for homework and exams, semantic step (embeddings stored with the index; `rag.semantic_retrieval`; courses get them at their next rebuild); single digits as index words (V22) fixed `circ-28`; a badly garbled question can still miss (accepted) | `app/rag/course_retriever.py`, `app/rag/query_text.py`, `app/rag/encoder.py` |
| T9 demo build | merged (#69): the demo courses from the packs through API v2 | `scripts/build_demo.py` |
| F1 frontend on API v2 (carries T6, T7, T8) | merged (#71, #78; UI upgrade #81 to #85): student and instructor dashboards, admin, model connections, quizzes, survey, materials | `frontend/`, `docs/design/ui-upgrade.md` |
| T11 accessibility and renaming, T12 manuals | merged (#74, #101, #73); the product was named PACT (Privacy-Aware Course Tutor), renamed ScholarMind AI on 2026-11-25 (X9); manuals updated for v7 (#207, #240); routing, frontend and web search handover notes still open | `docs/ACCESSIBILITY.md`, `docs/STUDENT_MANUAL.md`, `docs/INSTRUCTOR_MANUAL.md` |
| T13 web search | merged (#88, #90, #92 to #94): modes `off`, `openai` (the default), hosted `api` (Tavily) and self-hosted `searxng`; runs for cloud answers that need recent information, query from `search_query()`, allow-listed sites per course type; evaluated on 79 questions (G1-106: OpenAI 48 of 59, Tavily 40, no search 30) | `app/websearch/`, `app/pipeline/steps/web_search.py`, [WEB_SEARCH.md](WEB_SEARCH.md) |

### v5 (2026-11-20)

The v5 tasks come from the meeting of 2026-11-17; [v5-plan.md](v5-plan.md) section 0 has the state of each
one, section 9 the findings of the V17 browser test and section 10 the decisions of 2026-11-20 with the next
tasks for whoever takes over (V18, Z22b, V19, Z22c).

| Task | State | Where |
|---|---|---|
| V1 statistics-only instructor view | merged (#109); mode B code kept, switched off by `learner.instructor_individual_view` (default false) | `app/learner/visibility_policy.py`, `app/api/v2/learner.py` |
| V2 class statistics | merged (#115, #126): minimum group `max(5, setting)`, every row of the course counts (also of students who left), complementary suppression over all sums, quiz mean to 0.1 | `app/learner/statistics.py`, api-v2.md 3.4 |
| V3 privacy notice | merged (#114) | `frontend/src/components/PrivacyNotice.tsx` |
| V4 to V6 drafts from a free request, chosen sources, a file for one draft | merged (#119, #120) | `app/instructor_ai/drafts.py`, `app/api/v2/ai_drafts.py` |
| 2048-token research | measured: output lengths per call kind, cut-offs, slot time at 1, 8 and 16 at once, cloud reasoning tokens; options for the limits and `timeout_s` wait for Z | `eval/load-test/TOKEN_LIMIT_RESEARCH.md`, `eval/load-test/output_lengths.py` |
| M8 local tier 1 drafts in Markdown | the local model looped inside the JSON answer until `max_tokens` (17 of 24 runs); it now answers in Markdown, cloud drafts keep JSON (`eval/load-test/M8_DRAFT_LOOPS.md`) | `app/instructor_ai/drafts.py` |
| V7 web pages | merged (#120): fetched through `PinnedTransport` (https, public addresses only, size and time limits), stored as `web-*.md`, re-fetch under a row lock | `app/rag/web_pages.py`, `app/api/v2/materials.py` |
| V8 closed loop | merged (#123): "Explain it another way" for the student; topics weak for the class (minimum group) hand a request to the AI assistant | `app/learner/weak_topics.py`, `frontend/src/pages/instructor/Overview.tsx` |
| V9 accounts from term to term | merged (#118, #125): admin student list, deactivate, reset, delete with audit and scrub | `app/api/v2/admin.py`, `app/auth/purge.py` |
| V15 a student's own answer instruction | merged (#121): scanned, `<` and `>` refused, only to the trusted local model, below the instructor's rules | `app/learner/facade.py`, `app/prompts/render.py`, migration 0017 |
| V16 cloud drafts for public material | merged (#122): only through `DraftCloudRequest` and `CloudClient.complete_draft` (cloud gate), everything sent is scanned. Before/after measured in `eval/v16-drafts/` (KC and quiz drafts better, the rest unchanged); open: cloud KC, check item and misconception drafts fail (the cloud call has no JSON schema), one-text local drafts stop at 1,024 tokens or fail on repeated citations | `app/instructor_ai/draft_cloud.py`, `app/llm/cloud_guard.py` |
| Backend French texts | merged (#124) | `app/api/v2/fr.yaml`, `localize.py` |
| Z26, S15, S16, Z25 | merged (#110, #113, #111, #112) | |
| Z25b reference-list identifiers | the student number recognizer skips a number right after a bibliographic label (S2CID, arXiv, hdl, ProQuest, PMID, OCLC, doi, …), so Wikipedia pages pass the document scan; E6 identical | `app/privacy/recognizers/student_id.py` |
| Z27 security review | merged (#117) | [SECURITY_REVIEW.md](SECURITY_REVIEW.md) |
| V19 a course type as one package (routing) | merged (#140, #141): `RouteInput.course_type`, heads per type with fallback, `routing.by_course_type`, `train.py --course-type`; checklist in design/extension-points.md | `app/routing/models.py`, `app/pipeline/settings_view.py` (`router_of`) |
| V18 edit the wording of KCs and check items | merged (#138): the code stays, so learner records and statistics keep counting the item; another active KC's name is a 409; edits audited with field names only | `app/catalog/editor.py`, `frontend/src/pages/instructor/ContentEdit.tsx` |
| Z22b privacy rules (only redact more) | merged (#139): prefixed credential names, Bearer, URL passwords, passwords in prose, private addresses before a full stop, `git@` remotes; E6 identical | `app/privacy/recognizers/engineering.py`, `eval/privacy-filter/results/z22b/` |
| V20 course announcements | merged (#144; approved by Z on 2026-11-21): plain text, pinned first, latest three on the student's course home; privacy-scanned before storing, audited without text, no writes in an archived course; no e-mail or unread markers | `app/api/v2/announcements.py`, migration 0018, `frontend/src/pages/Announcements.tsx` |

### v6 and v7 (2026-12-07)

[v6-plan.md](v6-plan.md) came from the browser test of 2026-11-24, [v7-plan.md](v7-plan.md) from the week before
Design Day (2026-12-03). v7 section 0 is the open list; the guide's section 7.0 has the overview.

| Task | State | Where |
|---|---|---|
| X9, X9r, X9s name | merged (#166, #181, #191): ScholarMind AI, PACT only for the Design Day registration | interface texts, README, docs |
| X1 to X7 model and page fixes from the browser test | merged (#167 to #173): web passages labelled as web sources, unverified passages still reach the prompt, the privacy override shown in the routing panel, the course part of a question with a health detail answered, who counts in "most asked topics", file names as sources, a "busy" notice | `app/prompts/`, `app/routing/`, `frontend/` |
| X10, X10b biomedical engineering | merged (#180, #188): course type with its own routing heads and held-out set, health and engineering privacy rules | `app/privacy/profiles/biomedical_engineering.yaml`, `data/routing/models/biomedical_engineering/`, `eval/routing-bme/` |
| X12 JSON schema in the instructions | merged (#186) | `app/llm/openai_compat.py` |
| X8 drafts may write new examples | merged (#213): facts stay from the material | `app/instructor_ai/drafts.py`, `eval/x8-drafts/` |
| X11 weak evidence | merged (#230): on by default (first KC only, one weak update per KC per day); on the eight packs the course model's error is lower on 16 of 16 topics | `eval/understand-tagging/courses/report.md`, `eval/learner-sim/` |
| V10 one container | merged (#185); production on AWS waits for Prof. Abbas (V10 to V12) | `deploy/single/` |
| V13b capacity with the shipped limit 8 | merged (#183): 25 to 30 answers a minute at 32 students, 0 refused | `docs/GPU_COST.md` |
| Z22, Z22c privacy tests | merged (#179, #184): fresh medical held-out set holdout6 | `eval/privacy-filter/` |
| Q1 walk-through, Q3 brand, Q4 accessibility | merged (#176 to #178, #195, #194) | `frontend/` |
| Q2 first use | merged (#207, #217, #240): manuals with screenshots, setup list, course type names, join link | `docs/*_MANUAL.md`, `frontend/src/pages/instructor/Overview.tsx` |
| Q5 retest, Q6 failure behaviour | merged (#200, #204, #206) | `eval/regression/` |
| Q8 soak, Q12 security check, Q13 attack checks, Q15 backups | merged (#208, #209, #210, #212); each a checklist or script to run again on the production site | `eval/load-test/SOAK_Q8.md`, `scripts/check_deployment.py`, `eval/security/`, `scripts/backup.sh`, `scripts/restore.sh` |
| Q10 frontend delivery | merged (#216, T16 #106): long cache only for existing assets, reload once after a new build, pages and KaTeX loaded on demand | `deploy/Caddyfile`, `frontend/src/chunkReload.ts` |
| Q11 end-to-end privacy audit (E4 on API v2) | merged (#187): 288 questions, 0 leaks | `eval/privacy-audit/` |
| Q9 speed | went to the next group | v6 section 2a |
| #189 routing for every subject | merged: course information as evidence, logistics questions local when a course-level passage is found, the T4 heads as the shared heads | `app/routing/`, `data/routing/models/` |
| Y1 to Y7 interface redesign | merged (#190) | `frontend/` |
| Y8 to Y12 phone pages | cancelled by Z on 2026-12-05 | v7 section 1c |
| Y17, Y18, Y20 questions about the student's own learning | merged (#202, #205, #197): they stay local and the local prompt gets the student's own record | `app/routing/question_type.py`, `app/learner/own_record.py`, `eval/own-learning/` |
| Y19, Y23 follow-ups in a conversation | merged (#201 proposal, #226 option (c), also G1-75 and G1-76): a follow-up (refers back, a few words without content, or about the conversation) is routed with the conversation | `docs/design/follow-up-routing.md`, `app/routing/follow_up.py` |
| Y24, Y25 privacy fixes | merged (#199, #198): lecture numbers are not addresses; French lead words cut only as whole words (G1-57) | `app/privacy/recognizers/` |
| G1-58 medical safety check | merged (#196): textbook answers to general questions pass | `app/verify/checkers/medical_safety.py` |
| Y13 to Y16 newer OpenAI models | merged (#214, #220, #223, #224, #233): Responses API connection kind, reasoning setting, measured against the current cloud model with an independent judge; Z keeps DeepSeek for now | `app/llm/`, `eval/y16-cloud-models/` |
| Y21, Y22 course questions | merged (#215, #229): questions about the course itself answered locally from its files; evidence relevance threshold 0.1 | `app/routing/course_question.py`, `eval/course-questions/` |
| C1, C2 course home and module picker | merged (#222, #225) | `frontend/` |
| S13 one onboarding per course | merged (#231): one diagnostic per course, a course summary on My progress and in the instructor's view | `app/learner/`, `frontend/` |
| V19 per-type report | merged (#221): routing heads before and after #189 per course type | `eval/routing-v19/` |
| T13 web search evaluation | merged (#228): the shipped step after X1; M3 fixed, M4 timeout stays 30 s (median 4.3 s; Z, 2026-12-07) | `eval/web-search/` |
| M1, M2 grounded answers | merged (#237): no course details from nowhere, general knowledge labelled; M3 to M7 settled | `app/prompts/base_system.md`, `eval/answer-grounding/` |
| G1-58, G1-59, G1-98, G1-99 | merged (#196, #235, #238, #234): medical check, misconception tagging 14/14, citation markers not claims, final routing agreement 0.87 (Z keeps the conditions) | `eval/` |
| Z25b SIN false positive | merged (#236): a journal volume and article number is not a SIN; E6 unchanged | `app/privacy/recognizers/` |
| Web audit and admin page gaps | merged (#239, #241, #242, #243): table names, loading titles, KaTeX woff2; checkers, learner model and course types as lists; system connections for instructors; deleting an unused misconception | `frontend/`, `app/api/v2/` |
| `vite` 8 and `vitest` 5 | merged (#245): `npm audit` clean | `frontend/package.json` |
| Z28 two containers with `docker run` | merged (#246, #252, #258): `frontend` (Caddy) and `backend` (API and worker) next to a PostgreSQL 16 container; no SearXNG (that needs the full Compose deployment) | `deploy/README.md`, `deploy/run/` |

### Acceptance test (2026-12-07)

A browser acceptance test of the whole product on the Z28 deployment, with the real course BMG5109 imported: one
blocker (B-1), eight major findings (M-1 to M-8), 31 minor ones (m-1 to m-31) and seven manual errors (w-1 to w-7).
The report stays outside the repository; the fixes are:

| PR | Finding | What changed |
|---|---|---|
| #247 | B-1, M-4, M-5 | Course content can publish, filter and review check items, so imported drafts can go live; the item editor tags an option with a misconception |
| #248 | M-2 | the instructor manual says what the material scan refuses (ID numbers, dates of birth, secrets, a grade or health detail next to a person); a list of only names and e-mail addresses is accepted |
| #249 | M-6 | a pronoun follow-up may add a few content words and still keeps the conversation |
| #250 | m-31 | model connections never reach the deployment's own containers, loopback or the AWS IPv6 metadata address; "Trusted local" only for the hosts in `llm.connections.trusted_local_hosts` (default: the host of `VLLM_BASE_URL`) |
| #251 | w-1 to w-7 | the manuals match the app; mode B marked as not finished |
| #252 | M-8, m-2 | `backend.env` without quotes, the key command with `--entrypoint python`, checks after the first start |
| #253 | minor (pages) | titles, named tables, French texts, quizzes, focus after navigation, a deep link |
| #254 | m-8, m-11, m-12, m-16, m-23 to m-26 | admin and course administration pages |
| #255 | M-7, m-9, m-10, m-14 | check item options shuffled per student; learner pages |
| #256 | m-4 to m-7, m-28 | sources follow the answer's citations, web links, Stop keeps the text |
| #257 | m-3 | `build_demo` works with Secure cookies over http |
| #258 | — | the Z28 notes say SearXNG needs the full Compose deployment |

Not fixed, by Z's decision (2026-12-07):

- **M-1**: an e-mail address on a reserved or internal domain (`.invalid`, `.internal`) is not recognised and
  reaches the cloud model. Presidio checks the top-level domain; real student addresses (`uottawa.ca`) are caught.
- **M-3**: an archived course is not read-only; only announcements and the invitation code are refused.

The `docker run` scripts are for Linux hosts; in Git Bash on Windows `run.sh` fails (m-1), so its commands were run
by hand for the test.

BMG5109 (kept outside the repository): 50 check items, 20 of them published (5 per module, at least one for each of
the 18 KCs), 30 stay drafts. Prerequisites between KCs of different modules cannot be stored: the content import and
the KC editor refuse them as "unknown prerequisite", so the BMG5109 import keeps prerequisites within a module.

## 3. Decisions taken during the work (not obvious from the code)

- **First account is the admin**: the account from `INSTRUCTOR_*` in `.env` gets the system role `admin`. API v1
  shows an admin as `instructor`.
- **Identity data only in `account`**: privacy invariant 6, checked by E4. A membership keeps an e-mail only
  while pending. Login identities hold `account:<id>`.
- **Invitation codes**: 10 characters, 120 days. Join checks the hash; the code is also stored encrypted with
  `SETTINGS_ENCRYPTION_KEY`, so instructors can see it again (Z, 2026-11-08; #52).
- **Content codes never change** (KC, item, misconception, module): learner data refers to them by code.
  Every edit is checked with the seed checks on the whole course. Edits bump `course.content_version`, and
  running processes reload the served course's content.
- **Course types are the privacy profile files**: a new `profiles/<name>.yaml` is a new course type. The API
  validates against the files, not a fixed list (#47).
- **Usage limits**: config only for now (`limits.usage`); the `usage_*` course settings stay null and are not
  exposed (guide 4.4). The v2 ask endpoints check and count them; API v1 has no limits.
- **One pipeline for every course**: API v2 ask runs the same runner inside a course scope
  (`app/platform/course_scope.py`), which gives the steps the course's content, learner model, retriever and
  conversations. A question without a module uses the topic `general`.
- **CSRF**: on API v2 only; API v1 is frozen and its frontend predates it. The session token is derived from
  the HttpOnly session cookie; before login a double-submit cookie is used.
- **Evaluation is only the end-of-term survey** (advisor meeting 2026-11-12): the rating after each answer and the
  answer-style buttons are removed from the new frontend; `/api/v1/survey` stays (API v1 is frozen) but nothing in
  v2 uses it. Survey answers carry no student ID and no time; a separate row only records that a student answered
  (course-structure.md 4.7).
- **Quizzes are progress, not grades**: multiple choice and true/false, one attempt, graded automatically; AI
  drafts come from the local model only and cannot be published unreviewed; results follow the visibility rules
  (guide 4.8). Targeted material for single students is next term; this term only the learning plan with notes.
- **Tests and demos use the eight open course packs** in `data/demo_courses/`.
- **Credentials are redacted in every course** (`secret_token` in the base profile); lab addresses and
  repository URLs only in ECE.
- **Trusted local needs a known host** (#250): a connection can be "Trusted local" only on a host in
  `llm.connections.trusted_local_hosts`, by default the host of `VLLM_BASE_URL`. Leave both empty only in
  development: then any host is accepted. Without `VLLM_BASE_URL` there is no local model until an admin sets a
  default local connection, so every deployment sets it.
- **Mode B is not finished**: the instructor's individual view stays off (`learner.instructor_individual_view`
  false); the manuals say so (#251).
- **Known scan findings** are listed with their reason in `backend/.pip-audit-ignore` (the bandit baseline
  is empty since #55 and #56); anything new fails CI.

## 4. Open work by owner

What Z did in other owners' areas (for their review): guide section 7.5.

| Owner | Task | Why it matters |
|---|---|---|
| Z | production on Prof. Abbas's AWS (V10), the domain (V11), the production local model and the alert receiver (V12); then the Q12, Q13 and Q15 checklists and the browser test (V17) on the production site | waits for the AWS details |
| T | routing, frontend and web search handover notes (T12, G1-177); review the T-component PRs done by Z (guide 7.5) | handover |
| Z | the 30 revised diagnostic items, with the client; a manual screen reader check | quality |
| all | final report (about 12/20) and the handover to Prof. Abbas | course deliverable |

## 5. Working on the code

```bash
cd backend
python -m pytest -q                              # needs TEST_DATABASE_URL (a PostgreSQL server)
TEST_LEARNER_KNOWLEDGE=rule python -m pytest -q
python -m ruff check . ../scripts
python -m app.export_openapi && (cd ../frontend && npm run gen:api)   # after an API change
```

- Tests ignore the developer's `.env`. Evaluation harnesses do not: a `.env` with removed settings (for
  example `CONTENT__SERVE_UNREVIEWED`) stops them, so remove such lines.
- CI runs the backend tests twice, the evaluation smoke runs (E2, E3, E4, E6, load test), the scans, the
  frontend build and the Docker stack.
- Codex reviews every PR; its threads are resolved before merging.
