"""X8: draft every task of results/inputs.json with one version of the backend.

The same harness as V16 (`eval/v16-drafts/run_drafts.py`): the `app` package of `--backend` is imported, so
each version drafts with its own prompts; `generate_tier1_draft` runs through `FakeGateway` around the app's
own vLLM client (Qwen3.5-9B), at most 4 calls at a time; no database, retriever or job queue in the loop.

`--cloud` drafts the five tasks of V16's fictional module (written for the test; no real course, person or
institution) with the local and the cloud model; only fictional text goes to the cloud model, through the
app's cloud gate (rule 6).

Usage (repository root): python eval/x8-drafts/run_drafts.py --backend backend --label after [--cloud]
Options: --env-file PATH (default: <repository>/.env).
Writes results/drafts_<label>.jsonl (one line per draft, the model's raw answer included).
"""
import argparse
import asyncio
import importlib.util
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
_spec = importlib.util.spec_from_file_location("v16_run_drafts", ROOT / "eval/v16-drafts/run_drafts.py")
v16 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v16)
sys.path.insert(0, str(HERE))
from draft_requests import REQUESTS  # noqa: E402  (no backend import: see draft_requests.py)

COURSE_ID = v16.COURSE_ID
FICTIONAL_TOPIC = "proportional, integral and derivative control of the Marlin rover"


def fictional_case() -> dict:
    tasks = [{"task": name, "kind": "custom", "request": template.format(topic=FICTIONAL_TOPIC),
              "passages": v16.FICTIONAL["passages"]} for name, template in REQUESTS.items()]
    tasks.append({"task": "faq", "kind": "faq", "request": "", "passages": v16.FICTIONAL["passages"]})
    return {"id": v16.FICTIONAL["id"], "pack": "fictional", "course_type": v16.FICTIONAL["course_type"],
            "module_title": v16.FICTIONAL["module_title"], "topic": FICTIONAL_TOPIC, "tasks": tasks}


async def draft_one(app, case: dict, task: dict, model: str, local, cloud, slots) -> dict:
    from app.core.schemas import Chunk

    rec = {"local": v16.Recorder(local, slots)}
    if cloud is not None:
        rec["cloud"] = v16.Recorder(cloud, slots)
    gateway = app.gateway.FakeGateway(rec, trusted=frozenset({"local"}))
    chunks = [Chunk(text=p["text"], source=p["source"], topic=case["id"], score=0.0,
                    metadata={"course_id": COURSE_ID}) for p in task["passages"]]
    row = {"case": case["id"], "task": task["task"], "kind": task["kind"], "model": model, "ok": False,
           "error": None, "title": None, "body": None, "cited_sources": []}
    started = time.monotonic()
    try:
        if model == "cloud":
            if case["pack"] != "fictional":  # rule 6: only fictional material goes to a hosted model
                raise SystemExit("refusing to send course pack text to the cloud model")
            app.draft_jobs._check_cloud_text(task["request"], "", case["course_type"], chunks, [])
        result = await app.drafts.generate_tier1_draft(
            course_id=COURSE_ID, kind=task["kind"], passages=chunks, gateway=gateway,
            settings=SimpleNamespace(local_only=False), request=task["request"],
            **({"model": "cloud"} if model == "cloud" else {}))
        row.update(ok=True, title=result.title, body=result.body, cited_sources=result.cited_sources)
    except Exception as e:  # noqa: BLE001 - recorded, the other drafts go on
        row["error"] = f"{type(e).__name__}: {e}"
    row["seconds"] = round(time.monotonic() - started, 1)
    calls = [c for r in rec.values() for c in r.calls]
    row["raw"] = [c["text"] for c in calls]
    row["completion_tokens"] = sum(c["completion_tokens"] or 0 for c in calls)
    print(f"{case['id']:>20} {task['task']:<15} {model:<5} {'ok' if row['ok'] else 'FAILED'} {row['seconds']} s",
          flush=True)
    return row


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", type=Path, required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--cloud", action="store_true")
    args = parser.parse_args()
    backend = args.backend.resolve()
    sys.path.insert(0, str(backend))
    from app.core.config import Settings
    from app.instructor_ai import draft_jobs, drafts
    from app.llm import factory, gateway

    app = SimpleNamespace(draft_jobs=draft_jobs, drafts=drafts, gateway=gateway)
    settings = Settings(_env_file=args.env_file)
    loc = settings.llm.local
    local = factory.build_local_client(settings, loc.model, temperature=loc.temperature, timeout_s=300,
                                       max_tokens=loc.max_tokens)
    if isinstance(local, factory.NoLocalServer):
        raise SystemExit("VLLM_BASE_URL is not set")
    cloud = None
    if args.cloud:
        from app.llm.openai_compat import OpenAICompatClient

        if not settings.cloud_enabled:
            raise SystemExit("CLOUD_API_KEY / CLOUD_MODEL are not set")
        conf = settings.llm.cloud
        cloud = OpenAICompatClient(settings.cloud_base_url, settings.cloud_api_key.get_secret_value(),
                                   settings.cloud_model, timeout_s=conf.timeout_s, max_tokens=conf.max_tokens)
        cases, models = [fictional_case()], ("local", "cloud")
    else:
        cases = json.loads((HERE / "results" / "inputs.json").read_text(encoding="utf-8"))["cases"]
        models = ("local",)
    slots = asyncio.Semaphore(v16.PARALLEL)
    rows = await asyncio.gather(*[draft_one(app, case, task, model, local, cloud, slots)
                                  for case in cases for task in case["tasks"] for model in models])
    commit = v16.git_commit(backend)
    out = HERE / "results" / f"drafts_{args.label}.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps({"label": args.label, "commit": commit, **row}, ensure_ascii=False) + "\n")
    print(f"{sum(r['ok'] for r in rows)}/{len(rows)} drafts valid; wrote {out}")


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(main())
