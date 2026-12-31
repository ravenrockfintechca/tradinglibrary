# V2.9 — managed dashboard, research radars and certification audit
Scope: research only; Z-QCC, existing V1/data/shadow jobs and GitHub main untouched. No broker orders, paid service or automatic alpha promotion.

## Install once on the Mac
Use the previously installed verified release helper:
```sh
STATE="$HOME/.ztrader-eventlab"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$STATE/notebook-sync/tools/sync_notebooks.py"
APP="$STATE/notebook-sync/current/event_lab_v1"
"$PY" "$APP/schedule_v29.py" --install
"$PY" "$APP/sync_notebooks.py" --install-dashboard-launcher --dashboard
```
The managed child follows verified current releases and restarts itself. Old manually started instances are not killed. Open the desktop shortcut or the actual endpoint registry, not an old bookmarked port. If the old server owns the old tab, close the tab; the new service has its own port. Accept with `"$PY" "$APP/accept_dashboard_v29.py"`. Model discovery does not prove inference. With the exact discovered model ID and explicit owner confirmation, rerun with `--confirm-local-model --model-url http://127.0.0.1:11434/v1 --model EXACT_ID`. Qwen3 can be a different self-hosted loopback port; no cloud fallback. Daily QSI writing remains the existing daily research automation; existing V1 sync consumes QSI branch. Newest QSI items appear in the catalog, research-only, not automatically executable strategies.

## Frozen history recovery
Use the private delivery bundles ZEL_V29_BLS_217_frozen.zip and ZEL_V29_macro_7_frozen.zip. Import each with `macro_bridge_v29.py --import-bundle PATH --repair-existing`. Every member matches the historical byte pins before any install; prior mismatched data is quarantined. The bundles are **not** data vendors or a redistribution feed. Run `integrity_v28.py` without download to audit. Only if 245/245 macro and 33/33 options pass, use `integrity_v28.py --replay NEW_EMPTY_DIRECTORY`. The 21 files missing here are 15 BOJ vintage mismatches and 6 FRED downloads unavailable. Mac may hold some exact originals. Export matching non-BLS inputs only with `macro_bridge_v29.py --export-non-bls NEW_ZIP` and share privately for complementary recovery; no keys. Never replace a frozen vintage with current data. If exact inputs are lost, a separately preregistered and versioned replay using alternative sources is required, not historical certification.

## Research radars
Daily at 09:50 local Mac time plus RunAtLoad: SEC filings for 12 pilot large-cap issuers; DeFiLlama chains, protocols, stablecoins, DEX volume and fees. HTTP responses archived by SHA256 locally, top tables use provider aggregates, not independently verified RPC data. Partial/failure status explicit. No ranking by expected return, no real-time consolidated market data, no broad stock price or fundamentals screener yet. No wallets or trading keys.
```sh
"$PY" "$APP/radar_v29.py"
```

## Certification and quotes
V29 audits the unchanged V26 frozen hash chain, tracks raw completed shadow PnL separately from clipped 20/40/60 date screens, unresolved, missing and no-entry. No automatically certified alpha. The protocol begins 2027-01-01 JST. V29 quote adapter requires an **existing** verified real-time Tradier account entitlement, local token file mode 0600, owner-attested V29 + V28 configs matching the frozen protocol hash. No configuration created automatically. Polling only for already registered shadow decisions near their frozen entry/exit, requires exact timestamp evidence; can fail to observe exact close. Polling is not full tick capture or independent NBBO verification. It will not accept indicative/delayed quotes or place an order. The calendar and decision feed still require verified production sources; no fabricated entries. V29 raw response witness retained locally but independent source/ledger attestation remains pending.
