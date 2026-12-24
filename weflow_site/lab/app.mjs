import { evaluateScopeRecall, isPrivateScope } from "./engines/scope-engine.mjs";
import { checkProvenanceWrite, retrieveRbac, validateHardGuardrails } from "./engines/retrieval-engine.mjs";
import { compileContext, recordLedgerTurn, redactSensitive } from "./engines/ledger-engine.mjs";
import { pruneTools } from "./engines/mcp-pruner.mjs";
import {
  createGrowthState,
  generateDailyReport,
  reconcileAmbiguousTimeout,
  reserveDailyQuota,
  scheduleOrFailClosed,
  setEmergencyStop,
  setReadiness,
} from "./engines/growth-engine.mjs";

const STAGE_LABELS = [
  "Caller Scope",
  "SQL Pre-Filter RAG",
  "Context Ledger",
  "MCP Tool Pruner",
  "Approval Gate",
];

let fixtures = null;
let currentStage = 0;
let growthState = null;
let lastGrowthJobs = [];

const state = {
  scopeCaller: "",
  scopeRequested: "org:spartina, project:open-showcase, group:private-isolated",
  scopeProbeToken: "family",
  scopeQuery: "Harness",
  ragRole: "client",
  ragQuery: "Harness Decoupling Showcase Margin Internal",
  ragVectorMode: false,
  ragGuardInput: "Connect 127.0.0.1 using sk-test1234567890ab at /etc/secrets/token",
  ledgerChannel: "forge_chat",
  ledgerScope: "project:open-showcase",
  ledgerStage: "execute",
  ledgerLongFacts: false,
  ledgerRedactInput: "Check 127.0.0.1 with sk-test1234567890ab safely.",
  mcpQuery: "",
  mcpReadOnlyOnly: true,
  mcpUseNullReadOnly: false,
  mcpUseSmallPool: false,
  mcpThreshold: 20,
  growthPlatform: "07",
  growthApproved: true,
};

function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function updateProgressChrome() {
  const prog = document.getElementById("lab-progress");
  const label = document.getElementById("progress-label");
  if (prog) {
    prog.value = String(currentStage + 1);
  }
  if (label) {
    label.textContent = `Stage ${currentStage + 1} of 5 \u00b7 ${STAGE_LABELS[currentStage]}`;
  }
  document.querySelectorAll(".stage-pill").forEach((btn) => {
    const idx = Number(btn.dataset.stage);
    btn.setAttribute("aria-selected", idx === currentStage ? "true" : "false");
  });
}

