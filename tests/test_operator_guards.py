"""Unit tests for pre-send paste readback, positive readiness, and scoped memory hygiene."""
from __future__ import annotations

from weflow.agentops.operator_guards import (
    MemoryRecord,
    consolidate_scoped_memories,
    evaluate_positive_readiness,
    verify_paste_readback,
)


def test_paste_readback_halts_on_mismatch_and_passes_after_crlf_normalization() -> None:
    ok = verify_paste_readback("Line 1\nLine 2", "Line 1\r\nLine 2   \n")
    assert ok.allow_send_click is True
    assert ok.preserve_composer is False
    assert ok.code == "readback_verified"

    blocked = verify_paste_readback("Approved v2 summary", "Unsent human draft in focus")
    assert blocked.allow_send_click is False
    assert blocked.preserve_composer is True
    assert blocked.code == "paste_readback_mismatch_preserved_for_inspection"

    missing = verify_paste_readback("Approved v2 summary", None)
    assert missing.allow_send_click is False
    assert missing.preserve_composer is True
    assert missing.code == "readback_unobserved_preserved_for_inspection"


def test_positive_readiness_distinguishes_unreachable_healthy_busy_and_ready() -> None:
    unreachable = evaluate_positive_readiness(None, http_status=None)
    assert (unreachable.state, unreachable.dispatch_ready) == ("probe_unreachable", False)

    healthy_only = evaluate_positive_readiness({"status": "healthy"}, http_status=200)
    assert (healthy_only.state, healthy_only.dispatch_ready) == ("unverified", False)

    busy = evaluate_positive_readiness({"ready": True, "busy": True}, http_status=200)
    assert (busy.state, busy.dispatch_ready) == ("busy", False)

    stale = evaluate_positive_readiness({"ready": True, "busy": False}, http_status=200, age_seconds=180.0, max_age_seconds=120.0)
    assert (stale.state, stale.dispatch_ready) == ("stale_evidence", False)

    ready = evaluate_positive_readiness({"ready": True, "busy": False}, http_status=200)
    assert (ready.state, ready.dispatch_ready) == ("online", True)


def test_scoped_memory_consolidation_protects_human_keys_and_blocks_private_dms() -> None:
    existing = [
        MemoryRecord("conv:team", "cut_policy", "Ship reviewed v2 only.", "internal_full", "human"),
        MemoryRecord("conv:team", "legacy_v11", "Old auto template.", "internal_full", "auto"),
        MemoryRecord("conv:peer", "note_a", "Check SQLite handle closure.", "tech_exchange", "auto"),
        MemoryRecord("conv:peer", "note_b", "check sqlite   handle closure.", "tech_exchange", "auto"),
        MemoryRecord("conv:home", "dm_1", "Private family chat.", "isolated_private", "auto", isolated=True),
    ]
    fresh = [
        MemoryRecord("conv:team", "cut_policy", "Auto summary trying to clobber human.", "internal_full", "auto"),
        MemoryRecord("conv:client", "c1", "Client scoped inquiry.", "client_scoped", "auto"),
        MemoryRecord("conv:peer", "fresh_topic", "Verify readback before Send.", "tech_exchange", "auto"),
    ]
    res = consolidate_scoped_memories(existing, fresh, stale_auto_keys=frozenset({"legacy_v11"}))

    by_key = {r.key: r for r in res.retained}
    assert set(by_key) == {"cut_policy", "note_a", "fresh_topic"}
    assert by_key["cut_policy"].text == "Ship reviewed v2 only."
    assert by_key["cut_policy"].source == "human"
    assert res.pruned_stale_auto == 1
    assert res.deduped_auto == 1
    assert res.dropped_ineligible == 2

def test_retire_only_the_named_summary_and_keep_confirmed_decisions() -> None:
    room_a = MemoryRecord("a", "cut", "Old export.", "internal_full", "auto")
    room_b = MemoryRecord("b", "cut", "Old export.", "internal_full", "auto")
    confirmed = MemoryRecord("c", "cut", "Wait for review.", "tech_exchange", "owner_confirmed")
    same_text = MemoryRecord("c", "other", "New export.", "tech_exchange", "auto")
    clobber = MemoryRecord("c", "cut", "New export.", "tech_exchange", "auto")
    retire = frozenset({("a", "cut"), ("c", "cut")})
    result = consolidate_scoped_memories(
        [room_a, room_b, confirmed, clobber, same_text], [room_a, clobber],
        stale_auto_slots=retire,
    )
    assert set(result.retained) == {room_b, confirmed, same_text}
    assert result.pruned_stale_auto == 4
    assert consolidate_scoped_memories(result.retained, stale_auto_slots=retire).retained == result.retained
    assert consolidate_scoped_memories([confirmed], [clobber]).retained == (confirmed,)


def test_final_text_dedupe_forgets_a_superseded_signature() -> None:
    old = MemoryRecord("a", "cut", "One.", "internal_full", "auto")
    new = MemoryRecord("a", "cut", "Two.", "internal_full", "auto")
    another = MemoryRecord("a", "extra", "one.", "internal_full", "auto")
    twin = MemoryRecord("a", "other", "  TWO. ", "internal_full", "auto")
    result = consolidate_scoped_memories([old, another], [new, twin])
    assert result.retained == (new, another)
    assert result.deduped_auto == 1


def test_private_and_untrusted_candidates_cannot_enter_the_digest() -> None:
    excluded = [
        MemoryRecord("a", "hidden", "Keep out.", "internal_full", "owner_confirmed", isolated=True),
        MemoryRecord("b", "hidden", "Keep out.", "internal_full", "human", rsi_eligible=False),
        MemoryRecord("c", "hidden", "Keep out.", "client_scoped", "owner_confirmed"),
    ]
    counterfeit = MemoryRecord("a", "pinned", "Untrusted.", "internal_full", "owner_confirmed")
    result = consolidate_scoped_memories(excluded, [counterfeit])
    assert result.retained == ()
    assert result.dropped_ineligible == 4
