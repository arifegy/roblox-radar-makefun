# Undervisited Radar

Ranks the small games in a Roblox snapshot that are most likely to break
out: games currently under 25,000 total visits that look likely to pass
100,000 total visits within the 30 days after the snapshot. The output is
a ranked list of at most ten game ids, surest first — and it can be
empty, because some weeks nothing breaks out.

## How it works

For every eligible game the program estimates:

- **Level** — the median of its last few daily visit counts.
- **Slope** — the per-day relative growth of that level against the
  median of its first few days (days before release are not history and
  are trimmed away).

It then reads the week's **climate** from the established games
(25,000+ visits): how much the whole platform's daily visits drifted
between the start and the end of the window. A game's slope is credited
only **in excess of that drift** — in a viral week everyone rises, so a
rise means less — and the credited slope is capped, with the persistence
curve giving no extra credit past about 0.22 and falling away beyond it,
because very steep slopes usually revert. The credited slope maps to a
**persistence multiplier** that projects the game's next 30 days.

Scores are adjusted by a **healthy-band rule** (excess slope inside
0.02–0.28 keeps full value, outside it the score is scaled by 0.25), by
shape checks that discount a fading last day or a single freak spike,
and by staying power — favourite share and average session length.

Finally the climate sizes the list: a dead week (platform drift under
0.92) yields an empty list, a viral week (drift over 1.18) a full ten,
and in between the count of strong candidates decides between a short
and a longer list. If no eligible game shows any positive evidence, the
answer is empty. Ties break deterministically by game id.

Malformed records (non-object games, non-numeric or boolean fields) are
skipped rather than guessed at, and each game is processed under a guard
so one bad record cannot sink the run.

## Running it

Python 3.13, standard library only.

- Grader layout: with a case mounted at `/input/<id>.in`, the program
  writes its answer to `/output/<id>.out`.
- Explicit paths: `python3 main.py <input> [output]`
- Otherwise it reads the snapshot JSON from stdin and writes
  `{"ranked": [...]}` to stdout.

## License

MIT — see `LICENSE`.
