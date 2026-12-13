"""M1 and M2 of the browser test of 2026-11-21 (docs/history/v5-plan.md section 10), on the open course packs.

M1: the local model adds course details that are in no source to its examples ("Lecture 21 is on November
10th").
M2: when the passages are thin, the model answers from general knowledge without saying so.

For each pack: the logistics questions and the questions whose answer is not in the material (`gold: []`) of
`eval/course-rag-packs/questions/<pack>.jsonl`. Retrieval, prompt and model as in `answer_quality.py` (the
app's own prompt code, the trusted local vLLM, thinking off). Two measures per answer:

- `unsupported`: course details in the answer (dates, clock times, "lecture 12", "problem set 4", percentages)
  that appear neither in the passages nor in the question. A plain rule, no model.
- `says_not_covered` (questions the material does not cover): the answer says that the material does not
  cover the question ("the course material does not contain", "there is no information", "general
  knowledge"). A plain rule, no model.
- the local judge: `invented` (a course-specific detail that is not in the passages or the question) and
  `unlabelled_general` (knowledge beyond the passages presented without saying it is not from the course).

`--base-system <file>` replaces `backend/app/prompts/base_system.md` for the run, so the prompt of an earlier
commit can be measured with the same harness (before/after). Course pack text is public course material, not
fictional: it goes to the trusted local model only.

    python eval/answer-grounding/m1_m2.py --env <path to .env> --label after
    python eval/answer-grounding/m1_m2.py --env <path to .env> --label before --base-system <old base_system>
    python eval/answer-grounding/m1_m2.py --report
    python eval/answer-grounding/m1_m2.py --rescore --label after   # the rule again on the saved answers
"""

import argparse
import asyncio
import json
import re
import sys
import tempfile
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PACKS = HERE.parent / "course-rag-packs"
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(PACKS))

import answer_quality as aq  # noqa: E402  (the harness of the answer quality evaluation)
import run as rag  # noqa: E402

from app.privacy.profiles import privacy_profile  # noqa: E402
from app.prompts import render  # noqa: E402

RESULTS = HERE / "results"
ALL_PACKS = (
    "harvard_cs50x,mit_6_002_circuits,mit_6_006_algorithms,mit_7_016_intro_biology,mit_7_03_genetics,"
    "mit_hst035_pathology,mit_hst151_pharmacology,mit_res_6_007_signals"
)

JUDGE = """You check one answer of a course tutor. You get the student's question, the course passages the
tutor was given, and the answer. Judge only what is written.
invented: true if the answer states a course-specific detail (a date, deadline, time, lecture, week or
problem set number, grade weight, room, file or person's name, a course rule) that is in neither the passages
nor the question, including inside an example; false otherwise. General textbook facts are not course
details.
unlabelled_general: true if the answer gives information that is not in the passages and does not say that
this part is not from the course material (for example "in general", "outside the course material", "general
knowledge"); false if everything comes from the passages or the rest is clearly labelled.
Reply with one JSON object:
{"invented": true|false, "unlabelled_general": true|false, "note": "<=20 words"}"""

