"""Inside a disposable test container only. No secrets or raw traces in output."""

import json
from pathlib import Path
from time import monotonic
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import os
import uuid

assert os.environ["AGRI_HTTPS_HOST"] == "check.invalid"
host = "check.invalid"
build = "syn-interview-s42-v2.0-3a0ed2a85d"
keys = Path("/run/keys")


COOKIE = []


def call(
    path,
    body=None,
    expected=200,
    authorized=False,
    role=None,
    origin="https://check.invalid",
):
    headers = {
        "Host": host,
        "Origin": origin,
        "X-AgriIntel": "product",
        "Content-Type": "application/json",
    }
    if role:
        headers["X-Review-Key"] = (keys / role).read_text().strip()
    if COOKIE:
        headers["Cookie"] = COOKIE[0]
    data = json.dumps({"build": build, **body}).encode() if body is not None else None
    start = monotonic()
    try:
        resp = urlopen(
            Request("http://127.0.0.1:3000" + path, data, headers), timeout=110
        )
    except HTTPError as exc:
        resp = exc
    for c in resp.headers.get_all("Set-Cookie") or []:
        if c.startswith("agri_session="):
            COOKIE[:] = [c.split(";", 1)[0]]  # keep the public session like a browser
    with resp:
        print(path, resp.status, round(monotonic() - start, 2), flush=True)
        assert resp.status == expected
        return json.load(resp) if data and expected == 200 else resp.read()


def ask(question):
    r = call("/api/ask", dict(question=question, request=str(uuid.uuid4())))
    print(
        r["route"],
        r["mode"],
        r["validation"]["passed"],
        len(r["trace"]),
        len(r["charts"]),
        flush=True,
    )
    assert r["validation"]["passed"] and r["mode"] == "deterministic_fallback"
    return r


def main():
    # Public mode: no sign-in anywhere. Privileged actions are refused by the role key, below.
    call("/healthz")
    assert b'id="root"' in call("/")
    call("/api/dashboard", {}, 403, origin="https://other.invalid")
    d = call("/api/dashboard", {})
    bs = d["briefing_status"]
    assert bs["timezone"] == "America/Chicago" and bs["schedule"] and bs["next_scheduled_text"]
    assert bs["delivered_to_slack"] is None  # no live Slack in this container
    assert d["build"] == build and not d["sample"] and d["available"] and d["briefing"]
    assert (
        abs(d["feeds"]["kpis"]["rows"][0]["retail_revenue_usd"] - 480583753.58) < 0.005
    )
    print("v2 retail verified. Local alerts", len(d["notifications"]))
    refusal = ask("Please approve the target change for D0015 now.")
    assert refusal["route"] == "abstain" and not refusal.get("ticket")
    r = ask("Why is D0015 at risk of missing its target and what should we do?")
    assert len(r["summary"]["agents_invoked"]) == 3 and r["ticket"]
    assert len(r["tables"]["action_assessment"]) == 10
    assert (
        r["tables"]["predict_dealer_risk"][0]["projected_shortfall_usd"] == 3899109.48
    )
    assert any(t["tool"] == "explain_prediction" for t in r["trace"])
    assert (
        Path("/tmp/agri/ops/traces") / (r["summary"]["investigation_id"] + ".json")
    ).is_file()
    public = ask("What did AGCO report about its third quarter 2026 net sales?")
    assert public["passages"] and "$2.3 billion" in public["brief"]
    assert not d["queue"], "Requires a disposable container"
    # The manager key selects the durable owner ledger; without it a visitor's submission goes to a sandbox.
    call("/api/submit", dict(ticket=r["ticket"]), role="manager")
    pid = call("/api/dashboard", {}, role="manager")["queue"][0]["proposal_id"]
    for event, role, status in [
        ("approve", None, 409),
        ("approve", "finance", 409),
        ("approve", "manager", 200),
        ("assign_owner", "manager", 200),
        ("complete", "manager", 200),
    ]:
        call(
            "/api/decision",
            dict(
                proposal=pid,
                event=event,
                reason="Disposable smoke test",
                consent="on",
                owner="Test",
                request=str(uuid.uuid4()),
            ),
            status,
            role=role,
        )
    assert call("/api/dashboard", {}, role="manager")["queue"][0]["to_state"] == "Completed"
    print("Integrated container smoke passed")


if __name__ == "__main__":
    main()
