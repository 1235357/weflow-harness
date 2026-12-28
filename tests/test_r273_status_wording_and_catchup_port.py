"""Tests for self-host-v1.3.6 ports: catchup reason separation and deterministic
status-to-wording honesty guard (`STATUS_WORDING_POLICY`, `check_status_wording`,
`format_catchup_prompt_hint`, `format_status_violation_correction`).
"""
from __future__ import annotations

from weflow.orchestration.status_wording_guard import (
    CATCHUP_REASON_SERVICE_RESTART,
    CATCHUP_REASON_VIEWPORT_SCROLL_GAP,
    STATUS_WORDING_POLICY,
    check_status_wording,
    format_catchup_prompt_hint,
    format_status_violation_correction,
)


def test_format_catchup_prompt_hint_separates_viewport_scroll_from_restart():
    scroll_hint = format_catchup_prompt_hint(CATCHUP_REASON_VIEWPORT_SCROLL_GAP)
    assert "不要声称刚重启" in scroll_hint
    assert "刚重启补看了下" not in scroll_hint

    default_hint = format_catchup_prompt_hint(None)
    assert "不要声称刚重启" in default_hint
    assert "刚重启补看了下" not in default_hint

    restart_hint = format_catchup_prompt_hint(CATCHUP_REASON_SERVICE_RESTART)
    assert "刚重启补看了下" in restart_hint


def test_status_wording_policy_covers_all_canonical_enums():
    expected = {
        "accepted",
        "queued",
        "running",
        "pending",
        "sent",
        "delivered",
        "blocked",
        "failed",
        "unknown",
        "suppressed_policy",
        "draft_open",
        "merged",
    }
    assert expected <= set(STATUS_WORDING_POLICY.keys())
    for key in expected:
        entry = STATUS_WORDING_POLICY[key]
        assert isinstance(entry["allowed_terms"], tuple) and len(entry["allowed_terms"]) >= 1
        assert isinstance(entry["forbidden_claims"], tuple)


def test_check_status_wording_catches_overclaims_across_non_terminal_states():
    cases = [
        ("任务已送达，马上生效。", [{"status": "accepted", "field": "intake.state", "source_id": "in-1"}], "已送达"),
        ("补丁发送成功并已上线。", [{"status": "queued", "field": "delivery.status", "source_id": "d-2"}], "已上线"),
        ("脚本已经完成。", [{"status": "running", "field": "job.state", "source_id": "j-3"}], "已经完成"),
        ("该提案已合并并已上线。", [{"status": "draft_open", "field": "pr_state", "source_id": "pr-250"}], "已合并"),
        ("本轮提醒已发送给群友。", [{"status": "suppressed_policy", "field": "slot.decision", "source_id": "s-1"}], "已发送"),
        ("虽然前面没报错，但现在已经上线了。", [{"status": "pending", "field": "task.state", "source_id": "t-9"}], "已经上线"),
    ]
    for text, statuses, expected_claim in cases:
        res = check_status_wording(text, statuses, receipt_ref="evt:test-overclaim")
        assert res["passed"] is False, f"expected violation for {text!r}"
        assert len(res["violations"]) == 1
        assert res["violations"][0]["forbidden_claim"] == expected_claim
        assert res["receipt_ref"] == "evt:test-overclaim"
        note = format_status_violation_correction(res)
        assert "运行时状态词表校验修正" in note and "evt:test-overclaim" in note


def test_check_status_wording_allows_honest_negations_and_terminal_claims():
    honest_cases = [
        ("回执刚 accepted，目前未送达，还在排队处理。", [{"status": "accepted", "field": "state", "source_id": "a1"}]),
        ("目前只开了草稿 PR，还没合并，也尚未上线。", [{"status": "draft_open", "field": "pr_state", "source_id": "pr-250"}]),
        ("这个补丁不是已上线状态，并非已合并。", [{"status": "draft_open", "field": "pr_state", "source_id": "pr-251"}]),
        ("accepted 不代表已送达，不能说成已完成。", [{"status": "accepted", "field": "state", "source_id": "a2"}]),
        ("本轮按策略未发送，没有发送成功。", [{"status": "suppressed_policy", "field": "decision", "source_id": "sp1"}]),
        ("PR #153 已合并。", [{"status": "merged", "field": "pr_state", "source_id": "pr-153"}]),
        ("通知已送达。", [{"status": "delivered", "field": "delivery", "source_id": "del-1"}]),
    ]
    for text, statuses in honest_cases:
        res = check_status_wording(text, statuses, receipt_ref="evt:honest-ok")
        assert res["passed"] is True, f"unexpected false positive for {text!r}: {res}"
        assert res["violations"] == []
        assert format_status_violation_correction(res) == ""


def test_check_status_wording_unregistered_enum_counts_and_receipt_ref():
    agg_counts: dict[str, int] = {}
    res_ok = check_status_wording(
        "当前回执返回 staging_hold，状态待核验，以原始回执为准。",
        [{"status": "staging_hold", "field": "deploy.phase", "source_id": "rel-7"}],
        receipt_ref="evt:unk-001",
        unknown_enum_counts=agg_counts,
    )
    assert res_ok["passed"] is True
    assert len(res_ok["unknown_enums"]) == 1
    assert res_ok["unknown_enums"][0] == {
        "status": "staging_hold",
        "field": "deploy.phase",
        "source_id": "rel-7",
        "receipt_ref": "evt:unk-001",
        "fallback_policy": "conservative_unregistered",
    }
    assert res_ok["unknown_enum_counts"] == {"staging_hold": 1}

    res_bad = check_status_wording(
        "补丁已经上线并投递成功。",
        [
            {"status": "staging_hold", "field": "deploy.phase", "source_id": "rel-8"},
            {"status": "awaiting_canary", "field": "deploy.phase", "source_id": "rel-9"},
        ],
        receipt_ref="evt:unk-002",
        unknown_enum_counts=agg_counts,
    )
    assert res_bad["passed"] is False
    assert res_bad["violations"][0]["normalized_status"] == "unregistered"
    assert res_bad["violations"][0]["receipt_ref"] == "evt:unk-002"
    assert agg_counts == {"staging_hold": 2, "awaiting_canary": 1}
