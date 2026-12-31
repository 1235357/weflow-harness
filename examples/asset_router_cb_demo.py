"""Offline runnable demo of the R42 unified asset router, vision circuit breaker, MCP 404 retry, and poller backoff."""
from __future__ import annotations

import json
from pathlib import Path
import random
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from weflow.agentops.asset_router_cb import (
    BoundedPollerBackoff,
    LocalVisionCircuitBreaker,
    McpHttpResponse,
    McpSessionRetryClient,
    UnifiedProjectAssetRouter,
    WINDOW_MISSING_TOKEN,
)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="weflow-asset-cb-") as tmp:
        root = Path(tmp)
        src_dir = root / "incoming"
        src_dir.mkdir()
        sample_doc = src_dir / "studio_hero_notes.txt"
        sample_doc.write_text("Approved 16:9 hero banner dimensions.", encoding="utf-8")

        # 1. Unified project asset router (fail-closed scope + 0600 atomic copy + SHA-256 dedup).
        with UnifiedProjectAssetRouter(
            inbox_root=root / "project-inbox",
            db_path=root / "router.sqlite3",
            authorized_rooms=("eng-ops",),
            room_project_bindings={"eng-ops": ("studio",)},
            allowed_source_roots=(src_dir,),
        ) as router:
            routed = router.route_asset(
                source_path=sample_doc,
                room="group:eng-ops",
                enterprise_access=1,
                isolated=0,
                caption="Studio hero banner layout",
            )
            blocked = router.route_asset(
                source_path=sample_doc,
                room="client:external",
                enterprise_access=1,
                isolated=0,
            )

        # 2. Local vision 3-state circuit breaker (2 failures -> 300s open -> half-open recovery).
        now = [1000.0]
        fail_calls = [0]

        def vision_transport(_url: str, _payload: dict, _timeout: float) -> dict:
            fail_calls[0] += 1
            if fail_calls[0] <= 2:
                raise TimeoutError("local vision server unavailable")
            return {"vision_caption": "Clean 16:9 gallery card preview", "visual_intent": "project_design"}

        breaker = LocalVisionCircuitBreaker(transport=vision_transport, clock=lambda: now[0])
        breaker.analyze_media(image_bytes=b"img-1")
        breaker.analyze_media(image_bytes=b"img-2")
        calls_when_opened = fail_calls[0]
        short_circuited = breaker.analyze_media(image_bytes=b"img-3")
        calls_during_open = fail_calls[0] - calls_when_opened
        now[0] += 301.0
        recovered = breaker.analyze_media(image_bytes=b"img-4")

        # 3. MCP stale-session HTTP 404 single-retry discovery refresh.
        active_sid = ["sid-0"]
        init_n = [0]

        def mcp_post(_url: str, headers: dict, payload: dict) -> McpHttpResponse:
            m = payload["method"]
            if m == "initialize":
                init_n[0] += 1
                active_sid[0] = f"sid-{init_n[0]}"
                return McpHttpResponse(200, {"Mcp-Session-Id": active_sid[0]}, {"result": {}})
            if m == "notifications/initialized":
                return McpHttpResponse(202, {}, "")
            if headers.get("Mcp-Session-Id") != active_sid[0]:
                return McpHttpResponse(404, {}, "Session expired")
            return McpHttpResponse(200, {}, {"result": {"tools": [{"name": "forge_status"}]}})

        mcp = McpSessionRetryClient(post_fn=mcp_post)
        mcp.connect_or_refresh("http://127.0.0.1:18411/mcp")
        active_sid[0] = "expired-after-restart"
        refreshed = mcp.connect_or_refresh("http://127.0.0.1:18411/mcp", reuse_session=True)

        # 4. Bounded exponential poller backoff with deterministic jitter + instant reset.
        poller = BoundedPollerBackoff(base_interval_s=3.0, jitter_ratio=0.1, rng=random.Random(7))
        logged_in = [False]

        def read_chat(_room: str) -> list[dict]:
            if not logged_in[0]:
                raise RuntimeError(WINDOW_MISSING_TOKEN)
            return []

        delays = [poller.poll_cycle(("eng-ops", "design"), read_chat).backoff_s for _ in range(3)]
        logged_in[0] = True
        reset_cycle = poller.poll_cycle(("eng-ops", "design"), read_chat)

        print(
            json.dumps(
                {
                    "router_authorized": {"decision": routed.decision, "bucket": routed.project_bucket},
                    "router_isolated_client": {"decision": blocked.decision, "reason": blocked.reason},
                    "vision_cb_cooldown": {
                        "error": short_circuited.error,
                        "transport_calls_during_open": calls_during_open,
                    },
                    "vision_cb_recovered": {
                        "state": recovered.state,
                        "visual_intent": recovered.visual_intent,
                    },
                    "mcp_404_refresh": {
                        "connected": refreshed.connected,
                        "retried_on_404": refreshed.retried_on_404,
                        "session_id": refreshed.session_id,
                    },
                    "poller_backoff_s": delays,
                    "poller_reset_s": reset_cycle.backoff_s,
                },
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
