#!/usr/bin/env python3
"""Undervisited Radar: rank the small games most likely to break out.

The program reads one snapshot of game records and prints the ids of the
games that currently sit under 25,000 total visits yet look most likely to
pass 100,000 total visits within the 30 days after the snapshot, surest
first, at most ten of them.

How it thinks about a snapshot:

* Level and slope.  For every game the recent level is the median of its
  last few daily counts, and its slope is the per-day relative growth of
  that level against the median of its first few days.
* Climate.  The established games (25,000 visits and up) reveal how the
  whole platform is drifting this week.  A game's slope is only credited
  in excess of that drift: in a viral week everybody rises, so a rise is
  worth less, while in a flat week the same rise is a real signal.  The
  drift also decides how many breakouts the week can support, from an
  empty list in a dead week to a full ten in a viral one.
* Projection.  The credited excess slope, capped so that very steep
  slopes earn no extra credit (they usually revert), maps to a
  persistence multiplier: how many visits a game at its current level is
  expected to gather over the next 30 days, relative to standing still.
* Health.  Games whose excess slope sits inside the healthy band keep
  their full score; games outside it are scaled by 0.25.  A fading last
  day or a single freak day in the series also discounts a game, and a
  game's staying power, visible in its favourite share and its session
  length, adjusts the score modestly.

Malformed records are skipped rather than guessed at, and every game's
processing is guarded so one bad record can never sink the whole run.
The output is deterministic: ties break by game id.
"""

import json
import math
import os
import sys

ELIGIBLE_UNDER = 25000        # a game is eligible below this many visits
BREAKOUT_AT = 100000           # ...and breaks out by reaching this many
MAX_PICKS = 10

WINDOW = 4                     # days in the level/slope windows
DRIFT_WINDOW = 3               # days in the platform-drift windows
DRIFT_SPAN = 11.0              # days between the drift windows' centres

BAND_LO = 0.02                 # healthy excess-slope band ...
BAND_HI = 0.28
BAND_FACTOR = 0.25             # ...outside it the score is scaled by this

FADE_LIMIT = 0.55              # last day under this share of the recent
FADE_FACTOR = 0.35             # peak counts as fading
SPIKE_LIMIT = 8.0              # biggest day over this multiple of the
SPIKE_FACTOR = 0.3             # series median counts as a freak spike

NONE_DRIFT = 0.92              # platform drift under this: a dead week
VIRAL_DRIFT = 1.18             # platform drift over this: a viral week
PRESSURE_SCORE = 30000.0       # score counting as a strong candidate
PRESSURE_MAX = 6               # at most this many strong candidates ...
LIST_QUIET = 2                 # ...means a short list, otherwise ...
LIST_BUSY = 7                  # ...a longer one
EVIDENCE_FLOOR = 3000.0        # best score under this: no evidence, []

# Persistence multiplier by credited excess slope: how much of the next
# 30 days a game gathers, relative to holding its current level flat.
# The curve rises to a peak near 0.18, gives no extra credit past about
# 0.22, and falls away for the very steep slopes that usually revert.
PERSISTENCE = (
    (-0.05, 0.60), (-0.02, 0.70), (0.00, 0.95), (0.03, 1.00),
    (0.06, 1.25), (0.10, 1.70), (0.14, 1.85), (0.18, 1.95),
    (0.225, 1.50), (0.28, 0.85), (0.35, 0.50),
)


