[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/arifegy/roblox-radar-makefun/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/arifegy/roblox-radar-makefun/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar — make.fun entry

A small forecaster for the make.fun bounty "Undervisited Radar: Rank
the Next Roblox Breakout"
(u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).
Entered by @arfegy on make.fun; GitHub repository owned by Arif Egy
Cahyono.

Given one snapshot of Roblox game records, it names the games that
are still under 25,000 total visits yet look most likely to pass
100,000 visits within the following 30 days — most convincing first,
at most ten of them, and nobody at all when the week itself looks
like a week in which nothing breaks out.

## Running it

`main.py` is a single-file Python program (standard library only,
fully deterministic). With no arguments it reads the snapshot from
`/input/<id>.in` and writes `{"ranked": [...]}` to
`/output/<id>.out`, which is how the grader invokes it. For local
testing pass both paths explicitly:

```
python3 main.py <input.in> <output.out>
```

## How the ranking is built

Everything below was fitted against the kit's twelve public practice
snapshots (quiet, ordinary, viral and no-breakout weeks) plus the
worked example.

- **A level you can trust.** A game's current size is the median of
  its last three live days (the zero-filled days before release are
  stripped first). Before that, a closing day that jumps to more
  than four times the median of all earlier days is thrown away as a
  one-day spike, so a single freak day cannot inflate anyone.
- **Growth, taken pessimistically.** Two log-linear trend lines are
  fitted — one over the first live week, one over the last — and the
  *slower* slope is the one that counts. Steady climbers keep their
  slope; titles that only lurched upward at the end are judged by
  what they did before the lurch.
- **New releases get scepticism, not credit.** With fewer than seven
  live days a slope is two-to-six points of noise, so the credited
  pace is capped (0.10/day, and 0.05/day for a two-day history), and
  a newcomer already drawing 1,500+ visits a day is treated as a
  launch burst that is already fading and scores zero.
- **The score.** `level * exp(7 * pace)`, scaled by a staying-power
  factor derived from the favourite rate and the average session
  length. Established games whose recent slope falls outside
  [0.03, 0.35] per day are pushed down to a token score instead.
- **The week decides the list length.** Two snapshot-wide drift
  signals — the median late slope over all games with a full week of
  history, and the fraction of them growing faster than 0.02/day —
  feed a linear model fitted by least squares on the practice weeks
  (`expected ≈ 4.79 + 252.3 * median_slope + 2.03 * fast_share`).
  The answer contains `round(expected)` names, capped at ten. If the
  estimate drops below 0.75 the program answers with an empty list:
  in a no-breakout week any nomination scores zero, while an empty
  list scores full marks.

## Local results (kit checker; pass bar 0.4, ex1 bar 1.0)

| case | score | case | score |
| ---- | ----- | ---- | ----- |
| ex1  | 1.00  | p07  | 0.64  |
| p01  | 0.61  | p08  | 0.87  |
| p02  | 0.56  | p09  | 0.58  |
| p03  | 0.77  | p10  | 1.00  |
| p04  | 0.43  | p11  | 1.00  |
| p05  | 0.49  | p12  | 1.00  |
| p06  | 0.65  |      |       |

13/13 cases pass, total score 9.58. Naive baselines on the same
cases (top-10 by last-day visits, by total visits, or by raw
last-week/first-week growth) reach only about 1.55–1.77 in total.

MIT — see LICENSE.
