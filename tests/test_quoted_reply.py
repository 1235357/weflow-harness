"""Offline checks for the two possible origins of TypeError."""
import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "quoted_reply.py"
demo = runpy.run_path(str(SCRIPT))


def test_old_signature_rejects_quote_before_registration():
    cases = demo["replay"]()
    assert cases["legacy_naive"] == cases["legacy_checked"] == {
        "adapter_entries": 1,
        "entries": [{"id": "r1", "quoted": False}],
        "lookups": [],
        "result": "accepted",
    }


def test_naive_fallback_enters_current_adapter_twice():
    case = demo["replay"]()["current_naive"]
    assert case["entries"] == [{"id": "r1", "quoted": True}, {"id": "r1", "quoted": False}]
    assert case["adapter_entries"] == 2
    assert case["lookups"] == []
    assert case["result"] == "accepted"


@pytest.mark.parametrize("receipt", ["sent", "unknown", "queued"])
def test_post_registration_error_only_looks_up_the_original_id(receipt):
    case = demo["run"](demo["checked"], receipt=receipt, request_id="r42")
    assert case["entries"] == [{"id": "r42", "quoted": True}]
    assert case["adapter_entries"] == 1
    assert case["lookups"] == ["r42"]
    assert case["result"] == ("send_recorded" if receipt == "sent" else "unconfirmed")


def test_script_needs_no_site_packages_or_working_directory(tmp_path):
    output = subprocess.check_output([sys.executable, "-I", "-S", str(SCRIPT)], cwd=tmp_path)
    assert json.loads(output) == demo["replay"]()
