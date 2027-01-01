"""WeFlow-Harness v5.0 — Pillar 1: 4-Tier Fail-Closed RBAC Hybrid RAG & Hard Guardrail Engine.

Production runnable SQLite WAL + FTS5 CJK-Bigram BM25 + OpenAI-Compatible Dense Embedding
(`/v1/embeddings`, e.g., `bge-m3`, vLLM, llama.cpp, OpenAI) Hybrid Reciprocal Rank Fusion (RRF) engine:
  1. Multi-format incremental ETL (`.md`, `.txt`, `.json`, plus optional `.pdf` via PyMuPDF & `.docx` via python-docx)
     with Anthropic-style Contextual Chunk Headers (`[Project | Domain | Section]`).
  2. Toonflow Provenance Lock (`user_fact` > `verified_system` > `ai_candidate`) — lower-trust ingestion
     is deterministically blocked from overwriting higher-trust facts.
  3. 4-Tier Fail-Closed RBAC (`public_client`, `welcoming_showcase`, `private_company`, `internal_dev`)
     enforced inside SQL `WHERE domain IN (...)` BEFORE scoring (zero vector-neighbor leakage).
  4. Empirically calibrated 0-Token Hard Abstention Gate — refuses out-of-domain queries before calling any LLM.
  5. 5 Deterministic Guardrails + Post-Generation Numeric Faithfulness Verifier + SQLite Audit Ledger.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import struct
import threading
import time
from typing import Any, Callable
import urllib.request

PROVENANCE_RANK: dict[str, int] = {
    "ai_candidate": 1,
    "verified_system": 2,
    "user_fact": 3,
}

ALLOWED_DOMAINS_BY_ROLE: dict[str, tuple[str, ...]] = {
    "client": ("public_client",),
    "welcoming": ("public_client", "welcoming_showcase"),
    "sales": ("public_client", "welcoming_showcase", "private_company"),
    "dev": ("public_client", "welcoming_showcase", "private_company", "internal_dev"),
}

_PRIVATE_IP_RE = re.compile(
    r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|127\.0\.0\.1)(?::\d{2,5})?\b"
)
_INTERNAL_PATH_RE = re.compile(r"(?:/data/[^\s\"']+|/[a-z0-9_\-]+/secrets|[A-Za-z]:\\[^\s\"']+)", re.IGNORECASE)
_SECRET_TOKEN_RE = re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._\-]{20,})\b")
_PRICE_QUOTE_RE = re.compile(r"(?:(?:USD|\$|¥|RMB|CNY)\s*\d+(?:\.\d+)?(?:\s*/\s*[A-Za-z0-9\u4e00-\u9fff]+)?|\d+(?:\.\d+)?\s*(?:元|美元)/(?:年|月|件|吨))")
_CN_AD_SUPERLATIVE_RE = re.compile(r"(?:国家级|最高级|全网第一|绝对第一|世界第一|100%包治|史无前例|顶级奢华第一)")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


class ProvenanceLockError(PermissionError):
    """Raised when lower-rank provenance attempts to overwrite a locked `user_fact` chunk."""


def tokenize_fts_cjk(text: str) -> str:
    """Hybrid Latin word + CJK overlapping bigram tokenizer for SQLite FTS5 BM25."""
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text.lower())
    tokens: list[str] = []
    for part in cleaned.split():
        if _CJK_RE.search(part):
            cjk_chars = [c for c in part if "\u4e00" <= c <= "\u9fff"]
            non_cjk = re.sub(r"[\u4e00-\u9fff]+", " ", part).split()
            tokens.extend(non_cjk)
            if len(cjk_chars) == 1:
                tokens.append(cjk_chars[0])
            else:
                for i in range(len(cjk_chars) - 1):
                    tokens.append(cjk_chars[i] + cjk_chars[i + 1])
        elif len(part) >= 2:
            tokens.append(part)
    return " ".join(tokens)


def _pack_f32(vec: list[float]) -> bytes:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    unit = [v / norm for v in vec]
    return struct.pack(f"<{len(unit)}f", *unit)


def _cosine_packed(blob_a: bytes, unit_b: list[float]) -> float:
    n = len(unit_b)
    if not blob_a or len(blob_a) != 4 * n:
        return 0.0
    va = struct.unpack(f"<{n}f", blob_a)
    return float(sum(a * b for a, b in zip(va, unit_b)))


def validate_hard_guardrails(text: str, *, target_domain: str = "public_client") -> dict[str, Any]:
    """Run 5 deterministic 0-token compliance & privacy guardrails on model output."""
    violations: list[str] = []
    out = text

    if _SECRET_TOKEN_RE.search(out):
        violations.append("secret_credential_redacted")
        out = _SECRET_TOKEN_RE.sub("[REDACTED_CREDENTIAL]", out)

    if target_domain in ("public_client", "welcoming_showcase"):
        if _PRIVATE_IP_RE.search(out):
            violations.append("private_ip_redacted")
            out = _PRIVATE_IP_RE.sub("[云端托管节点]", out)
        if _INTERNAL_PATH_RE.search(out):
            violations.append("internal_path_redacted")
            out = _INTERNAL_PATH_RE.sub("[内部路径已脱敏]", out)
        if _CN_AD_SUPERLATIVE_RE.search(out):
            violations.append("cn_ad_law_superlative_removed")
            out = _CN_AD_SUPERLATIVE_RE.sub("高品质", out)

    if target_domain == "welcoming_showcase" and _PRICE_QUOTE_RE.search(out):
        violations.append("welcoming_cross_client_price_redacted")
        out = _PRICE_QUOTE_RE.sub("[专属报价请私聊顾问]", out)

    return {
        "passed": len(violations) == 0,
        "target_domain": target_domain,
        "violations": violations,
        "sanitized_text": out,
    }


def verify_numeric_faithfulness(answer: str, retrieved_context: str) -> dict[str, Any]:
    """Verify every >=2-digit numeric claim in `answer` appears in `retrieved_context` (ignoring list indices 1-9)."""
    ctx_nums = set(re.findall(r"\d+(?:\.\d+)?", retrieved_context))
    ans_nums = set(re.findall(r"\d+(?:\.\d+)?", answer))
    ungrounded = sorted(
        n for n in ans_nums
        if n not in ctx_nums and (len(n.replace(".", "")) >= 2 or "." in n)
    )
    return {
        "faithful": len(ungrounded) == 0,
        "ungrounded_numbers": ungrounded,
    }


def extract_document_sections(file_path: Path) -> list[tuple[str, str]]:
    """Extract `(section_title, section_body)` from `.md`, `.txt`, `.json`, `.pdf`, or `.docx`."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        try:
            import fitz  # type: ignore
            doc = fitz.open(str(file_path))
            return [(f"Page {i + 1}", page.get_text("text").strip()) for i, page in enumerate(doc) if page.get_text("text").strip()]
        except ImportError as exc:
            raise RuntimeError("Install `weflow-harness[docs]` (`pymupdf`) to ingest PDF files") from exc
    if suffix == ".docx":
        try:
            import docx  # type: ignore
            d = docx.Document(str(file_path))
            paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
            return [(file_path.stem, "\n".join(paras))] if paras else []
        except ImportError as exc:
            raise RuntimeError("Install `weflow-harness[docs]` (`python-docx`) to ingest DOCX files") from exc

    raw = file_path.read_text(encoding="utf-8", errors="replace")
    if suffix == ".json":
        try:
            parsed = json.loads(raw)
            raw = json.dumps(parsed, ensure_ascii=False, indent=2)
        except Exception:
            pass
        return [(file_path.name, raw[:12000])]

    sections: list[tuple[str, str]] = []
    cur_title = file_path.stem
    buf: list[str] = []
    for line in raw.splitlines():
        if line.startswith("#"):
            if buf:
                body = "\n".join(buf).strip()
                if body:
                    sections.append((cur_title, body))
                buf = []
            cur_title = line.lstrip("#").strip() or cur_title
        else:
            buf.append(line)
    if buf:
        body = "\n".join(buf).strip()
        if body:
            sections.append((cur_title, body))
    return sections


