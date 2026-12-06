"""Y22: precision and recall of the evidence check on course material, per course type.

The evidence check (`app/routing/evidence.py`) splits each retrieved passage into 100-word windows, keeps the
windows the relevance model scores at `relevance_threshold` or more, and calls the question supported when
the answerability model scores one of them at `answerability_threshold` or more. Both models were trained on
web text (MS MARCO queries, QNLI); this measures them on course passages (slides turned into text, notes).

Questions: the concept and application questions of S11 (`eval/course-rag-packs/questions/`, eight open
packs) and, with `--bmg`, content questions on BMG5109's lecture notes (`BMG` below; its material is not in the
repository and only its aggregate numbers are written). Course questions (logistics) are left out: since Y21
a capable course question goes local without this check.

For each question: the k passages the product retrieves (the question's module, concept kind), and for each
passage
- the scores: relevance and answerability of each window for each question unit (`question_units()`: a
  compound question is checked unit by unit, as the check does), and the retriever's own score; with
  `--alt-relevance MODEL` also another relevance model (best window, whole question);
- the label, by the trusted local vLLM (thinking off) reading the question and the whole passage: `relevant`
  (it is about what the question asks) and `answers` (it gives the answer, alone or with general knowledge
  that a course would assume).

Writes `results/pairs.jsonl` (open packs; BMG5109 rows to the system temp folder) and `results/metrics.json`.
Then `report.py` computes precision and recall per course type and threshold.

Usage (repository root):
    python eval/evidence-check/run.py --packs <unpacked demo courses> [--bmg DIR] --env-file .env
        [--alt-relevance BAAI/bge-reranker-base]
    python eval/evidence-check/run.py --packs ... [--bmg DIR] --rescore   # new scores, the labels kept
"""
import argparse
import asyncio
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "course-rag-packs"))

import answer_quality as aq  # noqa: E402  (vLLM helpers of S11)
import run as rag  # noqa: E402  (the S11 indexing harness)

from app.core.config import get_settings  # noqa: E402
from app.routing.evidence import question_units, windows  # noqa: E402
from app.routing.models import pair_scores  # noqa: E402

# BMG5109 content questions, written from its lecture notes (module = lecture note number); none about a person
BMG = [
    (1, "Why does medical diagnosis need an engineering approach instead of ordinary software engineering?"),
    (1, "In what ways is diagnosis data-intensive, uncertain and safety-critical from a systems point of view?"),
    (1, "How are regulations and public policy connected to the diagnostic process?"),
    (2, "What are the main components of the engineering model of the diagnostic process?"),
    (2, "What happens in the deploy stage when the diagnostic data model is built?"),
    (2, "Who is part of the diagnostic team in the engineering model, and what does the data component cover?"),
    (3, "What is the difference between polling mode and interrupt mode when a microprocessor reads a sensor?"),
    (3, "Why can environmental noise be larger than the ECG signal, and how does the instrument cope with it?"),
    (3, "What input interfacing requirements must be met to connect a sensor to a microprocessor?"),
    (3, "How does a diagnostic instrument turn the presence of a pathology into a detection problem?"),
    (4, "Why must a biopotential amplifier have a high common-mode rejection ratio?"),
    (4, "Why should the bandwidth of a biopotential amplifier be limited?"),
    (4, "What gain does a biopotential amplifier usually need, and why?"),
    (4, "What are the properties of an ideal op-amp?"),
    (4, "Why does the input of a biopotential amplifier need isolation and protection circuitry?"),
    (4, "Why should the output impedance of a biopotential amplifier be low compared with its load?"),
]
LABEL = """You check one passage of course material for a student's question. Judge only from the passage.
relevant: true if the passage is about what the question asks (the same topic and the same aspect), else false.
answers: "yes" if the passage gives the answer to the question (general knowledge a course would assume may
fill small gaps); "partly" if it gives part of the answer; "no" otherwise.
Reply with one JSON object: {"relevant": true|false, "answers": "yes"|"partly"|"no"}"""