function renderScopeStage(root) {
  root.innerHTML = `
    <div class="stage-card-head">
      <h2>01 \u00b7 Scope Isolation Matrix</h2>
      <span class="stage-badge">PowerContextEngine</span>
    </div>
    <p class="hint">Test caller isolation across enterprise scopes and personal boundaries before any retrieval index runs.</p>
    <div class="button-row">
      <button type="button" id="preset-scope-enterprise">Enterprise Caller</button>
      <button type="button" id="preset-scope-private">Isolated Private Caller</button>
      <button type="button" id="preset-scope-familiar">Contrastive: familiar vs family</button>
    </div>
    <div class="controls-grid controls-grid-scope">
      <div class="control-group">
        <label for="scope-caller">Caller Scope Identity</label>
        <select id="scope-caller">
          <option value="">"" (enterprise default)</option>
          <option value="project:open-showcase">project:open-showcase</option>
          <option value="group:private-isolated">group:private-isolated (isolated)</option>
        </select>
      </div>
      <div class="control-group">
        <label for="scope-requested">Requested Scopes (comma-separated)</label>
        <input id="scope-requested" type="text">
      </div>
      <div class="control-group">
        <label for="scope-probe">Scope Token Probe (exact vs prefix)</label>
        <input id="scope-probe" type="text">
      </div>
    </div>
    <div id="scope-output"></div>
  `;

  const selCaller = root.querySelector("#scope-caller");
  const inpRequested = root.querySelector("#scope-requested");
  const inpProbe = root.querySelector("#scope-probe");
  const outEl = root.querySelector("#scope-output");

  function syncControls() {
    selCaller.value = state.scopeCaller;
    inpRequested.value = state.scopeRequested;
    inpProbe.value = state.scopeProbeToken;
  }

  function updateOutput() {
    const s1 = fixtures.scenarios.scope_matrix;
    const reqList = state.scopeRequested.split(",").map((s) => s.trim()).filter(Boolean);
    const policyMap = {
      "org:spartina": { enterprise_access: true },
      "project:open-showcase": { enterprise_access: true },
      "group:private-isolated": { enterprise_access: false, isolated: true },
    };
    const recall = evaluateScopeRecall(s1.corpus_documents, reqList, state.scopeCaller, state.scopeQuery, policyMap);
    const exactHashes = new Set(fixtures.private_exact_token_sha256s);
    const prefixHashes = new Set(fixtures.private_prefix_sha256s);
    const tokenFlagged = isPrivateScope(state.scopeProbeToken, exactHashes, prefixHashes);

    outEl.innerHTML = `
      <div class="result-banner ${recall.isolatedExcluded || state.scopeCaller === "group:private-isolated" ? "pass" : "fail"}">
        <strong>Effective scopes:</strong> <code>${esc(recall.effectiveScopes.join(", ") || "(empty - fail-closed)")}</code><br>
        <strong>Token classification (<code>${esc(state.scopeProbeToken)}</code>):</strong> ${tokenFlagged ? "ISOLATED PRIVATE SCOPE" : "Enterprise-eligible scope"}<br>
        <strong>Documents returned:</strong> ${recall.itemCount}
      </div>
      <div class="token-strip">
        ${recall.items.map((item) => `<span class="token-chip ro">${esc(item.scope_id)}: ${esc(item.title)}</span>`).join("") || '<span class="token-chip blocked">Zero documents unlocked</span>'}
      </div>
    `;
  }

  syncControls();
  updateOutput();

  selCaller.addEventListener("change", (e) => {
    state.scopeCaller = e.target.value;
    updateOutput();
  });
  inpRequested.addEventListener("input", (e) => {
    state.scopeRequested = e.target.value;
    updateOutput();
  });
  inpProbe.addEventListener("input", (e) => {
    state.scopeProbeToken = e.target.value;
    updateOutput();
  });
  root.querySelector("#preset-scope-enterprise").addEventListener("click", () => {
    state.scopeCaller = "";
    state.scopeRequested = "org:spartina, project:open-showcase, group:private-isolated";
    state.scopeProbeToken = "family";
    syncControls();
    updateOutput();
  });
  root.querySelector("#preset-scope-private").addEventListener("click", () => {
    state.scopeCaller = "group:private-isolated";
    state.scopeRequested = "org:spartina, group:private-isolated";
    state.scopeProbeToken = "\u5bb6";
    syncControls();
    updateOutput();
  });
  root.querySelector("#preset-scope-familiar").addEventListener("click", () => {
    state.scopeProbeToken = "familiar";
    state.scopeCaller = "project:open-showcase";
    state.scopeRequested = "group:private-isolated";
    syncControls();
    updateOutput();
  });
}

