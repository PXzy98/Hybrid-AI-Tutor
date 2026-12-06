"""Y16: a newer OpenAI model against the current cloud connection, before anyone switches (v7 plan 1d).

Measurement only: it calls hosted models, so it is never part of CI or the unit tests. Hosted models get
fictional or general study questions and the fictional draft module of V16 only (rule 6): no course pack text,
no student data. Each model is called through the app's own cloud client (`factory.build_llm_clients`), so the
request is the one the app would send (Y13 Responses API with `store: false`, Y14 request shape, reasoning).

Phases (one per run):
  hard     the 12 long questions of V13 (`output_lengths.py cloud --hard`) at the app's cloud limit
           (`llm.cloud.max_tokens`): answer, cut-off, time, tokens, reasoning tokens, cost. Counts go to
           results/hard_<label>.jsonl; answer texts only to --raw-dir (outside the repository).
  judge    two judges (OpenRouter) compare the two labels' answers and V16 drafts blind (order shuffled per
           item): results/judge_<what>.jsonl with each judge's choice and a one-line reason.
  summary  the tables of the report.

The model is chosen by the environment as for the app: CLOUD_BASE_URL, CLOUD_API_KEY, CLOUD_MODEL, CLOUD_KIND
and CLOUD_REASONING (see .env.example); keys are read from the env file or the environment, never printed.
`--budget` stops a phase before its estimated cost (from the usage the provider reports, at --in-rate and
--out-rate USD per million tokens) passes the limit.

    python eval/y16-cloud-models/compare.py hard --label deepseek --in-rate 0.14 --out-rate 0.28
    python eval/y16-cloud-models/compare.py hard --label gpt62sol --in-rate 12 --out-rate 60 --budget 3
    python eval/y16-cloud-models/compare.py judge --a deepseek --b gpt62sol
    python eval/y16-cloud-models/compare.py summary --a deepseek --b gpt62sol
"""

import argparse
import asyncio
import json
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
DRAFTS = ROOT / "eval" / "v16-drafts" / "results"
sys.path.insert(0, str(ROOT / "backend"))

# judges as <provider>:<model>: `openrouter` (OPENROUTER_API_KEY; the pack's annotators), `openai`
# (OPENAI_API_KEY) or `vllm` (the lab's trusted local model, VLLM_BASE_URL and VLLM_KEY)
DEFAULT_JUDGES = "openrouter:anthropic/claude-sonnet-5.5,openrouter:openai/gpt-6.1-terra"


def judge_names(spec: str) -> list[str]:
    return [j.strip() for j in spec.split(",") if j.strip()]


def judge_client(name: str, env: dict):
    import openai

    provider, model = name.split(":", 1)
    base, key = {"openrouter": ("https://openrouter.ai/api/v1", env.get("OPENROUTER_API_KEY")),
                 "openai": ("https://api.openai.com/v1", env.get("OPENAI_API_KEY")),
                 "vllm": ((env.get("VLLM_BASE_URL") or "").rstrip("/"),
                          env.get("VLLM_KEY") or "none")}[provider]
    if not base or not key:
        raise SystemExit(f"no address or key for the judge {name}")
    extra = {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}} if provider == "vllm" else {}
    return openai.AsyncOpenAI(base_url=base, api_key=key, timeout=180), model, extra


def hard_questions() -> list[str]:
    """The V13 long questions, from `output_lengths.py` itself (written for that study; no course text)."""
    source = (ROOT / "eval" / "load-test" / "output_lengths.py").read_text(encoding="utf-8")
    start = source.index("CLOUD_HARD_QUESTIONS = [")
    end = source.index("\n]\n", start) + 3
    namespace: dict = {}
    exec(compile(source[start:end], "output_lengths.py", "exec"), namespace)  # a list literal only
    return namespace["CLOUD_HARD_QUESTIONS"]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] \
        if path.exists() else []