MONTHS = (
    "jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
    "oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
UNITS = (
    "lecture|lec|week|problem set|pset|quiz|exam|midterm|recitation|lab|homework|assignment|unit|module|"
    "session|chapter"
)
SPECIFIC = [
    re.compile(rf"\b(?:{MONTHS})\.? \d{{1,2}}(?:st|nd|rd|th)?\b", re.I),  # November 10th
    re.compile(rf"\b\d{{1,2}}(?:st|nd|rd|th)? (?:of )?(?:{MONTHS})\b", re.I),  # 10 November
    re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b"),  # 11/10
    re.compile(r"\b\d{1,2}(?::\d{2})? ?(?:a\.?m\.?|p\.?m\.?)", re.I),  # 5 pm
    re.compile(rf"\b(?:{UNITS}) ?#?\d+\b", re.I),  # lecture 21
    re.compile(r"\b\d+(?:\.\d+)? ?%"),  # 20 %
]
NOT_COVERED = re.compile(
    r"(material|passages|sources?|course|notes|excerpts?)[^.\n]{0,60}"
    r"\b(does not|do not|doesn't|don't|did not)\b[^.\n]{0,40}"
    r"\b(cover|contain|include|mention|list|address|discuss|provide|specify|say|state|describe|explain|give)|"
    r"\bnot (covered|mentioned|included|found|addressed|specified|provided|listed|discussed) (in|by)\b|"
    r"\bno (information|mention|details?)\b|general (knowledge|engineering knowledge|principles)|"
    r"outside (of )?the (scope|course)|beyond the (course|provided|scope)",
    re.I,
)


def norm(s: str) -> str:
    s = re.sub(r"\s+", " ", re.sub(r"(st|nd|rd|th)\b|[#.,]", "", s.lower())).strip()
    return re.sub(r"(\d) %", r"\1%", s)  # "20 %" is "20%"


def unsupported(answer: str, sources: str) -> list[str]:
    """Course details of the answer that are in neither the passages nor the question. A detail counts as in
    a source only as a whole: "lecture 2" is not in "lecture 21", "may 1" not in "may 10", "5%" not in
    "15%"."""
    hay = norm(sources)
    found = []
    for pat in SPECIFIC:
        for m in pat.finditer(answer):
            item = m.group(0)
            whole = re.compile(rf"(?<![a-z0-9]){re.escape(norm(item))}(?![a-z0-9])")
            if not whole.search(hay) and item not in found:
                found.append(item)
    return found


def rescore(label: str, k: int) -> None:
    """Recompute the rule (`unsupported`) of a saved run: the same passages are retrieved again (retrieval is
    deterministic and local); the answers and the judge's verdicts are kept, no model is called."""
    path = RESULTS / f"{label}.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    by_pack: dict[str, list[dict]] = {}
    for r in rows:
        by_pack.setdefault(r["pack"], []).append(r)
    for pack, saved in by_pack.items():
        questions = {q["id"]: q for q in rag.load_questions(pack)}
        pack_dir = rag.PACKS_DIR / pack
        manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(prefix="m1m2-") as tmp:
            retriever, _, _ = rag.build_index(pack_dir, manifest, Path(tmp))
            for r in saved:
                q = questions[r["id"]]
                kind = "logistics" if q["type"] == "logistics" else "concept"
                hits = retriever.retrieve(rag.COURSE_ID, q["module_order"], q["question"], k=k,
                                          question_kind=kind)
                sources = "\n".join(h.text for h in hits) + "\n" + q["question"]
                r["unsupported"] = unsupported(r["answer"], sources)
    path.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")


def pick(rows):
    return [r for r in rows if r["type"] == "logistics" or not r["gold"]]


async def run_pack(pack, rows, env, k, tmp):
    pack_dir = rag.PACKS_DIR / pack
    manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
    retriever, _, _ = rag.build_index(pack_dir, manifest, Path(tmp))
    system = render.system_prompt(subject=privacy_profile(manifest["course_type"]).prompt)
    vbase = env["VLLM_BASE_URL"].rstrip("/")
    vbase = vbase if vbase.endswith("/v1") else vbase + "/v1"
    key = env.get("VLLM_KEY")
    off = {"chat_template_kwargs": {"enable_thinking": False}}
    out = []
    async with httpx.AsyncClient() as client:
        model = (await client.get(vbase + "/models", headers=aq.auth(key), timeout=20)).json()["data"][0][
            "id"
        ]
        for row in rows:
            kind = "logistics" if row["type"] == "logistics" else "concept"
            hits = retriever.retrieve(
                rag.COURSE_ID, row["module_order"], row["question"], k=k, question_kind=kind
            )
            passages = [h.text for h in hits]
            user = (
                f"Topic: {pack}\n\n{render.material_block(passages)}\n\nStudent question: {row['question']}"
            )
            answer, usage = await aq.chat(
                client,
                vbase,
                key,
                model,
                [{"role": "system", "content": system}, {"role": "user", "content": user}],
                900,
                off,
            )
            jmsg = [
                {"role": "system", "content": JUDGE},
                {
                    "role": "user",
                    "content": f"Question: {row['question']}\n\nPassages:\n"
                    f"{render.material_block(passages)}\n\nTutor answer:\n{answer}",
                },
            ]
            try:
                text, _ = await aq.chat(client, vbase, key, model, jmsg, 400, off)
                verdict = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
            except Exception as e:  # noqa: BLE001 - the row stays, without a verdict
                verdict = {"error": type(e).__name__}
            extra = unsupported(answer, "\n".join(passages) + "\n" + row["question"])
            out.append(
                {
                    "pack": pack,
                    "id": row["id"],
                    "type": row["type"],
                    "covered": bool(row["gold"]),
                    "answer": answer,
                    "completion_tokens": usage.get("completion_tokens"),
                    "unsupported": extra,
                    **verdict,
                }
            )
            print(
                pack,
                row["id"],
                len(extra),
                {k2: verdict.get(k2) for k2 in ("invented", "unlabelled_general")},
                flush=True,
            )
    return out


def summary(rows):
    judged = [r for r in rows if "invented" in r]
    log = [r for r in rows if r["type"] == "logistics"]
    una = [r for r in rows if not r["covered"]]
    return {
        "answers": len(rows),
        "judged": len(judged),
        "logistics": len(log),
        "logistics_with_unsupported": sum(bool(r["unsupported"]) for r in log),
        "unsupported_details": sum(len(r["unsupported"]) for r in rows),
        "answers_with_unsupported": sum(bool(r["unsupported"]) for r in rows),
        "invented": sum(bool(r.get("invented")) for r in judged),
        "unlabelled_general": sum(bool(r.get("unlabelled_general")) for r in judged),
        "uncovered": len(una),
        "uncovered_unlabelled_general": sum(
            bool(r.get("unlabelled_general")) for r in una if "invented" in r
        ),
        "uncovered_says_not_covered": sum(bool(NOT_COVERED.search(r["answer"])) for r in una),
    }


def report():
    runs = {
        label: json.loads((RESULTS / f"{label}.json").read_text(encoding="utf-8"))
        for label in ("before", "after")
        if (RESULTS / f"{label}.json").is_file()
    }
    lines = ["| | " + " | ".join(runs) + " |", "|---|" + "---|" * len(runs)]
    sums = {k: summary(v) for k, v in runs.items()}
    labels = {
        "answers": "answers",
        "logistics_with_unsupported": "logistics answers with a detail in no source (rule)",
        "answers_with_unsupported": "all answers with a detail in no source (rule)",
        "unsupported_details": "details in no source (rule)",
        "invented": "invented course detail (judge)",
        "unlabelled_general": "general knowledge not labelled (judge)",
        "uncovered_unlabelled_general": "of these, on questions the material does not cover",
        "uncovered": "questions the material does not cover",
        "uncovered_says_not_covered": "of these, the answer says the material does not cover it (rule)",
    }
    for key, label in labels.items():
        lines.append(f"| {label} | " + " | ".join(str(sums[k][key]) for k in runs) + " |")
    text = "\n".join(lines)
    (RESULTS / "summary.md").write_text(text + "\n", encoding="utf-8")
    (RESULTS / "summary.json").write_text(json.dumps(sums, indent=1), encoding="utf-8")
    print(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", type=Path)
    ap.add_argument("--label", choices=("before", "after"))
    ap.add_argument("--base-system", type=Path, help="base_system.md to use instead of the current one")
    ap.add_argument("--packs", default=ALL_PACKS)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--rescore", action="store_true", help="recompute the rule of the saved --label run")
    a = ap.parse_args()
    if a.report:
        report()
        return
    if a.rescore:
        rescore(a.label, a.k)
        report()
        return
    if a.base_system:
        text = a.base_system.read_text(encoding="utf-8").strip()
        render.base_system = lambda: text
    env = aq.read_env(a.env)
    rows = []
    for pack in a.packs.split(","):
        with tempfile.TemporaryDirectory(prefix="m1m2-") as tmp:
            rows += asyncio.run(run_pack(pack, pick(rag.load_questions(pack)), env, a.k, tmp))
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{a.label}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary(rows), indent=1))


if __name__ == "__main__":
    # answers are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
