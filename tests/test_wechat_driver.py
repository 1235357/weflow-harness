"""Comprehensive tests for WeFlow-Harness Personal WeChat Super-Driver, HTTP Gateway, MCP & CLI."""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from weflow import (
    ActionRisk,
    GatewayMode,
    MockWeChatBackend,
    SafetyPolicy,
    WECHAT_CAPABILITY_MATRIX,
    WeChatError,
    WeChatEventStore,
    WeChatGatewayServer,
    WeChatGeneration,
    WeChatPolicyViolation,
    WeChatSafetyShield,
    WeChatSuperDriver,
    WeChatWindowUnavailableError,
    WeFlowMCPServer,
    Win32WeChatBackend,
    __version__,
    fingerprint_item,
    parse_member_count,
    tail_anchor,
)
from weflow.egm import freeze_manifest


def _http_json(url: str, *, method: str = "GET", body: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def test_capability_matrix_and_member_count_parser():
    assert tuple(int(p) for p in __version__.split(".")) >= (5, 2, 0)
    assert "send_text" in WECHAT_CAPABILITY_MATRIX
    assert WECHAT_CAPABILITY_MATRIX["send_red_packet"].risk == ActionRisk.FORBIDDEN_FINANCIAL
    assert WECHAT_CAPABILITY_MATRIX["publish_moment"].risk == ActionRisk.HIGH_RISK_APPROVAL

    assert parse_member_count("测试群(5)\nAlice: hello") == ("测试群", 5)
    assert parse_member_count("VIP群（18）") == ("VIP群", 18)
    assert parse_member_count("文件传输助手") == ("文件传输助手", None)
    assert fingerprint_item({"class_name": "mmui::ChatTextItemView", "name": "Alice: hi"}) == "mmui::ChatTextItemView|Alice: hi"


def test_tail_anchor_and_event_store(tmp_path: Path):
    f = ["c|1", "c|2", "c|3"]
    assert tail_anchor([], f) == ([], "bootstrap")
    assert tail_anchor(f, f) == ([], "unchanged")
    assert tail_anchor(f, ["c|2", "c|3", "c|4", "c|5"]) == ([2, 3], "anchored_overlap_2")
    assert tail_anchor(f, ["c|9", "c|10"]) == ([0, 1], "anchor_lost_full_visible")

    store = WeChatEventStore(db_path=tmp_path / "wc.db", queue_max=3)
    try:
        evs = [store.add_event(chat="测试群(5)", sender="A", text=f"m{i}") for i in range(4)]
        assert len(store.list_events()) == 3  # queue_max enforced
        target_id = evs[-1]["event_id"]
        ack = store.ack_event(target_id)
        assert ack is not None and ack["status"] == "acked" and ack["status_changed"] is True
        ack2 = store.ack_event(target_id)
        assert ack2 is not None and ack2["status_changed"] is False
        done = store.complete_event(target_id)
        assert done is not None and done["status"] == "completed" and done["status_changed"] is True
    finally:
        store.close()


def test_safety_shield_financial_pause_whitelist_approval_and_rate_limits():
    now_box = [100.0]
    shield = WeChatSafetyShield(
        SafetyPolicy(
            mode=GatewayMode.BACKGROUND_ONLY,
            chat_whitelist=("测试群(5)",),
            per_chat_limit=2,
            global_limit=5,
            approval_ttl_s=30.0,
        ),
        clock=lambda: now_box[0],
        sleeper=lambda _: None,
    )

    # 1. Financial redlines NEVER pass
    for fin in ("send_red_packet", "send_transfer", "accept_transfer"):
        with pytest.raises(WeChatPolicyViolation) as exc_info:
            shield.issue_approval_token(fin, "Alice", "owner")
        assert exc_info.value.code == "forbidden_financial"
        with pytest.raises(WeChatPolicyViolation) as exc2:
            shield.check_and_consume(fin, target="测试群(5)", dry_run=True)
        assert exc2.value.status_code == 403

    # 2. Whitelist blocks unauthorized chat
    with pytest.raises(WeChatPolicyViolation) as exc_wl:
        shield.check_and_consume("send_text", target="陌生人")
    assert exc_wl.value.code == "chat_not_authorized"

    # 3. PAUSED rejects writes with 409 (dry_run still allowed)
    shield.policy.mode = GatewayMode.PAUSED
    with pytest.raises(WeChatError) as exc_p:
        shield.check_and_consume("send_text", target="测试群(5)")
    assert exc_p.value.status_code == 409
    assert shield.check_and_consume("send_text", target="测试群(5)", dry_run=True)["dry_run"] is True
    shield.policy.mode = GatewayMode.BACKGROUND_ONLY

    # 4. High-risk approval firewall: single-use, target-bound, expiring
    with pytest.raises(WeChatPolicyViolation):
        shield.check_and_consume("publish_moment", target="moments", authorize_chat_check=False)
    tok = shield.issue_approval_token("publish_moment", "moments", "yingda")["token"]
    with pytest.raises(WeChatPolicyViolation):
        shield.check_and_consume("publish_moment", target="wrong", approval_token=tok, authorize_chat_check=False)
    assert shield.check_and_consume("publish_moment", target="moments", approval_token=tok, authorize_chat_check=False)["allowed"] is True
    with pytest.raises(WeChatPolicyViolation):
        shield.check_and_consume("publish_moment", target="moments", approval_token=tok, authorize_chat_check=False)  # single-use

    # Expired token rejected
    tok2 = shield.issue_approval_token("create_group", "G1", "yingda")["token"]
    now_box[0] += 60.0
    with pytest.raises(WeChatPolicyViolation):
        shield.check_and_consume("create_group", target="G1", approval_token=tok2, authorize_chat_check=False)

    # 5. Per-chat rate limit 429
    assert shield.check_and_consume("send_text", target="测试群(5)")["allowed"] is True
    assert shield.check_and_consume("send_text", target="测试群(5)")["allowed"] is True
    with pytest.raises(WeChatError) as exc_rl:
        shield.check_and_consume("send_text", target="测试群(5)")
    assert exc_rl.value.status_code == 429
    assert len(shield.audit_log()) >= 5


def test_super_driver_mock_full_lifecycle(tmp_path: Path):
    backend = MockWeChatBackend(active_chat="测试群(5)", popouts=["测试群(5)"])
    drv = WeChatSuperDriver(
        backend=backend,
        policy=SafetyPolicy(allow_all_chats=True, per_chat_limit=50, global_limit=100),
        store=WeChatEventStore(db_path=tmp_path / "driver.db"),
        watch_chats=["测试群(5)"],
    )
    try:
        prof = drv.probe()
        assert prof.running is True and prof.generation == WeChatGeneration.WECHAT_4X_QT
        assert drv.list_chats()["count"] == 3
        assert drv.get_chat_info("客户VIP群(12)")["member_count"] == 12

        # Bootstrap emits 0 history events; subsequent injection emits 1 delta event
        boot = drv.bootstrap_receiver()
        assert boot["bootstrapped"] == ["测试群(5)"]
        assert drv.poll_new_messages()["count"] == 0
        backend.inject_incoming_message("测试群(5)", "Alice", "请查收合同")
        poll = drv.poll_new_messages()
        assert poll["count"] == 1 and poll["events"][0]["text"] == "请查收合同"

        # Background popout vs unavailable 409 vs foreground
        r1 = drv.send_text("测试群(5)", "收到", client_request_id="req-1")
        assert r1["status"] == "sent" and r1["method"] == "popout_window" and r1["duplicate"] is False
        assert drv.send_text("测试群(5)", "收到", client_request_id="req-1")["duplicate"] is True

        with pytest.raises(WeChatWindowUnavailableError) as exc_bg:
            drv.send_text("客户VIP群(12)", "ping")
        assert exc_bg.value.status_code == 409

        drv.open_popout_window("客户VIP群(12)")
        r2 = drv.send_mention("客户VIP群(12)", "请查看", at=["ClientA"])
        assert r2["method"] == "popout_window"

        # Quote, forward, voice transcribe, download media, recall
        q = drv.quote_reply("测试群(5)", "m1", "收到欢迎")
        assert q["sent"] is True
        fwd = drv.forward_message("测试群(5)", "文件传输助手", q["message_id"])
        assert fwd["forwarded"] is True
        assert "报价" in drv.read_voice_to_text("测试群(5)", "m2")["transcript"]
        dl = drv.download_media("测试群(5)", "m1", str(tmp_path / "dl"))
        assert Path(dl["saved_path"]).exists()

        tok_rec = drv.issue_approval_token("recall_message", "测试群(5)", "yingda")["token"]
        assert drv.recall_message("测试群(5)", q["message_id"], approval_token=tok_rec)["recalled"] is True

        # Contacts, friend requests, group lifecycle, moments
        assert len(drv.list_contacts(query="Alice")) == 1
        tok_fr = drv.issue_approval_token("accept_friend_request", "fr_01", "yingda")["token"]
        assert drv.accept_friend_request("fr_01", approval_token=tok_fr)["ok"] is True

        tok_cg = drv.issue_approval_token("create_group", "项目组", "yingda")["token"]
        cg = drv.create_group(["Alice", "Bob"], name="项目组", approval_token=tok_cg)
        assert cg["group"] == "项目组"

        assert drv.like_moment("mom_1")["liked_by_self"] is True
        tok_mom = drv.issue_approval_token("publish_moment", "moments", "yingda")["token"]
        post = drv.publish_moment("New lab benchmark!", approval_token=tok_mom)
        assert post["text"] == "New lab benchmark!"

        with pytest.raises(WeChatPolicyViolation):
            drv.send_red_packet(chat="测试群(5)")
    finally:
        drv.close()


def test_http_gateway_server_routes_and_auth(tmp_path: Path):
    drv = WeChatSuperDriver(
        backend=MockWeChatBackend(active_chat="测试群(5)", popouts=["测试群(5)"]),
        policy=SafetyPolicy(chat_whitelist=("测试群(5)", "文件传输助手"), per_chat_limit=20, global_limit=50),
        store=WeChatEventStore(db_path=tmp_path / "http.db"),
        watch_chats=["测试群(5)"],
    )
    try:
        with WeChatGatewayServer(drv, host="127.0.0.1", port=0, api_key="secret-k") as srv:
            code, health = _http_json(f"{srv.base_url}/health")
            assert code == 200 and health["status"] == "ok"

            code_unauth, _ = _http_json(f"{srv.base_url}/api/v1/status")
            assert code_unauth == 401

            hdr = {"X-API-Key": "secret-k"}
            c2, caps = _http_json(f"{srv.base_url}/api/v1/capabilities", headers=hdr)
            assert c2 == 200 and len(caps["capabilities"]) >= 30

            c3, boot = _http_json(f"{srv.base_url}/api/v1/receiver/bootstrap", method="POST", body={}, headers=hdr)
            assert c3 == 200 and boot["bootstrapped"] == ["测试群(5)"]

            drv.backend.inject_incoming_message("测试群(5)", "Bob", "HTTP event test")  # type: ignore[attr-defined]
            c4, poll = _http_json(f"{srv.base_url}/api/v1/receiver/poll", method="POST", body={}, headers=hdr)
            assert c4 == 200 and poll["count"] == 1
            eid = poll["events"][0]["event_id"]

            c5, ack = _http_json(f"{srv.base_url}/api/v1/events/{eid}/ack", method="POST", body={}, headers=hdr)
            assert c5 == 200 and ack["status"] == "acked"
            c6, comp = _http_json(f"{srv.base_url}/api/v1/events/{eid}/complete", method="POST", body={}, headers=hdr)
            assert c6 == 200 and comp["status"] == "completed"

            c7, send_res = _http_json(
                f"{srv.base_url}/api/v1/send",
                method="POST",
                body={"chat": "测试群(5)", "text": "hello via http", "client_request_id": "http-1"},
                headers=hdr,
            )
            assert c7 == 200 and send_res["status"] == "sent"

            c8, denied = _http_json(
                f"{srv.base_url}/api/v1/send",
                method="POST",
                body={"chat": "NotAllowedChat", "text": "nope"},
                headers=hdr,
            )
            assert c8 == 403 and denied["code"] == "chat_not_authorized"

            c9, tok = _http_json(
                f"{srv.base_url}/api/v1/approvals/issue",
                method="POST",
                body={"action": "publish_moment", "target": "moments", "approver": "yingda"},
                headers=hdr,
            )
            assert c9 == 200 and tok["token"].startswith("wfa_")
            c10, pub = _http_json(
                f"{srv.base_url}/api/v1/moments/publish",
                method="POST",
                body={"text": "Published over HTTP", "approval_token": tok["token"]},
                headers=hdr,
            )
            assert c10 == 200 and pub["text"] == "Published over HTTP"
    finally:
        drv.close()


def test_mcp_server_18_tools_and_egm_tools(tmp_path: Path):
    drv = WeChatSuperDriver(
        backend=MockWeChatBackend(),
        policy=SafetyPolicy(allow_all_chats=True),
        store=WeChatEventStore(db_path=tmp_path / "mcp.db"),
    )
    egm_root = tmp_path / "egm_ws"
    egm_root.mkdir()
    (egm_root / "task.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "task_id": "mcp-egm-smoke",
                "main_session_id": "main-mcp-01",
                "mode": "design_only",
                "protocol_id": "egm-proto-v1",
                "scope": "Verify MCP EGM tools",
                "authority": {"level": "operator_attested", "reference": "test", "allowed_actions": ["test"], "prohibited_actions": []},
                "design_inputs": [],
                "implementation_files": [],
                "test_files": [],
                "config_files": [],
                "acceptance": [{"id": "AC-01", "pass_condition": "ok", "fail_condition": "fail", "test_ids": ["t1"]}],
                "stop_conditions": ["blocker"],
            }
        ),
        encoding="utf-8",
    )
    (egm_root / "adoption.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "level": "operator_attested",
                "status": "complete",
                "main_session_id": "main-mcp-01",
                "catalog_sha256": "0" * 64,
                "sources": [{"id": "s1", "sha256": "1" * 64, "segments": ["a"], "read_segments": ["a"], "gaps": []}],
                "limits": "All segments read.",
            }
        ),
        encoding="utf-8",
    )
    (egm_root / "design.md").write_text("# Design", encoding="utf-8")
    (egm_root / "concepts.md").write_text("SECRET_CONCEPT", encoding="utf-8")
    freeze_manifest(egm_root, "design")

    try:
        mcp = WeFlowMCPServer(wechat_driver=drv)
        tools_res = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        tools = tools_res["result"]["tools"]
        assert len(tools) >= 24

        r_send = mcp.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "weflow_wechat_send", "arguments": {"chat": "测试群(5)", "text": "MCP hi", "dry_run": True}},
            }
        )
        assert not r_send["result"]["isError"]
        assert json.loads(r_send["result"]["content"][0]["text"])["status"] == "dry_run"

        r_fin = mcp.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "weflow_wechat_send", "arguments": {"action": "send_red_packet", "chat": "测试群(5)"}},
            }
        )
        assert r_fin["result"]["isError"] is True

        r_pkt = mcp.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "weflow_egm_packet", "arguments": {"root": str(egm_root), "stage": "design"}},
            }
        )
        pkt_payload = json.loads(r_pkt["result"]["content"][0]["text"])
        assert pkt_payload["ok"] is True
        assert "concepts.md" not in pkt_payload["packet"]["provided_inputs"]
        assert "concepts.md" not in pkt_payload["packet"]["file_digests"]
        assert pkt_payload["packet"]["excluded_inputs"] == ["concepts.md"]
        assert "SECRET_CONCEPT" not in json.dumps(pkt_payload)

        r_ver = mcp.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "weflow_egm_verify", "arguments": {"root": str(egm_root), "stage": "readiness"}},
            }
        )
        ver_payload = json.loads(r_ver["result"]["content"][0]["text"])
        assert ver_payload["ok"] is False and ver_payload["passed"] is False

        for tool_name, args in (
            ("weflow_wechat_probe", {"mode": "capabilities"}),
            ("weflow_wechat_chats", {"action": "list"}),
            ("weflow_wechat_read_messages", {"action": "read_visible", "chat": "测试群(5)"}),
            ("weflow_wechat_manage_social", {"action": "read_moments"}),
            ("weflow_wechat_popout", {"action": "list"}),
        ):
            res_t = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": tool_name, "arguments": args}})
            assert not res_t["result"]["isError"], tool_name
    finally:
        drv.close()


def test_cli_and_readonly_live_win32_probe(tmp_path: Path):
    caps_run = subprocess.run(
        [sys.executable, "-m", "weflow.cli", "--state-dir", str(tmp_path), "wechat-capabilities"],
        capture_output=True,
        text=True,
        check=True,
    )
    caps_json = json.loads(caps_run.stdout)
    assert caps_json["db_access"] == "disabled-by-policy"
    assert caps_json["count"] >= 30

    # Non-intrusive read-only probe of live Win32 WeChat process without stealing focus
    prof = Win32WeChatBackend().detect_client()
    assert prof.db_access == "disabled-by-policy"
    if prof.running:
        assert prof.generation in (WeChatGeneration.WECHAT_4X_QT, WeChatGeneration.WECHAT_3X_WIN32)
        if prof.version:
            assert prof.version.startswith("4.") or prof.version.startswith("3.")
