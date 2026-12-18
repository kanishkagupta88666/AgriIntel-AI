# Local operation and deployment

From the project root, share AGRIINTEL_DATA_ROOT with the dashboard. Mount gold, models, manifests and index read-only and persist ops on a writable local volume with SQLite locking and hard-link support. Use one application instance behind authenticated access and one host scheduler. Keep webhook values in the deployment secret store.

Run `PYTHONPATH=src python -m automation.schedule` hourly from the host scheduler, with the project interpreter and repository working directory. For example, use the following crontab entry after substituting the existing absolute paths and configuring the environment.

```cron
0 * * * * cd /path/to/checkout && PYTHONPATH=src /path/to/venv/bin/python -m automation.schedule --zone America/Chicago --hour 8
```

Each invocation checks published observations. The first invocation at or after the local hour saves ops/brief-YYYY-MM-DD.txt atomically. It includes wall time, snapshot date and build. Hourly checks use assumed attainment thresholds below 80% and 50%. Local detections deduplicate by build, dealer and severity. Replaying identical history cannot create a fresh alert.

Slack requires both `--send-slack` and SLACK_WEBHOOK_URL. Never enable it in test runs. Dispatch reserves a delivery before network I/O. Investigate any failed or unconfirmed delivery with the recipient before manual remediation. A crash after reservation can leave an undelivered alert. No automatic resends. No live delivery or host scheduling has been configured.

## Recovery

Probe /_stcore/health, then check the app's Data health and provenance against the expected build and independently verified totals. On a bad publication, have the publisher restore a known-good active pointer atomically, then retry. Keep prior immutable builds. For storage failure stop writers, restore a consistent SQLite backup made through the SQLite backup API, verify PRAGMA integrity_check, then restart. Verify the last proposal and delivery history before re-enabling jobs. Never delete the ledger to fix startup.

Run `python -m pytest tests/ui/test_automation.py tests/ui/test_ops_store.py tests/e2e -q -rs` for local scheduling, mocked Slack, restart persistence and browser checks.

On Linux and macOS, scheduler.lock prevents overlapping invocations. runs.jsonl pairs start and completion or failure by run ID with wall-clock timestamps, build when known, retry count and sanitized error class. Investigate any unmatched start before resuming unattended delivery. Local history includes escalation and measured recovery. Missing targets or absent dealers never resolve alerts. Configure log retention at the host. Automatic external retry and delivery budgets still need an approved operational policy.