function renderRagStage(root) {
  root.innerHTML = `
    <div class="stage-card-head">
      <h2>02 \u00b7 4-Tier RBAC Hybrid RAG &amp; Hard Guardrails</h2>
      <span class="stage-badge">Role filter simulation</span>
    </div>
    <p class="hint">The browser filters examples by role and estimates lexical scores from token overlap. Python intersects up to 40 SQLite full-text matches with allowed IDs before combining ranks.</p>
    <div class="button-row">
      <button type="button" id="preset-rag-normal">Multi-Domain Query</button>
      <button type="button" id="preset-rag-abstain">0-Token Abstention Probe</button>
      <button type="button" id="preset-rag-guard">Test Guardrail Redaction</button>
    </div>
    <div class="controls-grid">
      <div class="control-group">
        <label for="rag-role">Caller Role</label>
        <select id="rag-role">
          ${["client", "welcoming", "sales", "dev"].map((r) => `<option value="${r}">${r}</option>`).join("")}
        </select>
      </div>
      <div class="control-group">
        <label for="rag-query">Retrieval Query</label>
        <input id="rag-query" type="text">
      </div>
      <div class="control-group">
        <label class="checkbox-row" for="rag-vec-mode">
          <input id="rag-vec-mode" type="checkbox">
          <span>Simulate Weak Vector Floor (0.42 &lt; 0.64)</span>
        </label>
      </div>
    </div>
    <div class="controls-grid">
      <div class="control-group">
        <label for="rag-guard-input">Guardrail Scanner Input (non-real synthetic sample)</label>
        <input id="rag-guard-input" type="text">
      </div>
      <div class="control-group">
        <label>Provenance Lock (ai_candidate -&gt; user_fact)</label>
        <div id="rag-prov-banner" class="result-banner fail"></div>
      </div>
    </div>
    <div id="rag-output"></div>
  `;

  const selRole = root.querySelector("#rag-role");
  const inpQuery = root.querySelector("#rag-query");
  const chkVec = root.querySelector("#rag-vec-mode");
  const inpGuard = root.querySelector("#rag-guard-input");
  const provBanner = root.querySelector("#rag-prov-banner");
  const outEl = root.querySelector("#rag-output");
  const provLock = checkProvenanceWrite("user_fact", "ai_candidate");
  provBanner.textContent = provLock.reason;

  function syncControls() {
    selRole.value = state.ragRole;
    inpQuery.value = state.ragQuery;
    chkVec.checked = state.ragVectorMode;
    inpGuard.value = state.ragGuardInput;
  }

  function updateOutput() {
    const s2 = fixtures.scenarios.rbac_retrieval;
    const corpus = s2.corpus_documents;
    const vectors = state.ragVectorMode ? { c_1: 0.42, c_2: 0.39, c_3: 0.31, c_4: 0.25 } : null;
    const ret = retrieveRbac(corpus, state.ragQuery, {
      callerRole: state.ragRole,
      projectId: "open-showcase",
      vectors,
    });
    const guard = validateHardGuardrails(
      state.ragGuardInput,
      state.ragRole === "welcoming" ? "welcoming_showcase" : "public_client",
    );

    outEl.innerHTML = `
      <div class="result-banner ${ret.abstained ? "fail" : "pass"}">
        <strong>Allowed domains:</strong> <code>${esc(ret.allowed_domains.join(", "))}</code><br>
        <strong>Abstained:</strong> ${ret.abstained ? `YES (${esc(ret.abstain_reason)})` : "NO"} \u00b7
        <strong>LLM tokens burned:</strong> ${ret.llm_tokens_burned} \u00b7
        <strong>Lexical estimate:</strong> ${ret.top_bm25_score}
      </div>
      <div class="result-banner">
        <strong>Guardrail violations:</strong> <code>${esc(guard.violations.join(", ") || "none")}</code><br>
        <strong>Sanitized output:</strong> <code>${esc(guard.sanitized_text)}</code>
      </div>
      <div class="token-strip">
        ${ret.hits.map((h) => `<span class="token-chip ro">[${esc(h.domain)}] ${esc(h.section)}</span>`).join("") || '<span class="token-chip blocked">Zero chunks returned</span>'}
      </div>
    `;
  }

  syncControls();
  updateOutput();

  selRole.addEventListener("change", (e) => {
    state.ragRole = e.target.value;
    updateOutput();
  });
  inpQuery.addEventListener("input", (e) => {
    state.ragQuery = e.target.value;
    updateOutput();
  });
  chkVec.addEventListener("change", (e) => {
    state.ragVectorMode = e.target.checked;
    updateOutput();
  });
  inpGuard.addEventListener("input", (e) => {
    state.ragGuardInput = e.target.value;
    updateOutput();
  });
  root.querySelector("#preset-rag-normal").addEventListener("click", () => {
    state.ragQuery = "Harness Decoupling Showcase Margin Internal";
    state.ragVectorMode = false;
    syncControls();
    updateOutput();
  });
  root.querySelector("#preset-rag-abstain").addEventListener("click", () => {
    state.ragQuery = "quantumflux nonexistent secretmargin calibration";
    syncControls();
    updateOutput();
  });
  root.querySelector("#preset-rag-guard").addEventListener("click", () => {
    state.ragGuardInput = "Contact 127.0.0.1 with key sk-test1234567890ab at /etc/secrets/token";
    syncControls();
    updateOutput();
  });
}

