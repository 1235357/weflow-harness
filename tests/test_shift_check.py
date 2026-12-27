"""Unit tests for explicit shift-check status labels."""
import pytest

from weflow.orchestration.shift_check import format_shift_check_label


@pytest.mark.parametrize(
    ("decision", "reason", "expected"),
    [
        ("suppressed_policy", "routine", "已检查 · 按策略例行静默"),
        ("suppressed_no_diff", "same_metrics", "已检查 · 指标无变化静默"),
        ("suppressed_policy", "review", "已检查 · 按策略静默"),
        ("gateway_sent", "", "已检查 · 已送达"),
        ("none", "", "尚未执行例行检查"),
        ("unknown", "", "待核查"),
    ],
)
def test_format_shift_check_label(decision, reason, expected):
    assert format_shift_check_label(decision, reason) == expected
