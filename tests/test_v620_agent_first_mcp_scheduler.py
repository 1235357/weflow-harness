"""WeFlow-Harness v6.2.0 (Phase AA) tests: MCP readOnlyHint, pre-prune filtering, dispatcher & sanitized drawio."""
from __future__ import annotations

import math
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import weflow
from weflow import (
    AgentReportDispatcher,
    DomainToolPruner,
    MCPReadOnlyAnnotationRegistry,
    MCPToolAnnotations,
    PowerContextEngine,
    RoleToolPruner,
    WeFlowMCPServer,
    classify_crm_telemetry,
    compute_relative_run_at,
    is_verbatim_echo,
)


def test_v620_version_and_pep562_zero_submodule_lazy_footprint():
    assert tuple(int(x) for x in weflow.__version__.split(".")[:2]) >= (6, 2)
    for sym in (
        "MCPToolAnnotations",
        "MCPReadOnlyAnnotationRegistry",
        "RoleToolPruner",
        "DomainToolPruner",
        "AgentReportDispatcher",
        "compute_relative_run_at",
        "is_verbatim_echo",
        "classify_crm_telemetry",
    ):
        assert sym in weflow.__all__

    code = (
        "import sys, weflow; "
        "subs = [m for m in sys.modules if m.startswith('weflow.')]; "
        "print(len(sys.modules), len(subs), weflow.__version__)"
    )
    out = subprocess.check_output([sys.executable, "-c", code], text=True).strip()
    mod_count_s, sub_count_s, ver = out.split()
    assert tuple(int(x) for x in ver.split(".")[:2]) >= (6, 2)
    assert int(sub_count_s) == 0
    assert int(mod_count_s) < 85


def test_mcp_readonly_registry_and_weflow_server_30_tools():
    reg = MCPReadOnlyAnnotationRegistry(["alpha_read", "beta_read"])
    raw = {"name": "alpha_read", "inputSchema": {"type": "object"}}
    annotated = reg.annotate_schema("alpha_read", raw)
    assert annotated["annotations"] == {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}
    assert "annotations" not in raw  # input dict never mutated
    assert reg.classify_access(annotated) == "read"

    unknown_ann = reg.annotate_schema("unknown_write", {"name": "unknown_write"})
    assert unknown_ann["annotations"] == {"readOnlyHint": False}
    assert reg.classify_access(unknown_ann) == "write"
    assert isinstance(MCPToolAnnotations(read_only_hint=False).to_mcp_dict(), dict)

    srv = WeFlowMCPServer()
    listed = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    tools = listed["result"]["tools"]
    assert len(tools) >= 30
    by_name = {t["name"]: t for t in tools}
    assert by_name["weflow_status"]["annotations"]["readOnlyHint"] is True
    assert by_name["weflow_wechat_send"]["annotations"]["readOnlyHint"] is False
    assert by_name["weflow_eval_evolution_gate"]["annotations"]["readOnlyHint"] is False


def test_role_tool_pruner_pre_early_return_and_negative_inventory():
    assert DomainToolPruner is RoleToolPruner
    reg = MCPReadOnlyAnnotationRegistry(["get_current_time", "forge_org_brief", "forge_b2b_projects", "project_get"])

    # Small pool (<=20) AND inventory query MUST BOTH still enforce read_only_tools_only fail-closed
    small_pool = ["get_current_time", "forge_org_brief", "schedule_create", "weflow_wechat_send"]
    ro_small = RoleToolPruner.prune("有哪些工具", small_pool, threshold=20, read_only_tools_only=True, read_only_tools=reg)
    assert ro_small == ["get_current_time", "forge_org_brief"]
    assert RoleToolPruner.prune("list tools", small_pool, read_only_tools_only=True, read_only_tools=None) == []

    mega_pool = [
        "get_current_time",
        "project_list",
        "project_get",
        "memory_search",
        "schedule_create",
        "schedule_list",
        "forge_org_brief",
        "forge_b2b_projects",
    ] + [f"extra_{i}" for i in range(18)]

    # Prompt containing "功能" MUST retain schedule_create and MUST NOT dump full inventory
    sched_pruned = RoleToolPruner.prune("请在五分钟后主动向本群汇报你目前的运行状态和已经具备的功能", mega_pool)
    assert "schedule_create" in sched_pruned
    assert len(sched_pruned) < len(mega_pool)

    # explicit tool inventory phrase returns full pool
    inv_pruned = RoleToolPruner.prune("请列出你可以调用哪些工具", mega_pool)
    assert len(inv_pruned) == len(mega_pool)


