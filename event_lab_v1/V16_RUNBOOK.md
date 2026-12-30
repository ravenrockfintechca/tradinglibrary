# V1.6 — Macro surprise, conditional VRP, IV Crush, Greeks
No new source or scheduler in production/local live pipeline. Per user request unified data integration deferred; research pulls were isolated in temporary cloud staging. No Z-QCC, main, V1/V13/V15 jobs or previous version edits. No real orders. No new subscription or VM.

## Evidence and reproducibility
Update clean research branch:
```bash
cd ~/z-event-lab
git fetch origin research/event-lab-v1-2026-12-30
git merge --ff-only FETCH_HEAD
cd event_lab_v1
.venv312/bin/python -m unittest discover -s tests -q
```
No source download needed for tests. V16 needs existing V14 features, pinned option archives and V13 calendar/rates. Offline macro research stage separate from actual collectors. When unified data integration is authorized, reproduce the stage with:
```bash
.venv312/bin/python macro_surprise_v16.py --prepare
.venv312/bin/python backtest_v16.py
```
--prepare fetches pinned community snapshot by exact SHA and BLS release pages, potentially some blocked or missing, no fallback/missing actual fabricated. Because official page accessibility can vary, check evidence coverage before comparing. Notebook 10_macro_vrp_v16.ipynb, output ~/.ztrader-eventlab/backtest_v16. No recurring auth or schedule changes. Do not run concurrent with V13 job.

## Macro
Forexfactory retrospective snapshot (Hugging Face Ehsanrs2/Forex_Factory_Calendar, 2007–2025-04-07) only isolated research; source card MIT label does not establish rights over underlying source. No raw source redistributed. Exact unit parsing, official calendar civil dates matched (midnight placeholders not treated as trading timestamps), BLS CPI headline m/m and NFP first-print actual checks where possible. 51 first-print matches in 2023–25. Prior 24 minimum, trailing 60 raw surprises, scale by prior standard deviation only, no mean centering to preserve economic sign. Community forecasts not point-in-time certified, earlier actuals unverified except marked; BOJ rate ranges not coerced into exact point values. FOMC official USMPD monetary event UST2Y changes converted from percentage points to bp; ECB official EA-MPD OIS_2Y changes in bp. Market-rate surprises not analyst consensus. BOJ exact rate snapshot date match only, not used in selected trade policy. Trade only official window and BLS actual matched rows (forecast provenance caveat remains), |z|>=1, collision days excluded. Positive CPI/NFP/rate surprise fixed bearish hypothesis (ECB same sign as hypothesis); negative bullish. At event close, closest expiry after second following session, <=14 calendar days, choose nearest ATM and 1% OTM same-side debit spread, next close entry ask/bid, following close exit bid/ask, commissions $0.65/leg/side. No realized event info used before signal close. FX calendar rate forecast archive timestamp not independently verified. No historical intraday execution certification.

## Conditional VRP
Reuse V14 frozen feature dates, calibrate same SSVI from eligible paired IV. Q = model-implied log-contract integral over log-moneyness +/-2, compare inner +/-1; finite truncation, extrapolated model tails, American ETF options. Not observed/model-free variance swap. P = expected sum of daily squared log returns over same signal-to-expiry horizon: GARCH normal, bounded EVT innovation second moment, conditional event mixture (prior minimum 20, last 1250 returns, fixed shrinkage). Gate long if min(P)>1.25*Q; short if Q>1.25*max(P). Long 25/75 quantile strangle; short bounded-risk iron condor only if 10/90 wings within observed strikes. Exact contracts fixed at signal, entry next-day snapshot, exit event-close snapshot. Hold horizon shorter than VRP expiry horizon, not variance swap return. Condor risk proxy maximum wing width less entry credit, no assignment/legging modeled. All completed/unresolved/invalid quotes retained; missing exits stress -initial risk proxy, not guaranteed bound. No portfolio return.

## Attribution
Same contract IV from entry to exit; Greek delta/gamma, vega, calendar theta and rho are local European Black-Scholes sensitivities at entry; separate nonlinear model residual, quote/model residual and execution drag (bid-ask + commissions). Sum reconciles exact net quote PnL. Exact sequential repricing (spot, IV, time, rate) also available, order-dependent. Vendor IV and Treasury short-rate proxy; no dividend/American exercise precision claims. IV change report is unweighted contract-pair mean, not VIX.

## Statistics
2020–2022 development report, 2023–2025 retrospective temporal holdout; already used by earlier studies. Not prospective. Cluster bootstrap by event date, 10,000 draws; gate min 20 event dates and positive lower 95% mean dollars per trade. Same-date assets correlated. Dollar sum/initial risk across hypothetical trades, not portfolio return; missing exit stress reported. No strategy qualified. Raw quote data not published.

## Unified data integration — deferred
V16_DATA_CONTRACT.json records source identity, staging, rights/access/freshness gates; final integration only after user authorizes unified source onboarding. Preserve V13 and V15 scheduler labels and existing state. Existing daily updates not revalidated on Mac; Market Data still requires a free token and confirmed usage/retention. No new data subscription.
