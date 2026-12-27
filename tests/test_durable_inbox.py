"""Exercise durable local answers. No remote calls or external chat."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3
from threading import Event
from urllib.request import urlopen

import pytest

from deploy.inbox import Inbox
from test_self_host import site  # noqa: F401


def test_console_and_receipts_survive_restart(site):
    memo = site.home / "memo.txt"
    memo.write_text("Camellia closes Friday.", encoding="utf8")
    site.cli("ingest", memo)
    data = {"request_id": "desk-1", "question": "camellia"}
    with site.running():
        with urlopen(f"http://127.0.0.1:{site.port}/", timeout=5) as resp:
            page = resp.read().decode()
            assert site.token not in page and "__NONCE__" not in page
            assert "frame-ancestors 'none'" in resp.headers["Content-Security-Policy"]
            assert "localStorage" not in page and "innerHTML" not in page
        assert site.request("/v1/inbox", data, login=False)[0] == 401
        assert site.request("/v1/inbox/desk-1", login=False)[0] == 401
        for extra in [{"project_id":"other"}, {"request_id":"bad/key"}, {"role":"admin"}, {"question":" "}]:
            assert site.request("/v1/inbox", {**data, **extra})[0] == 400
        assert site.request("/v1/inbox/desk-1")[0] == 404
        saved = site.cli("submit", "desk-1", "camellia")
        assert saved["state"] == "ready" and "Friday" in saved["answer"] and saved["citations"]
        assert site.request("/v1/inbox", data) == (200, saved)
        assert site.request("/v1/inbox", {**data, "question": "different"})[0] == 409
        assert site.cli("submit", "desk-2", "coelacanth")["state"] == "withheld"
    memo.write_text("Camellia closes Sunday.", encoding="utf8")
    site.cli("ingest", memo)
    with site.running():
        assert site.cli("lookup", "desk-1") == saved
        assert site.cli("submit", "desk-1", "camellia") == saved
        assert "Sunday" in site.cli("submit", "desk-3", "camellia")["answer"]


def test_inflight_is_claimed_once_even_on_race(tmp_path):
    box = Inbox(tmp_path)
    data = {"request_id":"desk-1", "question":"pickup"}
    waiting, done = Event(), Event()
    calls = []
    def backend(text):
        calls.append(text)
        waiting.set()
        assert done.wait(8)
        return {"x_weflow_harness":{"abstained":False,"citations":["C1"]},
                "choices":[{"message":{"content":"Thursday"}}]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(box.submit, data, backend)
        assert waiting.wait(5)
        try:
            code, body = pool.submit(box.submit, data, backend).result(timeout=5)
            assert code == 202 and body["state"] == "pending"
            assert box.lookup("desk-1") == (code, body)
        finally:
            done.set()
        saved = first.result(timeout=5)
    assert saved[0] == 200 and box.submit(data, backend) == saved
    assert calls == ["pickup"]
    with closing(sqlite3.connect(box.db)) as db, db:
        db.execute("UPDATE requests SET created=0")
    assert box.lookup("desk-1")[0] == 410
    assert box.submit(data, backend)[0] == 410
    with closing(sqlite3.connect(box.db)) as db:
        assert db.execute("SELECT reply FROM requests").fetchone() == (None,)
    assert calls == ["pickup"]


def test_crash_and_uncertain_result_never_retry_automatically(tmp_path):
    data = {"request_id":"desk-1", "question":"pickup"}
    def disconnect(text):
        raise ConnectionError("no response")
    def crash(text):
        raise SystemExit
    box = Inbox(tmp_path)
    result = box.submit(data, disconnect)
    assert result == (502, {"request_id":"desk-1","state":"unconfirmed"})
    assert box.submit(data, crash) == result
    attempt = {**data, "request_id":"desk-2"}
    with pytest.raises(SystemExit):
        box.submit(attempt, crash)
    assert Inbox(tmp_path).submit(attempt, crash)[0] == 202


def test_blank_reply_is_never_reported_as_ready(tmp_path):
    def blank(_):
        return {"x_weflow_harness": {"abstained": False, "citations": ["C1"]},
                "choices": [{"message": {"content": "  "}}]}
    assert Inbox(tmp_path).submit({"request_id":"small", "question":"pickup"}, blank) == (
        502, {"request_id":"small", "state":"unconfirmed"})
