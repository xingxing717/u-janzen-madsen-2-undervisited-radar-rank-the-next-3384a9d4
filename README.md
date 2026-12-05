# Undervisited Radar: Rank the Next Roblox Breakout

[![competition](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/xingxing717/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/xingxing717/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

`main.py` ranks the undervisited games in a snapshot by how likely each is to pass 100,000 visits within the 30 days after it.

How it works:

- For every eligible game (visits < 25,000), a winsorised log-linear fit over its 14 daily counts gives level + daily growth; a 30-day projection grows at that rate for a persistence window (8 + 1.6·favourite-share·100 + 0.6·min(session, 25) days, capped at 30), then decays at 0.95/day.
- Short histories (≤3 days) use a fixed 1.06/day prior; 4–6 day histories shrink toward it.
- A hard veto slashes games whose last 3 days fell sharply vs the prior 3 (recent momentum < −0.15/day).
- Games rank by projected/needed ratio. Platform drift (median growth of established games) detects nothing-weeks (drift < 0.984 → empty list) and sets the expected breakout count for greedy list sizing under the official scoring formula.

Practice results (kit grade-local, process driver): 92/100 — 12 of 13 cases pass at the 0.4 bar (total 9.83/13; only p01 scores 0.30, below its bar). Two runs byte-identical. See BUILD_NOTES.md for the full design and calibration.

Usage: reads one snapshot from `/input/<id>.in` (or `$MAKEFUN_INPUT_DIR`) and writes `{"ranked": [...]}` to `/output/<id>.out` (or `$MAKEFUN_OUTPUT_DIR`). Python 3.13 standard library only, deterministic.
