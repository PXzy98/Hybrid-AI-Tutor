"""X11: E1 on the ECE and CS modules with the deployment's local model (vLLM).

    python eval/understand-tagging/courses/run.py --env-file .env [--repeat 1]

Runs the real understand step (prompt, JSON schema and parser of `app.learner.understand`) on
conversations.jsonl with the KCs of content.py, then counts the weak evidence the product would record
(`update_learner.weak_evidence`: confusion -> the first tagged KC, a stated misconception -> its KC; also
the behaviour before X11, confusion -> every tagged KC) and whether
each update is warranted by the labels. The understand step sees only the current question, as in the app.
Writes results/predictions.jsonl and results/metrics.json; `--rescore` recomputes the metrics from the
predictions.
"""
import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(HERE))


def read_env(path: Path) -> None:
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


async def classify(client, content, topic, question):
    from app.learner import understand

    t0 = time.perf_counter()
    try:
        res = await client.complete(understand.messages(content, topic, question),
                                    json_schema=understand.schema(content, topic), max_tokens=200)
        parsed = understand.parse(res.text, content, topic, question)
        return parsed.model_dump(), time.perf_counter() - t0, None
    except Exception as e:  # noqa: BLE001 - a failure is a result too (the step would be skipped)
        return None, time.perf_counter() - t0, type(e).__name__


def weak_updates(row: dict, pred: dict | None, content, first_only: bool = True) -> list[dict]:
    """The weak evidence update_learner records, each marked warranted or not: since X11 confusion counts only
    against the first KC (first_only=False: the behaviour before)."""
    if not pred:
        return []
    out = []
    for mc_id in pred["misconception_ids"]:
        mc = content.misconception(mc_id)
        out.append({"kc": mc.kc, "signal": "misconception", "warranted": mc_id in row["misconception_ids"]})
    if pred["confusion"]:
        out += [{"kc": k, "signal": "confusion", "warranted": row["confusion"] and k in row["kc_ids"]}
                for k in (pred["kc_ids"][:1] if first_only else pred["kc_ids"])]
    return out


def ratio(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def metrics(rows: list[dict], content) -> dict:
    ok = [r for r in rows if r["pred"]]
    by_kind = Counter(r["kind"] for r in rows)
    m: dict = {"questions": len(rows), "by_kind": dict(by_kind), "failed_calls": len(rows) - len(ok)}
    for name, kinds in (("self_contained", ("first", "belief", "confused")), ("follow_up", ("follow_up",))):
        sel = [r for r in ok if r["kind"] in kinds and r["kc_ids"]]
        hits = sum(bool(r["pred"]["kc_ids"]) and r["pred"]["kc_ids"][0] in r["kc_ids"] for r in sel)
        m[f"kc_top1_{name}"] = ratio(hits, len(sel))
        m[f"kc_none_{name}"] = ratio(sum(not r["pred"]["kc_ids"] for r in sel), len(sel))
    off = [r for r in ok if r["kind"] == "off_topic"]
    m["off_topic_no_kc"] = ratio(sum(not r["pred"]["kc_ids"] for r in off), len(off))
    tp = sum(len(set(r["pred"]["misconception_ids"]) & set(r["misconception_ids"])) for r in ok)
    fp = sum(len(set(r["pred"]["misconception_ids"]) - set(r["misconception_ids"])) for r in ok)
    fn = sum(len(set(r["misconception_ids"]) - set(r["pred"]["misconception_ids"])) for r in ok)
    m["misconception_precision"], m["misconception_recall"] = ratio(tp, tp + fp), ratio(tp, tp + fn)
    ctp = sum(r["pred"]["confusion"] and r["confusion"] for r in ok)
    cfp = sum(r["pred"]["confusion"] and not r["confusion"] for r in ok)
    cfn = sum(not r["pred"]["confusion"] and r["confusion"] for r in ok)
    m["confusion_precision"], m["confusion_recall"] = ratio(ctp, ctp + cfp), ratio(ctp, ctp + cfn)
    fu = [r for r in ok if r["kind"] == "follow_up"]
    m["follow_ups_read_as_confusion"] = ratio(sum(r["pred"]["confusion"] for r in fu), len(fu))
    for name, first_only in (("before_x11", False), ("x11", True)):
        per_row = [(r, weak_updates(r, r["pred"], content, first_only)) for r in rows]
        ups = [u for _, us in per_row for u in us]
        w = {"updates": len(ups), "warranted": sum(u["warranted"] for u in ups)}
        w["precision"] = ratio(w["warranted"], len(ups))
        for signal in ("confusion", "misconception"):
            sel = [u for u in ups if u["signal"] == signal]
            w[signal] = f"{sum(u['warranted'] for u in sel)}/{len(sel)}"
        # the cap: at most one weak update per KC per conversation (a conversation stands for a day)
        capped, seen = [], set()
        for r, us in per_row:
            for u in us:
                if (r["conversation"], u["kc"]) not in seen:
                    seen.add((r["conversation"], u["kc"]))
                    capped.append(u)
        w["capped_updates"] = len(capped)
        w["capped_precision"] = ratio(sum(u["warranted"] for u in capped), len(capped))
        m[f"weak_{name}"] = w
    secs = sorted(r["seconds"] for r in rows)
    m["latency_p50_s"] = round(statistics.median(secs), 3)
    m["latency_p95_s"] = round(secs[min(len(secs) - 1, int(0.95 * len(secs)))], 3)
    return m


async def main_async(args) -> int:
    if args.env_file:
        read_env(args.env_file)
    from content import content as course_content

    from app.core.config import get_settings
    from app.llm.factory import build_local_client

    s = get_settings()
    model = args.model or s.llm.understand.model
    client = build_local_client(s, model, temperature=0.0, timeout_s=args.timeout, max_tokens=200)
    content = course_content()
    cases = [json.loads(line) for line in (HERE / "conversations.jsonl").read_text("utf-8").splitlines()
             if line.strip()]
    if not args.rescore:
        await classify(client, content, cases[0]["topic"], "warm-up: what is a resistor?")
    if args.rescore:  # the metrics again from the saved predictions, without the model
        rows = [json.loads(line) for line in (HERE / "results" / "predictions.jsonl").read_text("utf-8")
                .splitlines() if line.strip()]
        m = {"model": model, "repeat": args.repeat, **metrics(rows, content)}
        (HERE / "results" / "metrics.json").write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(m, indent=1))
        return 0
    rows = []
    for _ in range(args.repeat):
        for c in cases:
            pred, secs, err = await classify(client, content, c["topic"], c["question"])
            row = {**c, "pred": pred, "seconds": round(secs, 3), "error": err}
            rows.append(row)
    m = {"model": model, "repeat": args.repeat, **metrics(rows, content)}
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "predictions.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                           encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps(m, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(m, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env-file", type=Path)
    ap.add_argument("--model")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--rescore", action="store_true",
                    help="recompute the metrics from results/predictions.jsonl")
    return asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
