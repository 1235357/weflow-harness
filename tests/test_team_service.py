"""Verify what the actual local HTTP service exposes, including negative cases."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
import threading
from urllib.error import HTTPError

import pytest

from deploy import host
from weflow.orchestration.team_service import TeamService, sample_trace
from weflow.wechat.outbound import dispatcher_gone

MSG = dict(action="receive", room="internal", message_id="first", text="Find the cut.")


@pytest.fixture
def desk(tmp_path):
    root = tmp_path / "state"
    host.init(root)
    with host.server(root, 0) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield root, server.server_address[1]
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_team_page_is_always_sample_only(desk):
    root, port = desk
    secret = "draft-under-embargo"
    host.call(root, port, "/v1/team", dict(MSG, text=secret))
    client = HTTPConnection("127.0.0.1", port)
    client.request("GET", "/team")
    res = client.getresponse()
    page = res.read().decode()
    assert res.status == 200 and "script-src 'nonce-" in res.headers["Content-Security-Policy"]
    assert "sample-02" in page and "Local SQLite" in page
    assert not any(key in page for key in ("__TRACE__", "__NONCE__", host.read_token(root), secret))
    client.close()
    assert host.call(root, port, "/v1/team/check") == sample_trace()["checks"]


@pytest.mark.parametrize(("path", "body"), [("/v1/team", MSG), ("/v1/team/check", None)])
def test_team_command_auth(desk, path, body):
    with pytest.raises(HTTPError) as exc:
        host.call(*desk, path, body, authenticated=False)
    assert exc.value.code == 401


def test_denied_and_conflicting_envelopes(desk):
    cmd = lambda data: host.call(*desk, "/v1/team", data)
    assert cmd(dict(MSG, room="external"))["state"] == "withheld"
    assert cmd({"action": "list"}) == []
    received = cmd(MSG)
    assert received["state"] == "pending_approval"
    for invalid in [dict(MSG, text="Replace it"), dict(MSG, text="x"*4097),
                    dict(MSG, sender_id="operator"), dict(MSG, room="unlisted"), [],
                    {"action": "dispatch", "case_id": received["case_id"]}]:
        with pytest.raises(HTTPError) as exc:
            cmd(invalid)
        assert exc.value.code == 400
    assert cmd({"action": "list"}) == [received]


def test_resubmit_after_interrupted_ack(tmp_path, monkeypatch):
    app = TeamService(tmp_path)
    def fault(*args):
        raise OSError("crash")
    monkeypatch.setattr(app.ingress, "ack", fault)
    with pytest.raises(OSError):
        app.command(MSG)
    assert len(app.ingress.pending("demo", "internal")) == 1
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(lambda _: TeamService(tmp_path).command(MSG), range(6)))
    assert all(r == rows[0] for r in rows)
    assert app.command(dict(action="list")) == [rows[0]]
    assert not app.ingress.pending("demo", "internal")


def test_new_brief_keeps_root_and_needs_approval(desk):
    cmd = lambda **kw: host.call(*desk, "/v1/team", kw)
    key = cmd(**MSG)["case_id"]
    cmd(action="approve", case_id=key)
    cmd(action="dispatch", case_id=key)
    follow = dict(action="follow_up", case_id=key, message_id="second", text="Include the date.")
    child = cmd(**follow)
    assert child == cmd(**follow)
    assert child["parent_id"] == key and child["state"] == "pending_approval"


@pytest.mark.skipif(os.name != 'posix', reason='POSIX file modes')
def test_embedded_init_is_private_with_default_umask(tmp_path):
    root = tmp_path / "embedded"
    old = os.umask(0o022)
    try:
        host.init(root)
    finally:
        os.umask(old)
    assert (root / "token").stat().st_mode & 0o777 == 0o600
    assert host.read_token(root)


def test_protocol_probe():
    assert sample_trace()["checks"] == {
        "external": "worker_denied", "gate": "EXPLICIT_REQUEST",
        "restart": True, "reservation": True, "attempt": True,
        "wrong_attempt": False, "reviewed": True, "unbound": False}
    assert not dispatcher_gone(json.dumps(["unknown", 123, "fake"]))


def test_http_receipt_holds_a_reobserved_reply_even_after_restart(desk):
    cmd = lambda **kw: host.call(*desk, "/v1/team", kw)
    key = cmd(**MSG)["case_id"]
    cmd(action="approve", case_id=key)
    task = cmd(action="dispatch", case_id=key)
    cmd(action="complete", case_id=key, task_id=task["task_id"], summary="The team reviewed version two.")
    queued = cmd(action="review", case_id=key)
    fields = {k: queued[k] for k in ("request_id", "room", "case_id", "body")}
    wrong = cmd(action="receipt", **dict(fields, room="external"), status="sent")
    assert wrong["state"] == "awaiting_receipt"
    inspector = TeamService(desk[0]).ingress
    assert not inspector.is_recent_outbound_echo("demo", "internal", fields["body"])
    for _ in range(2):
        assert cmd(action="receipt", **fields, status="sent")["state"] == "send_recorded"
    repeated = dict(MSG, message_id="reobserved", text=fields["body"]+"\nQuote Alex's message: earlier")
    result = TeamService(desk[0]).command(repeated)
    assert result["state"] == "withheld"
    assert result["receipt"]["decision"] == "outbound_echo_candidate"
    assert len(cmd(action="list")) == 1
