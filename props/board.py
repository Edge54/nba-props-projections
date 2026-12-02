"""Turn projections + sportsbook lines into a ranked list of plays."""
import numpy as np

from . import config, pricing
from .model import mean_for, probs


def hit_rates(logs, stat, line, side):
    vals = logs[stat].to_numpy()
    def rate(arr):
        if len(arr) == 0:
            return None
        hits = (arr > line) if side == "Over" else (arr < line)
        return round(float(hits.mean()), 2)
    return {"l5": rate(vals[-5:]), "l10": rate(vals[-10:]), "l20": rate(vals[-20:]), "season": rate(vals)}


def grade(edge, games, flags):
    if games < 8 or flags:
        return "C" if edge >= 0.06 else "D"
    if edge >= 0.10:
        return "A"
    if edge >= 0.06:
        return "B"
    if edge >= 0.03:
        return "C"
    return "D"


def market_means(props, calib):
    """The stat mean implied by the books' two-way prices, per (player, market).

    Each book's Over/Under pair is converted to the mean that would produce that
    no-vig probability; near-50/50 (main) lines are preferred so alternate lines
    don't skew the consensus."""
    from scipy.optimize import brentq
    pairs = {}
    for (key, _, market, line), books in props.items():
        stat = config.MARKET_STAT.get(market)
        if stat is None:
            continue
        for v in books.values():
            if "Over" in v and "Under" in v:
                pairs.setdefault((key, market), []).append((line, pricing.no_vig(v["Over"], v["Under"]), stat))
    out = {}
    for k, lst in pairs.items():
        main = [x for x in lst if 0.35 <= x[1] <= 0.65] or lst
        mus = []
        for line, p, stat in main:
            def f(mu):
                o, u, _ = probs(mu, line, stat, calib, raw=True)
                return o / max(o + u, 1e-12) - p
            try:
                mus.append(brentq(f, 0.05, max(line * 4, 10)))
            except ValueError:
                pass
        if mus:
            out[k] = float(np.median(mus))
    return out


def main_lines(props):
    """{(player_key, market, book): line} - each book's main line (the pair closest to
    50/50). Alternate lines are skipped: books shade them and the tails are hard to price."""
    best = {}
    for (key, _, market, line), books in props.items():
        for book, v in books.items():
            if "Over" in v and "Under" in v:
                d = abs(pricing.no_vig(v["Over"], v["Under"]) - 0.5)
                k = (key, market, book)
                if k not in best or d < best[k][0]:
                    best[k] = (d, line)
    return {k: v[1] for k, v in best.items()}


def build(props_by_game, box, snap, opp_factors, calib, injuries, today):
    """props_by_game: list of (espn_game, flattened_props)."""
    plays = []
    by_player = {k: g.sort_values("date") for k, g in box.groupby("key")}
    for game, props in props_by_game:
        teams = {game["home"], game["away"]}
        # teammates newly out: listed Out and played in their team's most recent game
        newly_out = {}
        for t in teams:
            tg = box[box["team"] == t]
            if tg.empty:
                continue
            last = tg[tg["date"] == tg["date"].max()]
            for _, r in last.iterrows():
                if injuries.get(r["key"], "").lower() == "out" and r["min"] >= 20:
                    newly_out.setdefault(t, []).append(r["player"])

        mkt_mu = market_means(props, calib)
        mains = main_lines(props)
        props = {k: {b: v for b, v in books.items() if mains.get((k[0], k[2], b)) == k[3]}
                 for k, books in props.items()}
        props = {k: v for k, v in props.items() if v}
        for (key, name, market, line), books in props.items():
            stat = config.MARKET_STAT.get(market)
            if stat is None or key not in snap.index:
                continue
            sr = snap.loc[key]
            team = sr["team"]
            if team not in teams:
                continue  # traded / mismatched; skip rather than guess
            opp = game["away"] if team == game["home"] else game["home"]
            status = injuries.get(key, "")
            if status.lower() == "out":
                continue

            mu = mean_for(sr, stat, opp, opp_factors)
            p_over, p_under, p_push = probs(mu, line, stat, calib)
            q_model = p_over / max(p_over + p_under, 1e-9)

            q_mkt = None
            if (key, market) in mkt_mu:
                mo, mu_, _ = probs(mkt_mu[(key, market)], line, stat, calib, raw=True)
                q_mkt = mo / max(mo + mu_, 1e-12)
            w = config.MODEL_WEIGHT
            q = q_model if q_mkt is None else w * q_model + (1 - w) * q_mkt

            flags = []
            if status:
                flags.append("injury")
            if (np.datetime64(today) - np.datetime64(sr["last_date"])).astype(int) > 10:
                flags.append("stale")
            if q_mkt is None:
                flags.append("no market")
            elif abs(q_model - q_mkt) > 0.18:
                flags.append("big gap vs market - check news")
            mates_out = [p for p in newly_out.get(team, []) if p != sr["player"]]

            for side, p_side, p_other, q_side in (("Over", p_over, p_under, q), ("Under", p_under, p_over, 1 - q)):
                offers = []
                for book, v in books.items():
                    price = v.get(side)
                    if price is None or not (config.MIN_ODDS <= price <= config.MAX_ODDS):
                        continue
                    ev = pricing.expected_value(q_side * (1 - p_push), (1 - q_side) * (1 - p_push), price)
                    offers.append((ev, book, price))
                if not offers:
                    continue
                offers.sort(reverse=True)
                ev, book, price = offers[0]
                if ev <= 0:
                    continue
                logs = by_player[key]
                h2h = logs[logs["opp"] == opp]
                plays.append({
                    "game": f"{game['away']} @ {game['home']}", "start": game.get("start"),
                    "player": sr["player"], "team": team, "opp": opp,
                    "market": market, "stat": stat, "stat_label": config.STAT_LABEL.get(stat, stat),
                    "line": line, "side": side,
                    "projection": round(float(mu * calib.get(stat, {}).get("bias", 1.0)), 2),
                    "proj_min": round(float(sr["proj_min"]), 1),
                    "model_prob": round(q_model if side == "Over" else 1 - q_model, 3),
                    "market_proj": None if (key, market) not in mkt_mu else round(mkt_mu[(key, market)], 2),
                    "market_prob": None if q_mkt is None else round(q_mkt if side == "Over" else 1 - q_mkt, 3),
                    "prob": round(q_side, 3),
                    "fair": pricing.fmt(pricing.to_american(q_side)),
                    "book": book, "price": pricing.fmt(price), "price_int": price,
                    "edge": round(ev, 4),
                    "all_books": sorted([{"book": b, "price": pricing.fmt(p), "edge": round(e, 4)}
                                         for e, b, p in offers], key=lambda x: -x["edge"]),
                    "hit": hit_rates(logs, stat, line, side),
                    "h2h": [float(x) for x in h2h[stat].tail(5)],
                    "last10": [float(x) for x in logs[stat].tail(10)],
                    "games": int(sr["games"]),
                    "injury": status, "teammates_out": mates_out, "flags": flags,
                    "grade": grade(ev, int(sr["games"]), flags),
                })
    plays.sort(key=lambda p: -p["edge"])
    return plays
