# Z Event Lab V1 — local Jupyter strategy library

Research-only, public generic code. No live orders, brokerage credentials, private trades, protected datasets, or Z-QCC changes. All example values are synthetic. No verified market backtest or live alpha.

## 1. Install (on your chosen local machine)

Use an independent clone; do NOT point the scheduler at an existing dirty engineering checkout.
After checking out the reviewed V1 commit/branch, enter `event_lab_v1`.
Use Python 3.11+ (3.12 tested), Git, and an isolated environment.

macOS/Linux:
```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python event_lab.py --state "$HOME/.ztrader-eventlab"
.venv/bin/jupyter lab notebooks
```
Windows PowerShell (no administrator needed):
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe event_lab.py --state "$HOME\.ztrader-eventlab"
.\.venv\Scripts\jupyter.exe lab notebooks
```
Dependencies beyond PyYAML are needed only for Jupyter. Existing local environment can be reused after checking versions. No new paid service.

## 2. GitHub synchronization

Read-only isolated bare Git mirror; no checkout, import, merge or execution of daily research source.
Each sync captures main and the latest valid qsi/daily-YYYY-MM-DD at or before the Tokyo date, verifies remote SHA against fetched ref, reads main strategy_index.yaml and qsi/index.json, and atomically writes catalog.json + sync_status.json under the private state folder. A missing or older daily branch is a conspicuous error/stale status. Unindexed code is inventory, not new strategy count.
The user's existing morning QSI task produces the daily branch; this project consumes it, not a second research writer.

Schedule on the actual laptop, after existing 09:00 JST research finishes, e.g. 09:30 and retry at 10:15. Local computer must be on/network reachable; a sleeping device may miss a run. Manual sync after wake.
- macOS: create a user LaunchAgent (StartCalendarInterval with Hour/Minute 9:30 and 10:15, ProgramArguments absolute path to .venv/bin/python, absolute path to event_lab.py, --state, absolute private state dir; WorkingDirectory project path; StandardOutPath/StandardErrorPath in private state). Load via launchctl bootstrap gui/$(id -u) <plist>; verify with launchctl print gui/$(id -u)/<label>. No root daemon.
- Windows: Task Scheduler, daily 09:30 plus 10:15 trigger; program absolute path to .venv\Scripts\python.exe; arguments quoted absolute event_lab.py --state quoted private state path; Start in project directory; run only as your current user, enable run after missed start and prevent overlapping runs.
- Linux: user cron with absolute paths after setting TZ appropriately; log to private state, no concurrent execution.
Do not auto-update or run new executable code from research branches. Updates to V1 itself require manual reviewed Git commits. Keep local notes and results outside public repo.

## 3. Daily trading SOP (JST)

09:30 — run synchronization and open 00_daily_cockpit. Check SYNCED, date, SHA, quote freshness, point-in-time source quality. If stale/failed, stop selection; keep prior catalog for inspection only.
Before relevant market opens — scan official calendar / releases / filings, identify event time, underlying, catalyst, market expectation, relevant expirations and liquidity. Do not assume US release times in JST; verify date/time zone and DST from official schedule.
Before event — select notebook 01/02/03; freeze actual timestamped observable inputs, specify mechanism, scenario probabilities, entry/exit assumptions, invalidate conditions, transaction costs and adverse scenario. No data or stale values => DATA_GATED.
After announcement — check original release, compare with frozen expectation, record first feasible execution quote. For macro/earnings research, estimate later residual/revision effect with models fitted only on earlier events. For event options, compare implied event price with independently estimated distribution; calculate contract multiplier-adjusted net P&L by scenario and bid/ask execution cost.
Never treat a raw score as buy/sell. Test chronological train/validation/untouched holdout, tradeable quotes, transaction costs, multiple testing and stability; store all trials and failure cases.
Paper execution — record actual executable ask for purchases, bid for sales (multi-leg fills uncertain), simulated fill time, max loss/margin/assignment and exit horizon, thesis invalidation, position risk; reject missing or insufficient evidence. PAPER_REVIEW is not approval for real orders.
After event/market close — record realized prices and P&L net of costs, compare predicted vs actual, source SHA, data vintage, and notes. Do not tune on untouched holdout after seeing it. No trade is an acceptable result.

Required private daily journal columns: date_jst, strategy_id, event_id, instrument, source_url, published_at_utc, decision_at_utc, consensus_asof, first_release, quote_at_utc, bid, ask, multiplier, expiry, currency, scenario_probs, scenario_net_pnl, cost, ev, planned_exit, invalidation, max_loss, evidence_status, paper_fill, realized_net_pnl, review_notes, source_sha.

## 4. Strategy research and boundaries

- Event volatility: estimate event variance residual from comparable pre/post-event implied total variance. Baseline uncertainty, risk premium, smile and event overlap require modelling; only independent physical probabilities support expected payoffs.
- Macro repricing: standardized conditional response residual, not a trade signal until validated against later return net of friction.
- Fundamental revision: comparable expected future cash-flow revision divided by prior equity value; not an intrinsic valuation or direct order signal.
- Data access: SEC EDGAR, ALFRED, official calendars; actual historical option chains and exact consensus vintages are data-gated, use authorized sources only. No fabricated AUM/Sharpe or marks. See source links below.
- Existing Z-QCC frozen boundary: no changes, no network calls to frozen service. Future authorized integration only through existing approved interface.
- No new VM, broker, API subscription or distributed cluster.

Sources: https://nbconvert.readthedocs.io/en/latest/execute_api.html ; https://www.quantconnect.com/docs/v2/local-platform/research/getting-started ; https://www.federalreserve.gov/econres/ifdp/the-price-of-macroeconomic-uncertainty-evidence-from-daily-options.htm ; https://fred.stlouisfed.org/docs/api/fred/alfred.html ; https://www.sec.gov/search-filings/edgar-application-programming-interfaces ; https://www.theocc.com/company-information/documents-and-archives/options-disclosure-document

macOS helper: run `.venv/bin/python schedule.py` to preview the LaunchAgent; then `.venv/bin/python schedule.py --install` to explicitly install it. It never replaces an existing job. Local device timezone must be JST for those wall-clock times.
