import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { sha256Hex } from "../engines/sha256.mjs";
import { evaluateScopeRecall, isPrivateScope, resolveScopes } from "../engines/scope-engine.mjs";
import { checkProvenanceWrite, retrieveRbac, validateHardGuardrails } from "../engines/retrieval-engine.mjs";
import { compileContext, computePrefixHash, recordLedgerTurn, redactSensitive } from "../engines/ledger-engine.mjs";
import { pruneTools } from "../engines/mcp-pruner.mjs";
import {
  READINESS_STATES,
  createGrowthState,
  generateDailyReport,
  reconcileAmbiguousTimeout,
  reserveDailyQuota,
  scheduleOrFailClosed,
  setEmergencyStop,
  setReadiness,
} from "../engines/growth-engine.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FIXTURE_PATH = path.resolve(HERE, "../fixtures/verified-weflow-fixtures.json");
const FIXTURES = JSON.parse(fs.readFileSync(FIXTURE_PATH, "utf8"));

test("Stage 01 Scope Engine matches Python PowerContext & LosslessContextLedger isolation", () => {
  const exactHashes = new Set(FIXTURES.private_exact_token_sha256s);
  const prefixHashes = new Set(FIXTURES.private_prefix_sha256s);

  assert.equal(isPrivateScope("family", exactHashes, prefixHashes), true);
  assert.equal(isPrivateScope("familiar", exactHashes, prefixHashes), false);
  assert.equal(isPrivateScope("private:notes", exactHashes, prefixHashes), true);
  assert.equal(isPrivateScope("\u5bb6", exactHashes, prefixHashes), true);
  assert.equal(isPrivateScope("group:\u5bb6", exactHashes, prefixHashes), true);
  assert.equal(isPrivateScope("dm:\u5bb6", exactHashes, prefixHashes), true);
  assert.equal(isPrivateScope("conv:\u5bb6", exactHashes, prefixHashes), true);
  assert.equal(isPrivateScope("dm:\u5bb6/room1", exactHashes, prefixHashes), true);
  assert.equal(isPrivateScope("\u5bb6\u5c45", exactHashes, prefixHashes), false);
  assert.equal(isPrivateScope("project:open-showcase", exactHashes, prefixHashes), false);
  assert.equal(exactHashes.has(sha256Hex("\u5bb6")), true);

  const s1 = FIXTURES.scenarios.scope_matrix;
  const policyMap = {
    "org:spartina": { enterprise_access: true },
    "project:open-showcase": { enterprise_access: true },
    "group:\u5bb6": { enterprise_access: false, isolated: true },
  };
  const ent = evaluateScopeRecall(
    s1.corpus_documents.map((d) => ({
      ...d,
      scope_id: d.scope_id === "group:private-isolated" ? "group:\u5bb6" : d.scope_id,
    })),
    ["org:spartina", "project:open-showcase", "group:\u5bb6"],
    "",
    "Harness",
    policyMap,
  );
  assert.deepEqual(ent.effectiveScopes, s1.enterprise_default_recall.effective_scopes);
  assert.equal(ent.isolatedExcluded, s1.enterprise_default_recall.isolated_private_excluded);

  const privScopes = resolveScopes(["org:spartina", "group:\u5bb6"], "group:\u5bb6", policyMap);
  assert.deepEqual(privScopes, ["group:\u5bb6"]);

  const crossDenied = resolveScopes(["group:\u5bb6"], "project:open-showcase", policyMap);
  assert.deepEqual(crossDenied, s1.cross_private_denied.effective_scopes);
});

