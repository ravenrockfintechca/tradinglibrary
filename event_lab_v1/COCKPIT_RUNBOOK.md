# Z Event Lab — Research Terminal v1.0

Native JupyterLab widgets in existing Python 3.12 environment. One additional free dependency (ipywidgets, which installs jupyterlab_widgets), no extra service/VM/subscription. No Z-QCC access, data scheduling change, market-data download, brokerage, or automatic code execution. Research only.

## Install on Mac (existing event_lab_v1)
Update only the research branch after checking the local worktree (do not merge main or reset local changes). The additive files are cockpit_core.py, cockpit_copilot.py, cockpit_ui.py, requirements-cockpit.txt, COCKPIT_RUNBOOK.md, COCKPIT_EVIDENCE.json, tests/test_cockpit.py, notebooks/17_research_terminal.ipynb. If you already have the research branch checked out and clean, fetch its current ref then fast-forward. If not, stage the named files from the research branch and copy only missing files after review; never overwrite local edited files. On the Mac:

```bash
cd ~/z-event-lab/event_lab_v1
.venv312/bin/python -m pip install -r requirements-cockpit.txt
.venv312/bin/python -m unittest discover -s tests -q
.venv312/bin/jupyter-lab notebooks
```

Open 17_research_terminal.ipynb; use kernel z-event-lab-312, Run All. If the server and kernel use separate virtualenvs, install jupyterlab_widgets in the server environment too. Existing authenticated local Jupyter service only; do not expose to the internet. ENV EVENTLAB_STATE optionally points to the existing local state directory (default ~/.ztrader-eventlab).

## Tabs
1. Strategy terminal: 32 registered historical modes V1.7–V2.2 (including abstention modes), asset/event/date selectors, extra fee per leg per side, min IV gap (percentage points) and signal spread friction (percent, V2.2). Default V2.2 Robust Debit. Real historical selections re-read every run, fees scenario adjusted, month P&L incl selected trades, table, risk metrics. Saved local presets contain strategy/params/metrics/source digests and can be reloaded. The existing archive has only 2016–2025 option data. Filters are post-selection exploratory views, NOT new model fitting or unexamined samples. Existing DTE/strike rules locked; available V17 hold variants 1/3/5 are pre-replayed. User cannot modify arbitrary contract selection, fit parameters, or exit schedule here without a new approved replay adapter. Legacy V17–19 CSVs contain only completed trades; unresolved audit needs original reports.
2. Compare: same filter set across selected modes (invalid parameters are flagged per mode). Results not a real portfolio or independent test of multiple models.
3. Daily strategy library: read local catalog.json refreshed by existing V1 scheduled sync. No new LaunchAgent. Search by title/ID/mechanism/tags/verification; source preview uses pinned Git object from existing mirror.git, only declared bounded source paths, read-only. QSI records without code remain research entries, never auto-executed. Local cache absence/staleness displayed. Current remote QSI scope verified QSI-056..335, 280 entries plus 5 legacy; earlier IDs not verified.
4. Evidence and replay: inspect V12–V22 raw reports and verify current files against committed V21/V22 output digests. Legacy unpinned remains REVIEW_REQUIRED. Exact allowlist V20, V21, V22 statistics runner: explicit click starts the existing offline script, no shell, uses current state and existing lock. V22 reruns qualify only, not raw archive replay. Poll status manually. Re-run may produce a new/unpinned digest; do not silently update approved evidence. No auto-execution.
5. Copilot: deterministic evidence retrieval always works with available historical data, even no model. Gives actual cashflow metrics, group breakdown, Greeks (where available), SHA256, catalog matches and missing evidence. This is a research verifier, not a full question-answering LLM. Optional local model provides explanation only. Model text is not executed or used to change parameters, saved evidence or qualification.

## Own model / RAVEN
Existing GitHub resources checked: tradinglibrary, ravenrock-stack, ravengpt/ravengpt2, ztrader-agent-recovery. The available ravengpt README describes Chat SDK supporting external model providers; this does not establish the live RAVEN/Qwen3 endpoint or free/local inference route. No existing live endpoint verified; never guess a production API. If an existing owner-operated model service exposes OpenAI-compatible API, configure `EVENTLAB_COPILOT_URL=http://127.0.0.1:PORT/v1` or set the text field (Ollama-compatible 11434 is the suggested default, not an observed service). A remote self-owned service can be used only through the user's existing authenticated loopback tunnel; do not auto-open a tunnel. Click model check (GET /models), select a verified local model, then explicitly call. Optional token via EVENTLAB_COPILOT_TOKEN environment variable, never recorded in notebook or preset. Refuse non-loopback, redirects, proxy, obvious :cloud IDs, arbitrary tool calls. The UI cannot establish whether a loopback service internally forwards to paid providers; owner must check its existing routing configuration. If no model available, keep deterministic evidence mode. No commercial API fallback.

## Extension workflow
Add registry entry in cockpit_core.py only after an approved research output schema, exact strategy ID, source paths, quote semantics and test exist. For a new version: registered static adapter -> unit tests -> actual-data evidence -> research branch -> Mac fast-forward; no dynamic imports from QSI or Git. Use existing notebooks for full arbitrary strategy research. Tests/replay remain separated from deployment and live trading.

## References
ipywidgets https://ipywidgets.readthedocs.io/en/latest/user_install.html ; Voilà https://github.com/voila-dashboards/voila (optional future standalone rendering, not installed); marimo https://docs.marimo.io/ (would migrate notebook workflow, not selected); Ollama OpenAI-compatible API https://docs.ollama.com/api/openai-chat-completions . No paid service added.
