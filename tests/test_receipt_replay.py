"""Regression tests for the public example. All data and transports are local."""
import importlib.util
from pathlib import Path
import socket
import sys

import pytest


@pytest.fixture
def demo(monkeypatch):
    def unexpected_io(*args, **kwargs):
        raise AssertionError("The receipt example must work offline")

    monkeypatch.setattr(socket.socket, "connect", unexpected_io)
    monkeypatch.setattr(socket, "getaddrinfo", unexpected_io)
    path = Path(__file__).resolve().parents[1] / "examples" / "receipt_replay.py"
    spec = importlib.util.spec_from_file_location("weflow_receipt_demo", path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def test_dispatcher_acceptance_precedes_confirmation(demo):
    result = demo.chat_replay()
    assert result["denied"] == "acl_denied"
    assert result["drafted_for"] == ["blue"]
    assert result["queue_entries"] == 1
    assert result["dispatcher_delivered"] is True
    assert result["attempt"] == {"request_id": "r1", "room": "blue", "body": "The report is ready."}
    observations = result["observations"]
    assert {name: row["decision"] for name, row in observations.items()} == {
        "timeout": "unconfirmed",
        "other_request": "mismatch",
        "other_room": "mismatch",
        "edited_body": "mismatch",
        "preview": "simulation",
        "match": "send_recorded",
    }
    assert observations["other_request"]["attempt"]["request_id"] == "r2"
    assert observations["preview"]["status"] == observations["match"]["status"] == "sent"


@pytest.mark.parametrize("status", ["queued", "unknown", "failed", "", "dry_run"])
def test_exact_identity_alone_cannot_confirm_a_send(demo, status):
    original = demo.Attempt("r1", "blue", "ready")
    receipt = demo.Receipt(original, status)
    expected = "simulation" if status == "dry_run" else "unconfirmed"
    assert demo.assess(original, receipt) == expected


def test_same_status_requires_exact_request_room_and_text(demo):
    original = demo.Attempt("r1", "blue", "ready")
    for other in [demo.Attempt("r2", "blue", "ready"), demo.Attempt("r1", "green", "ready"),
                  demo.Attempt("r1", "blue", "ready ")]:
        assert demo.assess(original, demo.Receipt(other, "sent")) == "mismatch"
    assert demo.assess(original, demo.Receipt(original, "sent", dry_run=True)) == "simulation"


def test_registry_records_the_callers_evidence_without_contacting_a_platform(demo):
    result = demo.replay()
    assert result["publication"] == {
        "scheduled": "SCHEDULED",
        "no_post_id": "AMBIGUOUS_MANUAL_CHECK",
        "supplied_post_id": "PUBLISHED",
    }
    assert result == demo.replay()
