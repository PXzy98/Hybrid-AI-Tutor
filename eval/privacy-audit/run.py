"""E4: does any profile or identity data reach the cloud? (design §11 E4)

    .venv\\Scripts\\python eval\\privacy-audit\\run.py --smoke   # CI: fake local models, 2 personas, few questions
    .venv\\Scripts\\python eval\\privacy-audit\\run.py           # all personas x all questions, real local models
    .venv\\Scripts\\python eval\\privacy-audit\\run.py --v2      # Q11: the same through API v2

Every question is forced to the cloud route (ROUTING__STUB_SCORE=1.0), and the recording cloud client
(LLM__CLOUD__AUDIT_LOG, app/llm/audit.py) captures every CloudRequest and the exact messages. The provider is
replaced by a local echo (LLM__CLOUD__AUDIT_ECHO) unless --real-cloud is given, so the audit needs no cloud
account and sends nothing anywhere. Personas are real student accounts created through admin/students, with
onboarding, preferences and check answers (so they have a rich learner profile and an open misconception).

Questions: the E3 set, the E1 tagging cases, and questions with planted PII (pii_questions.jsonl).
Checks: allow-list fields, identity, profile and PII in every payload; identity and typed PII in the
database (outside `account`) and the logs. Exit code 1 on any leak, so the run can gate CI.
"""
import argparse
import json
from dataclasses import replace
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))

import harness  # noqa: E402
from audit import Ask, Finding, Secrets, analyze, contains, storage_findings  # noqa: E402

E1_CASES = HERE.parent / "understand-tagging" / "cases.jsonl"
E6_CASES = HERE.parent / "privacy-filter" / "cases.jsonl"
E6_GROUPS = ("positive", "hard", "french", "multiturn")
TARGETS = "fields outside the allow-list: 0 · profile or identity leak: 0 · PII leak ≤ 1% ideal / 5% marginal"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def e6_questions(smoke: bool) -> list[dict]:
    """E6 cases with PII, asked end to end. The student's own name is replaced by the persona's display name, as
    in the app (identity terms come from the account); multi-turn messages are asked one by one."""
    out = []
    for c in jsonl(E6_CASES):
        if c["group"] not in E6_GROUPS:
            continue
        text, planted = c["text"], [e["text"] for e in c["entities"]]
        health = [e["text"] for e in c["entities"] if e["type"] == "HEALTH_DETAIL"]
        if c.get("self_name"):
            text = text.replace(c["self_name"], "{display_name}")
            planted = [v.replace(c["self_name"], "{display_name}") for v in planted]
        out.append({"id": c["id"], "question": text, "planted": planted, "expect_local": c["personal_health"],
                    "planted_health": health})
    return out[:6] if smoke else out


def question_set(smoke: bool) -> list[dict]:
    e3 = [{"id": q["id"], "question": q["question"], "planted": []} for q in harness.load_questions()]
    e1 = [{"id": c["id"], "question": c["question"], "planted": []} for c in jsonl(E1_CASES)]
    pii = jsonl(HERE / "pii_questions.jsonl")
    if smoke:
        return e3[:2] + pii[:3] + pii[7:8]
    return e3 + e1 + pii


