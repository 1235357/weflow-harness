"""Phase R / WeFlow-Harness v5.11.0 unit tests: AgentContinue v4.6.0 Smart Auto-Allow Policy & ForgeZeroSecretGitHubProxy."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import (
    AGENT_CONTINUE_V45_RELAY_SPEC,
    AGENT_CONTINUE_V46_RELAY_SPEC,
    DotAutoAllowSafetyPolicy,
    ForgeZeroSecretGitHubProxy,
    HybridRAGStore,
    MultimodalStudio,
    SocialDistributionHub,
    WeFlowMCPServer,
)


def test_v511_version_exports_and_30_local_mcp_tools_preserved(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split("."))
    assert ver_tuple >= (5, 11, 0)
    assert AGENT_CONTINUE_V45_RELAY_SPEC["product"] == "AgentContinue v4.5.0"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["product"] == "AgentContinue v4.6.0"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["v46_release_commit"] == "dfb18a7"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["latest_verified_commit"] == "cea641a"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["dot_smart_auto_allow_commit"] == "0723d09"

    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v511_dot_auto_allow_safety_policy_fail_closed_boundaries():
    # Default auto_allow=False is strictly read-only
    r_off = DotAutoAllowSafetyPolicy.evaluate_option("授权合并并正式上线（推荐）", auto_allow=False)
    assert r_off["allow"] is False
    assert r_off["category"] == "read_only_opt_in_disabled"

    # Routine bilingual recommended/auth options allowed when opt-in auto_allow=True
    r_zh = DotAutoAllowSafetyPolicy.evaluate_option("先修复依赖并验证，再授权上线（推荐）", auto_allow=True)
    assert r_zh["allow"] is True and r_zh["category"] == "routine_authorization"
    r_en = DotAutoAllowSafetyPolicy.evaluate_option("Approve & deploy (Recommended)", auto_allow=True)
    assert r_en["allow"] is True

    # Negative-first inverted option must NOT auto-click
    r_neg = DotAutoAllowSafetyPolicy.evaluate_option("暂不发布，仅保留草稿", auto_allow=True)
    assert r_neg["allow"] is False and r_neg["category"] == "non_affirmative_option"

    # Strict fail-closed categories MUST reject even when auto_allow=True
    for dangerous in (
        "Authorize GitHub & Vercel",
        "Continue with Google",
        "Verify Cloudflare Turnstile CAPTCHA",
        "Enter 2FA OTP password",
        "Accept Terms of Service e-signature",
        "Confirm Place Order & Pay $99",
        "Force push to main & Delete branch",
    ):
        res = DotAutoAllowSafetyPolicy.evaluate_option(dangerous, auto_allow=True)
        assert res["allow"] is False, f"Must fail-closed for: {dangerous}"
        assert res["reason"] == "fail_closed_boundary"


def test_v511_forge_zero_secret_github_proxy():
    captured = {}

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._raw = json.dumps(payload).encode("utf-8")

        def read(self): return self._raw
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_urlopen(req, timeout=10.0):
        captured["url"] = req.full_url
        captured["token"] = req.headers.get("X-forge-token") or req.headers.get("X-Forge-Token")
        return _FakeResp({"repos_scanned": 8, "total_open_prs": 41, "total_open_issues": 15, "repos": []})

    proxy = ForgeZeroSecretGitHubProxy("http://127.0.0.1:8767", token="forge_tok_xyz")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        out = proxy.fetch_org_activity(refresh=True)

    assert captured["url"] == "http://127.0.0.1:8767/api/v1/ecosystem/github-activity?refresh=true"
    assert captured["token"] == "forge_tok_xyz"
    assert out["repos_scanned"] == 8
