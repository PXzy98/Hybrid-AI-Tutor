"""X11: learner content of the open course packs for the simulation, drafted as the product drafts it (S15).

What `scripts/build_demo.py --learner-content` does through the API, done here without a server: for the first
modules of each pack (`--modules`, 2 as build_demo's default), the local model drafts the module's knowledge
components, then its check items, then its misconceptions (`generate_structure_draft`), from passages the
pack's index retrieves with the query `draft_jobs.generate` builds (the module title and the module's KCs).
Each draft is then accepted as `CatalogEditor` accepts it:
- a KC the course already has is left out; prerequisites link KCs of the same module only;
- a check item belongs to the first of its KC names the course knows, at that KC's difficulty (drafted KCs
  have none, so `basic`); an item or misconception naming no known KC is left out;
- a failed KC draft leaves the module without content (build_demo stops the module there).
A draft the model leaves incomplete (cut off at its length limit) is drafted again, at most `ATTEMPTS` times
in all, as an instructor would start it again (build_demo drafts what is missing when run again); the log
keeps the attempts.
The packs' `instructor_only/` files are never indexed (`stage_demo_course`). Only the local vLLM is called.

Usage (repository root, packs unpacked: python scripts/fetch_open_courses.py unpack):
    python eval/learner-sim/pack_content.py [--packs DIR] [--modules 2] [--env-file .env]
Writes eval/learner-sim/results/pack_content.json (drafted from open course text, CC BY-NC-SA 4.0).
"""
import argparse
import asyncio
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))
_spec = importlib.util.spec_from_file_location("course_rag_packs_run", ROOT / "eval/course-rag-packs/run.py")
rag_packs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rag_packs)

from app.core.config import Settings  # noqa: E402
from app.core.schemas import Chunk  # noqa: E402
from app.instructor_ai import draft_jobs  # noqa: E402
from app.instructor_ai.structure_drafts import generate_structure_draft  # noqa: E402
from app.llm import factory  # noqa: E402
from app.llm.gateway import FakeGateway  # noqa: E402

OUT = HERE / "results" / "pack_content.json"
ATTEMPTS = 3
KINDS = ("kcs", "check_items", "misconceptions")  # build_demo's LEARNER_KINDS, in its order
OPEN_PACKS = ("harvard_cs50x", "mit_6_002_circuits", "mit_6_006_algorithms", "mit_7_016_intro_biology",
              "mit_7_03_genetics", "mit_hst035_pathology", "mit_hst151_pharmacology", "mit_res_6_007_signals")


def query(title: str, module_kcs: list[dict]) -> str:
    """As draft_jobs.generate: the module title, then the module's KCs (at most 6)."""
    return " ".join([title, *(f"{k['name']} {k['definition']}" for k in module_kcs[:6])]).strip()


def accept(kind: str, items: list[dict], course: dict, module: int) -> int:
    """Add the draft to `course` as CatalogEditor accepts it; returns how many drafted rows were left out."""
    by_name = {k["name"].casefold(): k for k in course["kcs"]}
    if kind == "kcs":
        new = [d for d in items if d["name"].strip().casefold() not in by_name]
        created = []
        for d in new:
            kc = {"id": f"{course['code']}.{len(course['kcs']) + 1}", "module": module,
                  "name": d["name"].strip(),
                  "definition": d["definition"], "difficulty": "basic", "prerequisites": []}
            course["kcs"].append(kc)
            created.append((kc, d.get("prerequisite_names", [])))
            by_name.setdefault(kc["name"].casefold(), kc)
        for kc, names in created:
            for name in names:
                pre = by_name.get(name.casefold())
                if pre is not None and pre["id"] != kc["id"] and pre["module"] == module \
                        and pre["id"] not in kc["prerequisites"]:
                    kc["prerequisites"].append(pre["id"])
        return len(items) - len(new)
    left_out = 0
    for d in items:
        names = d["kc_names"] if kind == "check_items" else [d["kc_name"]]
        kc = next((by_name[n.casefold()] for n in names if n.casefold() in by_name), None)
        if kc is None:
            left_out += 1
        elif kind == "check_items":
            n = sum(i["kc"] == kc["id"] for i in course["items"]) + 1
            course["items"].append({"id": f"{kc['id']}-q{n}", "kc": kc["id"], "level": kc["difficulty"],
                                    "stem": d["question"],
                                    "options": dict(zip("ABCD", d["options"], strict=True)),
                                    "answer": "ABCD"[d["correct_index"]], "explanation": d["explanation"]})
        else:
            course["misconceptions"].append({"id": f"{kc['id']}.MC{len(course['misconceptions']) + 1}",
                                             "kc": kc["id"], "statement": d["incorrect_belief"],
                                             "correction": d["correction"]})
    return left_out


