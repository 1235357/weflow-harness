import { sha256Hex } from "./sha256.mjs";

export const PRIVATE_EXACT_TOKENS = new Set([
  "family",
  "family_group",
  "daily_life",
  "\u5bb6",
  "group:\u5bb6",
  "conv:\u5bb6",
  "dm:\u5bb6",
]);

export const PRIVATE_PREFIXES = [
  "private:",
  "family:",
  "personal:",
  "dm:\u5bb6/",
  "group:\u5bb6/",
  "conv:\u5bb6/",
];

const ISOLATED_HASHES = new Set([
  "e1f95db1d6813baf8313143c047a3b16196421a5c43161a58827eaa15cf064ae",
]);

export function isPrivateScope(scopeId, extraExactHashes = null, extraPrefixHashes = null) {
  const sid = String(scopeId ?? "").trim();
  if (!sid) {
    return false;
  }
  const low = sid.toLowerCase();
  if (PRIVATE_EXACT_TOKENS.has(low) || PRIVATE_EXACT_TOKENS.has(sid)) {
    return true;
  }
  if (PRIVATE_PREFIXES.some((prefix) => low.startsWith(prefix))) {
    return true;
  }
  if (sid === "group:private-isolated") {
    return true;
  }
  const digest = sha256Hex(sid);
  const lowDigest = sha256Hex(low);
  if (ISOLATED_HASHES.has(digest) || ISOLATED_HASHES.has(lowDigest)) {
    return true;
  }
  if (extraExactHashes && (extraExactHashes.has(digest) || extraExactHashes.has(lowDigest))) {
    return true;
  }
  if (extraPrefixHashes) {
    for (let i = 0; i < low.length; i += 1) {
      if (low[i] === ":" || low[i] === "/") {
        const prefix = low.slice(0, i + 1);
        if (extraPrefixHashes.has(sha256Hex(prefix))) {
          return true;
        }
      }
    }
  }
  return false;
}

export function resolveScopes(requestedScopes = [], callerScope = "", policyMap = {}) {
  const cs = String(callerScope ?? "").trim();
  const isPrivateCaller =
    cs === "group:\u5bb6" ||
    cs === "\u5bb6" ||
    cs === "group:private-isolated" ||
    isPrivateScope(cs);

  if (isPrivateCaller) {
    return [cs === "\u5bb6" ? "group:\u5bb6" : cs];
  }
  if (cs) {
    const callerPolicy = policyMap[cs] ?? { enterprise_access: true };
    if (callerPolicy.enterprise_access === false) {
      return [cs];
    }
  }

  const knownKeys = Object.keys(policyMap);
  const candidates =
    requestedScopes && requestedScopes.length > 0
      ? requestedScopes.map((s) => String(s ?? "").trim()).filter(Boolean)
      : knownKeys;

  const allowed = [];
  for (const sid of candidates) {
    if (isPrivateScope(sid)) {
      continue;
    }
    const pol = policyMap[sid] ?? { enterprise_access: true };
    if (pol.enterprise_access === false && cs !== sid) {
      continue;
    }
    if (!allowed.includes(sid)) {
      allowed.push(sid);
    }
  }
  return allowed;
}

export function evaluateScopeRecall(corpus = [], requestedScopes = [], callerScope = "", query = "", policyMap = {}) {
  const effectiveScopes = resolveScopes(requestedScopes, callerScope, policyMap);
  const scopeSet = new Set(effectiveScopes);
  const qTerms = String(query ?? "")
    .toLowerCase()
    .split(/\s+/)
    .filter((t) => t.length >= 2);

  const matched = [];
  for (const doc of corpus) {
    const docScope = String(doc.scope_id ?? "").trim();
    if (!scopeSet.has(docScope)) {
      continue;
    }
    const hay = `${doc.title ?? ""} ${doc.summary ?? ""}`.toLowerCase();
    const hits = qTerms.length === 0 ? 1 : qTerms.filter((t) => hay.includes(t)).length;
    if (hits > 0) {
      matched.push({ ...doc, score: hits });
    }
  }
  matched.sort((a, b) => b.score - a.score);
  return {
    callerScope: String(callerScope ?? ""),
    effectiveScopes,
    isolatedExcluded: !effectiveScopes.some((s) => isPrivateScope(s)),
    items: matched,
    itemCount: matched.length,
  };
}
