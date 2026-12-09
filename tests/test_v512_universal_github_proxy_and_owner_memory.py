"""Phase S / WeFlow-Harness v5.12.0 unit tests: Universal Zero-Secret GitHub Repo Proxy, ReplyDedupeGuard & OwnerIntentBriefClient."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import weflow
from weflow import (
    AGENT_CONTINUE_V46_RELAY_SPEC,
    ForgeZeroSecretGitHubProxy,
    HybridRAGStore,
    MultimodalStudio,
    OwnerIntentBriefClient,
    ReplyDedupeGuard,
    SocialDistributionHub,
    WeFlowMCPServer,
)


def test_v512_version_agentcontinue_cea641a_and_30_mcp_tools(tmp_path: Path):
    ver_tuple = tuple(int(p) for p in weflow.__version__.split("."))
    assert ver_tuple >= (5, 12, 0)
    assert AGENT_CONTINUE_V46_RELAY_SPEC["latest_verified_commit"] == "cea641a"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["pr17_merge_commit"] == "cea641a"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["pr17_optin_verified_commit"] == "c83a25d"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["v46_release_commit"] == "dfb18a7"
    assert AGENT_CONTINUE_V46_RELAY_SPEC["optin_tests_passed"] == "11/11"

    rag = HybridRAGStore(db_path=tmp_path / "rag.db")
    studio = MultimodalStudio(output_root=tmp_path / "studio", rag_store=rag)
    dist = SocialDistributionHub(db_path=tmp_path / "dist.db")
    mcp = WeFlowMCPServer(rag=rag, studio=studio, dist=dist)
    tools = mcp.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})["result"]["tools"]
    assert len(tools) >= 30


def test_v512_forge_proxy_query_repo_and_owner_intent_brief_client():
    seen: list[dict] = []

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
        seen.append({"url": req.full_url, "method": req.get_method(), "data": req.data})
        if "/ecosystem/github-repo" in req.full_url:
            return _FakeResp({"ok": True, "repo": "Spartina-Technology/HongMeiRen", "resource": "commits", "data": [{"sha": "bca31870001"}]})
        if "/owner-memory/overview" in req.full_url:
            return _FakeResp({"preferences_count": 6, "hmr_p08_readonly": {"phase_label": "keyframe_generation"}})
        if "/owner-memory/compile-brief" in req.full_url:
            return _FakeResp({"ok": True, "brief_id": "brief_test001", "rubric": {"ship_threshold": 90}})
        if "/ecosystem/project-snapshots" in req.full_url:
            return _FakeResp({"total_projects": 8, "stale_projects_count": 1, "projects": []})
        return _FakeResp({"ok": True})

    proxy = ForgeZeroSecretGitHubProxy("http://127.0.0.1:8767", token="tok_s")
    client = OwnerIntentBriefClient("http://127.0.0.1:8767", token="tok_s")
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        r_repo = proxy.query_repo("Spartina-Technology/HongMeiRen", resource="commits", per_page=5)
        r_ov = client.fetch_overview()
        r_br = client.compile_brief("hongmeiren", "精品广告制作", mode="creative")
        r_sn = client.fetch_project_snapshots(probe_github=True)

    assert r_repo["ok"] is True and r_repo["data"][0]["sha"] == "bca31870001"
    assert r_ov["preferences_count"] == 6
    assert r_br["rubric"]["ship_threshold"] == 90
    assert r_sn["total_projects"] == 8
    assert "repo=Spartina-Technology%2FHongMeiRen" in seen[0]["url"]
    assert "probe_github=true" in seen[3]["url"]


def test_v512_reply_dedupe_guard():
    guard = ReplyDedupeGuard(max_entries=2)
    assert ReplyDedupeGuard.is_window_unavailable_409('GatewayError: 409 {"detail":"window_unavailable"}') is True
    assert ReplyDedupeGuard.is_window_unavailable_409("500 internal error") is False

    guard.put("evt1", {"reply": "first"})
    guard.put("evt2", {"reply": "second"})
    guard.put("evt3", {"reply": "third"})
    assert guard.get("evt1") is None
    assert guard.get("evt2") == {"reply": "second"}
    assert guard.pop("evt2") == {"reply": "second"}
    assert guard.get("evt2") is None