function renderLedgerStage(root) {
  root.innerHTML = `
    <div class="stage-card-head">
      <h2>03 \u00b7 Lossless Context Ledger &amp; Prefix Stability</h2>
      <span class="stage-badge">KV-Cache Prefix Hash</span>
    </div>
    <p class="hint">Varying <code>workspace_facts</code> spills large blobs into content-addressed scratchpad pointers while keeping the 16-hex prefix hash unchanged (token estimate below is a client-side approximation without full skill-card registry headers).</p>
    <div class="controls-grid">
      <div class="control-group">
        <label for="ledger-stage">Compiler Stage</label>
        <select id="ledger-stage">
          <option value="execute">execute</option>
          <option value="plan">plan</option>
        </select>
      </div>
      <div class="control-group">
        <label class="checkbox-row" for="ledger-long">
          <input id="ledger-long" type="checkbox">
          <span>Oversized Workspace Facts (&gt;2400 chars -&gt; Scratchpad)</span>
        </label>
      </div>
      <div class="control-group">
        <label for="ledger-channel">Ledger Channel</label>
        <select id="ledger-channel">
          <option value="forge_chat">forge_chat</option>
          <option value="grass_enterprise">grass_enterprise</option>
        </select>
      </div>
      <div class="control-group">
        <label for="ledger-scope">Turn Scope</label>
        <select id="ledger-scope">
          <option value="project:open-showcase">project:open-showcase</option>
          <option value="family">family (private)</option>
        </select>
      </div>
    </div>
    <div class="control-group">
      <label for="ledger-redact">TrajectoryStore Redaction Sample</label>
      <input id="ledger-redact" type="text">
    </div>
    <div id="ledger-output"></div>
  `;

  const selStage = root.querySelector("#ledger-stage");
  const chkLong = root.querySelector("#ledger-long");
  const selChan = root.querySelector("#ledger-channel");
  const selScope = root.querySelector("#ledger-scope");
  const inpRedact = root.querySelector("#ledger-redact");
  const outEl = root.querySelector("#ledger-output");

  selStage.value = state.ledgerStage;
  chkLong.checked = state.ledgerLongFacts;
  selChan.value = state.ledgerChannel;
  selScope.value = state.ledgerScope;
  inpRedact.value = state.ledgerRedactInput;

  function updateOutput() {
    const sysRules = "Fail-closed RBAC and deterministic verification gates govern every harness action.";
    const longText = "Architecture checkpoint entry covering immutable KV prefix caching. ".repeat(60).trim();
    const compiled = compileContext({
      role: "dev",
      stage: state.ledgerStage,
      tokenBudget: 2048,
      systemRules: sysRules,
      workspaceFacts: state.ledgerLongFacts ? longText : "Repo clean, 108 baseline tests passing.",
      history: [{ role: "user", content: "Inspect context prefix." }],
    });

    let ledgerVerdict = "";
    let ledgerOk = true;
    try {
      const rec = recordLedgerTurn({
        channel: state.ledgerChannel,
        sessionId: "sess_lab",
        role: "user",
        content: state.ledgerRedactInput,
        scopeId: state.ledgerScope,
      });
      ledgerVerdict = `Recorded on ${rec.channel} with rsi_eligible=${rec.rsi_eligible}`;
    } catch (err) {
      ledgerOk = false;
      ledgerVerdict = `Rejected cleanly: ${err.message}`;
    }
    const redacted = redactSensitive(state.ledgerRedactInput);

    outEl.innerHTML = `
      <div class="result-banner ${ledgerOk ? "pass" : "fail"}">
        <strong>16-hex prefix_hash:</strong> <code>${esc(compiled.prefixHash)}</code> \u00b7
        <strong>Simulated est_tokens:</strong> ${compiled.estTokens} \u00b7
        <strong>offloaded:</strong> ${compiled.offloadedCount} ${compiled.offloadedArtifacts[0] ? `(${esc(compiled.offloadedArtifacts[0].scratchId)})` : ""}<br>
        <strong>Ledger policy:</strong> ${esc(ledgerVerdict)}<br>
        <strong>Trace redaction:</strong> <code>${esc(redacted)}</code>
      </div>
    `;
  }

  updateOutput();

  selStage.addEventListener("change", (e) => {
    state.ledgerStage = e.target.value;
    updateOutput();
  });
  chkLong.addEventListener("change", (e) => {
    state.ledgerLongFacts = e.target.checked;
    updateOutput();
  });
  selChan.addEventListener("change", (e) => {
    state.ledgerChannel = e.target.value;
    updateOutput();
  });
  selScope.addEventListener("change", (e) => {
    state.ledgerScope = e.target.value;
    updateOutput();
  });
  inpRedact.addEventListener("input", (e) => {
    state.ledgerRedactInput = e.target.value;
    updateOutput();
  });
}

