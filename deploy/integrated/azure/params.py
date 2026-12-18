"""Write the owner-only parameter file for app.bicep. Prints names, never values."""

import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

KEYS = Path.home() / ".config/agriintel"
ROLES = ("viewer", "manager", "finance")
# Plain, non-secret model settings. Changing them needs no rebuild. The allowlist name is added once agreed.
MODEL_VARS = (
    "GEMINI_MODEL",
    "AGRIINTEL_MODEL_QUERY",
    "AGRIINTEL_MODEL_CONTEXT",
    "AGRIINTEL_MODEL_RECOMMENDATION",
    "AGRIINTEL_MODEL_ALLOWLIST",
)


def private(path):
    info = path.lstat()
    if path.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise SystemExit(f"{path} must be an owner-only regular file")
    return path.read_text().strip()


def write(path, text, flags):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | flags, 0o600), "w") as f:
        f.write(text)


def ensure_keys():
    """Create each missing key once as an owner-only file. Existing keys are never touched or printed."""
    KEYS.mkdir(mode=0o700, exist_ok=True)
    keys = {}
    for role in ROLES:
        path = KEYS / f"hosted-{role}"
        if not path.exists():
            write(path, secrets.token_hex(32), os.O_EXCL)
        keys[role + "Key"] = private(path)
    return keys


def main(out, location, registry, storage):
    values = dict(location=location, registryName=registry, storageName=storage, **ensure_keys())
    # r3 mounts the original app-wide secret, even when restarted after an r4 rollout.
    values["rollbackStart"] = subprocess.check_output(
        ["git", "show", "f6a3603:deploy/integrated/hosted_start.py"], text=True
    )
    models = {n: os.environ[n] for n in MODEL_VARS if os.environ.get(n)}
    models.setdefault("AGRIINTEL_MODEL_ALLOWLIST", "gemini-3.1-flash-lite,gemini-3.6-flash,gemini-3.8-flash")
    for name, value in models.items():
        if not re.fullmatch(r"[A-Za-z0-9._:,/-]{1,200}", value):
            raise SystemExit(f"{name} has unexpected characters")
    if models:
        values["modelSettings"] = models
    for name, var in (("imageDigest", "AGRI_IMAGE_DIGEST"), ("artifactSha", "AGRI_ARTIFACT_SHA")):
        if os.environ.get(var):
            if not re.fullmatch(r"(sha256:)?[0-9a-f]{64}", os.environ[var]):
                raise SystemExit(f"{var} must be a SHA-256")
            values[name] = os.environ[var] if name == "artifactSha" else "sha256:" + os.environ[var].removeprefix("sha256:")
    if os.environ.get("GEMINI_FREE_CONFIRMED") == "yes":
        values.update(geminiKey=private(KEYS / "gemini-api-key"), geminiFreeConfirmed=True)
    # SLACK_BRIEFING=1 passes the webhook for the owner-authorized weekday briefing (bicep default slackBriefing=true).
    if os.environ.get("SLACK_ALERTS") or os.environ.get("SLACK_BRIEFING") == "1":
        values.update(slackWebhook=private(KEYS / "slack-webhook"), slackAlerts=os.environ.get("SLACK_ALERTS", ""))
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
    if sys.argv[1:] == ["--keys-only"]:
        ensure_keys()
        print("Key files present with owner-only permissions:", ", ".join(f"hosted-{r}" for r in ROLES))
    else:
        main(*sys.argv[1:])
