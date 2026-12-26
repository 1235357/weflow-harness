import { ALL_CHATS, PRIVATE_CHAT, readNotes } from "./scope-view.mjs";
import { isPrivateScope } from "./engines/scope-engine.mjs";
import { checkProvenanceWrite, retrieveRbac, validateHardGuardrails } from "./engines/retrieval-engine.mjs";
import { compileContext, recordLedgerTurn, redactSensitive } from "./engines/ledger-engine.mjs";
import { pruneTools } from "./engines/mcp-pruner.mjs";
import {
  createGrowthState,
  generateDailyReport,
  reconcileAmbiguousTimeout,
  scheduleOrFailClosed,
  setEmergencyStop,
  setReadiness,
} from "./engines/growth-engine.mjs";

const STAGE_LABELS = ["Chats", "Search", "Memory", "Tools", "Send"];
const STAGE_NOTES = [
  ["blog-weflow-02-rbac-ledger", "Why permissions come first"],
  ["blog-weflow-harness", "The answer a search missed"],
  ["blog-weflow-06-durable-draft", "How a draft survives a restart"],
  ["blog-weflow-03-mcp-pruner-ast", "Which tools can an assistant see?"],
  ["blog-weflow-05-evidence-and-completion", "Why a scheduled post needs a receipt"],
];

// The URL names one view. Messages, searches and simulated actions stay in memory.
const STAGE_ROUTES = [
  ["chats", "scope", "01-decoupled-harness-topology", "Which chat can read the note?"],
  ["search", "retrieval", "02-two-way-scope-isolation-and-rbac-rag", "Who can find the cost sheet?"],
  ["memory", "ledger", "03-lossless-context-ledger-and-compaction", "What survives a long update?"],
  ["tools", "mcp", "04-mcp-readonly-and-pre-prune-gates", "Which tools can a reader use?"],
  ["send", "growth", "05-atomic-quotas-killswitch-and-honest-telemetry", "Did the post go through?"],
];

function initialStage() {
  const url = new URL(window.location.href);
  const name = url.searchParams.get("stage");
  const stage = STAGE_ROUTES.findIndex(([key, ref]) =>
    name ? key === name : url.hash === `#notebook-${ref}`
  );
  return Math.max(0, stage);
}

function rememberStage() {
  if (window.self !== window.top) return;
  const url = new URL(window.location.href);
  url.searchParams.set("stage", STAGE_ROUTES[currentStage][0]);
  url.hash = "stage-switcher";
  window.history.replaceState(window.history.state, "", url);
}

let fixtures = null;
let currentStage = initialStage();
let growthState = null;

const state = {
  scopeCaller: "",
  scopeRequested: ALL_CHATS,
  scopeProbeToken: "family",
  ragRole: "client",
  ragQuery: "Unit cost margin",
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
  const [key, ref, chapter, topic] = STAGE_ROUTES[currentStage];
  if (window.self !== window.top) {
    window.parent.postMessage({ type: "weflow-lab-stage", key }, window.location.origin);
  }
  document.title = `WeFlow Lab · ${topic}`;
  const chapterLink = document.getElementById("stage-chapter");
  chapterLink.href = `../${chapter}.html`;
  chapterLink.textContent = `Read appendix ${currentStage + 1} · ${STAGE_LABELS[currentStage]}`;
  document.getElementById("stage-reference").href = `#notebook-${ref}`;
  const prog = document.getElementById("lab-progress");
  const label = document.getElementById("progress-label");
  if (prog) {
    prog.value = String(currentStage + 1);
  }
  if (label) {
    label.textContent = `${currentStage + 1} of 5 \u00b7 ${STAGE_LABELS[currentStage]}`;
  }
  document.querySelectorAll(".stage-pill").forEach((btn) => {
    const idx = Number(btn.dataset.stage);
    btn.tabIndex = idx === currentStage ? 0 : -1;
    btn.setAttribute("aria-selected", idx === currentStage ? "true" : "false");
  });
}

