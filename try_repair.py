"""Hand the repair agent each athlete's original, now unsafe week. Real model calls. Run: python try_repair.py"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pipeline
import rules


def one(file):
    athlete = json.loads(file.read_text(encoding="utf-8"))
    week = [{**s, "why": "Original plan."} for s in athlete["original_week"]]
    first = json.dumps({"week": week, "note": "Original plan."})
    entries = []

    def ask(system, payload):
        return first if system == pipeline.PLANNER else pipeline.ask(system, payload)

    pipeline.repair_week(athlete, lambda **e: entries.append(e), ask=ask)
    for e in entries:
        if e["step"] == "plan":
            e["step"] = "original week, no model call"
    return entries


if __name__ == "__main__":
    (pipeline.ROOT / "runs").mkdir(exist_ok=True)
    log = pipeline.ROOT / "runs" / f"{datetime.now():%Y%m%d-%H%M%S}-repair-{pipeline.MODEL}.jsonl"
    with ThreadPoolExecutor(4) as pool:
        for entries in pool.map(one, sorted((pipeline.ROOT / "athletes").glob("*.json"))):
            for e in entries:
                with log.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"model": pipeline.MODEL, **e}, ensure_ascii=False) + "\n")
                print(e["athlete"], "|", e["step"], "|", e.get("error") or e["violations"] or "ok")
