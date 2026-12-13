# Dependency strategy
Status: **adopted and verified 2026-12-13** ([ADR 0003](adr/0003-dependencies-and-runtime-llm.md)). Owner: integration lead; agents request additions instead of editing manifests.

## How the manifests were reconciled
The audit found two different root `requirements.txt` files: Data (numpy, pandas, pyarrow, pytest) and RAG (pypdf). ML had its own `validation/requirements.txt` with Data's four pins. No package had two versions, so the shared file is their union plus the audited candidates. The same file is now on `main`, Data and RAG, which removes the merge conflict. The ML copy is retired.

## Manifest
| File | Contents |
|---|---|
| `requirements.txt` | 17 direct runtime dependencies, exact pins |
| `requirements-dev.txt` | `-r requirements.txt` plus pytest |
| `requirements.lock` | Full resolution with hashes; used for every install |

There is no optional file yet, because nothing optional is needed.

```bash
/opt/homebrew/bin/python3.11 -m venv .venv
uv pip sync --python .venv/bin/python --require-hashes requirements.lock
```
To change a pin, edit `requirements.txt`, then run the command in the header of `requirements.lock`.

## Versions
The lock file holds 139 packages with hashes (Python 3.11, macOS arm64, wheels only). Existing Data, ML and RAG pins are unchanged.

| Area | Packages | Owner |
|---|---|---|
| Data (existing) | numpy 2.4.6, pandas 3.1.1, pyarrow 26.0.1 | Agent 1 |
| Warehouse | duckdb 2.0.1 | Agent 1 |
| ML | scikit-learn 1.9.1, xgboost 3.2.0, shap 0.51.0 (scipy arrives with scikit-learn) | Agent 1 |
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
- **XGBoost needs `libomp`:** `brew install libomp`. Installed here: 23.1.7.
- **The BGE model** downloads from Hugging Face on first use. Cache it before the demo.

## Verification (2026-12-13)
| Check | Result |
|---|---|
| Install from the lock file with hash checking | 52 s, 1.2 GB; `uv pip check` reports no conflict |
| Import all 17 runtime packages and pytest | Passed |
| XGBoost 3.2.0 on CPU: fit and predict, 60 rows | Passed, OpenMP enabled |
| SHAP on that model | Values add up to the model margin within 1.2e-7 |
| DuckDB 2.0.1 reads a dev Parquet file | 7,159 rows |
| Existing Data, ML and RAG suites in this environment | Passed |
| Live Gemini call, `gemini-3.8-flash`, structured output | Passed: 75 tokens, **21.9 s**. One sample; not a benchmark |

Not checked yet: downloading the BGE model, and starting FastMCP, LangGraph or Streamlit. Those belong to the agents' first tasks.

## Runtime LLM configuration
- Put `GEMINI_API_KEY` in `.env` in the main checkout (template: `.env.example`). Other worktrees link to that file.
- `GEMINI_MODEL` overrides the default, `gemini-3.8-flash`. The key can list 27 text-generation models.
- Check it with `.venv/bin/python scripts/gemini_smoke.py`: exit 0 live, 1 failed, 2 no key. It never prints the key.
- Without a working key, output is labelled `deterministic_fallback`. Mock or fallback output is never reported as an AI result.
