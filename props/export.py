"""docs/projections.json - every player on today's slate, for other apps (the Edge
Player Prop Scout reads it). No odds needed, so it costs no API credits.

Format:
{
  "updated": ISO time, "date": "YYYY-MM-DD", "model_weight": 0.5,
  "calib": {stat: {"c", "p", "alpha", "bias"}},  # spread: var = c * mean^p (negative binomial)
  "players": {normalized_name: {
      "name", "team", "opp", "game", "start", "proj_min", "games", "injury",
      "teammates_out": [...],
      "mean": {stat: projected mean (bias already applied)},
      "log":  {stat: last 20 game values, oldest first},
      "h2h":  {stat: values vs this opponent this season}
  }}
}
Stats: pts reb ast fg3m stl blk tov pra pr pa ra
"""
import json
from datetime import datetime, timezone

from . import config
from .model import ALL_STATS, mean_for


def write(games, box, snap, opp_factors, calib, injuries, today):
    players = {}
    for g in games:
        if g.get("completed"):
            continue
        teams = (g["home"], g["away"])
        newly_out = {}
        for t in teams:
            tg = box[box["team"] == t]
            if tg.empty:
                continue
            last = tg[tg["date"] == tg["date"].max()]
            newly_out[t] = [r["player"] for _, r in last.iterrows()
                            if injuries.get(r["key"], "").lower() == "out" and r["min"] >= 20]
        roster = snap[snap["team"].isin(teams)]
        for key, sr in roster.iterrows():
            team = sr["team"]
            opp = g["away"] if team == g["home"] else g["home"]
            logs = box[box["key"] == key].sort_values("date")
            h2h = logs[logs["opp"] == opp]
            players[key] = {
                "name": sr["player"], "team": team, "opp": opp,
                "game": f"{g['away']} @ {g['home']}", "start": g.get("start"),
                "proj_min": round(float(sr["proj_min"]), 1), "games": int(sr["games"]),
                "injury": injuries.get(key, ""),
                "teammates_out": [p for p in newly_out.get(team, []) if p != sr["player"]],
                "mean": {s: round(float(mean_for(sr, s, opp, opp_factors) * calib.get(s, {}).get("bias", 1.0)), 3)
                         for s in ALL_STATS},
                "log": {s: [float(x) for x in logs[s].tail(20)] for s in ALL_STATS},
                "h2h": {s: [float(x) for x in h2h[s].tail(5)] for s in ALL_STATS},
            }
    out = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "date": today, "model_weight": config.MODEL_WEIGHT,
        "calib": {s: {k: v[k] for k in ("alpha", "c", "p", "bias") if k in v} for s, v in calib.items()},
        "players": players,
    }
    config.DOCS.mkdir(exist_ok=True)
    (config.DOCS / "projections.json").write_text(json.dumps(out, separators=(",", ":")))
    print(f"projections.json: {len(players)} players")
    return out
