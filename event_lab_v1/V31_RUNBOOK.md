# V3.1 PIT & multi-chain, frozen row recovery
Z-QCC and main unchanged; research branch and existing jobs only. No orders, vendor subscription, cloud model fallback or model downloads.
## Verified owner state
Owner Mac V3.0 log: Darwin LIVE_HTTP_PASS; release bca427dc417495da294c0a0f0d1cb2975459e430; SYNCED, 32 checked rows +32 archived reports, zero failed. The macro ZIP was exported correctly; duplicate export refused overwrite. Model /models 503 (local service unavailable), not inference acceptance. Executor received owner exact ZIP, verified 245/245 macro and 33/33 option archives.
## Mac upgrade
```sh
STATE="$HOME/.ztrader-eventlab"
PY="$HOME/z-event-lab/event_lab_v1/.venv312/bin/python"
"$PY" "$STATE/notebook-sync/tools/sync_notebooks.py"
APP="$STATE/notebook-sync/current/event_lab_v1"
"$PY" "$APP/schedule_v31.py" --install
"$PY" "$APP/sync_notebooks.py" --dashboard
```
Copy the delivered exact 219 file bundle into Downloads, explicitly import (not automatically search unknown paths):
```sh
"$PY" "$APP/macro_bridge_v29.py" --import-bundle "$HOME/Downloads/ZEL_V31_MAC_219_exact.zip" --repair-existing
"$PY" "$APP/recover_v30.py"
```
Once downloaded, the separately delivered row bundle (if qualified) can be imported without re-running expensive historical computation on Mac:
```sh
"$PY" "$APP/row_bundle_v31.py" --import-bundle "$HOME/Downloads/ZEL_V31_ROW_32_exact.zip"
"$PY" "$APP/accept_v31.py" --require-rows
```
Row bundle requires all exact prior published hashes and all 32 reconciled metrics. It fails on existing conflicting row files rather than overriding them; owner must review. Alternatively run recover_v30.py --replay with fresh output directory (does not change original rows). 2019–25 Walk Forward, 2023–25 reused temporal holdout is not new prospective holdout. Historical option snapshot entry/exit reconstruction is not exchange tick-level tape or proof of real executions.
## Model
```sh
"$PY" "$APP/model_probe_v31.py"
```
Read-only discovery on fixed loopback 11434/1234/8000/8080; no starts, pulls or request to remote. If Ollama is already installed and owner wants to start existing service, run ollama serve in a separate terminal, then repeat discovery; no new model download. If existing RAVEN is on other host use its already authorized loopback tunnel/approved endpoint, not guess credentials. Confirm exact local model and owner resource qualification before inference:
```sh
"$PY" "$APP/accept_v31.py" --require-rows --model-url http://127.0.0.1:11434/v1 --model EXACT_DISCOVERED_ID --confirm-local-model
```
The server must speak OpenAI-compatible API; discovery is not inference, valid response not proof provider is self-hosted unless owner verified route. RAVEN resource/load gate not changed or bypassed.
## Fundamentals
SEC current exchange mapping, annual US GAAP USD tags, same period end, filed strictly before cutoff calendar date (conservative). Raw source SHA, accession, annual revenue growth, net margin, CFO/assets, equal-weight clipped score. Current listed securities only; no historical universe, IFRS coverage, exact acceptance time, intraday execution, sector normalization, valuation or price ranking. SQLite incremental bounded 64 requests daily 10:20; prioritize never queried + recent filings and oldest refreshed. Official SEC bulk archives would accelerate full historical ingestion, not downloaded due size. 1 GB free disk gate; no raw deletion. Optional fixed historical pilot uses 16 predetermined present-day large cap names, adjusted close unofficial public Yahoo route sampled once, 10bp per side and Jan-next-Jan close proxy. 2024 reference and 2025 chronological holdout, no tuning, survivors and one year holdout not independent prospective qualification. No daily bulk price calls, no claim official execution quotes.
## Multi-chain
Every 15 minutes sample last 32 finalized blocks on ETH/Base/Arbitrum/Optimism/Polygon native Circle USDC; validate chain ID, token decimals, boundary hash, log identity; separate transfers/mint/burn/self, > =1m token threshold, user supplied watchlist file chains_v31/watchlist.json mapping exact chain names to address arrays. Different time intervals across networks; not full-day coverage or attributed exchange netflows. Official Arbitrum/OP public RPC selected after initial other provider failures. Rate-limited endpoints block transparently. All transfer identities public chain data, no wallet identity inference. Raw hashes local, 1GB free storage gate. 
