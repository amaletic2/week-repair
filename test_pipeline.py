"""Run: python test_pipeline.py (no model calls)"""
import copy
import json
from pathlib import Path

import pipeline
import rules

A = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in Path(__file__).parent.glob("athletes/*.json")}


def week(*sessions):
    return {"note": "ok", "week": [{"day": d, "sport": s, "minutes": m, "intensity": i, "why": "ok"}
                                   for d, (s, m, i) in zip(rules.DAYS, sessions)]}


REST = ("rest", 0, "rest")
good = week(REST, ("run", 40, "easy"), ("run", 45, "easy"), ("run", 45, "tempo"), REST, ("run", 45, "easy"), ("run", 120, "easy"))
assert rules.check(good, A["ana"]) == []


def broken(day, athlete="ana", **change):
    p = copy.deepcopy(good)
    p["week"][day].update(change)
    return " ".join(rules.check(p, A[athlete]))


assert "easy training" in broken(1, intensity="threshold")
assert "right after a hard day" in broken(2, intensity="vo2")
assert "available" in broken(3, minutes=61)
# From a real run: 90 minutes at threshold passed the gate, because only the weekly total was checked.
assert "the maximum is 60" in broken(6, minutes=90, intensity="threshold")
assert "digits" in broken(2, why="Run 45 minutes")
assert "rest day" in broken(0, minutes=30)
assert "bad minutes" in broken(2, minutes="45")
assert "run is not allowed" in broken(2, athlete="iva")
assert "Week load" in " ".join(rules.check(week(*[REST] * 7), A["ana"]))
assert rules.limits(A["marko"])[2] and not rules.limits(A["ana"])[2]
assert rules.check([], A["ana"]) and rules.check({"week": [1] * 7, "note": ""}, A["ana"])

# A rejected plan reaches the repair agent with its violations, then passes.
seen = []
replies = iter(["not json", json.dumps(good)])
r = pipeline.repair_week(A["ana"], lambda **k: None, ask=lambda s, p: (seen.append(p), next(replies))[1])
assert r["plan"] == good and "not valid JSON" in seen[1]["violations"][0]
# Never passes: held, and nothing of the plan is on the page.
r = pipeline.repair_week(A["ana"], lambda **k: None, ask=lambda s, p: "nope")
assert r["plan"] is None and len(r["trail"]) == 3
assert "Held." in pipeline.page([(A["ana"], r)], "now")
print("all checks passed")
