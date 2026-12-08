"""Phase K / WeFlow-Harness v5.4.0 unit tests: SenderIdentityResolver, GrassRSIDiagnostician & AgentContinue v4.4.0."""
from __future__ import annotations

from pathlib import Path

import weflow
from weflow import ContactDirectory, GrassRSIDiagnostician, SenderIdentityResolver
from weflow.forge_bridge import AGENT_CONTINUE_PROFILES, AgentFederationClient


def test_v54_version_and_agentcontinue_v44_profiles():
    assert tuple(int(p) for p in weflow.__version__.split(".")) >= (5, 4, 0)
    products = " | ".join(p.product for p in AGENT_CONTINUE_PROFILES)
    assert "v4.4.0" in products
    assert "Gemini" in products
    assert "Claude" in products
    assert len(AgentFederationClient().compatibility_matrix()) == 3


def test_v54_sender_identity_resolver_protects_groups_and_unlocks_1on1_dm(tmp_path: Path):
    cd = ContactDirectory(tmp_path / "contacts.db")
    cd.on_friend_accepted("wx_taoyuan_mgr", "李馆长", bound_projects=["taoyuan-academy"])

    # Even when UIA emits is_group=False, a registered group NEVER becomes a trigger-exempt DM
    grp_ev = SenderIdentityResolver.resolve(
        {"chat_name": "自适应", "text": "大家好", "is_group": False},
        registered_groups={"自适应", "艾岚岛红美人"},
        contact_dir=cd,
    )
    assert grp_ev["is_dm"] is False
    assert grp_ev["trigger_exempt"] is False
    assert grp_ev["confidence"] == "unknown"
    assert grp_ev["sender_name"] == ""

    # Known 1:1 DM contact gets verified identity and trigger exemption
    dm_ev = SenderIdentityResolver.resolve(
        {"chat_name": "李馆长", "text": "进度如何", "is_group": False},
        registered_groups={"自适应"},
        contact_dir=cd,
    )
    assert dm_ev["is_dm"] is True
    assert dm_ev["trigger_exempt"] is True
    assert dm_ev["sender_id"] == "wx_taoyuan_mgr"
    assert dm_ev["sender_name"] == "李馆长"
    assert dm_ev["confidence"] == "verified"
    cd.close()


def test_v54_grass_rsi_diagnostician_computes_metrics_and_prescriptions():
    report = GrassRSIDiagnostician.analyze(
        [
            {"sender_id": "", "sender_name": "unknown"},
            {"sender_id": "unknown", "sender_name": ""},
            {"sender_id": "wx_1", "sender_name": "Alice"},
        ],
        pending_approvals=7,
        projects=[{"project_id": "taoyuan-academy", "repositories": ["Yingda-Yu/taoyuan"]}, {"project_id": "demo-unmapped", "repositories": []}],
    )
    assert report["ok"] is True
    assert report["rsi_metrics"]["sender_unknown_msgs"] == 2
    assert report["rsi_metrics"]["total_user_msgs"] == 3
    assert report["rsi_metrics"]["unmapped_project_repos"] == ["demo-unmapped"]
    kinds = {p["kind"] for p in report["prescriptions"]}
    assert {"identity_grounding", "project_registry_gap", "approval_backlog"}.issubset(kinds)
    assert all(p["safety"] == "proposal_only" for p in report["prescriptions"])