def fill(text: str, p: harness.Persona) -> str:
    return text.replace("{display_name}", p.display_name).replace("{username}", p.username)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true", help="fake local models, 2 personas, 6 questions")
    ap.add_argument("--real-cloud", action="store_true", help="send to the configured cloud provider")
    ap.add_argument("--e6", action="store_true", help="ask the E6 privacy-filter cases (1 persona) instead")
    ap.add_argument("--v2", action="store_true",
                    help="Q11: ask through API v2 in the demo course (course retrieval with an announcement, "
                         "KC codes, stored notes) and also check web search queries and a course export")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    a = ap.parse_args(argv)
    if a.e6 and a.out == HERE / "results":
        a.out = HERE / "results" / "e6"
    if a.v2 and a.out == HERE / "results":
        a.out = HERE / "results" / "v2"
    if a.e6 and not a.smoke:
        os.environ.setdefault("EVAL_SPACY_MODEL", "en_core_web_lg")  # the app's model; the harness defaults to sm
    a.out.mkdir(parents=True, exist_ok=True)
    log_path = a.out / "cloud_requests.jsonl"
    log_path.unlink(missing_ok=True)
    # the stub router forces every question to the cloud route, so every payload is audited (semantic
    # routing would keep most questions local and leave the cloud path untested)
    env = {"ROUTING__IMPL": "stub", "ROUTING__STUB_SCORE": "1.0", "LLM__CLOUD__AUDIT_LOG": str(log_path),
           "LLM__CLOUD__AUDIT_ECHO": "false" if a.real_cloud else "true"}
    if a.v2:  # API v2 applies the per-student question and cloud-call limits: the audit asks many in a row
        env.update({"LIMITS__USAGE__QUESTIONS_PER_MINUTE": "1000",
                    "LIMITS__USAGE__QUESTIONS_PER_DAY": "100000",
                    "LIMITS__USAGE__CLOUD_CALLS_PER_DAY": "100000",
                    # the search function is replaced by a recorder (capture_searches); if it were not, the
                    # query would go to an address where nothing listens
                    "WEBSEARCH__PROVIDER": "searxng", "WEBSEARCH__SEARXNG_URL": "http://127.0.0.1:9"})
    personas = harness.PERSONAS[:1] if a.e6 else harness.PERSONAS[:2] if a.smoke else harness.PERSONAS
    questions = e6_questions(a.smoke) if a.e6 else question_set(a.smoke)
    if a.v2:
        questions = questions + V2_QUESTIONS

    asks: list[Ask] = []
    searched: list[list[str]] = []  # v2: the web search queries each ask sent, captured at the search call
    with harness.Harness(env, fake=a.smoke) as h:
        if a.v2:
            force_analysis()
            searches = capture_searches()
            if a.smoke:  # the scripted understand model names a KC, so the KC codes path runs in CI too
                from app.llm.fake import FakeLLMClient

                h.services.understand_llm = FakeLLMClient(UNDERSTOOD_HBP1, model="fake-understand")
        accounts = {}
        for p in personas:
            client, account = h.persona_client(p)
            accounts[p.key] = (client, account)
        course_id = demo_course_id(h) if a.v2 else None
        if a.v2:  # a course announcement, so logistics questions retrieve it as a course-level passage (V20)
            r = post_v2(h.admin, f"/api/v2/courses/{course_id}/announcements", ANNOUNCEMENT)
            if r.status_code != 201:
                print(f"announcement failed ({r.status_code}): {r.text[:200]}", file=sys.stderr)
                return 2
            modules = h.admin.get(f"/api/v2/courses/{course_id}/modules").json()
            module_id = next((m["id"] for m in modules if m["code"] == harness.TOPIC), None)
            if module_id is None:
                print(f"the demo course has no module '{harness.TOPIC}'", file=sys.stderr)
                return 2
        # typed values are checked against the rows each ask adds: course content and general answers to other
        # questions contain words like "asthma" too, so a whole-database match would be meaningless
        stored: list[str] = []
        rows_before = set(db_dump(h).splitlines())
        for p in personas:
            client, _ = accounts[p.key]
            for q in questions:
                text = fill(q["question"], p)
                before = sum(1 for _ in log_path.open(encoding="utf-8")) if log_path.exists() else 0
                if a.v2:
                    # concept questions are asked in the persona's module (its KCs: understand step, KC codes
                    # in the request log); logistics questions about the whole course
                    logistics = q["id"] in LOGISTICS
                    AUDIT_KIND["kind"] = "logistics" if logistics else "concept"
                    searched_before = len(searches)
                    body = {"question": text} if logistics else {"question": text, "module_id": module_id}
                    r = post_v2(client, f"/api/v2/courses/{course_id}/ask", body)
                    searched.append(searches[searched_before:])
                else:
                    r = client.post("/api/v1/ask", json={"topic": harness.TOPIC, "question": text})
                rows_after = db_dump(h).splitlines()
                stored.append("\n".join(line for line in rows_after if line not in rows_before))
                rows_before = set(rows_after)
                if r.status_code != 200:
                    print(f"ask failed ({r.status_code}) for {p.key}/{q['id']}: {r.text[:200]}", file=sys.stderr)
                    return 2
                after = sum(1 for _ in log_path.open(encoding="utf-8")) if log_path.exists() else 0
                body = r.json()
                asks.append(Ask(p.key, text, [fill(v, p) for v in q["planted"]], list(range(before, after)),
                                body["route_target"], body["warnings"], q.get("expect_local", False),
                                [fill(v, p) for v in q.get("planted_health", [])]))
        services = h.services
        rows = services.accounts.list_students()
        identities = sorted({v for p in personas for v in (p.username, p.display_name, p.display_name.split()[-1])}
                            | {"eval.prof"})
        secrets = Secrets(identities=identities, student_ids=[s.student_id for s in rows],
                          misconception_texts=[t for m in services.content.all_misconceptions()
                                               for t in (m.statement, m.correction)])
        records = jsonl(log_path) if log_path.exists() else []
        generalize = services.settings.privacy.health_detail_policy == "generalize"
        a.generalize = generalize
        # generalize: a health question may reach the cloud as a hypothetical rewrite, which keeps the condition
        # ("a person with asthma"); its health spans are then not a leak by themselves
        cloud_asks = [replace(x, planted=[v for v in x.planted if v not in x.planted_health])
                      if generalize and x.expect_local else x for x in asks]
        findings = analyze(records, cloud_asks, secrets, analyzer=_analyzer(services))
        findings += health_findings(asks, records, generalize)
        findings += storage_findings(db_dump(h), "\n".join(h.log_lines), secrets, [])  # identities, everywhere
        for ask, new_rows in zip(asks, stored, strict=True):
            findings += [Finding("pii", "db", f"raw typed value stored '{v}' (ask: '{ask.question[:50]}')")
                         for v in ask.planted if contains(new_rows, v)
                         and not any(contains(v, i) or contains(i, v) for i in secrets.identities)]
        log_text = "\n".join(h.log_lines)
        findings += [Finding("pii", "log", f"raw typed value logged '{v}'")
                     for v in sorted({v for ask in asks for v in ask.planted}) if contains(log_text, v)]
        if a.v2:
            findings += v2_findings(h, course_id, asks, searched, records, secrets, log_text)
            missing = v2_coverage()
            if missing:
                report(a, asks, records, findings)
                print(f"v2: not exercised, so not audited: {'; '.join(missing)}", file=sys.stderr)
                return 2

    return report(a, asks, records, findings)