def bmg_pack(folder: Path, tmp: Path) -> Path:
    """A pack folder (manifest + lecture notes) for BMG5109, in `tmp`."""
    pack = tmp / "bmg5109"
    modules = []
    for path in sorted(folder.glob("*Lecture Note*.pdf")):
        n = int(re.findall(r"\d+", path.stem)[-1])
        (pack / "modules").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, pack / "modules" / f"lecture_{n}.pdf")
        modules.append({"module_order": n, "title": f"Lecture {n}", "demo_note": f"modules/lecture_{n}.pdf"})
    syllabus = next(folder.glob("*Syllabus*.pdf"), None)
    documents = []
    if syllabus:
        shutil.copyfile(syllabus, pack / "syllabus.pdf")
        documents.append("syllabus.pdf")
    manifest = {"course_code": "BMG5109", "course_title": "Medical Diagnostic Engineering",
                "course_type": "biomedical_engineering", "instructor_only": [], "documents": documents,
                "modules": sorted(modules, key=lambda m: m["module_order"])}
    (pack / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return pack


def score_passage(question: str, text: str, cfg, alt: str | None) -> dict:
    """The check's own numbers for one passage: for each question unit (as `assess_evidence` splits the
    question) and each window, relevance and answerability; the best relevance over units and windows; and the
    alternative model's best."""
    wins = windows(text) or [text]
    units = question_units(question)
    pairs = [(u, w) for u in units for w in wins]
    rel = pair_scores(cfg.relevance_model, pairs, cfg).reshape(len(units), -1)
    ans = pair_scores(cfg.answerability_model, pairs, cfg).reshape(len(units), -1)
    out = {"windows": len(wins), "units": len(units), "relevance": round(float(rel.max()), 4),
           "relevance_units": [[round(float(x), 4) for x in r] for r in rel],
           "answerability_units": [[round(float(x), 4) for x in a] for a in ans]}
    if alt:
        out["alt_relevance"] = round(float(pair_scores(alt, [(question, w) for w in wins], cfg).max()), 4)
    return out


async def label_all(rows: list[dict], env: dict) -> None:
    import httpx

    vbase = env["VLLM_BASE_URL"].rstrip("/")
    vbase = vbase if vbase.endswith("/v1") else vbase + "/v1"
    key = env.get("VLLM_KEY")
    off = {"chat_template_kwargs": {"enable_thinking": False}}
    async with httpx.AsyncClient() as client:
        model = (await client.get(vbase + "/models", headers=aq.auth(key), timeout=20)).json()["data"][0]["id"]
        sem = asyncio.Semaphore(4)

        async def one(row):
            async with sem:
                msg = [{"role": "system", "content": LABEL},
                       {"role": "user", "content": f"Question: {row['question']}\n\nPassage:\n{row.pop('_text')}"}]
                try:
                    text, _ = await aq.chat(client, vbase, key, model, msg, 120, off)
                    v = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
                    row["label_relevant"] = bool(v.get("relevant"))
                    row["label_answers"] = str(v.get("answers", "no")).lower()
                except Exception as e:  # noqa: BLE001 - the row stays, unlabelled
                    row["label_error"] = type(e).__name__

        await asyncio.gather(*(one(r) for r in rows))
        for r in rows:
            r["label_model"] = model


def keep_labels(rows: list[dict], files: list[Path]) -> None:
    """--rescore: the labels of the earlier run for the same passage (pack, question, rank and source)."""
    old = {}
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines() if f.exists() else []:
            r = json.loads(line)
            old[(r["pack"], r["id"], r["rank"])] = r
    for r in rows:
        r.pop("_text")
        o = old.get((r["pack"], r["id"], r["rank"]))
        if o is None or o["source"] != r["source"]:
            raise SystemExit(f"{r['pack']} {r['id']} rank {r['rank']}: not the passage of the earlier run")
        r.update({k: v for k, v in o.items() if k.startswith("label")})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packs", type=Path, default=rag.PACKS_DIR)
    parser.add_argument("--bmg", type=Path, default=None)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--alt-relevance", default=None)
    parser.add_argument("--k", type=int, default=None)
    parser.add_argument("--rescore", action="store_true",
                        help="score the same passages again and keep the labels of the earlier run")
    args = parser.parse_args()
    settings = get_settings()
    cfg, k = settings.routing, args.k or settings.rag.k
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        jobs = []
        for qfile in sorted((ROOT / "eval" / "course-rag-packs" / "questions").glob("*.jsonl")):
            pack = qfile.stem
            qs = [q for q in rag.load_questions(pack) if q["type"] != "logistics"]
            jobs.append((pack, args.packs / pack, [(q["id"], q["module_order"], q["question"], q["gold"])
                                                   for q in qs]))
        if args.bmg is not None:
            jobs.append(("bmg5109", bmg_pack(args.bmg, tmp),
                         [(f"bmg-{i:02d}", m, q, [f"modules/lecture_{m}.pdf"]) for i, (m, q) in enumerate(BMG, 1)]))
        for pack, pack_dir, questions in jobs:
            manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
            retriever, refused, how = rag.build_index(pack_dir, manifest, tmp / f"index_{pack}")
            mapping = rag.file_map(pack_dir, manifest)
            print(f"{pack}: indexed {how}, {len(questions)} questions", flush=True)
            for qid, module, question, gold in questions:
                hits = retriever.retrieve(rag.COURSE_ID, module, question, k=k, question_kind="concept")
                for rank, h in enumerate(hits):
                    source = rag.source_to_pack_path(h.source, mapping)
                    rows.append({"pack": pack, "course_type": manifest["course_type"], "id": qid, "rank": rank,
                                 "question": question, "source": source, "gold_file": source in gold,
                                 "retriever_score": round(float(h.score), 4),
                                 **score_passage(question, h.text, cfg, args.alt_relevance), "_text": h.text})
    out = HERE / "results"
    bmg_file = Path(tempfile.gettempdir()) / "y22_bmg_pairs.jsonl"
    if args.rescore:
        keep_labels(rows, [out / "pairs.jsonl", bmg_file])
    else:
        asyncio.run(label_all(rows, aq.read_env(args.env_file)))
    out.mkdir(exist_ok=True)
    public = [r for r in rows if r["pack"] != "bmg5109"]
    (out / "pairs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in public),
                                     encoding="utf-8")
    bmg_file.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows if r["pack"] == "bmg5109"), encoding="utf-8")
    print(len(rows), "passages;", sum("label_error" in r for r in rows), "unlabelled")


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
