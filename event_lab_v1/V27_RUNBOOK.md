# V2.7: archived results + prospective shadow intake

Research-only; no brokerage, no trading, no paid fallback, no Z-QCC changes.
Existing sync/launcher, V1 sync and data jobs remain unchanged. Dashboard now displays 32 verified V23–25 row snapshots and 32 checked V17–22 archived **aggregate** reports. Archive-only views accept exactly the default parameters; no reconstructed trade rows or equity curve. Historical 2023–25 results were previously examined, 2025 chain ends early, not fresh prospective validation. If local row files exist, existing verification rules apply; an unpinned/mismatched local table is not checked.

## Mac verification
Close the old Dashboard server (its own terminal only, Ctrl-C), not Jupyter or the data sync. Start the existing Desktop Dashboard launcher, which fetches the research branch and serves the staged, verified release. In a new Terminal:
```bash
APP="$HOME/.ztrader-eventlab/notebook-sync/current/event_lab_v1"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$APP/accept_dashboard_v27.py"
```
If the dashboard selected a different port, supply its exact displayed URL with --dashboard-url. This checks live HTTP all 64 strategies and discovers real loopback models. If the owner verifies the reported model ID is locally hosted, rerun with --model 'EXACT_ID' --confirm-local-model (and --model-url if nondefault). This performs the frozen evidence challenge and real Dashboard Copilot request. HTTP success does not prove local inference routing or Safari visual; owner must confirm those. No automatic guess or paid fallback.

Optional dedicated one-minute shadow job, after review:
```bash
"$PY" "$APP/schedule_v27.py" --install
launchctl print "gui/$(id -u)/ai.ztrader.eventlab.shadow-v27"
```
No other job is modified. Tokenless local capture interface is filesystem only; inbox is owner-controlled. Do not expose it to remote or untrusted writers.

## V27 intake
State/shadow_v27/inbox/*.json, each with type,event_id,protocol_sha256. REGISTER requires family,event_utc,entry_utc,exit_utc,source_status=OWNER_VALIDATED_CALENDAR; owner must validate noncollision date and actual exchange sessions (entry next session and exit third session after entry), not inferred weekdays. DECISION requires ticker,decision,contracts,asof_utc,source_status=OWNER_VALIDATED_FROZEN_SELECTOR; upstream must reproduce frozen V24/V25 DEPTH E1_H3 exact selection. ENTRY requires ticker,quote,source_status=OWNER_VALIDATED_QUOTE_CAPTURE. Quote fields asof_utc,captured_utc,legs (exact long then short contract_id,bid,ask,bid_size,ask_size); capture and seal within 15 minutes of registered close. SETTLEMENT requires ticker,entry,exit,source_status=OWNER_VALIDATED_QUOTE_CAPTURE, matching sealed entry. Uses frozen V23 quote crossing, $0.65 fees plus adverse depth stress. Missing/invalid quotes block, not fabricate a fill. Already-applied exact input skips; conflict blocks. Separate ledger lock preserved. File tags are owner attestations, not certified data provenance; no upstream live collector/frozen selector executed by V27 yet. No independent trusted timestamp or calendar verification, no automated promotion. Incomplete dates block later screening. V26 clipped mean Hoeffding screen 20/40/60 closed dates per family, multiplicity adjusted, not raw expected PnL certification. The synthetic lifecycle test is mechanics-only.
```bash
"$PY" "$APP/shadow_v27.py"
```

## Archive restore
`restore_archive_v27.py` audits static pinned 2016–25 files, and with explicit --download restores only missing files, automatically and without API subscription. Does not overwrite mismatched files. Source snapshot is a public research mirror, not certified exchange data; check licensing for deployment. No new daily historical chain guaranteed. Separately restore exact V17/V18 macro input snapshots and verify their provenance before rerunning V17–22. Do not replace original macro vintages with current revisions. Existing historical aggregate evidence is not a substitute for raw data.
