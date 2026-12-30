# Event Lab 1.1 — research only

No change to event_lab.py, schedule.py, V1 notebooks, Z-QCC, production or brokerage.
This extension adds three research backtests; it does not discover guaranteed edge or place orders.
The existing daily GitHub catalog synchronization remains independent.

## Data source and evidence

- SF Fed USMPD: https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/
  Official workbook: https://www.frbsf.org/wp-content/uploads/USMPD.xlsx
  Monetary Events worksheet, Date, UST2Y (percentage points), SP500 (percent), Unscheduled.
  Full event-window observations must NOT be used to earn the same event-window return.
  Revised historical dataset, not a point-in-time vintage archive.
- FRED SP500: https://fred.stlouisfed.org/series/SP500
  Daily index close (a proxy, not a tradeable instrument); rolling ten years, copyright restrictions.
  No redistribution. Use an approved executable SPY/ES quote series before any live approval.
- OptionsDX: https://www.optionsdx.com/product/spy-option-chains/
  https://www.optionsdx.com/option-chain-field-definitions/
  Product shows $0–$50 variations; select only $0 EOD years. Registration and checkout may be required.
  Download and extract monthly SPY EOD CSV/TXT files; copy headered files as .csv under
  ~/.ztrader-eventlab/raw/optionsdx/. Never rename a binary archive to CSV.
  Public sample is one 2020-03-06 morning, not usable for FOMC multi-date backtest.
  Keep all source market data off the public Git repo. Review provider usage terms; no vendor data redistribution.
  Community mirror with 53M rows not used because original upstream sourcing and redistribution rights are not verified.
- SEC EDGAR: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
  Apple companyfacts: https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json
  Set a valid SEC_USER_AGENT containing organization and contact email; requests are sequential.
  SEC revenue growth acceleration is a proxy, NOT analyst consensus revision or earnings surprise.
  Filing-date conservative timing (entry next session), same accession grouping, no later accession in an earlier signal.
- AAPL daily prices: authorized broker export or licensed daily historical CSV named AAPL.csv with Date,Close.
  Stooq/Nasdaq/Yahoo downloads were unavailable in the test environment (429/503); no synthetic replacement.
  Prefer a consistently split/dividend-adjusted return series; document its source and adjustments.
  The code does not auto-download AAPL prices.

## Local usage (existing Mac installation)

```bash
cd ~/z-event-lab
git status --short
git fetch origin research/event-lab-v1-2026-12-30
git merge --ff-only FETCH_HEAD
cd event_lab_v1
.venv/bin/python -m pip install -r requirements-v11.txt
.venv/bin/python -m unittest discover -s tests -v
# Replace the following contact with your actual SEC contact; do not commit it.
export SEC_USER_AGENT='ZTrader Research your-real-contact@example.com'
.venv/bin/python backtest_v11.py --fetch-public --fetch-sample
```

If your local branch is not the existing V1 candidate, stop rather than merge an unrelated branch.
If worktree is dirty, save/review changes first; do not reset it.
New report: ~/.ztrader-eventlab/backtest_v11/report.json, three *_trades.csv files.
Raw directory is private to your home; do not upload.
The notebook reads the report only (no downloading on open).

Once approved SPY files and AAPL CSV are present, run without fetch:

```bash
cd ~/z-event-lab/event_lab_v1
.venv/bin/python backtest_v11.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/05_backtest_v11.ipynb --output-dir="$HOME/.ztrader-eventlab/executed" --ExecutePreprocessor.timeout=120
```

## Fixed baseline research rules

1. Event volatility: scheduled FOMC calendar proxy, ATM same-strike SPY long call+put,
   expiration after event and no more than 14 calendar days afterwards. Select two sessions
   before event from that day's end-of-day quote; buy previous session at ask, sell event day at bid
   (15:45–16:00 NY snapshots). Fee $0.65 per leg each side, multiplier 100 assumed.
   Require positive quotes, non-crossed spread <=25% of ask per leg.
   Gate: at least 15 previously completed historical baseline observations and positive average net return.
   Vendor deliverable, quote sizes, exact calendar publication history, split/corporate actions,
   gaps/early closes, execution depth and combo slippage still need independent verification.
   Schedule proxy is ex post; actual archived scheduled calendar must be verified before promotion.
2. Macro repricing: expanding OLS of event equity reaction versus two-year yield shock, using
   previous events only; standardized residual >=1.5 absolute, fade residual direction;
   enter first subsequent session close, exit following close. 10bp round trip assumption.
   Uses an index proxy, not executable; delayed research dataset not intraday live signal.
3. Fundamental revision: Apple quarterly reported revenue YoY acceleration compared with last available
   quarterly observation; >=5 percentage points; long at first subsequent session close, exit five
   trading sessions later, 20bp round-trip assumption. No annual/quarter mixing or overlapping trades.
   Requires price export. Single-name survivor selection and tag coverage are limitations.

Research cut: development 2011–2019, holdout 2020–2025. FRED observed history starts
2016-12-30 in this run. Fixed rules were chosen during development in 2026; the historical
holdout is a temporal slice, NOT a prospective untouched validation. No optimization, no portfolio
CAGR/Sharpe/max drawdown claims. Trade-level mean, win rate and worst trade only.
A zero-trade metric is null, not a zero return.

## Daily operations

09:00 JST: existing QSI research; 09:30 and 10:15 JST: existing catalog LaunchAgent.
After sync, refresh public files manually when source updates; rerun backtests and
inspect report status, data hashes, age, missing events and trade log.
Before US market open: review upcoming scheduled FOMC and earnings, source freshness,
spreads, size, option deliverable and calendar; no action with missing fields.
FOMC release commonly 14:00 New York; determine actual event time and DST from official calendar,
not a fixed JST time. After event, record paper decision and hypothetical entry/exit.
Do not connect live broker until prospective paper validation, realistic fill data,
cost sensitivity, independent risk review and small-position capital limits.

## Executed evidence — 2026-12-30 JST
- V1 + V1.1 tests: 17/17 passed in the cloud Python worker.
- USMPD workbook 281 monetary event rows, FRED 2,511 valid daily prices
  2016-12-30 through 2026-12-28; proxy return replay cutoff 2025-12-31.
- Macro development 1 trade; 2020–2025 temporal holdout 7 trades; too few
  observations to qualify. No executable fill verification.
- OptionsDX sample: 150,598 real rows, 150,171 non-crossed nonnegative
  bid/ask rows; all quote dates match Eastern timestamps; single morning only.
- SEC XBRL: 32 growth-acceleration records including 25 quarterly records.
  AAPL price endpoint blocked; fundamental PnL remains unavailable.
- Notebook code cells executed with real report in Python; full Jupyter
  kernel execution on Mac still pending (cloud worker lacks jupyter).
