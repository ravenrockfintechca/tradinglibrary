# V2.3 Execution-Adjusted Alpha Engine (historical research only)

No Z-QCC touch, no new server/subscription, no live orders or data scheduler changes. Existing archive only: SPY/QQQ/IWM 2016–2025 verified by earlier manifests. V22 baseline-filled cohort 708 opportunities, fixed baseline SSVI gate for Calendar and prior FOMC/ECB Debit -> 178 eligible opportunities. This is conditional on V22's observed baseline entry, not a complete independently executable scan. V23 uses same event signal, original expiries, direction and three-session post-entry holding time. It compares original, friction-minimizing, quote-depth penalty and nearest ATM alternatives on fixed strike constraints (long within 0.75% spot, Calendar common strike, Debit width 0.75–1.5% spot). No optimization based on exit outcomes. Alternative Calendar uses original opportunity gate rather than recomputing SSVI at new strike; not the exact V22 robust eligibility.

## Execution and capacity
Every simulated trade crosses actual archived bid/ask and includes original USD 0.65 fee per leg per side. Extra adverse dynamic execution stress per leg per side per contract = 100 × quoted spread × (0.10 + 0.25 sqrt(size / displayed side depth)). Formula fixed for this research version, not calibrated historical fills, not inferred real slippage. Reject missing, invalid or insufficient entry quote; no credit conversion or Debit exceeding width. At planned exit, inadequate quote/depth constitutes unresolved, counted in stress as loss of entry debit (not actual observed loss, and Calendar may lose more). No price extrapolation for larger orders. Quantities 1/5/10/25 are per opportunity, not account capacity/AUM; no portfolio allocation, capital recycling, execution-guarantee, intraday order-book, assignment, taxes or market-impact calibration. Liquidity grid is median relative bid-ask and min displayed bid/ask size by asset, event, side, 0.02 log-moneyness and 7-day DTE bins; no interpolation.

## Expected utility and CPCV
CARA certainty equivalent on date-cluster means of unit-debit results, fixed gamma=1; no-entry=0 opportunity score, unresolved loss-of-debit stress. Annual expanding fit uses labels exited before Jan1 minus seven days, >=30 opportunities /15 dates; chooses highest CE among 4 fixed methods. UTILITY_RANK diagnostic can select negative CE; UTILITY_GATE needs CE>0, no trade otherwise. Only one-contract modes trained. 6 contiguous event-date groups, choose 2 held out (15 combinations), purge training intervals [event,exit] overlapping held-out group intervals and 7 calendar day post-test embargo, construct 5 paths via incidence coloring; each held-out group occurs once per path, no fold reused within a path. CPCV can train on later nonoverlapping observations, diagnostic not chronological deployment. Historical 2023–25 repeatedly viewed, not fresh independent prospective OOS. No model certification, no real capacity claim, no further gate relaxation.

## Reproduce (when final data available)
```bash
cd ~/z-event-lab/event_lab_v1
.venv312/bin/python replay_v23.py --state "$HOME/.ztrader-eventlab" --archive "$HOME/.ztrader-eventlab/raw/v17_staged/archive"
.venv312/bin/python qualify_v23.py --state "$HOME/.ztrader-eventlab"
.venv312/bin/python validate_v23.py --state "$HOME/.ztrader-eventlab"
```
Adjust archive path only to existing verified stage. Requires V22 candidates.csv and all existing verified archives. No fetch/automatic downloads. Artifacts under backtest_v23: audit, candidates, liquidity, selections, replay.json, report.json. Frozen runner in cockpit runs qualification only. Snapshot ships only derived one-contract selected rows and compact historical report, labelled read-only, no raw quote archive. SHA256 independently pinned; files may differ from full outputs due to column projection/JSON compaction. Use 18_execution_alpha_v23.ipynb; automatically falls back to snapshot if actual state missing. Snapshot is not the unified data ingest. State-specific original catalog read separately. No real-time data, no orders, no writes to snapshot from panel. 

## Mac acceptance
User evidence: Mac branch last observed f7a8eeb (V1.6) before attempting missing requirements-cockpit.txt; Jupyter itself started 8889. Stop that lab if restarting (do not kill other sessions). Fast-forward the existing clean research branch, never reset or merge main:
```bash
cd ~/z-event-lab
git status --short
git branch --show-current
git fetch origin research/event-lab-v1-2026-12-30
git merge --ff-only FETCH_HEAD
cd event_lab_v1
.venv312/bin/python -m pip install -r requirements-cockpit.txt
.venv312/bin/python -m unittest discover -s tests -q
.venv312/bin/python accept_terminal_v23.py
.venv312/bin/jupyter-lab notebooks
```
Open 18_execution_alpha_v23.ipynb Run All, visually verify widgets. accept script validates actual local widget attributes, evidence and calculations, reports snapshot vs real state. For RAVEN/Qwen3: if owner confirms the runtime is self-hosted, use existing compatible literal loopback URL and actual listed model ID, e.g. `accept_terminal_v23.py --confirm-local-model --model-url http://127.0.0.1:11434/v1 --model YOUR_ACTUAL_MODEL_ID`; no assumed endpoint, no fallback. Existing remote self-owned service only via owner-managed tunnel. Model check verifies HTTP response but not upstream routing ownership/cost. A live Mac and model are not accessible in cloud; user must provide output and actual visual confirmation. Rotate/restart the Jupyter token exposed in copied logs by stopping the corresponding server normally and relaunching; never share token URLs. No additional scheduler installed.
References: OCC Options Education bid/ask https://www.optionseducation.org/news/understanding-the-bid-and-ask-prices-for-options ; purgedcv https://github.com/eslazarev/purged-cross-validation ; existing NumPy/SciPy for risk utility; ipywidgets native Jupyter. No external library installation beyond existing cockpit requirement.
