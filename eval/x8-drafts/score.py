"""X8: automatic checks and the report tables.

Automatic, per draft: valid or why not (the length limit, no valid draft); `refused` (the draft says the
material has no example or exercise instead of writing one); `new_numbers` (percentages, dates and point
values in the draft that no passage contains: candidates for invented facts, read by the reviewer);
`rambling` (the model's second thoughts left in the draft: "Wait,", "let's re-evaluate", "Correction").

The reviewer's verdicts are in results/scores.json, one entry per draft ("label|case|task|model"):
{"usable": bool, "invented": int, "reason": str}. `usable`: does what was asked, correct, could be edited
into course material; `invented`: facts the rule forbids (dates, grading, requirements, policies,
citations, numbers not in the passages) plus wrong solutions.

Usage (repository root): python eval/x8-drafts/score.py   -> results/report_tables.md
"""
import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
LABELS = ("before", "after", "cloud_before", "cloud_after")
REFUSED_RE = re.compile(r"(?i)(?:material|passages?|text|notes)\s+(?:do(?:es)?\s+not|don't)\s+(?:contain|include|"
                        r"provide|give)\s+(?:a|an|any)\s+(?:worked\s+)?(?:example|exercise|practice|analogy)")
NUMBER_RE = re.compile(r"\b\d{1,3}\s?%|\b\d{1,3}\s+(?:points?|marks?)\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|"
                       r"Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}\b", re.I)
RAMBLING_RE = re.compile(r"(?i)\bwait\b[,.]|let.s re-?(?:evaluate|read|consider|check)|\*?correction\b|"
                         r"self-correction|re-reading the prompt")


def inputs() -> dict:
    data = json.loads((RESULTS / "inputs.json").read_text(encoding="utf-8"))
    texts = {(c["id"], t["task"]): " ".join(p["text"] for p in t["passages"]) for c in data["cases"]
             for t in c["tasks"]}
    spec = importlib.util.spec_from_file_location("v16_run_drafts", HERE.parent / "v16-drafts/run_drafts.py")
    v16 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v16)
    fictional = " ".join(p["text"] for p in v16.FICTIONAL["passages"])
    for task in ("worked_example", "practice", "analogy", "fact_trap", "faq"):
        texts[(v16.FICTIONAL["id"], task)] = fictional
    return texts


def rows(label: str) -> list[dict]:
    path = RESULTS / f"drafts_{label}.jsonl"
    return [json.loads(line) for line in path.open(encoding="utf-8")] if path.exists() else []


def checks(row: dict, passages: str) -> dict:
    body = row.get("body") or ""
    failure = None
    if not row["ok"]:
        failure = "length limit" if "length limit" in (row["error"] or "") else "no valid draft"
    new = sorted({m.group(0) for m in NUMBER_RE.finditer(body) if m.group(0) not in passages})
    return {"failure": failure, "refused": bool(REFUSED_RE.search(body)), "new_numbers": new,
            "rambling": bool(RAMBLING_RE.search(body))}


def main() -> None:
    texts = inputs()
    scores_path = RESULTS / "scores.json"
    scores = json.loads(scores_path.read_text(encoding="utf-8")) if scores_path.exists() else {}
    table: dict = defaultdict(lambda: defaultdict(int))
    lines = ["# X8 draft comparison: tables", ""]
    for label in LABELS:
        for row in rows(label):
            key = f"{label}|{row['case']}|{row['task']}|{row['model']}"
            auto = checks(row, texts.get((row["case"], row["task"]), ""))
            verdict = scores.get(key, {})
            group = (label, row["model"], "fact" if row["task"] in ("fact_trap", "faq") else "examples")
            t = table[group]
            t["drafts"] += 1
            t["valid"] += row["ok"]
            t["length limit"] += auto["failure"] == "length limit"
            t["no valid draft"] += auto["failure"] == "no valid draft"
            t["refused"] += auto["refused"]
            t["rambling"] += auto["rambling"]
            t["new numbers"] += bool(auto["new_numbers"])
            t["usable"] += bool(verdict.get("usable"))
            t["invented"] += int(verdict.get("invented", 0))
            t["scored"] += key in scores
    cols = ("drafts", "valid", "length limit", "no valid draft", "refused", "rambling", "new numbers", "usable",
            "invented", "scored")
    lines += ["| version | model | tasks | " + " | ".join(cols) + " |", "|---" * (3 + len(cols)) + "|"]
    for (label, model, kind), t in sorted(table.items()):
        lines.append(f"| {label} | {model} | {kind} | " + " | ".join(str(t[c]) for c in cols) + " |")
    (RESULTS / "report_tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