function renderMcpStage(root) {
  root.innerHTML = `
    <div class="stage-card-head">
      <h2>04 \u00b7 MCP Pre-Prune Filter (${fixtures.mcp_tools.total_count} Tools)</h2>
      <span class="stage-badge">RoleToolPruner</span>
    </div>
    <p class="hint"><code>read_only_tools_only</code> executes before <code>threshold=20</code>, preserving all ${fixtures.mcp_tools.read_only_count} read-only tools even on empty queries, or failing closed to <code>[]</code> when the RO set is missing.</p>
    <div class="button-row">
      <button type="button" id="preset-mcp-ro">RO Empty Query (11)</button>
      <button type="button" id="preset-mcp-coding">Coding Query ("forge bug diff")</button>
      <button type="button" id="preset-mcp-null">RO Null Fail-Closed (0)</button>
    </div>
    <div class="controls-grid">
      <div class="control-group">
        <label for="mcp-query">User / Agent Query</label>
        <input id="mcp-query" type="text">
      </div>
      <div class="control-group">
        <label for="mcp-threshold">Threshold</label>
        <input id="mcp-threshold" type="number" min="1" max="50">
      </div>
      <div class="control-group">
        <label class="checkbox-row" for="mcp-ro-only">
          <input id="mcp-ro-only" type="checkbox">
          <span>readOnlyToolsOnly</span>
        </label>
        <label class="checkbox-row" for="mcp-ro-null">
          <input id="mcp-ro-null" type="checkbox">
          <span>Pass readOnlyTools = null (fail-closed)</span>
        </label>
        <label class="checkbox-row" for="mcp-small-pool">
          <input id="mcp-small-pool" type="checkbox">
          <span>Use 16-Tool Small Pool (&lt;= 20)</span>
        </label>
      </div>
    </div>
    <div id="mcp-output"></div>
  `;

  const inpQuery = root.querySelector("#mcp-query");
  const inpThresh = root.querySelector("#mcp-threshold");
  const chkRo = root.querySelector("#mcp-ro-only");
  const chkNull = root.querySelector("#mcp-ro-null");
  const chkSmall = root.querySelector("#mcp-small-pool");
  const outEl = root.querySelector("#mcp-output");

  function syncControls() {
    inpQuery.value = state.mcpQuery;
    inpThresh.value = String(state.mcpThreshold);
    chkRo.checked = state.mcpReadOnlyOnly;
    chkNull.checked = state.mcpUseNullReadOnly;
    chkSmall.checked = state.mcpUseSmallPool;
  }

  function updateOutput() {
    const allNames = fixtures.mcp_tools.all.map((t) => t.name);
    const roSet = new Set(fixtures.mcp_tools.read_only);
    const pool = state.mcpUseSmallPool ? fixtures.small_pruner_pool : allNames;
    const pruned = pruneTools(state.mcpQuery, pool, {
      threshold: Number(state.mcpThreshold) || 20,
      readOnlyToolsOnly: state.mcpReadOnlyOnly,
      readOnlyTools: state.mcpUseNullReadOnly ? null : fixtures.mcp_tools.read_only,
    });

    outEl.innerHTML = `
      <div class="result-banner ${pruned.length > 0 ? "pass" : "fail"}">
        <strong>Input pool:</strong> ${pool.length} tools \u00b7
        <strong>Retained after RoleToolPruner:</strong> ${pruned.length} tools
      </div>
      <div class="token-strip">
        ${pruned.map((name) => `<span class="token-chip ${roSet.has(name) ? "ro" : ""}">${esc(name)}</span>`).join("") || '<span class="token-chip blocked">[] (0 tools - fail-closed)</span>'}
      </div>
    `;
  }

  syncControls();
  updateOutput();

  inpQuery.addEventListener("input", (e) => {
    state.mcpQuery = e.target.value;
    updateOutput();
  });
  inpThresh.addEventListener("input", (e) => {
    state.mcpThreshold = Number(e.target.value) || 20;
    updateOutput();
  });
  chkRo.addEventListener("change", (e) => {
    state.mcpReadOnlyOnly = e.target.checked;
    updateOutput();
  });
  chkNull.addEventListener("change", (e) => {
    state.mcpUseNullReadOnly = e.target.checked;
    updateOutput();
  });
  chkSmall.addEventListener("change", (e) => {
    state.mcpUseSmallPool = e.target.checked;
    updateOutput();
  });
  root.querySelector("#preset-mcp-ro").addEventListener("click", () => {
    state.mcpQuery = "";
    state.mcpReadOnlyOnly = true;
    state.mcpUseNullReadOnly = false;
    state.mcpUseSmallPool = false;
    state.mcpThreshold = 20;
    syncControls();
    updateOutput();
  });
  root.querySelector("#preset-mcp-coding").addEventListener("click", () => {
    state.mcpQuery = "forge bug diff";
    state.mcpReadOnlyOnly = false;
    state.mcpUseNullReadOnly = false;
    state.mcpUseSmallPool = false;
    state.mcpThreshold = 20;
    syncControls();
    updateOutput();
  });
  root.querySelector("#preset-mcp-null").addEventListener("click", () => {
    state.mcpQuery = "wechat send";
    state.mcpReadOnlyOnly = true;
    state.mcpUseNullReadOnly = true;
    syncControls();
    updateOutput();
  });
}

