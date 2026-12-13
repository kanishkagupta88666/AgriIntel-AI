# Dependency strategy
Status: **proposed in P0.1 (2026-12-13). Nothing was installed or upgraded.** Owner: integration lead; agents request additions instead of editing manifests.

## What exists
| Branch | Manifest | Pins | Installed in `.venv` |
|---|---|---|---|
| `feat/data-engineering` | `requirements.txt` | numpy 2.4.6, pandas 3.1.1, pyarrow 26.0.1, pytest 9.2.0 | Matches |
| `feat/ml-validation` | `validation/requirements.txt` | Same four pins | Matches |
| `feat/agentic-rag` | `requirements.txt` | pypdf 5.9.0 | Matches; no pytest or pandas (tests use `unittest`) |
| `main` | None | None | No `.venv` |

All three environments use Python 3.11.15 on macOS arm64. The imports in the code match the declared packages.

- **The conflict is in the file, not the versions.** Data and RAG each added a different `requirements.txt`, so Git reports an add/add conflict. The package sets don't overlap, so the answer is their union, not a choice between them.
- **Missing:** every library for the warehouse, ML, retrieval, MCP, agents and UI.

## Proposed manifest
| File | Contents |
|---|---|
| `requirements.txt` | Direct runtime dependencies, exact pins |
| `requirements-dev.txt` | `-r requirements.txt` plus pytest |
| `requirements.lock` | Full resolution from `uv pip compile`, used for installs and CI |

`validation/requirements.txt` is retired at integration, since its pins are in the shared set.

## Candidate versions
Resolved together on 2026-12-13 with `uv pip compile` (Python 3.11, macOS arm64, wheels only): 142 packages, no conflict, existing pins unchanged. **This proves the versions are mutually compatible on paper. They have not been installed or imported.**

| Area | Packages | Owner |
|---|---|---|
| Data (existing) | numpy 2.4.6, pandas 3.1.1, pyarrow 26.0.1 | Agent 1 |
| Warehouse | duckdb 2.0.1 | Agent 1 |
| ML | scikit-learn 1.9.1, xgboost 3.2.0, shap 0.51.0, scipy 1.17.1 | Agent 1 |
| Documents (existing) | pypdf 5.9.0 | Agent 2 |
| Retrieval | sentence-transformers 6.3.0 (brings torch 2.11.0), rank-bm25 0.2.2 | Agent 2 |
| MCP and agents | fastmcp 4.2.9, langgraph 1.3.3, pydantic 2.14.4 | Agent 2 |
| Runtime LLM | google-genai 3.9.0 | Agent 2 |
| UI | streamlit 1.68.0, plotly 7.2.0 | Agent 3 |
| Configuration | python-dotenv 1.2.4 | Shared |
| Development only | pytest 9.2.0 | All |

Left out on purpose:
- **FAISS:** exact NumPy cosine gives the same results for a few thousand chunks.
- **LightGBM:** README v2.0 names XGBoost; `docs/ml/ML_METHODOLOGY.md` section 3 must change to match.
- **langchain-mcp-adapters:** the FastMCP client is enough.
- **APScheduler:** add at P0.7.

## Platform requirements
- **XGBoost needs `libomp`, which is not installed on this Mac.** The macOS wheel links to `/opt/homebrew/opt/libomp/lib` (checked in the wheel itself). Fix: `brew install libomp`, which needs the project lead's approval because it's a system-level install. Fallback: scikit-learn `HistGradientBoostingClassifier`, labelled as such.
- **The BGE model** downloads from Hugging Face on first use. Cache it before the demo.

## Install check to run when approved
Build one environment from the lock file, import every direct dependency, fit a 10-row XGBoost model, embed one sentence and run the three existing test suites. Launch the agents only after that passes.
