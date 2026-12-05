[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/arifegy/roblox-radar-makefun/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/arifegy/roblox-radar-makefun/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar — make.fun entry

A small forecaster for the make.fun bounty "Undervisited Radar: Rank
the Next Roblox Breakout". Given one snapshot of Roblox game records,
it names the games still under 25,000 total visits that look most
likely to pass 100,000 visits within 30 days — most convincing first,
at most ten, and nobody when the week looks like a no-breakout week.

`main.py` is a single-file Python program (standard library only,
deterministic). The grader runs it with no arguments: it reads
`/input/<id>.in` and writes `{"ranked": [...]}` to `/output/<id>.out`.
Locally: `python3 main.py <input.in> <output.out>`.

How it ranks, fitted on the kit's twelve public practice snapshots:

- Level = median of the last three live days, after dropping a freak
  final day (over 4x the earlier median) as a one-day spike.
- Growth = the slower of the early and late log-slopes, capped at
  0.22/day (the steepest practice slopes mostly reverted). Slopes
  from under seven live days are capped hard, and a fresh game
  already at 1,500+ visits/day scores zero (a fading launch burst).
- Score = `level * exp(7 * pace)`, scaled by staying power from the
  favourite rate and session length. Established games with a late
  slope outside [0.02, 0.30]/day keep a quarter of their level score
  instead of full credit — a discount, not a cliff.
- List length comes from the week's own drift: a least-squares fit
  on the practice weeks over the snapshot's median late slope and
  its share of fast growers. Below 0.75 expected breakouts — or when
  no game shows any evidence at all — the answer is an empty list.
- Malformed records are skipped, never guessed at.

Local results (kit checker, bar 0.4; ex1 bar 1.0): 13/13 pass,
total 9.62 — ex1 1.00, p01 0.61, p02 0.56, p03 0.77, p04 0.41,
p05 0.64, p06 0.55, p07 0.65, p08 0.87, p09 0.57, p10–p12 1.00.
Naive baselines (top-10 by last-day or total visits) reach ~1.6.

MIT — see LICENSE.
