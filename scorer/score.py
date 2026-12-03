"""Rank AI opportunities the way a diagnostic would: hours handed back, how ready the data is,
how much the team wants it, whether a leader has asked for it, how long it takes, and how risky it is. Inputs are illustrative.

    python -m scorer.score   # writes scorer/ranked.json
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RISK_GATE = 5  # risk 5 (clinical or regulatory) never goes in a first sprint

PRESETS = {
    "balanced": {"value": 1.0, "speed": 1.0, "adoption": 1.0, "sponsor": 1.0},
    "value_first": {"value": 2.0, "speed": 0.5, "adoption": 0.5, "sponsor": 0.5},
    "quick_wins": {"value": 0.5, "speed": 2.0, "adoption": 1.0, "sponsor": 0.5},
}


def load(path: Path = HERE / "inventory.csv") -> list[dict]:
    rows = []
    for r in csv.DictReader(path.open()):
        for k in ("minutes_per_task", "tasks_per_store_week", "stores", "data_ready", "risk", "effort_weeks", "adoption", "sponsor"):
            r[k] = int(r[k])
        r["share_automatable"] = float(r["share_automatable"])
        r["hours_per_year"] = round(r["minutes_per_task"] * r["tasks_per_store_week"] * r["stores"] * 52 * r["share_automatable"] / 60)
        rows.append(r)
    return rows


def score(rows: list[dict], weights: dict) -> list[dict]:
    """Each factor scaled 0..1 across the inventory, then a weighted sum, then a readiness and risk discount."""
    eligible = [r for r in rows if r["risk"] < RISK_GATE]
    vmax = max(r["hours_per_year"] for r in eligible)
    emax = max(r["effort_weeks"] for r in eligible)
    out = []
    for r in rows:
        if r["risk"] >= RISK_GATE:
            out.append({**r, "score": None, "excluded": "risk 5: clinical or regulatory review first"})
            continue
        value = r["hours_per_year"] / vmax
        speed = 1 - (r["effort_weeks"] - 1) / emax
        adopt = (r["adoption"] - 1) / 4
        raw = (weights["value"] * value + weights["speed"] * speed + weights["adoption"] * adopt
               + weights["sponsor"] * r["sponsor"])
        discount = (0.6 + 0.1 * r["data_ready"]) * (1.1 - 0.1 * r["risk"])
        out.append({**r, "score": round(raw / sum(weights.values()) * discount, 3), "excluded": None})
    ranked = sorted((r for r in out if r["score"] is not None), key=lambda r: -r["score"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    return ranked + [r for r in out if r["score"] is None]


def main() -> None:
    rows = load()
    result = {name: score(rows, w) for name, w in PRESETS.items()}
    (HERE / "ranked.json").write_text(json.dumps({"presets": PRESETS, "risk_gate": RISK_GATE, "ranked": result}, indent=1))
    for name, ranked in result.items():
        print(name, [r["id"] for r in ranked])


if __name__ == "__main__":
    main()
