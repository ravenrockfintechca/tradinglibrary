# V2.5 | Event-Conditional Alpha Surface and Notebook release sync
No Z-QCC write, no new servers/data subscriptions, no data ingest/schedule changes. Reuse V24 verified EOD historical path panel, 178 restricted candidates, 151 2019–25 OOS opportunities. Never use same-close decisions to assume fills. V24 cohort selection bias remains; 2023–25 repeatedly examined, no new prospective holdout. V25 four fixed timing actions E1H2/E1H3/E1H5/E2H3, annual frozen event-family shrinkage to structure CE with fixed weight n/(n+10), min 15 pooled/8 family dates. No-entry counted as zero and missing exit counted as debit loss stress, not actual loss bound. Sparse unavailable action windows can cause no-entry, notably Calendar H5. Adaptive exit is one-step incremental CE not globally optimal DP. Conditional survival is first nonpositive liquidation mark after positive H1, observed ages/censoring, not a proven economic alpha half-life. Latency paired E2H3–E1H3 on both valid contracts' quotes, clustered by date; disappearing entries excluded from paired diagnostic and counted separately in strategy results. 2,000 seeded date-cluster bootstrap draws, descriptive CIs, strict gate local CI with four-action Bonferroni correction; does not establish independence across dates or adjust all past research trials. No promotion, no live order.
Reproduce only after final verified data staging:
```bash
.venv312/bin/python qualify_v25.py --state "$HOME/.ztrader-eventlab"
.venv312/bin/python validate_v25.py --state "$HOME/.ztrader-eventlab"
```
V25 uses V24 paths.csv/opportunities.csv/replay.json without download. Snapshot has derived reports and selections, not raw inputs. Notebook 20 includes surface, survival, latency; Notebook 17 uses version-aware fallback to pinned snapshots for V23/24/25. Missing other versions require local staged data. V24 owner's Darwin log: 121 tests, callbacks PASS, evidence CHECKED, 43 debit trades USD 1858.2252. Browser actual rendering and real local model not tested in supplied log.

## One-time installation on Mac
Safe fast-forward of current branch if appropriate; if dirty tracked/branch mismatch, fetch and obtain only the pinned bootstrap script with git show, DO NOT reset or alter existing notebooks.
```bash
cd "$HOME/z-event-lab"
git fetch origin research/event-lab-v1-2026-12-30
mkdir -p "$HOME/.ztrader-eventlab/notebook-sync/tools"
git show FETCH_HEAD:event_lab_v1/sync_notebooks.py > "$HOME/.ztrader-eventlab/notebook-sync/tools/sync_notebooks.py"
"$HOME/z-event-lab/event_lab_v1/.venv312/bin/python" "$HOME/.ztrader-eventlab/notebook-sync/tools/sync_notebooks.py" --install
```
The bootstrap pins origin and lower commit floor, fetches the exact branch to an isolated ref, verifies fast-forward ancestry and archived snapshot hashes, exports ONLY event_lab_v1 to per-release directories, then atomically advances current symlink. No merge, reset, stash, prune, source tree edit, package/data download or live code execution in scheduled sync. Drift creates a fresh release rather than erasing edits; old releases retained. One separate LaunchAgent 09:40/10:40 local time, RunAtLoad, no existing QSI/data jobs touched. If GitHub authentication unavailable under launchd, status BLOCKED; no change to last release. No source update midrunning kernel. To view latest after background fetch, open a new Lab session via:
```bash
"$HOME/z-event-lab/event_lab_v1/.venv312/bin/python" "$HOME/.ztrader-eventlab/notebook-sync/tools/sync_notebooks.py" --open
```
Dedicated localhost port 8892 (may select next free port if occupied); existing Jupyter sessions not killed. Kernel is existing z-event-lab-312. Release SHA shown in cockpit. Preserve edited releases and user source tree; save durable custom notebooks elsewhere. Rerun launcher after new releases. Verify launchctl print gui/$(id -u)/ai.ztrader.eventlab.notebook-sync and status.json. Cloud cannot install Mac agent, so actual Mac scheduled run remains pending.
## Copilot local proof
```bash
cd "$HOME/.ztrader-eventlab/notebook-sync/current/event_lab_v1"
"$HOME/z-event-lab/event_lab_v1/.venv312/bin/python" accept_copilot_v25.py
```
Discovery only on default loopback Ollama, or pass actual --model-url. Then explicitly pass real model ID and --confirm-local-model. Challenge validates exact trades, pnl, SHA256, qualification. No model download, no paid fallback. Owner must verify RAVEN service config routes to own model; loopback response alone cannot establish that. 
