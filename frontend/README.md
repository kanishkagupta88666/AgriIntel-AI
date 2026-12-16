# AgriIntel React product

The Python adapter serves the compiled Vite application and same-origin JSON at **http://127.0.0.1:3000/**. The browser connects to the machine running Python. No public deployment, Slack send, language model key or activation is required for the interactive sample.

## Start from a clean checkout of feat/react-product

Use the existing Product Python 3.11+ environment with project dependencies and Node 22.12+ or 24. From the repository root, with that Python environment active, run

```sh
npm --prefix frontend ci
npm --prefix frontend run build
python -m frontend.server --sample
```

Open http://127.0.0.1:3000/ and select a dealer, Investigate, a suggested question, Ask, then Send for decision review. The sample always labels its deterministic browser-test response. The dashboard queries actual metric functions over an invented warehouse. The fixed response demonstrates presentation only. Confirming a decision records a simulation. Close the server with Ctrl+C.

**Protect a dirty Mac checkout.** From the existing Mac Product repository, the following alternative prepares a separate export of committed files without switching branches, creating worktrees or touching the four modified screenshots. Keep the export while using its local ledger. Choose a different empty path if the destination already exists.

```sh
cd ~/Projects/AgriIntel-Product
git fetch origin feat/react-product
PY="$PWD/.venv/bin/python"
UI="$HOME/Projects/AgriIntel-React-review"
mkdir "$UI" && git archive FETCH_HEAD | tar -x -C "$UI" && (
  cd "$UI" &&
  npm --prefix frontend ci &&
  npm --prefix frontend run build &&
  "$PY" -m frontend.server --sample
)
```

Use the existing Product interpreter path if it differs. The export has no Git metadata. Make future edits on the feature branch after reconciling local work. Leave screenshots 03, 04, 05 and 12 and the shutdown backups intact.

## Data modes

- **Sample** creates the small existing browser fixture only if absent under ignored `logs/react-product/browser-sample`. Its SQLite records persist in `logs/react-product/sample.sqlite`. It never writes the shared Gold pointer. The dashboard build is fixture-build-001. The review HTML distributed with this checkpoint is read-only, limited to a fixed cutoff with precomputed filter combinations, a saved conversation and an example proposal. It has no Python process.
- **Published observations** use `python -m frontend.server --root /absolute/path/to/publication`. This requires the matching Gold warehouse. Keep AGRIINTEL_INVESTIGATE_ENTRY unset. C7 is discovered from agents.workflow only if installed. Operational writes use that root's ops/ops.sqlite. The service has no authentication and is intended for local single-user simulation only.
- **Approved candidate** requires the [independent closure instructions at d25be7d](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/d25be7d/docs/sessions/2026-12-16_independent-ml-closure.md). Use the already verified isolated preview R and reviewed Data checkout D from that report. The preview contains its own gold/active.json copied from preview_pointer.json, symlink to the seed-42 v2 warehouse, copies of models and marts, and verified marts-3a0ed2a85d-3dbd6594. Never point this command at the shared v1a.2 root or copy the preview pointer into it. From the Product checkout run
  ```sh
  python -m frontend.server --root "${R:?isolated preview required}" --data-repo "${D:?reviewed Data checkout required}"
  ```
  The adapter checks the pinned Data checkout, candidate inventory, warehouse hash and pointer before starting its read-only subprocess. It performs no training, dataset generation, publication or mart build. Keep R intact while serving. Preserve its separate ops ledger before discarding a temporary review. An approved ML release alone does not authorize dealer contact, automated execution or production use.

The React reporting window filters historical observations. Inventory and candidate services retain the labelled snapshot cutoff. Clear dealer scope for territory-level demand. For a dealer forecast comparison use three completed months ending at the cutoff. Gross pipeline, observed gap, provisional expected-shortfall ordering and projected USD shortfall have distinct meanings. Conditional or edited proposals cannot be approved without verified feasibility. Human review remains mandatory.

## Verification

```sh
python -m pytest frontend/test_product.py -q
python -m pytest tests/ui tests/services tests/contracts -q -rs
```

Install no extra browser if one already exists. Set PLAYWRIGHT_CHROMIUM_EXECUTABLE to its path when needed. Set PRODUCT_CAPTURES to an empty destination for fresh screenshots. Default tests write no tracked screenshots. The [source register](COMPONENTS.md), [architecture decision](../docs/adr/0004-react-product.md) and [session evidence](../docs/sessions/2026-12-16_codex_feat-react-product.md) record design and limitations. Streamlit remains available via `python -m streamlit run app.py`.
