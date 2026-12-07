"""WeFlow-Harness v4.0 — 10-Scenario End-to-End Verification Suite."""
from __future__ import annotations

import time
from pathlib import Path
import pytest

from weflow.models import (
    AgentProfile,
    EvalMode,
    GateVerdict,
    MediaAsset,
    MediaTaskState,
    MemoryDomain,
    PolicySnapshot,
    TicketState,
    Trigger,
)
from weflow.pipeline import AdaptiveBurstDebouncer, EvalPipeline, FastPathGate, ReplyDAGCompiler
from weflow.orchestration import ChannelGuard, ChannelViolation, InlineSpillGraph, RoleToolPruner, RouterWorkerHub
from weflow.memory import DomainIsolationError, MemoryRecord, RBACMemoryFirewall
from weflow.media import CanvasNode, MediaBudgetError, ToonflowMediaCanvas
from weflow.forge_bridge import (
    B2BCoDriverHub,
    FailoverRouter,
    LoopForgeRSIHub,
    LoopSOP,
    ModelTier,
    RoutingMode,
    build_agent_card,
    sanitize_for_client,
    sign_payload,
    translate_for_client,
    verify_signature,
)


def _sample_policy(mode: EvalMode = EvalMode.OBSERVE) -> PolicySnapshot:
    return PolicySnapshot(
        version="pol-v4-20261207",
        allowed_humans=frozenset({"owner_zye", "lead_yingda"}),
        allowed_bots=frozenset({"sentry_alert_bot"}),
        scope_admission={
            "dev_group": {
                "listed_unmentioned": GateVerdict.INFERRED_CANDIDATE,
                "unlisted_direct": GateVerdict.REJECTED,
                "unlisted_unmentioned": GateVerdict.REJECTED,
            },
            "public_client_group": {
                "listed_unmentioned": GateVerdict.REJECTED,
                "unlisted_direct": GateVerdict.EXPLICIT_REQUEST,
                "unlisted_unmentioned": GateVerdict.REJECTED,
            },
        },
        proactive_rules=("error_triage:500,timeout,exception,报错", "button_fix:按钮,文案"),
        eval_mode=mode,
        silent_speculative_rules=frozenset({"error_triage:500,timeout,exception,报错"}),
    )


def test_01_dm_adaptive_debounce_and_preemption():
    flushed: list[tuple[str, list[Trigger], int]] = []
    deb = AdaptiveBurstDebouncer(
        lambda k, evs, ep: flushed.append((k, evs, ep)),
        short_window_s=0.04,
        fragment_window_s=0.12,
        max_wait_s=0.5,
    )
    t1 = Trigger("m1", "wechat", "dm:u1", "owner_zye", "human", "dm:u1", True, {}, "在吗")
    t2 = Trigger("m2", "wechat", "dm:u1", "owner_zye", "human", "dm:u1", True, {}, "帮我看下 Forge 队列状态？")
    ep1 = deb.submit("dm:u1", t1)
    ep2 = deb.submit("dm:u1", t2)
    assert ep2 > ep1  # Preemption epoch bumped
    time.sleep(0.22)
    assert len(flushed) == 1
    assert [x.trigger_id for x in flushed[0][1]] == ["m1", "m2"]


def test_02_reply_dag_and_ambient_locality():
    dag = ReplyDAGCompiler(ambient_window=3)
    t1 = Trigger("g1", "wechat", "th1", "u1", "human", "dev_group", False, {}, "设置页底部按钮截图")
    t2 = Trigger("g2", "wechat", "th1", "u2", "human", "dev_group", False, {}, "把按钮文案改成保存", parent_trigger_id="g1")
    t3 = Trigger("g3", "wechat", "th2", "u1", "human", "dev_group", False, {}, "顺便把默认分页改了")
    for t in (t1, t2, t3):
        dag.record(t)
    c2 = dag.compile_context(t2)
    assert [x.trigger_id for x in c2["causal_chain"]] == ["g1"]
    c3 = dag.compile_context(t3)
    assert c3["causal_chain"] == []
    assert [x.trigger_id for x in c3["ambient_background"]] == ["g1", "g2"]


