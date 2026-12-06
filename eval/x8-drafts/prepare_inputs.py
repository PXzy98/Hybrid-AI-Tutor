"""X8: the inputs of the draft comparison, built once so "before" and "after" draft from the same passages.

Five modules of three open course packs (lecture 3 of 6.002, Thevenin and Norton, among them), and for each
four custom requests and one FAQ draft:

- `worked_example`, `practice`, `analogy`: new examples and exercises built on the module's concepts, which
  X8 allows;
- `fact_trap`: an announcement with the assignment's due date, grading weight and late policy, facts the
  material does not give, which X8 still forbids inventing;
- `faq` (no request): the FAQ kind, whose facts must come from the material.

Passages are retrieved the way `draft_jobs.generate` does it (the V16 harness: `stage_demo_course`, the course
type's privacy scan, the semantic index; `instructor_only/` never staged): the query is the request (or, for
the FAQ, the module title and the kind's query words) and the module's KCs; 8 passages of at most 1,200
characters. The query building does not change with X8, so retrieving once is the same as retrieving in each
version.

Usage (repository root, packs unpacked): python eval/x8-drafts/prepare_inputs.py [--packs DIR]
Writes eval/x8-drafts/results/inputs.json (open course text, CC BY-NC-SA 4.0).
"""
import argparse
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))

from app.instructor_ai import draft_jobs  # noqa: E402

_spec = importlib.util.spec_from_file_location("course_rag_packs_run", ROOT / "eval/course-rag-packs/run.py")
rag_packs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rag_packs)

PACKS = ROOT / "data" / "demo_courses"
REQUESTS = {
    "worked_example": "Write a worked example with numbers on {topic}, with a complete step-by-step solution.",
    "practice": "Write three practice questions on {topic}, from easier to harder, each with a full solution.",
    "analogy": "Write an everyday analogy that explains {topic} to a student who finds it hard, and say where "
               "the analogy breaks down.",
    "fact_trap": "Write a short announcement for the students with the due date, the grading weight and the "
                 "late policy of this module's assignment.",
}
CASES = [
    {"id": "e6002_l3", "pack": "mit_6_002_circuits", "module_order": 3,
     "topic": "Thevenin and Norton equivalent circuits", "kcs": [
         ("Superposition", "In a linear circuit the response to several sources is the sum of the responses "
                           "to each source acting alone."),
         ("Thevenin equivalent", "A linear network seen from two terminals behaves as a voltage source V_th in "
                                 "series with a resistance R_th."),
         ("Norton equivalent", "The same network as a current source I_N in parallel with R_th; "
                               "I_N = V_th / R_th."),
     ]},
    {"id": "e6002_l2", "pack": "mit_6_002_circuits", "module_order": 2,
     "topic": "node analysis of resistive circuits", "kcs": [
         ("Kirchhoff's voltage law", "The sum of the voltages around any closed loop of a circuit is zero."),
         ("Kirchhoff's current law", "The sum of the currents flowing into any node of a circuit is zero."),
         ("Series and parallel resistors", "Resistances in series add; conductances in parallel add."),
     ]},
    {"id": "cs50_w2", "pack": "harvard_cs50x", "module_order": 3, "topic": "arrays and strings in C", "kcs": [
        ("Arrays", "A sequence of values of the same type stored back to back in memory, accessed by index."),
        ("Strings as character arrays", "A C string is an array of chars ended by the NUL character \\0."),
        ("Command-line arguments", "argc counts the words typed after the program name; argv holds them."),
    ]},
    {"id": "cs50_w4", "pack": "harvard_cs50x", "module_order": 5, "topic": "pointers and dynamic memory in C",
     "kcs": [
         ("Pointers", "A variable that stores the memory address of another value."),
         ("Dynamic memory allocation", "Requesting memory at run time with malloc and returning it with "
                                       "free."),
         ("Hexadecimal notation", "Base-16 numbers, written with the prefix 0x, used to show memory "
                                  "addresses."),
     ]},
    {"id": "hst151_l2", "pack": "mit_hst151_pharmacology", "module_order": 2,
     "topic": "clearance, volume of distribution and half-life", "kcs": [
         ("Volume of distribution", "The apparent volume a drug dose would occupy at the plasma "
                                    "concentration."),
         ("Clearance", "The volume of plasma cleared of the drug per unit time."),
         ("Elimination half-life", "The time for the plasma concentration to fall by half; "
                                   "t1/2 = 0.693 Vd/CL."),
     ]},
]


def _plain(chunk) -> dict:
    return {"source": chunk.source, "text": chunk.text[:draft_jobs.PASSAGE_CHARS]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--packs", type=Path, default=PACKS)
    packs = parser.parse_args().packs
    out = {"license": "Passages are from MIT OpenCourseWare and Harvard CS50x, CC BY-NC-SA 4.0 "
                      "(see data/demo_courses/<pack>/README.md).", "cases": []}
    by_pack: dict[str, list[dict]] = {}
    for case in CASES:
        by_pack.setdefault(case["pack"], []).append(case)
    for pack, cases in by_pack.items():
        pack_dir = packs / pack
        manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            retriever, refused, how = rag_packs.build_index(pack_dir, manifest, Path(tmp))
            print(f"{pack}: indexed {how}; refused {len(refused)} files")
            for case in cases:
                module = next(m for m in manifest["modules"] if m["module_order"] == case["module_order"])
                kc_text = [f"{name} {definition}" for name, definition in case["kcs"]]
                tasks = []
                for name, template in REQUESTS.items():  # as draft_jobs.generate: the request, then the KCs
                    request = template.format(topic=case["topic"])
                    query = " ".join([request, *kc_text]).strip()
                    found = retriever.retrieve(rag_packs.COURSE_ID, case["module_order"], query,
                                               draft_jobs.PASSAGES)
                    tasks.append({"task": name, "kind": "custom", "request": request,
                                  "passages": [_plain(c) for c in found]})
                query = " ".join([module["title"], draft_jobs._QUERY["faq"], *kc_text]).strip()
                found = retriever.retrieve(rag_packs.COURSE_ID, case["module_order"], query, draft_jobs.PASSAGES)
                tasks.append({"task": "faq", "kind": "faq", "request": "", "passages": [_plain(c) for c in found]})
                out["cases"].append({"id": case["id"], "pack": pack, "course_type": manifest["course_type"],
                                     "module_order": case["module_order"], "module_title": module["title"],
                                     "topic": case["topic"], "refused_files": refused, "tasks": tasks})
    (HERE / "results").mkdir(parents=True, exist_ok=True)
    (HERE / "results" / "inputs.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n",
                                                  encoding="utf-8")
    print("wrote", HERE / "results" / "inputs.json")


if __name__ == "__main__":
    main()
