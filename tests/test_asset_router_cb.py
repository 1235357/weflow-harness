"""Unit tests for Grass R42 reliability patterns (asset router, vision CB, MCP 404 retry, poller backoff)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import stat
import pytest

from weflow.agentops.asset_router_cb import (
    BoundedPollerBackoff,
    DECISION_DUPLICATE,
    DECISION_REJECTED_OVERSIZE,
    DECISION_REJECTED_SCOPE,
    DECISION_REJECTED_SENSITIVE,
    DECISION_REJECTED_SYMLINK,
    DECISION_REJECTED_TRAVERSAL,
    DECISION_ROUTED,
    DECISION_STICKER_NO_ARCHIVE,
    DEFAULT_VISION_COOLDOWN_S,
    DEFAULT_VISION_FAILURE_THRESHOLD,
    DEFAULT_VISION_TIMEOUT_S,
    LocalVisionCircuitBreaker,
    McpHttpResponse,
    McpSessionRetryClient,
    McpToolCallError,
    UnifiedProjectAssetRouter,
    WINDOW_MISSING_BACKOFF_STEPS,
    WINDOW_MISSING_TOKEN,
    map_project_id_to_bucket,
    translate_text_emojis_idempotent,
)
from weflow_site.sanitization import scan_tier_b


def test_unified_asset_router_byte_copy_dedup_fallback_and_fail_closed_isolation(tmp_path: Path) -> None:
    src_root = tmp_path / "chat_files"
    src_root.mkdir()
    inbox_root = tmp_path / "project-inbox"
    db_path = tmp_path / "router.sqlite3"

    spec_file = src_root / "commerce_catalog_spec.txt"
    spec_file.write_text("Catalog pricing update for spring drop.", encoding="utf-8")

    thumb_file = src_root / "888_thumb.png"
    thumb_file.write_bytes(b"\x89PNG\r\n\x1a\nfake-image-bytes-01")

    with UnifiedProjectAssetRouter(
        inbox_root=inbox_root,
        db_path=db_path,
        authorized_rooms=("eng-ops", "design-desk"),
        room_project_bindings={
            "eng-ops": ("forge-grass", "commerce"),
            "design-desk": ("studio",),
        },
        allowed_source_roots=(src_root,),
    ) as router:
        # 1. Authorized enterprise file routes via atomic byte-copy + secret-scrubbed sidecar.
        r1 = router.route_asset(
            source_path=spec_file,
            room="group:eng-ops",
            enterprise_access=1,
            isolated=0,
            caption="Catalog spec with Bearer sk-demo-secret-1234567890",
            context_text="api_key=should-not-leak",
            event_id="evt-101",
        )
        assert r1.ok is True
        assert r1.decision == DECISION_ROUTED
        assert r1.project_bucket == "commerce"
        assert r1.archived is True
        assert r1.destination_path is not None
        assert r1.sidecar_path is not None

        dest = Path(r1.destination_path)
        sidecar = Path(r1.sidecar_path)
        assert dest.is_file() and not dest.is_symlink()
        assert dest.read_bytes() == spec_file.read_bytes()
        sidecar_text = sidecar.read_text(encoding="utf-8")
        assert "sk-demo-secret-1234567890" not in sidecar_text
        assert "should-not-leak" not in sidecar_text
        if os.name == "posix":
            assert stat.S_IMODE(dest.stat().st_mode) == 0o600
            assert stat.S_IMODE(sidecar.stat().st_mode) == 0o600
            assert stat.S_IMODE(inbox_root.stat().st_mode) == 0o700

        # 2. Re-routing the same bytes to the same bucket deduplicates on SHA-256.
        r_dup = router.route_asset(
            source_path=spec_file,
            room="eng-ops",
            enterprise_access=True,
            isolated=False,
            event_id="evt-102",
        )
        assert r_dup.ok is True
        assert r_dup.decision == DECISION_DUPLICATE
        assert r_dup.archived is False
        assert router.routed_count() == 1

        # 3. Non-isolated room-to-project fallback recovers unlabeled media.
        r_fb = router.route_asset(
            source_path=thumb_file,
            room="design-desk",
            enterprise_access=1,
            isolated=0,
            msg_type="image",
            caption="Hero banner crop with matte finish",
            event_id="evt-103",
        )
        assert r_fb.ok is True
        assert r_fb.decision == DECISION_ROUTED
        assert r_fb.project_bucket == "studio"
        assert r_fb.reason == "room_project_visual_fallback"
        assert r_fb.visual_intent == "project_design"
        assert router.routed_count() == 2

        # 4. Isolated, DM, client, or unauthorized rooms fail closed with zero inbox writes.
        for bad_room, ent, iso, s_type in (
            ("dm:alex", 1, 0, "group_workspace"),
            ("client:external-buyer", 1, 0, "group_workspace"),
            ("family", 1, 0, "group_workspace"),
            ("eng-ops", 1, 1, "group_workspace"),
            ("eng-ops", 0, 0, "group_workspace"),
            ("eng-ops", 1, 0, "group_client"),
            ("unregistered-room", 1, 0, "group_workspace"),
        ):
            r_bad = router.route_asset(
                source_path=thumb_file,
                room=bad_room,
                enterprise_access=ent,
                isolated=iso,
                scope_type=s_type,
            )
            assert r_bad.ok is False
            assert r_bad.decision == DECISION_REJECTED_SCOPE
            assert r_bad.archived is False
        assert router.routed_count() == 2

        # 5. Stickers are classified for intent without polluting project-inbox.
        r_sticker = router.route_asset(
            source_path=thumb_file,
            room="eng-ops",
            enterprise_access=1,
            isolated=0,
            msg_type="sticker",
            caption="Cartoon cat giving thumbs up, LGTM",
        )
        assert r_sticker.ok is True
        assert r_sticker.decision == DECISION_STICKER_NO_ARCHIVE
        assert r_sticker.visual_intent == "sticker_approval"
        assert r_sticker.approval_intent is True
        assert r_sticker.archived is False
        assert router.routed_count() == 2

    assert map_project_id_to_bucket("spartina-studio") == "studio"
    assert map_project_id_to_bucket("weflow") == "forge-grass"
    assert map_project_id_to_bucket("unknown-project") is None


def test_asset_router_rejects_traversal_sensitive_oversize_and_symlinks(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    src_root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("outside data", encoding="utf-8")

    secret_file = src_root / ".env"
    secret_file.write_text("TOKEN=secret", encoding="utf-8")

    big_file = src_root / "huge_studio_video.bin"
    big_file.write_bytes(b"x" * 2048)

    normal_file = src_root / "studio_notes.txt"
    normal_file.write_text("studio release notes", encoding="utf-8")

    with UnifiedProjectAssetRouter(
        inbox_root=tmp_path / "inbox",
        db_path=tmp_path / "router.sqlite3",
        authorized_rooms=("eng-ops",),
        allowed_source_roots=(src_root,),
        max_asset_bytes=1024,
    ) as router:
        r_out = router.route_asset(source_path=outside, room="eng-ops", enterprise_access=1, isolated=0)
        assert r_out.decision == DECISION_REJECTED_TRAVERSAL

        r_bad_name = router.route_asset(
            source_path=normal_file,
            room="eng-ops",
            enterprise_access=1,
            isolated=0,
            display_name="../escape.txt",
        )
        assert r_bad_name.decision == DECISION_REJECTED_TRAVERSAL

        r_sens = router.route_asset(source_path=secret_file, room="eng-ops", enterprise_access=1, isolated=0)
        assert r_sens.decision == DECISION_REJECTED_SENSITIVE

        r_big = router.route_asset(source_path=big_file, room="eng-ops", enterprise_access=1, isolated=0)
        assert r_big.decision == DECISION_REJECTED_OVERSIZE

        link_path = src_root / "link_notes.txt"
        try:
            link_path.symlink_to(normal_file)
        except OSError:
            pytest.skip("OS does not allow unprivileged symlinks in temp directory")
        r_sym = router.route_asset(source_path=link_path, room="eng-ops", enterprise_access=1, isolated=0)
        assert r_sym.decision == DECISION_REJECTED_SYMLINK
        assert router.routed_count() == 0


def test_idempotent_emoji_semantic_tagging() -> None:
    out1, tags1 = translate_text_emojis_idempotent("Confirmed cut v2 [ThumbsUp][OK]")
    assert out1.count("[emoji_semantics:") == 1
    assert len(tags1) == 2

    out2, tags2 = translate_text_emojis_idempotent(out1)
    assert out2 == out1
    assert out2.count("[emoji_semantics:") == 1
    assert tags2 == tags1

    out3, tags3 = translate_text_emojis_idempotent(out1 + " [Thanks]")
    assert out3.count("[emoji_semantics:") == 1
    assert len(tags3) == 3
    assert "[Thanks]=gratitude/acknowledgment" in out3

    duplicated_legacy = f"{out1} [emoji_semantics: [ThumbsUp]=approval/agreement; [OK]=confirmed/approved]"
    out4, _ = translate_text_emojis_idempotent(duplicated_legacy)
    assert out4.count("[emoji_semantics:") == 1


def test_local_vision_circuit_breaker_closed_open_half_open_and_reopen() -> None:
    assert DEFAULT_VISION_TIMEOUT_S == 35.0
    assert DEFAULT_VISION_FAILURE_THRESHOLD == 2
    assert DEFAULT_VISION_COOLDOWN_S == 300.0

    now = [1000.0]
    calls: list[tuple[str, float]] = []
    mode = ["timeout"]

    def fake_transport(url: str, payload: dict, timeout_s: float) -> dict:
        calls.append((url, timeout_s))
        if mode[0] == "timeout":
            raise TimeoutError("local vision timed out")
        if mode[0] == "empty":
            return {"choices": [{"message": {"content": ""}}]}
        return {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "vision_caption": "Terminal dashboard showing green checkmarks",
                        "visual_intent": "project_screenshot",
                    })
                }
            }]
        }

    cb = LocalVisionCircuitBreaker(transport=fake_transport, clock=lambda: now[0])
    img = b"synthetic-png-bytes"

    # Failure 1 -> circuit stays closed.
    r1 = cb.analyze_media(image_bytes=img, filename="shot.png")
    assert r1.ok is False
    assert r1.state == "closed"
    assert r1.circuit_open is False
    assert r1.consecutive_failures == 1
    assert calls[-1][1] == 35.0

    # Failure 2 -> opens for 300s.
    r2 = cb.analyze_media(image_bytes=img, filename="shot.png")
    assert r2.ok is False
    assert r2.state == "open"
    assert r2.circuit_open is True
    assert r2.retry_after_s == 300.0
    assert len(calls) == 2

    # During cooldown -> short-circuits with ZERO transport calls.
    now[0] += 120.0
    r3 = cb.analyze_media(image_bytes=img, filename="shot.png")
    assert r3.ok is False
    assert r3.error == "circuit_breaker_open"
    assert r3.retry_after_s == 180.0
    assert len(calls) == 2

    # After 300s -> half_open; failed probe re-opens for another 300s.
    now[0] += 181.0
    assert cb.circuit_status()["state"] == "half_open"
    mode[0] = "empty"
    r4 = cb.analyze_media(image_bytes=img, filename="shot.png")
    assert r4.ok is False
    assert r4.state == "open"
    assert r4.circuit_open is True
    assert r4.retry_after_s == 300.0
    assert len(calls) == 3

    # Cooldown elapses again -> half_open probe succeeds and closes circuit.
    now[0] += 301.0
    assert cb.circuit_status()["state"] == "half_open"
    mode[0] = "ok"
    r5 = cb.analyze_media(image_bytes=img, filename="shot.png")
    assert r5.ok is True
    assert r5.state == "closed"
    assert r5.vision_caption == "Terminal dashboard showing green checkmarks"
    assert r5.visual_intent == "project_screenshot"
    assert cb.circuit_status()["state"] == "closed"
    assert cb.circuit_status()["consecutive_failures"] == 0
    assert len(calls) == 4


def test_local_vision_half_open_single_flight_and_fenced_json_parser() -> None:
    from weflow.agentops.asset_router_cb import parse_local_vision_payload

    cap, intent = parse_local_vision_payload(
        '```json\n{"vision_caption": "Release summary slide", "visible_text": "v27", "visual_intent": "document_scan"}\n```',
        is_sticker=False,
    )
    assert cap == "Release summary slide (visible text: v27)"
    assert intent == "document_scan"

    now = [500.0]
    in_flight_reject = []

    def blocking_transport(_url: str, _payload: dict, _timeout: float) -> dict:
        if len(in_flight_reject) == 0:
            # While half-open probe is active, a second caller must be rejected without a 2nd transport call.
            second = cb.analyze_media(image_bytes=b"concurrent-img")
            in_flight_reject.append(second)
        return {"vision_caption": "Recovered dashboard", "visual_intent": "project_screenshot"}

    cb = LocalVisionCircuitBreaker(transport=blocking_transport, failure_threshold=1, cooldown_s=60.0, clock=lambda: now[0])
    cb._record_failure("forced_timeout", is_half_open_probe=False)
    assert cb.circuit_status()["state"] == "open"
    now[0] += 61.0
    assert cb.circuit_status()["state"] == "half_open"

    first = cb.analyze_media(image_bytes=b"probe-img")
    assert first.ok is True
    assert len(in_flight_reject) == 1
    assert in_flight_reject[0].ok is False
    assert in_flight_reject[0].error == "half_open_probe_in_flight"


def test_mcp_non_404_error_fails_closed_without_reinitialize() -> None:
    calls: list[str] = []
    fail_401 = [False]

    def fake_post(_url: str, headers: dict, payload: dict) -> McpHttpResponse:
        m = payload["method"]
        calls.append(m)
        if m == "initialize":
            return McpHttpResponse(200, {"Mcp-Session-Id": "sid-1"}, {"result": {}})
        if m == "notifications/initialized":
            return McpHttpResponse(202, {}, "")
        if m == "tools/list":
            if not fail_401[0]:
                return McpHttpResponse(200, {}, {"result": {"tools": [{"name": "status"}]}})
            return McpHttpResponse(401, {}, "Unauthorized")
        raise AssertionError(m)

    client = McpSessionRetryClient(post_fn=fake_post)
    assert client.connect_or_refresh("http://127.0.0.1:18411/mcp").connected is True
    fail_401[0] = True
    calls.clear()
    res = client.connect_or_refresh("http://127.0.0.1:18411/mcp", reuse_session=True)
    assert res.connected is False
    assert res.retried_on_404 is False
    assert res.reason == "MCP HTTP 401"
    assert calls == ["tools/list"]
    assert client.cached_session_id("http://127.0.0.1:18411/mcp") is None


def test_mcp_404_stale_session_retries_once_and_never_replays_tools_call() -> None:
    calls: list[tuple[str, str | None]] = []
    active_sid = ["sid-0"]
    persistent_404 = [False]
    init_count = [0]

    def fake_post(_url: str, headers: dict, payload: dict) -> McpHttpResponse:
        method = payload["method"]
        sid_in = headers.get("Mcp-Session-Id")
        calls.append((method, sid_in))
        if method == "initialize":
            init_count[0] += 1
            active_sid[0] = f"sid-{init_count[0]}"
            return McpHttpResponse(200, {"Mcp-Session-Id": active_sid[0]}, {"result": {"ok": True}})
        if method == "notifications/initialized":
            return McpHttpResponse(202, {}, "")
        if method == "tools/list":
            if persistent_404[0] or sid_in != active_sid[0]:
                return McpHttpResponse(404, {}, "Session not found")
            return McpHttpResponse(200, {}, {"result": {"tools": [{"name": "forge_status"}]}})
        if method == "tools/call":
            if sid_in != active_sid[0]:
                return McpHttpResponse(404, {}, "Session expired")
            return McpHttpResponse(200, {}, {"result": {"status": "dispatched"}})
        raise AssertionError(f"Unexpected RPC method {method}")

    client = McpSessionRetryClient(post_fn=fake_post)
    url = "http://127.0.0.1:18411/mcp"

    # Initial handshake establishes sid-1.
    d1 = client.connect_or_refresh(url)
    assert d1.connected is True
    assert d1.session_id == "sid-1"
    assert d1.tools == ("forge_status",)
    assert d1.retried_on_404 is False

    # Server restarts / evicts sid-1 -> discovery retries strictly ONCE with fresh initialize.
    active_sid[0] = "evicted"
    calls.clear()
    d2 = client.connect_or_refresh(url, reuse_session=True)
    assert d2.connected is True
    assert d2.session_id == "sid-2"
    assert d2.retried_on_404 is True
    assert d2.unavailable_warnings == 0
    assert client.unavailable_events == []
    assert calls == [
        ("tools/list", "sid-1"),
        ("initialize", None),
        ("notifications/initialized", "sid-2"),
        ("tools/list", "sid-2"),
    ]

    # tools/call on stale session NEVER replays; clears session and raises McpToolCallError.
    active_sid[0] = "evicted-again"
    calls.clear()
    with pytest.raises(McpToolCallError) as exc_info:
        client.call_tool(url, "forge_dispatch", {"case_id": "c-1"})
    assert exc_info.value.status_code == 404
    assert exc_info.value.session_cleared is True
    assert client.cached_session_id(url) is None
    assert calls == [("tools/call", "sid-2")]

    # Reconnect cleanly, then test persistent 404 stops after strictly ONE fresh initialize.
    d3 = client.connect_or_refresh(url)
    assert d3.connected is True
    persistent_404[0] = True
    calls.clear()
    d4 = client.connect_or_refresh(url, reuse_session=True)
    assert d4.connected is False
    assert d4.retried_on_404 is True
    assert d4.reason == "MCP HTTP 404"
    assert d4.unavailable_warnings == 1
    assert len(client.unavailable_events) == 1
    assert calls == [
        ("tools/list", "sid-3"),
        ("initialize", None),
        ("notifications/initialized", "sid-4"),
        ("tools/list", "sid-4"),
    ]


def test_poller_exponential_backoff_short_circuit_jitter_and_instant_reset() -> None:
    assert WINDOW_MISSING_BACKOFF_STEPS == (3.0, 15.0, 60.0)

    logged_in = [False]
    read_calls: list[str] = []

    def read_chat(room: str) -> list[dict]:
        read_calls.append(room)
        if not logged_in[0]:
            raise RuntimeError(WINDOW_MISSING_TOKEN)
        return [{"message_id": "m-1", "text": "hello"}]

    poller = BoundedPollerBackoff(base_interval_s=3.0, jitter_ratio=0.0)
    rooms = ("room-eng", "room-ops", "room-design")

    # 1st miss -> 3s, short-circuits remaining rooms!
    c1 = poller.poll_cycle(rooms, read_chat)
    assert c1.window_missing is True
    assert c1.short_circuited is True
    assert c1.polled_chats == ("room-eng",)
    assert c1.backoff_s == 3.0
    assert c1.login_required is True
    assert len(read_calls) == 1

    # 2nd miss -> 15s; 3rd -> 60s; 4th -> bounded at 60s with zero extra warning spam.
    assert poller.poll_cycle(rooms, read_chat).backoff_s == 15.0
    assert poller.poll_cycle(rooms, read_chat).backoff_s == 60.0
    c4 = poller.poll_cycle(rooms, read_chat)
    assert c4.backoff_s == 60.0
    assert c4.warnings_emitted == 0
    assert poller.health_snapshot({"logged_in": False, "main_window": None})["login_required"] is True

    # Main window reappears -> instant reset to 3.0s and login_required=False.
    logged_in[0] = True
    c5 = poller.poll_cycle(rooms, read_chat)
    assert c5.window_missing is False
    assert c5.short_circuited is False
    assert c5.polled_chats == rooms
    assert c5.backoff_s == 3.0
    assert c5.login_required is False
    assert poller.health_snapshot({"logged_in": True, "main_window": {"id": "0x1"}})["login_required"] is False

    # Deterministic bounded jitter stays within [base_interval_s, max_step_s].
    jitter_poller = BoundedPollerBackoff(
        base_interval_s=3.0,
        backoff_steps_s=(3.0, 15.0, 60.0),
        jitter_ratio=0.15,
        rng=random.Random(42),
    )
    d1 = jitter_poller.record_window_missing()
    d2 = jitter_poller.record_window_missing()
    d3 = jitter_poller.record_window_missing()
    assert 3.0 <= d1 <= 3.45
    assert 12.75 <= d2 <= 17.25
    assert 51.0 <= d3 <= 60.0


def test_asset_router_cb_module_passes_tier_b_sanitization() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    for rel in (
        "weflow/agentops/asset_router_cb.py",
        "examples/asset_router_cb_demo.py",
        "tests/test_asset_router_cb.py",
    ):
        raw = (repo_root / rel).read_text(encoding="utf-8")
        assert scan_tier_b(raw, label=rel, forbid_cjk_home=True) == []
        assert raw.isascii(), f"Expected pure ASCII in sanitized public file {rel}"
