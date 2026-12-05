# Build notes — Undervisited Radar (u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry: `main.py` (Python 3.13, stdlib only), written by hand in this session.
Anchor: `makefun anchor cbfb9ec348aa3ea2114a1ffa8868bc67e9e5b2f0 round 34567122`
(kit init run first, before any code was written; LICENSE + anchor are the
two root commits).

## Design

Per eligible game (visits < 25,000) the program projects its next-30-days
visits and compares that with the visits still needed to reach 100,000:

- **Level + trend.** A winsorised (3x median) log-linear OLS fit over the
  game's daily counts gives the level at the snapshot and a daily growth
  multiplier. Winsorising caps one-day spikes so they cannot masquerade as
  growth; the 14-day window beats a 7-day window (too noisy) in calibration.
- **Projection.** Daily visits keep growing at the fitted rate for a
  persistence window, then decay at 0.95/day. Persistence (days) =
  8 + 1.6 * (favourite share * 100) + 0.6 * min(session minutes, 25),
  capped at 30: favourite share and session length are the simulation's
  noisy staying-power signals.
- **Short histories.** <= 3 days of history is too noisy for a slope, so
  those games use a fixed prior growth of 1.06/day; 4-6 day histories shrink
  their slope toward that prior (weight n/(n+4)) and cap at 1.18/day.
- **Fader veto.** If the median of the last 3 days fell sharply against
  the 3 days before (recent momentum < -0.15/day in log terms), the game is
  fading after a spike/launch and its projection is slashed x0.05. No
  practice breakout shows such a decline (0 of 50 with >= 6 days), while
  155 of 1941 non-breakouts do.
- **Ranking.** Games are ranked by sigmoid(log(projected / needed) / 0.6).
- **Week kind + list size.** Platform drift = median Theil-Sen daily growth
  of the established games (visits >= 25,000). Drift < 0.984/day means a
  nothing-broke-out week: the answer is the empty list (any pick scores 0
  there; the empty list scores 1). Otherwise the drift band estimates the
  breakout count (3 quiet < 1.000, 6 normal < 1.015, 10+ viral), and picks
  are added greedily while each new pick raises the expected score under
  the official formula (denominator caps at 10 ranks). Practice drift
  separates cleanly: nothing 0.976-0.977, quiet 0.989-0.999, normal
  1.000-1.004, viral 1.025-1.027.

## Practice results (kit's own checker, `examples/reference/checker/pack/main.ts`)

| case | score | bar 0.4 | picks |
|------|-------|---------|-------|
| ex1  | 1.000 | pass    | 1 (g114) |
| p01 (quiet)  | 0.296 | fail | 3 |
| p02 (quiet)  | 0.765 | pass | 3 |
| p03 (quiet)  | 0.765 | pass | 3 |
| p04 (normal) | 0.601 | pass | 6 |
| p05 (normal) | 0.494 | pass | 6 |
| p06 (normal) | 0.515 | pass | 6 |
| p07 (viral)  | 0.653 | pass | 10 |
| p08 (viral)  | 0.870 | pass | 10 |
| p09 (viral)  | 0.867 | pass | 10 |
| p10 (nothing)| 1.000 | pass | 0 (empty) |
| p11 (nothing)| 1.000 | pass | 0 (empty) |
| p12 (nothing)| 1.000 | pass | 0 (empty) |

12 of 13 pass at the 0.4 practice bar; total score 9.83/13. At the hidden
bars: >= 0.2 on 12/12 practice weeks, >= 0.4 on 11/12, >= 0.6 on 9/12.

Runtime ~0.07-0.11 s per case (cap 2 s), including interpreter start.
Two runs are byte-identical (verified on ex1, p01, p07 and a synthetic
342-game snapshot). Synthetic edge test (all-zero series, missing optional
fields, 342 games) runs clean with a valid answer.

## Fix: input/output dirs from environment (2026-12-06)

`main()` used to hardcode `in_dir = "/input"` and `out_dir = "/output"`.
That is correct in the server's docker sandbox, but the kit's process-driver
grading mounts the cases at temp dirs and passes them via
`MAKEFUN_INPUT_DIR` / `MAKEFUN_OUTPUT_DIR`, so `grade-local` scored the
entry 0 on all 13 practice cases (answers were written to the host's
`/output` instead of the graded mount). The two lines now read
`os.environ.get("MAKEFUN_INPUT_DIR", "/input")` and
`os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")`, keeping `/input` /
`/output` as defaults; nothing else in the file changed. Verified with
`grade-local --driver process --worktree`: 92/100 points, 12/13 tests
passed — ex1 1.0000, p01 0.2961 (below the 0.4 bar, the known p01 weakness,
not a zero), p02 0.7654, p03 0.7654, p04 0.6013, p05 0.4935, p06 0.5151,
p07 0.6529, p08 0.8701, p09 0.8669, p10–p12 1.0000 (total 9.83/13, matching
the table above); two executions reproduce byte for byte.

## Known weaknesses

- **p01 (quiet, 0.30):** a 4-day new launch with a steep-looking rise
  (g60941, [411,700,1106,982]) ranks #1 but fizzled (21k outcome); the two
  true breakouts rank #2 and #9. Short-history slopes are the noisiest
  signal; lowering the new-launch prior further helped p01 but cost more
  elsewhere, so the current value is the measured compromise.
- **Flat late-risers are missed by design:** a few breakouts are flat at
  the snapshot and only start rising inside the 30 days (e.g. p04 g11256,
  p07 g75162/g31266). Nothing in the snapshot predicts them; high favourite
  share / session length is only a weak hint (about 2% of such games break
  out), so they are not picked.
- **Nothing-week gate rests on platform drift.** The practice gap is
  0.977 (nothing) vs 0.989 (quiet); the gate sits at 0.984. A hidden quiet
  week with an unusually low drift estimate would be answered with an empty
  list and score 0. The estimate uses ~100 established games, so its
  sampling error is small, but the margin is only ~0.005-0.01 in drift.
- **Calibration is 12 practice weeks.** Parameters were grid-searched on
  them; the response surface is flat near the chosen point (neighbouring
  settings score within ~0.2), which limits overfitting risk, but hidden
  weeks are different draws and will vary.
