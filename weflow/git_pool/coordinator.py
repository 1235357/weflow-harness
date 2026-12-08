"""WeFlow-Harness v5.0 — Pillar 4: Multi-Agent Concurrent Git Worktree Coordinator & Autonomous LLM Conflict-Healer.

Solves the multi-agent concurrent editing & semantic conflict problem across Windows & Linux:
  1. Interface-Contract Pinning (`pin_interface_contract`) — locks shared schema/contract files
     to an architect owner before parallel worker agents spawn.
  2. Isolated Git Worktrees (`agent/<agent_id>/<task_id>`) + Spec-First Path & Python AST Symbol Leases.
  3. Peer Commit Broadcast Feed (`broadcast_commit`, `poll_peer_commits`) so sibling agents stay aware.
  4. Pre-flight `git merge-tree --write-tree` conflict detection + Cross-File Python AST Semantic Arity Gate
     (catches cross-file function signature vs call-site arity breaks even when Git reports zero text conflict!).
  5. Bors-style Sequential Rebase Merge Queue + 0-token objective `verify_cmd` subprocess gate.
  6. Autonomous 3-Way LLM + AST + 0-Token-Test Conflict-Healer (`auto_heal_rebase_conflict`) supporting
     live OpenAI-compatible `/v1/chat/completions` or a pluggable `llm_synthesizer` callback.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
import time
from typing import Any, Callable, Iterator
import urllib.request


def _run_git(cwd: str | Path, args: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=check,
    )


def _norm_rel(p: str) -> str:
    return p.replace("\\", "/").strip().strip("/")


def _paths_overlap(a: str, b: str) -> bool:
    na, nb = _norm_rel(a), _norm_rel(b)
    if not na or not nb:
        return False
    return na == nb or na.startswith(nb + "/") or nb.startswith(na + "/")


def check_cross_file_python_ast(repo_dir: Path, changed_files: list[str] | None = None) -> dict[str, Any]:
    """Verify Python syntax AND cross-file function call arity across a repository worktree."""
    py_files = [
        p for p in repo_dir.rglob("*.py")
        if not any(part in p.parts for part in (".git", ".venv", "venv", "__pycache__", "node_modules"))
    ]
    syntax_errors: list[dict[str, Any]] = []
    defs: dict[str, tuple[int, int, bool, str]] = {}  # func_name -> (min_pos, max_pos, has_vararg, rel_file)
    trees: list[tuple[str, ast.AST]] = []

    for pf in py_files:
        rel = _norm_rel(str(pf.relative_to(repo_dir)))
        src = pf.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(src, filename=rel)
        except SyntaxError as exc:
            syntax_errors.append({"file": rel, "line": exc.lineno, "msg": str(exc.msg)})
            continue
        trees.append((rel, tree))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                total_pos = len(node.args.posonlyargs) + len(node.args.args)
                defaults = len(node.args.defaults)
                min_pos = total_pos - defaults
                has_vararg = node.args.vararg is not None
                defs[node.name] = (min_pos, total_pos, has_vararg, rel)

    arity_mismatches: list[dict[str, Any]] = []
    changed_norm = {_norm_rel(c) for c in (changed_files or [])}
    for rel, tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fname = None
                if isinstance(node.func, ast.Name):
                    fname = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    fname = node.func.attr
                if not fname or fname not in defs:
                    continue
                if any(isinstance(a, ast.Starred) for a in node.args) or any(k.arg is None for k in node.keywords):
                    continue
                min_pos, max_pos, has_vararg, def_file = defs[fname]
                if changed_norm and (rel not in changed_norm and def_file not in changed_norm):
                    continue
                n_pos = len(node.args)
                n_kw = len(node.keywords)
                total_given = n_pos + n_kw
                if (not has_vararg and n_pos > max_pos) or (total_given < min_pos):
                    arity_mismatches.append(
                        {
                            "function": fname,
                            "defined_in": def_file,
                            "called_in": rel,
                            "line": getattr(node, "lineno", 0),
                            "expected_arity": f"{min_pos}..{'*' if has_vararg else max_pos}",
                            "actual_args": total_given,
                        }
                    )

    return {
        "passed": len(syntax_errors) == 0 and len(arity_mismatches) == 0,
        "files_checked": len(py_files),
        "syntax_errors": syntax_errors,
        "arity_mismatches": arity_mismatches,
    }


class ConcurrentGitCoordinator:
    """Cross-platform SQLite-backed Multi-Agent Git Worktree Coordinator & Autonomous LLM Conflict-Healer."""

    def __init__(
        self,
        db_path: str | Path = ".weflow/git_pool.db",
        worktree_root: str | Path = ".weflow/worktrees",
        *,
        llm_base_url: str | None = None,
        llm_model: str = "qwen38-flash-next",
        llm_api_key: str = "",
        llm_synthesizer: Callable[[str, str, str, str, str], str] | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.worktree_root = Path(worktree_root)
        self.worktree_root.mkdir(parents=True, exist_ok=True)
        self.llm_base_url = (llm_base_url or os.environ.get("WEFLOW_LLM_BASE_URL") or "").rstrip("/")
        self.llm_model = llm_model or os.environ.get("WEFLOW_LLM_MODEL", "qwen38-flash-next")
        self.llm_api_key = llm_api_key or os.environ.get("WEFLOW_LLM_API_KEY", "")
        self.llm_synthesizer = llm_synthesizer
        self._lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS interface_contracts (
                    contract_id TEXT PRIMARY KEY,
                    repo_path TEXT NOT NULL,
                    owner_agent TEXT NOT NULL,
                    files_json TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS worktree_leases (
                    lease_id TEXT PRIMARY KEY,
                    repo_path TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    branch_name TEXT NOT NULL,
                    base_branch TEXT NOT NULL,
                    worktree_path TEXT NOT NULL,
                    claimed_paths_json TEXT NOT NULL,
                    claimed_symbols_json TEXT NOT NULL,
                    intent_summary TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ACTIVE',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS peer_commits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    repo_path TEXT NOT NULL,
                    lease_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    touched_files_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS merge_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lease_id TEXT NOT NULL,
                    repo_path TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    branch_name TEXT NOT NULL,
                    target_branch TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    ast_passed INTEGER NOT NULL,
                    gate_rc INTEGER,
                    detail_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                """
            )

    @contextmanager
    def _repo_mutex(self, repo_path: str) -> Iterator[None]:
        """Cross-platform process + thread mutex per repository."""
        lock_file = self.worktree_root / f".lock_{hashlib.sha1(repo_path.encode('utf-8')).hexdigest()[:12]}"
        lock_file.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            fh = open(lock_file, "a+", encoding="utf-8")
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                yield
            finally:
                try:
                    if os.name == "nt":
                        import msvcrt
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                finally:
                    fh.close()

    def pin_interface_contract(
        self,
        *,
        repo_path: str,
        contract_files: list[str],
        owner_agent: str = "architect",
        notes: str = "",
    ) -> dict[str, Any]:
        abs_repo = str(Path(repo_path).resolve())
        files = [_norm_rel(f) for f in contract_files if _norm_rel(f)]
        cid = f"ic_{hashlib.sha1(f'{abs_repo}:{files}:{time.time()}'.encode('utf-8')).hexdigest()[:10]}"
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO interface_contracts (contract_id, repo_path, owner_agent, files_json, notes, active, created_at) VALUES (?,?,?,?,?,1,?)",
                (cid, abs_repo, owner_agent, json.dumps(files), notes, time.time()),
            )
        return {"ok": True, "contract_id": cid, "repo_path": abs_repo, "pinned_files": files, "owner_agent": owner_agent}

    def allocate_worktree(
        self,
        *,
        repo_path: str,
        agent_id: str,
        task_id: str,
        claimed_paths: list[str] | None = None,
        claimed_symbols: list[str] | None = None,
        base_branch: str = "main",
        intent_summary: str = "",
        strict_non_overlapping: bool = False,
    ) -> dict[str, Any]:
        abs_repo = str(Path(repo_path).resolve())
        c_paths = [_norm_rel(p) for p in (claimed_paths or []) if _norm_rel(p)]
        c_syms = [s.strip() for s in (claimed_symbols or []) if s.strip()]
        safe_agent = re.sub(r"[^A-Za-z0-9_\-]", "_", agent_id)
        safe_task = re.sub(r"[^A-Za-z0-9_\-]", "_", task_id)
        branch_name = f"agent/{safe_agent}/{safe_task}"
        lease_id = f"wt_{hashlib.sha1(f'{abs_repo}:{branch_name}:{time.time()}'.encode('utf-8')).hexdigest()[:10]}"
        wt_path = (self.worktree_root / f"{safe_agent}_{safe_task}_{lease_id[-4:]}").resolve()

        with self._repo_mutex(abs_repo), self._connect() as conn:
            overlaps: list[dict[str, Any]] = []
            for ic in conn.execute("SELECT * FROM interface_contracts WHERE repo_path=? AND active=1", (abs_repo,)).fetchall():
                if ic["owner_agent"] != agent_id:
                    for pf in json.loads(ic["files_json"]):
                        for p1 in c_paths:
                            if _paths_overlap(p1, pf):
                                overlaps.append({"kind": "pinned_interface_contract", "requested": p1, "held": pf, "held_by_agent": ic["owner_agent"]})

            for active in conn.execute("SELECT * FROM worktree_leases WHERE repo_path=? AND status='ACTIVE'", (abs_repo,)).fetchall():
                if active["agent_id"] == agent_id:
                    continue
                for hp in json.loads(active["claimed_paths_json"]):
                    for p1 in c_paths:
                        if _paths_overlap(p1, hp):
                            overlaps.append({"kind": "path_overlap", "requested": p1, "held": hp, "held_by_agent": active["agent_id"], "held_by_lease": active["lease_id"]})
                held_syms = set(json.loads(active["claimed_symbols_json"]))
                for sym in set(c_syms) & held_syms:
                    overlaps.append({"kind": "symbol_overlap", "symbol": sym, "held_by_agent": active["agent_id"], "held_by_lease": active["lease_id"]})

            if strict_non_overlapping and overlaps:
                return {"allocated": False, "outcome": "FOOTPRINT_OVERLAP_DENIED", "overlaps": overlaps}

            _run_git(abs_repo, ["worktree", "prune"])
            _run_git(abs_repo, [" worktree".strip(), "add", "-B", branch_name, str(wt_path), base_branch], check=True)
            now = time.time()
            conn.execute(
                """
                INSERT INTO worktree_leases (
                    lease_id, repo_path, agent_id, task_id, branch_name, base_branch,
                    worktree_path, claimed_paths_json, claimed_symbols_json, intent_summary, status, created_at, updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,'ACTIVE',?,?)
                """,
                (lease_id, abs_repo, agent_id, task_id, branch_name, base_branch, str(wt_path), json.dumps(c_paths), json.dumps(c_syms), intent_summary, now, now),
            )

        return {
            "allocated": True,
            "lease_id": lease_id,
            "branch_name": branch_name,
            "worktree_path": str(wt_path),
            "overlaps": overlaps,
        }

    def broadcast_commit(self, lease_id: str, *, summary: str = "") -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM worktree_leases WHERE lease_id=?", (lease_id,)).fetchone()
            if r is None:
                raise KeyError(f"Unknown lease_id: {lease_id}")
            wt = Path(r["worktree_path"])
            sha = _run_git(wt, ["rev-parse", "--short", "HEAD"], check=True).stdout.strip()
            touched = [
                _norm_rel(x)
                for x in _run_git(wt, ["diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"]).stdout.splitlines()
                if x.strip()
            ]
            conn.execute(
                "INSERT INTO peer_commits (repo_path, lease_id, agent_id, commit_sha, summary, touched_files_json, created_at) VALUES (?,?,?,?,?,?,?)",
                (r["repo_path"], lease_id, r["agent_id"], sha, summary or sha, json.dumps(touched), time.time()),
            )
        return {"lease_id": lease_id, "commit_sha": sha, "touched_files": touched}

    def poll_peer_commits(self, lease_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM worktree_leases WHERE lease_id=?", (lease_id,)).fetchone()
            if r is None:
                raise KeyError(f"Unknown lease_id: {lease_id}")
            rows = conn.execute(
                "SELECT * FROM peer_commits WHERE repo_path=? AND lease_id!=? ORDER BY id ASC",
                (r["repo_path"], lease_id),
            ).fetchall()
        return [
            {
                "agent_id": x["agent_id"],
                "commit_sha": x["commit_sha"],
                "summary": x["summary"],
                "touched_files": json.loads(x["touched_files_json"]),
            }
            for x in rows
        ]

    def preflight_check(self, lease_id: str, *, target_branch: str | None = None) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM worktree_leases WHERE lease_id=?", (lease_id,)).fetchone()
            if r is None:
                raise KeyError(f"Unknown lease_id: {lease_id}")
        abs_repo = r["repo_path"]
        wt = Path(r["worktree_path"])
        tgt = target_branch or r["base_branch"]
        mt = _run_git(abs_repo, ["merge-tree", "--write-tree", tgt, r["branch_name"]])
        changed = [
            _norm_rel(x)
            for x in _run_git(abs_repo, ["diff", "--name-only", f"{tgt}...{r['branch_name']}"]).stdout.splitlines()
            if x.strip()
        ]
        ast_rep = check_cross_file_python_ast(wt, changed)
        return {
            "lease_id": lease_id,
            "git_clean_merge": mt.returncode == 0,
            "merge_tree_output": (mt.stdout + "\n" + mt.stderr).strip()[:600],
            "ast_report": ast_rep,
        }

    def enqueue_and_integrate(
        self,
        lease_id: str,
        *,
        target_branch: str | None = None,
        verify_cmd: str | list[str] | None = None,
        cleanup_on_merge: bool = True,
    ) -> dict[str, Any]:
        """Bors-style Sequential Rebase + Cross-File AST Semantic Gate + 0-Token Subprocess Test Gate."""
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM worktree_leases WHERE lease_id=?", (lease_id,)).fetchone()
            if r is None:
                raise KeyError(f"Unknown lease_id: {lease_id}")

        abs_repo = r["repo_path"]
        wt = Path(r["worktree_path"])
        branch = r["branch_name"]
        tgt = target_branch or r["base_branch"]

        with self._repo_mutex(abs_repo):
            reb = _run_git(wt, ["rebase", tgt])
            if reb.returncode != 0:
                conflicted = [
                    _norm_rel(u)
                    for u in _run_git(wt, ["diff", "--name-only", "--diff-filter=U"]).stdout.splitlines()
                    if u.strip()
                ]
                _run_git(wt, ["rebase", "--abort"])
                self._log_merge(lease_id, abs_repo, r["agent_id"], branch, tgt, "REBASE_CONFLICT", False, None, {"conflicted_files": conflicted})
                return {
                    "merged": False,
                    "outcome": "REBASE_CONFLICT",
                    "conflicted_files": conflicted,
                    "target_branch_pristine": True,
                }

            changed = [
                _norm_rel(x)
                for x in _run_git(abs_repo, ["diff", "--name-only", f"{tgt}..{branch}"]).stdout.splitlines()
                if x.strip()
            ]
            ast_rep = check_cross_file_python_ast(wt, changed)
            if not ast_rep["passed"]:
                self._log_merge(lease_id, abs_repo, r["agent_id"], branch, tgt, "AST_SEMANTIC_CONFLICT", False, None, {"ast_report": ast_rep})
                return {
                    "merged": False,
                    "outcome": "AST_SEMANTIC_CONFLICT",
                    "ast_report": ast_rep,
                    "target_branch_pristine": True,
                }

            gate_rc = 0
            if verify_cmd:
                proc = subprocess.run(
                    verify_cmd,
                    shell=isinstance(verify_cmd, str),
                    cwd=str(wt),
                    capture_output=True,
                    text=True,
                    timeout=120.0,
                )
                gate_rc = proc.returncode
                if gate_rc != 0:
                    out_tail = (proc.stdout + "\n" + proc.stderr).strip()[-800:]
                    self._log_merge(lease_id, abs_repo, r["agent_id"], branch, tgt, "VERIFY_GATE_FAILED", True, gate_rc, {"output": out_tail})
                    return {
                        "merged": False,
                        "outcome": "VERIFY_GATE_FAILED",
                        "gate_rc": gate_rc,
                        "output": out_tail,
                        "target_branch_pristine": True,
                    }

            new_sha = _run_git(wt, ["rev-parse", "HEAD"], check=True).stdout.strip()
            cur_head_branch = _run_git(abs_repo, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
            if cur_head_branch == tgt:
                _run_git(abs_repo, ["merge", "--ff-only", branch], check=True)
            else:
                _run_git(abs_repo, ["update-ref", f"refs/heads/{tgt}", new_sha], check=True)

            if cleanup_on_merge:
                _run_git(abs_repo, ["worktree", "remove", "--force", str(wt)])
                _run_git(abs_repo, ["branch", "-D", branch])
            with self._connect() as conn:
                conn.execute("UPDATE worktree_leases SET status='MERGED', updated_at=? WHERE lease_id=?", (time.time(), lease_id))
            self._log_merge(lease_id, abs_repo, r["agent_id"], branch, tgt, "MERGED_CLEAN", True, gate_rc, {"merged_sha": new_sha})
            return {"merged": True, "outcome": "MERGED_CLEAN", "merged_sha": new_sha, "gate_rc": gate_rc}

    def _synthesize_conflict_3way(self, rel_file: str, base_txt: str, ours_txt: str, theirs_txt: str, intent: str) -> str:
        if self.llm_synthesizer is not None:
            return self.llm_synthesizer(rel_file, base_txt, ours_txt, theirs_txt, intent)
        if not self.llm_base_url:
            raise RuntimeError("Configure `llm_base_url` / `WEFLOW_LLM_BASE_URL` or `llm_synthesizer` for autonomous conflict healing")

        url = self.llm_base_url if self.llm_base_url.endswith("/chat/completions") else f"{self.llm_base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.llm_api_key:
            headers["Authorization"] = f"Bearer {self.llm_api_key}"
        prompt = (
            f"请无损融合并发冲突文件 `{rel_file}`（Agent 意图：{intent}），必须同时保留双方的有效新增功能/配置，严禁包含任何冲突标记，仅输出完整代码：\n\n"
            f"=== BASE ===\n{base_txt[:4000]}\n\n=== TARGET ===\n{ours_txt[:4000]}\n\n=== AGENT ===\n{theirs_txt[:4000]}"
        )
        req = urllib.request.Request(
            url,
            data=json.dumps({"model": self.llm_model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1, "max_tokens": 2400}).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60.0) as resp:
            raw = json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"].strip()
        m = re.search(r"```(?:[A-Za-z0-9_+\-]+)?\n(.*?)```", raw, re.DOTALL)
        return m.group(1) if m else raw

    def auto_heal_rebase_conflict(
        self,
        lease_id: str,
        *,
        target_branch: str | None = None,
        verify_cmd: str | list[str] | None = None,
        cleanup_on_merge: bool = True,
    ) -> dict[str, Any]:
        """Autonomously heal 3-way rebase conflicts via LLM synthesis + Cross-File AST + 0-Token Subprocess Test Gate."""
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM worktree_leases WHERE lease_id=?", (lease_id,)).fetchone()
            if r is None:
                raise KeyError(f"Unknown lease_id: {lease_id}")

        abs_repo = r["repo_path"]
        wt = Path(r["worktree_path"])
        branch = r["branch_name"]
        tgt = target_branch or r["base_branch"]
        if not branch.startswith("agent/"):
            raise PermissionError("Safety invariant: conflict healer only operates on `agent/*` branches")

        with self._repo_mutex(abs_repo):
            mb_sha = _run_git(abs_repo, ["merge-base", tgt, branch]).stdout.strip()
            reb = _run_git(wt, ["rebase", tgt])
            if reb.returncode == 0:
                _run_git(wt, ["rebase", "--abort"])
                return self.enqueue_and_integrate(lease_id, target_branch=tgt, verify_cmd=verify_cmd, cleanup_on_merge=cleanup_on_merge)

            unmerged = [_norm_rel(u) for u in _run_git(wt, ["diff", "--name-only", "--diff-filter=U"]).stdout.splitlines() if u.strip()]
            _run_git(wt, ["rebase", "--abort"])

            healed: dict[str, str] = {}
            for cf in unmerged:
                base_txt = _run_git(abs_repo, ["show", f"{mb_sha}:{cf}"]).stdout if mb_sha else ""
                ours_txt = _run_git(abs_repo, ["show", f"{tgt}:{cf}"]).stdout
                theirs_txt = _run_git(abs_repo, ["show", f"{branch}:{cf}"]).stdout
                merged_src = self._synthesize_conflict_3way(cf, base_txt, ours_txt, theirs_txt, r["intent_summary"] or branch)
                if any(mk in merged_src for mk in ("<<<<<<<", "=======", ">>>>>>>")):
                    return {"merged": False, "outcome": "HEAL_CONTAINED_MARKERS", "file": cf, "target_branch_pristine": True}
                healed[cf] = merged_src if merged_src.endswith("\n") else (merged_src + "\n")

            other_changed = [
                _norm_rel(f)
                for f in _run_git(abs_repo, ["diff", "--name-only", f"{mb_sha}..{branch}"]).stdout.splitlines()
                if _norm_rel(f) and _norm_rel(f) not in healed
            ]
            saved_other = {nf: (wt / nf).read_bytes() for nf in other_changed if (wt / nf).is_file()}

            _run_git(wt, ["reset", "--hard", tgt], check=True)
            for nf, raw_b in saved_other.items():
                dst = wt / nf
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(raw_b)
            for cf, src_txt in healed.items():
                dst = wt / cf
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(src_txt, encoding="utf-8")

            _run_git(wt, ["add", "-A"], check=True)
            _run_git(wt, ["commit", "-m", f"auto-heal({r['agent_id']}): resolved concurrent conflict on {', '.join(healed)}"], check=True)

            all_changed = list(set(other_changed) | set(healed.keys()))
            ast_rep = check_cross_file_python_ast(wt, all_changed)
            if not ast_rep["passed"]:
                self._log_merge(lease_id, abs_repo, r["agent_id"], branch, tgt, "HEAL_AST_FAILED", False, None, {"ast_report": ast_rep})
                return {"merged": False, "outcome": "HEAL_AST_FAILED", "ast_report": ast_rep, "target_branch_pristine": True}

            gate_rc = 0
            if verify_cmd:
                proc = subprocess.run(verify_cmd, shell=isinstance(verify_cmd, str), cwd=str(wt), capture_output=True, text=True, timeout=120.0)
                gate_rc = proc.returncode
                if gate_rc != 0:
                    out_tail = (proc.stdout + "\n" + proc.stderr).strip()[-800:]
                    self._log_merge(lease_id, abs_repo, r["agent_id"], branch, tgt, "HEAL_GATE_FAILED", True, gate_rc, {"output": out_tail})
                    return {"merged": False, "outcome": "HEAL_GATE_FAILED", "gate_rc": gate_rc, "output": out_tail, "target_branch_pristine": True}

            new_sha = _run_git(wt, ["rev-parse", "HEAD"], check=True).stdout.strip()
            cur_head_branch = _run_git(abs_repo, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
            if cur_head_branch == tgt:
                _run_git(abs_repo, ["merge", "--ff-only", branch], check=True)
            else:
                _run_git(abs_repo, ["update-ref", f"refs/heads/{tgt}", new_sha], check=True)

            if cleanup_on_merge:
                _run_git(abs_repo, ["worktree", "remove", "--force", str(wt)])
                _run_git(abs_repo, ["branch", "-D", branch])
            with self._connect() as conn:
                conn.execute("UPDATE worktree_leases SET status='MERGED', updated_at=? WHERE lease_id=?", (time.time(), lease_id))
            self._log_merge(lease_id, abs_repo, r["agent_id"], branch, tgt, "CONFLICT_AUTO_HEALED", True, gate_rc, {"merged_sha": new_sha, "healed_files": list(healed.keys())})
            return {"merged": True, "outcome": "CONFLICT_AUTO_HEALED", "merged_sha": new_sha, "healed_files": list(healed.keys()), "gate_rc": gate_rc}

    def _log_merge(
        self,
        lease_id: str,
        repo_path: str,
        agent_id: str,
        branch: str,
        target: str,
        outcome: str,
        ast_passed: bool,
        gate_rc: int | None,
        detail: dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO merge_events (lease_id, repo_path, agent_id, branch_name, target_branch, outcome, ast_passed, gate_rc, detail_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (lease_id, repo_path, agent_id, branch, target, outcome, 1 if ast_passed else 0, gate_rc, json.dumps(detail, ensure_ascii=False), time.time()),
            )
