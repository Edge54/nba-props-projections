"""Daily job: update stats -> calibrate -> pull lines -> rank plays -> grade past plays -> build page.

Run with:  python -m props.run
"""
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config, espn, export, odds, page, tracker
from .board import build
from .model import add_combos, calibrate, snapshot


def main():
    now_et = datetime.now(ZoneInfo("America/New_York"))
    today = now_et.date()
    config.DATA.mkdir(exist_ok=True)

    box = espn.update_boxscores(today)
    calib = calibrate(box)
    print("calibration:", json.dumps(calib))
    box = add_combos(box)
    snap, opp_factors, _ = snapshot(box, today.isoformat())
    injuries = espn.injuries()

    games = espn.scoreboard(today)
    export.write(games, box, snap, opp_factors, calib, injuries, today.isoformat())
    by_names = {(g["home_name"], g["away_name"]): g for g in games}
    props_by_game, note, raw = [], "", {}
    if not config.ODDS_API_KEY or config.ODDS_OFF:
        note = "No ODDS_API_KEY set - add it as a repository secret to see lines."
    elif not games:
        note = "No NBA games today."
    else:
        for ev, game in odds.todays_events(by_names):
            try:
                ej = odds.event_props(ev["id"])
                raw[game["id"]] = {"game": game, "odds": ej}
                props_by_game.append((game, odds.flatten(ej)))
            except Exception as e:  # keep going if one game fails
                print("odds error", game["id"], e)
        if not props_by_game:
            note = "No upcoming games with prop lines right now (lines usually post by early afternoon ET)."

    if raw:  # saved so the board can be rebuilt without spending credits
        (config.DATA / "odds_raw.json").write_text(json.dumps(raw))
    plays = build(props_by_game, box, snap, opp_factors, calib, injuries, today.isoformat())
    tracker.log_picks(plays, today.isoformat())
    results = tracker.grade_all(box, today.isoformat())
    (config.DATA / "plays.json").write_text(json.dumps(plays, indent=1))

    page.write(plays, results, calib, now_et.strftime("%a %b %d, %I:%M %p ET"), note)
    print(f"{len(plays)} plays written")


if __name__ == "__main__":
    main()
