"""Operator-facing status labels for policy-silenced routine shift checks."""
from __future__ import annotations


def format_shift_check_label(decision: str, reason: str = "") -> str:
    """Return an explicit operator-facing status label for the three-shift check."""
    dec = str(decision or "").strip()
    rsn = str(reason or "").strip()
    if dec == "suppressed_policy" and rsn == "routine":
        return "已检查 · 按策略例行静默"
    if dec == "suppressed_no_diff" or rsn == "same_metrics":
        return "已检查 · 指标无变化静默"
    if dec == "suppressed_policy":
        return "已检查 · 按策略静默"
    if dec == "gateway_sent":
        return "已检查 · 已送达"
    if dec == "none":
        return "尚未执行例行检查"
    return "待核查"