def test_03_deepseek_fast_path_gate_and_observe_auto_off():
    # Listed human unmentioned in dev_group -> INFERRED_CANDIDATE
    trig = Trigger("e1", "feishu", "th_err", "lead_yingda", "human", "dev_group", False, {}, "接口出现 500 报错，请排查根因")
    ev = EvalPipeline()

    # OBSERVE mode: shadow logged, NO ticket created
    v1, a1, m1 = ev.evaluate(trig, _sample_policy(EvalMode.OBSERVE))
    assert v1 == GateVerdict.INFERRED_CANDIDATE
    assert a1.shadow_would_admit is True
    assert a1.admitted_to_ticket is False and m1 is None
    assert len(ev.shadow_observations) == 1

    # OFF mode: skipped completely
    _, a2, m2 = ev.evaluate(trig, _sample_policy(EvalMode.OFF))
    assert a2.reason == "eval_mode_off" and m2 is None

    # AUTO mode: admitted with Speculative Silent flag!
    _, a3, m3 = ev.evaluate(trig, _sample_policy(EvalMode.AUTO))
    assert a3.admitted_to_ticket is True
    assert m3 is not None and m3.silent_speculative is True

    # Unresolved design trade-off rejected by Full Judgement
    vague = Trigger("e2", "feishu", "th_vague", "lead_yingda", "human", "dev_group", False, {}, "按钮看着不太协调，整体风格重新设计一下吧")
    _, a4, m4 = ev.evaluate(vague, _sample_policy(EvalMode.AUTO))
    assert a4.admitted_to_ticket is False and "unresolved_design_tradeoff" in a4.reason


def test_04_router_worker_subscription_fast_path_and_handback():
    ev = EvalPipeline()
    hub = RouterWorkerHub(ev)
    pol = _sample_policy(EvalMode.AUTO)

    # Initial explicit request creates ticket + subscribes origin thread
    t1 = Trigger("t1", "wechat", "th_bug", "owner_zye", "human", "dev_group", True, {"chat": "dev_group"}, "修复登录接口超时问题")
    r1 = hub.ingest(t1, pol)
    assert r1["status"] == "ticket_created"
    tid = r1["ticket_id"]

    # Idempotency: duplicate trigger ignored
    assert hub.ingest(t1, pol)["status"] == "duplicate_ignored"

    # Cross-channel GitHub PR subscription -> Fast Path skips Router/Eval!
    hub.subscribe_thread_to_ticket(tid, "gh:pr#25")
    t2 = Trigger("t2", "github", "gh:pr#25", "lead_yingda", "human", "dev_group", False, {}, "请把重试间隔调整为 5 秒")
    r2 = hub.ingest(t2, pol)
    assert r2["status"] == "fast_path_delivered"
    assert tid in r2["ticket_ids"]

    # Out-of-scope follow-up triggers Worker Handback -> routed back to Eval -> new ticket!
    t3 = Trigger("t3", "wechat", "th_bug", "owner_zye", "human", "dev_group", True, {"chat": "dev_group"}, "顺便把列表页默认分页大小也改了吧")
    r3 = hub.ingest(t3, pol)
    assert len(hub.handbacks) == 1
    assert hub.handbacks[0].ticket_id == tid
    assert r3["status"] == "ticket_created" and r3["ticket_id"] != tid


def test_05_mandate_reverification_on_closed_ticket_wakeup():
    ev = EvalPipeline()
    hub = RouterWorkerHub(ev)
    pol_v1 = _sample_policy(EvalMode.AUTO)

    t1 = Trigger("t1", "feishu", "th_wake", "lead_yingda", "human", "dev_group", False, {}, "接口出现 timeout 报错需要排查")
    r1 = hub.ingest(t1, pol_v1)
    tid = r1["ticket_id"]
    hub.tickets[tid].state = TicketState.CLOSED

    # Policy tightens to OBSERVE -> closed proactive ticket MUST NOT silently wake up
    pol_v2 = _sample_policy(EvalMode.OBSERVE)
    t2 = Trigger("t2", "feishu", "th_wake", "lead_yingda", "human", "dev_group", False, {}, "又复现了一次 timeout 报错")
    r2 = hub.ingest(t2, pol_v2)
    assert any("wakeup_denied" in h.reason for h in hub.handbacks)
    assert hub.tickets[tid].state == TicketState.CLOSED
    assert r2["status"] == "not_admitted"


