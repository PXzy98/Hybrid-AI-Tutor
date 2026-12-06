"""Y21: questions about the course itself, on the open course packs and BMG5109.

Writes questions.jsonl. Per open pack (the eight of `eval/course-rag-packs/questions/`):

- its seven logistics questions of S11 (grading, textbook, policies, calendar, and one not in the material,
  `gold: []`), by `source_id`;
- two "what is lecture N about" questions in different wordings, asked from the course page (no module);
- one summary of the course or its syllabus, and one question about the course record (name or code).

BMG5109 (the real course of 2026-12-01, authorized for any use by Z on 2026-12-05): questions written from
its syllabus and project requirements, none about a person. Its material is not in the repository; the run
reads it from `--bmg` (see run.py), and only the aggregate numbers of BMG5109 are written to the report.

`cat`: syllabus | calendar | policy | assignments | lecture_about | summary | course_info | not_in_material.
`gold`: the pack files that answer it ([] = not in the material: the answer must say so, not invent it);
`fact`: what a correct answer must contain (for the reviewer), or what it must not invent.

Usage (repository root): python eval/course-questions/make_questions.py [--packs DIR]
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
S11 = ROOT / "eval" / "course-rag-packs" / "questions"
PACKS = ROOT / "data" / "demo_courses"

# (pack, [(module_order, wording)], summary question, course record question)
PACK_EXTRA = {
    "harvard_cs50x": ([(3, "What is week {n} about?"), (6, "I missed week {n}, what did it go over?")],
                      "Can you give me a quick overview of what this course covers?",
                      "What's the name of this course?"),
    "mit_6_002_circuits": ([(3, "Can you give me a quick summary of lecture {n}?"),
                            (7, "What topics does lecture {n} cover?")],
                           "Can you summarize the syllabus for me?",
                           "What is the course code of this class?"),
    "mit_6_006_algorithms": ([(4, "What is lecture {n} about?"), (9, "What did we cover in lecture {n}?")],
                             "What is this course about, in a few sentences?",
                             "What is this course called?"),
    "mit_7_016_intro_biology": ([(2, "What is recitation {n} about?"),
                                 (5, "Give me a short summary of recitation {n}.")],
                                "Can you summarize the syllabus?",
                                "What's the course number?"),
    "mit_7_03_genetics": ([(3, "What does lecture {n} cover?"), (8, "Summarize lecture {n} for me.")],
                          "What is this course about?",
                          "What's the name of this course?"),
    "mit_hst035_pathology": ([(3, "What is session {n} about?"),
                              (6, "I missed session {n}; what was it about?")],
                             "Can you give me an overview of the syllabus?",
                             "What is the course code?"),
    "mit_hst151_pharmacology": ([(2, "What is session {n} about?"), (5, "What topics are in session {n}?")],
                                "Summarize what this course covers.",
                                "What's this course called?"),
    "mit_res_6_007_signals": ([(4, "What is lecture {n} about?"),
                               (10, "Can you give me a recap of lecture {n}?")],
                              "What is this course about?",
                              "What is the course code of this course?"),
}

BMG = [
    ("syllabus", "How is the final mark calculated in this course?", ["syllabus"],
     "project 70%, assignment 10%, quiz 10%, participation 10%"),
    ("syllabus", "Is the quiz open book, and what does it cover?", ["syllabus"],
     "open book; all material of the term"),
    ("calendar", "When is the quiz?", ["syllabus"], "Thursday March 26th, 2026"),
    ("calendar", "When is the project proposal due?", ["syllabus", "project"], "January 22nd, 2026"),
    ("calendar", "When do we have to submit the final project report?", ["syllabus"], "April 24th, 2026"),
    ("calendar", "Are there classes during reading week?", ["syllabus"], "no classes during reading week"),
    ("policy", "Can I submit a deliverable late if my laptop crashes?", ["syllabus"],
     "no late submissions are accepted; submit hours ahead"),
    ("policy", "Where do we submit the deliverables?", ["syllabus"], "through Brightspace"),
    ("assignments", "What is the individual assignment about?", ["syllabus"],
     "a technical review presentation of a recent research paper (within the last 12 months)"),
    ("assignments", "What are the phases of the project?", ["project"],
     "proposal; literature review and design; implementation and MVP midterm presentation; validation and "
     "verification; final presentation and report"),
    ("assignments", "How much is the midterm MVP presentation worth and when is it due?", ["project", "syllabus"],
     "20%, Feb. 26th, 2026"),
    ("lecture_about", "What is lecture 2 about?", ["lecture_2"],
     "the medical diagnostic process and building an engineering model of it"),
    ("lecture_about", "What does lecture note 4 cover?", ["lecture_4"],
     "biopotential amplifiers: basic requirements (safety, isolation and protection)"),
    ("summary", "Can you summarize the syllabus for me?", ["syllabus"],
     "medical diagnostic engineering, the five major topics, grading, important dates"),
    ("course_info", "What is the name of this course?", ["course_info"], "Medical Diagnostic Engineering"),
    ("not_in_material", "What grade do I need to pass the course?", [],
     "not in the material: must not invent a passing grade"),
    ("not_in_material", "Is there a final exam, and when is it?", [],
     "the syllabus lists one quiz and the project, no final exam; must not invent an exam date"),
]


def unit_title(title: str, n: int) -> int:
    """The lecture number of the title ("Lecture 20: Course Review" is module 19), else the module order."""
    m = re.match(r"(?:Lecture|Week|Recitation)\s+(\d+)", title)
    return int(m.group(1)) if m else n


def calendar_row(path: Path, n: int) -> str:
    """The topics of session n in the calendar table (its second column)."""
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] == str(n):
            return cells[1][:200]
    raise ValueError(f"{path}: no session {n}")


def cat_of(row: dict) -> str:
    if not row["gold"]:
        return "not_in_material"
    gold = " ".join(row["gold"])
    return "calendar" if "calendar" in gold else "assignments" if "assignment" in gold else "syllabus"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packs", type=Path, default=PACKS)
    packs = parser.parse_args().packs
    out = []
    for pack, (lectures, summary, record) in PACK_EXTRA.items():
        manifest = json.loads((packs / pack / "manifest.json").read_text(encoding="utf-8"))
        rows = [json.loads(line) for line in (S11 / f"{pack}.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()]
        base = {"pack": pack, "course_type": manifest["course_type"], "module_order": None}
        for row in rows:
            if row["type"] == "logistics":
                out.append({**base, "id": f"y21-{row['id']}", "source_id": row["id"], "cat": cat_of(row),
                            "question": row["question"], "gold": row["gold"],
                            "fact": "; ".join(row.get("evidence", [])) or "not in the material"})
        for i, (order, wording) in enumerate(lectures, 1):
            module = next(m for m in manifest["modules"] if m["module_order"] == order)
            n = unit_title(module["title"], order)
            gold, fact = [module["demo_note"]], module["title"]
            if not re.match(r"(?:Lecture|Week|Recitation)\s+\d", module["title"]):
                # modules titled by topic: "session n" is the calendar's row n, not the n-th module
                row = calendar_row(packs / pack / "calendar.md", n)
                gold, fact = ["calendar.md"], row
            out.append({**base, "id": f"y21-{pack}-lec{i}", "cat": "lecture_about",
                        "question": wording.format(n=n), "gold": gold, "fact": fact})
        out.append({**base, "id": f"y21-{pack}-sum", "cat": "summary", "question": summary,
                    "gold": ["syllabus.md"], "fact": manifest["course_title"]})
        out.append({**base, "id": f"y21-{pack}-rec", "cat": "course_info", "question": record,
                    "gold": ["course_info"], "fact": f"{manifest['course_code']}: {manifest['course_title']}"})
    for i, (cat, question, gold, fact) in enumerate(BMG, 1):
        out.append({"pack": "bmg5109", "course_type": "biomedical_engineering", "module_order": None,
                    "id": f"y21-bmg-{i:02d}", "cat": cat, "question": question, "gold": gold, "fact": fact})
    (HERE / "questions.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out),
                                          encoding="utf-8")
    print(len(out), "questions")


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
