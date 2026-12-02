# NBA Props Projections

A bottom-up player-prop tool in the style of OddsJam's Projections. It runs on GitHub's servers
three times a day (your computer can be off) and publishes a phone-friendly page.

**What it does each run**
1. Downloads every completed NBA box score this season from ESPN (free).
2. Projects each player: projected minutes × recent per-minute production × opponent adjustment.
3. Back-tests that projection on every past game to fit realistic probabilities.
4. Pulls player-prop lines from every sportsbook via The Odds API.
5. Computes a fair price and the edge at each book, blending the model with the market's no-vig price.
6. Logs every play with 5%+ edge and grades it the next day, so you can see if it really wins.

## Setup (one time, about 5 minutes, all on your phone)

1. **Get an odds API key** at https://the-odds-api.com. The free plan has 500 credits/month, which is
   not enough for daily props. Each run costs about 1 credit per market per game (5 markets × ~8 games ≈ 40),
   so 3 runs/day needs the 20K plan ($30/mo). To stay on free, cut `MARKETS` in `props/config.py` to one
   market and the schedule in `.github/workflows/daily.yml` to one run a day.
2. **Add the key to GitHub:** this repo → Settings → Secrets and variables → Actions → New repository
   secret. Name: `ODDS_API_KEY`, value: your key.
3. **Turn on the page:** Settings → Pages → Source: *Deploy from a branch* → Branch `main`, folder `/docs` → Save.
   Your page will be at `https://<your-username>.github.io/<repo-name>/`.
4. **First run:** Actions tab → *Daily props projections* → *Run workflow*. The first run downloads the whole
   season (a few minutes). After that it runs on its own at 1:40, 3:40 and 5:10 PM Central.

## Settings (`props/config.py`)
| Setting | Default | Meaning |
|---|---|---|
| `MODEL_WEIGHT` | 0.5 | 1.0 = trust the model only, 0 = market only |
| `TRACK_MIN_EDGE` | 0.05 | Edge needed to be logged in the results tracker |
| `MARKETS` | points, rebounds, assists, threes, PRA | Prop markets to pull |
| `REGIONS` | `us` | Add `us_dfs` for PrizePicks/Underdog (costs more credits) |
| `MIN_ODDS` / `MAX_ODDS` | -250 / +250 | Price range considered |

## Reading a play
- **Projection** – the model's expected stat line.
- **Fair price** – the price where the bet breaks even. Stop betting if the book's price gets worse than this.
- **Edge** – expected profit per $1 at the best available book.
- **Grade** – A (10%+), B (6%+), C (3%+). Plays with injury news, few games, stale data, or a big gap
  versus the market are capped at C.

## Limits, honestly
- The model doesn't yet re-allocate minutes when a teammate is ruled out; it flags it ("teammate out")
  so you can judge it yourself. This is the biggest upgrade to make next.
- Large edges usually mean the model is missing news, not that the book is wrong. Check before betting.
- Use the Results tab. Don't bet real money until it has several hundred graded plays.

## Testing
`python -m tests.test_offline` runs the whole pipeline on synthetic data with no internet.

For research and entertainment. 21+. Gambling problem? Call 1-800-GAMBLER.
