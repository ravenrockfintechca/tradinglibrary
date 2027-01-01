# V3.0 Multi-Asset Alpha Intelligence
Research only. Z-QCC and existing V1/V29 schedules frozen; no orders, vendor subscription, or model fallback. Main unchanged.
## Owner Mac
```sh
STATE="$HOME/.ztrader-eventlab"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$STATE/notebook-sync/tools/sync_notebooks.py"
APP="$STATE/notebook-sync/current/event_lab_v1"
"$PY" "$APP/schedule_v30.py" --install
"$PY" "$APP/sync_notebooks.py" --dashboard
"$PY" "$APP/accept_v30.py"
```
V29 supervisor follows verified current release; open the desktop shortcut instead of an old port. Acceptance checks the V30 APIs plus all 64 historical strategy endpoints and model discovery. To test inference use --confirm-local-model --model-url http://127.0.0.1:11434/v1 --model EXACT_DISCOVERED_ID. Mac V29 sync and installation confirmed in owner logs, not HTTP inference.
## Exact macro restoration
Owner log has 26/245, including every one of the 21 executor-missing original BOJ/FRED files. The executor has 224/245. Files themselves have not been transferred; cannot claim union verified. Prior bundles were not present in Mac Downloads. One command audits known local raw paths, imports either bundle if found in Downloads/Desktop, and attempts pinned source downloads before replay:
```sh
"$PY" "$APP/recover_v30.py" --download --replay "$STATE/replay-v30-$(date +%Y%m%d-%H%M%S)"
```
Replay is gated on 33/33 option and 245/245 exact macro files. If BLS source inaccessible, download prior two private bundles once (or use another authorized local copy); script automatically finds them. No silent substitutions. To permit research executor replay, share ONLY the exact local non-BLS files via
```sh
"$PY" "$APP/macro_bridge_v29.py" --export-non-bls "$HOME/Desktop/ZEL_macro_mac_exact.zip"
```
No credentials or arbitrary home files included. A replay that runs but fails original byte / PnL reconciliation is not accepted. State remains separate, no original row overwrite.
## Daily research
V30 dedicated job 10:05 Mac local time and RunAtLoad. SEC current exchange mapping + latest three available completed daily master indexes; no thousands of individual requests. Search/paginate full mapped list. No survivorship-free historical universe, security type or valuation score. Existing V29 DeFiLlama job remains 09:50. V30 Ethereum public RPC one finalized ETH block with receipts for >=100 ETH external transfers plus USDC/USDT Transfer logs over 32 finalized blocks, BTC recent block stats, Binance BTC/ETH/SOL funding, OKX BTC swap liquidation snapshot. Data sampled, not whole network/day, not entity-attributed exchange flows. No position size in USD inferred from contract counts. Raw responses content-addressed on disk, unique scan snapshots and latest pointer. No access key needed for tested endpoints. No claim continuous complete liquidation coverage. Providers may restrict by geography, time, or rate; status fails closed. No automatic endpoint circumvention.
## Funding research
Fixed 40-day rule; last 20 days chronological holdout, no tuning. Regular settlement +/-1s raw timestamp assigned to scheduled slot, entry delayed 1h, exit delayed 1h after next settlement, prior funding threshold 1bp, equal BTC spot long and perpetual short, 5bp per-leg/side assumed commission, candle-open proxy. No orderbook fills, margin funding or impact; negative result not certified. Daily scan computes rolling research result, not independent prospective validation. V30 unified certification view reports missing gates and preserves V26 options ledger, never auto-certifies.
