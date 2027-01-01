# V3.3.1 Frozen macro data and acceptance hotfix
Owner Mac evidence 2027-01-01 JST: two runs on 6006a04e returned six matching IDE historical development/test results, 64 registry rows, three synced private strategy revisions, HTTPS remote auth PASS, but macro coverage 244/245 and cached data acceptance PASS. The exact mismatching file is not identifiable from the posted summary alone.

## Fix
- Freeze exact macro bytes in `~/.ztrader-eventlab/macro-vintage-v331` with independent copies. Live refresh keeps using its existing raw paths.
- Restore original 219-file and row bundles only as needed using the existing private data commit. The remaining exact 26-file supplement is published on private branch `data/event-lab-macro-supplement-v331-2027-01-01`, commit `7dc41457a7647fe6be88170415ff0b244fbdaa07`. Whole ZIP, chunk lengths, commit, and per-file hashes are checked. No manual download.
- A current 245/245 macro plus 33/33 archive plus 32/32 reconciled gate, matching release and fingerprint, is mandatory for the 64-strategy acceptance. Never elevate a stale PASS.
- Original pinned data commit, private IDE branch, live jobs, and Z-QCC are unchanged. No broker orders, quote subscription or model startup.

## Owner Mac
Use existing installed notebook sync helper (no need to reinstall), then run the new version of accept_v33.py from current:
```bash
STATE="$HOME/.ztrader-eventlab"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$STATE/notebook-sync/tools/sync_notebooks.py"
APP="$STATE/notebook-sync/current/event_lab_v1"
"$PY" "$APP/accept_v33.py"
```
If the first run is the old helper, the helper self-updates; repeat sync once if needed for the expanded diagnostic fields. Successful inputs require VERIFIED 245/245, archive 33/33, rows 32/32 and a new 64/64 gate with 0 summary, 0 failed. Inspect macro_problems/recovery_macro_problems when blocked. A Dashboard release mismatch means wait for its existing supervisor and run acceptance again. Broker and coding Copilot are independently pending until actual API probes; no end-to-end pass is implied by a backtest pass.

## Validation
184 unit tests locally. Actual original 26-file ZIP matched every pinned file; test restored 25 seeded files plus one deliberately changed live fixture and verified live file unchanged and subsequent live refresh did not change frozen fingerprint. No Mac execution of this hotfix yet. No new market data, returns or strategy certification claimed.
