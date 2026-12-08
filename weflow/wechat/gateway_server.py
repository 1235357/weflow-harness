"""Pure stdlib HTTP Gateway Server compatible with GrassGatewayAdapter + extended Super-Driver routes."""
from __future__ import annotations

import json
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .driver import WeChatSuperDriver
from .models import WeChatError


class _GatewayHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], handler_cls: type[BaseHTTPRequestHandler], driver: WeChatSuperDriver, api_key: str) -> None:
        self.driver = driver
        self.api_key = api_key
        super().__init__(server_address, handler_cls)


class _WeChatGatewayHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, payload: Any) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _check_auth(self) -> bool:
        expected = getattr(self.server, "api_key", "")
        if not expected:
            return True
        provided = self.headers.get("X-API-Key", "")
        if provided != expected:
            self._send_json(401, {"detail": "invalid or missing API key"})
            return False
        return True

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        body = self.rfile.read(length).decode("utf-8")
        return json.loads(body) if body.strip() else {}

    def _handle_exc(self, exc: Exception) -> None:
        if isinstance(exc, WeChatError):
            self._send_json(exc.status_code, {"detail": exc.detail, "code": exc.code})
            return
        if isinstance(exc, (KeyError, ValueError, json.JSONDecodeError)):
            self._send_json(422, {"detail": str(exc), "code": "invalid_request"})
            return
        self._send_json(500, {"detail": f"{type(exc).__name__}: {exc}", "code": "internal_error"})

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = {k: v[0] for k, v in urllib.parse.parse_qs(parsed.query).items() if v}
        drv: WeChatSuperDriver = self.server.driver  # type: ignore[attr-defined]
        try:
            if path == "/health":
                self._send_json(200, drv.health())
                return
            if not self._check_auth():
                return

            if path == "/api/v1/status":
                self._send_json(200, drv.status())
            elif path == "/api/v1/capabilities":
                self._send_json(200, {"capabilities": drv.list_capabilities(category=qs.get("category"))})
            elif path == "/api/v1/chats":
                self._send_json(200, drv.list_chats())
            elif path == "/api/v1/chat/current":
                self._send_json(200, drv.get_current_chat())
            elif path == "/api/v1/chat/info":
                chat = qs.get("chat", "")
                if not chat:
                    self._send_json(422, {"detail": "query param `chat` is required"})
                    return
                self._send_json(200, drv.get_chat_info(chat))
            elif path == "/api/v1/messages/recent":
                chat = qs.get("chat") or (drv.watch_chats[0] if drv.watch_chats else "")
                if not chat:
                    self._send_json(400, {"detail": "no chat specified and no watch_chats configured"})
                    return
                limit = int(qs.get("limit", "12"))
                self._send_json(200, drv.read_visible_messages(chat, limit=limit))
            elif path == "/api/v1/windows":
                self._send_json(200, drv.list_popout_windows())
            elif path == "/api/v1/events":
                evs = drv.store.list_events(status=qs.get("status"), limit=int(qs.get("limit", "50")))
                self._send_json(200, {"events": evs})
            elif path == "/api/v1/contacts":
                items = drv.list_contacts(query=qs.get("query", ""))
                self._send_json(200, {"contacts": items, "count": len(items)})
            elif path == "/api/v1/friends/requests":
                reqs = drv.list_friend_requests()
                self._send_json(200, {"requests": reqs, "count": len(reqs)})
            elif path == "/api/v1/moments":
                posts = drv.read_moments(limit=int(qs.get("limit", "10")))
                self._send_json(200, {"posts": posts, "count": len(posts)})
            elif path == "/api/v1/audit":
                logs = drv.audit_log(limit=int(qs.get("limit", "100")))
                self._send_json(200, {"audit": logs, "count": len(logs)})
            else:
                self._send_json(404, {"detail": f"Unknown route: {path}"})
        except Exception as exc:
            self._handle_exc(exc)

    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlsplit(self.path).path.rstrip("/") or "/"
        if not self._check_auth():
            return
        drv: WeChatSuperDriver = self.server.driver  # type: ignore[attr-defined]
        try:
            body = self._read_json()
            if path == "/api/v1/mode":
                self._send_json(200, drv.set_mode(body["mode"]))
            elif path == "/api/v1/pause":
                self._send_json(200, drv.pause())
            elif path == "/api/v1/receiver/bootstrap":
                self._send_json(200, drv.bootstrap_receiver(body.get("chats")))
            elif path == "/api/v1/receiver/poll":
                chats = [body["chat"]] if body.get("chat") else body.get("chats")
                self._send_json(200, drv.poll_new_messages(chats))
            elif path == "/api/v1/chats/window/open":
                self._send_json(200, drv.open_popout_window(body["chat"]))
            elif path == "/api/v1/chats/window/close":
                self._send_json(200, drv.close_popout_window(body["chat"]))
            elif path == "/api/v1/send":
                self._send_json(
                    200,
                    drv.send_text(
                        chat=body["chat"],
                        text=body["text"],
                        at=body.get("at"),
                        client_request_id=body.get("client_request_id"),
                        dry_run=bool(body.get("dry_run", False)),
                        allow_foreground=bool(body.get("allow_foreground", False)),
                    ),
                )
            elif path == "/api/v1/send/media":
                kind = str(body.get("kind") or "file")
                if kind == "image":
                    out = drv.send_image(body["chat"], body["file_path"], caption=body.get("caption", ""), allow_foreground=bool(body.get("allow_foreground", False)), dry_run=bool(body.get("dry_run", False)))
                else:
                    out = drv.send_file(body["chat"], body["file_path"], caption=body.get("caption", ""), allow_foreground=bool(body.get("allow_foreground", False)), dry_run=bool(body.get("dry_run", False)))
                self._send_json(200, out)
            elif path == "/api/v1/messages/quote":
                self._send_json(200, drv.quote_reply(body["chat"], body["target_msg_id"], body["text"], allow_foreground=bool(body.get("allow_foreground", False))))
            elif path == "/api/v1/messages/recall":
                self._send_json(200, drv.recall_message(body["chat"], body["msg_id"], approval_token=body.get("approval_token", "")))
            elif path == "/api/v1/messages/forward":
                self._send_json(200, drv.forward_message(body["source_chat"], body["target_chat"], body["msg_id"]))
            elif path == "/api/v1/friends/accept":
                self._send_json(200, drv.accept_friend_request(body["request_id"], approval_token=body.get("approval_token", "")))
            elif path == "/api/v1/groups/create":
                self._send_json(200, drv.create_group(body["members"], name=body.get("name", ""), approval_token=body.get("approval_token", "")))
            elif path == "/api/v1/groups/announcement":
                self._send_json(200, drv.set_group_announcement(body["group"], body["announcement"], approval_token=body.get("approval_token", "")))
            elif path == "/api/v1/moments/like":
                self._send_json(200, drv.like_moment(body["post_id"]))
            elif path == "/api/v1/moments/publish":
                self._send_json(200, drv.publish_moment(body["text"], image_paths=body.get("image_paths"), approval_token=body.get("approval_token", "")))
            elif path == "/api/v1/approvals/issue":
                self._send_json(200, drv.issue_approval_token(body["action"], body["target"], body["approver"]))
            elif path.startswith("/api/v1/events/") and path.endswith("/ack"):
                ev_id = path.split("/")[4]
                ev = drv.store.ack_event(ev_id)
                if ev is None:
                    self._send_json(404, {"detail": "event not found"})
                    return
                self._send_json(200, {"event_id": ev_id, "status": ev["status"], "status_changed": ev["status_changed"]})
            elif path.startswith("/api/v1/events/") and path.endswith("/complete"):
                ev_id = path.split("/")[4]
                ev = drv.store.complete_event(ev_id)
                if ev is None:
                    self._send_json(404, {"detail": "event not found"})
                    return
                self._send_json(200, {"event_id": ev_id, "status": ev["status"], "status_changed": ev["status_changed"]})
            else:
                self._send_json(404, {"detail": f"Unknown route: {path}"})
        except Exception as exc:
            self._handle_exc(exc)


class WeChatGatewayServer:
    """Runnable HTTP gateway server wrapping ``WeChatSuperDriver`` with thread lifecycle."""

    def __init__(self, driver: WeChatSuperDriver, *, host: str = "127.0.0.1", port: int = 8765, api_key: str = "") -> None:
        self.driver = driver
        self._httpd = _GatewayHTTPServer((host, port), _WeChatGatewayHandler, driver=driver, api_key=api_key)
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return int(self._httpd.server_address[1])

    @property
    def base_url(self) -> str:
        host = str(self._httpd.server_address[0])
        return f"http://{host}:{self.port}"

    def start(self) -> WeChatGatewayServer:
        if self._thread is not None:
            return self
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="weflow-wechat-gateway", daemon=True)
        self._thread.start()
        return self

    def serve_forever(self) -> None:
        self._httpd.serve_forever()

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def __enter__(self) -> WeChatGatewayServer:
        return self.start()

    def __exit__(self, *_: Any) -> None:
        self.stop()
