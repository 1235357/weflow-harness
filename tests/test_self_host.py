"""Exercise the actual self-host CLI in an empty home, with loopback HTTP only."""
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from threading import Thread
import time

import pytest


HOST = Path(__file__).resolve().parents[1] / "deploy" / "host.py"
CHAT = "/v1/chat/completions"
LOOPBACK = "127.0.0.1"


def question(text, **extra):
    return {"messages": [{"role": "user", "content": text}], **extra}


class LocalSite:
    def __init__(self, home):
        self.home = home
        self.state = home / ".local/share/weflow-harness"
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("WEFLOW_")}
        self.env.update(HOME=str(home), USERPROFILE=str(home), PYTHONUTF8="1")
        self.port = 0

    def command(self, *args):
        # The Windows venv redirector would put the HTTP process in a grandchild.
        python = getattr(sys, "_base_executable", None) if os.name == "nt" else None
        return [python or sys.executable, "-I", "-B", "-X", "utf8", str(HOST),
                "--port", str(self.port or 8790), *map(str, args)]

    def cli(self, *args):
        result = subprocess.run(self.command(*args), cwd=self.home, env=self.env,
                                capture_output=True, encoding="utf-8", timeout=30, check=True)
        return json.loads(result.stdout)

    @property
    def token(self):
        return (self.state / "token").read_text(encoding="ascii").strip()

    def request(self, path, payload=None, *, login=True, auth=None):
        headers = {"Content-Type": "application/json"}
        if login:
            headers["Authorization"] = auth or "Bearer " + self.token
        conn = HTTPConnection(LOOPBACK, self.port, timeout=5)
        try:
            if payload is None:
                conn.request("GET", path, headers=headers)
            else:
                conn.request("POST", path, body=json.dumps(payload).encode(), headers=headers)
            response = conn.getresponse()
            assert response.getheader("Cache-Control") == "no-store"
            return response.status, json.load(response)
        finally:
            conn.close()

    @contextmanager
    def running(self):
        with socket.socket() as sock:
            sock.bind((LOOPBACK, 0))
            self.port = sock.getsockname()[1]
        child = subprocess.Popen(self.command("run"), cwd=self.home, env=self.env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                 encoding="utf-8")
        try:
            deadline = time.monotonic() + 15
            while child.poll() is None and time.monotonic() < deadline:
                try:
                    status, info = self.request("/health")
                except ConnectionRefusedError:
                    time.sleep(0.05)
                    continue
                assert status == 200 and info["pid"] == child.pid
                yield info
                return
            if child.poll() is not None:
                pytest.fail(child.stderr.read())
            pytest.fail("Loopback service did not become ready")
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            child.stderr.close()


@pytest.fixture
def site(tmp_path):
    local = LocalSite(tmp_path)
    assert local.cli("init")["other_project"] == "withheld"
    return local


def test_host_requires_token_and_keeps_profile_and_scope_fixed(site):
    token = site.token
    assert len(token) >= 32
    if os.name == "posix":
        assert site.state.stat().st_mode & 0o077 == 0
        assert (site.state / "token").stat().st_mode & 0o077 == 0
    with site.running() as health:
        assert health["mode"] == "extractive"
        proof = site.cli("verify")
        assert proof["unauthenticated"] == 401
        assert proof["probe"] == {"pickup": "Thursday", "wholesale": "withheld",
                                  "other_project": "withheld"}
        for path, payload in [("/health", None), ("/v1/models", None), ("/check", None),
                              (CHAT, question("pickup"))]:
            assert site.request(path, payload, login=False)[0] == 401
            assert site.request(path, payload, auth="Bearer incorrect")[0] == 401
        status, models = site.request("/v1/models")
        assert status == 200
        assert [model["id"] for model in models["data"]] == ["weflow-rag-client"]
        for override in [{"project_id": "other"}, {"caller_role": "sales"}, {"role": "dev"},
                         {"model": "weflow-agent-publisher"}, {"model": "weflow-rag-dev"},
                         {"stream": True}, {"tools": []}]:
            assert site.request(CHAT, question("pickup", **override))[0] == 400
        for role in ("system", "assistant", "tool"):
            assert site.request(CHAT, {"messages": [{"role": role, "content": "pickup"}]})[0] == 400
        assert site.request(CHAT, question("x" * 4097))[0] == 400
        assert site.request(CHAT, question("x" * 33000))[0] == 413


def assert_missing(result):
    proof = result["x_weflow_harness"]
    assert proof["abstained"] is True
    assert proof["citations"] == []
    assert proof["zero_llm_tokens_burned"] is True


def assert_found(result, text):
    proof = result["x_weflow_harness"]
    assert proof["abstained"] is False
    assert proof["citations"]
    assert text in result["choices"][0]["message"]["content"]


def test_replace_shorter_file_then_restart(site):
    original_token = site.token
    file = site.home / "field notes.md"
    file.write_text(("Parcel handling. " * 45) + "\n\nMagnolia closes Monday.", encoding="utf8")
    other = site.home / "other.txt"
    other.write_text("Dahlia closes Tuesday.", encoding="utf8")
    with site.running():
        assert site.cli("ingest", file)["inserted"] > 1
        site.cli("ingest", other)
        assert_found(site.cli("ask", "magnolia"), "Monday")
        file.write_text("Camellia closes Friday.", encoding="utf8")
        assert site.cli("ingest", file)["inserted"] == 1
        assert_missing(site.cli("ask", "magnolia"))
        assert_found(site.cli("ask", "camellia"), "Friday")
        # A search can hide orphaned entries. Check both persisted tables directly.
        with closing(sqlite3.connect(site.state / "rag.db")) as db:
            assert db.execute("SELECT COUNT(*) FROM rag_chunks").fetchone() == (2,)
            assert db.execute("SELECT COUNT(*) FROM rag_fts").fetchone() == (2,)
            assert db.execute("SELECT 1 FROM rag_fts WHERE rag_fts MATCH 'magnolia'").fetchone() is None
    with site.running():
        assert original_token == site.token
        assert_missing(site.cli("ask", "magnolia"))
        assert_missing(site.cli("ask", "quartzite"))
        assert_found(site.cli("ask", "camellia"), "Friday")
        assert_found(site.cli("ask", "dahlia"), "Tuesday")


def test_loopback_model_only_gets_supported_questions(site):
    calls = []

    class FakeModel(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            calls.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            data = json.dumps({"choices": [{"message": {"content": "Friday [C1]"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer((LOOPBACK, 0), FakeModel) as model:
        worker = Thread(target=model.serve_forever, daemon=True)
        worker.start()
        try:
            config = {"base_url": f"http://{LOOPBACK}:{model.server_port}/v1", "model": "fixture"}
            (site.state / "model.json").write_text(json.dumps(config), encoding="utf8")
            memo = site.home / "memo.txt"
            memo.write_text("Camellia closes Friday.", encoding="utf8")
            site.cli("ingest", memo)
            with site.running() as health:
                assert health["mode"] == "local-model"
                assert_missing(site.cli("ask", "quartzite"))
                assert site.request(CHAT, question("camellia", project_id="other"))[0] == 400
                assert calls == []
                reply = site.cli("ask", "camellia")
                assert_found(reply, "Friday [C1]")
                assert reply["x_weflow_harness"]["zero_llm_tokens_burned"] is False
                [(path, body)] = calls
                assert path == CHAT and body["model"] == "fixture"
                assert "Camellia closes Friday." in body["messages"][-1]["content"]
        finally:
            model.shutdown()
            worker.join(timeout=5)
