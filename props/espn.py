"""Free NBA data from ESPN's public JSON endpoints: schedule, box scores, injuries."""
import time
from datetime import date, timedelta

import pandas as pd
import requests

from . import config
from .names import norm

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
HEAD = {"User-Agent": "Mozilla/5.0 (props-projection-tool)"}
BOX_CSV = config.DATA / "boxscores.csv"
COLS = ["game_id", "date", "team", "opp", "home", "player_id", "player", "key",
        "starter", "min", "pts", "reb", "ast", "fg3m", "stl", "blk", "tov"]


def _get(url, params=None, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEAD, timeout=20)
            if r.status_code == 200:
                return r.json()
        except requests.RequestException:
            pass
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"ESPN request failed: {url} {params}")


def scoreboard(day: date):
    """Games on a date: list of dicts with id, completed, home/away team info."""
    data = _get(f"{BASE}/scoreboard", {"dates": day.strftime("%Y%m%d")})
    games = []
    for ev in data.get("events", []):
        comp = ev["competitions"][0]
        teams = {c["homeAway"]: c["team"] for c in comp["competitors"]}
        games.append({
            "id": str(ev["id"]),
            "date": day.isoformat(),
            "start": ev.get("date"),
            "completed": bool(ev.get("status", {}).get("type", {}).get("completed")),
            "home": teams["home"]["abbreviation"],
            "away": teams["away"]["abbreviation"],
            "home_name": teams["home"].get("displayName", ""),
            "away_name": teams["away"].get("displayName", ""),
        })
    return games


def _min(v):
    try:
        if ":" in str(v):
            m, s = str(v).split(":")
            return int(m) + int(s) / 60
        return float(v)
    except (ValueError, TypeError):
        return 0.0


def _made(v):
    try:
        return float(str(v).split("-")[0])
    except ValueError:
        return 0.0


def boxscore(game):
    """Player rows for one completed game."""
    data = _get(f"{BASE}/summary", {"event": game["id"]})
    rows = []
    for team_block in data.get("boxscore", {}).get("players", []):
        team = team_block["team"]["abbreviation"]
        opp = game["away"] if team == game["home"] else game["home"]
        for st in team_block.get("statistics", []):
            labels = [l.upper() for l in (st.get("labels") or st.get("names") or [])]
            idx = {l: i for i, l in enumerate(labels)}
            for a in st.get("athletes", []):
                vals = a.get("stats") or []
                if a.get("didNotPlay") or not vals:
                    continue

                def g(lbl, f=float):
                    i = idx.get(lbl)
                    if i is None or i >= len(vals):
                        return 0.0
                    try:
                        return f(vals[i])
                    except (ValueError, TypeError):
                        return 0.0

                mins = g("MIN", _min)
                if mins <= 0:
                    continue
                ath = a["athlete"]
                rows.append({
                    "game_id": game["id"], "date": game["date"], "team": team, "opp": opp,
                    "home": int(team == game["home"]), "player_id": str(ath["id"]),
                    "player": ath["displayName"], "key": norm(ath["displayName"]),
                    "starter": int(bool(a.get("starter"))), "min": round(mins, 2),
                    "pts": g("PTS"), "reb": g("REB"), "ast": g("AST"),
                    "fg3m": g("3PT", _made), "stl": g("STL"), "blk": g("BLK"),
                    "tov": g("TO"),
                })
    return rows


def update_boxscores(today: date) -> pd.DataFrame:
    """Download any completed games we don't have yet, from SEASON_START to yesterday."""
    have = pd.read_csv(BOX_CSV, dtype={"game_id": str, "player_id": str}) if BOX_CSV.exists() \
        else pd.DataFrame(columns=COLS)
    done = set(have["game_id"].astype(str))
    start = date.fromisoformat(config.SEASON_START)
    if len(have):
        # re-check the last 3 days in case a game finished late
        start = max(start, date.fromisoformat(have["date"].max()) - timedelta(days=3))
    new = []
    d = start
    while d < today:
        for gm in scoreboard(d):
            if gm["completed"] and gm["id"] not in done:
                try:
                    new.extend(boxscore(gm))
                except RuntimeError as e:
                    print("skip", e)
                time.sleep(0.25)
        d += timedelta(days=1)
    if new:
        have = pd.concat([have, pd.DataFrame(new, columns=COLS)], ignore_index=True)
        have.to_csv(BOX_CSV, index=False)
    print(f"box scores: {len(new)} new player rows, {len(have)} total")
    return have


def injuries():
    """{normalized player name: status} e.g. 'Out', 'Day-To-Day', 'Questionable'."""
    try:
        data = _get(f"{BASE}/injuries")
    except RuntimeError:
        print("injury feed unavailable")
        return {}
    out = {}
    for team in data.get("injuries", []):
        for inj in team.get("injuries", []):
            name = inj.get("athlete", {}).get("displayName")
            status = inj.get("status") or inj.get("type", {}).get("description", "")
            if name:
                out[norm(name)] = status
    return out
