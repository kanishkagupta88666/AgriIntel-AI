# Changelog
Maintained by the integration lead on `main` (see CLAUDE.md, Parallel ownership).

## 2026-12-13
### Added
- Canonical `.gitignore`. It is ordered as ignore rules, then exceptions, then never-track rules, so secrets, browser auth state and caches always take precedence over exceptions.
- Shared, sanitized `.claude/settings.json` with the project plugin set.
- Documentation protocol and shared-configuration rules in `CLAUDE.md`.
- `docs/sessions/` with the first session report.

### Notes
- Configuration only. No application code, data or models changed, and P0.1 is not started.
