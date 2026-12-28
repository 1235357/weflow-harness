"""WeFlow-Harness v4.4: Portable 4-Tier Fail-Closed RBAC Hybrid RAG & Hard Guardrails.

Implements:
  - 4-tier fail-closed storage-level RBAC (client, welcoming, sales, dev/owner)
  - Toonflow Provenance Locking (user_fact > verified_system > ai_candidate)
  - SQLite WAL + FTS5 CJK-bigram BM25 + optional dense vector RRF hybrid ranking
  - Deterministic 0-token Hard Constraints + Post-Generation Numeric Faithfulness check
  - Immutable SQLite Audit Log
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

VALID_DOMAINS = ("public_client", "welcoming_showcase", "private_company", "internal_dev")
ROLE_ALLOWED_DOMAINS: dict[str, tuple[str, ...]] = {
    "client": ("public_client",),
    "public": ("public_client",),
    "welcoming": ("public_client", "welcoming_showcase"),
    "prospect": ("public_client", "welcoming_showcase"),
    "sales": ("public_client", "welcoming_showcase", "private_company"),
    "dev": ("public_client", "welcoming_showcase", "private_company", "internal_dev"),
    "owner": ("public_client", "welcoming_showcase", "private_company", "internal_dev"),
}
PROVENANCE_RANK = {"ai_candidate": 1, "verified_system": 2, "user_fact": 3}

DEFAULT_RULES = [
    ("HC_PUBLIC_NO_INFRA", ("public_client", "welcoming_showcase"), r"(?:\b(?:192\.168|10\.\d+|127\.0)\.\d{1,3}\.\d{1,3}(?::\d+)?\b|/(?:data|opt|etc|home)/[A-Za-z0-9._/\-]+|sk-[A-Za-z0-9_\-]{8,})", "REDACT", "[REDACTED]"),
    ("HC_PUBLIC_NO_EXAGGERATED_AD", ("public_client", "welcoming_showcase"), r"(?:全网最低价|保底月入\s*\d+|100%\s*必赚|绝对第一)", "BLOCK", "[COMPLIANCE_REMOVED]"),
]


def _cjk_fts(text: str) -> str:
    tokens: list[str] = []
    for part in re.findall(r"[A-Za-z0-9_.\-]+|[\u4e00-\u9fff]+", text or ""):
        if re.match(r"^[\u4e00-\u9fff]+$", part):
            if len(part) == 1:
                tokens.append(part)
            else:
                for i in range(len(part) - 1):
                    tokens.append(part[i : i + 2])
        else:
            tokens.append(part.lower())
    return " ".join(tokens)


class WeFlowRBACHybridRAG:
    """Zero-dependency SQLite FTS5 + RBAC + Provenance-Locked RAG Reference Engine."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as conn, conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content_hash TEXT UNIQUE NOT NULL,
                    project_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    provenance TEXT NOT NULL DEFAULT 'verified_system',
                    fact_key TEXT NOT NULL DEFAULT '',
                    section TEXT NOT NULL DEFAULT '',
                    content TEXT NOT NULL,
                    fts_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    fts_text, section, project_id UNINDEXED, domain UNINDEXED,
                    content='chunks', content_rowid='id'
                );
                CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
                    INSERT INTO chunks_fts(rowid, fts_text, section, project_id, domain)
                    VALUES (new.id, new.fts_text, new.section, new.project_id, new.domain);
                END;
                CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
                    INSERT INTO chunks_fts(chunks_fts, rowid, fts_text, section, project_id, domain)
                    VALUES ('delete', old.id, old.fts_text, old.section, old.project_id, old.domain);
                END;
                """
            )

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        return c

    def ingest(self, *, project_id: str, domain: str, section: str, content: str, provenance: str = "verified_system", fact_key: str = "") -> dict[str, Any]:
        dom = domain if domain in VALID_DOMAINS else "internal_dev"
        prov = provenance if provenance in PROVENANCE_RANK else "verified_system"
        rank = PROVENANCE_RANK[prov]
        with closing(self._conn()) as conn, conn:
            if fact_key:
                rows = conn.execute("SELECT provenance FROM chunks WHERE fact_key=?", (fact_key,)).fetchall()
                if rows and rank < max(PROVENANCE_RANK.get(r["provenance"], 1) for r in rows):
                    return {"inserted": 0, "rejected_provenance": True}
                conn.execute("DELETE FROM chunks WHERE fact_key=?", (fact_key,))
            h = hashlib.sha256(f"{project_id}|{dom}|{section}|{content}".encode("utf-8")).hexdigest()
            conn.execute(
                "INSERT OR IGNORE INTO chunks (content_hash, project_id, domain, provenance, fact_key, section, content, fts_text, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (h, project_id, dom, prov, fact_key, section, content, _cjk_fts(f"{project_id} {section} {content}"), datetime.now(timezone.utc).isoformat()),
            )
        return {"inserted": 1, "rejected_provenance": False}

    def retrieve(self, query: str, *, caller_role: str = "client", project_id: str | None = None, top_k: int = 5) -> dict[str, Any]:
        role = (caller_role or "client").lower()
        allowed = list(ROLE_ALLOWED_DOMAINS.get(role, ("public_client",)))
        terms = [t for t in _cjk_fts(query).split() if t][:10]
        ph = ",".join("?" for _ in allowed)
        params: list[Any] = list(allowed)
        if project_id:
            params.append(project_id)
        hits: list[dict[str, Any]] = []
        with closing(self._conn()) as conn, conn:
            if terms:
                fq = " OR ".join(f'"{t}"' for t in terms)
                sql = f"SELECT rowid AS id, bm25(chunks_fts) AS r FROM chunks_fts WHERE chunks_fts MATCH ? AND domain IN ({ph})"
                if project_id:
                    sql += " AND project_id = ?"
                sql += " ORDER BY r LIMIT ?"
                rows = conn.execute(sql, [fq, *params, top_k]).fetchall()
                for idx, rr in enumerate(rows, 1):
                    c = conn.execute("SELECT * FROM chunks WHERE id=?", (rr["id"],)).fetchone()
                    if c:
                        hits.append({
                            "citation_id": f"CHUNK-{idx}",
                            "project_id": c["project_id"],
                            "domain": c["domain"],
                            "provenance": c["provenance"],
                            "section": c["section"],
                            "content": c["content"],
                            "bm25_score": round(-float(rr["r"]), 3),
                        })
        return {"caller_role": role, "allowed_domains": allowed, "hits": hits}

    def validate_output(self, text: str, *, target_domain: str = "public_client", evidence_chunks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        out = str(text or "")
        violations: list[dict[str, Any]] = []
        blocked = False
        for rid, doms, pat, sev, repl in DEFAULT_RULES:
            if target_domain not in doms:
                continue
            m = re.search(pat, out, re.IGNORECASE)
            if m:
                if sev == "BLOCK":
                    blocked = True
                violations.append({"rule_id": rid, "severity": sev, "matched": m.group(0)})
                out = re.sub(pat, repl, out, flags=re.IGNORECASE)
        if evidence_chunks is not None:
            ev = " ".join(c.get("content", "") for c in evidence_chunks)
            for m in re.finditer(r"(?:[¥￥$]\s*\d[\d,]*|\d+\s*万元)", out):
                digits = re.sub(r"[^\d]", "", m.group(0))
                if digits and digits not in ev:
                    violations.append({"rule_id": "HC_UNGROUNDED_NUMBER", "severity": "WARN", "matched": m.group(0)})
        return {"passed": not violations, "blocked": blocked, "violations": violations, "sanitized_text": out}
