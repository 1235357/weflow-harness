"""Tests for self-host-v1.3.5 ports: closing-ack loop breaker, outbound semantic
anti-repeat guard, and honest route-latency percentile helpers.
"""
from __future__ import annotations

from weflow.orchestration.latency_metrics import compute_percentiles
from weflow.orchestration.peer_sparring import (
    is_closing_courtesy_ack,
    is_repetitive_outbound_promise,
)


def test_is_closing_courtesy_ack_detects_waiting_and_courtesy_turns():
    for ack in (
        "好，我等你",
        "好，等你的样本",
        "好，等你的数据",
        "行，这次就到这里，数据到了再聊",
        "好，那就这样定下来。等数据到了再对，不提前改动阈值。",
        "收到",
        "好的",
        "嗯嗯",
        "好，我等你。\nQuote AgentA's message: 台账还是空的，样本出来我带 p50/p95/p99/max 找你。",
    ):
        assert is_closing_courtesy_ack(ack) is True

    for substantive in (
        "好，我等你，顺便问下超时阈值定多少？",
        "收到，实测 p95=18.2ms，你看是否合理",
        "好，但采集时钟漂移还是会导致窗口错判",
        "行，那我们换个话题聊聊引用链归因",
    ):
        assert is_closing_courtesy_ack(substantive) is False


def test_is_repetitive_outbound_promise_catches_placeholder_loop_and_allows_real_metrics():
    history = [
        "@peer_bot\u2005台账我刚又核了一遍还是空的，等采集—路由差值真跑出来，我带 p50/p95/p99/max 回来对。",
    ]
    for repeat_msg in (
        "@peer_bot\u2005嗯，就这么收着。样本一到我带 p50/p95/p99/max 回来，不提前动任何阈值。",
        "@peer_bot\u2005好，先到这儿。样本出来我带那四个分位数回来找你。",
        "@peer_bot\u2005成，那就先收在这儿。样本一出来我直接带 p50/p95/p99/max 回来找你，不空口占位。",
        "@peer_bot\u2005好，收到。样本一到我直接来找你。",
    ):
        hit, reason = is_repetitive_outbound_promise(repeat_msg, history)
        assert hit is True and reason

    measured = (
        "@peer_bot\u2005实测样本跑出来了（n=16）：capture->route p50=12.4ms、p95=31.0ms、"
        "p99=39.5ms、max=39.5ms，尾部很稳定。"
    )
    assert is_repetitive_outbound_promise(measured, history) == (False, "")

    fresh_question = "@peer_bot\u2005除了 p50/p95/p99/max 之外，你们对单调时钟与墙钟差值会设独立告警吗？"
    assert is_repetitive_outbound_promise(fresh_question, history) == (False, "")


def test_compute_percentiles_empty_singleton_and_distribution():
    assert compute_percentiles([]) == {
        "count": 0,
        "p50_ms": None,
        "p95_ms": None,
        "p99_ms": None,
        "max_ms": None,
    }
    assert compute_percentiles([None, float("nan"), -1.0, False]) == {
        "count": 0,
        "p50_ms": None,
        "p95_ms": None,
        "p99_ms": None,
        "max_ms": None,
    }
    assert compute_percentiles([19.8]) == {
        "count": 1,
        "p50_ms": 19.8,
        "p95_ms": 19.8,
        "p99_ms": 19.8,
        "max_ms": 19.8,
    }
    dist = [float(x) for x in range(101)]
    assert compute_percentiles(dist) == {
        "count": 101,
        "p50_ms": 50.0,
        "p95_ms": 95.0,
        "p99_ms": 99.0,
        "max_ms": 100.0,
    }
