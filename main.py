#!/usr/bin/env python3
"""Undervisited Radar -- spot tomorrow's Roblox breakout in today's snapshot.

Input is one JSON snapshot {"snapshot_date": ..., "games": [...]} where
each game carries cumulative visits/favorites, an average session length
and up to fourteen daily visit counts (fewer for the worked example).
The output is {"ranked": [...]}: the ids of games still under 25,000
visits that I judge most likely to cross 100,000 visits in the next
thirty days, best first, never more than ten.  Some weeks nothing is
coming; then the honest answer is an empty list.

Invocation: with no arguments the single *.in file in /input is read
and the answer lands in /output under the same stem (grader mode).
With two arguments they are taken as input and output paths.

Method, in one breath: trust a game's recent level only after removing
a freak final day; trust its growth only at the slower of its early
and late log-slopes; distrust slopes measured on a handful of days;
let favourites and session length modulate the projection; and let
the whole snapshot's drift decide how many names the week deserves.

All constants below come from my own pass over the kit's practice
snapshots (see the notes near each constant).  Standard library only,
no randomness, no clock dependence.
"""

import glob
import json
import math
import os
import sys
from statistics import median

ELIGIBLE_BELOW = 25000
LIST_LIMIT = 10

# --- week-size model -------------------------------------------------
# I regressed the true breakout counts of the twelve practice weeks on
# two snapshot-wide aggregates (median late log-slope over games with
# >= 7 live days, and the share of those games sloping above +0.01/day)
# with an ordinary least-squares fit.  The fit I obtained:
#     expected = 7.595 + 231.68 * drift - 7.743 * breadth
# (With the breadth share defined at +0.01/day the breadth term mostly
# corrects the intercept in flat weeks; the drift term does the heavy
# lifting.)  It reproduces the quiet weeks (predictions 0.5 / -0.3 /
# -0.1 for the three zero-breakout snapshots) and tracks the busy ones
# within a game or two, which is all the rounding below needs.
WEEK_INTERCEPT = 7.595
WEEK_DRIFT_COEF = 231.68
WEEK_BREADTH_COEF = -7.743
BREADTH_CUTOFF = 0.01
EMPTY_WEEK_BELOW = 0.75

# --- per-game scoring ------------------------------------------------
HORIZON = 7               # days the level is projected forward in score
SLOPE_CAP = 0.30          # fastest credited daily log-growth
SPIKE_MULTIPLE = 4.0      # final day beyond this x earlier median = spike
FRESH_DAYS = 7            # fewer live days than this = "fresh" game
FRESH_PACE_LIMIT = 0.10   # credited pace ceiling for fresh games
TWO_DAY_PACE_LIMIT = 0.05 # ... and the stricter one for 2-day games
FRESH_LEVEL_LIMIT = 1500  # fresh game already this big = fading burst
HEALTHY_BAND = (0.03, 0.35)  # believable late slopes, established games
OUT_OF_BAND_SCALE = 0.05  # score keeps only this fraction outside band


def active_days(daily):
    """Daily visit counts minus the leading zeros from before release."""
    counts = [float(x) for x in (daily or [])]
    first = 0
    while first < len(counts) and counts[first] <= 0:
        first += 1
    return counts[first:]


def log_slope(counts):
    """Least-squares slope of log(count + 1) versus the day index."""
    n = len(counts)
    if n < 2:
        return 0.0
    ys = [math.log(c + 1.0) for c in counts]
    x_bar = (n - 1) / 2.0
    y_bar = sum(ys) / n
    cov = sum((i - x_bar) * (y - y_bar) for i, y in enumerate(ys))
    var = sum((i - x_bar) ** 2 for i in range(n))
    return cov / var if var > 0 else 0.0


def trimmed_history(counts):
    """History with a lone freak final day cut off, when one is present."""
    if len(counts) >= 4:
        baseline = median(counts[:-1])
        if counts[-1] > SPIKE_MULTIPLE * max(1.0, baseline):
            return counts[:-1]
    return counts


