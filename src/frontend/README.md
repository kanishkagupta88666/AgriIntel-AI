# AgriIntel React product

## Connected Mac application

From `~/Projects/AgriIntel-Final-Demo` run `scripts/demo start` and open [the product](http://127.0.0.1:3000/). Use `scripts/demo prepare` before first use on an unprepared checkout or after changing the frontend. Use `scripts/demo health` and `scripts/demo stop` from a second terminal. The [Mac handover](../../docs/handover/FINAL_DEMO.md) lists the pinned checkouts, offline artifacts, simulation keys and approval workflow. [Integration evidence](../../docs/sessions/2026-12-17_codex_integrate-final-demo_application.md) covers the actual API, graphical controls and fresh disposable ledger.

The dashboard, embedded question panel and full workspace use one origin. The current tab holds conversations. Tool traces, decisions, measurements, feedback, briefings and notification history stay in the isolated root. Keep review credentials outside Vite, URLs and exports. Follow the sections below only for the earlier dashboard-only path or explicitly labelled interface sample.

The Python adapter serves the compiled Vite application and same-origin JSON at **http://127.0.0.1:3000/**. The browser connects to the machine running Python. No public deployment, Slack send, language model key or activation is required for the interactive sample.

## Open the approved v2 preview

The approved visual reference is `1062dbc`. On the Mac, use the current integration checkout and its separate reviewed runtime. The following paths refer to the local setup prepared for this checkpoint.

```sh
cd ~/Projects/AgriIntel-Product-Integration
npm --prefix src/frontend ci
npm --prefix src/frontend run build
PYTHONPATH=src .venv/bin/python -m frontend.server \
  --root "$PWD/logs/approved-v2-preview" \
  --data-repo "$PWD/../AgriIntel-Approved-Runtime"
```

The preview uses port 3000 and stores its simulated operations in `logs/approved-v2-preview/ops/ops.sqlite`. Use **Data health** for the cutoff, age, dataset, model IDs and mart. Risk and forecasts includes the price and financing scenario. Select a dealer for revenue and SHAP, or clear dealer scope for territory-family demand. Copilot is off by default for this preview. See the [optional pinned C7 adapter and private demonstration](../../deploy/README.md).

### Recreate the isolated preview root

From a checked-out integration tree, make a separate detached worktree at `5972952` (or the reviewed documentation-only successor `ac5770c`). Link its `.venv` to the existing Data interpreter and link the sealed package at `data/models/s42-v2-a3ef88e10f7e` inside that runtime. Point the following variables at the verified local files and an empty preview directory.

```sh
B=syn-interview-s42-v2.0-3a0ed2a85d
# D is the reviewed Data worktree, W the frozen warehouse, R a new preview root.
P="$D/data/models/s42-v2-a3ef88e10f7e"
mkdir -p "$R/gold/$B"
ln -s "$W" "$R/gold/$B/warehouse.duckdb"
cp -R "$P/models" "$P/marts" "$R/"
cp "$P/preview_pointer.json" "$R/gold/active.json"
(cd "$D" && AGRIINTEL_DATA_ROOT="$R" PYTHONPATH=src .venv/bin/python -m pipelines.gold.marts --root "$R")
PYTHONPATH=src .venv/bin/python -m frontend.server --root "$R" --data-repo "$D"
```

Use absolute paths. The mart command verifies and reuses the sealed copy. The server checks the runtime, candidate inventory, copies and pointer during startup. The browser's v2 test additionally compares the API to read-only DuckDB and the reviewed services.

## Start from a clean checkout of feat/react-product

Use the existing Product Python 3.11+ environment with project dependencies and Node 22.12+ or 24. From the repository root, with that Python environment active, run

```sh
npm --prefix src/frontend ci
npm --prefix src/frontend run build
PYTHONPATH=src python -m frontend.server --sample
```

Open http://127.0.0.1:3000/ and select a dealer, Investigate, a suggested question, Ask, then Send for decision review. The sample always labels its deterministic browser-test response. The dashboard queries actual metric functions over an invented warehouse. The fixed response demonstrates presentation only. Confirming a decision records a simulation. Close the server with Ctrl+C.

**Protect a dirty Mac checkout.** From the existing Mac Product repository, the following alternative prepares a separate export of committed files without switching branches, creating worktrees or touching the four modified screenshots. Keep the export while using its local ledger. Choose a different empty path if the destination already exists.

```sh
cd ~/Projects/AgriIntel-Product
git fetch origin feat/product-demo
PY="$PWD/.venv/bin/python"
UI="$HOME/Projects/AgriIntel-React-review"
mkdir "$UI" && git archive FETCH_HEAD | tar -x -C "$UI" && (
  cd "$UI" &&
  npm --prefix src/frontend ci &&
  npm --prefix src/frontend run build &&
  "$PY" -m frontend.server --sample
)
```

Use the existing Product interpreter path if it differs. The export has no Git metadata. Make future edits on the feature branch after reconciling local work. Leave screenshots 03, 04, 05 and 12 and the shutdown backups intact.

## Data modes

- **Sample** creates the small existing browser fixture only if absent under ignored `logs/react-product/browser-sample`. Its SQLite records persist in `logs/react-product/sample.sqlite`. It never writes the shared Gold pointer. The dashboard build is fixture-build-001. The review HTML distributed with this checkpoint is read-only, limited to a fixed cutoff with precomputed filter combinations, a saved conversation and an example proposal. It has no Python process.
- **Published observations** use `PYTHONPATH=src python -m frontend.server --root /absolute/path/to/publication`. This requires the matching Gold warehouse. Keep AGRIINTEL_INVESTIGATE_ENTRY unset. C7 is discovered from agents.workflow only if installed. Operational writes use that root's ops/ops.sqlite. The service has no authentication and is intended for local single-user simulation only.
- **Approved candidate** requires the [independent closure instructions at d25be7d](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/d25be7d/docs/sessions/2026-12-16_independent-ml-closure.md). Use the already verified isolated preview R and reviewed Data checkout D from that report. The preview contains its own gold/active.json copied from preview_pointer.json, symlink to the seed-42 v2 warehouse, copies of models and marts, and verified marts-3a0ed2a85d-3dbd6594. Never point this command at the shared v1a.2 root or copy the preview pointer into it. From the Product checkout run
  ```sh
  PYTHONPATH=src python -m frontend.server --root "${R:?isolated preview required}" --data-repo "${D:?reviewed Data checkout required}"
  ```
  The adapter checks the pinned Data checkout, candidate inventory, warehouse hash and pointer before starting its read-only subprocess. It performs no training, dataset generation, publication or mart build. Keep R intact while serving. Preserve its separate ops ledger before discarding a temporary review. An approved ML release alone does not authorize dealer contact, automated execution or production use.

The React reporting window filters historical observations. Inventory and candidate services retain the labelled snapshot cutoff. Clear dealer scope for territory-level demand. For a dealer forecast comparison use three completed months ending at the cutoff. Gross pipeline, observed gap, provisional expected-shortfall ordering and projected USD shortfall have distinct meanings. Conditional or edited proposals cannot be approved without verified feasibility. Human review remains mandatory.

## Chats, filters and decisions (feat/public-ui)

- **Conversations.** Each chat has its own server `conversation` token (see [chat contract](../../docs/architecture/CHAT_CONTRACT.md)). **New Chat** sits in the chat header of the floating chatbot and the full Copilot. The full Copilot adds a compact **Conversations** list to switch between chats. History is kept in this browser's `localStorage` (key `agri-conversations-v1`, at most 20 conversations, trimmed answer text, no charts, tickets or review keys) and is shared by the floating chatbot and the Copilot. New Chat and switching are disabled while an answer is pending. If the server returns a different token than the one sent (restart), the chat continues with a short notice and keeps the visible history. Code: `src/store.ts`, `useChat` in `src/chat.tsx`.
- **Recommendation card.** `src/recommendation.tsx` renders `recommendation.explanation` (why, evidence, projected benefit, feasibility, approvals, limitations). **Review recommendation** posts the ticket to `/api/submit` only when `reviewable` is not false and a `ticket` exists. Otherwise it is disabled with the blockers in words. After success a confirmation offers **Open Decision Center**. Without `explanation` the older compact layout and **Send for decision review** remain. The hosted `demo` mode deletes `ticket` from every `/api/ask` reply and rejects `/api/submit` with 403, so the button is present but permanently disabled there.
- **Apply Filters.** Dropdowns edit a local draft. **Apply Filters** makes one `/api/dashboard` request (older requests aborted, finished scopes cached for 5 minutes and up to 12 scopes, cache cleared after a decision). The line under the controls shows the applied scope and flags unapplied changes. The Copilot always sends the applied scope. The dealer list narrows by territory locally. Reset applies the defaults at once. Dealer links and search apply immediately because they are navigation, not edits.
- **Decision and Impact Center.** Sections Pending review, Decisions made and Outcomes. Buttons come from each item's `allowed_events`. `decision_mode: "sandbox"` hides the review key field and shows the practice-workspace note. Items from a server without the review fields fall back to `to_state` rules. Outcomes are labelled "Simulated outcome (entered by reviewer)" and projected impact "Projected".
- **Briefing status.** The Notifications dialog shows `briefing_status` (schedule, next run and last run in US Central, delivery result and detail, latest briefing) and "No briefing has run yet" when `last_run` is null.

## Verification

```sh
python -m pytest src/frontend/test_product.py -q
AGRIINTEL_TEST_PREVIEW="$R" AGRIINTEL_TEST_RUNTIME="$D" python -m pytest src/frontend/test_v2_preview.py -q -s
python -m pytest tests/ui tests/services tests/contracts -q -rs
```

Install no extra browser if one already exists. Set PLAYWRIGHT_CHROMIUM_EXECUTABLE to its path when needed. Set PRODUCT_CAPTURES to an empty destination for fresh screenshots. Default tests write no tracked screenshots. The [source register](COMPONENTS.md), [architecture decision](../../docs/architecture/adr/0004-react-product.md) and [session evidence](../../docs/sessions/2026-12-16_codex_feat-react-product.md) record design and limitations. Streamlit remains available via `python -m streamlit run src/app.py`.
