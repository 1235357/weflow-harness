"""One-tenant loopback service for a trusted Linux user. See DEPLOY.md."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
from urllib import error, request
from urllib.parse import urlsplit

# Use this checkout, including when the operator has another WeFlow installed.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from deploy.inbox import Inbox
from weflow.orchestration.team_service import TeamService, render_team
from weflow.orchestration.reconnect_trace import render_reconnect
from weflow import __version__
from weflow.rag.engine import HybridRAGStore
from weflow.harness_proxy import HarnessedAgentProxy

PROFILE = "weflow-rag-client"
LOOPBACK = "127.0.0.1"
STATE = Path.home() / ".local/share/weflow-harness"
MAX_BODY = 32_768


def store(root):
    # Desktop and user-manager environment variables must not silently enable egress.
    for key in tuple(os.environ):
        if key.lower().endswith("_proxy") or key.startswith(("WEFLOW_LLM_", "WEFLOW_EMBEDDING_")):
            os.environ.pop(key)
    return HybridRAGStore(db_path=root / "rag.db")


def init(root):
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10+ required")
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE VIRTUAL TABLE probe USING fts5(text)")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink() or (os.name == "posix" and (root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077)):
        raise SystemExit("Use an owner-only state directory (0700)")
    path = root / "token"
    if not path.exists():
        # Also protect callers that embed init() without main()'s restrictive umask.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as output:
            output.write(secrets.token_urlsafe(32) + "\n")
    read_token(root)
    store(root)


def read_token(root):
    path = root / "token"
    if path.is_symlink() or (os.name == "posix" and path.stat().st_mode & 0o077):
        raise SystemExit("Use a private token file (0600)")
    token = path.read_text("ascii").strip()
    if len(token) < 32 or not token.isprintable():
        raise SystemExit("Invalid local service token")
    return token


def make_proxy(root):
    rag = store(root)
    options = {}
    path = root / "model.json"
    if path.exists():
        # External model hosting requires an explicit change of trust boundary.
        cfg = json.loads(path.read_text(encoding="utf8"))
        url = urlsplit(cfg["base_url"])
        if (url.scheme != "http" or url.hostname != LOOPBACK or not url.port or url.path != "/v1"
                or url.username is not None or url.query or url.fragment or not cfg["model"].strip()):
            raise ValueError("Local model URL must be http://127.0.0.1:PORT/v1")
        options = dict(upstream_base_url=cfg["base_url"], upstream_model=cfg["model"],
                       upstream_api_key=cfg.get("api_key", ""))
    return HarnessedAgentProxy(rag_store=rag, **options)


def question(text):
    return {"model": PROFILE, "messages": [{"role": "user", "content": text}]}


def answer(proxy, data):
    if not isinstance(data, dict) or set(data) - {"model", "messages", "stream"}:
        raise ValueError
    if data.get("model", PROFILE) != PROFILE or data.get("stream", False) is not False:
        raise ValueError
    messages = data.get("messages")
    if not isinstance(messages, list) or len(messages) != 1 or not isinstance(messages[0], dict):
        raise ValueError
    text = messages[0].get("content")
    if not isinstance(text, str) or not text.strip() or len(text) > 4096 or messages != question(text)["messages"]:
        raise ValueError
    # The server owns both scope and profile. Never forward an arbitrary client body.
    return proxy.chat_completions(dict(question(text), project_id="team"))


def probe():
    """A real FTS5 search over three synthetic records, without a model or tenant data."""
    with tempfile.TemporaryDirectory() as folder:
        rag = store(Path(folder))
        for project, domain, text in [
            ("team", "public_client", "Parcel pickup starts on Thursday."),
            ("team", "private_company", "Wholesale cost sheet for staff."),
            ("other", "public_client", "Sequoia replacement parts."),
        ]:
            rag.ingest_text(project_id=project, domain=domain, content=text, title="Memo", source_path="probe://" + domain)
        proxy = HarnessedAgentProxy(rag_store=rag)
        def check(q):
            return answer(proxy, question(q))
        hit, hidden, other = map(check, ["pickup", "wholesale", "sequoia"])
        proof = hit["x_weflow_harness"]
        if (proof["abstained"] or not proof["citations"] or "Thursday" not in hit["choices"][0]["message"]["content"]
                or not all(o["x_weflow_harness"]["abstained"] and not o["x_weflow_harness"]["citations"]
                           for o in (hidden, other))):
            raise RuntimeError("Scope checks failed")
        return {"pickup": "Thursday", "wholesale": "withheld", "other_project": "withheld"}


def unique_fields(items):
    data = dict(items)
    if len(items) != len(data):
        raise ValueError("Repeated key")
    return data


def server(root, port):
    token = read_token(root)
    proxy = make_proxy(root)
    inbox = Inbox(root)
    team = TeamService(root)
    sample = render_team((ROOT / "deploy" / "team.html").read_text("utf8"))
    reconnect = render_reconnect((ROOT / "deploy" / "reconnect.html").read_text("utf8"))
    page = (ROOT / "deploy" / "console.html").read_text("utf8")
    views = {"/": page, "/team": sample, "/reconnect": reconnect}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(15)

        def reply(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            auth = self.headers.get_all("Authorization", [])
            if len(auth) == 1 and hmac.compare_digest(auth[0].encode(), ("Bearer " + token).encode()):
                return True
            self.reply(401, {"error": "Bearer token required"})
            return False

        def do_GET(self):
            if self.path in views:
                # Only a static shell. Never interpolate credentials or document data.
                if self.headers.get("Host", "").partition(":")[0] not in {"127.0.0.1", "localhost"}:
                    return self.reply(400, {"error": "Use a loopback URL"})
                nonce = secrets.token_hex(16)
                body = views[self.path].replace("__NONCE__", nonce).encode("utf8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy",
                    f"default-src 'none'; connect-src 'self'; style-src 'nonce-{nonce}'; "
                    f"script-src 'nonce-{nonce}'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if not self.allowed():
                return
            if self.path == "/health":
                self.reply(200, {"ok": True, "version": __version__, "pid": os.getpid(),
                                 "mode": "local-model" if proxy.upstream_base_url else "extractive"})
            elif self.path.startswith("/v1/inbox/"):
                try:
                    self.reply(*inbox.lookup(self.path.removeprefix("/v1/inbox/")))
                except ValueError:
                    self.reply(400, {"error": "Invalid request ID"})
                except sqlite3.Error:
                    self.reply(503, {"error": "Inbox unavailable"})
            elif self.path == "/v1/team/check":
                from weflow.orchestration.team_service import sample_trace
                self.reply(200, sample_trace()["checks"])
            elif self.path == "/v1/models":
                models = proxy.list_models()
                models["data"] = [m for m in models["data"] if m["id"] == PROFILE]
                self.reply(200, models)
            elif self.path == "/check":
                try:
                    result = probe()
                except Exception:
                    return self.reply(500, {"error": "local probe failed"})
                self.reply(200, result)
            else:
                self.reply(404, {"error": "unknown route"})

        def do_POST(self):
            if not self.allowed():
                return
            if self.path not in ("/v1/chat/completions", "/v1/inbox", "/v1/team"):
                return self.reply(404, {"error": "unknown route"})
            try:
                if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                    raise ValueError
                size = int(self.headers["Content-Length"])
                if not 0 < size <= MAX_BODY:
                    return self.reply(413, {"error": "expected 1 to 32768 bytes"})
                if self.headers.get_content_type() != "application/json":
                    return self.reply(415, {"error": "expected application/json"})
                data = json.loads(self.rfile.read(size).decode("utf8"), object_pairs_hook=unique_fields)
                if self.path == "/v1/team":
                    try:
                        return self.reply(200, team.command(data))
                    except (ValueError, TypeError, PermissionError, KeyError):
                        return self.reply(400, {"error": "Invalid command, scope or case state"})
                    except sqlite3.Error:
                        return self.reply(503, {"error": "Team ledger unavailable"})
                if self.path == "/v1/inbox":
                    return self.reply(*inbox.submit(data, lambda text: answer(proxy, question(text))))
                result = answer(proxy, data)
            except (ValueError, RecursionError):
                return self.reply(400, {"error": "Check the request fields and message length"})
            except Exception:
                return self.reply(502, {"error": "could not complete the local query"})
            self.reply(200, result)

    return ThreadingHTTPServer((LOOPBACK, port), Handler)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(root, port, path, data=None, *, authenticated=True):
    headers = {"Content-Type": "application/json"}
    if authenticated:
        headers["Authorization"] = "Bearer " + read_token(root)
    req = request.Request(f"http://{LOOPBACK}:{port}{path}", headers=headers,
                          data=json.dumps(data).encode() if data is not None else None)
    with request.build_opener(request.ProxyHandler({}), NoRedirect).open(req, timeout=135) as resp:
        return json.load(resp)


def ingest(root, path, text):
    """An existing source cannot leave stale trailing chunks after a shorter reimport."""
    if not text.strip():
        raise SystemExit("Empty input")
    source = "file://" + hashlib.sha256(str(path).encode()).hexdigest()
    store(root)
    # Ingest in a staging store, then replace all chunks for this file atomically.
    with tempfile.TemporaryDirectory(dir=root) as folder:
        temp = store(Path(folder))
        result = temp.ingest_text(project_id="team", domain="public_client", source_path=source,
                                  content=text, title=path.name, provenance="user_fact")
        with closing(sqlite3.connect(root / "rag.db", timeout=15)) as db, db:
            db.execute("ATTACH DATABASE ? AS fresh", (str(temp.db_path),))
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM main.rag_fts WHERE chunk_id IN "
                       "(SELECT chunk_id FROM main.rag_chunks WHERE source_path=?)", (source,))
            db.execute("DELETE FROM main.rag_chunks WHERE source_path=?", (source,))
            db.execute("INSERT INTO main.rag_chunks SELECT * FROM fresh.rag_chunks")
            db.execute("INSERT INTO main.rag_fts (chunk_id,fts_tokens) SELECT chunk_id,fts_tokens FROM fresh.rag_chunks")
    return result


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8790)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "run", "verify", "team", "team-check"):
        sub.add_parser(name)
    sub.add_parser("ingest").add_argument("file", type=Path)
    sub.add_parser("ask").add_argument("question", nargs="?")
    submit = sub.add_parser("submit")
    submit.add_argument("request_id")
    submit.add_argument("question", nargs="?")
    sub.add_parser("lookup").add_argument("request_id")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("choose a non-privileged port")
    if args.command == "ingest":
        path = args.file.resolve(strict=True)
        if path.suffix.lower() not in {".md", ".txt"}:
            parser.error("provide a trusted UTF-8 .md or .txt file")
        text = path.read_text("utf-8-sig")
    if args.command in ("init", "run", "ingest"):
        init(STATE)
        os.chdir(STATE)
    if args.command == "run":
        request.install_opener(request.build_opener(request.ProxyHandler({}), NoRedirect))
        with server(STATE, args.port) as http:
            http.serve_forever()
        return
    if args.command == "init":
        result = probe()
    elif args.command in ("team", "team-check"):
        try:
            if args.command == "team":
                result = call(STATE, args.port, "/v1/team", json.loads(input(), object_pairs_hook=unique_fields))
            else:
                result = call(STATE, args.port, "/v1/team/check")
                if result != {"external": "worker_denied", "gate": "EXPLICIT_REQUEST",
                              "restart": True, "reservation": True, "attempt": True, "wrong_attempt": False,
                              "reviewed": True, "unbound": False}:
                    raise SystemExit("Unexpected workflow result")
        except (ValueError, EOFError, error.HTTPError):
            raise SystemExit("Check service version, permissions, command and case state")
    elif args.command == "ingest":
        result = ingest(STATE, path, text)
    elif args.command in ("submit", "lookup"):
        try:
            Inbox.check(args.request_id)
        except ValueError:
            parser.error("Use a short request ID starting with a letter or digit")
        try:
            if args.command == "submit":
                line = args.question if args.question is not None else input()
                result = call(STATE, args.port, "/v1/inbox", {"request_id": args.request_id, "question": line})
            else:
                result = call(STATE, args.port, "/v1/inbox/" + args.request_id)
        except error.HTTPError as exc:
            print(json.dumps(json.load(exc), ensure_ascii=False))
            raise SystemExit(1)
    elif args.command == "ask":
        line = args.question if args.question is not None else input()
        result = call(STATE, args.port, "/v1/chat/completions", question(line))
    else:
        try:
            call(STATE, args.port, "/health", authenticated=False)
        except error.HTTPError as e:
            if e.code != 401:
                raise
        else:
            raise SystemExit("Missing token was accepted")
        result = call(STATE, args.port, "/health")
        if not result.get("ok") or result.get("version") != __version__:
            raise SystemExit("Unexpected server version")
        result["probe"] = call(STATE, args.port, "/check")
        if result["probe"] != {"pickup":"Thursday", "wholesale":"withheld", "other_project":"withheld"}:
            raise SystemExit("Unexpected scope check")
        result["unauthenticated"] = 401
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