test("Stage 02 RBAC Hybrid RAG & Hard Guardrails match Python retrieve/validate semantics", () => {
  const s2 = FIXTURES.scenarios.rbac_retrieval;
  for (const [role, expected] of Object.entries(s2.roles)) {
    const res = retrieveRbac(s2.corpus_documents, "Harness Decoupling Showcase Margin Internal", {
      callerRole: role,
      projectId: "open-showcase",
    });
    assert.deepEqual(res.allowed_domains, expected.allowed_domains);
    assert.equal(res.abstained, expected.abstained);
    assert.equal(new Set(res.hits.map((h) => h.domain)).size, expected.hit_domains.length);
  }

  assert.throws(() => retrieveRbac(s2.corpus_documents, "Harness", { callerRole: "guest" }), /Unknown caller_role/);

  const abstain = retrieveRbac(s2.corpus_documents, "quantumflux nonexistent secretmargin calibration", {
    callerRole: "client",
    projectId: "open-showcase",
  });
  assert.equal(abstain.abstained, s2.abstain_probe.abstained);
  assert.equal(abstain.llm_tokens_burned, s2.abstain_probe.llm_tokens_burned);
  assert.equal(abstain.hits.length, s2.abstain_probe.hit_count);

  const weakVec = retrieveRbac(s2.corpus_documents, "Calibration", {
    callerRole: "client",
    projectId: "open-showcase",
    vectors: { c_1: 0.42 },
  });
  assert.equal(weakVec.abstained, true);
  assert.equal(weakVec.llm_tokens_burned, 0);

  const guard = validateHardGuardrails(
    "Connect 127.0.0.1 using sk-test1234567890ab at /etc/secrets/token",
    "public_client",
  );
  assert.equal(guard.passed, s2.guardrail_sample.passed);
  assert.deepEqual(guard.violations, s2.guardrail_sample.violations);
  assert.equal(guard.sanitized_text, s2.guardrail_sample.sanitized_text);

  const welcomeGuard = validateHardGuardrails("Special offer USD 99/month internal plan", "welcoming_showcase");
  assert.equal(welcomeGuard.passed, false);
  assert.deepEqual(welcomeGuard.violations, ["welcoming_cross_client_price_redacted"]);
  assert.match(welcomeGuard.sanitized_text, /\[\u4e13\u5c5e\u62a5\u4ef7\u8bf7\u79c1\u804a\u987e\u95ee\]/);

  const lock = checkProvenanceWrite("user_fact", "ai_candidate");
  assert.equal(lock.allowed, false);
});

test("Stage 03 Context Ledger & Compiler match Python 16-hex prefix hashes and scratchpad IDs", () => {
  const s3 = FIXTURES.scenarios.ledger_and_compiler;
  const sysRules = "Fail-closed RBAC and deterministic verification gates govern every harness action.";

  const shortRun = compileContext({
    role: "dev",
    stage: "execute",
    tokenBudget: 2048,
    systemRules: sysRules,
    workspaceFacts: "Repo clean, 108 baseline tests passing.",
    history: [{ role: "user", content: "Inspect context prefix." }],
  });
  const longFacts = "Architecture checkpoint entry covering immutable KV prefix caching. ".repeat(60).trim();
  const longRun = compileContext({
    role: "dev",
    stage: "execute",
    tokenBudget: 2048,
    systemRules: sysRules,
    workspaceFacts: longFacts,
    history: [
      { role: "user", content: "Inspect context prefix." },
      { role: "assistant", content: "Checking scratchpad offload." },
    ],
  });
  const planRun = computePrefixHash("dev", "plan", sysRules);

  assert.equal(shortRun.prefixHash, s3.compile_execute_short.prefix_hash);
  assert.equal(shortRun.prefixHash.length, 16);
  assert.equal(longRun.prefixHash, shortRun.prefixHash);
  assert.equal(longRun.offloadedCount, s3.compile_execute_long.offloaded_count);
  assert.equal(longRun.offloadedArtifacts[0].scratchId, s3.compile_execute_long.offloaded_scratch_ids[0]);
  assert.equal(planRun.prefixHash, s3.compile_plan_stage_change.prefix_hash);
  assert.notEqual(planRun.prefixHash, shortRun.prefixHash);

  assert.throws(
    () => recordLedgerTurn({ channel: "grass_enterprise", scopeId: "group:\u5bb6", content: "test" }),
    /rejected/i,
  );
  const forgePriv = recordLedgerTurn({ channel: "forge_chat", scopeId: "group:\u5bb6", content: "test" });
  assert.equal(forgePriv.rsi_eligible, 0);

  assert.equal(redactSensitive("Check 127.0.0.1 with sk-test1234567890ab safely."), s3.trace_redaction_sample);
  assert.equal(redactSensitive("GH_TOKEN=ghp_1234567890abcdef1234"), "GH_TOKEN=[REDACTED]");
});

