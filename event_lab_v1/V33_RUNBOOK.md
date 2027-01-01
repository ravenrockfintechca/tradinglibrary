# Z Event Lab V3.3 — Strategy IDE (2027-01-01 JST)

V3.2 Mac owner actual acceptance: launchd PPID 1, private authentication fresh PASS, 64/64 data checks, 245 macro / 33 archive / 32 rows. ib_async 3.1.0 installed; Paper session not verified; four model ports refused. No Z-QCC changes.

V3.3: native dashboard Python-syntax editor, numeric parameters, versioned new strategies, fresh daily signal generation on hash-pinned underlying price archives, split development 2016–2022 and historical test 2023–2025, long/cash, prior-close decision and next-close execution, modeled per-side cost, no slippage/market impact beyond fee assumption or true fills. IWM's adjusted values are all missing; only raw price-return research is permitted, never splice missing values. Report exact end date (archives stop mid-Dec 2025). Prior research reused historical periods; no prospective certification.

Restricted, bounded AST interpreter, not arbitrary Python or OS sandbox. One def signal(), numeric assignments, return 0/1, conditions, arithmetic, indicator functions; no import, attribute, loop, exec, I/O. Copilot proposes only source for human review, validates grammar, never applies/publishes without user action. No model starts/downloads; no cloud fallback. User-defined options structures, arbitrary libraries and live execution remain out of scope.

GitHub private repository ravenrockfintechca/ztraderresearch, only branch research/event-lab-user-strategies-v33, directory event-lab-strategies-v33. Three example baseline revisions seeded and read back byte-for-byte at 6fa67bdc380d6559f8d4b1019833634057f54e87. Save locally or explicitly Save & Publish: successful development simulation required, immutable hash-addressed revision queued to private branch, retries by existing hourly/daily sync. Pull validates repository private, exact branch commit, schema + content hash. No prices, accounts, backtest P&L or data bundles uploaded. Maximum 200 revisions; no overwrite/delete, no main merge. Existing code/data sync unchanged except independent IDE sync step.

Owner update (no new installs, no additional data download):
```sh
STATE="$HOME/.ztrader-eventlab"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$STATE/notebook-sync/tools/sync_notebooks.py"
APP="$STATE/notebook-sync/current/event_lab_v1"
"$PY" "$APP/accept_v33.py"
```
Dashboard Strategy IDE tab: select an example, edit source and params, run, save/publish. Mac acceptance checks six actual backtests against independently obtained hashed archives and GitHub revisions; separate model and Paper evidence. The background sync uses existing gh authentication. Existing daily audit reads the IDE status. If dashboard still old, allow managed runtime to align then rerun acceptance.

IBKR Paper: already installed ib_async. Log in to IBKR TWS/Gateway in Paper mode, allow socket API with Read Only; in Strategy IDE choose paper port and supply the actual paper account ID from IBKR portal for transient comparison. No account ID stored, no orders. Paper mode is owner-attested; ID match is real API evidence, not independent broker proof of account classification. No paid quotes are enabled.

Coding Copilot: use approved already running loopback endpoint and exact model ID (no placeholders submitted). Owner confirms route, click actual coding challenge, then generate proposal. If all ports refused, no model server is listening. Do not bypass separate RAVEN memory gate; no automatic server launch. A valid challenge verifies actual API response + semantic test, not cryptographic model identity.

No fresh prospective OOS qualification, no automated live trades and no Z-QCC changes.
