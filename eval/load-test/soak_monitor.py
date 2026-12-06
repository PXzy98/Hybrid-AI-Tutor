"""Q8: what a Compose stack holds during a soak (eval/load-test/app_load.py --minutes ...): memory and CPU of
every container of the project, and the database connections by state, every `--every` seconds.

    python eval/load-test/soak_monitor.py --project scholarmind --minutes 62 --label soak-60

Writes results/soak_<label>.jsonl (one sample per line) and prints a summary per container: memory at the
start, at the end and at most, and the most database connections. Only sizes and counts; no query text.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
UNITS = {"b": 1, "kib": 1024, "mib": 1024**2, "gib": 1024**3, "kb": 1000, "mb": 1000**2, "gb": 1000**3}


def mib(text: str) -> float:
    """`512.3MiB` -> 512.3."""
    m = re.match(r"([\d.]+)\s*([a-zA-Z]+)", text.strip())
    return round(float(m.group(1)) * UNITS[m.group(2).lower()] / 1024**2, 1) if m else 0.0


def containers(project: str) -> dict[str, dict]:
    out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{json .}}"], capture_output=True,
                         text=True, check=True).stdout
    found = {}
    for line in out.splitlines():
        row = json.loads(line)
        if row["Name"].startswith(f"{project}-"):
            found[row["Name"][len(project) + 1:]] = {"mem_mib": mib(row["MemUsage"].split("/")[0]),
                                                     "cpu_pct": float(row["CPUPerc"].rstrip("%") or 0)}
    return found


def connections(project: str, user: str, db: str) -> dict[str, int]:
    sql = ("select coalesce(state, 'other'), count(*) from pg_stat_activity "
           "where datname = current_database() group by 1")
    cmd = ["docker", "exec", f"{project}-db-1", "psql", "-U", user, "-d", db, "-tAF,", "-c", sql]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return {state: int(n) for state, n in (line.split(",") for line in out.splitlines() if line.strip())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True, help="Compose project name (COMPOSE_PROJECT_NAME)")
    ap.add_argument("--minutes", type=float, required=True)
    ap.add_argument("--every", type=float, default=30, help="seconds between samples")
    ap.add_argument("--db-user", default="tutor")
    ap.add_argument("--db-name", default="tutor")
    ap.add_argument("--label", required=True)
    a = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"soak_{a.label}.jsonl"
    samples = []
    t0 = time.monotonic()
    with path.open("w", encoding="utf-8") as f:
        while time.monotonic() - t0 < a.minutes * 60:
            started = time.monotonic()
            sample = {"t_s": round(started - t0), "containers": containers(a.project)}
            try:
                sample["db_connections"] = connections(a.project, a.db_user, a.db_name)
            except subprocess.CalledProcessError:
                sample["db_connections"] = None  # the database did not answer: kept as a gap
            samples.append(sample)
            f.write(json.dumps(sample) + "\n")
            f.flush()
            time.sleep(max(0.0, a.every - (time.monotonic() - started)))
    names = sorted({n for s in samples for n in s["containers"]})
    summary = {}
    for name in names:
        mem = [s["containers"][name]["mem_mib"] for s in samples if name in s["containers"]]
        summary[name] = {"mem_start_mib": mem[0], "mem_end_mib": mem[-1], "mem_max_mib": max(mem)}
    counts = [sum(s["db_connections"].values()) for s in samples if s["db_connections"]]
    summary["db_connections"] = {"start": counts[0] if counts else None,
                                 "end": counts[-1] if counts else None, "max": max(counts, default=None),
                                 "gaps": sum(s["db_connections"] is None for s in samples)}
    (RESULTS / f"soak_{a.label}_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
