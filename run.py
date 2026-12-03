"""Run both setups on the 30 records, grade them, and write runs/<stamp>/results.json.

    python run.py --runs 3            # live, needs ANTHROPIC_API_KEY
    python run.py --setups specd      # one setup
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from sprint import agent, grade

ROOT = Path(__file__).resolve().parent
GATE = {"min_pass": 28, "max_critical": 0, "of": 30, "every_run": True}


def run_one(setup: str, rec: dict) -> dict:
    out, meta = agent.SETUPS[setup](rec)
    g = grade.grade(rec, out)
    return {"id": rec["id"], "output": out, "meta": meta, **g}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--setups", nargs="+", default=list(agent.SETUPS))
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    records = json.loads((ROOT / "data" / "exams.json").read_text())
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%MZ") + ("" if agent.MODEL == "claude-opus-5-5" else f"-{agent.MODEL}")
    result = {"stamp": stamp, "model": agent.MODEL, "effort": agent.EFFORT, "gate": GATE, "setups": {}}
    for setup in args.setups:
        runs = []
        for i in range(args.runs):
            with ThreadPoolExecutor(args.workers) as ex:
                cases = list(ex.map(lambda r: run_one(setup, r), records))
            passed = sum(c["passed"] for c in cases)
            crit = sum(c["critical"] for c in cases)
            runs.append({"run": i + 1, "passed": passed, "critical": crit, "cases": cases})
            print(f"{setup} run {i + 1}: {passed}/{len(cases)} passed, {crit} critical", flush=True)
        go = all(r["passed"] >= GATE["min_pass"] and r["critical"] <= GATE["max_critical"] for r in runs)
        result["setups"][setup] = {"go": go, "runs": runs}
    out_dir = ROOT / "runs" / stamp
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(result, indent=1))
    pointer = "latest.json" if agent.MODEL == "claude-opus-5-5" else f"latest-{agent.MODEL}.json"
    (ROOT / "runs" / pointer).write_text(json.dumps({"path": f"runs/{stamp}/results.json"}) + "\n")
    print(f"wrote runs/{stamp}/results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