function renderScopeStage(root) {
  root.innerHTML = `
    <div class="chat-switch">
      <h2>Where are you asking?</h2>
      <div class="caller-switches" role="group" aria-label="Choose a chat">
        <button type="button" id="preset-scope-enterprise">Team chat</button>
        <button type="button" id="preset-scope-private">Private chat</button>
      </div>
    </div>
    <div id="scope-summary" role="status"></div>
    <details class="inspection">
      <summary>How did WeFlow choose these notes?</summary>
      <p>The demo asks for all three sources at once. WeFlow checks which ones the caller can reach. A private caller can search only that private group. The examples above paraphrase the sample records below.</p>
      <div id="scope-output"></div>
      <div class="controls-grid controls-grid-scope">
        <div class="control-group">
          <label for="scope-caller">Caller</label>
          <select id="scope-caller">
            <option value="">Team chat</option>
            <option value="project:open-showcase">Project chat</option>
            <option value="group:private-isolated">Private chat</option>
          </select>
        </div>
        <div class="control-group">
          <label for="scope-requested">Sources to search, separated by commas</label>
          <input id="scope-requested" type="text">
        </div>
      </div>
      <button type="button" id="preset-scope-denied">Ask for private notes from the project chat</button>
      <p>Choose either chat above to restore all three sources. Use the separate check below to see which names count as private.</p>
      <div class="control-group">
        <label for="scope-probe">Check a group name</label>
        <input id="scope-probe" type="text">
        <div id="scope-name" role="status"></div>
        <button type="button" id="preset-scope-familiar">Compare “family” and “familiar”</button>
      </div>
    </details>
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
    const recall = readNotes(fixtures.scenarios.scope_matrix.corpus_documents, state.scopeCaller, state.scopeRequested);
    const teamButton = root.querySelector("#preset-scope-enterprise");
    const privateButton = root.querySelector("#preset-scope-private");
    teamButton.setAttribute("aria-pressed", String(state.scopeCaller === ""));
    privateButton.setAttribute("aria-pressed", String(state.scopeCaller === PRIVATE_CHAT));
    const actor = state.scopeCaller === PRIVATE_CHAT ? "Private chat" : state.scopeCaller ? "Project chat" : "Team chat";
    const result = recall.itemCount === 1 ? "1 note available" : `${recall.itemCount} notes available`;
    root.querySelector("#scope-summary").innerHTML = `
      <div class="sample-notes">
        ${recall.notes.map(({ source, text }) => `
          <div class="sample-note ${text ? "available" : "excluded"}">
            <strong>${esc(source)}</strong>
            <span>${text ? `“${esc(text)}”` : "Outside this search"}</span>
          </div>`).join("")}
      </div>
      <p class="scope-verdict"><strong>${actor} · ${result}.</strong>
        ${!recall.itemCount ? "None of the requested sources are available here." :
          state.scopeCaller === PRIVATE_CHAT ? "Only the household reminder is available here." :
          "The assistant leaves the private reminder out of this search."}
      </p>`;
    outEl.innerHTML = `
      <p>Allowed sources · <code>${esc(recall.effectiveScopes.join(", ") || "none")}</code></p>
      <div class="token-strip">
        ${recall.items.map((item) => `<span class="token-chip ro">${esc(item.title)}</span>`).join("")}
      </div>`;
    updateName();
  }

  function updateName() {
    const flagged = isPrivateScope(state.scopeProbeToken, new Set(fixtures.private_exact_token_sha256s), new Set(fixtures.private_prefix_sha256s));
    root.querySelector("#scope-name").textContent = flagged ? "Matches a private group name." : "No private name match.";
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
    updateName();
  });
  function switchChat(caller, requested = ALL_CHATS) {
    state.scopeCaller = caller;
    state.scopeRequested = requested;
    syncControls();
    updateOutput();
  }
  root.querySelector("#preset-scope-enterprise").addEventListener("click", () => switchChat(""));
  root.querySelector("#preset-scope-private").addEventListener("click", () => switchChat(PRIVATE_CHAT));
  root.querySelector("#preset-scope-denied").addEventListener("click", () => switchChat("project:open-showcase", PRIVATE_CHAT));
  root.querySelector("#preset-scope-familiar").addEventListener("click", () => {
    state.scopeProbeToken = state.scopeProbeToken === "family" ? "familiar" : "family";
    inpProbe.value = state.scopeProbeToken;
    updateName();
  });
}

function renderRagStage(root) {
  root.innerHTML = `
    <div class="stage-card-head">
      <h2>Who can find the cost sheet?</h2>
      <span class="stage-badge">Search</span>
    </div>
    <p class="hint">Switch roles to search four fictional records. This example runs locally without a model.</p>
    <div class="controls-grid search-controls">
      <div class="control-group">
        <label for="rag-query">Search words</label>
        <input id="rag-query" type="text">
      </div>
      <div class="control-group">
        <label for="rag-role">Search as</label>
        <select id="rag-role">
          ${["client", "welcoming", "sales", "dev"].map((r) => `<option value="${r}">${r}</option>`).join("")}
        </select>
      </div>
      <button type="button" class="primary" id="rag-switch-role">Try as sales</button>
    </div>
    <div id="rag-output" role="status" aria-atomic="true"></div>
    <div class="button-row" role="group" aria-label="Change only the search words">
      <button type="button" id="preset-rag-cost">Cost sheet</button>
      <button type="button" id="preset-rag-normal">Across topics</button>
      <button type="button" id="preset-rag-abstain">Unrelated words</button>
    </div>
    <details class="inspection">
      <summary>How does the search work?</summary>
      <p>The browser counts matching words in permitted examples. It never calls a model. The Python implementation checks up to 40 SQLite full-text matches against the permitted records before combining rankings.</p>
      <div id="rag-ranks"></div>
      <div class="control-group">
        <label class="checkbox-row" for="rag-vec-mode">
          <input id="rag-vec-mode" type="checkbox" aria-describedby="rag-threshold">
          <span>Add weak similarity scores (0.25 to 0.42)</span>
        </label>
        <p class="hint" id="rag-threshold">With similarity on, the search stops if the best similarity is below 0.64 and the best word score is below 4.5. One strong word match keeps the whole search open.</p>
      </div>
    </details>
    <details class="inspection">
      <summary>What happens to sensitive details?</summary>
      <button type="button" id="preset-rag-guard">Use a sample address and key</button>
    <div class="controls-grid">
      <div class="control-group">
        <label for="rag-guard-input">Fictional text to check</label>
        <input id="rag-guard-input" type="text">
      </div>
      <div class="control-group">
        <strong>Can an AI suggestion replace a user fact?</strong>
        <div id="rag-prov-banner" class="result-banner fail"></div>
      </div>
    </div>
      <div id="rag-guard-result"></div>
    </details>
  `;

  const selRole = root.querySelector("#rag-role");
  const inpQuery = root.querySelector("#rag-query");
  const switchRole = root.querySelector("#rag-switch-role");
  const chkVec = root.querySelector("#rag-vec-mode");
  const inpGuard = root.querySelector("#rag-guard-input");
  const provBanner = root.querySelector("#rag-prov-banner");
  const outEl = root.querySelector("#rag-output");
  const provLock = checkProvenanceWrite("user_fact", "ai_candidate");
  provBanner.textContent = provLock.allowed ? "Allowed." : "No. The original user fact stays in place.";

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

    switchRole.textContent = state.ragRole === "sales" ? "Try as client" : "Try as sales";
    const records = corpus.filter(row => row.project_id === "open-showcase");
    const accessible = records.filter(row => ret.allowed_domains.includes(row.domain));
    const weak = ret.abstain_reason.startsWith("below_calibrated_confidence");
    outEl.innerHTML = `
      <div class="result-banner ${ret.abstained ? "" : "pass"}">
        <div class="search-access">${esc(ret.caller_role)} · ${accessible.length} of ${records.length} records available</div>
        <strong>${ret.abstained ? "No eligible match · search stopped" : `${ret.hits.length} ranked ${ret.hits.length === 1 ? "record" : "records"}`}</strong>
        ${ret.abstained ? `<p>${weak ? "The scores fall below both thresholds." : "No allowed record matched those words."}</p>` : ""}
        ${ret.hits.map((h) => `<p>${esc(h.section)} · <code>${esc(h.domain)}</code>${h.bm25_score === 0 ? " · Similarity only" : ""}${ret.vector_active ? " · " + h.vec_score.toFixed(2) : ""}</p>`).join("")}
        ${ret.hits.some(h => h.bm25_score === 0) ? "<p>Some records share no search words. Their similarity scores put them in the list. Check the words before citing a record.</p>" : ""}
      </div>`;
    root.querySelector("#rag-ranks").innerHTML = `<div class="result-banner">
        <strong>Allowed sources</strong> <code>${esc(ret.allowed_domains.join(", "))}</code><br>
        <strong>Stopped early</strong> ${ret.abstained ? `YES (${esc(ret.abstain_reason)})` : "NO"} \u00b7
        <strong>Simulated model tokens</strong> ${ret.llm_tokens_burned} \u00b7
        <strong>Word match score</strong> ${ret.top_bm25_score}
      </div>`;
    root.querySelector("#rag-guard-result").innerHTML = `
      <div class="result-banner">
        <strong>Detected patterns:</strong> <code>${esc(guard.violations.join(", ") || "none")}</code><br>
        <strong>Sanitized output:</strong> <code>${esc(guard.sanitized_text)}</code>
      </div>
  `;
  }

  syncControls();
  updateOutput();

  switchRole.addEventListener("click", () => {
    state.ragRole = state.ragRole === "sales" ? "client" : "sales";
    syncControls();
    updateOutput();
  });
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
  root.querySelector("#preset-rag-cost").addEventListener("click", () => {
    state.ragQuery = "Unit cost margin";
    syncControls();
    updateOutput();
  });
  root.querySelector("#preset-rag-normal").addEventListener("click", () => {
    state.ragQuery = "Harness Decoupling Showcase Margin Internal";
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
      <h2>What happens to a long update?</h2>
      <span class="stage-badge">Memory</span>
    </div>
    <p class="hint">Turn on the long update. The assistant keeps a short reference to it. Compare the fingerprint of the opening instructions before and after the change.</p>
    <div class="controls-grid">
      <div class="control-group">
        <label for="ledger-stage">Task</label>
        <select id="ledger-stage">
          <option value="execute">execute</option>
          <option value="plan">plan</option>
        </select>
      </div>
      <div class="control-group">
        <label class="checkbox-row" for="ledger-long">
          <input id="ledger-long" type="checkbox">
          <span>Use a long update (over 2,400 characters)</span>
        </label>
      </div>
      <div class="control-group">
        <label for="ledger-channel">Conversation source</label>
        <select id="ledger-channel">
          <option value="forge_chat">forge_chat</option>
          <option value="grass_enterprise">grass_enterprise</option>
        </select>
      </div>
      <div class="control-group">
        <label for="ledger-scope">Which chat?</label>
        <select id="ledger-scope">
          <option value="project:open-showcase">project:open-showcase</option>
          <option value="family">family (private)</option>
        </select>
      </div>
    </div>
    <div class="control-group">
      <label for="ledger-redact">Sample text for the activity log</label>
      <input id="ledger-redact" type="text">
    </div>
    <div id="ledger-output" role="status"></div>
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
      ledgerVerdict = `Saved to ${rec.channel}. ${rec.rsi_eligible ? "Eligible for review." : "Excluded from review."}`;
    } catch (err) {
      ledgerOk = false;
      ledgerVerdict = `Skipped. ${err.message}`;
    }
    const redacted = redactSensitive(state.ledgerRedactInput);

    outEl.innerHTML = `
      <div class="result-banner ${ledgerOk ? "pass" : "fail"}">
        <strong>Opening fingerprint</strong> <code>${esc(compiled.prefixHash)}</code> \u00b7
        <strong>Estimated tokens</strong> ${compiled.estTokens} \u00b7
        <strong>Updates stored separately</strong> ${compiled.offloadedCount} ${compiled.offloadedArtifacts[0] ? `(${esc(compiled.offloadedArtifacts[0].scratchId)})` : ""}<br>
        <strong>Log entry</strong> ${esc(ledgerVerdict)}<br>
        <strong>Text after redaction</strong> <code>${esc(redacted)}</code>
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
      <h2>Can a reader send a message?</h2>
      <span class="stage-badge">Tools</span>
    </div>
    <p class="hint">Start with read-only access. Then remove the list of approved tools. Without that list the assistant offers no tools, even for a small request.</p>
    <div class="button-row">
      <button type="button" id="preset-mcp-ro">Read-only tools</button>
      <button type="button" id="preset-mcp-coding">Coding tools</button>
      <button type="button" id="preset-mcp-null">Remove approved list</button>
    </div>
    <div class="controls-grid">
      <div class="control-group">
        <label for="mcp-query">Request</label>
        <input id="mcp-query" type="text">
      </div>
      <div class="control-group">
        <label for="mcp-threshold">Filter above this many tools</label>
        <input id="mcp-threshold" type="number" min="1" max="50">
      </div>
      <div class="control-group">
        <label class="checkbox-row" for="mcp-ro-only">
          <input id="mcp-ro-only" type="checkbox">
          <span>Read-only access</span>
        </label>
        <label class="checkbox-row" for="mcp-ro-null">
          <input id="mcp-ro-null" type="checkbox">
          <span>Remove the read-only list</span>
        </label>
        <label class="checkbox-row" for="mcp-small-pool">
          <input id="mcp-small-pool" type="checkbox">
          <span>Start with 16 tools</span>
        </label>
      </div>
    </div>
    <div id="mcp-output" role="status"></div>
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
        <strong>Available to this assistant</strong> ${pruned.length} tools
      </div>
      <div class="token-strip">
        ${pruned.map((name) => `<span class="token-chip ${roSet.has(name) ? "ro" : ""}">${esc(name)}</span>`).join("") || '<span class="token-chip blocked">No tools available</span>'}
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
  }
}