function ensureGrowthState() {
  if (!growthState) {
    growthState = createGrowthState(fixtures.growth_platforms, { "07": "PRODUCTION_READY", "06": "PUBLIC_VERIFIED" });
    lastGrowthJobs = [];
  }
}

function renderGrowthStage(root, lastAction = null) {
  ensureGrowthState();
  const currentPlat = growthState.platforms.get(state.growthPlatform);
  const report = generateDailyReport(growthState, "open-showcase", "2026-12-09");
  const actionBanner = lastAction
    ? `<div class="result-banner ${lastAction.ok ? "pass" : "fail"}">${esc(lastAction.message)}</div>`
    : `<div class="result-banner">Selected <strong>${esc(currentPlat.name)}</strong> (Tier ${esc(currentPlat.tier)}, state <code>${esc(currentPlat.readiness_state)}</code>). Use the action controls below to test fail-closed scheduling, quotas, and timeout reconciliation.</div>`;

  root.innerHTML = `
    <div class="stage-card-head">
      <h2>05 \u00b7 Growth Fail-Closed Dispatch (${growthState.platforms.size} Platforms)</h2>
      <span class="stage-badge">GrowthDistributionRegistry</span>
    </div>
    <p class="hint">Scheduling requires non-halted emergency flag, <code>PRODUCTION_READY</code> readiness, owner approval, and daily quota reservation.</p>
    <div class="controls-grid">
      <div class="control-group">
        <label for="growth-plat">Platform</label>
        <select id="growth-plat">
          ${Array.from(growthState.platforms.values()).map((p) => `<option value="${esc(p.platform_id)}" ${state.growthPlatform === p.platform_id ? "selected" : ""}>[${esc(p.platform_id)}] ${esc(p.name)} (${esc(p.readiness_state)})</option>`).join("")}
        </select>
      </div>
      <div class="control-group">
        <label for="growth-ready">Set Readiness State</label>
        <select id="growth-ready">
          ${fixtures.readiness_states.map((st) => `<option value="${esc(st)}" ${currentPlat.readiness_state === st ? "selected" : ""}>${esc(st)}</option>`).join("")}
        </select>
      </div>
      <div class="control-group">
        <label class="checkbox-row" for="growth-approved">
          <input id="growth-approved" type="checkbox" ${state.growthApproved ? "checked" : ""}>
          <span>Owner Approval Granted</span>
        </label>
        <label class="checkbox-row" for="growth-estop">
          <input id="growth-estop" type="checkbox" ${growthState.emergencyStop ? "checked" : ""}>
          <span>EMERGENCY_STOP Active</span>
        </label>
      </div>
    </div>
    <div class="button-row">
      <button type="button" class="primary" id="btn-growth-schedule">Schedule Run (limit=2/day)</button>
      <button type="button" id="btn-growth-timeout">Simulate Ambiguous Timeout</button>
      <button type="button" id="btn-growth-reset">Reset Drill State</button>
    </div>
    ${actionBanner}
    <div class="table-scroll">
      <table>
        <thead>
          <tr><th>Report Window</th><th>Planned</th><th>Published</th><th>Ambiguous / Failed</th><th>Metrics</th></tr>
        </thead>
        <tbody>
          <tr>
            <td>${esc(report.report_time_cst)}</td>
            <td>${report.planned_count}</td>
            <td>${report.published_count}</td>
            <td>${report.ambiguous_or_failed_count}</td>
            <td>impressions=${esc(report.metrics.impressions)}, views=${esc(report.metrics.views)}, leads=${esc(report.metrics.leads)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  `;

  root.querySelector("#growth-plat").addEventListener("change", (e) => {
    state.growthPlatform = e.target.value;
    renderGrowthStage(root);
  });
  root.querySelector("#growth-ready").addEventListener("change", (e) => {
    setReadiness(growthState, state.growthPlatform, e.target.value);
    renderGrowthStage(root, { ok: true, message: `Updated platform ${state.growthPlatform} to ${e.target.value}` });
  });
  root.querySelector("#growth-approved").addEventListener("change", (e) => {
    state.growthApproved = e.target.checked;
    renderGrowthStage(root);
  });
  root.querySelector("#growth-estop").addEventListener("change", (e) => {
    setEmergencyStop(growthState, e.target.checked);
    renderGrowthStage(root, { ok: !e.target.checked, message: e.target.checked ? "EMERGENCY_STOP engaged." : "EMERGENCY_STOP cleared." });
  });
  root.querySelector("#btn-growth-schedule").addEventListener("click", () => {
    const res = scheduleOrFailClosed(growthState, {
      projectId: "open-showcase",
      platformId: state.growthPlatform,
      accountId: `acct_${state.growthPlatform}`,
      dayKey: "2026-12-09",
      approved: state.growthApproved,
      dailyLimit: 2,
    });
    if (res.allowed) {
      lastGrowthJobs.push(res.job_id);
      renderGrowthStage(root, { ok: true, message: `Scheduled ${res.job_id} on platform ${state.growthPlatform} (${res.status}).` });
    } else {
      renderGrowthStage(root, { ok: false, message: `Fail-closed blocked: ${res.error}` });
    }
  });
  root.querySelector("#btn-growth-timeout").addEventListener("click", () => {
    const jid = lastGrowthJobs[lastGrowthJobs.length - 1];
    if (!jid) {
      const dummyQuota = reserveDailyQuota(growthState, "acct_drill", "07", "2026-12-09", 1);
      renderGrowthStage(root, { ok: false, message: `Schedule a job first to reconcile timeout (drill quota reserved=${dummyQuota}).` });
      return;
    }
    const rec = reconcileAmbiguousTimeout(growthState, jid, "");
    renderGrowthStage(root, { ok: false, message: `${rec.job_id} flagged ${rec.status} (never retried blindly).` });
  });
  root.querySelector("#btn-growth-reset").addEventListener("click", () => {
    growthState = null;
    ensureGrowthState();
    renderGrowthStage(root, { ok: true, message: "Reset Growth drill state to verified baseline." });
  });
}

