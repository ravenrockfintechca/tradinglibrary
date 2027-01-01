# Event Lab V1.2 — automated historical research, no live orders

No changes to V1 catalog job, V1.1 files, Z-QCC, main or production.
Archive is a pinned public preservation mirror (MIT notice; original exchange/vendor redistribution rights not independently established). Local private research only. Never redistribute source quotes, never treat a mirror as exchange-certified market data. All 18 SPY files and matching underlying file are pinned by Git blob SHA-1 + byte counts, with SHA-256 calculated after download. Source methodology claims EOD snapshots; row-level timestamps absent. Exact standard SPY OCC-like symbol, expiry, strike and side are verified for the selected research slice; standard 100-share multiplier remains an assumption.

## Automatic Mac installation, no manual data downloads
From existing clean research checkout:
```bash
cd ~/z-event-lab
git status --short
git branch --show-current
git fetch origin research/event-lab-v1-2026-12-30
git merge --ff-only FETCH_HEAD
cd event_lab_v1
.venv/bin/python -m pip install -r requirements-v12.txt
.venv/bin/python -m unittest discover -s tests -v
```
Only merge on the existing research branch with no local edits. One-time install:
```bash
# Use your actual SEC contact email, if not already configured.
export SEC_USER_AGENT='ZTrader Research YOUR-REAL-CONTACT-EMAIL'
.venv/bin/python schedule_v12.py --install
```
RunAtLoad starts automatically. Separate LaunchAgent ai.ztrader.eventlab.data-v12, daily 10:25 local Mac time (JST if system zone is JST); existing 09:30/10:15 sync untouched.
```bash
launchctl print "gui/$(id -u)/ai.ztrader.eventlab.data-v12"
tail -n 30 ~/.ztrader-eventlab/data-v12.stdout.log
tail -n 30 ~/.ztrader-eventlab/data-v12.stderr.log
```
Manual execution if specifically needed:
```bash
.venv/bin/python backtest_v12.py --refresh --download-archive --probe-dolt
```
Downloads pinned historical archive once, validates bytes each execution, updates AAPL/NOW available source data, USMPD, FRED and SEC if configured. A failed refresh preserves previous validated cache; refresh_status.json explicitly records failures, not a successful refresh. If no cache and source is essential, job fails rather than fabricating records. AAPL/SEC missing gates fundamentals while other strategies can execute. Every run is fixed historical study cutoff 2025-12-31; no 2026 extension or trade orders. Local job and manual CLI use same nonblocking lock.
Data files stay in ~/.ztrader-eventlab/raw. report.json plus CSV logs in ~/.ztrader-eventlab/backtest_v12. Read notebook 06_backtest_v12.ipynb.

## Source list and daily candidate
- SPY historical archive: https://github.com/anahatsingh-ui/options-dataset-hist/tree/4b8be62fb9bfa8463f49d82639ba39bb22c95478/spy
- Public AAPL OHLCV: https://pubmarks.github.io/datasets/stocks/AAPL/ohlcv.csv
  Source workflow https://github.com/Pubmarks/datasets/blob/main/.github/workflows/stocks-ohlcv-daily.yaml ; upstream yfinance auto_adjust=False, split continuity observed; does not provide dividend total returns. Do not redistribute.
- SF Fed USMPD, FRED SP500 and SEC EDGAR same as V1.1.
- DoltHub option_chain: https://www.dolthub.com/repositories/post-no-preference/options ; public date-only filtered chains; lacks per-row quote times and cannot replace archive. Real API timed out. A bounded latest-session probe saves candidate JSON only, never joins archive.
- Optional free Market Data historical chain https://www.marketdata.app/docs/account/free-accounts/ and https://www.marketdata.app/docs/api/options/chain/ : needs own free API token, 24h delay, 1 year history, 100 daily credits, endpoint-specific credit rules. Adapter requests one recent date per day, DTE 1–16, strikeLimit 3, checks returned quote date/size and keeps it separate. NOT full chain or proven endpoint until authenticated. No paid subscription required for the documented free plan, usage/terms subject to provider. No automatic registration or token needed for archive or AAPL.
  To optionally enable, store token once in ~/.ztrader-eventlab/marketdata_token.txt (mode 600) or MARKETDATA_TOKEN environment variable; never commit it. LaunchAgent reads token file, not shell env. No token printed.
  Future strategy qualification requires complete same-contract coverage and source alignment; never silently splice partial feeds.

## Results, 2026-12-30 research execution
- All 18 years and underlying verified against pinned Git blob hashes, 24,681,665 quote rows, 585,863,326 bytes (19 parquet files).
- AAPL 11,603 sessions 1980-12-12 through 2026-12-28; 281 USMPD events.
- Research window 2011–2025 with 2020–2025 temporal holdout, not prospectively unseen validation.
- FOMC 119 scheduled events; 118 completed base straddles; 1 missing signal-day chain; 0 unresolved exits; strict expanding mean gate selects ZERO trades. Dev 71 mean -10.3257%, win 25.35%, one-straddle summed PnL -$2,562.60; holdout 47 mean +4.4911%, win 40.43%, summed PnL +$500.80. Holdout median -17.10%; total across both -$2,061.80 (not account equity or annualized return). Costs $0.65/leg each way, ask entry/bid exit, quote size >=1, entry spread filter 25%, reject nonstandard IDs; exit can be wide to avoid selecting good outcomes. No intraday fill certification, spread legs simulated separately, no quote timing beyond source's EOD claim, event schedule only ex-post flag, no portfolio risk metrics.
- Macro SPY adjusted-close proxy, unchanged V1.1 rule and 10bp assumed costs: dev 7 +0.4430%, 57.14%; holdout 7 +1.4312%, 85.71%; S&P index reference retained separately. Daily closes not actual executable fills; no stock borrow funding.
- Fundamental AAPL close proxy, unchanged V1.1 rule and 20bp cost: dev 1 -2.5989%, 0%; holdout 5 +1.9053%, 80%. Filing accession dates, not consensus revisions; chosen single name and latest SEC facts, no fully archived point-in-time vintage.
- Real refresh: AAPL and USMPD succeeded; FRED refresh 503 (valid cached copy from same day); Dolt timed out; SEC uses previously downloaded official file pending actual SEC contact config. Market Data token absent; adapter unverified against authenticated response.
- 24/24 cloud tests pass. Jupyter cells tested in Python, actual Mac kernel/LaunchAgent pending. Zero real orders. Not evidence of profitable validated strategies.
