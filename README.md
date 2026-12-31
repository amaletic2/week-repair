# Week Repair

An athlete misses training. Week Repair rebuilds the coming week, and publishes it only if plain code says it is safe.

**A model may propose a week. It may not approve one.**

1. **Plan.** The `PLANNER` agent gets the athlete's situation and returns a week as JSON.
2. **Check.** `rules.py`, ordinary code, checks load against the 4-week average, taper, back-to-back hard days, length of hard sessions, available minutes, banned sports and easy days after illness.
3. **Repair.** If the check fails, the `REPAIRER` agent gets the rejected week and the exact violations. Two attempts at most.
4. **Publish or hold.** A week that passes goes to `docs/index.html`. One that does not is held for a human coach.

Every model call is logged, unedited, in `runs/`.

## Run it

Needs Python 3 and [Claude Code](https://claude.com/claude-code), signed in. No packages.

```
python test_pipeline.py   # no model calls
python pipeline.py        # all athletes, writes docs/ and runs/
python try_repair.py      # gives the repair agent each athlete's original week
```

Set `WEEK_REPAIR_MODEL` to use another model. The default is `sonnet`.

## What actually broke

**The gate approved a session nobody could do.** The first five full runs (four on Sonnet, one on Haiku) passed on the
first attempt, so the repair agent never ran. I tested it directly with `try_repair.py`, and read the output. In
`runs/20261231-092551-repair-haiku.jsonl` it gave Petra, just over a stomach bug, 90 minutes at threshold. Threshold is
roughly the effort you can hold for an hour. The gate passed it because it checked the weekly total and the free
minutes, never the length of a hard session.

The fix is `MAX_MINUTES` in `rules.py`. Rechecking the old logs, 8 of 27 approved weeks failed the new rule. In the
next three runs the planner gave Iva 75 minutes at threshold every time. Each was rejected, and repaired to 60 in one
attempt.

**A stray space in a key.** In `runs/20261231-092703.jsonl` the planner returned `" why"` instead of `"why"` for one day.
The check rejected the week and the repair agent fixed it. No code changed.

## Limits

- The athletes are invented. This is not medical advice.
- No real training data yet (Strava, Intervals.icu).
- One fixed intensity factor per zone, not the athlete's own zones.
- The load ratio is a rough guardrail, not a proven injury predictor. No coach has reviewed the rules.
- The gate checks numbers, not claims. The planner told Iva that rowing puts no stress on her sore calf. Nothing here
  can catch that.
