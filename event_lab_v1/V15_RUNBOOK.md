# V1.5 — conditional physical distribution, fixed-rule research
No Z-QCC, main, production or existing V1/V13/V14 job edits. No paid dependencies, no trading orders.
 
## Mac
Clean research checkout only:
```bash
cd ~/z-event-lab
git fetch origin research/event-lab-v1-2026-12-30
git merge --ff-only FETCH_HEAD
cd event_lab_v1
.venv312/bin/python -m unittest discover -s tests -q
.venv312/bin/python accept_v13.py
```
Wait until V13 job exits successfully. V14 features must exist (otherwise run .venv312/bin/python backtest_v14.py --download-archive first; not concurrently with V13). Then:
```bash
.venv312/bin/python backtest_v15.py
.venv312/bin/python forecast_event_v15.py
```
Jupyter notebook 09_physical_distribution_v15.ipynb. Results ~/.ztrader-eventlab/backtest_v15. Frozen historical analysis; no current signals. V14 features/SSVI quantile strikes reused, no new calibration choice after viewing outcomes.

## Model and evidence rules
GARCH(1,1) normal likelihood, rolling 1250 close-to-close log returns through signal, stationarity constrained, zero daily mean. Gaussian, empirical innovations, double-tail generalized Pareto at fixed 10% thresholds, EVT plus same-family event residual mixture (minimum 20 observations, shrunk with 20 pseudo-observations). Shape bounded 0–.45 and innovations clipped ±10 sigma to avoid divergent equity exponential moment; this is a tempered tail model, not exact asymptotic tail extrapolation. 16,384 deterministic paths at each forecast. Event residual mixture is a jump proxy, not separately estimated causal jump-diffusion intensity. Event schedule historical actual dates, no archive of availability at signal. Raw close returns, discrete distribution/dividend and corporate action issues not modeled. https://doi.org/10.1016/S0927-5398(00)00012-8.
2020–22 reporting development; 2023–25 historical temporal holdout, already seen in previous versions; no prospective validation. Separate all-single-family event forecast evaluation before option eligibility filters: 125 dates per ticker, 375 correlated asset-date observations. CRPS, 90% coverage, up-direction Brier score; no claim of statistical superiority.
SSVI V14 features choose 25/75 quantile strikes; four predefined debit structures: strangle, straddle, call debit, put debit. Estimate terminal intrinsic EV under all four P models, subtract quotes and fees, fixed maximin rule requires minimum EV/debit >=10%. Select exactly one at signal, never reselection on entry failure. Exact signal contracts, next session ask/bid with net debit limit <= signal debit, expiry-day observed bid/ask close, 0.65 USD/leg/side. Entry/exit daily snapshots not actual fills. Multi-leg execution, early assignment, premium/settlement mechanics not modeled. See separate observed close intrinsic proxy for EVERY eligible limit fill; not actual option exit/settlement. Missing quote exits marked unresolved, no synthetic execution. Selected full-debit loss stress is a diagnostic, not mathematical bound for all execution/assignment risks. Minimum 20 distinct event dates and positive lower 95% cluster-bootstrap mean PnL required for qualification; correlated assets grouped by event date, no portfolio performance. No strategy qualified.
 
## Free EOD collector
V15 improves V14 collector: latest 7 calendar days weekday gaps, current target prioritized, max 3 requests per 09:30 ET quota window persisted across restart, strict 100-limit and consumption/remaining headers, stops low quota, auth errors or unknown headers; no automatic paid fallback, no claimed real-time data. Existing V14 candidate files validated, not rewritten. No merge with historical archive. Cached candidate SHA256. No_data recorded (holiday/no data not necessarily known). Some gaps can remain because quota conservative. Need a Free Forever token and permission to store candidate data locally. Provider docs https://www.marketdata.app/docs/account/free-accounts/ and https://www.marketdata.app/docs/api/options/chain/ and https://www.marketdata.app/docs/api/rate-limiting/ . Free plan 24h+ delayed, 1-year lookup. No credential in repo or cloud; mock transport tests pass, real provider capture TOKEN_REQUIRED.
After confirming free plan and local retention terms yourself:
```bash
umask 077
read -s "MDTOKEN?Market Data free API token: "
printf '%s\n' "$MDTOKEN" > "$HOME/.ztrader-eventlab/marketdata_v14_token.txt"
unset MDTOKEN
touch "$HOME/.ztrader-eventlab/marketdata_free_confirmed"
```
If an existing V14 collector is installed, stop only ai.ztrader.eventlab.chain-v14 and backup its plist out of LaunchAgents first (do not stop V1 sync or V13). Then:
```bash
.venv312/bin/python schedule_v15.py --install
cat ~/.ztrader-eventlab/raw/marketdata_v14/status_v15.json
```
11:15 daily local Mac time, RunAtLoad. LATEST_CANDIDATES_COMPLETE only acknowledges date/session/format validated candidates, not provider completeness, production feed, or trading eligibility. First API request cannot establish plan headers before request; use only confirmed Free Forever account.
