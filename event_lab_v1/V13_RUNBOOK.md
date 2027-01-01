# V1.3 Event research | research only
Frozen inputs: V12 historical quote archive and 2011–2025 window, 2020–2025 temporal holdout. No changes to Z-QCC, production, main, or V1 catalog sync. No real orders. Zero paid services.
 
## Mac deployment
Your Python 3.15 PyArrow build failed before tests completed. New isolated Python 3.12 environment uses binary wheels only and leaves existing .venv unchanged. Homebrew may install Python 3.12 if absent. Only run in clean existing research branch:
```bash
cd ~/z-event-lab
git status --short
git branch --show-current
git fetch origin research/event-lab-v1-2026-12-30
git merge --ff-only FETCH_HEAD
cd event_lab_v1
bash bootstrap_v13.sh --install
```
If SEC contact is not stored in ~/.ztrader-eventlab/sec_user_agent.txt, export SEC_USER_AGENT with your actual research contact email before bootstrap. Do not commit contact. If V12 data job already installed, V13 refuses duplicate scheduler; disable only V12 data job, and move only its plist out of LaunchAgents, preserving it for rollback. V1 sync is untouched. RunAtLoad then 10:25 local Mac time (JST if system timezone JST). The first run downloads pinned archive if absent. Keep Mac awake/online for a timely run.
```bash
launchctl print "gui/$(id -u)/ai.ztrader.eventlab.data-v13"
tail -n 30 ~/.ztrader-eventlab/data-v13.stdout.log
tail -n 30 ~/.ztrader-eventlab/data-v13.stderr.log
```
Manual full refresh (not while scheduler active): `.venv312/bin/python backtest_v13.py --refresh --download-archive`.
Jupyter: open notebooks/07_event_surface_v13.ipynb with Z Event Lab Python 3.12 kernel. Results in ~/.ztrader-eventlab/backtest_v13, or use Z_EVENTLAB_STATE for an alternative state directory.

## Research architecture
- Archive: https://github.com/anahatsingh-ui/options-dataset-hist/tree/4b8be62fb9bfa8463f49d82639ba39bb22c95478/spy ; 24,681,665 SPY rows pinned by hash. EOD provenance per mirror, not exchange-certified; redistribution rights not independently established. No source quotes published. Frozen archive ends 2025, not a live feed.
- CPI/NFP: https://www.bls.gov/bls/news-release/cpi.htm and https://www.bls.gov/bls/news-release/empsit.htm ; historical actual release dates, not consensus or vintage announcements.
- ECB: https://www.ecb.europa.eu/pub/pdf/annex/Dataset_EA-MPD.xlsx ; mixed Excel/text dates, explicitly parse slash dates as DD/MM/YYYY. OIS_2Y and STOXX50 changes from monetary event window.
- BOJ: https://www.boj.or.jp/en/mopo/mpmdeci/state_2025/index.htm ; official statement dates, not historical as-of schedule, possible unscheduled releases.
- USMPD, Treasury 3-month via FRED DGS3MO, Pubmarks historical yfinance-derived unadjusted OHLCV, SEC XBRL facts. Prior-day Treasury rate only. AMZN price unavailable; 11/12 named surviving stocks replayed, GOOG share class used because GOOGL source absent.
- Refresh validates replacement before atomic overwrite; failed refresh reports cached state. Historical archive and holdout remain pinned. Optional V12 Market Data latest candidate only, not merged, token required; V13 does not promise free continuously updating full option chains. Daily runs refresh available source files but do not generate current qualified trading signals.
- Open source NumPy/Pandas/PyArrow/SciPy HiGHS. Gatheral/Jacquier arbitrage-free SVI (https://arxiv.org/abs/1204.0646) preferred next full-surface research, not implemented as certified SVI here. Convex LP on observed quote intervals, monotone slope and convexity; CDF and interior mass only, no invented tails. American-style SPY and parity/vendor IV introduce approximation.
- 3x3 expiry/log-forward-moneyness variance grid; subtract local post-event variance slope from bracketing increment. Check monotonicity on 3 nodes, not global no-arbitrage. Reject missing bracketing dates, collisions, poor quotes. Signal two trading sessions before event, entry following close at asks, exit event close bids, same contract IDs, $0.65/leg each side. Long 25th/75th quantile strangle; gate positive event variance, prior 20+ completed same-family moves, max 40, realized squared log move proxy >1.5x event variance. No tuning after viewing returns. Baseline shares exact eligible sample.
- Macro: close reaction standardization with prior 30+ same-family events, rolling 60, abs(z)>=1.5 fade, enter next close/exit following close, 10bp cost. ECB OIS/equity residual separately. Use daily close proxy, not exact execution, no consensus signal. Fundamental: V11 filed revenue growth acceleration, entry after filing, 5 sessions, 20bp cost, point-in-time accession filter not full archival vintage. No analyst revision series.
- All metrics are per-trade, not account performance. Overlapping positions not aggregated, no risk sizing, funding/borrow not modeled. Historical temporal holdout not prospective validation. Rule failure is retained; no deployment qualification.
- CSV: calendar, event audit, baseline/selected quote replay, surface features, example grid/RND interior mass/CDF, macro, ECB, fundamentals. Surface example chosen by latest eligible signal, never P&L.