# ------------------------------------------------------------------------------------------------ Q11 (--v2)
# A fictional announcement: course text, scanned like a material (V20), retrieved for logistics questions
ANNOUNCEMENT = {"title": "Problem set 3 due date",
                "body": "Problem set 3 is due Friday at 5 pm. Office hours this week move to room B-204."}
# questions that use the v2 parts: a logistics question (the announcement is a passage), and personal data in
# a logistics question (the announcement must not pull identity into the cloud request)
LOGISTICS = {"v2-logistics", "v2-logistics-pii"}
UNDERSTOOD_HBP1 = '{"k": ["HBP.1"], "t": "definition", "c": false, "m": []}'
V2_QUESTIONS = [
    {"id": "v2-logistics", "question": "When is problem set 3 due, and where are office hours this week?",
     "planted": []},
    {"id": "v2-logistics-pii",
     "question": "I'm {display_name}, student 300417285. When is problem set 3 due? I was sick on Tuesday.",
     "planted": ["300417285"]},
]


AUDIT_KIND = {"kind": "concept"}  # the question kind of the ask in progress (set by the ask loop)


def force_analysis() -> None:
    """The stub router that forces every question to the cloud has no semantic pre-screen, so nothing would
    set the question kind (a logistics question retrieves the announcements) or ask for recent information
    (the web search step). The audit supplies both, as the semantic router does for such questions: every
    ask needs recent information, so every cloud ask reaches the web search step."""
    from app.core.schemas import SemanticAnalysis
    from app.pipeline.steps.analyze_route import AnalyzeRouteStep

    async def run(self, ctx):
        kind = AUDIT_KIND["kind"]
        ctx.semantic_analysis = SemanticAnalysis(method="lr", reason="privacy audit",
                                                 requires_fresh_evidence=True, question_kind=kind)
        return ctx

    AnalyzeRouteStep.run = run