def summarise(game):
    """Pull the numbers the scorer needs out of one raw game record."""
    history = active_days(game.get("daily_visits"))
    clean = trimmed_history(history)
    recent_level = float(median(clean[-3:])) if clean else 0.0
    slope_late = log_slope(clean[-7:]) if len(clean) >= 2 else 0.0
    if len(clean) >= 7:
        slope_early = log_slope(clean[:7])
        slope_used = min(slope_early, slope_late)
    else:
        slope_used = slope_late
    visits = game.get("visits") or 0
    fav_share = (game.get("favorites") or 0) / visits if visits > 0 else 0.0
    return {
        "level": recent_level,
        "slope_late": slope_late,
        "slope_used": slope_used,
        "fav_share": fav_share,
        "session": float(game.get("avg_session_min") or 0),
        "n_days": len(history),
    }


def appeal(summary):
    """One number: how strongly this game smells like a breakout."""
    level = summary["level"]
    if level <= 0:
        return 0.0
    if summary["n_days"] < FRESH_DAYS:
        # A slope from two to six points is mostly luck.  Believe only a
        # capped slice of it, and treat a fresh game that is already
        # large as a launch spike on its way back down.
        if level >= FRESH_LEVEL_LIMIT:
            return 0.0
        limit = TWO_DAY_PACE_LIMIT if summary["n_days"] <= 2 else FRESH_PACE_LIMIT
        pace = min(max(summary["slope_used"], 0.0), limit)
        reach = level * math.exp(HORIZON * pace)
    else:
        low, high = HEALTHY_BAND
        if not (low <= summary["slope_late"] <= high):
            return level * OUT_OF_BAND_SCALE
        pace = min(max(summary["slope_used"], 0.0), SLOPE_CAP)
        reach = level * math.exp(HORIZON * pace)
    # Staying power: players who favourite a game and stay in it are the
    # raw material of compounding growth, so both signals lift the score.
    stickiness = (0.7 + 5.0 * summary["fav_share"]) * (
        0.7 + min(summary["session"], 30.0) / 30.0
    )
    return reach * stickiness


def snapshot_climate(games):
    """(median late slope, share growing fast) over well-observed games."""
    slopes = []
    for game in games:
        history = active_days(game.get("daily_visits"))
        if len(history) >= 7:
            slopes.append(log_slope(history[-7:]))
    if not slopes:
        return 0.0, 0.0
    drift = float(median(slopes))
    breadth = sum(1 for s in slopes if s > BREADTH_CUTOFF) / len(slopes)
    return drift, breadth


def pick_breakouts(snapshot):
    """The ranked id list for one parsed snapshot."""
    games = snapshot.get("games") or []
    drift, breadth = snapshot_climate(games)
    expected = WEEK_INTERCEPT + WEEK_DRIFT_COEF * drift + WEEK_BREADTH_COEF * breadth
    if expected < EMPTY_WEEK_BELOW:
        return []
    slots = max(0, min(LIST_LIMIT, int(round(expected))))
    if slots == 0:
        return []
    contenders = []
    for game in games:
        if (game.get("visits") or 0) >= ELIGIBLE_BELOW:
            continue
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        contenders.append((appeal(summarise(game)), gid))
    contenders.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _score, gid in contenders[:slots]]


def run(input_path, output_path):
    with open(input_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    answer = {"ranked": pick_breakouts(snapshot)}
    folder = os.path.dirname(output_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(answer, fh)
        fh.write("\n")


def main(argv):
    if len(argv) >= 3:
        run(argv[1], argv[2])
        return 0
    inputs = sorted(glob.glob("/input/*.in"))
    if not inputs:
        return 0
    source = inputs[0]
    stem = os.path.splitext(os.path.basename(source))[0]
    run(source, os.path.join("/output", stem + ".out"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