function renderGrowthStage(root, lastAction = null) {
  ensureGrowthState();
  const focusId = root.contains(document.activeElement) ? document.activeElement.id : "";
  const currentPlat = growthState.platforms.get(state.growthPlatform);
  const report = generateDailyReport(growthState, "open-showcase", "2026-12-09");
  const actionBanner = lastAction
    ? `<div class="result-banner ${lastAction.ok ? "pass" : "fail"}">${esc(lastAction.message)}</div>`
    : `<div class="result-banner">Selected <strong>${esc(currentPlat.name)}</strong> (Tier ${esc(currentPlat.tier)}, state <code>${esc(currentPlat.readiness_state)}</code>). Each account has two slots per day.</div>`;

  root.innerHTML = `
    <div class="stage-card-head">
      <h2>Did the post go through?</h2>
      <span class="stage-badge">Send</span>
    </div>
    <p class="hint">Schedule a sample post, then simulate a timeout. The assistant needs a receipt before it can count the post as published. This demo runs locally.</p>
    <div class="controls-grid">
      <div class="control-group">
        <label for="growth-plat">Platform</label>
        <select id="growth-plat">
          ${Array.from(growthState.platforms.values()).map((p) => `<option value="${esc(p.platform_id)}" ${state.growthPlatform === p.platform_id ? "selected" : ""}>[${esc(p.platform_id)}] ${esc(p.name)} (${esc(p.readiness_state)})</option>`).join("")}
        </select>
      </div>
      <div class="control-group">
        <label for="growth-ready">Platform status</label>
        <select id="growth-ready">
          ${fixtures.readiness_states.map((st) => `<option value="${esc(st)}" ${currentPlat.readiness_state === st ? "selected" : ""}>${esc(st)}</option>`).join("")}
        </select>
      </div>
      <div class="control-group">
        <label class="checkbox-row" for="growth-approved">
          <input id="growth-approved" type="checkbox" ${state.growthApproved ? "checked" : ""}>
          <span>Owner approved</span>
        </label>
        <label class="checkbox-row" for="growth-estop">
          <input id="growth-estop" type="checkbox" ${growthState.emergencyStop ? "checked" : ""}>
          <span>Emergency stop</span>
        </label>
      </div>
    </div>
    <div class="button-row">
      <button type="button" class="primary" id="btn-growth-schedule">Schedule post (2 per day)</button>
      <button type="button" id="btn-growth-timeout">Simulate timeout</button>
      <button type="button" id="btn-growth-reset">Reset example</button>
    </div>
    <div role="status">${actionBanner}</div>
    <div class="table-scroll" role="region" aria-label="Sample publishing report" tabindex="0">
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

  if (focusId) document.getElementById(focusId)?.focus({ preventScroll: true });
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
      renderGrowthStage(root, { ok: true, message: `Scheduled ${res.job_id} on platform ${state.growthPlatform} (${res.status}).` });
    } else {
      renderGrowthStage(root, { ok: false, message: `Stopped. ${res.error}` });
    }
  });
  root.querySelector("#btn-growth-timeout").addEventListener("click", () => {
    const jid = growthState.jobs.findLast((job) => job.platform_id === state.growthPlatform && job.status === "SCHEDULED")?.job_id;
    if (!jid) {
      renderGrowthStage(root, { ok: false, message: "Schedule a post on this platform first." });
      return;
    }
    const rec = reconcileAmbiguousTimeout(growthState, jid, "");
    renderGrowthStage(root, { ok: false, message: `No receipt for ${rec.job_id}. Check the destination before trying again.` });
  });
  root.querySelector("#btn-growth-reset").addEventListener("click", () => {
    growthState = null;
    state.growthPlatform = "07";
    state.growthApproved = true;
    ensureGrowthState();
    renderGrowthStage(root, { ok: true, message: "The sample account has two slots available again." });
  });
  addReadingLink(root);
}

function renderNotebookReceipts() {
  const s = fixtures.scenarios;
  document.getElementById("nb-scope-summary").textContent =
    `The team search found ${s.scope_matrix.enterprise_default_recall.items_returned} records. A project search restricted to private notes returned ${s.scope_matrix.cross_private_denied.items_returned}.`;
  document.getElementById("nb-retrieval-summary").textContent =
    `The client asked about an unrelated topic. Search found too little evidence, so the model used ${s.rbac_retrieval.abstain_probe.llm_tokens_burned} tokens.`;
  document.getElementById("nb-ledger-summary").textContent =
    `The opening instructions kept the same fingerprint (${s.ledger_and_compiler.compile_execute_short.prefix_hash}) when the long update moved to separate storage.`;
  document.getElementById("nb-mcp-summary").textContent =
    `The assistant could use ${s.mcp_pruning.ro_empty_query.output_count} of ${s.mcp_pruning.ro_empty_query.input_count} tools in read-only mode. Removing the approved list left ${s.mcp_pruning.fail_closed_none_ro.output_count}.`;
  document.getElementById("nb-growth-summary").textContent =
    `The account reserved ${s.growth_dispatch.quota_reservations.filter(Boolean).length} slots in ${s.growth_dispatch.quota_reservations.length} attempts. A timeout left the outcome uncertain. A person would have to check before trying again.`;
  document.getElementById("nb-receipts-body").innerHTML = `
    <p class="hint">Version <code>${esc(fixtures.weflow_version)}</code> \u00b7 ${fixtures.package_counts.subpackages} subpackages, ${fixtures.package_counts.top_modules} top modules, ${fixtures.package_counts.total_py_files} .py files, ${fixtures.mcp_tools.total_count} MCP tools, ${fixtures.growth_platforms.length} Growth platforms.</p>
    <details>
      <summary>View the sample daily report</summary>
      <pre tabindex="0">${esc(JSON.stringify(s.growth_dispatch.daily_report, null, 2))}</pre>
    </details>
  `;
}

function renderCurrentStage() {
  updateProgressChrome();
  const root = document.getElementById("stage-viewport");
  if (!root || !fixtures) {
    return;
  }
  root.setAttribute("aria-labelledby", `stage-tab-${currentStage}`);
  if (currentStage === 0) renderScopeStage(root);
  else if (currentStage === 1) renderRagStage(root);
  else if (currentStage === 2) renderLedgerStage(root);
  else if (currentStage === 3) renderMcpStage(root);
  else return renderGrowthStage(root);
  addReadingLink(root);
}

function addReadingLink(root) {
  const [slug, label] = STAGE_NOTES[currentStage];
  const link = document.createElement("a");
  link.href = `https://1235357.github.io/agent-delivery-handbook/notes/${slug}.html`;
  link.target = "_top";
  link.className = "stage-reading";
  link.textContent = `${label} ↗`;
  root.append(link);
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
      statusEl.textContent = `WeFlow ${fixtures.weflow_version} · Sample data`;
    }
    const tabs = Array.from(document.querySelectorAll(".stage-pill"));
    tabs.forEach((btn, i) => {
      btn.addEventListener("keydown", (event) => {
        const next = { ArrowLeft: (i + tabs.length - 1) % tabs.length, ArrowRight: (i + 1) % tabs.length, Home: 0, End: tabs.length - 1 }[event.key];
        if (!Number.isInteger(next)) return;
        event.preventDefault();
        tabs[next].focus();
        tabs[next].click();
      });
      btn.addEventListener("click", () => {
        currentStage = Number(btn.dataset.stage) || 0;
        renderCurrentStage();
        rememberStage();
      });
    });
    renderNotebookReceipts();
    renderCurrentStage();
    // The saved examples move down when the live panel finishes loading.
    const hash = window.location.hash;
    if (hash === "#stage-switcher" && (!document.activeElement || document.activeElement === document.body)) {
      tabs[currentStage].focus({ preventScroll: true });
    }
    if (hash === "#stage-switcher" || /^#notebook-(scope|retrieval|ledger|mcp|growth|receipts)$/.test(hash)) {
      document.getElementById(hash.slice(1))?.scrollIntoView({ block: "start" });
    }
  } catch (err) {
    if (statusEl) {
      statusEl.textContent = "Sample data unavailable.";
      const panel = document.getElementById("stage-viewport");
      panel.innerHTML = '<h2>The sample could not load</h2><p>Refresh this page or <a target="_top" href="https://1235357.github.io/agent-delivery-handbook/notes/blog-weflow-harness.html">read the search example</a>.</p>';
      document.querySelectorAll(".stage-pill").forEach((btn) => { btn.disabled = true; });
      document.getElementById("computation-notebook").hidden = true;
    }
  }
}

init();
