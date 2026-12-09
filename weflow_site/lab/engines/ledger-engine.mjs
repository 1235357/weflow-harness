import { isPrivateScope } from "./scope-engine.mjs";
import { sha256Hex } from "./sha256.mjs";

export const VALID_CHANNELS = new Set([
  "forge_chat",
  "grass_enterprise",
  "super_agent",
  "mission_rsi",
]);

export function estimateTokens(text) {
  const s = String(text ?? "");
  if (!s) {
    return 0;
  }
  let cjk = 0;
  for (const ch of s) {
    if (ch >= "\u4e00" && ch <= "\u9fff") {
      cjk += 1;
    }
  }
  const other = s.length - cjk;
  return Math.max(1, Math.ceil(cjk * 1.15 + other / 3.5));
}

export function computePrefixHash(role, stage, systemRules) {
  const immutablePrefix = `[WeFlow Harness Runtime | role=${role} | stage=${stage}]\n${String(systemRules ?? "").trim()}`;
  return {
    immutablePrefix,
    prefixHash: sha256Hex(immutablePrefix).slice(0, 16),
  };
}

export function offloadToScratchpad(label, text, thresholdChars = 2400) {
  const raw = String(text ?? "").trim();
  const digest = sha256Hex(raw);
  const scratchId = `scr_${digest.slice(0, 12)}`;
  const pointer = `[offloaded:${scratchId} label=${label} chars=${raw.length} sha256=${digest.slice(0, 16)}]`;
  return {
    offloaded: raw.length > thresholdChars,
    scratchId,
    sha256: digest,
    charCount: raw.length,
    pointer,
  };
}

export function compileContext({
  role = "dev",
  stage = "execute",
  tokenBudget = 2048,
  systemRules = "",
  workspaceFacts = "",
  history = [],
  thresholdChars = 2400,
} = {}) {
  const budget = Math.max(256, Number(tokenBudget) || 2048);
  const { immutablePrefix, prefixHash } = computePrefixHash(role, stage, systemRules);
  const fixedTokens = estimateTokens(immutablePrefix) + 120;
  const remainingTokens = Math.max(96, budget - fixedTokens);
  const envCharCap = Math.max(220, Math.floor(remainingTokens * 1.1));

  const cleanFacts = String(workspaceFacts ?? "").trim();
  const offloaded = [];
  let factsTokens = 0;
  if (cleanFacts) {
    if (cleanFacts.length > envCharCap || cleanFacts.length > thresholdChars) {
      const art = offloadToScratchpad("workspace_facts", cleanFacts, thresholdChars);
      offloaded.push(art);
      factsTokens = estimateTokens(art.pointer);
    } else {
      factsTokens = estimateTokens(cleanFacts);
    }
  }

  let historyTokens = 0;
  for (const msg of history) {
    historyTokens += estimateTokens(msg?.content ?? "") + 4;
  }

  return {
    role,
    stage,
    tokenBudget: budget,
    prefixHash,
    envCharCap,
    estTokens: fixedTokens + factsTokens + historyTokens,
    offloadedCount: offloaded.length,
    offloadedArtifacts: offloaded,
  };
}

export function recordLedgerTurn({
  channel = "forge_chat",
  sessionId = "default",
  role = "user",
  content = "",
  scopeId = "",
} = {}) {
  if (!VALID_CHANNELS.has(channel)) {
    throw new Error(`Invalid ledger channel: ${channel}`);
  }
  const priv = isPrivateScope(scopeId);
  if (channel === "grass_enterprise" && priv) {
    throw new Error("Private/family scope rejected from grass_enterprise ledger");
  }
  return {
    recorded: true,
    channel,
    sessionId,
    role,
    scopeId,
    rsi_eligible: priv ? 0 : 1,
    content: String(content ?? ""),
  };
}

export function redactSensitive(text) {
  return String(text ?? "")
    .replace(/\bsk-[A-Za-z0-9_-]{8,}\b/g, "[REDACTED_API_KEY]")
    .replace(/\bgh[pousr]_[A-Za-z0-9]{10,}\b/g, "[REDACTED_GH_TOKEN]")
    .replace(/\bBearer\s+[A-Za-z0-9._\-]{8,}/gi, "Bearer [REDACTED_TOKEN]")
    .replace(/\b(FORGE_API_TOKEN|GRASS_AGENT_API_KEY|GH_TOKEN|OPENAI_API_KEY)\s*=\s*\S+/gi, "$1=[REDACTED]")
    .replace(/\b(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})\b/g, "[REDACTED_INTERNAL_IP]");
}
