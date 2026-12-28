"""Single-source-of-truth capability manifest helper for self-hosted chat agents."""
from __future__ import annotations

from typing import Any, Sequence

DEFAULT_CAPABILITIES: tuple[dict[str, str], ...] = (
    {
        "id": "merged_forward_recursive_parse",
        "label": "Merged-forward chat history recursive parsing",
        "status": "enabled",
        "since_ref": "self-host-v1.3.7",
        "notes": "Viewport stitching, quote-back sender reconciliation, cycle guard, and bounded max_depth.",
    },
    {
        "id": "status_wording_honesty_guard",
        "label": "Deterministic status-to-wording honesty guard",
        "status": "enabled",
        "since_ref": "self-host-v1.3.6",
        "notes": "Static enum wording table, negation awareness, unknown-enum counting, and receipt_ref keys.",
    },
    {
        "id": "route_latency_telemetry",
        "label": "capture->enqueue->route latency percentiles",
        "status": "enabled",
        "since_ref": "self-host-v1.3.5",
        "notes": "Real monotonic+wall inbound timestamps only, zero synthetic rows.",
    },
    {
        "id": "group_daily_digest",
        "label": "Deterministic daily group digest with retention-gap disclaimer",
        "status": "enabled",
        "since_ref": "self-host-v1.3.7",
        "notes": "Exact counts from archived rows with explicit gap disclosure.",
    },
    {
        "id": "send_file_attachment",
        "label": "Direct Word/PDF/HTML attachment upload",
        "status": "not_supported",
        "since_ref": "honest-boundary",
        "notes": "Declare unsupported explicitly until attachment transport is verified end-to-end.",
    },
)


def get_capability_manifest(
    capabilities: Sequence[dict[str, str]] = DEFAULT_CAPABILITIES,
) -> dict[str, Any]:
    """Return structured capability manifest grouped by status."""
    items = [dict(c) for c in capabilities]
    return {
        "schema": "weflow.capability_manifest.v1",
        "enabled": [c["id"] for c in items if c["status"] == "enabled"],
        "partial": [c["id"] for c in items if c["status"] == "partial"],
        "not_supported": [c["id"] for c in items if c["status"] == "not_supported"],
        "capabilities": items,
    }


def render_capability_manifest_prompt(
    capabilities: Sequence[dict[str, str]] = DEFAULT_CAPABILITIES,
) -> str:
    """Render concise capability truth block to prevent self-contradictions."""
    enabled = [c["label"] + f" ({c['since_ref']})" for c in capabilities if c["status"] == "enabled"]
    blocked = [c["label"] + f" ({c['notes']})" for c in capabilities if c["status"] == "not_supported"]
    return (
        "[Capability manifest — single source of truth; do not contradict or invent skills]\n"
        + "Enabled: " + "; ".join(enabled) + ".\n"
        + "Not supported: " + "; ".join(blocked) + "."
    )
