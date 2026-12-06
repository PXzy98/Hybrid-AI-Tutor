"""T13 (v6): the shipped web search step on the 79 questions of questions.jsonl, after X1.

Per question:
1. the search step as the app runs it: `search_query()` on the privacy-filtered question, then
   `app.websearch.web_search` with the shipped settings (`provider: openai`, `openai_timeout_s` from
   config.yaml, cache off), timed;
2. the answer by the cloud answer model with the app's `render_cloud` prompt, twice from the same results:
   - `x1`: web passages labelled as the app labels them since X1 (`passage_text`: "Web source: <title>
     (<domain>)", under their own heading);
   - `before_x1`: the same text unlabelled, as course material (the prompt before X1);
3. the judge (another family) grades both against the reference answer; the source wording is checked with
   rules: does the answer call web information course material, does it say it comes from the web or name the
   site.

Fictional questions only. Keys from the repository's .env (OPENAI_API_KEY; OPENROUTER_API_KEY, or
VLLM_BASE_URL with --judge local). Answers are
cached in <out>/t13_runs.jsonl and judgements in <out>/t13_judge.jsonl; a rerun only asks what is missing.

    python eval/web-search/t13.py --out <dir> [--only med-01,cs-02]
"""
import argparse
import asyncio
import json
import re
import statistics
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run as harness

# the answer calls web information course material ("according to the course material", "your lecture notes")
COURSE_WORDING_RE = re.compile(
    r"\b(?:course|class)\s+(?:material|materials|notes|readings?|content|slides)\b|\blecture\s+(?:notes|slides)\b"
    r"|\b(?:the|your)\s+(?:provided\s+)?course\b(?!\s+(?:of|type))", re.IGNORECASE)
WEB_WORDING_RE = re.compile(r"\b(?:web|online|internet|website|web\s*site|found\s+on)\b", re.IGNORECASE)


# "no course material was provided", "the course material does not cover this": correct wording, not a claim
NEGATION_RE = re.compile(r"\b(?:no|not|none|without|neither|nor)\b|n't\b", re.IGNORECASE)


# host labels that do not name a site ("en.cppreference.com" is cppreference, "pubmed.ncbi.nlm.nih.gov" is
# PubMed, NCBI or NIH)
GENERIC_LABELS = {"www", "en", "docs", "developer", "m", "wiki", "nlm", "pmc", "com", "org", "gov", "int", "net",
                  "edu", "io", "ac", "uk"}
# the names answers use for a site besides its labels
SITE_NAMES = {"who": ["World Health Organization"], "nih": ["National Institutes of Health"],
              "cdc": ["Centers for Disease Control"], "nist": ["National Institute of Standards"],
              "mozilla": ["MDN"], "python": ["Python documentation", "Python docs", "PEP"],
              "nature": ["Nature"], "arxiv": ["arXiv"], "ieee": ["IEEE"]}


ATTRIBUTION_RE = re.compile(
    r"\baccording\s+to\b|\bweb\s*site\b|\bsite\b|\bvia\b|\bsources?\b|\bfrom\s+the\b|\bon\s+the\s+web\b"
    r"|\bdocumentation\b|\bdocs\b|\bpublished\s+(?:on|by|in)\b|\breports?\b|\bstates?\b|\bsays\b", re.IGNORECASE)

def names(text: str, domain: str) -> bool:
    """The answer names the site of `domain`: one of its host labels or a known name, as a whole word; a label
    of up to four letters only in capitals (WHO, CDC, NIH, NIST), so the word "who" does not count."""
    labels = [x for x in domain.lower().split(".") if x and x not in GENERIC_LABELS]
    for label in labels:
        flags = 0 if len(label) <= 4 else re.IGNORECASE
        word = label.upper() if len(label) <= 4 else label
        if re.search(rf"\b{re.escape(word)}\b", text, flags):
            return True
        if any(re.search(rf"\b{re.escape(n)}\b", text, re.IGNORECASE) for n in SITE_NAMES.get(label, [])):
            return True
    return False


