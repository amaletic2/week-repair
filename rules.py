"""The safety gate. Plain code on purpose: a model may propose a week, it may not approve one."""
from datetime import date

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SPORTS = {"run", "bike", "swim", "row", "strength", "rest"}
# Intensity factor per zone. Load = hours * IF^2 * 100 (the TSS formula).
# shortcut: one fixed factor per zone, replace with the athlete's own power/pace zones when connected.
FACTOR = {"rest": 0, "easy": 0.65, "tempo": 0.85, "threshold": 0.95, "vo2": 1.05}
HARD = {"tempo", "threshold", "vo2"}
# Threshold is roughly the effort an athlete can hold for one hour, so a longer session at it is not a real session.
MAX_MINUTES = {"threshold": 60, "vo2": 30}
MAX_RATIO, MIN_RATIO = 1.3, 0.6   # week load vs. 4-week average
TAPER_DAYS, TAPER_RATIO = 14, 0.7


def load(session):
    return session["minutes"] / 60 * FACTOR[session["intensity"]] ** 2 * 100


def limits(athlete):
    """Lowest and highest allowed load for the week, and whether it is a taper week."""
    average = sum(athlete["last_4_weeks_load"]) / 4
    days_out = (date.fromisoformat(athlete["race_date"]) - date.fromisoformat(athlete["week_start"])).days
    if days_out <= TAPER_DAYS:
        return 0, average * TAPER_RATIO, True
    return average * MIN_RATIO, average * MAX_RATIO, False


def check(plan, athlete):
    """Return a list of violations. Empty list = safe to publish."""
    if not isinstance(plan, dict) or not isinstance(plan.get("week"), list) or not isinstance(plan.get("note"), str):
        return ["Output must be an object with a 'week' list and a 'note' string."]
    week = plan["week"]
    if [s.get("day") if isinstance(s, dict) else None for s in week] != DAYS:
        return [f"'week' must hold exactly one session per day, in this order: {', '.join(DAYS)}."]
    for s in week:
        minutes = s.get("minutes")
        if (s.get("sport") not in SPORTS or s.get("intensity") not in FACTOR
                or type(minutes) not in (int, float) or not 0 <= minutes <= 1440
                or not isinstance(s.get("why"), str)):
            return [f"{s['day']}: unknown sport or intensity, bad minutes, or missing 'why'."]
        if (s["sport"] == "rest") != (s["intensity"] == "rest") or (s["sport"] == "rest") != (minutes == 0):
            return [f"{s['day']}: a rest day needs sport 'rest', intensity 'rest' and 0 minutes together."]

    problems = []
    low, high, taper = limits(athlete)
    total = sum(load(s) for s in week)
    if total > high:
        problems.append(f"Week load is {total:.0f}, the {'taper ' if taper else ''}limit is {high:.0f}. Cut {total - high:.0f}.")
    if total < low:
        problems.append(f"Week load is {total:.0f}, the minimum is {low:.0f}. Add {low - total:.0f}.")

    start = date.fromisoformat(athlete["week_start"])
    easy_through = athlete["easy_only_through"] and date.fromisoformat(athlete["easy_only_through"])
    previous_hard = athlete["yesterday_was_hard"]
    for i, s in enumerate(week):
        hard = s["intensity"] in HARD
        if s["minutes"] > athlete["minutes_available"][s["day"]]:
            problems.append(f"{s['day']}: {s['minutes']} min planned, {athlete['minutes_available'][s['day']]} available.")
        if s["minutes"] > MAX_MINUTES.get(s["intensity"], 1440):
            problems.append(f"{s['day']}: {s['minutes']} min at {s['intensity']}, the maximum is {MAX_MINUTES[s['intensity']]}.")
        if s["sport"] in athlete["banned_sports"]:
            problems.append(f"{s['day']}: {s['sport']} is not allowed this week.")
        if hard and previous_hard:
            problems.append(f"{s['day']}: hard session right after a hard day.")
        if hard and easy_through and date.fromordinal(start.toordinal() + i) <= easy_through:
            problems.append(f"{s['day']}: only easy training allowed through {easy_through}.")
        previous_hard = hard
    if any(c.isdigit() for text in [plan["note"]] + [s["why"] for s in week] for c in text):
        problems.append("'note' and 'why' must not contain digits. The page prints the numbers itself.")
    return problems
