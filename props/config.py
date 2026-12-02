"""Settings. Most can be overridden with environment variables (set them in the
GitHub workflow file or as repository variables)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"

# First day of the NBA regular season you want stats from (YYYY-MM-DD).
SEASON_START = os.getenv("SEASON_START", "2026-10-20")

# The Odds API key (store it as a GitHub repository secret named ODDS_API_KEY).
ODDS_API_KEY = os.getenv("ODDS_API_KEY", "")

# Set ODDS_OFF=1 to skip The Odds API entirely (projections.json is still published).
ODDS_OFF = os.getenv("ODDS_OFF", "") == "1"

# Which prop markets to pull. Each market costs 1 credit per game per region.
# 5 markets x ~8 games = ~40 credits per run.
MARKETS = os.getenv(
    "MARKETS",
    "player_points,player_rebounds,player_assists,player_threes,player_points_rebounds_assists",
).split(",")

# Bookmaker regions: "us" (sportsbooks), add "us_dfs" for PrizePicks/Underdog etc.
REGIONS = os.getenv("REGIONS", "us")

# How much to trust the model vs. the betting market when computing edge.
# 1.0 = model only, 0.0 = market only. 0.5 is a sensible, humble default.
MODEL_WEIGHT = float(os.getenv("MODEL_WEIGHT", "0.5"))

# Plays at or above this edge get logged and graded in the results tracker.
TRACK_MIN_EDGE = float(os.getenv("TRACK_MIN_EDGE", "0.05"))

# Odds range to consider.
MIN_ODDS = int(os.getenv("MIN_ODDS", "-250"))
MAX_ODDS = int(os.getenv("MAX_ODDS", "250"))

# Market key -> stat column in our box-score data.
MARKET_STAT = {
    "player_points": "pts",
    "player_rebounds": "reb",
    "player_assists": "ast",
    "player_threes": "fg3m",
    "player_points_rebounds_assists": "pra",
    "player_points_rebounds": "pr",
    "player_points_assists": "pa",
    "player_rebounds_assists": "ra",
    "player_steals": "stl",
    "player_blocks": "blk",
    "player_turnovers": "tov",
}
STAT_LABEL = {
    "pts": "Points", "reb": "Rebounds", "ast": "Assists", "fg3m": "3PM",
    "pra": "Pts+Reb+Ast", "pr": "Pts+Reb", "pa": "Pts+Ast", "ra": "Reb+Ast",
    "stl": "Steals", "blk": "Blocks", "tov": "Turnovers",
}