def test_relative_delay_anti_echo_dispatcher_and_crm_honesty():
    iso = compute_relative_run_at(delay_minutes=5, now_epoch=1700000000.0)
    assert "T" in iso and "+08:00" in iso
    with pytest.raises(ValueError):
        compute_relative_run_at(delay_minutes=math.nan)
    with pytest.raises(ValueError):
        compute_relative_run_at(delay_seconds=0)
    with pytest.raises(ValueError):
        compute_relative_run_at(delay_minutes=True)  # type: ignore[arg-type]

    assert is_verbatim_echo("汇报运行状态与全部能力", "好的，收到：汇报运行状态与全部能力！") is True
    assert is_verbatim_echo("全面的阐述现状", "1. 双节点服务在线；2. 全量单测通过。") is False

    sent_calls: list[dict] = []
    synth_calls: list[dict] = []

    dispatcher_acl = AgentReportDispatcher(
        synthesizer=lambda **kw: (synth_calls.append(kw), {"ok": True, "body": "ok"})[1],
        sender=lambda **kw: (sent_calls.append(kw), {"status": "sent"})[1],
        acl_checker=lambda chat: chat != "restricted_room",
    )
    denied = dispatcher_acl.dispatch(chat_id="restricted_room", directive="汇报进度", schedule_id="s1", scheduled_for=100.0)
    assert denied["delivered"] is False and denied["permanent_failure"] is True
    assert synth_calls == [] and sent_calls == []  # ACL runs BEFORE synthesizer

    echo_dispatcher = AgentReportDispatcher(
        synthesizer=lambda **kw: {"ok": True, "body": "好的，汇报一下最新进展"},
        sender=lambda **kw: (sent_calls.append(kw), {"status": "sent"})[1],
    )
    echoed = echo_dispatcher.dispatch(chat_id="ops_room", directive="汇报一下最新进展", schedule_id="s2", scheduled_for=200.0)
    assert echoed["delivered"] is False and echoed["reason"] == "verbatim_echo_rejected"
    assert sent_calls == []

    ok_dispatcher = AgentReportDispatcher(
        synthesizer=lambda **kw: {"ok": True, "body": "全部研发管线运行正常，零阻塞。"},
        sender=lambda **kw: (sent_calls.append(kw), {"status": "sent"})[1],
    )
    ok = ok_dispatcher.dispatch(chat_id="ops_room", directive="汇报进展", title="状态播报", schedule_id="s3", scheduled_for=300.0)
    assert ok["delivered"] is True and ok["synthesized_by_agent"] is True
    assert len(sent_calls) == 1

    # CRM honesty classification
    demo_cls = classify_crm_telemetry({
        "metrics": {
            "accounts": {"value": [{"account_id": "demo-a", "project_id": "client-demo"}]},
            "crm_send_quota": {"value": None, "blocked": "401 Bearer secret-tok https://internal.example"},
        }
    })
    assert demo_cls["production_verified"] is False
    assert demo_cls["all_mock_accounts"] is True
    assert "secret-tok" not in str(demo_cls["blocked_fields"]) and "[redacted]" in str(demo_cls["blocked_fields"])

    empty_cls = classify_crm_telemetry({"metrics": {"accounts": {"value": []}}})
    assert empty_cls["all_mock_accounts"] is False and empty_cls["production_verified"] is False


def test_power_context_two_way_family_isolation(tmp_path: Path):
    eng = PowerContextEngine(tmp_path / "pc_v620.sqlite3", embedding_url="")
    try:
        eng.commit_artifact("corp-a", "project:hongmeiren", "brief", "Project Brief", "Enterprise milestone deliverable.")
        eng.commit_artifact("priv-f", "group:家", "note", "Personal Note", "Private family grocery reminder.")

        # Calling from private family scope cannot read enterprise scopes even when requested explicitly
        fam_only = eng.recall(["org:spartina", "project:hongmeiren", "group:家"], "Project Private", caller_scope="group:家")
        assert fam_only["effective_scopes"] == ["group:家"]
        assert all(it["scope_id"] == "group:家" for it in fam_only["items"])

        # Omitting caller_scope cannot read group:家 even when explicitly passed in scope_ids
        no_caller = eng.recall(["group:家"], "Personal", caller_scope="")
        assert no_caller["effective_scopes"] == []
        assert no_caller["items"] == []
    finally:
        eng.close()


def test_v620_drawio_diagram_valid_sanitized_and_zero_overlap():
    diag_path = Path(__file__).resolve().parents[1] / "docs/diagrams/05-agent-first-mcp-readonly-and-scheduler.drawio"
    raw = diag_path.read_text(encoding="utf-8")
    for forbidden in ("192.168.", "10.33.", "自适应", "雨影", "yingda", "/data/"):
        assert forbidden not in raw

    root = ET.fromstring(raw)
    boxes: list[tuple[str, float, float, float, float]] = []
    for cell in root.findall(".//mxCell"):
        if cell.attrib.get("vertex") == "1":
            geo = cell.find("mxGeometry")
            assert geo is not None
            x = float(geo.attrib["x"])
            y = float(geo.attrib["y"])
            w = float(geo.attrib["width"])
            h = float(geo.attrib["height"])
            boxes.append((cell.attrib["id"], x, y, x + w, y + h))

    assert len(boxes) >= 16
    for i, (id1, x1a, y1a, x1b, y1b) in enumerate(boxes):
        for id2, x2a, y2a, x2b, y2b in boxes[i + 1 :]:
            overlap = (x1a < x2b and x1b > x2a) and (y1a < y2b and y1b > y2a)
            assert not overlap, f"Overlapping boxes: {id1} and {id2}"
