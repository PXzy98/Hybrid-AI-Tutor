"""Y21: route (and answer) questions about the course itself on the open packs and BMG5109.

Each course is staged and indexed with the S11 harness (`eval/course-rag-packs/run.py`: the course type's
privacy scan, the semantic course index; never `instructor_only/`). Every question then goes through the
steps of the product's semantic route, called in-process as the pipeline calls them: `analyze` with the
heads of the course type and the question type head (`analyze_route`), retrieval from the course page (no
module) with the question kind (`retrieve`), the course information passage (`with_course_info`), the
evidence models when the router asks for them, `decide`, and the passages the answer may use
(`select_passages`). The privacy filter is not run: the questions hold no personal data. Questions are asked
one by one (no conversation).

`--answer` also lets the trusted local vLLM answer the questions routed local, from the selected passages
with the app's own prompt code (`system_prompt` of the course type + `material_block`), and lets the same
model grade them with the S11 answer-quality judge (it grades its own answers: a check, read with the
reviewer's verdicts in results/review.json).

BMG5109 is read from `--bmg` (the folder of its PDF files; not in the repository): its rows are left out of
predictions.jsonl and answers.jsonl, and only its aggregate numbers are in the report.

Usage (repository root):
    python eval/course-questions/run.py --label after [--packs DIR] [--bmg DIR] [--answer --env-file .env]
"""
import argparse
import asyncio
import json
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "course-rag-packs"))

import answer_quality as aq  # noqa: E402  (the S11 answer-quality judge)
import run as rag  # noqa: E402  (the S11 indexing harness)

from app.core.config import get_settings  # noqa: E402
from app.core.schemas import PIIResult, RouteInput  # noqa: E402
from app.prompts import system_prompt  # noqa: E402
from app.prompts.render import COURSE_QUESTION_INSTRUCTION, material_block  # noqa: E402
from app.routing.course_question import is_course_question, referenced_module, unit_reference  # noqa: E402
from app.privacy.profiles import privacy_profile  # noqa: E402
from app.routing.course_info import COURSE_INFO_ORIGIN, with_course_info  # noqa: E402
from app.routing.evidence import assess_evidence, select_passages  # noqa: E402
from app.routing.semantic import SemanticRouter  # noqa: E402

BMG_FILES = {  # file name patterns in the BMG5109 folder -> staged name
    "Syllabus": "syllabus.pdf", "Project Requirments": "project.pdf", "Proposal Template": "proposal_template.pdf",
    "Lecture Note 1": "modules/lecture_1.pdf", "Lecture Note 2": "modules/lecture_2.pdf",
    "Lecture Note 3": "modules/lecture_3.pdf", "Lecture Note 4": "modules/lecture_4.pdf",
    "Lecture Note 5": "modules/lecture_5.pdf",
}
BMG_GOLD = {"syllabus": "syllabus.pdf", "project": "project.pdf", "course_info": "course_info",
            **{f"lecture_{n}": f"modules/lecture_{n}.pdf" for n in range(1, 6)}}


