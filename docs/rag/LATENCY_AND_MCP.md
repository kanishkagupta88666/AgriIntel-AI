# MCP and live Gemini latency (first measurements, 2026-12-15)
Raw data: `evaluation/results/mcp_latency.json`, `evaluation/results/llm_latency.jsonl`. Reproduce: `python -m evaluation.mcp_latency`, `python -m evaluation.llm_latency --model <id> --calls 6 --process <label>`. One laptop, one afternoon: **these are first samples to find problems, not benchmarks.**

## MCP (stdio, separate server process, real index and BGE)
| Measure | Value |
|---|---|
| Server start-up (spawn, import, load BGE and index), 1 sample | 3,690 ms |
| First `search_knowledge` call | 266 ms |
| `search_knowledge` via MCP, n=63 | median 13.0 ms, p95 24.6 ms, max 228 ms |
| Same search in-process, n=64 | median 11.4 ms, p95 25.1 ms |

Protocol overhead is about 1.6 ms at the median. **Start-up is the cost that matters**: `investigate()` starts a fresh server per call (about 3 to 4.7 s in three end-to-end runs), more than retrieval, validation and everything else together. Reusing one session across questions is the first speed-up for task 5.

## Live Gemini, 12 calls on `gemini-3.6-flash` (answer from 5 passages, about 2,300 to 2,600 input tokens, 70 to 140 output tokens)
| Sample | n | Latency |
|---|---:|---|
| Cold (first call in a new process) | 2 | 37.5 s, 21.7 s |
| Warm, successful | 9 | median 25.1 s, min 7.6 s, max 34.3 s |
| Failed | 1 | 504 DEADLINE_EXCEEDED at the 60 s client timeout |

The second process was faster (warm calls 7.6 to 29.2 s, median 11.5 s) than the first (25.1 to 34.3 s, median 28.8 s). **The spread is larger than any cold/warm difference, so no cold-start effect can be claimed**; the service's load looks like the main factor. Two single end-to-end runs through `investigate()` took 11.4 s and 7.9 s of Gemini time.

## `gemini-3.8-flash` (the configured default) was unavailable
Four consecutive `scripts/gemini_smoke.py` and workflow calls returned 503 UNAVAILABLE (about 2.5 to 5 s each), and a later pair returned 504 after 58.9 s and 503. Zero successful calls. `gemini-3.6-flash` (the design's fallback) worked. **Consequence:** 3.8 versus Flash-Lite can't be compared yet, and the default model is not verified for answering. When Gemini fails, `investigate()` returns the labelled `deterministic_fallback` result with the error in the trace (tested). Decision for the lead: keep 3.8 as default and retry later, or set `GEMINI_MODEL` to 3.6 for the demo.

## End-to-end checks with the real model (`gemini-3.6-flash`)
- "What net farm income did USDA forecast for 2026?": route `knowledge`, mode `llm`, validator passed, answer quoted $158.4 billion and cited `usda_ers_farm_income_forecast#0000`.
- "What was John Deere's third quarter 2026 revenue?": the model set `answerable=false`, giving route `abstain` with no evidence. A score threshold could not have done this (see the retrieval evaluation).
Two questions are an existence check, not an accuracy result.

## Update 2026-12-15 (session 2): persistent connection and end-to-end timings
One shared server process (`mcp_server/client.py`, `ToolService`) replaces a server per investigation. No-LLM runs: warm wall median 26 ms, start-up 3.4 s once. Live `gemini-3.1-flash-lite`, 18 runs: warm median 4.3 s, max 36.3 s, model call over 99% of the time. Files: `evaluation/results/workflow_perf_*.json`. Lifecycle tests: reuse, cleanup, SIGKILL reconnect, concurrency, tool-error handling.
