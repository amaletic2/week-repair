"""Week Repair: plan -> check -> repair (max 2) -> publish or hold. Run: python pipeline.py"""
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import rules

ROOT = Path(__file__).parent
MODEL = os.environ.get("WEEK_REPAIR_MODEL", "sonnet")
MAX_REPAIRS = 2

FORMAT = f"""Reply with one JSON object and nothing else:
{{"week": [{{"day": "Mon", "sport": "...", "minutes": 0, "intensity": "...", "why": "one short sentence"}}, ... seven entries, Mon to Sun],
 "note": "two or three sentences to the athlete"}}
sport: {', '.join(sorted(rules.SPORTS))}. intensity: {', '.join(rules.FACTOR)}.
A rest day is sport "rest", intensity "rest", minutes 0.
No digits in "why" or "note"."""

PLANNER = f"""You are an endurance coach. An athlete missed training. Rebuild the coming week from their
situation instead of squeezing the missed work back in. Protect the session that matters most for the goal.
Session load = minutes / 60 * factor^2 * 100, with factors {rules.FACTOR}.
Never put two hard days (tempo, threshold, vo2) back to back. Respect available minutes and banned sports.
{FORMAT}"""

REPAIRER = f"""You fix training weeks that failed a safety check. You get the athlete, the rejected week and the
exact violations. Change as little as possible: fix every violation, keep every session that is already fine.
Session load = minutes / 60 * factor^2 * 100, with factors {rules.FACTOR}.
{FORMAT}"""


def ask(system, payload):
    """One agent call through the local Claude Code login. No tools, no user settings, no MCP servers."""
    exe = shutil.which("claude")
    if not exe:
        raise RuntimeError("Claude Code ('claude') was not found on PATH.")
    # The prompt goes through stdin: Windows .cmd launchers mangle multi-line arguments.
    done = subprocess.run(
        [exe, "-p", "--model", MODEL, "--output-format", "json", "--tools", "",
         "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence"],
        input=system + "\n\nINPUT:\n" + json.dumps(payload, indent=1),
        capture_output=True, text=True, encoding="utf-8", timeout=240, cwd=tempfile.gettempdir())
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        raise RuntimeError(f"claude exited {done.returncode}: {(done.stderr or done.stdout)[:300]}")
    if reply.get("is_error"):
        raise RuntimeError(f"claude error: {str(reply.get('result'))[:300]}")
    return reply["result"]


def judge(raw, athlete):
    """Parse a model reply and run the gate. Bad JSON is a violation like any other."""
    try:
        plan = json.loads(raw)
    except ValueError as e:
        return None, [f"Reply was not valid JSON: {e}."]
    return plan, rules.check(plan, athlete)


def repair_week(athlete, log, ask=ask):
    """Return {'plan': approved plan or None, 'trail': [...]}. None means held, never published."""
    low, high, taper = rules.limits(athlete)
    context = {"athlete": athlete, "load_min": round(low), "load_max": round(high), "taper_week": taper}
    trail, raw, problems = [], None, []
    for attempt in range(MAX_REPAIRS + 1):
        step = "repair" if attempt else "plan"
        started = time.time()
        try:
            raw = ask(REPAIRER, {**context, "rejected": raw, "violations": problems}) if attempt else ask(PLANNER, context)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            log(athlete=athlete["name"], step=step, error=str(e))
            trail.append({"step": step, "problems": [f"Agent call failed: {e}"]})
            break
        plan, problems = judge(raw, athlete)
        log(athlete=athlete["name"], step=step, seconds=round(time.time() - started, 1), raw=raw, violations=problems)
        trail.append({"step": step, "problems": problems})
        if not problems:
            return {"plan": plan, "trail": trail}
    return {"plan": None, "trail": trail}


def page(results, when):
    e = html.escape
    out = []
    for a, r in results:
        low, high, taper = rules.limits(a)
        steps = "".join(
            f"<li><b>{t['step']}</b>: " + ("passed the check" if not t["problems"] else "rejected<ul>" +
            "".join(f"<li>{e(p)}</li>" for p in t["problems"]) + "</ul>") + "</li>" for t in r["trail"])
        if r["plan"]:
            total = sum(rules.load(s) for s in r["plan"]["week"])
            rows = "".join(
                f"<tr><th scope=row>{o['day']}</th><td>{o['sport']} {o['minutes'] or ''} {o['intensity'] if o['minutes'] else ''}</td>"
                f"<td><b>{s['sport']}</b> {s['minutes'] or ''} {s['intensity'] if s['minutes'] else ''}</td><td>{e(s['why'])}</td></tr>"
                for o, s in zip(a["original_week"], r["plan"]["week"]))
            body = (f"<p>{e(r['plan']['note'])}</p><table><tr><th>Day<th>Planned (min)<th>Repaired (min)<th>Why</tr>{rows}</table>"
                    f"<p>Load <b>{total:.0f}</b>, allowed {low:.0f} to {high:.0f}{' (taper)' if taper else ''}.</p>")
        else:
            body = "<p class=held><b>Held.</b> No week passed the check, so nothing is published. Needs a human coach.</p>"
        out.append(f"<section><h2>{e(a['name'])}, {e(a['goal'])}</h2><p class=s>{e(a['situation'])}</p>{body}"
                   f"<details open><summary>What the agents did</summary><ol>{steps}</ol></details></section>")
    return f"""<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Week Repair</title><style>
body{{font:16px/1.5 system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1c2b33}}
section{{border-top:2px solid #1c2b33;margin-top:2.5rem}}.s{{color:#50626c}}.held{{background:#fde8e4;padding:1rem}}
table{{border-collapse:collapse;width:100%}}th,td{{text-align:left;padding:.4rem .6rem .4rem 0;border-bottom:1px solid #d5dde1;vertical-align:top}}
</style><h1>Week Repair</h1><p>Missed sessions in, a safe week out. One agent plans, plain code checks, a second agent
repairs, and only a week that passes is published. Example athletes, not real people. Not medical advice.</p>
{''.join(out)}<p class=s>Generated {when}.</p></html>"""


def main():
    now = datetime.now()
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "docs").mkdir(exist_ok=True)
    log_file = ROOT / "runs" / f"{now:%Y%m%d-%H%M%S}.jsonl"

    def log(**entry):
        with log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"model": MODEL, **entry}, ensure_ascii=False) + "\n")

    results = []
    for file in sorted((ROOT / "athletes").glob("*.json")):
        athlete = json.loads(file.read_text(encoding="utf-8"))
        result = repair_week(athlete, log)
        results.append((athlete, result))
        print(f"{athlete['name']}: {'published' if result['plan'] else 'HELD'}")
        for t in result["trail"]:
            print(f"  {t['step']}: {'ok' if not t['problems'] else '; '.join(t['problems'])}")
    (ROOT / "docs" / "index.html").write_text(page(results, f"{now:%Y-%m-%d %H:%M}"), encoding="utf-8")
    print(f"\nPage: docs/index.html\nLog:  runs/{log_file.name}")
    return any(r["plan"] is None for _, r in results)


if __name__ == "__main__":
    sys.exit(main())
