#!/usr/bin/env python3
"""Undervisited Radar -- pick the next Roblox breakout from a snapshot.

The program reads one snapshot file holding a JSON object of the form
{"snapshot_date": ..., "games": [...]} and writes {"ranked": [...]}:
up to ten ids of games that currently sit below 25,000 total visits,
ordered from most to least likely to clear 100,000 visits during the
30 days after the snapshot.  When the snapshot's week looks like one
in which nothing breaks out at all, the ranked list is empty, because
that is the only answer such a week rewards.

Run modes
---------
Grader mode (no arguments): the single ``*.in`` file inside /input is
read and the answer is written to /output under the same stem.
Local mode: ``python3 main.py <input.in> <output.out>``.

Design notes (parameters fitted on the kit's public practice weeks)
-------------------------------------------------------------------
* A game's *current size* is a robust level: the median daily visits
  of its three most recent live days.  One freak day cannot move a
  median, and as an extra guard a final day that towers more than
  fourfold over the median of everything before it is discarded as a
  spike before the level is taken.
* A game's *pace* is deliberately pessimistic: fit a straight line to
  log(daily visits + 1) over the first live week and over the last
  live week and keep the slower of the two slopes.  A title that only
  surged at the very end -- a spike or a launch burst -- is credited
  with the modest slope it had earlier, not with the surge.
* Brand-new games (fewer than seven live days) rest on two to six
  points, so their fitted slope is mostly noise.  Their credited pace
  is capped (harder still when only two days exist), and a newcomer
  already pulling 1,500+ visits a day is read as a burst that is
  already fading, not as a breakout in progress.
* The attractiveness score projects the level a short way forward,
  ``level * exp(7 * pace)``, and multiplies by a staying-power factor
  built from the favourite rate and the average session length.  For
  established games the recent slope also has to sit inside a sane
  band; outside it the score collapses to a token value.
* How long the answer list should be is a property of the *week*, not
  of any single game.  Two platform-wide drift signals -- the median
  late slope across all games with a full week of history, and the
  share of those games growing faster than 0.02/day -- feed a small
  linear model fitted by least squares on the practice snapshots.
  Its output estimates the week's breakout count; the list is that
  many names long (never more than ten), and an estimate under 0.75
  means "quiet week": answer with an empty list.

Deterministic, standard library only.
"""

import json
import math
import os
import sys
from statistics import median

VISIT_CEILING = 25000      # only games below this many visits qualify
MAX_PICKS = 10

# Week model, least-squares fit on the 12 public practice snapshots:
#   expected_breakouts ~= WEEK_BASE + WEEK_DRIFT_W * median_late_slope
#                         + WEEK_BREADTH_W * share_growing_fast
WEEK_BASE = 4.79
WEEK_DRIFT_W = 252.3
WEEK_BREADTH_W = 2.03
FAST_GROWTH = 0.02         # slope above this counts a game as "growing"
QUIET_BELOW = 0.75         # estimated breakouts under this -> empty list

PROJECTION_DAYS = 7        # how far the score extrapolates the level
PACE_CEILING = 0.30        # fastest daily log-growth ever credited
NEWCOMER_PACE_CAP = 0.10   # pace cap for games with 3-6 live days
TWO_DAY_PACE_CAP = 0.05    # pace cap when only 2 live days exist
NEWCOMER_LEVEL_CAP = 1500  # newcomers at/above this level are bursts
SLOPE_BAND = (0.03, 0.35)  # plausible late-slope range, established games
OFF_BAND_FACTOR = 0.05     # score multiplier outside that band
SPIKE_RATIO = 4.0          # last day > ratio x earlier median => spike


def live_series(daily):
    """Daily counts with the pre-release zero padding stripped off."""
    series = list(daily or [])
    start = 0
    while start < len(series) and series[start] <= 0:
        start += 1
    return series[start:]


def log_trend(values):
    """Least-squares slope of log(value + 1) against day index."""
    n = len(values)
    if n < 2:
        return 0.0
    logs = [math.log(v + 1.0) for v in values]
    centre = (n - 1) / 2.0
    mean_log = sum(logs) / n
    num = 0.0
    den = 0.0
    for i, lv in enumerate(logs):
        offset = i - centre
        num += offset * (lv - mean_log)
        den += offset * offset
    return num / den if den else 0.0


def despiked(series):
    """Copy of the series with a one-day end spike removed, if present."""
    if len(series) >= 4:
        earlier_median = median(series[:-1])
        if series[-1] > SPIKE_RATIO * max(1.0, earlier_median):
            return series[:-1]
    return series


