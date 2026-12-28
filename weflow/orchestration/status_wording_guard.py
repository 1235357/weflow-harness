"""Deterministic runtime status-to-wording honesty guard and catchup prompt hints.

Pure Python 3.10+ standard library only. Contains no desktop automation, network I/O,
or private host/room identifiers.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, MutableMapping, Sequence

CATCHUP_REASON_SERVICE_RESTART = "service_restart"
CATCHUP_REASON_VIEWPORT_SCROLL_GAP = "viewport_scroll_gap"

STATUS_WORDING_POLICY: dict[str, dict[str, tuple[str, ...]]] = {
    "accepted": {
        "allowed_terms": ("已接收", "已受理", "已收单", "待处理"),
        "forbidden_claims": (
            "已送达", "已经送达", "已完成", "已经完成", "已上线", "已经上线",
            "已合并", "已经合并", "已发布", "发送成功", "投递成功",
        ),
    },
    "queued": {
        "allowed_terms": ("排队中", "已入队", "等待执行", "待发送"),
        "forbidden_claims": (
            "已送达", "已经送达", "已完成", "已经完成", "已上线", "已经上线",
            "已合并", "已经合并", "已发布", "发送成功", "投递成功", "已执行完毕",
        ),
    },
    "running": {
        "allowed_terms": ("运行中", "执行中", "处理中", "正在执行"),
        "forbidden_claims": (
            "已送达", "已经送达", "已完成", "已经完成", "已上线", "已经上线",
            "已合并", "已经合并", "已发布", "发送成功", "投递成功", "已执行完毕",
        ),
    },
    "pending": {
        "allowed_terms": ("待处理", "等待中", "待确认", "尚未完成"),
        "forbidden_claims": (
            "已送达", "已经送达", "已完成", "已经完成", "已上线", "已经上线",
            "已合并", "已经合并", "已发布", "发送成功", "投递成功",
        ),
    },
    "sent": {
        "allowed_terms": ("已发送", "网关已发送", "已发出"),
        "forbidden_claims": ("对方已读", "已读回执已确认"),
    },
    "delivered": {
        "allowed_terms": ("已送达", "已投递", "投递成功", "已发送"),
        "forbidden_claims": ("对方已读",),
    },
    "blocked": {
        "allowed_terms": ("已拦截", "受阻", "被阻断", "未放行"),
        "forbidden_claims": (
            "已送达", "已经送达", "已发送", "已经发送", "发送成功", "投递成功",
            "已完成", "已经完成", "已上线", "已经上线", "已合并", "已经合并", "已放行",
        ),
    },
    "failed": {
        "allowed_terms": ("失败", "未成功", "执行失败", "发送失败"),
        "forbidden_claims": (
            "已送达", "已经送达", "发送成功", "投递成功",
            "已完成", "已经完成", "已上线", "已经上线", "已合并", "已经合并", "执行成功",
        ),
    },
    "unknown": {
        "allowed_terms": ("状态未知", "结果未确认", "待核验", "未确认"),
        "forbidden_claims": (
            "已送达", "已经送达", "已完成", "已经完成", "已上线", "已经上线",
            "已合并", "已经合并", "发送成功", "投递成功", "已确认完成",
        ),
    },
    "suppressed_policy": {
        "allowed_terms": ("按策略静默", "按策略未发送", "策略拦截", "未发送"),
        "forbidden_claims": (
            "已发送", "已经发送", "已送达", "已经送达", "发送成功", "投递成功", "已推送",
        ),
    },
    "draft_open": {
        "allowed_terms": ("草稿 PR", "Draft PR", "待合入", "已开草稿", "待评审"),
        "forbidden_claims": (
            "已合并", "已经合并", "已合入", "已经合入",
            "已上线", "已经上线", "已正式发布", "已全量上线",
        ),
    },
    "merged": {
        "allowed_terms": ("已合并", "已合入", "PR 已合并"),
        "forbidden_claims": (),
    },
}

UNREGISTERED_FALLBACK_POLICY: dict[str, tuple[str, ...]] = {
    "allowed_terms": ("状态待核验", "以原始回执为准", "未登记状态（按未确认处理）"),
    "forbidden_claims": (
        "已送达", "已经送达", "已完成", "已经完成", "已上线", "已经上线",
        "已合并", "已经合并", "已发布", "发送成功", "投递成功",
    ),
}

_CLAUSE_SPLIT_RE = re.compile(r"[，,。；;！!？?\n]")
_QUOTE_WRAP_CHARS = "“”\"'「」『』《》` "
_NEGATION_OR_CONTRAST_MARKERS: tuple[str, ...] = (
    "尚未",
    "还没",
    "还未",
    "并未",
    "并非",
    "不是",
    "不算",
    "不代表",
    "不等于",
    "不能",
    "不可",
    "不要",
    "严禁",
    "禁止",
    "切勿",
    "避免",
    "而非",
    "而不是",
    "说成",
    "当成",
    "当作",
    "误称",
    "声称",
    "解释成",
    "理解成",
    "是否",
    "是不是",
    "有无",
    "没有",
    "未",
    "没",
)


def format_catchup_prompt_hint(catchup_reason: str | None) -> str:
    """Return deterministic catchup prompt hint; only claim restart on `service_restart`."""
    reason = str(catchup_reason or "").strip().lower()
    if reason == CATCHUP_REASON_SERVICE_RESTART:
        return (
            "请只发 1 条自然简练的汇总补答（如“刚重启补看了下前面的对话……”），"
            "2-4 短句覆盖关键未答点，绝不逐条刷屏或发送回显道歉元消息。"
        )
    return "以下是因视口滚动刚补采到的近期群消息，请直接自然回应，不要声称刚重启。"


def _is_negated_or_contrasted_claim(text: str, start: int, end: int) -> bool:
    """Return True if a matched claim at `[start:end]` is explicitly negated or meta-quoted in its clause."""
    before = text[:start]
    parts = _CLAUSE_SPLIT_RE.split(before)
    clause_prefix = parts[-1] if parts else before
    window = clause_prefix[-18:].strip(_QUOTE_WRAP_CHARS)
    for marker in _NEGATION_OR_CONTRAST_MARKERS:
        if marker in window:
            return True
    after = text[end : end + 6]
    if ("吗" in after or "？" in after or "?" in after) and any(
        q in clause_prefix[-12:] for q in ("真", "已经", "是不是", "是否", "到底")
    ):
        return True
    return False


def check_status_wording(
    reply_text: str,
    observed_statuses: Sequence[Mapping[str, Any] | str] | None,
    *,
    receipt_ref: str = "",
    unknown_enum_counts: MutableMapping[str, int] | None = None,
) -> dict[str, Any]:
    """Deterministically verify `reply_text` against `STATUS_WORDING_POLICY` for `observed_statuses`."""
    text = str(reply_text or "")
    ref = str(receipt_ref or "").strip()
    violations: list[dict[str, Any]] = []
    unknown_enums: list[dict[str, Any]] = []
    local_unknown_counts: dict[str, int] = {}

    for raw_item in observed_statuses or ():
        if isinstance(raw_item, str):
            raw_status = raw_item.strip()
            field = "status"
            source_id = ""
        elif isinstance(raw_item, Mapping):
            raw_status = str(raw_item.get("status") or "").strip()
            field = str(raw_item.get("field") or "status").strip() or "status"
            source_id = str(raw_item.get("source_id") or "").strip()
        else:
            continue

        if not raw_status:
            continue

        norm_status = raw_status.lower()
        is_registered = norm_status in STATUS_WORDING_POLICY
        if is_registered:
            policy = STATUS_WORDING_POLICY[norm_status]
        else:
            policy = UNREGISTERED_FALLBACK_POLICY
            local_unknown_counts[raw_status] = local_unknown_counts.get(raw_status, 0) + 1
            if unknown_enum_counts is not None:
                unknown_enum_counts[raw_status] = int(unknown_enum_counts.get(raw_status, 0)) + 1
            unknown_enums.append(
                {
                    "status": raw_status,
                    "field": field,
                    "source_id": source_id,
                    "receipt_ref": ref,
                    "fallback_policy": "conservative_unregistered",
                }
            )

        for claim in policy["forbidden_claims"]:
            if not claim or claim not in text:
                continue
            hit_unnegated = False
            search_from = 0
            while True:
                idx = text.find(claim, search_from)
                if idx < 0:
                    break
                end_idx = idx + len(claim)
                if not _is_negated_or_contrasted_claim(text, idx, end_idx):
                    hit_unnegated = True
                    break
                search_from = end_idx
            if hit_unnegated:
                violations.append(
                    {
                        "status": raw_status,
                        "normalized_status": norm_status if is_registered else "unregistered",
                        "field": field,
                        "source_id": source_id,
                        "forbidden_claim": claim,
                        "allowed_terms": list(policy["allowed_terms"]),
                        "receipt_ref": ref,
                    }
                )
                break

    return {
        "passed": len(violations) == 0,
        "violations": violations,
        "unknown_enums": unknown_enums,
        "unknown_enum_counts": local_unknown_counts,
        "receipt_ref": ref,
    }


def format_status_violation_correction(check_result: Mapping[str, Any]) -> str:
    """Build a deterministic conservative correction note when an outbound over-claim is caught."""
    if not isinstance(check_result, Mapping) or check_result.get("passed", True):
        return ""
    violations = check_result.get("violations")
    if not isinstance(violations, Sequence) or not violations:
        return ""
    first = violations[0] if isinstance(violations[0], Mapping) else {}
    raw_status = str(first.get("status") or "unknown").strip()
    claim = str(first.get("forbidden_claim") or "已完成").strip()
    allowed = first.get("allowed_terms") or ()
    allowed_label = str(allowed[0]) if isinstance(allowed, Sequence) and allowed else "状态待核验"
    source_id = str(first.get("source_id") or "").strip()
    ref = str(check_result.get("receipt_ref") or first.get("receipt_ref") or "").strip()
    src_part = f"（{source_id}）" if source_id else ""
    ref_part = f"，核对键 {ref}" if ref else ""
    return (
        f"（注：运行时状态词表校验修正——当前回执{src_part}状态为 {raw_status}，"
        f"仅代表“{allowed_label}”，尚未确认“{claim}”{ref_part}。）"
    )


__all__ = [
    "CATCHUP_REASON_SERVICE_RESTART",
    "CATCHUP_REASON_VIEWPORT_SCROLL_GAP",
    "STATUS_WORDING_POLICY",
    "UNREGISTERED_FALLBACK_POLICY",
    "check_status_wording",
    "format_catchup_prompt_hint",
    "format_status_violation_correction",
]
