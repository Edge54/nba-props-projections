"""Offline end-to-end test with synthetic data (no internet needed).

python -m tests.test_offline
"""
import json
import random
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from props import config, pricing

TMP = Path(tempfile.mkdtemp())
config.DATA = TMP / "data"
config.DOCS = TMP / "docs"
config.DATA.mkdir()
config.ODDS_API_KEY = "test"

from props import board, espn, model, odds, page, run, tracker  # noqa: E402

model.CALIB_FILE = config.DATA / "calibration.json"
tracker.PICKS = config.DATA / "picks"
tracker.RESULTS = config.DATA / "results.json"
espn.BOX_CSV = config.DATA / "boxscores.csv"

rng = np.random.default_rng(1)
TEAMS = ["BOS", "NYK", "OKC", "DEN", "LAL", "MIA"]
NAMES = {t: f"{t} City" for t in TEAMS}
PLAYERS = {t: [(f"{t}{i}", f"Player {t} {i}", rng.uniform(14, 36), rng.uniform(0.3, 0.9),
                rng.uniform(0.1, 0.35), rng.uniform(0.05, 0.3), rng.uniform(0.0, 0.12))
               for i in range(9)] for t in TEAMS}
START = date(2026, 10, 20)
TODAY = date(2026, 12, 2)


def fake_box():
    rows = []
    d, gid = START, 1
    while d < TODAY:
        ts = TEAMS[:]
        random.Random(d.toordinal()).shuffle(ts)
        for h, a in [(ts[0], ts[1]), (ts[2], ts[3]), (ts[4], ts[5])]:
            for team, opp in ((h, a), (a, h)):
                for pid, name, mins, pts, reb, ast, tpm in PLAYERS[team]:
                    m = max(2, rng.normal(mins, 4))
                    rows.append({"game_id": str(gid), "date": d.isoformat(), "team": team, "opp": opp,
                                 "home": int(team == h), "player_id": pid, "player": name,
                                 "key": name.lower(), "starter": int(mins > 26), "min": round(m, 1),
                                 "pts": rng.negative_binomial(8, 8 / (8 + pts * m)),
                                 "reb": rng.poisson(reb * m), "ast": rng.poisson(ast * m),
                                 "fg3m": rng.poisson(tpm * m), "stl": rng.poisson(0.03 * m),
                                 "blk": rng.poisson(0.02 * m), "tov": rng.poisson(0.05 * m)})
            gid += 1
        d += timedelta(days=2)
    return pd.DataFrame(rows)


def fake_props(home, away):
    out = {"bookmakers": []}
    for book, shade in (("DraftKings", 0), ("FanDuel", 0.5), ("BetMGM", -0.5)):
        mks = []
        for mk, stat in (("player_points", "pts"), ("player_rebounds", "reb"), ("player_points_rebounds_assists", "pra")):
            outs = []
            for team in (home, away):
                for pid, name, mins, pts, reb, ast, tpm in PLAYERS[team][:6]:
                    mu = {"pts": pts, "reb": reb, "pra": pts + reb + ast}[stat] * mins
                    line = round(mu + rng.normal(0, 1.5)) + 0.5 + shade
                    outs += [{"name": "Over", "description": name, "price": int(rng.choice([-120, -115, -110, +100])), "point": line},
                             {"name": "Under", "description": name, "price": int(rng.choice([-120, -110, -105])), "point": line}]
            mks.append({"key": mk, "outcomes": outs})
        out["bookmakers"].append({"key": book.lower(), "title": book, "markets": mks})
    return out


def main():
    # pricing sanity
    assert pricing.to_american(0.6097) == -156
    assert abs(pricing.no_vig(-110, -110) - 0.5) < 1e-9
    assert abs(pricing.expected_value(0.5, 0.5, 100)) < 1e-9
    o, u, p = model.probs(10.0, 10, "reb", {})
    assert abs(o + u + p - 1) < 1e-9 and p > 0

    box = fake_box()
    box.to_csv(espn.BOX_CSV, index=False)

    # Patch network calls
    espn.update_boxscores = lambda today: pd.read_csv(espn.BOX_CSV, dtype={"game_id": str, "player_id": str})
    espn.injuries = lambda: {"player bos 1": "Out", "player nyk 2": "Questionable"}
    games = [{"id": "x1", "date": TODAY.isoformat(), "start": "2026-12-03T00:30Z", "completed": False,
              "home": "BOS", "away": "NYK", "home_name": NAMES["BOS"], "away_name": NAMES["NYK"]},
             {"id": "x2", "date": TODAY.isoformat(), "start": "2026-12-03T02:00Z", "completed": False,
              "home": "OKC", "away": "DEN", "home_name": NAMES["OKC"], "away_name": NAMES["DEN"]}]
    espn.scoreboard = lambda d: games
    odds.todays_events = lambda m: [({"id": g["id"]}, g) for g in games]
    odds.event_props = lambda eid: fake_props(*(("BOS", "NYK") if eid == "x1" else ("OKC", "DEN")))

    # a pick from yesterday to grade
    tracker.PICKS.mkdir(parents=True)
    last_day = box["date"].max()
    r0 = box[box["date"] == last_day].iloc[0]
    (tracker.PICKS / f"{last_day}.json").write_text(json.dumps([{
        "player": r0["player"], "team": r0["team"], "opp": r0["opp"], "market": "player_points",
        "stat": "pts", "line": 9.5, "side": "Over", "projection": 11, "prob": 0.58,
        "book": "DraftKings", "price_int": -110, "edge": 0.07, "grade": "B"}]))

    import props.run as R
    from datetime import datetime
    from zoneinfo import ZoneInfo

    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 2, 15, 0, tzinfo=ZoneInfo("America/New_York"))
    R.datetime = FakeDT
    R.main()

    plays = json.loads((config.DATA / "plays.json").read_text())
    calib = json.loads(model.CALIB_FILE.read_text())
    results = json.loads(tracker.RESULTS.read_text())
    print("calibration:", calib)
    print("plays:", len(plays), "| top:", {k: plays[0][k] for k in ("player", "side", "line", "stat", "projection", "fair", "price", "book", "edge", "grade")})
    assert plays and all(p["edge"] > 0 for p in plays)
    assert not any(p["player"] == "Player BOS 1" for p in plays), "Out player should be dropped"
    assert any("injury" in p["flags"] for p in plays if p["player"] == "Player NYK 2")
    assert results["summary"]["All tracked"]["bets"] == 1
    # sanity: synthetic reb alpha should be near 0 (Poisson) and pts > 0 (overdispersed)
    assert calib["reb"]["alpha"] < calib["pts"]["alpha"]
    html = (config.DOCS / "index.html").read_text()
    assert "__PLAYS__" not in html
    pj = json.loads((config.DOCS / "projections.json").read_text())
    assert "player bos 0" in pj["players"] and "player bos 1" in pj["players"]
    assert pj["players"]["player bos 0"]["mean"]["pts"] > 0 and len(pj["players"]["player bos 0"]["log"]["pts"]) == 20
    shutil.copy(config.DOCS / "index.html", Path(__file__).parent.parent / "sample_index.html")
    print("OK", TMP)


if __name__ == "__main__":
    main()
