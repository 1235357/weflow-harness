"""Query a Forge service or read telemetry from a separately configured media worker."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any


class ThinEdgeOffloadRouter:
    """Forward requests over HTTP without opening a local database."""

    def __init__(
        self,
        forge_base_url: str = "http://127.0.0.1:8767",
        node15_base_url: str = "",
        token: str = "",
        *,
        timeout_s: float = 10.0,
    ) -> None:
        self.forge_base_url = forge_base_url.rstrip("/")
        self.node15_base_url = node15_base_url.strip().rstrip("/")
        self.token = token.strip()
        self.timeout_s = float(timeout_s)

    def _headers(self, *, json_body: bool = False) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if json_body:
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["X-Forge-Token"] = self.token
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        body: dict[str, Any] | None = None,
        with_auth: bool = True,
    ) -> dict[str, Any]:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        headers = self._headers(json_body=body is not None) if with_auth else {"Accept": "application/json"}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def fetch_offload_plan(self) -> dict[str, Any]:
        """Fetch the offload plan from Forge."""
        return self._request_json(f"{self.forge_base_url}/api/v1/compute/offload-plan")

    def query_github_repo(
        self,
        repo: str,
        resource: str = "summary",
        *,
        state: str = "all",
        per_page: int = 30,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """Ask Forge to query GitHub without storing a GitHub token here."""
        params: dict[str, Any] = {
            "repo": repo,
            "resource": resource,
            "state": state,
            "per_page": max(1, min(100, int(per_page))),
        }
        if refresh:
            params["refresh"] = "true"
        qs = urllib.parse.urlencode(params)
        return self._request_json(f"{self.forge_base_url}/api/v1/ecosystem/github-repo?{qs}")

    def fetch_owner_memory(self) -> dict[str, Any]:
        """Fetch the owner preference summary from Forge."""
        return self._request_json(f"{self.forge_base_url}/api/v1/owner-memory/overview")

    def compile_brief(self, project_id: str, goal: str, *, mode: str = "standard") -> dict[str, Any]:
        """Ask Forge to compile a project brief."""
        return self._request_json(
            f"{self.forge_base_url}/api/v1/owner-memory/compile-brief",
            method="POST",
            body={"project_id": project_id, "goal": goal, "mode": mode},
        )

    def fetch_org_snapshots(self, *, probe_github: bool = False) -> dict[str, Any]:
        """Fetch project snapshots from Forge."""
        suffix = "?probe_github=true" if probe_github else ""
        return self._request_json(f"{self.forge_base_url}/api/v1/ecosystem/project-snapshots{suffix}")

    def probe_node15_telemetry(self) -> dict[str, Any]:
        """Read telemetry without forwarding Forge credentials."""
        if not self.node15_base_url:
            raise ValueError("Set node15_base_url to the media worker URL")
        return self._request_json(f"{self.node15_base_url}/v1/telemetry", with_auth=False)