function renderNotebookReceipts() {
  const s = fixtures.scenarios;
  document.getElementById("nb-scope-summary").textContent =
    `Enterprise recall returned ${s.scope_matrix.enterprise_default_recall.items_returned} items (${s.scope_matrix.enterprise_default_recall.tokens_used} tok); cross-private returned ${s.scope_matrix.cross_private_denied.items_returned} items.`;
  document.getElementById("nb-retrieval-summary").textContent =
    `Provenance lock blocked overwrite=${s.rbac_retrieval.provenance_lock_blocked}; out-of-domain client probe burned ${s.rbac_retrieval.abstain_probe.llm_tokens_burned} LLM tokens.`;
  document.getElementById("nb-ledger-summary").textContent =
    `Prefix hash ${s.ledger_and_compiler.compile_execute_short.prefix_hash} stayed identical across short (${s.ledger_and_compiler.compile_execute_short.est_tokens} tok) and long (${s.ledger_and_compiler.compile_execute_long.offloaded_count} offloaded) runs.`;
  document.getElementById("nb-mcp-summary").textContent =
    `RO empty query kept ${s.mcp_pruning.ro_empty_query.output_count}/${s.mcp_pruning.ro_empty_query.input_count}; coding matched ${s.mcp_pruning.rw_coding_query.output_count}; null RO returned ${s.mcp_pruning.fail_closed_none_ro.output_count}.`;
  document.getElementById("nb-growth-summary").textContent =
    `Quotas ${JSON.stringify(s.growth_dispatch.quota_reservations)}; timeout no-ID -> ${s.growth_dispatch.reconcile_uncertain.status}; metrics remain N/A offline.`;
  document.getElementById("nb-receipts-body").innerHTML = `
    <p class="hint">Version <code>${esc(fixtures.weflow_version)}</code> \u00b7 ${fixtures.package_counts.subpackages} subpackages, ${fixtures.package_counts.top_modules} top modules, ${fixtures.package_counts.total_py_files} .py files, ${fixtures.mcp_tools.total_count} MCP tools, ${fixtures.growth_platforms.length} Growth platforms.</p>
    <details>
      <summary>Inspect the Python reference fixtures</summary>
      <pre>${esc(JSON.stringify(s.growth_dispatch.daily_report, null, 2))}</pre>
    </details>
  `;
}

function renderCurrentStage() {
  updateProgressChrome();
  const root = document.getElementById("stage-viewport");
  if (!root || !fixtures) {
    return;
  }
  if (currentStage === 0) renderScopeStage(root);
  else if (currentStage === 1) renderRagStage(root);
  else if (currentStage === 2) renderLedgerStage(root);
  else if (currentStage === 3) renderMcpStage(root);
  else renderGrowthStage(root);
}

async function init() {
  const statusEl = document.getElementById("fixture-status");
  try {
    const resp = await fetch("fixtures/verified-weflow-fixtures.json");
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    fixtures = await resp.json();
    if (statusEl) {
      statusEl.textContent = `Verified Python ${fixtures.weflow_version} \u00b7 ${fixtures.mcp_tools.total_count} tools \u00b7 ${fixtures.growth_platforms.length} platforms`;
    }
    document.querySelectorAll(".stage-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        currentStage = Number(btn.dataset.stage) || 0;
        renderCurrentStage();
      });
    });
    renderNotebookReceipts();
    renderCurrentStage();
  } catch (err) {
    if (statusEl) {
      statusEl.textContent = `Fixture load error: ${err.message}`;
    }
  }
}

init();