def bmg_pack(folder: Path, tmp: Path) -> Path:
    """A pack folder (manifest + files) for BMG5109, in `tmp`."""
    pack = tmp / "bmg5109"
    modules = []
    for path in sorted(folder.glob("*.pdf")):
        name = next((v for k, v in BMG_FILES.items() if k in path.name), None)
        if name is None:
            continue
        (pack / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, pack / name)
        if name.startswith("modules/"):
            n = int(name.split("_")[1].split(".")[0])
            modules.append({"module_order": n, "title": f"Lecture {n}", "demo_note": name})
    manifest = {"course_code": "BMG5109", "course_title": "Medical Diagnostic Engineering",
                "course_type": "biomedical_engineering", "instructor_only": [],
                "documents": [d for d in ("syllabus.pdf", "project.pdf", "proposal_template.pdf")
                              if (pack / d).exists()],
                "modules": sorted(modules, key=lambda m: m["module_order"])}
    (pack / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return pack


def route_one(router, cfg, retriever, course, modules, row: dict, k: int) -> dict:
    """The semantic route of one question, as the analyze_route, retrieve and route steps compute it."""
    q, course_type = row["question"], row["course_type"]
    base = {"sanitized_question": q, "topic": f"course:{rag.COURSE_ID}", "pii": PIIResult(sanitized_text=q),
            "course_type": course_type}
    x = RouteInput(**base, passage_count=0)
    vector = router.embed(q)
    analysis = router.classify(vector, x.method or cfg.default_method, course_type)
    analysis.question_kind = router.question_kind(vector, course_type)
    kind = analysis.question_kind
    module, retrieve_kind = row["module_order"], kind
    if is_course_question(q):  # the retrieve step (`lecture_scope`): a named lecture is searched in its module
        code = referenced_module(q, modules)
        if code is not None:
            module, retrieve_kind = int(code), "concept"
        elif unit_reference(q) is not None:
            retrieve_kind = "logistics"
    passages = retriever.retrieve(rag.COURSE_ID, module, q, k=k, question_kind=retrieve_kind)
    passages = with_course_info(passages, course, q)
    x = RouteInput(**base, passages=passages, passage_count=len(passages),
                   retrieval_status="returned" if passages else "empty")
    analysis = router.with_course_support(analysis, x)
    threshold = cfg.threshold
    evidence = assess_evidence(x, analysis, cfg) if router.wants_evidence(analysis, threshold) else None
    score = router.decide(x, analysis, threshold, evidence)
    selected = select_passages(x, score.evidence, cfg, logistics=kind == "logistics",
                               fresh=analysis.requires_fresh_evidence,
                               course=score.target == "local" and router.course_question(x, analysis))
    return {"target": score.target, "kind": kind, "is_course_question": kind == "logistics" or is_course_question(q), "reliable": analysis.reliable,
            "cloud_probability": round(analysis.cloud_probability, 3),
            "evidence": score.evidence.status, "reasons": score.reasons,
            "passages": passages, "selected": selected}


def source_of(chunk, mapping) -> str:
    if chunk.metadata.get("origin") == COURSE_INFO_ORIGIN:
        return "course_info"
    return rag.source_to_pack_path(chunk.source, mapping)


async def answer_rows(rows: list[dict], env: dict) -> None:
    """The local answer and the judge's verdict of every row routed local (in place)."""
    import httpx

    vbase = env["VLLM_BASE_URL"].rstrip("/")
    vbase = vbase if vbase.endswith("/v1") else vbase + "/v1"
    key = env.get("VLLM_KEY")
    off = {"chat_template_kwargs": {"enable_thinking": False}}
    async with httpx.AsyncClient() as client:
        model = (await client.get(vbase + "/models", headers=aq.auth(key), timeout=20)).json()["data"][0]["id"]
        for row in rows:
            if row["target"] != "local":
                continue
            texts = row.pop("_texts")
            system = system_prompt(subject=privacy_profile(row["course_type"]).prompt)
            if row["is_course_question"]:  # render_local (Y21)
                system += "\n\n" + COURSE_QUESTION_INSTRUCTION
            user = f"Topic: {row['pack']}\n\n{material_block(texts)}\n\nStudent question: {row['question']}"
            answer, _ = await aq.chat(client, vbase, key, model,
                                      [{"role": "system", "content": system}, {"role": "user", "content": user}],
                                      700, off)
            covered = "yes" if row["gold"] else "no"
            judge = [{"role": "system", "content": aq.JUDGE},
                     {"role": "user", "content": f"Question: {row['question']}\n\nThe question is covered by the "
                      f"course material: {covered}\n\nPassages:\n{material_block(texts)}\n\nTutor answer:\n{answer}"}]
            try:
                text, _ = await aq.chat(client, vbase, key, model, judge, 800, off)
                verdict = json.loads(text[text.index("{"):text.rindex("}") + 1])
            except Exception as e:  # noqa: BLE001 - the row stays, without a verdict
                verdict = {"error": type(e).__name__}
            row.update(answer=answer, **{k: verdict.get(k) for k in ("correct", "grounded", "abstain_ok", "note")})
            print(row["id"], row["target"], {k: row.get(k) for k in ("correct", "grounded", "abstain_ok")},
                  flush=True)


def summarize(rows: list[dict]) -> dict:
    def block(sub):
        n = len(sub)
        local = sum(r["target"] == "local" for r in sub)
        answered = [r for r in sub if r.get("correct") is not None]
        good = [r for r in answered if (r["correct"] == 2 if r["gold"] else r.get("abstain_ok"))]
        return {"questions": n, "local": local, "local_rate": round(local / n, 3) if n else None,
                "gold_retrieved": sum(r["gold_retrieved"] for r in sub if r["gold"]),
                "gold_selected": sum(r["gold_selected"] for r in sub if r["gold"]),
                "answerable": sum(bool(r["gold"]) for r in sub),
                "judged": len(answered), "judged_correct": len(good)}

    out = {"all": block(rows), "open_packs": block([r for r in rows if r["pack"] != "bmg5109"]),
           "bmg5109": block([r for r in rows if r["pack"] == "bmg5109"])}
    for key in ("course_type", "cat", "kind"):
        groups = defaultdict(list)
        for r in rows:
            groups[r[key]].append(r)
        out[key] = {g: block(sub) for g, sub in sorted(groups.items())}
    out["reasons_cloud"] = Counter(r["reasons"][-1] for r in rows if r["target"] == "cloud").most_common()
    out["evidence"] = Counter(f"{r['kind']}/{r['evidence']}" for r in rows).most_common()
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--packs", type=Path, default=rag.PACKS_DIR)
    parser.add_argument("--bmg", type=Path, default=None)
    parser.add_argument("--answer", action="store_true")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    questions = [json.loads(line) for line in (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines()
                 if line.strip()]
    settings = get_settings()
    cfg, k = settings.routing, settings.rag.k
    router = SemanticRouter()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for pack in dict.fromkeys(q["pack"] for q in questions):
            if pack == "bmg5109":
                if args.bmg is None:
                    print("bmg5109: skipped (no --bmg)")
                    continue
                pack_dir = bmg_pack(args.bmg, tmp)
            else:
                pack_dir = args.packs / pack
            manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
            retriever, refused, how = rag.build_index(pack_dir, manifest, tmp / f"index_{pack}")
            mapping = rag.file_map(pack_dir, manifest)
            modules = [(str(m["module_order"]), m.get("title", ""), m["module_order"])
                       for m in manifest["modules"]]
            course = SimpleNamespace(id=rag.COURSE_ID, title=manifest["course_title"],
                                     code=manifest["course_code"], term_label=None)
            print(f"{pack}: indexed {how}; refused {len(refused)} files", flush=True)
            for row in (q for q in questions if q["pack"] == pack):
                gold = {BMG_GOLD.get(g, g) for g in row["gold"]}
                r = route_one(router, cfg, retriever, course, modules, row, k)
                retrieved = [source_of(c, mapping) for c in r.pop("passages")]
                selected = r.pop("selected")
                chosen = [source_of(c, mapping) for c in selected]
                rows.append({**row, **r, "gold_retrieved": bool(gold & set(retrieved)),
                             "gold_selected": bool(gold & set(chosen)), "retrieved": retrieved, "selected": chosen,
                             "refused_files": refused, "_texts": [c.text for c in selected]})
    if args.answer:
        asyncio.run(answer_rows(rows, aq.read_env(args.env_file)))
    for r in rows:
        r.pop("_texts", None)
    summary = summarize(rows)
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / f"metrics_{args.label}.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    public = [r for r in rows if r["pack"] != "bmg5109"]  # BMG5109: aggregate numbers only
    (out / f"predictions_{args.label}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in public), encoding="utf-8")
    (Path(tempfile.gettempdir()) / f"y21_bmg_{args.label}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows if r["pack"] == "bmg5109"), encoding="utf-8")
    a, o, b = summary["all"], summary["open_packs"], summary["bmg5109"]
    print(f"{args.label}: local {a['local']}/{a['questions']} (open packs {o['local']}/{o['questions']}, "
          f"BMG5109 {b['local']}/{b['questions']}); judged correct {a['judged_correct']}/{a['judged']}")


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
