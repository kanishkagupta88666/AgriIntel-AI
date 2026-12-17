"""Write the owner-only parameter file for app.bicep. Prints names, never values."""

import json
import os
import secrets
import sys
from pathlib import Path

KEYS = Path.home() / ".config/agriintel"


def private(path):
    info = path.lstat()
    if path.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise SystemExit(f"{path} must be an owner-only regular file")
    return path.read_text().strip()


def write(path, text, flags):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | flags, 0o600), "w") as f:
        f.write(text)


def main(out, location, registry, storage):
    values = dict(location=location, registryName=registry, storageName=storage)
    for role in ("viewer", "manager", "finance"):
        path = KEYS / f"hosted-{role}"
        if not path.exists():
            write(path, secrets.token_hex(32), os.O_EXCL)
        values[role + "Key"] = private(path)
    if os.environ.get("GEMINI_FREE_CONFIRMED") == "yes":
        values.update(geminiKey=private(KEYS / "gemini-api-key"), geminiFreeConfirmed=True)
    if os.environ.get("SLACK_ALERTS"):
        values.update(
            slackWebhook=private(KEYS / "slack-webhook"),
            slackAlerts=os.environ["SLACK_ALERTS"],
        )
    write(
        out,
        json.dumps(
            {
                "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
                "contentVersion": "1.0.0.0",
                "parameters": {k: {"value": v} for k, v in values.items()},
            }
        ),
        os.O_EXCL,
    )
    print("Parameters:", ", ".join(values))


if __name__ == "__main__":
    main(*sys.argv[1:])