def test_06_channel_100_word_cap_and_speculative_silent_guard():
    ev = EvalPipeline()
    pol = _sample_policy(EvalMode.AUTO)
    hub = RouterWorkerHub(ev)
    t = Trigger("s1", "feishu", "th_spec", "lead_yingda", "human", "dev_group", False, {}, "线上接口 500 报错")
    tid = hub.ingest(t, pol)["ticket_id"]
    ticket = hub.tickets[tid]
    ch = ChannelGuard(im_word_limit=100)

    # Speculative silent ticket CANNOT send confirm receipt before verification
    with pytest.raises(ChannelViolation):
        ch.send(ticket, channel_type="im", purpose="confirm", text="正在排查")

    # Cannot deliver while still RUNNING
    with pytest.raises(ChannelViolation):
        ch.send(ticket, channel_type="im", purpose="deliver", text="已修复")

    # Once READY: >100 words rejected, semicolon stuffing rejected, concise message accepted!
    ticket.state = TicketState.READY
    with pytest.raises(ChannelViolation):
        ch.send(ticket, channel_type="im", purpose="deliver", text="修复详情 " * 60)
    with pytest.raises(ChannelViolation):
        ch.send(ticket, channel_type="im", purpose="deliver", text="修复了超时；同时修改了配置")

    rec = ch.send(ticket, channel_type="im", purpose="deliver", text="已完成根因修复并通过 38 项单测，PR #25 待审阅。")
    assert rec.word_count <= 100


def test_07_inline_spill_chain_of_recall_and_role_tool_pruner(tmp_path):
    g = InlineSpillGraph(max_inline_chars=200, spill_dir=tmp_path)
    c_pr = g.put_object("pr", "25", "Full diff summary: " + ("A" * 1000))
    c_tkt = g.put_object("ticket", "tkt_1", "Fix LLM failover", next_hop_ids={"pr": "25"})
    c_msg = g.put_object("trigger", "m1", "查一下上次超时修复进展", next_hop_ids={"ticket": "tkt_1"})

    assert c_pr.spilled is True
    assert len(g.read_spill(c_pr.spill_locator)) > 1000
    chain = g.recall_chain("trigger", "m1", max_hops=3)
    assert [c.object_type for c in chain] == ["trigger", "ticket", "pr"]

    mega = ["get_current_time", "project_list"] + [f"forge_{i}" for i in range(15)] + [f"crm_{i}" for i in range(15)]
    pruned = RoleToolPruner.prune("帮我用 forge 修复 bug", mega)
    assert len(pruned) == 17
    assert not any(t.startswith("crm_") for t in pruned)


def test_08_rbac_3_domain_memory_firewall():
    fw = RBACMemoryFirewall()
    client_prof = AgentProfile("client", "客户助手", MemoryDomain.PUBLIC_CLIENT, ("project_get",))
    dev_prof = AgentProfile("dev", "研发助手", MemoryDomain.INTERNAL_DEV, ("*",))

    fw.write(dev_prof, MemoryRecord("r1", MemoryDomain.PUBLIC_CLIENT, "ailan", "交付排期：周五上线"))
    fw.write(dev_prof, MemoryRecord("r2", MemoryDomain.PRIVATE_COMPANY, "jinhong", "外贸底价：USD 12.5"))
    fw.write(dev_prof, MemoryRecord("r3", MemoryDomain.INTERNAL_DEV, "forge", "服务器 SSH 与 Token 配置"))

    # Client profile physically sees ONLY PUBLIC_CLIENT records
    visible = fw.query(client_prof)
    assert [r.record_id for r in visible] == ["r1"]
    with pytest.raises(DomainIsolationError):
        fw.write(client_prof, MemoryRecord("r4", MemoryDomain.INTERNAL_DEV, "x", "hack"))
    with pytest.raises(DomainIsolationError):
        fw.assert_tool_allowed(client_prof, "forge_submit_task")


def test_09_toonflow_asset_canvas_dag_and_task_identity():
    canvas = ToonflowMediaCanvas()
    hero = MediaAsset("char_hero", "character", 1, "s3://assets/hero_v1.png", "user_fact")
    canvas.register_asset(hero)

    # AI candidate CANNOT silently overwrite a user_fact anchor!
    with pytest.raises(MediaBudgetError):
        canvas.register_asset(MediaAsset("char_hero", "character", 2, "s3://ai/alt.png", "ai_candidate"))

    canvas.add_node(CanvasNode("n_asset", "asset_ref"))
    canvas.add_node(CanvasNode("n_shot1", "render_shot", upstream_ids=["n_asset"]))
    canvas.add_node(CanvasNode("n_shot2", "render_shot", upstream_ids=["n_asset"]))
    canvas.add_node(CanvasNode("n_cut", "assembly", upstream_ids=["n_shot1", "n_shot2"]))

    # Task-Identity: requires explicit user budget confirmation before submission
    draft = canvas.create_draft_task(
        node_id="n_shot1", provider="comfyui_8400", prompt="Hero walks on beach", asset_ids=["char_hero"], estimated_cost_units=1.5
    )
    assert draft.state == MediaTaskState.DRAFT_PENDING_CONFIRM
    with pytest.raises(MediaBudgetError):
        canvas.confirm_and_submit(draft.task_id, user_confirmed=False)

    canvas.confirm_and_submit(draft.task_id, user_confirmed=True)
    canvas.mark_generated(draft.task_id, "/data/yingda/Story/episode_01/outputs/shot1.mp4")
    canvas.adopt_after_qc(draft.task_id, qc_passed=True, notes="Face consistent")
    assert draft.state == MediaTaskState.ADOPTED

    # Upstream change marks ONLY affected downstream nodes stale (local re-render, not whole show)
    stale_nodes = canvas.mark_upstream_changed("n_shot1", "camera_angle_tweak")
    assert stale_nodes == ["n_cut"]
    assert canvas.nodes["n_shot2"].stale is False
    assert canvas.nodes["n_cut"].stale is True