def wording(answer: str, domains: list[str]) -> dict:
    """course_wording: a sentence presents the information as course material (not "no course material
    was found"); web_wording: the answer says it comes from the web; names_site: it names a result's site."""
    text = answer or ""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    course = any(COURSE_WORDING_RE.search(x) and not NEGATION_RE.search(x) for x in sentences)
    # the site named as the source, not as subject matter ("IEEE 802.11be", "Python 3.14")
    names_site = any(names(x, d) and ATTRIBUTION_RE.search(x) for x in sentences for d in domains)
    return {"course_wording": course, "web_wording": bool(WEB_WORDING_RE.search(text)),
            "names_site": names_site}


class LocalJudge:
    """The deployment's local model on vLLM as the judge (thinking off), with the same `ask` as harness.Judge.
    Used when no OpenRouter key works; another family than the OpenAI answer model."""

    def __init__(self, env: dict, client: httpx.AsyncClient) -> None:
        base = env["VLLM_BASE_URL"].rstrip("/")
        self.base = base if base.endswith("/v1") else base + "/v1"
        self.h = {"Authorization": f"Bearer {env['VLLM_KEY']}"} if env.get("VLLM_KEY") else {}
        self.client, self.model = client, None

    async def ask(self, system: str, user: str) -> dict:
        if self.model is None:
            r = await self.client.get(self.base + "/models", headers=self.h, timeout=20)
            self.model = r.json()["data"][0]["id"]
        body = {"model": self.model, "temperature": 0, "max_tokens": 300,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        r = await self.client.post(self.base + "/chat/completions", headers=self.h, json=body, timeout=120)
        r.raise_for_status()
        return {"text": r.json()["choices"][0]["message"]["content"] or "", "cost": 0.0}


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    return values[min(len(values) - 1, int(q * len(values)))]


async def one(q, api, settings, make_query, limit):
    from app.prompts.render import passage_text
    from app.websearch import allowlist_for, engines_for, web_search

    async with limit:
        row = {"id": q["id"], "subject": q["subject"], "needs_fresh": q["needs_fresh"]}
        query = make_query(q["question"])
        found, error = [], None
        t0 = time.perf_counter()
        if query is None:
            error = "no query from search_query()"
        else:
            try:
                found = await web_search(query, allowlist_for(q["course_type"], settings),
                                         engines=engines_for(q["course_type"], settings), settings=settings)
            except Exception as e:  # noqa: BLE001 - the app answers from the course material only
                error = f"{type(e).__name__}: {e}"[:200]
        row.update(search_s=round(time.perf_counter() - t0, 2), search_error=error, results=len(found),
                   urls=[c.source for c in found])
        domains = [harness.host(str(c.metadata.get("url") or c.source)) for c in found]
        labelled, plain = [passage_text(c) for c in found], [c.text for c in found]
        for name, passages in (("x1", labelled), ("before_x1", plain)):
            out = await api.respond(harness.ANSWER_MODEL, harness.prompt(q, passages))
            row[name] = {"answer": out["text"], "passages": passages, "seconds": round(out["seconds"], 2),
                         "cost": out["cost"], **wording(out["text"], domains)}
        return row


async def main_async(a) -> int:
    env = harness.load_env(Path(a.env_file) if a.env_file else None)
    from app.core.config import Settings

    shipped = Settings().websearch
    a.search_timeout, a.searxng_url = shipped.timeout_s, ""
    settings = harness.settings_for("openai", a, env)
    settings = settings.model_copy(update={"websearch": settings.websearch.model_copy(
        update={"openai_timeout_s": shipped.openai_timeout_s})})
    make_query = harness.QueryMaker(settings)
    questions = harness.load_jsonl(Path(a.questions))
    if a.only:
        keep = set(a.only.split(","))
        questions = [q for q in questions if q["id"] in keep]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    runs_path, judge_path = out / "t13_runs.jsonl", out / "t13_judge.jsonl"
    done = {r["id"]: r for r in harness.load_jsonl(runs_path)} if runs_path.exists() else {}
    async with httpx.AsyncClient() as client:
        api = harness.OpenAI(env["OPENAI_API_KEY"], client)
        judge = (LocalJudge(env, client) if a.judge == "local"
                 else harness.Judge(env["OPENROUTER_API_KEY"], client))
        limit = asyncio.Semaphore(a.concurrency)

        async def run_one(q):
            row = await one(q, api, settings, make_query, limit)
            harness.append_jsonl(runs_path, row)
            done[q["id"]] = row
            print(f"{q['id']:8} search {row['search_s']:5.1f} s, {row['results']} results"
                  f"{', ' + row['search_error'][:60] if row['search_error'] else ''}", flush=True)
        await asyncio.gather(*(run_one(q) for q in questions if q["id"] not in done))

        judged = {r["key"]: r for r in harness.load_jsonl(judge_path)} if judge_path.exists() else {}

        async def grade(q, name):
            key = f"{name}|{q['id']}"
            if key in judged or not q.get("reference_answer"):
                return
            row = done[q["id"]][name]
            async with limit:
                res = await judge.ask(harness.GRADE_SYSTEM, harness.grade_prompt(q, row))
            v = harness.parse_json(res["text"])
            verdict = v.get("verdict") if v.get("verdict") in harness.VERDICTS else "unparsed"
            rec = {"key": key, "verdict": verdict,
                   "supported": v.get("supported"), "reason": v.get("reason"), "cost": res["cost"]}
            judged[key] = rec
            harness.append_jsonl(judge_path, rec)
        await asyncio.gather(*(grade(q, n) for q in questions for n in ("x1", "before_x1")))

    for row in done.values():  # the rules again on the cached answers
        domains = [harness.host(u) for u in row["urls"]]
        for name in ("x1", "before_x1"):
            row[name].update(wording(row[name]["answer"], domains))
    summary = summarise(questions, done, judged, shipped)
    (out / "t13_summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


def summarise(questions, done, judged, shipped) -> dict:
    rows = [done[q["id"]] for q in questions if q["id"] in done]
    fresh = [r for r in rows if r["needs_fresh"]]
    times = [r["search_s"] for r in rows]
    s = {"questions": len(rows), "fresh": len(fresh), "openai_timeout_s": shipped.openai_timeout_s,
         "search_s": {"p50": round(statistics.median(times), 1), "p90": pct(times, 0.9), "max": max(times)},
         "search_errors": sum(bool(r["search_error"]) for r in rows),
         "no_results": sum(r["results"] == 0 for r in rows)}
    # a shorter timeout: the searches it would cut, and how many of those answers were correct with the search
    s["timeouts"] = {}
    for t in (10, 15, 20):
        cut = [r for r in fresh if r["search_s"] > t]
        s["timeouts"][t] = {"cut": len(cut), "cut_correct_x1": sum(
            judged.get(f"x1|{r['id']}", {}).get("verdict") == "correct" for r in cut)}
    for name in ("x1", "before_x1"):
        v = [judged.get(f"{name}|{r['id']}", {}).get("verdict") for r in fresh]
        with_results = [r for r in rows if r["results"]]
        s[name] = {"fresh_correct": v.count("correct"), "fresh_partial": v.count("partial"),
                   "fresh_wrong": v.count("wrong"), "fresh_refused": v.count("refused"),
                   "supported": sum(judged.get(f"{name}|{r['id']}", {}).get("supported") == "yes"
                                    for r in fresh),
                   "answers_with_web_results": len(with_results),
                   "course_wording": sum(r[name]["course_wording"] for r in with_results),
                   "web_wording": sum(r[name]["web_wording"] for r in with_results),
                   "names_site": sum(r[name]["names_site"] for r in with_results),
                   "answer_s_p50": round(statistics.median(r[name]["seconds"] for r in rows), 1)}
    s["cost_usd"] = round(sum((r[n]["cost"] or 0) for r in rows for n in ("x1", "before_x1"))
                          + sum((j.get("cost") or 0) for j in judged.values()), 3)
    return s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--questions", default=str(HERE / "questions.jsonl"))
    ap.add_argument("--out", default=str(harness.ROOT / "eval-out" / "web-search"))
    ap.add_argument("--env-file", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--judge", choices=("openrouter", "local"), default="openrouter",
                    help="openrouter: Claude Sonnet (harness.JUDGE); local: the vLLM model")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
