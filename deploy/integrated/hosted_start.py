"""Hosted additions mounted beside the approved image. The image entrypoint and its checks run unchanged.

Adds a durable decision ledger (required), Gemini (optional) and allowlisted Slack alerts (optional).
Every acknowledged ledger write has been saved to private Blob Storage first.
"""

import io
import os
import re
import sqlite3
import sys
import tarfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path

KEYS = Path("/run/keys")
LIMIT = 100_000_000
TRACE = re.compile(r"traces/[a-f0-9]{32}\.json")


def ledger_url():
    url = os.environ["AGRI_LEDGER_URL"]
    if not re.fullmatch(
        r"https://[a-z0-9]{3,24}\.blob\.core\.windows\.net/[a-z0-9-]{3,63}/ledger\.tar",
        url,
    ):
        raise ValueError("Expected the private ledger blob")
    return url


def identity():
    """Capture the identity endpoint before the entrypoint removes it from the environment."""
    import requests

    endpoint, header = os.environ["IDENTITY_ENDPOINT"], os.environ["IDENTITY_HEADER"]
    client = os.environ["AGRI_BLOB_CLIENT_ID"]
    cached = {"expires": 0}

    def token():
        if cached["expires"] - time.time() < 300:
            with requests.Session() as s:
                s.trust_env = False
                r = s.get(
                    endpoint,
                    headers={"X-IDENTITY-HEADER": header},
                    params={
                        "resource": "https://storage.azure.com/",
                        "api-version": "2019-08-01",
                        "client_id": client,
                    },
                    timeout=10,
                    allow_redirects=False,
                )
            if r.status_code != 200:
                raise RuntimeError("Managed identity unavailable")
            body = r.json()
            cached.update(value=body["access_token"], expires=int(body["expires_on"]))
        return cached["value"]

    return token


class Ledger:
    """One private blob holds the SQLite ledger and the traces its receipts require."""

    def __init__(self, url, token):
        self.url, self.token = url, token
        self.etag, self.dirty, self.lock = None, False, threading.Lock()

    def _call(self, method, body=None, **headers):
        import requests

        with requests.Session() as s:
            s.trust_env = False
            return s.request(
                method,
                self.url,
                data=body,
                headers={
                    "Authorization": "Bearer " + self.token(),
                    "x-ms-version": "2023-11-03",
                    **headers,
                },
                timeout=15,
                allow_redirects=False,
            )

    def restore(self, ops):
        r = self._call("GET")
        if r.status_code == 404 and r.headers.get("x-ms-error-code") == "BlobNotFound":
            print("Decision ledger: new", flush=True)
            return
        if r.status_code != 200 or len(r.content) > LIMIT:
            raise RuntimeError("Decision ledger unavailable")
        with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:") as tar:
            for entry in tar:
                if not entry.isfile() or not (
                    entry.name == "ops.sqlite" or TRACE.fullmatch(entry.name)
                ):
                    raise ValueError("Unexpected ledger member")
                out = ops / entry.name
                out.parent.mkdir(parents=True, exist_ok=True)
                with out.open("xb") as f:
                    f.write(tar.extractfile(entry).read())
        with closing(sqlite3.connect(ops / "ops.sqlite")) as con:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Damaged ledger")
        self.etag = r.headers["ETag"]
        print("Decision ledger: restored", flush=True)

    def save(self, path):
        with self.lock:
            self.dirty = True
            with closing(sqlite3.connect(path, timeout=10)) as con:
                copy = sqlite3.connect(":memory:")
                with closing(copy):
                    con.backup(copy)
                    data = copy.serialize()
                    traces = [
                        r[0]
                        for r in copy.execute(
                            "SELECT trace_id FROM investigation_receipts"
                        )
                    ]
            buffer = io.BytesIO()
            with tarfile.open(fileobj=buffer, mode="w") as tar:
                members = [("ops.sqlite", data)] + [
                    (f"traces/{t}.json", (path.parent / f"traces/{t}.json").read_bytes())
                    for t in sorted(set(traces))
                ]
                for name, content in members:
                    info = tarfile.TarInfo(name)
                    info.size = len(content)
                    tar.addfile(info, io.BytesIO(content))
            match = {"If-Match": self.etag} if self.etag else {"If-None-Match": "*"}
            r = self._call(
                "PUT", buffer.getvalue(), **match, **{"x-ms-blob-type": "BlockBlob"}
            )
            if r.status_code in (409, 412):
                # Another replica or an unconfirmed earlier upload won. Restart from the saved copy.
                print("Decision ledger changed elsewhere. Restarting.", flush=True)
                os._exit(1)
            if r.status_code != 201:
                raise RuntimeError("Decision not saved. Retry.")
            self.etag, self.dirty = r.headers["ETag"], False

    def attach(self, store):
        """Return from a ledger transaction only once its changes are stored outside the container."""
        original, ledger = store._tx, self

        @contextmanager
        def durable(this):
            with original(this) as con:
                before = con.total_changes
                yield con
                changed = con.total_changes != before
            if changed or ledger.dirty:
                ledger.save(this.path)

        store._tx = durable


def enable_gemini(key):
    """Place the key where the approved runtime expects it. That runtime still checks and falls back."""
    folder = Path.home() / ".config/agriintel"
    folder.mkdir(parents=True, exist_ok=True)
    with os.fdopen(
        os.open(folder / "gemini-api-key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
        "w",
    ) as f:
        f.write(key)
    os.environ["AGRIINTEL_ENABLE_GEMINI"] = "1"


def authorize_slack(hook, allowed):
    """Send only owner-listed alerts. The durable claim is saved before each send, so none repeats."""
    from automation import alerts, schedule
    from contracts.models import Scope
    from services.ops_store import OpsStore, default_path
    from ui import data
    from ui.snapshot import load_active

    original = schedule.tick

    def tick(*args, **kwargs):
        result = original(*args, **kwargs)
        found = alerts.from_performance(
            data.dealers(Scope(as_of_date=load_active().as_of_date))
        )
        chosen = [a for a in found if a.key in allowed]
        counts = alerts.dispatch(
            chosen, OpsStore(default_path()), webhook=hook, transport=alerts._post
        )
        print(
            f"Slack: {counts['sent']} sent, {counts['duplicate']} already handled, {counts['failed']} failed",
            flush=True,
        )
        return result

    schedule.tick = tick


def optional(name):
    path = KEYS / name
    return path.read_text().strip() if path.is_file() else ""


def main():
    sys.path.insert(0, "/opt/product")
    ledger = Ledger(ledger_url(), identity())
    gemini, hook = optional("gemini"), optional("slack")
    allowed = set(filter(None, os.environ.get("AGRI_SLACK_ALERTS", "").split(",")))
    import integrated_start
    from frontend import server
    from services.ops_store import OpsStore

    start = server.main

    def hosted(**kwargs):
        ledger.restore(integrated_start.ROOT / "ops")
        ledger.attach(OpsStore)
        if gemini and os.environ.get("AGRIINTEL_FREE_PROJECT_CONFIRMED") == "1":
            enable_gemini(gemini)
        if hook and allowed:
            authorize_slack(hook, allowed)
        start(**kwargs)

    server.main = hosted
    integrated_start.main()


if __name__ == "__main__":
    main()
