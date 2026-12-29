"""Offline runnable demonstration of the three operational guards (zero network calls)."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from weflow.agentops.operator_guards import (
    MemoryRecord,
    consolidate_scoped_memories,
    evaluate_positive_readiness,
    verify_paste_readback,
)


def main() -> int:
    paste_mismatch = verify_paste_readback(
        intended_text="Cut v2 passed review on Thursday.",
        observed_readback="Draft note I was still typing...",
    )
    healthy_only = evaluate_positive_readiness({"status": "healthy"}, http_status=200)
    ready_idle = evaluate_positive_readiness({"ready": True, "busy": False}, http_status=200)

    consolidation = consolidate_scoped_memories(
        existing=[
            MemoryRecord("conv:eng", "release_rule", "Pin reviewed cut v2.", "internal_full", "owner_confirmed"),
            MemoryRecord("conv:eng", "review", "Stale auto note.", "internal_full", "auto"),
            MemoryRecord("conv:art", "review", "Palette approved.", "tech_exchange", "auto"),
            MemoryRecord("conv:eng", "dup_1", "Sync finished.", "tech_exchange", "auto"),
            MemoryRecord("conv:eng", "dup_2", "sync   finished.", "tech_exchange", "auto"),
            MemoryRecord("conv:dm", "private_note", "1-on-1 message.", "isolated_private", "auto", isolated=True),
        ],
        fresh_candidates=[
            MemoryRecord("conv:eng", "release_rule", "Auto overwrite attempt.", "internal_full", "auto"),
            MemoryRecord("conv:client", "ticket_1", "Client room turn.", "client_scoped", "auto", rsi_eligible=False),
        ],
        stale_auto_slots=frozenset({("conv:eng", "review")}),
    )

    print(
        json.dumps(
            {
                "paste_mismatch_code": paste_mismatch.code,
                "allow_send_click": paste_mismatch.allow_send_click,
                "healthy_only_state": healthy_only.state,
                "ready_idle_dispatch": ready_idle.dispatch_ready,
                "retained_keys": [r.key for r in consolidation.retained],
                "retained_slots": [[r.namespace, r.key, r.source] for r in consolidation.retained],
                "pruned_stale_auto": consolidation.pruned_stale_auto,
                "deduped_auto": consolidation.deduped_auto,
                "dropped_ineligible": consolidation.dropped_ineligible,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
