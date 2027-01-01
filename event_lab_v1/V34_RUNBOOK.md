# V3.4 Broker-Connected Strategy Lifecycle (2027-01-01 JST)
Mac V3.3.1 actual owner report: recovered raw/v13/rates.csv from private supplement; macro 245/245, option archive 33/33, rows 32/32, Dashboard 64/64 zero summary/fails, six IDE results replicated, private 3 revisions / 0 pending, HTTPS auth PASS. Broker and coding fields empty. No new licensing or hosting costs; no Z-QCC change.

Design references: scikit-learn TimeSeriesSplit gap (https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html), Optuna GridSampler (https://optuna.readthedocs.io/en/stable/reference/samplers/generated/optuna.samplers.GridSampler.html), ib_async 3.x (https://github.com/ib-api-reloaded/ib_async), IBKR socket setup (https://interactivebrokers.github.io/tws-api/initial_setup.html), Ollama OpenAI-compatible API (https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx), LEAN local architecture (https://www.quantconnect.com/docs/v2/lean-engine/getting-started). Reuse existing NumPy, pandas, AST interpreter, GitHub private strategy revision flow, existing API and ib_async. No new dependency.

## Lifecycle
IDE supports editable restricted Python and numeric params. Grid is explicitly user-selected, sorted, exhaustive (24 unique candidates max). Each year 2019–2022 selects maximum Sharpe on expanding 2016 onward training, at least 4 position changes; 5-session gap; annual test flat at start and end. 2023–2025 historical test uses only pre-test training selection. Daily signal prior close; next close simulation, 5 bps baseline per side, stress add 5/15 bps. Annual folds compound segmented benchmark with first bar flat; no dividends for IWM raw close, no options or historical bid/ask in this IDE engine. Fixed block bootstrap (20-session circular, 2000 resamples, one-sided 5th percentile) is descriptive; positive cash and benchmark-relative daily mean lower bounds, min 20 position changes, positive stressed returns and positive WF mean return screen. Repeated historical tests are known; no prospective or multiplicity-adjusted proof, status always NOT_CERTIFIED. All three real baseline runs failed screening. Do not optimize after inspecting test results. User can apply training-selected params to editor then explicitly save/publish using existing private GitHub sync. Evidence local and content-hashed; no account or P&L upload.

## Mac update
```sh
STATE="$HOME/.ztrader-eventlab"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$STATE/notebook-sync/tools/sync_notebooks.py"
APP="$STATE/notebook-sync/current/event_lab_v1"
"$PY" "$APP/accept_v34.py" --discover
```
Accept checks current Darwin 64 rows and live data fingerprint, then actual HTTP workflow reproduces all 3 runs against V34_EVIDENCE.json, validates local run evidence hash, and syncs existing private strategy catalog. Core PASS does not imply broker/copilot pass. If release is not ready, allow existing supervisor to align then rerun.

## Paper and coding acceptance
IBKR: login to existing TWS Paper (7497) or Gateway Paper (4002); enable socket API and Read Only. UI: Strategy IDE → run V3.4 → enter actual paper account ID from portal, confirm paper mode, click receipt. API connects to literal loopback, matches account ID, requests actual positions and stores count only. No account credentials, no order placement API. Port is not account mode proof, owner verification required. Paper receipt references exact run and data fingerprint. Any simulated order is manually entered in IBKR Paper UI, not automatically submitted by Event Lab. This is a read-only rehearsal integration, not automated Paper execution or fill reconciliation. No new approved quote entitlements.

Copilot: start only existing approved RAVEN/Qwen3 service on its own machine; if on another existing node, owner-approved authenticated tunnel must yield a local loopback API. No automatic tunnel or service changes. Discover model IDs in UI. Confirm local route, select ID, run coding challenge, then proposal and review. No external paid fallback, no generated code execution privileges. CLI optional real integrated acceptance (account ID via hidden prompt):
```sh
"$PY" "$APP/accept_v34.py" --paper-profile tws-paper --confirm-paper --model-url http://127.0.0.1:11434/v1 --model 'ACTUAL_DISCOVERED_MODEL_ID' --confirm-local-model
```
Replace model ID and endpoint with the actual discovered route; use gateway-paper if appropriate. Actual probes must pass during invocation, no cached PASS. Never paste account ID, tokens or credentials in chat. No order/fill test, no trading authorization.

## Validation scope
189 unit tests, Node JS syntax validation, actual SPY/QQQ/IWM historical price hashes matching manifest, 3 real lifecycle runs, actual HTTP SPY response equals independent run and cloud missing-data gate correctly BLOCKED. Mac V3.4 and real broker/model probes pending. Existing GitHub daily sync unchanged; no new jobs, no paid data provider.