class HybridRAGStore:
    """Runnable SQLite WAL + FTS5 BM25 + Dense Vector RRF Store with 4-Tier Fail-Closed RBAC."""

    def __init__(
        self,
        db_path: str | Path = ".weflow/rag.db",
        *,
        embedding_url: str | None = None,
        embedding_model: str = "bge-m3",
        embedding_api_key: str = "",
        embedder_fn: Callable[[list[str]], list[list[float]]] | None = None,
        vec_abstain_floor: float = 0.64,
        bm25_abstain_floor: float = 4.5,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.embedding_url = (embedding_url or os.environ.get("WEFLOW_EMBEDDING_URL") or "").rstrip("/")
        self.embedding_model = embedding_model or os.environ.get("WEFLOW_EMBEDDING_MODEL", "bge-m3")
        self.embedding_api_key = embedding_api_key or os.environ.get("WEFLOW_EMBEDDING_API_KEY", "")
        self.embedder_fn = embedder_fn
        self.vec_abstain_floor = vec_abstain_floor
        self.bm25_abstain_floor = bm25_abstain_floor
        self._lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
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
                CREATE TABLE IF NOT EXISTS rag_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    section TEXT NOT NULL,
                    provenance TEXT NOT NULL DEFAULT 'verified_system',
                    content TEXT NOT NULL,
                    contextual_text TEXT NOT NULL,
                    fts_tokens TEXT NOT NULL,
                    embedding_blob BLOB,
                    embedding_dim INTEGER NOT NULL DEFAULT 0,
                    content_sha256 TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rag_domain_proj ON rag_chunks(domain, project_id);

                CREATE VIRTUAL TABLE IF NOT EXISTS rag_fts USING fts5(
                    chunk_id UNINDEXED,
                    fts_tokens,
                    tokenize='unicode61'
                );

                CREATE TABLE IF NOT EXISTS rag_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    caller_role TEXT NOT NULL,
                    project_id TEXT,
                    query TEXT NOT NULL,
                    abstained INTEGER NOT NULL,
                    abstain_reason TEXT NOT NULL DEFAULT '',
                    top_vec_score REAL NOT NULL DEFAULT 0.0,
                    top_bm25_score REAL NOT NULL DEFAULT 0.0,
                    hit_count INTEGER NOT NULL DEFAULT 0
                );
                """
            )

    def _embed_texts(self, texts: list[str]) -> list[list[float] | None]:
        if not texts:
            return []
        if self.embedder_fn is not None:
            return [list(v) for v in self.embedder_fn(texts)]
        if not self.embedding_url:
            return [None for _ in texts]

        out: list[list[float] | None] = []
        url = self.embedding_url if self.embedding_url.endswith("/embeddings") else f"{self.embedding_url}/embeddings"
        headers = {"Content-Type": "application/json"}
        if self.embedding_api_key:
            headers["Authorization"] = f"Bearer {self.embedding_api_key}"

        for i in range(0, len(texts), 4):
            batch = [t[:500] for t in texts[i : i + 4]]
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps({"model": self.embedding_model, "input": batch}).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=15.0) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                rows = sorted(payload.get("data") or [], key=lambda r: int(r.get("index", 0)))
                for r in rows:
                    out.append(list(r["embedding"]))
            except Exception:
                out.extend([None for _ in batch])
        return out

    def ingest_text(
        self,
        *,
        project_id: str,
        domain: str,
        title: str,
        content: str,
        source_path: str = "manual://fact",
        provenance: str = "verified_system",
        chunk_id: str | None = None,
        max_chunk_chars: int = 440,
    ) -> dict[str, Any]:
        """Chunk, contextually header, embed, and upsert text while enforcing Toonflow Provenance Lock."""
        if domain not in ("public_client", "welcoming_showcase", "private_company", "internal_dev"):
            raise ValueError(f"Invalid RBAC domain: {domain}")
        if provenance not in PROVENANCE_RANK:
            raise ValueError(f"Invalid provenance: {provenance}")

        paragraphs = [p.strip() for p in re.split(r"\n{2,}", content.strip()) if p.strip()]
        raw_chunks: list[str] = []
        cur = ""
        for p in paragraphs:
            if len(cur) + len(p) + 2 <= max_chunk_chars:
                cur = f"{cur}\n\n{p}".strip() if cur else p
            else:
                if cur:
                    raw_chunks.append(cur)
                while len(p) > max_chunk_chars:
                    raw_chunks.append(p[:max_chunk_chars])
                    p = p[max_chunk_chars - 60 :]
                cur = p
        if cur:
            raw_chunks.append(cur)
        if not raw_chunks:
            return {"ok": True, "inserted": 0}

        ctx_texts = [f"[项目:{project_id} | 安全域:{domain} | 章节:{title}]\n{c}" for c in raw_chunks]
        vecs = self._embed_texts(ctx_texts)
        now = time.time()
        inserted = 0

        with self._lock, self._connect() as conn:
            for idx, (c_body, c_ctx, vec) in enumerate(zip(raw_chunks, ctx_texts, vecs)):
                cid = (
                    chunk_id
                    if (chunk_id and len(raw_chunks) == 1)
                    else f"chk_{hashlib.sha1(f'{project_id}:{source_path}:{title}:{idx}'.encode('utf-8')).hexdigest()[:14]}"
                )
                existing = conn.execute("SELECT provenance, content_sha256 FROM rag_chunks WHERE chunk_id=?", (cid,)).fetchone()
                c_sha = hashlib.sha256(c_ctx.encode("utf-8")).hexdigest()
                if existing is not None:
                    old_rank = PROVENANCE_RANK.get(existing["provenance"], 0)
                    new_rank = PROVENANCE_RANK[provenance]
                    if new_rank < old_rank:
                        raise ProvenanceLockError(
                            f"Provenance lock denied: `{provenance}` cannot overwrite `{existing['provenance']}` on {cid}"
                        )
                    if existing["content_sha256"] == c_sha and existing["provenance"] == provenance:
                        continue

                fts_tok = tokenize_fts_cjk(f"{project_id} {title} {c_body}")
                blob = _pack_f32(vec) if vec else None
                dim = len(vec) if vec else 0
                conn.execute(
                    """
                    INSERT INTO rag_chunks (
                        chunk_id, project_id, domain, source_path, section, provenance,
                        content, contextual_text, fts_tokens, embedding_blob, embedding_dim, content_sha256, updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(chunk_id) DO UPDATE SET
                        domain=excluded.domain,
                        section=excluded.section,
                        provenance=excluded.provenance,
                        content=excluded.content,
                        contextual_text=excluded.contextual_text,
                        fts_tokens=excluded.fts_tokens,
                        embedding_blob=COALESCE(excluded.embedding_blob, rag_chunks.embedding_blob),
                        embedding_dim=CASE WHEN excluded.embedding_dim > 0 THEN excluded.embedding_dim ELSE rag_chunks.embedding_dim END,
                        content_sha256=excluded.content_sha256,
                        updated_at=excluded.updated_at
                    """,
                    (cid, project_id, domain, source_path, title, provenance, c_body, c_ctx, fts_tok, blob, dim, c_sha, now),
                )
                conn.execute("DELETE FROM rag_fts WHERE chunk_id=?", (cid,))
                conn.execute("INSERT INTO rag_fts (chunk_id, fts_tokens) VALUES (?,?)", (cid, fts_tok))
                inserted += 1

        return {"ok": True, "inserted": inserted, "total_sections_chunked": len(raw_chunks)}

    def ingest_file(
        self,
        *,
        project_id: str,
        domain: str,
        file_path: str | Path,
        provenance: str = "verified_system",
    ) -> dict[str, Any]:
        p = Path(file_path)
        sections = extract_document_sections(p)
        total_ins = 0
        for sec_title, sec_body in sections:
            r = self.ingest_text(
                project_id=project_id,
                domain=domain,
                title=sec_title,
                content=sec_body,
                source_path=str(p.resolve()),
                provenance=provenance,
            )
            total_ins += int(r.get("inserted", 0))
        return {"ok": True, "file": str(p), "sections": len(sections), "inserted": total_ins}

    def retrieve(
        self,
        query: str,
        *,
        caller_role: str = "client",
        project_id: str | None = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Execute Fail-Closed RBAC SQL filter + Hybrid BM25/Dense RRF + 0-Token Abstention Gate."""
        if caller_role not in ALLOWED_DOMAINS_BY_ROLE:
            raise PermissionError(f"Unknown caller_role (fail-closed): {caller_role}")
        allowed = ALLOWED_DOMAINS_BY_ROLE[caller_role]
        placeholders = ",".join("?" for _ in allowed)
        params: list[Any] = list(allowed)
        proj_sql = ""
        if project_id:
            proj_sql = " AND project_id = ?"
            params.append(project_id)

        q_vec_list = self._embed_texts([query[:500]])
        q_vec = q_vec_list[0] if q_vec_list else None
        q_unit: list[float] | None = None
        if q_vec:
            norm = math.sqrt(sum(v * v for v in q_vec)) or 1.0
            q_unit = [v / norm for v in q_vec]

        q_toks = [t for t in tokenize_fts_cjk(query).split() if t]
        fts_expr = " OR ".join(f'"{t}"' for t in q_toks[:24])

        vec_scores: dict[str, float] = {}
        bm25_scores: dict[str, float] = {}
        rows_by_id: dict[str, sqlite3.Row] = {}

        scope = f"domain IN ({placeholders}){proj_sql}"
        with self._lock, self._connect() as conn:
            cand_rows = conn.execute(
                f"SELECT * FROM rag_chunks WHERE {scope}",
                params,
            ).fetchall()
            for r in cand_rows:
                cid = r["chunk_id"]
                rows_by_id[cid] = r
                if q_unit and r["embedding_blob"]:
                    vec_scores[cid] = _cosine_packed(r["embedding_blob"], q_unit)

            if fts_expr and rows_by_id:
                q_tok_set = set(q_toks)
                fts_rows = conn.execute(
                    # Apply the same reader and project scope before allocating keyword slots.
                    f"""SELECT rag_fts.chunk_id AS chunk_id, -bm25(rag_fts) AS score
                        FROM rag_fts JOIN rag_chunks USING (chunk_id)
                        WHERE rag_fts MATCH ? AND {scope}
                        ORDER BY score DESC, rag_fts.chunk_id ASC
                        LIMIT 40""",
                    (fts_expr, *params),
                ).fetchall()
                for fr in fts_rows:
                    cid = fr["chunk_id"]
                    if cid in rows_by_id:  # Strictly bounded by RBAC-authorized rows!
                        doc_tok_set = set(rows_by_id[cid]["fts_tokens"].split())
                        overlap = len(q_tok_set & doc_tok_set) / max(1, len(q_tok_set))
                        bm25_scores[cid] = max(0.0, float(fr["score"])) + 2.5 * overlap

            # Reciprocal Rank Fusion (k=60) + Provenance trust boost
            vec_ranked = sorted(vec_scores.items(), key=lambda kv: kv[1], reverse=True)
            bm25_ranked = sorted(bm25_scores.items(), key=lambda kv: kv[1], reverse=True)
            rrf: dict[str, float] = {}
            for rank, (cid, sc) in enumerate(vec_ranked[:30], 1):
                if sc > 0.0:
                    rrf[cid] = rrf.get(cid, 0.0) + 1.0 / (60.0 + rank)
            for rank, (cid, sc) in enumerate(bm25_ranked[:30], 1):
                if sc > 0.0:
                    rrf[cid] = rrf.get(cid, 0.0) + 1.0 / (60.0 + rank)

            for cid in list(rrf.keys()):
                prov = rows_by_id[cid]["provenance"]
                rrf[cid] *= 1.0 + 0.04 * PROVENANCE_RANK.get(prov, 1)

            top_vec = vec_ranked[0][1] if vec_ranked else 0.0
            top_bm25 = bm25_ranked[0][1] if bm25_ranked else 0.0
            vector_active = q_unit is not None and any(r["embedding_blob"] for r in cand_rows)

            abstained = False
            abstain_reason = ""
            if not rows_by_id or not rrf:
                abstained = True
                abstain_reason = "no_authorized_chunks_matched"
            elif vector_active and top_vec < self.vec_abstain_floor and top_bm25 < self.bm25_abstain_floor:
                abstained = True
                abstain_reason = f"below_calibrated_confidence(vec={top_vec:.3f}<{self.vec_abstain_floor},bm25={top_bm25:.2f}<{self.bm25_abstain_floor})"
            elif not vector_active and top_bm25 < 0.35:
                abstained = True
                abstain_reason = f"lexical_confidence_too_low(bm25={top_bm25:.2f})"

            hits: list[dict[str, Any]] = []
            if not abstained:
                target_dom = "welcoming_showcase" if caller_role == "welcoming" else allowed[-1]
                for idx, (cid, fused) in enumerate(sorted(rrf.items(), key=lambda kv: kv[1], reverse=True)[:top_k], 1):
                    row = rows_by_id[cid]
                    sanitized = validate_hard_guardrails(row["content"], target_domain=target_dom)["sanitized_text"]
                    hits.append(
                        {
                            "citation_id": f"C{idx}",
                            "chunk_id": cid,
                            "project_id": row["project_id"],
                            "domain": row["domain"],
                            "section": row["section"],
                            "provenance": row["provenance"],
                            "rrf_score": round(fused, 5),
                            "vec_score": round(vec_scores.get(cid, 0.0), 4),
                            "bm25_score": round(bm25_scores.get(cid, 0.0), 4),
                            "content": sanitized,
                        }
                    )

            conn.execute(
                """
                INSERT INTO rag_audit_log (created_at, caller_role, project_id, query, abstained, abstain_reason, top_vec_score, top_bm25_score, hit_count)
                VALUES (?,?,?,?,?,?,?,?,?)
                """,
                (time.time(), caller_role, project_id, query[:300], 1 if abstained else 0, abstain_reason, top_vec, top_bm25, len(hits)),
            )

        return {
            "query": query,
            "caller_role": caller_role,
            "allowed_domains": list(allowed),
            "abstained": abstained,
            "abstain_reason": abstain_reason,
            "vector_active": vector_active,
            "top_vec_score": round(top_vec, 4),
            "top_bm25_score": round(top_bm25, 4),
            "hits": hits,
        }

    def grounded_answer(
        self,
        query: str,
        *,
        caller_role: str = "client",
        project_id: str | None = None,
        top_k: int = 4,
        llm_fn: Callable[[list[dict[str, str]]], str] | None = None,
    ) -> dict[str, Any]:
        """Answer strictly from RBAC-authorized chunks, burning 0 LLM tokens on abstention."""
        ret = self.retrieve(query, caller_role=caller_role, project_id=project_id, top_k=top_k)
        target_dom = (
            "public_client"
            if caller_role == "client"
            else ("welcoming_showcase" if caller_role == "welcoming" else "private_company")
        )
        if ret["abstained"]:
            msg = "当前授权知识库中未检索到与该问题直接对应的已核实资料，为确保事实严谨，暂不做猜测性回答。如需人工核实请联系项目顾问。"
            return {
                "abstained": True,
                "zero_llm_tokens_burned": True,
                "answer": msg,
                "citations": [],
                "retrieval": ret,
                "guardrail_audit": {"passed": True, "violations": []},
                "numeric_faithfulness": {"faithful": True, "ungrounded_numbers": []},
            }

        ctx_block = "\n\n".join(
            f"[{h['citation_id']} | {h['project_id']} | {h['section']}]\n{h['content']}" for h in ret["hits"]
        )
        if llm_fn is None:
            raw_answer = "\n".join(f"- [{h['citation_id']}] ({h['section']}): {h['content']}" for h in ret["hits"])
        else:
            messages = [
                {
                    "role": "system",
                    "content": (
                        "你是严格受事实知识库约束的专业助手。只能依据给定的参考片段回答，引用编号如 [C1]；"
                        "严禁编造片段中不存在的数字、价格或承诺。"
                    ),
                },
                {"role": "user", "content": f"参考资料：\n{ctx_block}\n\n用户问题：{query}"},
            ]
            raw_answer = llm_fn(messages)

        guard = validate_hard_guardrails(raw_answer, target_domain=target_dom)
        num_check = verify_numeric_faithfulness(guard["sanitized_text"], ctx_block)
        final_text = guard["sanitized_text"]
        if not num_check["faithful"]:
            final_text += f"\n\n[注：以下数值未在原始凭证中逐字出现，请以正式合同为准：{', '.join(num_check['ungrounded_numbers'])}]"

        return {
            "abstained": False,
            "zero_llm_tokens_burned": llm_fn is None,
            "answer": final_text,
            "citations": [h["citation_id"] for h in ret["hits"]],
            "retrieval": ret,
            "guardrail_audit": guard,
            "numeric_faithfulness": num_check,
        }

    def stats(self) -> dict[str, Any]:
        with self._lock, self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0]
            emb = conn.execute("SELECT COUNT(*) FROM rag_chunks WHERE embedding_dim > 0").fetchone()[0]
            by_dom = {
                r["domain"]: r["c"]
                for r in conn.execute("SELECT domain, COUNT(*) AS c FROM rag_chunks GROUP BY domain").fetchall()
            }
            by_proj = {
                r["project_id"]: r["c"]
                for r in conn.execute("SELECT project_id, COUNT(*) AS c FROM rag_chunks GROUP BY project_id").fetchall()
            }
            audits = conn.execute("SELECT COUNT(*) FROM rag_audit_log").fetchone()[0]
        return {
            "db_path": str(self.db_path),
            "total_chunks": total,
            "embedded_chunks": emb,
            "by_domain": by_dom,
            "by_project": by_proj,
            "audit_queries": audits,
        }