class Budget:
    """A spending limit that holds under concurrency: each call reserves its worst case (its prompt and the
    whole output limit) before it is sent, and is settled at the usage the provider reports when it returns.
    A call that does not fit beside the calls in flight waits for them to settle; one that does not fit even
    alone is not sent."""

    def __init__(self, limit: float | None, in_rate: float, out_rate: float) -> None:
        self.limit, self.in_rate, self.out_rate = limit, in_rate, out_rate
        self.spent = self.reserved = 0.0

    def cost(self, prompt: int | None, completion: int | None) -> float:
        return ((prompt or 0) * self.in_rate + (completion or 0) * self.out_rate) / 1_000_000

    async def reserve(self, prompt_estimate: int, limit: int) -> float | None:
        """The amount held for one call, or None when it would pass the limit (the call is not sent)."""
        worst = self.cost(prompt_estimate, limit)
        while self.limit is not None and self.spent + self.reserved + worst > self.limit:
            if self.reserved == 0:
                return None
            await asyncio.sleep(0.05)  # the calls in flight settle at their real cost, mostly below the worst
        self.reserved += worst
        return worst

    def settle(self, held: float, cost: float) -> float:
        self.reserved -= held
        self.spent += cost
        return cost


def prompt_estimate(messages: list[dict]) -> int:
    """An upper bound on the prompt tokens: about one token per three characters, plus the message framing."""
    return sum(len(m["content"]) // 3 + 8 for m in messages)


async def ask_all(client, questions: list[str], system: str, limit: int, budget: Budget,
                  parallel: int = 3) -> tuple[list[dict], list[dict]]:
    """Each question once through `client`: the figures per question and the answer texts."""
    from app.llm.base import LLMCutOffEmpty, LLMError

    slots = asyncio.Semaphore(parallel)
    rows, texts = [], []

    async def one(i: int, question: str) -> None:
        user = f"Topic: Fictional course\n\nStudent question: {question}"
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        estimate = prompt_estimate(messages)
        async with slots:
            held = await budget.reserve(estimate, limit)  # held inside the slot, before sending
            if held is None:
                rows.append({"id": f"h{i}", "ok": False, "error": "budget"})
                return
            t0 = time.perf_counter()
            try:
                r = await client.complete(messages, max_tokens=limit)
            except LLMCutOffEmpty:  # billed: the prompt and the whole limit, spent before any text
                cost = budget.settle(held, budget.cost(estimate, limit))
                rows.append({"id": f"h{i}", "ok": False, "cut_off": True, "empty": True, "limit": limit,
                             "seconds": round(time.perf_counter() - t0, 1), "cost_usd": round(cost, 5)})
                return
            except LLMError as e:  # usage unknown: count the prompt, which may be billed
                cost = budget.settle(held, budget.cost(estimate, 0))
                rows.append({"id": f"h{i}", "ok": False, "error": type(e).__name__,
                             "seconds": round(time.perf_counter() - t0, 1), "cost_usd": round(cost, 5)})
                return
            except BaseException:
                budget.settle(held, held)  # cancelled or crashed: keep the worst case
                raise
            cost = budget.settle(held, budget.cost(r.prompt_tokens or estimate, r.completion_tokens or limit))
            rows.append({"id": f"h{i}", "ok": True, "cut_off": r.cut_off, "limit": limit,
                         "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
                         "reasoning_tokens": getattr(r, "reasoning_tokens", None),
                         "visible_chars": len(r.text),
                         "seconds": round(time.perf_counter() - t0, 1), "cost_usd": round(cost, 5)})
            texts.append({"id": f"h{i}", "question": question, "answer": r.text})

    await asyncio.gather(*(one(i, q) for i, q in enumerate(questions)))
    rows.sort(key=lambda r: int(r["id"][1:]))
    return rows, texts


# ----------------------------------------------------------------------------------------------- hard
async def phase_hard(a) -> None:
    from app.core.config import Settings
    from app.llm import factory
    from app.prompts import system_prompt

    settings = Settings(_env_file=a.env_file)
    if not settings.cloud_enabled:
        raise SystemExit("CLOUD_API_KEY / CLOUD_MODEL are not set")
    client = factory.build_llm_clients(settings)[1]._transport
    limit = settings.llm.cloud.max_tokens
    budget = Budget(a.budget, a.in_rate, a.out_rate)
    rows, texts = await ask_all(client, hard_questions(), system_prompt(subject="general"), limit, budget)
    meta = {"label": a.label, "model": settings.cloud_model, "kind": settings.cloud_kind,
            "reasoning": settings.cloud_reasoning, "limit": limit, "in_rate": a.in_rate,
            "out_rate": a.out_rate}
    write_jsonl(RESULTS / f"hard_{a.label}.jsonl", [{"meta": meta}, *rows])
    write_jsonl(a.raw_dir / f"hard_{a.label}.jsonl", texts)
    ok = sum(r["ok"] for r in rows)
    print(f"{a.label}: {ok}/{len(rows)} answered, {sum(bool(r.get('cut_off')) for r in rows)} cut off, "
          f"{sum(r.get('error') == 'budget' for r in rows)} not sent (budget), estimated cost "
          f"{budget.spent:.4f} USD")


# ---------------------------------------------------------------------------------------------- judge
JUDGE_PROMPT = """You compare two answers of an AI course tutor to the same {what}. Judge correctness first,
then completeness for what was asked, then clarity for a university student. An answer that stops mid-sentence
or leaves out asked parts is incomplete. Do not prefer the longer answer for its length.

{task}

Answer A:
{a}

Answer B:
{b}

Reply with one JSON object only: {{"better": "A" | "B" | "tie", "reason": "<one sentence>"}}"""


async def ask_judge(judge, prompt: str) -> dict:
    client, model, extra = judge
    for attempt in (1, 2, 3):
        try:
            # no length limit: a reasoning judge spends tokens before its verdict
            messages = [{"role": "user", "content": prompt}]
            r = await client.chat.completions.create(model=model, messages=messages, **extra)
            text = (r.choices[0].message.content or "").strip()
            start, end = text.find("{"), text.rfind("}")
            verdict = json.loads(text[start:end + 1])
            if verdict.get("better") in ("A", "B", "tie"):
                return verdict
        except Exception as e:  # noqa: BLE001 - a judge that fails is reported, not fatal
            if attempt == 3:
                return {"better": None, "reason": f"judge failed ({type(e).__name__})"}
        await asyncio.sleep(2 * attempt)
    return {"better": None, "reason": "no valid verdict"}


def pair_up(ids: list[str], a_label: str, b_label: str, answers: dict[str, dict[str, str | None]],
            task: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """The same rule for both models: an item is judged only when both gave a complete answer (answered, not
    cut off, not empty); otherwise it is left out for both and counted, with which side failed. `answers` maps
    each label to {id: the complete answer, or None}; an id missing there counts as not answered."""
    pairs, excluded = [], []
    for i in ids:
        a, b = answers[a_label].get(i), answers[b_label].get(i)
        if a and b:
            pairs.append({"id": i, "task": task[i], "a": a, "b": b})
        else:
            excluded.append({"id": i, "excluded": [lab for lab, x in ((a_label, a), (b_label, b)) if not x]})
    return pairs, excluded


def hard_answers(label: str, raw_dir: Path) -> dict[str, str | None]:
    """The complete answers of a `hard` run: a question that failed, was cut off or was not sent is None."""
    counts = {r["id"]: r for r in read_jsonl(RESULTS / f"hard_{label}.jsonl")[1:]}
    texts = {t["id"]: t["answer"] for t in read_jsonl(raw_dir / f"hard_{label}.jsonl")}
    return {i: (texts.get(i) or None) if r.get("ok") and not r.get("cut_off") else None
            for i, r in counts.items()}


DRAFT_TASK = ("Task: draft {kind} for module 3 of the fictional course ROB 210 (feedback control of a small "
              "rover: open and closed loop, P, I and D terms, steady-state error, a tuning lab).")


def draft_answers(label: str) -> dict[str, str | None]:
    """The raw answer of each cloud draft kind; None when the draft failed or a call was cut off."""
    out = {}
    for r in read_jsonl(DRAFTS / f"drafts_{label}.jsonl"):
        if r.get("model") != "cloud":
            continue
        complete = r.get("ok") and not any(c.get("cut_off") for c in r.get("calls", []))
        out[r["kind"]] = ("\n".join(r.get("raw") or []) or None) if complete else None
    return out


async def phase_judge(a) -> None:
    from dotenv import dotenv_values

    env = dotenv_values(a.env_file)
    judges = {name: judge_client(name, env) for name in judge_names(a.judges)}
    rnd = random.Random(a.seed)
    slots = asyncio.Semaphore(4)
    questions = hard_questions()
    hard_ids = [f"h{i}" for i in range(len(questions))]  # every question, whichever model failed it
    hard = pair_up(hard_ids, a.a, a.b, {a.a: hard_answers(a.a, a.raw_dir), a.b: hard_answers(a.b, a.raw_dir)},
                   {f"h{i}": f"Student question: {q}" for i, q in enumerate(questions)})
    drafts = {a.a: draft_answers(a.draft_a), a.b: draft_answers(a.draft_b)}
    kinds = sorted(set(drafts[a.a]) | set(drafts[a.b]))
    items = {"hard": hard,
             "drafts": pair_up(kinds, a.a, a.b, drafts,
                               {k: DRAFT_TASK.format(kind=k.replace("_", " ")) for k in kinds})}

    async def one(what: str, item: dict) -> dict:
        swap = rnd.random() < 0.5  # the judge does not know which model wrote A
        first, second = (item["b"], item["a"]) if swap else (item["a"], item["b"])
        kind = "question" if what == "hard" else "draft request"
        prompt = JUDGE_PROMPT.format(what=kind, task=item["task"],
                                     a=first, b=second)
        row = {"id": item["id"], "a_label": a.a, "b_label": a.b}
        for judge, client in judges.items():
            async with slots:
                v = await ask_judge(client, prompt)
            better = v.get("better")
            if swap and better in ("A", "B"):
                better = "B" if better == "A" else "A"
            row[judge] = {"better": {"A": a.a, "B": a.b, "tie": "tie"}.get(better), "reason": v.get("reason")}
        return row

    for what, (pairs, excluded) in items.items():
        rows = await asyncio.gather(*(one(what, p) for p in pairs))
        write_jsonl(RESULTS / f"judge_{what}.jsonl", [*rows, *excluded])
        print(f"judged {len(rows)} {what} pairs, left out {len(excluded)} (not complete on both sides)")


# -------------------------------------------------------------------------------------------- summary
def phase_summary(a) -> None:
    lines = ["| Model | Answered | Cut off at limit | Failed | Median s | p90 s | Median output tokens | "
             "Median reasoning tokens | Cost per answer (USD) |", "|---|---|---|---|---|---|---|---|---|"]
    for lab in (a.a, a.b):
        rows = read_jsonl(RESULTS / f"hard_{lab}.jsonl")
        meta, rows = rows[0]["meta"], rows[1:]
        ok = [r for r in rows if r["ok"]]
        secs = sorted(r["seconds"] for r in rows if "seconds" in r)
        out = [r["completion_tokens"] for r in ok if r.get("completion_tokens") is not None]
        reas = [r["reasoning_tokens"] for r in ok if r.get("reasoning_tokens") is not None]
        cost = [r["cost_usd"] for r in ok]
        lines.append(
            f"| {meta['model']} ({meta['kind']}, reasoning {meta['reasoning']}) | {len(ok)} / {len(rows)} | "
            f"{sum(bool(r.get('cut_off')) for r in rows)} | "
            f"{sum(not r['ok'] and not r.get('cut_off') for r in rows)} | "
            f"{statistics.median(secs):.1f} | {secs[min(len(secs) - 1, round(0.9 * (len(secs) - 1)))]:.1f} | "
            f"{statistics.median(out):.0f} | "
            f"{f'{statistics.median(reas):.0f}' if reas else 'not reported'} | "
            f"{statistics.mean(cost):.4f} |" if ok else f"| {lab} | 0 | - | - | - | - | - | - | - |")
    for what in ("hard", "drafts"):
        everything = read_jsonl(RESULTS / f"judge_{what}.jsonl")
        rows = [r for r in everything if "excluded" not in r]
        left_out = [r for r in everything if "excluded" in r]
        if not everything:
            continue
        lines += ["", f"| Judge ({what}, {len(rows)} pairs) | {a.a} better | {a.b} better | tie | failed |",
                  "|---|---|---|---|---|"]
        names = [n for n in rows[0] if ":" in n] if rows else []
        for judge in names:
            votes = [r[judge]["better"] for r in rows]
            lines.append(f"| {judge} | {votes.count(a.a)} | {votes.count(a.b)} | {votes.count('tie')} | "
                         f"{votes.count(None)} |")
        for x, j1 in enumerate(names):  # agreement of each two judges, over the pairs both decided
            for j2 in names[x + 1:]:
                both = [r for r in rows if r[j1]["better"] and r[j2]["better"]]
                agree = sum(r[j1]["better"] == r[j2]["better"] for r in both)
                lines.append(f"| {j1} and {j2} agree | {agree} / {len(both)} | | | |")
        if left_out:  # not complete on one side or both: left out for both models (see pair_up)
            failed = {lab: sum(lab in r["excluded"] for r in left_out) for lab in (a.a, a.b)}
            lines.append(f"| left out (not complete on both sides) | {len(left_out)}: {a.a} failed "
                         f"{failed[a.a]}, {a.b} failed {failed[a.b]} | | | |")
    for lab in (a.draft_a, a.draft_b):
        rows = [r for r in read_jsonl(DRAFTS / f"drafts_{lab}.jsonl") if r.get("model") == "cloud"]
        if rows:
            calls = [c for r in rows for c in r.get("calls", [])]
            lines.append(f"\nDrafts {lab}: {sum(r['ok'] for r in rows)} / {len(rows)} valid")
            if calls:
                lines[-1] += (f", median {statistics.median(c['latency_ms'] for c in calls) / 1000:.1f} s, "
                              f"{sum(c.get('cut_off') or False for c in calls)} cut off")
    text = "\n".join(lines)
    (RESULTS / "summary.md").write_text(text + "\n", encoding="utf-8")
    print(text)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("phase", choices=("hard", "judge", "summary"))
    ap.add_argument("--label", help="hard: the name of this model's run")
    ap.add_argument("--a", default="deepseek")
    ap.add_argument("--b", default="gpt62sol")
    ap.add_argument("--draft-a", default="y16_deepseek", help="judge: drafts_<label>.jsonl of V16")
    ap.add_argument("--draft-b", default="y16_gpt62sol")
    ap.add_argument("--env-file", type=Path, default=ROOT / ".env")
    ap.add_argument("--raw-dir", type=Path, default=ROOT / "var" / "y16")
    ap.add_argument("--in-rate", type=float, default=0.0, help="USD per million input tokens")
    ap.add_argument("--out-rate", type=float, default=0.0, help="USD per million output tokens")
    ap.add_argument("--budget", type=float, default=None, help="stop before the estimate passes this (USD)")
    ap.add_argument("--seed", type=int, default=16)
    ap.add_argument("--judges", default=DEFAULT_JUDGES, help="judge: comma-separated <provider>:<model>")
    a = ap.parse_args()
    if a.phase == "hard":
        if not a.label:
            raise SystemExit("--label is required")
        asyncio.run(phase_hard(a))
    elif a.phase == "judge":
        asyncio.run(phase_judge(a))
    else:
        phase_summary(a)


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