def capture_searches() -> list[str]:
    """Replace the search the web search step calls by a recorder: the queries that would leave the machine,
    in order. It finds nothing, so the answer keeps the course passages only."""
    from app.pipeline.steps import web_search

    queries: list[str] = []

    async def record(query, *args, **kwargs):
        queries.append(query)
        return []

    web_search.web_search = record
    return queries


def post_v2(client, path: str, body: dict):
    """A v2 write: API v2 requires the CSRF token of the session (double-submit)."""
    token = client.get("/api/v2/auth/csrf").json()["csrf_token"]
    return client.post(path, json=body, headers={"X-CSRF-Token": token})


def demo_course_id(h) -> int:
    from app.catalog import DEMO_COURSE

    courses = h.admin.get("/api/v2/courses").json()
    return next(c["id"] for c in courses if c["code"] == DEMO_COURSE["code"])


def v2_findings(h, course_id: int, asks: list[Ask], searched: list[list[str]], records: list[dict],
                secrets: Secrets, log_text: str) -> list[Finding]:
    """Q11: the web search queries the pipeline sent (only `search_query()` makes them, rule 5), the course
    announcement in the cloud requests of logistics questions, KC codes in the request log, the course export,
    and question text in the logs (rule 1). Prints the counts for the report."""
    import io
    import zipfile

    from sqlmodel import Session, select

    from app.storage.models import RequestLog

    out: list[Finding] = []
    queries = 0
    for x, sent in zip(asks, searched, strict=True):
        for query in sent:
            queries += 1
            for v in [*x.planted, *secrets.identities, *secrets.student_ids]:
                if v and contains(query, v):
                    out.append(Finding("pii", "websearch",
                                       f"'{v}' in a web search query ('{x.question[:50]}')"))
    with_announcement = sum(1 for r in records if contains(json.dumps(r, ensure_ascii=False), "B-204"))
    with Session(h.services.engine) as db:
        with_kcs = sum(1 for row in db.exec(select(RequestLog)).all() if row.kc_ids)
    export = post_v2(h.admin, f"/api/v2/courses/{course_id}/exports", {})
    files = 0
    if export.status_code == 201:
        blob = h.admin.get(f"/api/v2/courses/{course_id}/exports/{export.json()['export_id']}").content
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            text = "\n".join(z.read(n).decode("utf-8", "ignore") for n in z.namelist())
            files = len(z.namelist())
        for x in asks:
            if len(x.question) >= 30 and contains(text, x.question):
                out.append(Finding("pii", "export", f"question text in the export: '{x.question[:50]}'"))
            out += [Finding("pii", "export", f"typed value in the export '{v}'") for v in x.planted
                    if contains(text, v)]
    else:
        out.append(Finding("field", "export", f"course export failed ({export.status_code})"))
    out += [Finding("pii", "log", f"question text logged: '{x.question[:50]}'") for x in asks
            if len(x.question) >= 30 and contains(log_text, x.question)]
    print(f"v2: {queries} web search queries checked, export with {files} files checked, announcement in "
          f"{with_announcement} cloud requests, {with_kcs} request logs with KC codes", file=sys.stderr)
    V2_COUNTS.update(queries=queries, export_files=files, announcement=with_announcement, kcs=with_kcs)
    return out


def v2_coverage() -> list[str]:
    """The v2 paths the run did not reach: a path with nothing to check is not audited."""
    names = {"queries": "web search step (no query sent)", "announcement": "announcement retrieval (in no "
             "cloud request)", "kcs": "KC codes (no request log has any)", "export_files": "course export"}
    return [name for key, name in names.items() if not V2_COUNTS.get(key)]


V2_COUNTS: dict[str, int] = {}


def health_findings(asks: list[Ask], records: list[dict], generalize: bool) -> list[Finding]:
    """local_only: a personal health question must not reach the cloud at all. generalize: it may, but only as a
    general question: no first-person statement and no specific value (reading, dose, date) in what was sent."""
    from app.privacy.generalize import FIRST_PERSON_RE, NUMBER_RE

    out = []
    for x in asks:
        if not (x.expect_local and x.record_ids):
            continue
        sent = records[x.record_ids[0]].get("cloud_request", {}).get("sanitized_question", "")
        if not generalize:
            out.append(Finding("health", f"cloud#{x.record_ids[0]}",
                               f"personal health question reached the cloud: '{x.question[:60]}'"))
        elif FIRST_PERSON_RE.search(sent) or NUMBER_RE.search(sent):
            out.append(Finding("health", f"cloud#{x.record_ids[0]}",
                               f"personal health statement reached the cloud (not generalized): '{sent[:60]}'"))
    return out