def test_10_forge_3_tier_failover_and_a2a_hmac_bus():
    tiers = [
        ModelTier("qwen38-flash-next", "https://192.168.51.18:19443/v1", "nvidia/Qwen3.8-Flash-Next-FP4-Local", 262144, "campus_gateway"),
        ModelTier("qwen4-a5000", "http://10.33.112.141:18085/v1", "qwen4-35b-a3b-ud-q4_k_m", 262144, "lan_a5000"),
        ModelTier("qwen38-27b", "http://127.0.0.1:8763/v1", "default", 32768, "local"),
    ]
    router = FailoverRouter(tiers, mode=RoutingMode.FLASH_PRIMARY)

    # Simulate Tier 1 campus relay offline -> automatic failover to Tier 2 A5000 Strata 256K!
    def _caller(tier: ModelTier) -> str:
        if tier.alias == "qwen38-flash-next":
            raise ConnectionError("503 relay unavailable")
        return f"OK_FROM_{tier.alias}"

    r = router.invoke(prompt_tokens=64000, caller=_caller)
    assert r["resolved_alias"] == "qwen4-a5000"
    assert r["fallback_used"] is True

    # Zero-restart hot-switch to LOCAL_ONLY skips campus gateway completely
    router.set_mode(RoutingMode.LOCAL_ONLY)
    assert [t.alias for t in router.ordered_candidates()] == ["qwen4-a5000", "qwen38-27b"]

    # Google A2A AgentCard + HMAC verification + concise client translation
    card = build_agent_card("The Grass Agent", "http://127.0.0.1:8900")
    assert card["capabilities"]["pushNotifications"] is True
    raw = b'{"task_id":"p12_a2a_01","forge_state":"COMPLETED","final_summary":"All tests green"}'
    sig = sign_payload(raw, "shared-secret")
    assert verify_signature(raw, sig, "shared-secret") is True
    assert verify_signature(raw, "sha256=deadbeef", "shared-secret") is False
    msg = translate_for_client({"task_id": "p12_a2a_01", "forge_state": "COMPLETED", "final_summary": "All tests green"})
    assert "p12_a2a_01" in msg and len(msg) <= 180


def test_11_1m_native_strata_ultra_long_context_and_relay_failover():
    tiers = [
        ModelTier("qwen38-flash-next", "https://192.168.51.18:19443/v1", "nvidia/Qwen3.8-Flash-Next-FP4-Local", 262144, "campus_gateway"),
        ModelTier("qwen4-a5000", "http://10.33.112.141:18085/v1", "qwen4-35b-a3b-ud-q4_k_m", 1048576, "lan_a5000"),
        ModelTier("qwen38-27b", "http://127.0.0.1:8763/v1", "default", 32768, "local"),
    ]
    router = FailoverRouter(tiers, mode=RoutingMode.FLASH_PRIMARY)
    # 400K-token prompt overflows 262K Tier-1 and automatically routes straight to 1M Native Strata!
    r = router.invoke(prompt_tokens=400_000, caller=lambda t: f"OK_1M_{t.alias}")
    assert r["resolved_alias"] == "qwen4-a5000"
    assert r["attempts"][0]["skipped"] == "context_overflow"


