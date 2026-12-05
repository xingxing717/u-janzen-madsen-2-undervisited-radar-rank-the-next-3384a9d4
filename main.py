#!/usr/bin/env python3
"""Undervisited Radar: rank the games most likely to pass 100,000 visits
within 30 days after the snapshot.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [...]} (at most 10 eligible game ids,
likeliest first) to /output/<id>.out. Pure standard library, deterministic.

Method (calibrated on the 12 public practice snapshots):
  * For every eligible game (visits < 25,000) fit a winsorised log-linear
    trend to its 14 daily counts. The fitted level at the snapshot and the
    daily growth multiplier give a 30-day projection: daily visits keep
    growing at the fitted rate for a persistence window, then decay.
    Persistence (how long growth lasts) grows with the game's favourite
    share and average session length, the two noisy staying-power signals.
  * Short histories (3 days or fewer) are too noisy for a slope, so they
    use a fixed prior growth rate instead; 4-6 day histories shrink their
    slope toward that prior.
  * A hard veto: a game whose last 3 days fell sharply against the 3 days
    before them (recent momentum below -0.15/day) is fading after a spike
    or launch, so its projection is slashed. No practice breakout shows
    such a decline.
  * The projection divided by the visits still needed (100,000 - visits)
    gives a breakout ratio; a sigmoid of its log is the game's probability.
    Games are ranked by that probability.
  * The week's kind is read off the platform drift: the median daily
    growth of the established games (visits >= 25,000). A drift below
    0.984/day means a week where nothing breaks out, so the answer is the
    empty list (any pick scores 0 there, the empty list scores 1). Above
    that, the drift band estimates how many breakouts to expect (3 quiet,
    6 normal, 10+ viral -- the score's denominator caps at 10 ranks), and
    picks are added greedily while each new pick raises the expected score
    under the official scoring formula.
"""

import json
import math
import os
import statistics
import sys

# --- calibrated constants -------------------------------------------------
WIN = 3.0            # winsorise daily counts at WIN * median of the series
SHRINK = 1.0         # weight on a long history's own slope (1 = no shrink)
M_CAP = 1.30         # cap on the daily growth multiplier
M_CAP_SHORT = 1.18   # cap on the multiplier for 4-6 day histories
M_NEW = 1.06         # prior daily growth for histories of <= 3 days
PRIOR_N = 3          # histories this short use the prior, not their slope
SHORT_HIST = 6       # histories up to this long shrink toward the prior
SHORT_K = 4.0        # shrink strength for short histories: w = n / (n + k)
SESS_CAP = 25.0      # session length above this adds no more persistence
VETO_RM = -0.15      # recent-momentum veto threshold (per day, log scale)
VETO_FACTOR = 0.05   # projection multiplier for vetoed games
P0 = 8.0             # persistence base (days)
PF = 1.6             # persistence per favourite-share point (share * 100)
PS = 0.6             # persistence per minute of average session
DECAY = 0.95         # daily multiplier after the persistence window ends
SIGMA = 0.6          # sigmoid sharpness for ratio -> probability
DRIFT0 = 0.984       # below this drift: a nothing-broke-out week
DRIFT1 = 1.000       # below this drift: a quiet week (expect ~3 breakouts)
DRIFT2 = 1.015       # below this drift: a normal week (expect ~6); else viral (~14)

W = [1.0 / math.log2(i + 1) for i in range(1, 31)]


def theil_sen(xs, ys):
    """Robust line fit: median pairwise slope, median intercept."""
    n = len(xs)
    if n < 2:
        return None, None
    slopes = []
    for i in range(n):
        for j in range(i + 1, n):
            slopes.append((ys[j] - ys[i]) / (xs[j] - xs[i]))
    b = statistics.median(slopes)
    a = statistics.median([y - b * x for x, y in zip(xs, ys)])
    return a, b


def ols(xs, ys):
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return my, 0.0
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    return my - b * mx, b


def platform_drift(games):
    """Median daily growth multiplier of the established games."""
    slopes = []
    for g in games:
        if g["visits"] < 25000:
            continue
        d = g["daily_visits"]
        _, b = theil_sen(list(range(len(d))), [math.log(v + 1) for v in d])
        if b is not None:
            slopes.append(b)
    if not slopes:
        return 1.0
    return math.exp(statistics.median(slopes))


