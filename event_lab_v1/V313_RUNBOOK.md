# V3.1.3 runtime assurance / V3.2 broker and strategy editor preview
2026-12-31 owner-supplied evidence: Darwin 64/64 CHECKED (zero summary, zero failed), macro 245/245, archive 33/33, rows 32/32; code b73b60a824c03f1bd17edfb467c7db7ddead3c01; data 6c22916642bf3a8f32b23eae5923dd3cbb123617; manually forced HTTPS remote_auth PASS at 14:48:17Z. A terminal invocation does not certify launchd.
 
The existing notebook-sync agent now performs a forced private Git remote probe when launched by its exact launchd service, records background-status-v313.json separately from manual sync and exits nonzero on failing remote or the 64-row gate. An optional daily audit LaunchAgent (11:05 local time) reads local Dashboard and data sources, verifies daily QSI reference independently, reports coverage and model discovery. Does not alter existing jobs. Real calendar trigger evidence remains separate from a manual kickstart; authentication is checked, not bypassed. Audit paths are local.

Owner commands (one-time):
```sh
STATE="$HOME/.ztrader-eventlab"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$STATE/notebook-sync/tools/sync_notebooks.py"
APP="$STATE/notebook-sync/current/event_lab_v1"
"$PY" "$APP/schedule_audit_v313.py" --install
launchctl kickstart "gui/$(id -u)/ai.ztrader.eventlab.notebook-sync"
"$PY" "$APP/audit_runtime_v313.py" --wait 900
```
If a previous run is still executing wait for it to finish rather than using kickstart -k. If the helper was previously out of date it is copied by the first command. The source checkout is not edited. No credentials are stored in this repo.

Dashboard GitHub status tab: IBKR read-only probe, fixed paper ports 7497/4002 (not proof of account type); optional dependency ib_async 3.x required, owner must already have an IBKR account and an authenticated app with API Read Only enabled. No order path, account credentials, account ID output, market-data purchase, or automatic login. Dependency not installed automatically. User approves installation locally if desired: pip install 'ib_async>=3,<4' in existing .venv312. Broker handshake is unverified until live owner test. Strategy JSON draft validates existing Params and uses existing verified row route, saves immutable research preset and recomputes historical filters only; does not execute new Python, optimize on holdout or claim certified alpha.

Copilot discovery never starts or downloads any model. For a known owner-approved currently running endpoint, audit --model-url URL --model ID --confirm-local-model checks actual Dashboard response. An API response alone does not prove model identity or internal routing. Historical archive integrity is distinct from live quotes and ongoing macro series. No new paid services, no QCC changes.
