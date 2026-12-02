"""Bottom-up projections.

projection = projected minutes x per-minute rate x opponent adjustment

* Minutes: recency-weighted average of recent games (half-life 4 games).
* Rate: recency-weighted stat per minute (half-life 10 games), shrunk toward
  the league average so small samples don't produce wild numbers.
* Opponent: how much of that stat the opponent allows per minute vs. league
  average, shrunk toward 1.0.
* Spread: a negative binomial distribution whose extra variance is fitted
  each run from a walk-forward backtest (projecting every past game using
  only data available before it), so the probabilities stay honest.
"""
import json
from datetime import date, timedelta

import numpy as np
import pandas as pd
from scipy.stats import nbinom, poisson

from . import config

BASE_STATS = ["pts", "reb", "ast", "fg3m", "stl", "blk", "tov"]
COMBOS = {"pra": ["pts", "reb", "ast"], "pr": ["pts", "reb"], "pa": ["pts", "ast"], "ra": ["reb", "ast"]}
ALL_STATS = BASE_STATS + list(COMBOS)

MIN_HALFLIFE = 4      # games
RATE_HALFLIFE = 10    # games
RATE_PRIOR_MIN = 120  # minutes of league-average data mixed into each player's rate
OPP_PRIOR_MIN = 1900  # ~8 games of team minutes mixed into each opponent factor
CALIB_FILE = config.DATA / "calibration.json"


def add_combos(box: pd.DataFrame) -> pd.DataFrame:
    box = box.copy()
    for c in ["min"] + BASE_STATS:
        box[c] = pd.to_numeric(box[c], errors="coerce").fillna(0.0)
    for k, parts in COMBOS.items():
        box[k] = box[parts].sum(axis=1)
    return box


def _weights(n, halflife):
    age = np.arange(n)[::-1]  # most recent game has age 0
    return 0.5 ** (age / halflife)


def snapshot(box: pd.DataFrame, asof: str):
    """Player baselines and opponent factors using only games before `asof`."""
    hist = box[box["date"] < asof]
    if hist.empty:
        return pd.DataFrame(), {}, {}
    league = {s: hist[s].sum() / hist["min"].sum() for s in ALL_STATS}

    # opponent factors: stat allowed per minute by each defense
    allowed = hist.groupby("opp")[ALL_STATS + ["min"]].sum()
    opp = {}
    for s in ALL_STATS:
        r = (allowed[s] + OPP_PRIOR_MIN * league[s]) / (allowed["min"] + OPP_PRIOR_MIN)
        opp[s] = (r / league[s]).to_dict()

    rows = []
    for key, g in hist.sort_values("date").groupby("key", sort=False):
        g = g.tail(40)
        mins = g["min"].to_numpy()
        wm = _weights(len(g), MIN_HALFLIFE)
        wm_recent = wm[-15:]
        proj_min = float((wm_recent * mins[-15:]).sum() / wm_recent.sum())
        wr = _weights(len(g), RATE_HALFLIFE)
        rec = {
            "key": key, "player": g["player"].iloc[-1], "team": g["team"].iloc[-1],
            "games": int(len(g)), "last_date": g["date"].iloc[-1], "proj_min": proj_min,
            "season_min": float(mins.mean()),
        }
        wmin = (wr * mins).sum()
        for s in ALL_STATS:
            rec[f"rate_{s}"] = float(((wr * g[s].to_numpy()).sum() + RATE_PRIOR_MIN * league[s])
                                     / (wmin + RATE_PRIOR_MIN))
        rows.append(rec)
    return pd.DataFrame(rows).set_index("key"), opp, league


def mean_for(snap_row, stat, opp_team, opp_factors):
    f = opp_factors.get(stat, {}).get(opp_team, 1.0)
    return snap_row["proj_min"] * snap_row[f"rate_{stat}"] * f


# ---------- distribution ----------

def load_calibration():
    if CALIB_FILE.exists():
        return json.loads(CALIB_FILE.read_text())
    return {}


def alpha_at(mu, c):
    """Negative-binomial alpha for a given mean. Spread follows var = c * mu^p,
    fitted from the back-test, so stars and bench players each get the right width."""
    if "c" in c and "p" in c:
        var = c["c"] * mu ** c["p"]
        return max(0.0, (var - mu) / (mu * mu))
    return c.get("alpha", 0.05)


def probs(mu, line, stat, calib, raw=False):
    """P(over), P(under), P(push) for a line. raw=True skips the model's bias fix
    (used for means implied by the market)."""
    mu = max(mu, 0.05)
    c = calib.get(stat, {})
    if not raw:
        mu = mu * c.get("bias", 1.0)
    alpha = alpha_at(mu, c)
    if alpha <= 1e-4:
        dist = poisson(mu)
    else:
        r = 1 / alpha
        dist = nbinom(r, r / (r + mu))
    if float(line).is_integer():
        push = float(dist.pmf(int(line)))
        under = float(dist.cdf(int(line) - 1))
    else:
        push = 0.0
        under = float(dist.cdf(int(np.floor(line))))
    over = max(0.0, 1 - under - push)
    return over, under, push


def calibrate(box: pd.DataFrame, warmup_days=14):
    """Walk-forward backtest: project each past game from prior data only, then fit
    the variance (alpha) and any systematic bias for each stat."""
    box = add_combos(box)
    dates = sorted(box["date"].unique())
    if not dates:
        return {}
    first = (date.fromisoformat(dates[0]) + timedelta(days=warmup_days)).isoformat()
    test_dates = [d for d in dates if d >= first]
    mus, ys = {s: [] for s in ALL_STATS}, {s: [] for s in ALL_STATS}
    for d in test_dates:
        snap, opp, _ = snapshot(box, d)
        if snap.empty:
            continue
        day = box[box["date"] == d]
        day = day[day["key"].isin(snap.index)]
        for _, r in day.iterrows():
            sr = snap.loc[r["key"]]
            if sr["games"] < 3:
                continue
            for s in ALL_STATS:
                mus[s].append(mean_for(sr, s, r["opp"], opp))
                ys[s].append(r[s])
    out = {}
    for s in ALL_STATS:
        mu, y = np.array(mus[s]), np.array(ys[s])
        mask = mu > 0.3
        mu, y = mu[mask], y[mask]
        if len(mu) < 200:
            continue
        bias = float(np.clip(y.sum() / mu.sum(), 0.85, 1.15))
        mu = mu * bias
        alpha = float(np.clip(((y - mu) ** 2 - mu).sum() / (mu ** 2).sum(), 0.0, 2.0))
        # variance curve var = c * mu^p from 12 equal-count bins (log-log fit)
        order = np.argsort(mu)
        xs, vs, ns = [], [], []
        for chunk in np.array_split(order, 12):
            xs.append(mu[chunk].mean()); vs.append(((y[chunk] - mu[chunk]) ** 2).mean()); ns.append(len(chunk))
        pw, lc = np.polyfit(np.log(xs), np.log(np.maximum(vs, 1e-6)), 1, w=np.sqrt(ns))
        mae = float(np.abs(y - mu).mean())
        out[s] = {"alpha": round(alpha, 4), "c": round(float(np.exp(lc)), 4), "p": round(float(pw), 4),
                  "bias": round(bias, 4), "n": int(len(mu)), "mae": round(mae, 3)}
    CALIB_FILE.write_text(json.dumps(out, indent=2))
    return out
