# ADR 0003: One dependency set and one key file
Status: accepted 2026-12-13.

**Decision**
- `requirements.txt` (direct runtime pins), `requirements-dev.txt` (adds pytest) and `requirements.lock` (full resolution with hashes) are shared by every worktree. The Data and RAG lists were merged as a union; neither was chosen over the other.
- There is no "optional" file yet, because nothing optional is needed. APScheduler joins at P0.7.
- XGBoost uses Homebrew `libomp` (project lead approved).
- The Gemini key lives in one git-ignored `.env` in the main checkout. Other worktrees link to it, so the key is never copied.
- Runtime model: `gemini-3.8-flash`, overridable with `GEMINI_MODEL`.

**Rejected.** One environment per workstream (versions drift, and failures only appear at integration). Copying `.env` into each worktree (more places to leak).

**Consequences**
- Each environment is about 1.2 GB; PyTorch is the largest package at 384 MB.
- The lock file covers macOS arm64 only. Linux CI or hosting needs its own lock.
- Without a key, or when a call fails, output is labelled `deterministic_fallback` and never counts as AI evaluation.