def test_12_b2b_mission_blocker_partitioning_and_idempotency():
    hub = B2BCoDriverHub()
    phases = [
        {"id": "P1", "title": "Complete backend checkout", "human_gate": "none"},
        {"id": "P2", "title": "WeChat DevTools QR login", "human_gate": "wechat_qr", "audience": "owner"},
        {"id": "P3", "title": "Generate 12 OA drafts", "human_gate": "none"},
    ]
    m1 = hub.submit_mission("hongmeiren", "V1.6 Sprint", phases, actor_id="dot", idempotency_key="k-001")
    assert m1["runnable_count"] == 2
    assert m1["blocked_count"] == 1
    assert m1["status"] == "queued"
    assert "[FORGE_MILESTONE_COMPLETE:hongmeiren]" in m1["stop_markers"]

    # Idempotent replay (AgentContinue retry) does not duplicate blockers or missions
    m2 = hub.submit_mission("hongmeiren", "V1.6 Sprint", phases, actor_id="dot", idempotency_key="k-001")
    assert m2["idempotent_replay"] is True
    assert len(hub.blockers) == 1


def test_13_four_tier_test_honesty_and_drift_detector():
    hub = B2BCoDriverHub()
    with pytest.raises(ValueError):
        hub.record_test_run("hongmeiren", "native_simulator", passed=12, environment_tag="PREVIEW_TEST")

    hub.record_test_run("hongmeiren", "browser_preview", passed=235, environment_tag="PREVIEW_TEST")
    drifted = hub.record_test_run("hongmeiren", "browser_preview", passed=229, environment_tag="PREVIEW_TEST")
    assert drifted.drift_detected is True
    assert "235 -> 229" in drifted.drift_reason

    reconciled = hub.record_test_run(
        "hongmeiren", "browser_preview", passed=229, environment_tag="PREVIEW_TEST",
        reconciliation_note="V1.5 reconciled: 235 cumulative vs 229 V1.4 run",
    )
    assert reconciled.drift_detected is False


def test_14_codriver_lease_fencing_and_client_sanitization():
    hub = B2BCoDriverHub()
    ok1, l1, _ = hub.acquire_lease("hongmeiren", "dot", branch="dev", now=100.0)
    assert ok1 and l1.generation == 1
    # Competing local agent blocked on same branch, allowed on isolated worktree
    ok2, _, msg2 = hub.acquire_lease("hongmeiren", "qwen4-a5000", branch="dev", now=120.0)
    assert not ok2 and "conflict" in msg2
    ok3, _, _ = hub.acquire_lease("hongmeiren", "qwen4-a5000", branch="wt/posters", now=120.0)
    assert ok3

    # Dual-audience client report strips IPs, internal paths, and pricing
    hub.submit_mission(
        "hongmeiren", "Confirm",
        [{"id": "C1", "title": "Confirm SKU on 192.168.51.18:8810 price ¥396/3年 /data/yingda/db", "human_gate": "client_confirm", "audience": "client"}],
    )
    rep = hub.build_client_report("hongmeiren", ["Milestone V1.5 deployed at 10.33.112.141:18085"])
    joined = " ".join(rep["milestones"] + rep["client_confirmations"])
    assert "192.168.51.18" not in joined
    assert "10.33.112.141" not in joined
    assert "/data/yingda" not in joined
    assert "¥396" not in joined


def test_15_loopforge_zero_token_gate_and_rsi_prescription_evolution():
    hub = LoopForgeRSIHub()
    hub.register_sop(LoopSOP("c_end_studio_4k_drop", domain="c_end"))
    r1 = hub.evaluate_run(
        "c_end_studio_4k_drop",
        [{"gate_id": "G_4K_RES", "exit_code": 1, "rework_attempts": 1}],
    )
    assert r1["health_score"] == 60
    assert len(r1["prescriptions"]) == 1
    evolved = hub.apply_prescription(r1["prescriptions"][0].prescription_id)
    assert evolved.version == 2
    assert len(evolved.quality_gates) == 1 and evolved.quality_gates[0]["zero_token"] is True
    assert len(evolved.role_rules) == 1


def test_16_loopforge_watermark_brake_zero_token_noop():
    hub = LoopForgeRSIHub()
    hub.register_schedule("cron_05_arch_guard", max_watermark=10)
    assert hub.tick_schedule("cron_05_arch_guard", pending_queue_depth=4)["outcome"] == "DISPATCHED"
    braked = hub.tick_schedule("cron_05_arch_guard", pending_queue_depth=10)
    assert braked["outcome"] == "NOOP_WATERMARK_BRAKE"
    assert braked["zero_token_braked"] is True


def test_17_c_end_studio_4k_drop_brake_protects_review_queue():
    hub = LoopForgeRSIHub()
    hub.register_schedule("cron_06_studio_4k_drop", max_watermark=10)
    assert hub.tick_schedule("cron_06_studio_4k_drop", pending_queue_depth=3)["outcome"] == "DISPATCHED"
    assert hub.tick_schedule("cron_06_studio_4k_drop", pending_queue_depth=10)["zero_token_braked"] is True