def recent_momentum(h):
    """Log per-day change of the last 3 days against the 3 before them."""
    n = len(h)
    if n >= 6:
        return math.log(max(statistics.median(h[-3:]), 1.0)
                        / max(statistics.median(h[-6:-3]), 1.0)) / 3.0
    if n >= 4:
        return math.log(max(statistics.median(h[-2:]), 1.0)
                        / max(statistics.median(h[:2]), 1.0)) / max(n - 2, 1)
    return None


def project(game, plat_slope):
    """Return (probability, ratio) that this eligible game breaks out."""
    d = game["daily_visits"]
    dsr = game.get("days_since_release", len(d))
    hist = d[-min(len(d), max(dsr, 1)):] if dsr < len(d) else d
    first = 0
    while first < len(hist) and hist[first] == 0:
        first += 1
    h = hist[first:]
    if not h:
        return 0.0, 0.0
    n = len(h)
    favr = game.get("favorites", 0) / max(game["visits"], 1)
    sess = min(game.get("avg_session_min", 0) or 0, SESS_CAP)
    need = 100000 - game["visits"]

    med = statistics.median(h)
    wd = [min(v, WIN * max(med, 1)) for v in h]
    ys = [math.log(v + 1) for v in wd]
    a, b = ols(list(range(n)), ys)
    level = max(math.exp(a + b * (n - 1)) - 1, 1.0)
    slope14 = b

    if n <= PRIOR_N:
        slope = math.log(M_NEW)
    elif n <= SHORT_HIST:
        w = n / (n + SHORT_K)
        slope = w * slope14 + (1 - w) * math.log(M_NEW)
        slope = min(slope, math.log(M_CAP_SHORT))
    else:
        slope = SHRINK * slope14 + (1 - SHRINK) * plat_slope
    m = min(max(math.exp(slope), 0.90), M_CAP)

    pers = min(max(P0 + PF * favr * 100 + PS * sess, 2.0), 30.0)
    proj = 0.0
    for t in range(1, 31):
        if t <= pers:
            proj += level * (m ** t)
        else:
            proj += level * (m ** pers) * (DECAY ** (t - pers))
    ratio = proj / max(need, 1)

    rm = recent_momentum(h)
    if rm is not None and n >= 6 and rm < VETO_RM:
        ratio *= VETO_FACTOR

    prob = 1.0 / (1.0 + math.exp(-math.log(max(ratio, 1e-6)) / SIGMA))
    return prob, ratio


def rank(snapshot):
    games = snapshot["games"]
    drift = platform_drift(games)
    plat_slope = math.log(drift)

    if drift < DRIFT0:
        expected = 0
    elif drift < DRIFT1:
        expected = 3
    elif drift < DRIFT2:
        expected = 6
    else:
        expected = 10  # viral: 11-18 breakouts, denominator caps at 10 ranks

    cands = []
    for g in games:
        if g["visits"] >= 25000:
            continue
        prob, ratio = project(g, plat_slope)
        cands.append((prob, ratio, g["id"]))
    # Highest probability first; id breaks ties deterministically.
    cands.sort(key=lambda c: (-c[0], -c[1], c[2]))

    if expected == 0:
        return []

    picks = []
    cur_num = 0.0
    for prob, _ratio, gid in cands:
        if len(picks) >= 10:
            break
        k = len(picks) + 1
        den_old = sum(W[:max(len(picks), expected)]) if (picks or expected > 0) else 1.0
        den_new = sum(W[:max(k, expected)])
        new_num = cur_num + W[k - 1] * prob
        old_score = cur_num / den_old if den_old else 0.0
        new_score = new_num / den_new if den_new else 0.0
        if new_score > old_score + 1e-9:
            picks.append(gid)
            cur_num = new_num
        else:
            break
    return picks


def main(argv):
    if len(argv) >= 3:
        in_path, out_path = argv[1], argv[2]
        with open(in_path, "r", encoding="utf-8") as f:
            snapshot = json.load(f)
        ranked = rank(snapshot)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ranked": ranked}) + "\n")
        return 0

    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = sorted(fn for fn in os.listdir(in_dir) if fn.endswith(".in"))
    for fn in names:
        with open(os.path.join(in_dir, fn), "r", encoding="utf-8") as f:
            snapshot = json.load(f)
        ranked = rank(snapshot)
        out_path = os.path.join(out_dir, fn[:-3] + ".out")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ranked": ranked}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
