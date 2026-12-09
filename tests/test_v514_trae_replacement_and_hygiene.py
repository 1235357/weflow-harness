"""Phase V / WeFlow-Harness v5.14.0 unit tests: Zero-Secret CredentialHygieneAuditor, 4-Question OrgExecutiveBriefBuilder & TRAE-Replacement Dispatch Client."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import CredentialHygieneAuditor, OrgExecutiveBriefBuilder, OwnerIntentBriefClient


def test_v514_lazy_exports_and_zero_secret_credential_auditor(tmp_path: Path):
    code = (
        "import sys, weflow; "
        "subs = [m for m in sys.modules if m.startswith('weflow.')]; "
        "print(len(subs), weflow.__version__)"
    )
    out = subprocess.check_output([sys.executable, "-c", code], text=True).strip()
    sub_count, ver = out.split()
    assert int(sub_count) == 0
    assert ver == weflow.__version__

    fake_token = "ghu_FAKE1234567890_NEVER_SERIALIZE"
    bad_repo = tmp_path / "glaucoma-sample"
    bad_repo.mkdir()
    subprocess.run(["git", "-C", str(bad_repo), "init", "-q"], check=True)
    subprocess.run(
        ["git", "-C", str(bad_repo), "remote", "add", "origin", f"https://x-access-token:{fake_token}@github.com/org/private.git"],
        check=True,
    )
    clean_repo = tmp_path / "clean-sample"
    clean_repo.mkdir()
    subprocess.run(["git", "-C", str(clean_repo), "init", "-q"], check=True)
    subprocess.run(
        ["git", "-C", str(clean_repo), "remote", "add", "origin", "https://github.com/org/clean.git"],
        check=True,
    )

    rep = CredentialHygieneAuditor.audit_workspace(tmp_path, env={})
    assert rep["scanned_repos"] == 2
    assert rep["flagged_count"] == 1
    assert rep["flagged_repos"][0]["repo"] == "glaucoma-sample"
    assert len(rep["flagged_repos"][0]["fingerprint_sha256_12"][0]) == 12
    assert rep["grass_zero_secret_ok"] is True
    raw_json = json.dumps(rep, ensure_ascii=False)
    assert fake_token not in raw_json
    assert "ghu_" not in raw_json

    brief = OrgExecutiveBriefBuilder.build_brief(
        [
            {"project_id": "spartina-forge", "staleness_flags": {"freshest_age_hours": 1.2}},
            {"project_id": "hongmeiren", "staleness_flags": {"freshest_age_hours": 240.0}},
        ],
        stale_days=7.0,
        hygiene=rep,
    )
    assert brief["total_projects"] == 2
    assert brief["active_7d_count"] == 1
    assert brief["stalled_count"] == 1
    assert "4-Question Digest" in brief["markdown"]
    assert fake_token not in brief["markdown"]


def test_v514_owner_intent_brief_client_dispatch_feedback_and_exec():
    calls: list[dict] = []

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self):
            return self._raw

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=10.0):
        calls.append({"url": req.full_url, "method": req.get_method(), "body": json.loads(req.data.decode("utf-8")) if req.data else None})
        if "/security/credential-hygiene" in req.full_url:
            return _FakeResp({"scanned_repos": 28, "flagged_count": 2, "grass_zero_secret_ok": True})
        if "/ecosystem/org-executive-brief" in req.full_url:
            return _FakeResp({"total_projects": 8, "active_7d_count": 7, "stalled_count": 1})
        if "/owner-memory/dispatch-mission" in req.full_url:
            return _FakeResp({"ok": True, "brief_id": "brief_v14", "work_id": "fedw_v14", "dispatched": True})
        if "/owner-memory/feedback" in req.full_url:
            return _FakeResp({"ok": True, "outcome_id": "out_v14", "verdict": "PASS-REAL"})
        return _FakeResp({"ok": True})

    client = OwnerIntentBriefClient("http://127.0.0.1:8767", token="tok_v14")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        hyg = client.fetch_credential_hygiene()
        ex = client.fetch_org_executive_brief(probe_github=False, stale_days=7.0)
        disp = client.dispatch_mission("spartina-forge", "Deploy Phase V", mode="standard")
        fb = client.record_outcome_feedback("brief_v14", "PASS-REAL", "All QA passed", project_id="spartina-forge")

    assert hyg["flagged_count"] == 2 and hyg["grass_zero_secret_ok"] is True
    assert ex["active_7d_count"] == 7 and ex["stalled_count"] == 1
    assert disp["dispatched"] is True and disp["work_id"] == "fedw_v14"
    assert fb["verdict"] == "PASS-REAL"
    assert calls[2]["method"] == "POST"
    assert calls[3]["body"]["verdict"] == "PASS-REAL"
