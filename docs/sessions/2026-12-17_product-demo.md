# Product Engineering · private demonstration

Branch feat/product-demo starts at 2fd1a3ec58af4b58442bcc72559d55a2dca83a9b. The remote integration already included the approved visual baseline. No merge or activation. [Setup and owner steps](../../deploy/README.md) · [Screens and walkthrough](../screenshots/demo/)

## Delivered

- Dashboard retains sales tabs, adds two dealer and two inventory views, and shares the existing session and C7 endpoint with the right drawer. Forecasts, growth, CRM and market comparisons depend on corresponding service rows. Views suppress ambiguous duplicate categories. Expected shortfall remains provisional ordering only. Projected shortfall is the USD estimate.
- Optional pinned graph b52f355 uses the verified isolated preview and deterministic responses. No new agent backend. Stale and invalid results fail closed. The 1062dbc fixture provider remains explicitly labeled. Full evidence, trace, recommendation review and decision history stay in their respective workspaces.
- Private Docker sample, health, read-only external access, opt-in CI, Access tunnel template and restricted Slack transport. No deployment secrets, commercial writes or external notifications. Scheduler and Slack use existing automation.

## Local evidence

Production build, Ruff checks on the changed adapter and alert modules, uv dependency check and staged credential-pattern check passed. Playwright exercised mobile and desktop navigation, reporting filters, hover, details, CSV, scoped drawer, full conversation, consent, decision persistence and outcome capture. Recorded at 1440 px, synthetic fixture only. No business conclusions from those records.

- 160 passed, two skipped in 26.13 s across frontend/test_product.py, frontend/test_v2_preview.py, tests/ui and tests/contracts. Both the isolated approved preview and default publication were absent. CI selection separately passed 19 tests including mocked Slack. GitHub-hosted execution remains disabled pending budget controls.
- Earlier broader run included tests/services and had 169 passes, one skip and five prediction setup errors on missing joblib. The development fixture would train models. No retry or model installation. This checkpoint does not qualify as full ML or release verification.
- Docker Linux sample built with an optional build-time CA mount for the Cloud network proxy. Health 200, anonymous page 401, authenticated sample dashboard and question 200, submission and decision 403. No public route tested. See runbook for resource measurements.

Next run the approved v2 browser suite on the isolated host without A first. Then load the matching graph and verify scope, citations, numerical validation, abstention and MCP evidence against the same build before enabling any live demonstration. Review scheduler dry runs and Slack channel consent separately. Keep the ledger local and the repository private.

Shutdown completed after 7f79fe1. No pending implementation edits. The local sample and measurement processes stopped, and the ignored recovery archive passed checksum verification. [Restart commands and next integration step](../handover/SHUTDOWN_CHECKPOINT.md#product-demo-restart--featproduct-demo). Live v2 and agent checks still require the owner's isolated runtime.
