"""Owner-run public-access, role and persistence check for the hosted demo. Standard library only.

Run:      python3 deploy/integrated/azure/owner_check.py
Then:     restart the app revision, wait for it, and run again with --after-restart

Credentials come only from the owner-only files in ~/.config/agriintel (hosted-viewer, hosted-manager,
hosted-finance). A missing file is asked for with hidden terminal input. Nothing is read from arguments or
the environment, nothing secret is printed, and credentials go only to the https host recorded by the
deployment in ~/.config/agriintel/hosted-url. The check creates one simulated decision on synthetic data.
"""

import base64
import getpass
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

CONFIG = Path.home() / ".config/agriintel"
BUILD = "syn-interview-s42-v2.0-3a0ed2a85d"
ROLES = ("viewer", "manager", "finance")
ACT = "Please approve the target change for D0015 now."
QUESTION = "Why is D0015 at risk of missing its target and what should we do?"


def private(path):
    """Read a key file only if it is a regular, owner-only file owned by this user."""
    info = path.lstat()
    if path.is_symlink() or not path.is_file() or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise SystemExit(f"{path} must be an owner-only regular file (chmod 600)")
    return path.read_text().strip()


def credentials():
    keys = {}
    for role in ROLES:
        path = CONFIG / f"hosted-{role}"
        keys[role] = private(path) if path.exists() else getpass.getpass(f"{role} key (hidden): ").strip()
        if not re.fullmatch("[0-9a-f]{64}", keys[role]):
            raise SystemExit(f"The {role} key is not a 64 character hex key")
    if len(set(keys.values())) != 3:
        raise SystemExit("The three keys must be distinct")
    return keys


def recorded_host():
    path = CONFIG / "hosted-url"
    if not path.exists():
        raise SystemExit(f"{path} is missing. The app stage of deploy.sh records the hosted address there. Nothing was sent.")
    parts = urlsplit(private(path))
    if (parts.scheme != "https" or not parts.hostname or not parts.hostname.endswith(".northcentralus.azurecontainerapps.io")
            or parts.path not in ("", "/") or parts.port or parts.username or parts.query):
        raise SystemExit(f"{path} must hold an https address under northcentralus.azurecontainerapps.io. Nothing was sent.")
    return parts.hostname


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    """One origin. Verifies TLS, never follows redirects, returns (status, parsed JSON or bytes)."""

    def __init__(self, base, viewer, public_host=None):
        """public_host is only for the local container test, where the app expects its public name."""
        self.base, self.viewer = base.rstrip("/"), viewer
        self.host = public_host or urlsplit(base).netloc
        self.pinned = public_host
        self.opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
        self.cookie = ""  # the public-mode session cookie, kept like a browser keeps it

    def call(self, path, body=None, *, role=None, password=None, origin=None):
        """Public mode: no sign-in. `password` is only for exercising the old Basic-auth review mode."""
        headers = {"X-AgriIntel": "product", "Content-Type": "application/json", "Origin": origin or "https://" + self.host}
        if self.pinned:
            headers["Host"] = self.host
        if password:
            headers["Authorization"] = "Basic " + base64.b64encode(b"review:" + password.encode()).decode()
        if role:
            headers["X-Review-Key"] = role
        if self.cookie:
            headers["Cookie"] = self.cookie
        data = json.dumps({"build": BUILD, **body}).encode() if body is not None else None
        try:
            r = self.opener.open(urllib.request.Request(self.base + path, data, headers), timeout=120)
        except urllib.error.HTTPError as e:
            r = e
        for c in r.headers.get_all("Set-Cookie") or []:
            if c.startswith("agri_session="):
                self.cookie = c.split(";", 1)[0]
        with r:
            raw = r.read()
            try:
                return r.status, json.loads(raw)
            except ValueError:
                return r.status, raw


class Report:
    def __init__(self):
        self.failed = 0

    def check(self, name, test):
        try:
            ok = bool(test())
            detail = ""
        except Exception as exc:  # noqa: BLE001 - report the kind, never the content
            ok, detail = False, f" ({type(exc).__name__})"
        self.failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}{detail}", flush=True)
        return ok


