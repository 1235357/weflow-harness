"""WeFlow-Harness v6.0.0 — PowerContext Open-Source Federated Organization Memory & Handoff Engine.

Inspired by oceanbase/powercontext and hardened for Grass <-> Spartina Forge V0.2:
- Scopes (`org:*`, `project:*`, `group:*`) with strict `group:家` enterprise isolation
- SHA-256 deduplicated Source ledger
- Monotonic `Artifact@Revision` snapshots
- Atomic `handoff/<artifact>@<rev>` single-winner claim locking
- Hybrid SQLite WAL + FTS5 + CJK bigram + optional CPU `bge-m3` semantic recall under token budget
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class PowerContextError(Exception):
    """Base error for PowerContext operations."""


class HandoffClaimConflictError(PowerContextError):
    """Raised when a handoff ticket was already claimed by another worker."""


class ScopeIsolationError(PowerContextError):
    """Raised when an isolated personal scope violates enterprise boundary policy."""


_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_ALNUM_RE = re.compile(r"[a-zA-Z0-9_@.-]+")

DEFAULT_SCOPES: list[tuple[str, str, str, str, dict[str, Any]]] = [
    ("org:spartina", "org", "米草科技全组织共享记忆域", "", {"enterprise_access": True}),
    ("project:hongmeiren", "project", "红美人柑橘项目", "hongmeiren", {"enterprise_access": True}),
    ("project:taoyuan-academy", "project", "桃源书院项目", "taoyuan-academy", {"enterprise_access": True}),
    ("project:ailand", "project", "艾岚岛项目", "ailan-island", {"enterprise_access": True}),
    ("project:spartina-studio", "project", "Spartina Studio C 端工坊", "spartina-studio", {"enterprise_access": True}),
    ("project:spartina-forge", "project", "Spartina Forge 平台自身", "spartina-forge", {"enterprise_access": True}),
    ("project:jinhong-crm", "project", "锦宏外贸与获客", "jinhong-crm", {"enterprise_access": True}),
    ("group:自适应", "group", "自适应技术协同群", "", {"enterprise_access": True}),
    ("group:家", "group", "个人/家庭私密群（企业隔离开关）", "", {"enterprise_access": False, "isolated": True}),
]

_SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

CREATE TABLE IF NOT EXISTS scopes (
  scope_id TEXT PRIMARY KEY,
  scope_type TEXT NOT NULL,
  display_name TEXT NOT NULL,
  project_id TEXT NOT NULL DEFAULT '',
  disclosure_policy_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
  source_id TEXT PRIMARY KEY,
  scope_id TEXT NOT NULL,
  source_type TEXT NOT NULL,
  title TEXT NOT NULL,
  content TEXT NOT NULL,
  content_hash TEXT NOT NULL,
  token_estimate INTEGER NOT NULL,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pc_sources_dedupe ON sources(scope_id, content_hash);

CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id TEXT NOT NULL,
  revision INTEGER NOT NULL,
  scope_id TEXT NOT NULL,
  artifact_type TEXT NOT NULL,
  title TEXT NOT NULL,
  summary TEXT NOT NULL,
  body_json TEXT NOT NULL DEFAULT '{}',
  source_ids_json TEXT NOT NULL DEFAULT '[]',
  token_estimate INTEGER NOT NULL,
  created_by TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (artifact_id, revision)
);
CREATE INDEX IF NOT EXISTS idx_pc_artifacts_scope ON artifacts(scope_id, created_at DESC);

CREATE TABLE IF NOT EXISTS handoffs (
  handoff_id TEXT PRIMARY KEY,
  scope_id TEXT NOT NULL,
  artifact_id TEXT NOT NULL,
  revision INTEGER NOT NULL,
  from_agent TEXT NOT NULL,
  to_agent TEXT NOT NULL,
  goal TEXT NOT NULL,
  verified_progress_json TEXT NOT NULL DEFAULT '[]',
  blockers_json TEXT NOT NULL DEFAULT '[]',
  next_steps_json TEXT NOT NULL DEFAULT '[]',
  status TEXT NOT NULL DEFAULT 'open',
  claimed_by TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS artifacts_fts USING fts5(
  artifact_id UNINDEXED,
  revision UNINDEXED,
  scope_id UNINDEXED,
  search_text
);
"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def estimate_context_tokens(text: str) -> int:
    cjk_chars = sum(len(m.group(0)) for m in _CJK_RUN_RE.finditer(text))
    ascii_words = len(_ALNUM_RE.findall(text))
    return max(1, int(cjk_chars * 1.4 + ascii_words * 1.3 + 4))


def tokenize_hybrid_terms(text: str) -> str:
    """Produce space-delimited English words and CJK unigrams+bigrams for FTS5."""
    tokens: list[str] = []
    for m in _ALNUM_RE.finditer(text.lower()):
        tokens.append(m.group(0))
    for m in _CJK_RUN_RE.finditer(text):
        run = m.group(0)
        tokens.extend(list(run))
        for idx in range(len(run) - 1):
            tokens.append(run[idx : idx + 2])
    return " ".join(tokens)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _fetch_embeddings(texts: list[str], url: str, timeout_s: float = 2.0) -> list[list[float]] | None:
    if not url or not texts:
        return None
    try:
        payload = json.dumps({"input": texts, "model": "bge-m3"}).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        rows = data.get("data") or []
        if len(rows) != len(texts):
            return None
        return [list(map(float, r["embedding"])) for r in rows]
    except (OSError, urllib.error.URLError, ValueError, KeyError, TypeError):
        return None


@dataclass
class RecallResult:
    ok: bool
    query: str
    effective_scopes: list[str]
    items: list[dict[str, Any]] = field(default_factory=list)
    handoffs: list[dict[str, Any]] = field(default_factory=list)
    tokens_used: int = 0
    raw_tokens_total: int = 0
    tokens_saved_estimate: int = 0
    semantic_reranked: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PowerContextEngine:
    """Federated Organization Context & Atomic Handoff store backed by SQLite WAL + FTS5."""

    def __init__(self, db_path: str | Path, *, embedding_url: str | None = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.embedding_url = (
            embedding_url
            if embedding_url is not None
            else os.environ.get("WEFLOW_BGE_EMBED_URL", "").strip()
        )
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(_SCHEMA_SQL)
            self._seed_defaults()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _seed_defaults(self) -> None:
        now = _utc_now()
        for sid, stype, name, pid, policy in DEFAULT_SCOPES:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO scopes
                (scope_id, scope_type, display_name, project_id, disclosure_policy_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, stype, name, pid, json.dumps(policy, ensure_ascii=False), now, now),
            )
        self._conn.commit()

    def ensure_scope(
        self,
        scope_id: str,
        *,
        scope_type: str = "",
        display_name: str = "",
        project_id: str = "",
        disclosure_policy: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        sid = (scope_id or "").strip()
        if not sid:
            raise ValueError("scope_id is required")
        is_family = sid in ("group:家", "家")
        policy = dict(disclosure_policy or ({"enterprise_access": False, "isolated": True} if is_family else {"enterprise_access": True}))
        if is_family:
            policy["enterprise_access"] = False
            policy["isolated"] = True
        stype = scope_type or (sid.split(":", 1)[0] if ":" in sid else "custom")
        now = _utc_now()
        with self._lock:
            row = self._conn.execute("SELECT scope_id FROM scopes WHERE scope_id=?", (sid,)).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO scopes (scope_id, scope_type, display_name, project_id, disclosure_policy_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (sid, stype, display_name or sid, project_id, json.dumps(policy, ensure_ascii=False), now, now),
                )
            else:
                self._conn.execute(
                    "UPDATE scopes SET display_name=?, disclosure_policy_json=?, updated_at=? WHERE scope_id=?",
                    (display_name or sid, json.dumps(policy, ensure_ascii=False), now, sid),
                )
            self._conn.commit()
            saved = self._conn.execute("SELECT * FROM scopes WHERE scope_id=?", (sid,)).fetchone()
        return self._row_scope(saved)

    def ingest_source(
        self,
        scope_id: str,
        source_type: str,
        title: str,
        content: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean = (content or "").strip()
        if not clean:
            raise ValueError("content must be non-empty")
        self.ensure_scope(scope_id)
        digest = hashlib.sha256(clean.encode("utf-8")).hexdigest()
        now = _utc_now()
        with self._lock:
            existing = self._conn.execute(
                "SELECT * FROM sources WHERE scope_id=? AND content_hash=?",
                (scope_id, digest),
            ).fetchone()
            if existing is not None:
                return {"deduplicated": True, "source": self._row_source(existing)}
            sid = f"src_{digest[:16]}"
            tok = estimate_context_tokens(clean)
            self._conn.execute(
                """
                INSERT INTO sources (source_id, scope_id, source_type, title, content, content_hash, token_estimate, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (sid, scope_id, source_type or "note", title, clean, digest, tok, json.dumps(metadata or {}, ensure_ascii=False), now),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM sources WHERE source_id=?", (sid,)).fetchone()
        return {"deduplicated": False, "source": self._row_source(row)}

    def commit_artifact(
        self,
        artifact_id: str,
        scope_id: str,
        artifact_type: str,
        title: str,
        summary: str,
        *,
        body: dict[str, Any] | None = None,
        source_ids: list[str] | None = None,
        created_by: str = "weflow",
    ) -> dict[str, Any]:
        aid = (artifact_id or "").strip()
        if not aid:
            raise ValueError("artifact_id is required")
        self.ensure_scope(scope_id)
        now = _utc_now()
        body_json = json.dumps(body or {}, ensure_ascii=False)
        tok = estimate_context_tokens(f"{title}\n{summary}\n{body_json}")
        with self._lock:
            max_row = self._conn.execute(
                "SELECT COALESCE(MAX(revision), 0) AS r FROM artifacts WHERE artifact_id=?",
                (aid,),
            ).fetchone()
            rev = int(max_row["r"]) + 1
            self._conn.execute(
                """
                INSERT INTO artifacts
                (artifact_id, revision, scope_id, artifact_type, title, summary, body_json, source_ids_json, token_estimate, created_by, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (aid, rev, scope_id, artifact_type, title, summary, body_json, json.dumps(source_ids or []), tok, created_by, now),
            )
            fts_terms = tokenize_hybrid_terms(f"{title} {summary} {body_json}")
            self._conn.execute(
                "INSERT INTO artifacts_fts (artifact_id, revision, scope_id, search_text) VALUES (?, ?, ?, ?)",
                (aid, rev, scope_id, fts_terms),
            )
            self._conn.commit()
            saved = self._conn.execute(
                "SELECT * FROM artifacts WHERE artifact_id=? AND revision=?",
                (aid, rev),
            ).fetchone()
        return self._row_artifact(saved)

    def create_handoff(
        self,
        scope_id: str,
        artifact_id: str,
        *,
        revision: int | None = None,
        from_agent: str = "grass",
        to_agent: str = "forge",
        goal: str,
        verified_progress: list[str] | None = None,
        blockers: list[str] | None = None,
        next_steps: list[str] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if revision is None:
                art = self._conn.execute(
                    "SELECT * FROM artifacts WHERE artifact_id=? ORDER BY revision DESC LIMIT 1",
                    (artifact_id,),
                ).fetchone()
            else:
                art = self._conn.execute(
                    "SELECT * FROM artifacts WHERE artifact_id=? AND revision=?",
                    (artifact_id, int(revision)),
                ).fetchone()
            if art is None:
                raise KeyError(f"artifact not found: {artifact_id}")
            eff_scope = scope_id or art["scope_id"]
            rev = int(art["revision"])
            hid = f"ho_{hashlib.sha256(f'{artifact_id}@{rev}:{goal}:{_utc_now()}'.encode()).hexdigest()[:12]}"
            now = _utc_now()
            self._conn.execute(
                """
                INSERT INTO handoffs
                (handoff_id, scope_id, artifact_id, revision, from_agent, to_agent, goal, verified_progress_json, blockers_json, next_steps_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    hid,
                    eff_scope,
                    artifact_id,
                    rev,
                    from_agent,
                    to_agent,
                    goal,
                    json.dumps(verified_progress or [], ensure_ascii=False),
                    json.dumps(blockers or [], ensure_ascii=False),
                    json.dumps(next_steps or [], ensure_ascii=False),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            saved = self._conn.execute("SELECT * FROM handoffs WHERE handoff_id=?", (hid,)).fetchone()
        return self._row_handoff(saved)

    def claim_handoff(self, handoff_id: str, claimant: str = "agent") -> dict[str, Any]:
        now = _utc_now()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE handoffs SET status='claimed', claimed_by=?, updated_at=? WHERE handoff_id=? AND status='open'",
                (claimant, now, handoff_id),
            )
            if cur.rowcount == 0:
                existing = self._conn.execute("SELECT status, claimed_by FROM handoffs WHERE handoff_id=?", (handoff_id,)).fetchone()
                if existing is None:
                    raise KeyError(f"handoff not found: {handoff_id}")
                raise HandoffClaimConflictError(f"handoff {handoff_id} already {existing['status']} by {existing['claimed_by']}")
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM handoffs WHERE handoff_id=?", (handoff_id,)).fetchone()
        return self._row_handoff(row)

    def _resolve_scopes(self, scope_ids: list[str], caller_scope: str) -> list[str]:
        rows = self._conn.execute("SELECT scope_id, disclosure_policy_json FROM scopes").fetchall()
        policy_map = {r["scope_id"]: json.loads(r["disclosure_policy_json"] or "{}") for r in rows}
        cs = (caller_scope or "").strip()
        if cs in ("group:家", "家"):
            return ["group:家"]
        if cs:
            cpol = policy_map.get(cs, {"enterprise_access": True})
            if cpol.get("enterprise_access") is False:
                return [cs]
        cands = [s.strip() for s in (scope_ids or []) if s and s.strip()] if scope_ids else list(policy_map.keys())
        allowed: list[str] = []
        for sid in cands:
            if sid in ("group:家", "家"):
                continue
            pol = policy_map.get(sid, {"enterprise_access": True})
            if pol.get("enterprise_access") is False and cs != sid:
                continue
            allowed.append(sid)
        return allowed

    def recall(
        self,
        scope_ids: list[str],
        query: str = "",
        *,
        token_budget: int = 2400,
        limit: int = 8,
        caller_scope: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            eff_scopes = self._resolve_scopes(scope_ids, caller_scope)
            if not eff_scopes:
                return RecallResult(ok=True, query=query, effective_scopes=[]).to_dict()
            ph = ",".join("?" for _ in eff_scopes)
            raw_tokens = int(
                self._conn.execute(
                    f"SELECT COALESCE(SUM(token_estimate), 0) FROM sources WHERE scope_id IN ({ph})",
                    eff_scopes,
                ).fetchone()[0]
            )
            rows = self._conn.execute(
                f"SELECT * FROM artifacts WHERE scope_id IN ({ph}) ORDER BY created_at DESC, revision DESC LIMIT 80",
                eff_scopes,
            ).fetchall()

            fts_scores: dict[tuple[str, int], float] = {}
            q_terms = " OR ".join(tokenize_hybrid_terms(query).split()[:12])
            if q_terms:
                try:
                    frows = self._conn.execute(
                        f"SELECT artifact_id, revision, -bm25(artifacts_fts) AS rank FROM artifacts_fts WHERE artifacts_fts MATCH ? AND scope_id IN ({ph}) LIMIT 40",
                        [q_terms, *eff_scopes],
                    ).fetchall()
                    for fr in frows:
                        fts_scores[(fr["artifact_id"], int(fr["revision"]))] = max(0.1, float(fr["rank"]))
                except sqlite3.OperationalError:
                    pass

            handoffs = self._conn.execute(
                f"SELECT * FROM handoffs WHERE scope_id IN ({ph}) AND status IN ('open','claimed') ORDER BY updated_at DESC LIMIT ?",
                [*eff_scopes, limit],
            ).fetchall()

        scored: list[tuple[float, dict[str, Any]]] = []
        q_tokens = set(tokenize_hybrid_terms(query).split())
        for idx, r in enumerate(rows):
            art = self._row_artifact(r)
            doc_tokens = set(tokenize_hybrid_terms(f"{art['title']} {art['summary']}").split())
            overlap = len(q_tokens & doc_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0
            fts = fts_scores.get((art["artifact_id"], art["revision"]), 0.0)
            score = max(0.0, 0.35 - idx * 0.01) + overlap * 1.5 + fts
            art["score"] = round(score, 4)
            scored.append((score, art))

        semantic_used = False
        if query.strip() and scored and self.embedding_url:
            top_arts = [a for _, a in sorted(scored, key=lambda x: -x[0])[:10]]
            embs = _fetch_embeddings([query] + [f"{a['title']}\n{a['summary']}" for a in top_arts], self.embedding_url)
            if embs:
                semantic_used = True
                q_emb = embs[0]
                boost = {(a["artifact_id"], a["revision"]): _cosine(q_emb, e) * 2.0 for a, e in zip(top_arts, embs[1:])}
                for i, (sc, art) in enumerate(scored):
                    b = boost.get((art["artifact_id"], art["revision"]), 0.0)
                    art["score"] = round(sc + b, 4)
                    scored[i] = (sc + b, art)

        scored.sort(key=lambda x: (-x[0], -x[1]["revision"]))
        packed: list[dict[str, Any]] = []
        used = 0
        budget = max(64, int(token_budget))
        for _, art in scored:
            if len(packed) >= limit:
                break
            cost = max(1, int(art["token_estimate"]))
            if used + cost <= budget or not packed:
                packed.append(art)
                used += min(cost, budget)

        raw_total = max(raw_tokens, sum(int(r["token_estimate"]) for r in rows))
        return RecallResult(
            ok=True,
            query=query,
            effective_scopes=eff_scopes,
            items=packed,
            handoffs=[self._row_handoff(h) for h in handoffs],
            tokens_used=used,
            raw_tokens_total=raw_total,
            tokens_saved_estimate=max(0, raw_total - used),
            semantic_reranked=semantic_used,
        ).to_dict()

    def overview(self) -> dict[str, Any]:
        with self._lock:
            scopes = [self._row_scope(r) for r in self._conn.execute("SELECT * FROM scopes ORDER BY scope_id").fetchall()]
            arts = [self._row_artifact(r) for r in self._conn.execute("SELECT * FROM artifacts ORDER BY created_at DESC, revision DESC LIMIT 20").fetchall()]
            hos = [self._row_handoff(r) for r in self._conn.execute("SELECT * FROM handoffs ORDER BY updated_at DESC LIMIT 20").fetchall()]
            src_cnt = int(self._conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0])
        return {"ok": True, "counts": {"scopes": len(scopes), "sources": src_cnt, "artifacts": len(arts), "handoffs": len(hos)}, "scopes": scopes, "recent_artifacts": arts, "handoffs": hos}

    @staticmethod
    def _row_scope(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "scope_id": row["scope_id"],
            "scope_type": row["scope_type"],
            "display_name": row["display_name"],
            "project_id": row["project_id"],
            "disclosure_policy": json.loads(row["disclosure_policy_json"] or "{}"),
        }

    @staticmethod
    def _row_source(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "source_id": row["source_id"],
            "scope_id": row["scope_id"],
            "source_type": row["source_type"],
            "title": row["title"],
            "content_hash": row["content_hash"],
            "token_estimate": row["token_estimate"],
            "created_at": row["created_at"],
        }

    @staticmethod
    def _row_artifact(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "artifact_id": row["artifact_id"],
            "revision": int(row["revision"]),
            "artifact_ref": f"{row['artifact_id']}@{row['revision']}",
            "scope_id": row["scope_id"],
            "artifact_type": row["artifact_type"],
            "title": row["title"],
            "summary": row["summary"],
            "body": json.loads(row["body_json"] or "{}"),
            "token_estimate": int(row["token_estimate"]),
            "created_by": row["created_by"],
            "created_at": row["created_at"],
        }

    @staticmethod
    def _row_handoff(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "handoff_id": row["handoff_id"],
            "handoff_ref": f"handoff/{row['artifact_id']}@{row['revision']}",
            "scope_id": row["scope_id"],
            "artifact_id": row["artifact_id"],
            "revision": int(row["revision"]),
            "from_agent": row["from_agent"],
            "to_agent": row["to_agent"],
            "goal": row["goal"],
            "status": row["status"],
            "claimed_by": row["claimed_by"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