test("Stage 04 MCP Tool Pruner matches Python RoleToolPruner order and edge cases", () => {
  const s4 = FIXTURES.scenarios.mcp_pruning;
  const allNames = FIXTURES.mcp_tools.all.map((t) => t.name);
  const roTools = FIXTURES.mcp_tools.read_only;

  assert.deepEqual(
    pruneTools("", allNames, { threshold: 20, readOnlyToolsOnly: true, readOnlyTools: roTools }),
    s4.ro_empty_query.tools,
  );
  assert.deepEqual(
    pruneTools("forge bug diff", allNames, { threshold: 20, readOnlyToolsOnly: false, readOnlyTools: roTools }),
    s4.rw_coding_query.tools,
  );
  assert.deepEqual(
    pruneTools("list tools", allNames, { threshold: 20, readOnlyToolsOnly: false, readOnlyTools: roTools }),
    s4.rw_inventory_query.tools,
  );
  assert.deepEqual(
    pruneTools("wechat send", allNames, { threshold: 20, readOnlyToolsOnly: true, readOnlyTools: null }),
    s4.fail_closed_none_ro.tools,
  );
  assert.deepEqual(
    pruneTools("anything", FIXTURES.small_pruner_pool, { threshold: 20, readOnlyToolsOnly: false, readOnlyTools: roTools }),
    s4.small_pool_untouched.tools,
  );
});

test("Stage 05 Growth Engine matches Python fail-closed readiness, quotas, reconcile, and N/A reports", () => {
  const s5 = FIXTURES.scenarios.growth_dispatch;
  assert.deepEqual(READINESS_STATES, FIXTURES.readiness_states);
  assert.equal(FIXTURES.growth_platforms.length, 16);

  const g = createGrowthState(FIXTURES.growth_platforms);
  for (const nextState of READINESS_STATES.slice(1)) {
    setReadiness(g, "07", nextState);
  }
  for (const nextState of ["AUTHORIZED", "TESTED", "PUBLIC_VERIFIED"]) {
    setReadiness(g, "06", nextState);
  }

  const ok1 = scheduleOrFailClosed(g, { projectId: "open-showcase", platformId: "07", accountId: "acct_mast", approved: true, dailyLimit: 3 });
  const ok2 = scheduleOrFailClosed(g, { projectId: "open-showcase", platformId: "07", accountId: "acct_mast", approved: true, dailyLimit: 3 });
  assert.equal(ok1.allowed, true);
  assert.equal(ok1.status, s5.mastodon_production_approved.status);
  assert.equal(ok2.allowed, true);

  const blocked35 = scheduleOrFailClosed(g, { projectId: "open-showcase", platformId: "35", accountId: "acct_tk", approved: true, dailyLimit: 3 });
  assert.equal(blocked35.allowed, false);
  assert.equal(blocked35.error, s5.tiktok_tier_c_blocked.error);

  const blocked06 = scheduleOrFailClosed(g, { projectId: "open-showcase", platformId: "06", accountId: "acct_bsky", approved: false, dailyLimit: 3 });
  assert.equal(blocked06.allowed, false);
  assert.equal(blocked06.error, s5.bluesky_unapproved_blocked.error);

  assert.deepEqual(
    [
      reserveDailyQuota(g, "acct_bsky", "06", "2026-12-09", 2),
      reserveDailyQuota(g, "acct_bsky", "06", "2026-12-09", 2),
      reserveDailyQuota(g, "acct_bsky", "06", "2026-12-09", 2),
    ],
    s5.quota_reservations,
  );

  const r1 = reconcileAmbiguousTimeout(g, ok1.job_id, "remote_post_9981");
  const r2 = reconcileAmbiguousTimeout(g, ok2.job_id, "");
  assert.equal(r1.status, s5.reconcile_verified.status);
  assert.equal(r2.status, s5.reconcile_uncertain.status);

  setEmergencyStop(g, true);
  const blockedStop = scheduleOrFailClosed(g, { projectId: "open-showcase", platformId: "07", accountId: "acct_mast", approved: true, dailyLimit: 3 });
  assert.equal(blockedStop.allowed, false);
  assert.equal(blockedStop.error, s5.blocked_during_emergency_stop.error);

  setEmergencyStop(g, false);
  assert.deepEqual(generateDailyReport(g, "open-showcase", "2026-12-09"), s5.daily_report);
});
