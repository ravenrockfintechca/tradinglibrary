# V1.4 — SSVI research and candidate EOD collector
No Z-QCC, main, production or V1/V13 scheduler edits. No live orders or new paid services.
V13 local user log proves LaunchAgent loaded/running, V1 sync exit 0, not first V13 exit 0. Read-only accept_v13.py verifies first report UTC matches launchd stdout, exit 0, recent report, V1 exit 0; separately shows source refresh failures/cache status. PASS is replay acceptance, not all-source freshness or live qualification.

## Mac
On clean existing research branch:
```bash
cd ~/z-event-lab
git fetch origin research/event-lab-v1-2026-12-30
git merge --ff-only FETCH_HEAD
cd event_lab_v1
.venv312/bin/python -m unittest discover -s tests -q
.venv312/bin/python accept_v13.py
```
If V13 still running, do not start V14 replay until it exits. Then run:
```bash
.venv312/bin/python backtest_v14.py --download-archive
```
Existing .venv312 requirements already sufficient. Uses V13 raw calendar and rates. Downloads 2019–2025 QQQ/IWM option parquet + underlying, pinned bytes/Git hashes; 2019 carryover, 2020–25 holdout. 733 MiB new archive approx. CSVs and report in ~/.ztrader-eventlab/backtest_v14. Historical results not dynamically retrained every day. Notebook 08_ssvi_v14.ipynb.
 
## Model
Gatheral–Jacquier SSVI https://arxiv.org/abs/1204.0646, restricted phi(theta)=eta/sqrt(theta*(1+theta)), eta<=1.3, abs(rho)<=.95. theta is monotone repaired observed ATM total variance with linear interpolation from zero and constant beyond final maturity. theta*phi increases and derivative ratio <=1. Sufficient butterfly conditions theta*phi*(1+abs(rho))<4 and theta*phi^2*(1+abs(rho))<4 guaranteed globally, not only finite grid. Positive theta for T>0. Smooth in strike, piecewise linear in tenor. Analytic CDF tested against normalized European call derivative. European forward-normalized model only, not original American ETF quote arbitrage certification, not fully market-consistent forward/discrete dividend model. Fit vendor paired IV, max 5 vol-point RMSE, no bid/ask fit certification. Tails parametric; only trade quantiles within observed strikes. All eligible paired expiries up to 45 DTE; nearest eligible pre-event, post-event within 14 days and next valid expiry. Prior family realized squared log returns (20 minimum, max 40), gate >1.5 times positive event variance. Exact signal-day selected contract IDs, entry next session ask, exit event bid, $0.65 per leg each side. Missing and rejected outcomes reported. Historical ex-post event schedule, American exercise proxy, cross-assets share event dates; not prospective independent returns. No parameter retuning after results. No portfolio equity or risk-adjusted performance claims.

## Free historical candidate collector
Market Data docs: https://www.marketdata.app/docs/api/options/chain/ and https://www.marketdata.app/docs/account/free-accounts/ — Free Forever 100 credits/day, 24h+ delay, 1-year lookup, historical date endpoint 1 credit/1000 contracts. No verified live credentials yet. Explicit historical date and 0–45 DTE, expiration all, checks date, contract ID, bid/ask, sizes and IV. At most 3 requests daily, conservative limit remaining credits, separate candidate files; no fallback to real-time, no archive mixing. Holiday or missing date can be rejected, no automatic backfill. Provider terms/permission for local retention must be verified before enabling. No claim of complete or exchange-certified chain. Alpaca indicative quotes modified, not actual OPRA; Tradier brokerage account required. No paid subscription.
Use existing valid Free Forever token or create a free account if eligible; no token in repo or chat. Save token locally once:
```bash
umask 077
read -s "MDTOKEN?Market Data free API token: "
printf '%s\n' "$MDTOKEN" > "$HOME/.ztrader-eventlab/marketdata_v14_token.txt"
unset MDTOKEN
.venv312/bin/python schedule_v14.py --install
```
The separate collector runs once at installation then 11:15 local Mac time. It never changes V13 job or V1 sync. Check ~/.ztrader-eventlab/raw/marketdata_v14/status.json, stdout/stderr via chain-v14 logs. TOKEN_REQUIRED means no provider request. CAPTURED_CANDIDATE is not real execution qualification. If no free token, do not claim live daily update complete.