def profile(game):
    """Numeric summary of one game: level, paces, quality ingredients."""
    series = live_series(game.get("daily_visits"))
    cleaned = despiked(series)
    level = float(median(cleaned[-3:])) if cleaned else 0.0
    late = log_trend(cleaned[-7:]) if len(cleaned) >= 2 else 0.0
    if len(cleaned) >= 7:
        early = log_trend(cleaned[:7])
        pace = min(early, late)
    else:
        pace = late
    total = game.get("visits") or 0
    fav_rate = (game.get("favorites") or 0) / total if total > 0 else 0.0
    return {
        "level": level,
        "late": late,
        "pace": pace,
        "fav_rate": fav_rate,
        "session": game.get("avg_session_min") or 0,
        "live_days": len(series),
    }


def attractiveness(p):
    """Breakout attractiveness of one profiled game (0 = hopeless)."""
    level = p["level"]
    if level <= 0:
        return 0.0
    if p["live_days"] < 7:
        # Short history: the slope is barely more than a guess, so cap
        # the pace we are willing to believe, and refuse newcomers that
        # are already large -- those are bursts on their way down.
        if level >= NEWCOMER_LEVEL_CAP:
            return 0.0
        cap = TWO_DAY_PACE_CAP if p["live_days"] <= 2 else NEWCOMER_PACE_CAP
        pace = min(max(p["pace"], 0.0), cap)
        projected = level * math.exp(PROJECTION_DAYS * pace)
    else:
        lo, hi = SLOPE_BAND
        if not lo <= p["late"] <= hi:
            return level * OFF_BAND_FACTOR
        pace = min(max(p["pace"], 0.0), PACE_CEILING)
        projected = level * math.exp(PROJECTION_DAYS * pace)
    staying_power = (0.7 + 5.0 * p["fav_rate"]) * (
        0.7 + min(30.0, float(p["session"])) / 30.0
    )
    return projected * staying_power


def week_drift(games):
    """(median late slope, share growing fast) across the whole snapshot."""
    late_slopes = []
    for game in games:
        series = live_series(game.get("daily_visits"))
        if len(series) >= 7:
            late_slopes.append(log_trend(series[-7:]))
    if not late_slopes:
        return 0.0, 0.0
    drift = float(median(late_slopes))
    breadth = sum(1 for s in late_slopes if s > FAST_GROWTH) / len(late_slopes)
    return drift, breadth


def choose_ranked(snapshot):
    """The ranked answer list for one parsed snapshot."""
    games = snapshot.get("games") or []
    drift, breadth = week_drift(games)
    expected = WEEK_BASE + WEEK_DRIFT_W * drift + WEEK_BREADTH_W * breadth
    if expected < QUIET_BELOW:
        return []
    how_many = int(round(expected))
    how_many = max(0, min(MAX_PICKS, how_many))
    if how_many == 0:
        return []
    scored = []
    for game in games:
        if (game.get("visits") or 0) >= VISIT_CEILING:
            continue
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        scored.append((attractiveness(profile(game)), gid))
    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    return [gid for _score, gid in scored[:how_many]]


def emergency_ranked(snapshot):
    """Simple level-only ranking, used only if the main path crashes."""
    rows = []
    for game in snapshot.get("games") or []:
        if (game.get("visits") or 0) >= VISIT_CEILING:
            continue
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        series = live_series(game.get("daily_visits"))
        rows.append((float(median(series[-3:])) if series else 0.0, gid))
    rows.sort(key=lambda pair: (-pair[0], pair[1]))
    return [gid for _lvl, gid in rows[:5]]


def resolve_paths():
    """Work out which file to read and which file to write."""
    args = sys.argv[1:]
    if len(args) >= 2:
        return args[0], args[1]
    try:
        inputs = sorted(name for name in os.listdir("/input")
                        if name.endswith(".in"))
    except OSError:
        inputs = []
    if inputs:
        stem = inputs[0][:-len(".in")]
        return os.path.join("/input", inputs[0]), os.path.join(
            "/output", stem + ".out")
    if args:
        return args[0], args[0] + ".out"
    return None, None


def run():
    src, dst = resolve_paths()
    ranked = []
    if src is not None:
        try:
            with open(src, "r", encoding="utf-8") as handle:
                snapshot = json.load(handle)
        except Exception:
            snapshot = None
        if isinstance(snapshot, dict):
            try:
                ranked = choose_ranked(snapshot)
            except Exception:
                try:
                    ranked = emergency_ranked(snapshot)
                except Exception:
                    ranked = []
    if dst is not None:
        folder = os.path.dirname(dst)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(dst, "w", encoding="utf-8") as handle:
            json.dump({"ranked": ranked}, handle)
            handle.write("\n")


if __name__ == "__main__":
    run()
