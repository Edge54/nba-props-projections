"""Player prop lines from The Odds API (https://the-odds-api.com)."""
from datetime import datetime, timezone

import requests

from . import config
from .names import norm

BASE = "https://api.the-odds-api.com/v4/sports/basketball_nba"


def todays_events(game_ids_by_teams):
    """Odds API events for today's games. game_ids_by_teams: {(home_name, away_name): espn_game}."""
    r = requests.get(f"{BASE}/events", params={"apiKey": config.ODDS_API_KEY}, timeout=20)
    r.raise_for_status()  # this endpoint is free (no credits)
    now = datetime.now(timezone.utc)
    events = []
    for ev in r.json():
        key = (ev["home_team"], ev["away_team"])
        start = datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00"))
        if key in game_ids_by_teams and start > now:
            events.append((ev, game_ids_by_teams[key]))
    return events


def event_props(event_id):
    r = requests.get(
        f"{BASE}/events/{event_id}/odds",
        params={"apiKey": config.ODDS_API_KEY, "regions": config.REGIONS,
                "markets": ",".join(config.MARKETS), "oddsFormat": "american"},
        timeout=30,
    )
    print("odds credits used/remaining:", r.headers.get("x-requests-used"),
          r.headers.get("x-requests-remaining"))
    r.raise_for_status()
    return r.json()


def flatten(event_json):
    """-> {(player_key, player_name, market, line): {book_title: {"Over": price, "Under": price}}}"""
    out = {}
    for bk in event_json.get("bookmakers", []):
        for mk in bk.get("markets", []):
            for o in mk.get("outcomes", []):
                if o.get("point") is None or o.get("name") not in ("Over", "Under"):
                    continue
                who = o.get("description", "")
                k = (norm(who), who, mk["key"], float(o["point"]))
                out.setdefault(k, {}).setdefault(bk["title"], {})[o["name"]] = int(o["price"])
    return out
