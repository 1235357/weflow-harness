"""Pure-Python route-latency percentile helpers (`capture -> enqueue -> route`).

Pure Python 3.10+ standard library only. Contains no desktop automation, network I/O,
or private host/room identifiers.
"""
from __future__ import annotations

import math
from typing import Any, Sequence


def compute_percentiles(values: Sequence[float]) -> dict[str, Any]:
    """Compute `{count, p50_ms, p95_ms, p99_ms, max_ms}` (`None` percentiles when `count == 0`)."""
    cleaned: list[float] = []
    for item in values or ():
        if item is None or isinstance(item, bool):
            continue
        try:
            fval = float(item)
        except (TypeError, ValueError):
            continue
        if math.isnan(fval) or math.isinf(fval) or fval < 0.0:
            continue
        cleaned.append(fval)

    n = len(cleaned)
    if n == 0:
        return {
            "count": 0,
            "p50_ms": None,
            "p95_ms": None,
            "p99_ms": None,
            "max_ms": None,
        }

    cleaned.sort()

    def _pct(q: float) -> float:
        if n == 1:
            return round(cleaned[0], 2)
        pos = (q / 100.0) * (n - 1)
        lo = int(math.floor(pos))
        hi = int(math.ceil(pos))
        val = cleaned[lo] + (pos - lo) * (cleaned[hi] - cleaned[lo])
        return round(val, 2)

    return {
        "count": n,
        "p50_ms": _pct(50.0),
        "p95_ms": _pct(95.0),
        "p99_ms": _pct(99.0),
        "max_ms": round(cleaned[-1], 2),
    }


__all__ = ["compute_percentiles"]