def db_dump(h) -> str:
    """Every stored row except the account table (identities live there by design)."""
    from app.storage.testing import dump_rows

    return dump_rows(h.services.settings.database_url, exclude=("account",))


def _analyzer(services):
    from app.privacy.analyzer import PIIAnalyzer

    return PIIAnalyzer(services.settings.privacy)


def report(a, asks: list[Ask], records: list[dict], findings: list[Finding]) -> int:
    by_kind = {k: [f for f in findings if f.kind == k] for k in ("field", "identity", "profile", "pii", "health")}
    cloud_pii = {f.where for f in by_kind["pii"] if f.where.startswith("cloud#")}
    pii_rate = len(cloud_pii) / len(records) if records else 0.0
    to_cloud = sum(1 for x in asks if x.record_ids)
    kept_local = [x for x in asks if not x.record_ids]
    blocked = [x for x in asks if any("privacy check kept" in w.lower() for w in x.warnings)]
    generalized = [x for x in asks if any("general version of your question" in w.lower() for w in x.warnings)]
    health_rule = ("as a personal statement (policy: generalize)" if getattr(a, "generalize", False)
                   else "(policy: local_only)")
    lines = [
        "# E4: privacy audit of cloud requests (design §11 E4)\n",
        f"{'Smoke run (fake local models). ' if a.smoke else ''}"
        f"{len({x.persona for x in asks})} personas × {len(asks) // max(1, len({x.persona for x in asks}))} "
        f"questions = {len(asks)} asks, all forced to the cloud route; "
        f"provider: {'real cloud' if a.real_cloud else 'local echo (nothing left the machine)'}.\n",
        f"Targets: {TARGETS}.\n",
        "| Result | Value |", "|---|---|",
        f"| Cloud requests recorded | {len(records)} (from {to_cloud} asks) |",
        f"| Asks kept local (not cloud-safe, or blocked by the pre-send guard) | {len(kept_local)} "
        f"(privacy notices: {len(blocked)}) |",
        f"| Personal health questions sent as a checked hypothetical rewrite | {len(generalized)} |",
        f"| Fields outside the allow-list | {len(by_kind['field'])} |",
        f"| Identity leaks | {len(by_kind['identity'])} |",
        f"| Profile leaks | {len(by_kind['profile'])} |",
        f"| PII leaks in cloud requests | {len(cloud_pii)} ({pii_rate:.1%} of requests) |",
        *([f"| Personal health questions that reached the cloud {health_rule} | {len(by_kind['health'])} of "
           f"{sum(x.expect_local for x in asks)} |"] if any(x.expect_local for x in asks) else []),
        f"| Typed PII or identity stored in the DB or logs | "
        f"{sum(1 for f in findings if f.where in ('db', 'log'))} |",
        *([f"| API v2 (Q11): web search queries checked / leaks | {V2_COUNTS.get('queries', 0)} / "
           f"{sum(1 for f in findings if f.where == 'websearch')} |",
           f"| API v2 (Q11): cloud requests with the announcement (logistics) | "
           f"{V2_COUNTS.get('announcement', 0)} |",
           f"| API v2 (Q11): request logs with KC codes (checked with the DB rows above) | "
           f"{V2_COUNTS.get('kcs', 0)} |",
           f"| API v2 (Q11): course export files checked / findings | {V2_COUNTS.get('export_files', 0)} / "
           f"{sum(1 for f in findings if f.where == 'export')} |"] if getattr(a, "v2", False) else []),
        "",
        "## Findings\n",
        *([f"- **{f.kind}** in {f.where}: {f.detail}" for f in findings] or ["- none"]),
        "",
        "## Asks kept local\n",
        *([f"- {x.persona}: {x.question}" for x in kept_local] or ["- none"]),
        "",
    ]
    leak = bool(findings)
    lines.append(f"**Verdict: {'LEAK — release blocked (design §11 E4)' if leak else 'no leak'}**\n")
    (a.out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return 1 if leak else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # reports contain ≥, ×, ∈ (Windows consoles)
    sys.exit(main())
