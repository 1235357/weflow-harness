export const ALLOWED_DOMAINS_BY_ROLE = {
  client: ["public_client"],
  welcoming: ["public_client", "welcoming_showcase"],
  sales: ["public_client", "welcoming_showcase", "private_company"],
  dev: ["public_client", "welcoming_showcase", "private_company", "internal_dev"],
};

export const PROVENANCE_RANK = {
  ai_candidate: 1,
  verified_system: 2,
  user_fact: 3,
};

const SECRET_TOKEN_RE = /\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._\-]{20,})\b/g;
const PRIVATE_IP_RE =
  /\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|127\.0\.0\.1)(?::\d{2,5})?\b/g;
const INTERNAL_PATH_RE = /(?:\/etc\/secrets|\/[a-z0-9_-]+\/secrets|[A-Za-z]:\\(?:Users|Desktop)\\[^\s"']+)/gi;
const CN_AD_SUPERLATIVE_RE = /(?:\u56fd\u5bb6\u7ea7|\u6700\u9ad8\u7ea7|\u5168\u7f51\u7b2c\u4e00|\u7edd\u5bf9\u7b2c\u4e00|\u4e16\u754c\u7b2c\u4e00|100%\u5305\u6cbb|\u53f2\u65e0\u524d\u4f8b|\u9876\u7ea7\u5962\u534e\u7b2c\u4e00)/g;
const PRICE_QUOTE_RE =
  /(?:(?:USD|\$|\u00a5|RMB|CNY)\s*\d+(?:\.\d+)?(?:\s*\/\s*[A-Za-z0-9\u4e00-\u9fff]+)?|\d+(?:\.\d+)?\s*(?:\u5143|\u7f8e\u5143)\/(?:\u5e74|\u6708|\u4ef6|\u5428))/g;

export function tokenizeFtsCjk(text) {
  const cleaned = String(text ?? "")
    .toLowerCase()
    .replace(/[^\w\u4e00-\u9fff]+/g, " ");
  const tokens = [];
  for (const part of cleaned.split(/\s+/).filter(Boolean)) {
    if (/[\u4e00-\u9fff]/.test(part)) {
      const cjkChars = Array.from(part).filter((c) => c >= "\u4e00" && c <= "\u9fff");
      const nonCjk = part.replace(/[\u4e00-\u9fff]+/g, " ").split(/\s+/).filter(Boolean);
      tokens.push(...nonCjk);
      if (cjkChars.length === 1) {
        tokens.push(cjkChars[0]);
      } else {
        for (let i = 0; i < cjkChars.length - 1; i += 1) {
          tokens.push(cjkChars[i] + cjkChars[i + 1]);
        }
      }
    } else if (part.length >= 2) {
      tokens.push(part);
    }
  }
  return tokens;
}

export function validateHardGuardrails(text, targetDomain = "public_client") {
  let out = String(text ?? "");
  const violations = [];

  if (SECRET_TOKEN_RE.test(out)) {
    violations.push("secret_credential_redacted");
    out = out.replace(SECRET_TOKEN_RE, "[REDACTED_CREDENTIAL]");
  }
  SECRET_TOKEN_RE.lastIndex = 0;

  if (targetDomain === "public_client" || targetDomain === "welcoming_showcase") {
    if (PRIVATE_IP_RE.test(out)) {
      violations.push("private_ip_redacted");
      out = out.replace(PRIVATE_IP_RE, "[\u4e91\u7aef\u6258\u7ba1\u8282\u70b9]");
    }
    PRIVATE_IP_RE.lastIndex = 0;

    if (INTERNAL_PATH_RE.test(out)) {
      violations.push("internal_path_redacted");
      out = out.replace(INTERNAL_PATH_RE, "[\u5185\u90e8\u8def\u5f84\u5df2\u8131\u654f]");
    }
    INTERNAL_PATH_RE.lastIndex = 0;

    if (CN_AD_SUPERLATIVE_RE.test(out)) {
      violations.push("cn_ad_law_superlative_removed");
      out = out.replace(CN_AD_SUPERLATIVE_RE, "\u9ad8\u54c1\u8d28");
    }
    CN_AD_SUPERLATIVE_RE.lastIndex = 0;
  }

  if (targetDomain === "welcoming_showcase" && PRICE_QUOTE_RE.test(out)) {
    violations.push("welcoming_cross_client_price_redacted");
    out = out.replace(PRICE_QUOTE_RE, "[\u4e13\u5c5e\u62a5\u4ef7\u8bf7\u79c1\u804a\u987e\u95ee]");
  }
  PRICE_QUOTE_RE.lastIndex = 0;

  return {
    passed: violations.length === 0,
    violations,
    sanitized_text: out,
  };
}

export function checkProvenanceWrite(existingProvenance, nextProvenance) {
  const oldRank = PROVENANCE_RANK[existingProvenance] ?? 0;
  const newRank = PROVENANCE_RANK[nextProvenance];
  if (!newRank) {
    throw new Error(`Invalid provenance: ${nextProvenance}`);
  }
  if (newRank < oldRank) {
    return {
      allowed: false,
      reason: `Provenance lock denied: ${nextProvenance} cannot overwrite ${existingProvenance}`,
    };
  }
  return { allowed: true, reason: "ok" };
}

export function retrieveRbac(
  corpus = [],
  query = "",
  {
    callerRole = "client",
    projectId = null,
    topK = 5,
    vecAbstainFloor = 0.64,
    bm25AbstainFloor = 4.5,
    vectors = null,
  } = {},
) {
  const allowedDomains = ALLOWED_DOMAINS_BY_ROLE[callerRole];
  if (!allowedDomains) {
    throw new Error(`Unknown caller_role (fail-closed): ${callerRole}`);
  }
  const domainSet = new Set(allowedDomains);
  const authorized = corpus.filter(
    (doc) => domainSet.has(doc.domain) && (!projectId || doc.project_id === projectId),
  );

  const qTokens = tokenizeFtsCjk(query);
  const qSet = new Set(qTokens);
  const vecScores = new Map();
  const bm25Scores = new Map();

  for (const doc of authorized) {
    const cid = doc.chunk_id;
    const docTokens = new Set(tokenizeFtsCjk(`${doc.project_id} ${doc.section} ${doc.content}`));
    if (qSet.size > 0) {
      let overlapCount = 0;
      for (const tok of qSet) {
        if (docTokens.has(tok)) {
          overlapCount += 1;
        }
      }
      if (overlapCount > 0) {
        const idfLike = 1.0 + overlapCount * 1.4;
        const overlapRatio = overlapCount / Math.max(1, qSet.size);
        bm25Scores.set(cid, idfLike + 2.5 * overlapRatio);
      }
    }
    if (vectors && typeof vectors[cid] === "number" && vectors[cid] > 0) {
      vecScores.set(cid, vectors[cid]);
    }
  }

  const vecRanked = Array.from(vecScores.entries()).sort((a, b) => b[1] - a[1]);
  const bm25Ranked = Array.from(bm25Scores.entries()).sort((a, b) => b[1] - a[1]);
  const byId = new Map(authorized.map((d) => [d.chunk_id, d]));

  const rrf = new Map();
  vecRanked.slice(0, 30).forEach(([cid, score], i) => {
    if (score > 0) {
      rrf.set(cid, (rrf.get(cid) ?? 0) + 1.0 / (60.0 + i + 1));
    }
  });
  bm25Ranked.slice(0, 30).forEach(([cid, score], i) => {
    if (score > 0) {
      rrf.set(cid, (rrf.get(cid) ?? 0) + 1.0 / (60.0 + i + 1));
    }
  });

  for (const [cid, val] of rrf.entries()) {
    const prov = byId.get(cid)?.provenance ?? "ai_candidate";
    rrf.set(cid, val * (1.0 + 0.04 * (PROVENANCE_RANK[prov] ?? 1)));
  }

  const topVec = vecRanked[0]?.[1] ?? 0.0;
  const topBm25 = bm25Ranked[0]?.[1] ?? 0.0;
  const vectorActive = Boolean(vectors && Object.keys(vectors).length > 0 && vecRanked.length > 0);

  let abstained = false;
  let abstainReason = "";
  if (authorized.length === 0 || rrf.size === 0) {
    abstained = true;
    abstainReason = "no_authorized_chunks_matched";
  } else if (vectorActive && topVec < vecAbstainFloor && topBm25 < bm25AbstainFloor) {
    abstained = true;
    abstainReason = `below_calibrated_confidence(vec=${topVec.toFixed(3)}<${vecAbstainFloor},bm25=${topBm25.toFixed(2)}<${bm25AbstainFloor})`;
  } else if (!vectorActive && topBm25 < 0.35) {
    abstained = true;
    abstainReason = `lexical_confidence_too_low(bm25=${topBm25.toFixed(2)})`;
  }

  const hits = [];
  if (!abstained) {
    const targetDomain = callerRole === "welcoming" ? "welcoming_showcase" : allowedDomains[allowedDomains.length - 1];
    const sorted = Array.from(rrf.entries()).sort((a, b) => b[1] - a[1]).slice(0, topK);
    sorted.forEach(([cid, fused], idx) => {
      const row = byId.get(cid);
      const guard = validateHardGuardrails(row.content, targetDomain);
      hits.push({
        citation_id: `C${idx + 1}`,
        chunk_id: cid,
        project_id: row.project_id,
        domain: row.domain,
        section: row.section,
        provenance: row.provenance,
        rrf_score: Number(fused.toFixed(5)),
        vec_score: Number((vecScores.get(cid) ?? 0.0).toFixed(4)),
        bm25_score: Number((bm25Scores.get(cid) ?? 0.0).toFixed(4)),
        content: guard.sanitized_text,
      });
    });
  }

  return {
    query,
    caller_role: callerRole,
    allowed_domains: [...allowedDomains],
    abstained,
    abstain_reason: abstainReason,
    llm_tokens_burned: abstained ? 0 : 120,
    vector_active: vectorActive,
    top_vec_score: Number(topVec.toFixed(4)),
    top_bm25_score: Number(topBm25.toFixed(4)),
    hits,
  };
}
