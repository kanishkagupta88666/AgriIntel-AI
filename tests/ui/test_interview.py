"""Developer controls for the integrated application. No network, secrets or real operations."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from automation.interview import Replay
from frontend.access import Access
from services.ops_store import OpsStore, principal, IllegalTransition
from contracts.models import Recommendation


def proposal(**opts):
    return Recommendation(
        **dict(
            dict(
                action_id="ACT-03",
                playbook_version="0.2.0",
                subject_ids=["D0015"],
                data_build_id="fixture",
                rationale="demo",
                evidence_ids=["ev"],
                feasibility="verified",
                owner_role="territory_manager",
            ),
            **opts,
        )
    )


def test_actor_and_race(tmp_path):
    db = OpsStore(tmp_path / "test.db")
    rec = proposal()
    db.submit("submit", rec, "copilot")
    token = principal.set(("viewer", "viewer"))
    try:
        with pytest.raises(IllegalTransition):
            db.record_decision("forge", rec, "approve", "regional_manager", "test")
    finally:
        principal.reset(token)

    def attempt(event):
        principal.set(("demo", "regional_manager"))
        try:
            return db.record_decision(
                event, rec, event, "regional_manager", "test"
            ).to_state
        except IllegalTransition:
            return "blocked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(attempt, ["approve", "reject"])).count("blocked") == 1
    assert len(OpsStore(db.path).proposals()) == 1


def test_consent_and_review(tmp_path):
    store = OpsStore(tmp_path / "test.db")
    rec = proposal(
        action_id="ACT-01",
        feasibility="conditional",
        unresolved_approvals=["sending_dealer_consent"],
    )
    pid = store.submit("a", rec, "copilot").proposal_id
    assert (
        store.advance(
            "b", pid, "request_review", "regional_manager", "await both dealers"
        ).to_state
        == "Proposed"
    )
    with pytest.raises(IllegalTransition):
        store.record_decision(
            "c",
            proposal(action_id="ACT-01"),
            "approve",
            "regional_manager",
            "claimed consent",
        )
    with pytest.raises(IllegalTransition):
        store.advance("d", pid, "complete", "regional_manager", "bypass")


def test_readonly_and_origin():
    local = Access("local", 3010)
    remote = Access("temporary", 3012)
    headers = {"Host": "localhost:3010", "Origin": "https://other.invalid"}
    with pytest.raises(PermissionError):
        local.allow(headers, "decision")
    headers = {"Host": "demo.trycloudflare.com"}
    assert remote.allow(headers, "dashboard")[1] == "viewer"
    for path in ["decision", "submit", "history", "run", "start", "health"]:
        with pytest.raises(PermissionError):
            remote.allow(headers, path)
    with pytest.raises(PermissionError):
        local.allow(headers, "dashboard")


def test_named_token(monkeypatch):
    import jwt
    from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
    import time

    for k, v in dict(
        AGRIINTEL_PUBLIC_URL="https://demo.invalid",
        CF_ACCESS_ISSUER="https://demo.cloudflareaccess.com",
        CF_ACCESS_AUD="app",
        AGRIINTEL_MANAGERS="manager@example.invalid",
    ).items():
        monkeypatch.setenv(k, v)
    access = Access("named", 3012)
    private = generate_private_key(public_exponent=65537, key_size=2048)
    access.keys = SimpleNamespace(
        get_signing_key_from_jwt=lambda _: SimpleNamespace(key=private.public_key())
    )

    def check(**opts):
        claims = dict(
            iss=access.issuer,
            sub="demo",
            aud="app",
            iat=int(time.time()),
            exp=int(time.time()) + 30,
            email="manager@example.invalid",
        )
        token = jwt.encode({**claims, **opts}, private, algorithm="RS256")
        return access.allow(
            {"Host": "demo.invalid", "Cf-Access-Jwt-Assertion": token}, "decision"
        )

    assert check()[1] == "regional_manager"
    for option in [
        dict(exp=1),
        dict(aud="other"),
        dict(iss="wrong"),
        dict(email="stranger@example.invalid"),
    ]:
        with pytest.raises((jwt.InvalidTokenError, PermissionError)):
            check(**option)
    with pytest.raises(PermissionError):
        access.identify({"Host": "localhost:3012"})


def test_replay(tmp_path, monkeypatch):
    monkeypatch.delenv("AGRIINTEL_SLACK_AUTHORIZED", raising=False)
    store = OpsStore(tmp_path / "demo.db")
    product = SimpleNamespace(
        store=store, build="test", check=lambda: None, verify=lambda: None
    )
    replay = Replay(product, "America/Chicago", "http://localhost:3010")
    for _ in range(2):
        replay.run("models")
        replay.notify("Approval", "fixture", "No execution", "test")
    assert len(store.records("run", "test")) == 1
    assert [r["status"] for r in store.notifications()] == ["preview"]
    assert "SYNTHETIC DEMO" in store.notifications()[0]["detail"]
