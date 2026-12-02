"""Log tracked plays each day and grade them once the box scores are in.

This is how you find out whether the model actually works before risking money."""
import json

import pandas as pd

from . import config, pricing

PICKS = config.DATA / "picks"
RESULTS = config.DATA / "results.json"


def log_picks(plays, today):
    PICKS.mkdir(parents=True, exist_ok=True)
    f = PICKS / f"{today}.json"
    existing = {}
    if f.exists():
        for p in json.loads(f.read_text()):
            existing[(p["player"], p["market"], p["line"], p["side"])] = p
    for p in plays:
        if p["edge"] >= config.TRACK_MIN_EDGE:
            keep = {k: p[k] for k in ("player", "team", "opp", "market", "stat", "line", "side",
                                      "projection", "prob", "book", "price_int", "edge", "grade", "flags")}
            existing[(p["player"], p["market"], p["line"], p["side"])] = keep
    f.write_text(json.dumps(list(existing.values()), indent=1))


def grade_all(box: pd.DataFrame, today):
    from .model import add_combos
    box = add_combos(box)
    graded = []
    for f in sorted(PICKS.glob("*.json")):
        day = f.stem
        if day >= today:
            continue
        dbox = box[box["date"] == day]
        for p in json.loads(f.read_text()):
            row = dbox[(dbox["player"] == p["player"])]
            if row.empty:
                result, actual, units = "void", None, 0.0
            else:
                actual = float(row.iloc[0][p["stat"]])
                if actual == p["line"]:
                    result, units = "push", 0.0
                elif (actual > p["line"]) == (p["side"] == "Over"):
                    result, units = "win", pricing.to_decimal(p["price_int"]) - 1
                else:
                    result, units = "loss", -1.0
            graded.append({**p, "date": day, "actual": actual, "result": result, "units": round(units, 3)})

    def summary(rows):
        bets = [r for r in rows if r["result"] in ("win", "loss", "push")]
        n = len(bets)
        units = sum(r["units"] for r in bets)
        wins = sum(r["result"] == "win" for r in bets)
        losses = sum(r["result"] == "loss" for r in bets)
        return {"bets": n, "wins": wins, "losses": losses, "units": round(units, 2),
                "roi": round(units / n, 4) if n else None}

    buckets = {
        "All tracked": graded,
        "Edge 5-10%": [r for r in graded if 0.05 <= r["edge"] < 0.10],
        "Edge 10%+": [r for r in graded if r["edge"] >= 0.10],
        "Grade A": [r for r in graded if r["grade"] == "A"],
        "No warning flags": [r for r in graded if not r.get("flags")],
        "Big gap vs market": [r for r in graded if any("gap" in f for f in r.get("flags", []))],
    }
    for s in sorted({r["stat"] for r in graded}):
        buckets[config.STAT_LABEL.get(s, s)] = [r for r in graded if r["stat"] == s]
    out = {"summary": {k: summary(v) for k, v in buckets.items()},
           "recent": sorted(graded, key=lambda r: r["date"], reverse=True)[:150]}
    RESULTS.write_text(json.dumps(out, indent=1))
    return out