async def draft_pack(pack_dir: Path, modules: int, gateway, settings, log: list) -> dict:
    manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
    course = {"code": manifest["course_code"], "pack": pack_dir.name, "course_type": manifest["course_type"],
              "modules": [], "kcs": [], "items": [], "misconceptions": []}
    with tempfile.TemporaryDirectory() as tmp:
        retriever, refused, how = rag_packs.build_index(pack_dir, manifest, Path(tmp))
        print(f"{pack_dir.name}: indexed {how}; refused {len(refused)} files", flush=True)
        for module in sorted(manifest["modules"], key=lambda m: m["module_order"])[:modules]:
            order = module["module_order"]
            course["modules"].append({"order": order, "title": module["title"]})
            for kind in KINDS:
                module_kcs = [k for k in course["kcs"] if k["module"] == order]
                found = retriever.retrieve(rag_packs.COURSE_ID, order, query(module["title"], module_kcs),
                                           draft_jobs.PASSAGES)
                chunks = [Chunk(text=c.text[:draft_jobs.PASSAGE_CHARS], source=c.source, topic=c.topic,
                                score=c.score, metadata={**c.metadata, "course_id": rag_packs.COURSE_ID})
                          for c in found]
                entry = {"pack": pack_dir.name, "module": order, "kind": kind, "passages": len(chunks),
                         "attempts": 0}
                for _ in range(ATTEMPTS):
                    entry["attempts"] += 1
                    try:
                        draft = await generate_structure_draft(
                            course_id=rag_packs.COURSE_ID, kind=kind, passages=chunks, gateway=gateway,
                            settings=settings, known_kc_names=[k["name"] for k in course["kcs"]])
                    except Exception as e:  # noqa: BLE001 - recorded; build_demo records it and goes on too
                        entry["error"] = f"{type(e).__name__}: {e}"[:200]
                        continue
                    entry.pop("error", None)
                    items = [i.model_dump(exclude={"citations"}) for i in draft.items]
                    entry |= {"drafted": len(items), "left_out": accept(kind, items, course, order)}
                    break
                log.append(entry)
                print("  ", entry, flush=True)
                if kind == "kcs" and "error" in entry:
                    break  # nothing to attach items and misconceptions to
    return course


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--packs", type=Path, default=rag_packs.PACKS_DIR)
    ap.add_argument("--modules", type=int, default=2)
    ap.add_argument("--env-file", type=Path, default=ROOT / ".env")
    a = ap.parse_args()
    settings = Settings(_env_file=a.env_file)
    loc = settings.llm.local
    local = factory.build_local_client(settings, loc.model, temperature=loc.temperature, timeout_s=300,
                                       max_tokens=loc.max_tokens)
    if isinstance(local, factory.NoLocalServer):
        raise SystemExit("VLLM_BASE_URL is not set")
    gateway = FakeGateway({"local": local}, trusted=frozenset({"local"}))
    packs = [a.packs / name for name in OPEN_PACKS]  # the eight open packs of data/demo_courses/README.md
    log: list[dict] = []
    courses = [await draft_pack(p, a.modules, gateway, settings, log) for p in packs]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    note = ("Drafted from MIT OpenCourseWare and Harvard CS50x material, CC BY-NC-SA 4.0 "
            "(see data/demo_courses/<pack>/README.md).")
    OUT.write_text(json.dumps({"license": note,
                               "model": loc.model, "modules_per_pack": a.modules, "log": log,
                               "courses": courses}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    # course text is not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(main())