def _is_number(value):
    """True for real numbers; booleans are not numbers here."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _median(values):
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _clean_game(raw):
    """Validate one record; return a tidy dict or None to skip it."""
    if not isinstance(raw, dict):
        return None
    game_id = raw.get("id")
    visits = raw.get("visits")
    daily = raw.get("daily_visits")
    if not isinstance(game_id, str):
        return None
    if not _is_number(visits):
        return None
    if not isinstance(daily, list) or not daily:
        return None
    if any(not _is_number(v) for v in daily):
        return None
    favorites = raw.get("favorites")
    if not _is_number(favorites):
        favorites = 0
    session = raw.get("avg_session_min")
    if not _is_number(session):
        session = 0.0
    age = raw.get("days_since_release")
    if not _is_number(age) or age < 1:
        age = None
    return {
        "id": game_id,
        "visits": float(visits),
        "daily": [max(0.0, float(v)) for v in daily],
        "favorites": float(favorites),
        "session": float(session),
        "age": None if age is None else int(age),
    }


def _series(game):
    """The game's real daily history: days before its release are not
    history, so when the release age is known the series starts there."""
    daily = game["daily"]
    age = game["age"]
    if age is not None and age < len(daily):
        return daily[len(daily) - age:]
    return daily


def _features(game):
    """Level, slope and shape statistics for one cleaned game."""
    series = _series(game)
    n = len(series)
    head = series[:WINDOW]
    tail = series[-WINDOW:]
    level = _median(tail)
    base = _median(head)
    if base > 0:
        gap = max(1, n - WINDOW)
        slope = (level / base) ** (1.0 / gap) - 1.0
    elif level > 0:
        slope = 0.99
    else:
        slope = 0.0
    recent_peak = max(series[-3:])
    fade = (series[-1] / recent_peak) if recent_peak > 0 else 1.0
    middle = _median(series)
    spike = (max(series) / middle) if middle > 0 else 0.0
    visits = game["visits"]
    fav_share = game["favorites"] / visits if visits > 0 else 0.0
    fav_share = min(1.0, max(0.0, fav_share))
    return {
        "id": game["id"],
        "visits": visits,
        "level": level,
        "slope": slope,
        "fav_share": fav_share,
        "session": game["session"],
        "fade": fade,
        "spike": spike,
        "recent": sum(game["daily"][-3:]),
    }


def _platform_drift(games):
    """Late-window over early-window daily visits of the established
    games: the week's climate, as a ratio (1.0 is a flat platform)."""
    late = 0.0
    early = 0.0
    for game in games:
        if game["visits"] < ELIGIBLE_UNDER:
            continue
        daily = game["daily"]
        w = DRIFT_WINDOW if len(daily) >= 2 * DRIFT_WINDOW else max(1, len(daily) // 2)
        late += sum(daily[-w:])
        early += sum(daily[:w])
    if early <= 0:
        return 1.0
    return late / early


def _persistence(excess_slope):
    """Piecewise-linear persistence multiplier for a credited slope."""
    points = PERSISTENCE
    if excess_slope <= points[0][0]:
        return points[0][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if excess_slope <= x1:
            return y0 + (y1 - y0) * (excess_slope - x0) / (x1 - x0)
    return points[-1][1]


def _score(feat, platform_growth):
    """Breakout score for one eligible game under this week's climate."""
    excess = feat["slope"] - platform_growth
    score = 30.0 * feat["level"] * _persistence(excess)
    if not (BAND_LO <= excess <= BAND_HI):
        score *= BAND_FACTOR
    quality = (0.8 + 6.0 * feat["fav_share"]) * (
        1.0 + 0.15 * min(feat["session"], 20.0) / 20.0
    )
    score *= quality
    if feat["fade"] < FADE_LIMIT:
        score *= FADE_FACTOR
    if feat["spike"] > SPIKE_LIMIT:
        score *= SPIKE_FACTOR
    return score


def _list_size(drift, scored):
    """How many picks this week's climate supports."""
    if drift >= VIRAL_DRIFT:
        return MAX_PICKS
    strong = sum(1 for _, s in scored if s >= PRESSURE_SCORE)
    return LIST_QUIET if strong <= PRESSURE_MAX else LIST_BUSY


def rank_games(snapshot):
    """The ranked shortlist of game ids for one snapshot dict."""
    if not isinstance(snapshot, dict):
        return []
    raw_games = snapshot.get("games")
    if not isinstance(raw_games, list):
        return []
    games = []
    seen_ids = set()
    for raw in raw_games:
        try:
            game = _clean_game(raw)
        except Exception:
            game = None
        if game is None or game["id"] in seen_ids:
            continue
        seen_ids.add(game["id"])
        games.append(game)
    if not games:
        return []

    drift = _platform_drift(games)
    if drift < NONE_DRIFT:
        return []
    platform_growth = drift ** (1.0 / DRIFT_SPAN) - 1.0 if drift > 0 else 0.0

    scored = []
    for game in games:
        if game["visits"] >= ELIGIBLE_UNDER:
            continue
        try:
            feat = _features(game)
        except Exception:
            continue
        if feat["level"] <= 0 or feat["recent"] <= 0:
            continue
        scored.append((feat["id"], _score(feat, platform_growth)))
    if not scored:
        return []
    scored.sort(key=lambda item: (-item[1], item[0]))
    if scored[0][1] < EVIDENCE_FLOOR:
        return []
    size = _list_size(drift, scored)
    return [game_id for game_id, _ in scored[:size]]


def _answer_text(picks):
    return json.dumps({"ranked": picks}) + "\n"


def _run(in_path, out_path):
    with open(in_path, "r", encoding="utf-8-sig") as handle:
        snapshot = json.load(handle)
    text = _answer_text(rank_games(snapshot))
    if out_path is None:
        sys.stdout.write(text)
    else:
        directory = os.path.dirname(out_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as handle:
            handle.write(text)


def main(argv):
    # Explicit paths win: main.py <input> [output]
    if len(argv) >= 2:
        _run(argv[1], argv[2] if len(argv) >= 3 else None)
        return 0
    # The grader's sandbox mounts one case under /input and reads /output.
    if os.path.isdir("/input"):
        names = sorted(n for n in os.listdir("/input") if n.endswith(".in"))
        if names:
            stem = names[0][:-3]
            _run(os.path.join("/input", names[0]),
                 os.path.join("/output", stem + ".out"))
            return 0
    # Otherwise the snapshot arrives on standard input.
    try:
        snapshot = json.loads(sys.stdin.read() or "{}")
        picks = rank_games(snapshot)
    except Exception:
        picks = []
    sys.stdout.write(_answer_text(picks))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
