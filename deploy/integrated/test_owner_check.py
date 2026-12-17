"""Owner check against an in-process stand-in for the hosted product. No network beyond loopback."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from deploy.integrated.azure import owner_check as oc

KEYS = {"viewer": "a" * 64, "manager": "b" * 64, "finance": "c" * 64}


class Fake(BaseHTTPRequestHandler):
    state = {"queue": [], "tickets": set()}
    persistent = True

    def log_message(self, *a):
        pass

    def reply(self, code, body=b""):
        payload = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def authed(self):
        import base64

        return self.headers.get("Authorization") == "Basic " + base64.b64encode(b"review:" + KEYS["viewer"].encode()).decode()

    def do_GET(self):
        self.reply(200 if self.authed() else 401, b'<div id="root">')

    def do_POST(self):
        if not self.authed():
            return self.reply(401)
        if self.headers.get("Origin") != f"https://{self.headers['Host']}" and "other" in self.headers.get("Origin", ""):
            return self.reply(403)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        q = self.state["queue"]
        if self.path == "/api/dashboard":
            return self.reply(200, dict(build=oc.BUILD, available=True, sample=False, briefing="b", queue=q))
        if self.path == "/api/ask":
            if "approve" in body["question"]:
                return self.reply(200, dict(route="abstain", validation={"passed": True}))
            return self.reply(200, dict(route="x", validation={"passed": True}, ticket="t1"))
        if self.path == "/api/submit":
            q.append(dict(proposal_id="p1", to_state="Proposed"))
            return self.reply(200, {})
        role = {KEYS["manager"]: "manager", KEYS["finance"]: "finance"}.get(self.headers.get("X-Review-Key"))
        if role != "manager":
            return self.reply(409, {})
        q[0]["to_state"] = {"approve": "Approved", "assign_owner": "Owned", "complete": "Completed"}[body["event"]]
        self.reply(200, {})


@pytest.fixture
def fake():
    Fake.state = {"queue": [], "tickets": set()}
    server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield oc.Client(f"http://127.0.0.1:{server.server_port}", KEYS["viewer"])
    server.shutdown()
    server.server_close()


def test_full_run_then_after_restart(fake, tmp_path, capsys):
    state = tmp_path / "state.json"
    assert oc.run(fake, KEYS, state, False) == 0
    out = capsys.readouterr().out
    assert "FAIL" not in out and out.count("PASS") >= 15
    assert not any(k in out for k in KEYS.values())
    assert oct(state.stat().st_mode & 0o777) == "0o600"
    assert oc.run(fake, KEYS, state, True) == 0
    with pytest.raises(SystemExit):
        oc.run(fake, KEYS, state, False)


def test_wrong_roles_fail_loudly(fake, tmp_path, capsys):
    swapped = {**KEYS, "manager": KEYS["finance"]}
    assert oc.run(fake, swapped, tmp_path / "s.json", False) > 0
    assert "FAIL  manager key can approve" in capsys.readouterr().out


def test_lost_decision_is_reported_after_restart(fake, tmp_path):
    state = tmp_path / "s.json"
    assert oc.run(fake, KEYS, state, False) == 0
    Fake.state["queue"].clear()
    assert oc.run(fake, KEYS, state, True) == 1


def test_key_files_must_be_owner_only(tmp_path):
    path = tmp_path / "k"
    path.write_text("x")
    path.chmod(0o644)
    with pytest.raises(SystemExit):
        oc.private(path)
    path.chmod(0o600)
    assert oc.private(path) == "x"
    link = tmp_path / "l"
    link.symlink_to(path)
    with pytest.raises(SystemExit):
        oc.private(link)


def test_missing_host_file_fails_clearly(tmp_path, monkeypatch):
    monkeypatch.setattr(oc, "CONFIG", tmp_path)
    with pytest.raises(SystemExit, match="missing"):
        oc.recorded_host()


def test_host_must_be_the_recorded_azure_https_address(tmp_path, monkeypatch):
    monkeypatch.setattr(oc, "CONFIG", tmp_path)
    for url, ok in [("https://agriintel.x.northcentralus.azurecontainerapps.io", True),
                    ("http://agriintel.x.azurecontainerapps.io", False),
                    ("https://evil.example.com", False),
                    ("https://agriintel.x.eastus.azurecontainerapps.io", False),
                    ("https://u@agriintel.x.northcentralus.azurecontainerapps.io", False)]:
        f = tmp_path / "hosted-url"
        f.unlink(missing_ok=True)
        f.write_text(url)
        f.chmod(0o600)
        if ok:
            assert oc.recorded_host().endswith(".northcentralus.azurecontainerapps.io")
        else:
            with pytest.raises(SystemExit):
                oc.recorded_host()