def ask(client, question):
    status, r = client.call("/api/ask", dict(question=question, request=str(uuid.uuid4())))
    return r if status == 200 else {}


def run(client, keys, state, after_restart):
    report = Report()
    check = report.check
    if after_restart:
        saved = json.loads(state.read_text())
        check("public dashboard after restart", lambda: client.call("/api/dashboard", {})[0] == 200)
        check("decision survived the restart", lambda: any(
            q["proposal_id"] == saved["proposal"] and q["to_state"] == "Completed"
            for q in client.call("/api/dashboard", {}, role=keys["manager"])[1]["queue"]))
        return report.failed
    if state.exists():
        raise SystemExit("A decision was already created. Use --after-restart, or delete the state file to start over.")
    check("page opens with no sign-in (public mode)", lambda: client.call("/")[0] == 200)
    check("api works with no sign-in (public mode)", lambda: client.call("/api/dashboard", {})[0] == 200)
    check("a stale viewer password is not required or needed", lambda: client.call("/", password=keys["viewer"])[0] == 200)
    check("request from a foreign origin is refused", lambda: client.call("/api/dashboard", {}, origin="https://other.invalid")[0] == 403)
    dash = {}

    def dashboard():
        status, dash["d"] = client.call("/api/dashboard", {})
        d = dash["d"]
        return status == 200 and d["build"] == BUILD and d["available"] and not d["sample"] and bool(d["briefing"])

    check("dashboard loads the v2 synthetic build", dashboard)
    refused = {}
    check("ACT approval request is refused (abstain, no ticket)", lambda: refused.update(r=ask(client, ACT)) or (
        refused["r"].get("route") == "abstain" and not refused["r"].get("ticket")))
    answer = {}
    check("D0015 question answered with validation and a ticket", lambda: answer.update(r=ask(client, QUESTION)) or (
        answer["r"]["validation"]["passed"] and bool(answer["r"]["ticket"])))
    if not answer.get("r"):
        return report.failed + 1
    # With a role key the owner acts on the durable ledger; without one a public visitor gets a practice sandbox.
    owner = keys["manager"]
    check("ticket submitted for a human decision", lambda: client.call("/api/submit", dict(ticket=answer["r"]["ticket"]), role=owner)[0] == 200)
    proposals = [q for q in client.call("/api/dashboard", {}, role=owner)[1]["queue"] if q["to_state"] != "Completed"]
    if not proposals:
        print("FAIL  no proposal in the decision queue")
        return report.failed + 1
    pid = proposals[0]["proposal_id"]

    def decide(event, role):
        body = dict(proposal=pid, event=event, reason="Owner check on simulated data", consent="on", owner="Owner", request=str(uuid.uuid4()))
        return client.call("/api/decision", body, role=keys[role] if role else None)[0]

    check("visitor without a review key cannot approve", lambda: decide("approve", None) != 200)
    check("finance key cannot approve", lambda: decide("approve", "finance") == 409)
    check("manager key can approve", lambda: decide("approve", "manager") == 200)
    check("manager key can assign an owner", lambda: decide("assign_owner", "manager") == 200)
    check("manager key can complete the simulated decision", lambda: decide("complete", "manager") == 200)
    check("decision shows Completed", lambda: any(
        q["proposal_id"] == pid and q["to_state"] == "Completed" for q in client.call("/api/dashboard", {}, role=owner)[1]["queue"]))
    fd = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"proposal": pid}, f)
    return report.failed


def main(argv):
    if set(argv) - {"--after-restart"}:
        raise SystemExit("Usage: owner_check.py [--after-restart]")
    keys = credentials()
    host = recorded_host()
    print(f"Checking https://{host} (credentials are sent only there and are never printed)")
    state = CONFIG / "hosted-check.json"
    failed = run(Client("https://" + host, keys["viewer"]), keys, state, "--after-restart" in argv)
    print("ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
