# 2026-12-15 · codex-design-connect-product-shell

Codex on design/connect-product, starting at 784cd7c. Objective was to replace the filter sidebar and inset header with a Connect-inspired application shell while retaining the functional checkpoint at 62badf9.

- d819250 changes app.py routing, ui/theme.py navigation, tokens.py and product.css presentation, workspace components, chart ranges and provisional outlook display. No model, warehouse, partition, contract, validation, MCP or workflow code changed. No new dependency or worktree.
- tests/e2e exercises keyboard navigation, responsive widths, filter alignment, month windows, scope transfer, alerts, data health, approval persistence and unavailable states. docs/screenshots/connect/after holds isolated Chromium captures. The previous design/after directory is the comparison baseline. Updated README, ui/README, docs/TRACEABILITY P-01–04, PROGRESS and UI_DESIGN_SYSTEM.
- The single-dealer view replaces a one-bar comparison with history. A historical revenue gap can motivate investigation. It cannot establish recoverable growth. A provisional forecast summary uses only the selected dealer and returned horizon.
- Used curl and ImageMagick to review official Live Data artwork, Playwright to inspect computed styles and the existing /tmp/product environment for pytest. The initial mobile chart overlapped the legend and clipped build metadata. External range buttons and a larger bottom margin corrected both. No performance benchmark or real-data claim.
- Pending independent visual acceptance against the five missing attachments, approval for the logo, a published Data Readiness Gate snapshot and live workflow validation. Repeat the browser suite after publication, then review PR #17 without changing PR #16.

Verification with PLAYWRIGHT_CHROMIUM_EXECUTABLE=/usr/bin/chromium and `python -m pytest tests/ui tests/e2e tests/contracts tests/services -q --tb=short -rs` returned 150 passed in 94.56s. Two skipped checks require a published snapshot (tests/ui/test_data.py and tests/e2e/test_real_data.py). Captured 23 PNGs including expanded and toggled navigation at all five requested sizes.
