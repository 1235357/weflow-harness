"""WeFlow-Harness v4.4: Multi-Agent Concurrent Git Worktree + Cross-File AST Semantic Gate + Bors Merge Queue."""
from __future__ import annotations

import ast
import fnmatch
import hashlib
import os
import subprocess
import time
from pathlib import Path
from typing import Any


def _git(cwd: str | Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)


def _overlap(a: str, b: str) -> bool:
    na, nb = a.strip("/"), b.strip("/")
    return bool(na and nb) and (na == nb or fnmatch.fnmatch(na, nb) or fnmatch.fnmatch(nb, na) or na.startswith(nb + "/") or nb.startswith(na + "/"))


def check_python_cross_file_ast(root_dir: str | Path, changed_files: list[str]) -> dict[str, Any]:
    """Catch cross-file Python function arity mismatches even when textual git merge is 100% clean."""
    root = Path(root_dir)
    defs: dict[str, list[tuple[str, int, int | None, list[str]]]] = {}
    for p in root.rglob("*.py"):
        if ".git" in p.parts:
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError as exc:
            return {"passed": False, "issues": [f"SyntaxError in {rel}:{exc.lineno}"]}
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                tot = len(n.args.posonlyargs) + len(n.args.args)
                min_p = max(0, tot - len(n.args.defaults))
                max_p = None if n.args.vararg else tot
                defs.setdefault(n.name, []).append((rel, min_p, max_p, [a.arg for a in n.args.posonlyargs + n.args.args]))

    issues: list[str] = []
    for cf in changed_files:
        fp = root / cf
        if not cf.endswith(".py") or not fp.is_file():
            continue
        tree = ast.parse(fp.read_text(encoding="utf-8", errors="replace"))
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in defs and len(defs[n.func.id]) == 1:
                def_file, min_p, max_p, names = defs[n.func.id][0]
                if any(isinstance(a, ast.Starred) for a in n.args) or any(k.arg is None for k in n.keywords):
                    continue
                supplied = len(n.args) + sum(1 for k in n.keywords if k.arg in names[len(n.args):])
                if supplied < min_p:
                    issues.append(f"{cf}:{n.lineno} calls {n.func.id}() with {supplied} args; {def_file} requires >= {min_p}")
                elif max_p is not None and supplied > max_p:
                    issues.append(f"{cf}:{n.lineno} calls {n.func.id}() with {supplied} args; {def_file} accepts <= {max_p}")
    return {"passed": not issues, "issues": issues}


class WeFlowConcurrentGitPool:
    """Portable Multi-Agent Worktree Footprint Coordinator + Bors Sequential Merge Queue."""

    def __init__(self, worktree_root: str | Path) -> None:
        self.worktree_root = Path(worktree_root)
        self.worktree_root.mkdir(parents=True, exist_ok=True)
        self.leases: dict[str, dict[str, Any]] = {}

    def allocate(self, *, repo_path: str | Path, agent_id: str, task_id: str, base_branch: str = "main", claimed_paths: list[str] | None = None, strict_overlap: bool = True) -> dict[str, Any]:
        repo = str(Path(repo_path).resolve())
        cpaths = list(claimed_paths or [])
        overlaps = []
        for lid, l in self.leases.items():
            if l["repo_path"] == repo and l["status"] == "ACTIVE":
                for p1 in cpaths:
                    for p2 in l["claimed_paths"]:
                        if _overlap(p1, p2):
                            overlaps.append({"requested": p1, "held": p2, "agent": l["agent_id"]})
        if overlaps and strict_overlap:
            return {"allocated": False, "reason": "footprint_overlap_blocked", "overlaps": overlaps}
        lid = f"wt_{agent_id}_{task_id}_{hashlib.sha1(f'{repo}:{time.time()}'.encode()).hexdigest()[:6]}"
        branch = f"agent/{agent_id}/{task_id}"
        wt = self.worktree_root / lid
        r = _git(repo, ["worktree", "add", "-b", branch, str(wt), base_branch])
        if r.returncode != 0:
            raise RuntimeError(r.stderr)
        rec = {"allocated": True, "lease_id": lid, "repo_path": repo, "agent_id": agent_id, "branch_name": branch, "base_branch": base_branch, "worktree_path": str(wt), "claimed_paths": cpaths, "status": "ACTIVE"}
        self.leases[lid] = rec
        return rec

    def integrate(self, lease_id: str, *, verify_cmd: str | None = None) -> dict[str, Any]:
        l = self.leases[lease_id]
        wt, repo, tgt, br = l["worktree_path"], l["repo_path"], l["base_branch"], l["branch_name"]
        if not br.startswith("agent/"):
            raise PermissionError("Only agent/* branches may be auto-integrated")
        reb = _git(wt, ["rebase", tgt])
        if reb.returncode != 0:
            unmerged = [x for x in _git(wt, ["diff", "--name-only", "--diff-filter=U"]).stdout.splitlines() if x.strip()]
            _git(wt, ["rebase", "--abort"])
            return {"merged": False, "outcome": "REBASE_CONFLICT", "conflict_heal_packet": {"conflicting_files": unmerged, "agent_branch": br, "target_branch": tgt}}
        changed = [x.strip() for x in _git(wt, ["diff", "--name-only", f"{tgt}..HEAD"]).stdout.splitlines() if x.strip()]
        ast_res = check_python_cross_file_ast(wt, changed)
        if not ast_res["passed"]:
            return {"merged": False, "outcome": "AST_SEMANTIC_REJECTED", "ast_report": ast_res}
        if verify_cmd:
            g = subprocess.run(verify_cmd, shell=True, cwd=wt, capture_output=True, text=True)
            if g.returncode != 0:
                return {"merged": False, "outcome": "VERIFY_GATE_FAILED", "gate_rc": g.returncode}
        ff = _git(repo, ["merge", "--ff-only", br])
        if ff.returncode != 0:
            raise RuntimeError(ff.stderr)
        _git(repo, ["worktree", "remove", "--force", wt])
        _git(repo, ["branch", "-D", br])
        l["status"] = "MERGED"
        return {"merged": True, "outcome": "MERGED", "changed_files": changed}

    def release(self, lease_id: str) -> None:
        l = self.leases.get(lease_id)
        if not l:
            return
        _git(l["repo_path"], ["worktree", "remove", "--force", l["worktree_path"]])
        _git(l["repo_path"], ["branch", "-D", l["branch_name"]])
        l["status"] = "RELEASED"
