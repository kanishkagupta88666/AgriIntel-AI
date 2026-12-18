"""Per-visitor decision ledgers for the public portfolio app.

A visitor without a role key gets a disposable SQLite ledger keyed by the signed anonymous session id the HTTP layer
passes in. It lives in a private temporary folder, expires after `ttl` seconds without use, and is bounded in count,
items and size. Nothing here reads or writes the durable owner ledger, and nothing here sends anything anywhere.
"""

import re
import shutil
import tempfile
import threading
import time
from collections import OrderedDict
from hashlib import sha256
from pathlib import Path

from services.ops_store import OpsStore

SESSION = re.compile(r"[A-Za-z0-9._:\-]{16,256}")


class SandboxFull(ValueError):
    """The sandbox holds as much as it may. Start a new session to begin again."""


class Sandboxes:
    def __init__(self, gate, *, ttl=7200, limit=64, items=20, max_bytes=2_000_000, clock=time.monotonic):
        self.gate, self.ttl, self.limit, self.items, self.max_bytes, self.clock = gate, ttl, limit, items, max_bytes, clock
        self.base = None
        self.held = OrderedDict()  # key -> [last use, store]
        self.lock = threading.Lock()

    def _drop(self, key):
        _, store = self.held.pop(key)
        shutil.rmtree(store.path.parent, ignore_errors=True)

    @staticmethod
    def _key(session):
        if not isinstance(session, str) or not SESSION.fullmatch(session):
            raise ValueError("Invalid session")
        return sha256(session.encode()).hexdigest()[:32]  # the folder name never contains client text

    def _expire(self, now):
        for old in [k for k, (used, _) in self.held.items() if now - used > self.ttl]:
            self._drop(old)

    def peek(self, session) -> OpsStore | None:
        """The session's ledger if it has one. Reading never creates one."""
        key, now = self._key(session), self.clock()
        with self.lock:
            self._expire(now)
            if key not in self.held:
                return None
            self.held[key][0] = now
            self.held.move_to_end(key)
            return self.held[key][1]

    def get(self, session) -> OpsStore:
        key, now = self._key(session), self.clock()
        with self.lock:
            self._expire(now)
            if key in self.held:
                self.held[key][0] = now
                self.held.move_to_end(key)
                return self.held[key][1]
            while len(self.held) >= self.limit:
                self._drop(next(iter(self.held)))
            if self.base is None or not self.base.is_dir():
                self.base = Path(tempfile.mkdtemp(prefix="agriintel-sandbox-"))  # mode 0700
            folder = self.base / key
            folder.mkdir(mode=0o700)
            store = OpsStore(folder / "ops.sqlite", gate=self.gate)
            self.held[key] = [now, store]
            return store

    def room(self, store):
        """Raises SandboxFull before a new proposal would exceed the bounds."""
        size = sum(p.stat().st_size for p in store.path.parent.iterdir() if p.is_file())
        if size > self.max_bytes or len(store.proposals()) >= self.items:
            raise SandboxFull("Sandbox limit reached")

    def close(self):
        with self.lock:
            for key in list(self.held):
                self._drop(key)
            if self.base:
                shutil.rmtree(self.base, ignore_errors=True)
