import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { readNotes, PRIVATE_CHAT } from "../scope-view.mjs";

const source = (name) => readFileSync(new URL("../" + name, import.meta.url), "utf8");
const fixtures = JSON.parse(source("fixtures/verified-weflow-fixtures.json"));

test("Changing the caller alone reveals the expected records without a keyword filter", () => {
  const cases = fixtures.scenarios.scope_matrix;
  const docs = cases.corpus_documents;
  const team = readNotes(docs, "");
  const household = readNotes(docs, PRIVATE_CHAT);
  const denied = readNotes(docs, "project:open-showcase", PRIVATE_CHAT);
  assert.equal(team.itemCount, cases.enterprise_default_recall.items_returned);
  assert.equal(household.itemCount, cases.private_caller_isolation.items_returned);
  assert.equal(denied.itemCount, cases.cross_private_denied.items_returned);
  assert.deepEqual(team.notes.filter(n => n.text).map(n => n.source), ["Team", "Project"]);
  assert.deepEqual(household.notes.filter(n => n.text).map(n => n.source), ["Private"]);
  assert.ok(denied.notes.every(n => n.text === null));
});

// Small DOM substitute for event wiring only. Layout and keyboard behavior in
// real browsers are separate checks.
test("The five views work from sample data and preserve a reader's choices", async (t) => {
  const elements = new Map();
  const create = (id) => {
    const events = {};
    const el = {
      id, dataset: {}, attrs: {}, textContent: "", value: "",
      addEventListener(type, handler) { events[type] = handler; },
      setAttribute(name, value) { this.attrs[name] = value; },
      fire(type, key) { events[type]({ target: this, key, preventDefault() {} }); },
      click() { this.fire("click"); },
      focus() { document.activeElement = this; },
      contains(child) { return child && child.parent === this; },
      append(child) { this.last = child; },
      querySelector(sel) { return elements.get(sel.slice(1)); },
      set innerHTML(text) {
        this.markup = text;
        this.last = null;
        for (const [,name] of text.matchAll(/ id="([^"]+)"/g)) create(name).parent = this;
      },
      get innerHTML() { return this.markup; },
    };
    elements.set(id, el);
    return el;
  };
  const get = id => elements.get(id);
  const click = id => get(id).click();
  for (const [,id] of source("index.html").matchAll(/ id="([^"]+)"/g)) create(id);
  const tabs = Array.from({length: 5}, (_,i) => {
    const tab = get("stage-tab-" + i);
    tab.dataset.stage = String(i);
    return tab;
  });
  const previousWindow = globalThis.window;
  const fakeWindow = {
    location: {href: "https://example.test/lab/index.html?stage=search#stage-switcher", hash: "#stage-switcher"},
    history: { replaceState(_state, _title, url) { fakeWindow.location.href = url.href; } },
  };
  fakeWindow.self = fakeWindow.top = fakeWindow;
  globalThis.window = fakeWindow;
  get("stage-switcher").scrollIntoView = () => { fakeWindow.scrolled = true; };
  const previous = globalThis.document;
  const previousFetch = globalThis.fetch;
  t.after(() => {
    if (previous === undefined) delete globalThis.document;
    else globalThis.document = previous;
    globalThis.fetch = previousFetch;
    if (previousWindow === undefined) delete globalThis.window;
    else globalThis.window = previousWindow;
  });
  globalThis.document = {
    getElementById: get, querySelectorAll: () => tabs,
    createElement: () => create("outgoing-note"),
  };
  globalThis.fetch = async (path) => {
    assert.equal(path, "fixtures/verified-weflow-fixtures.json");
    return {ok: true, json: async () => fixtures};
  };
  await import("../app.mjs");
  await new Promise(resolve => setImmediate(resolve));
  const panel = get("stage-viewport");
  assert.equal(fakeWindow.scrolled, true);
  assert.equal(document.activeElement, tabs[1]);
  assert.equal(panel.attrs["aria-labelledby"], "stage-tab-1");
  assert.match(panel.innerHTML, /Who can find the cost sheet/);
  assert.equal(get("stage-reference").href, "#notebook-retrieval");
  const references = new Set();
  const visit = i => {
    tabs[i].click();
    assert.equal(panel.attrs["aria-labelledby"], tabs[i].id);
    assert.equal(tabs.filter(tab => tab.tabIndex === 0).length, 1);
    assert.equal(panel.last.target, "_top");
    const address = new URL(fakeWindow.location.href);
    assert.equal(address.search, "?stage=" + ["chats", "search", "memory", "tools", "send"][i]);
    assert.equal(address.hash, "#stage-switcher");
    assert.equal(get("stage-reference").href, "#notebook-" + ["scope", "retrieval", "ledger", "mcp", "growth"][i]);
    const chapter = get("stage-chapter").href.replace(".html", ".md").replace("../", "../articles/");
    assert.ok(source(chapter).includes("(lab/index.html" + address.search + address.hash + ")"));
    references.add(panel.last.href);
  };
  visit(0);
  assert.match(get("scope-summary").innerHTML, /2 notes available/);
  assert.doesNotMatch(get("scope-summary").innerHTML, /groceries/);
  click("preset-scope-private");
  assert.match(get("scope-summary").innerHTML, /groceries/);
  assert.doesNotMatch(get("scope-summary").innerHTML, /release guide/);
  click("preset-scope-denied");
  assert.match(get("scope-summary").innerHTML, /0 notes available/);
  click("preset-scope-private");
  tabs[0].fire("keydown", "ArrowRight");
  assert.equal(document.activeElement, tabs[1]);
  visit(1);
  const search = () => get("rag-output").innerHTML;
  assert.match(search(), /No eligible match/);
  assert.match(search(), /client · 1 of 4/);
  assert.doesNotMatch(search(), /Unit Cost|private_company/);
  const firstQuery = get("rag-query").value;
  click("rag-switch-role");
  assert.equal(get("rag-query").value, firstQuery);
  assert.equal(get("rag-role").value, "sales");
  assert.match(search(), /sales · 3 of 4/);
  assert.match(search(), /Unit Cost &amp; Margin Schedule/);
  assert.match(get("rag-ranks").innerHTML, /Simulated model tokens/);
  click("preset-rag-abstain");
  assert.match(search(), /No eligible match/);
  const unrelated = get("rag-query").value;
  click("rag-switch-role");
  assert.equal(get("rag-query").value, unrelated);
  assert.match(search(), /No eligible match/);
  get("rag-vec-mode").checked = true;
  get("rag-vec-mode").fire("change");
  assert.match(search(), /below both thresholds/);
  click("preset-rag-cost");
  assert.equal(get("rag-vec-mode").checked, true);
  assert.equal(get("rag-query").value, firstQuery);
  get("rag-role").value = "sales";
  get("rag-role").fire("change");
  assert.match(get("rag-output").innerHTML, /Unit Cost &amp; Margin/);
  assert.match(search(), /3 ranked records/);
  assert.match(search(), /Similarity only · 0\.42/);
  assert.match(search(), /Similarity only · 0\.39/);
  assert.match(search(), /Some records share no search words/);
  click("preset-rag-abstain");
  assert.match(search(), /below both thresholds/);
  assert.doesNotMatch(search(), /Some records share no search words/);
  click("preset-rag-cost");
  visit(2);
  get("ledger-long").checked = true;
  get("ledger-long").fire("change");
  assert.match(get("ledger-output").innerHTML, /stored separately<[/]strong> 1/);
  visit(3);
  click("preset-mcp-null");
  assert.match(get("mcp-output").innerHTML, /No tools available/);
  visit(4);
  click("btn-growth-schedule");
  get("growth-plat").value = "06";
  get("growth-plat").fire("change");
  click("btn-growth-timeout");
  assert.match(panel.innerHTML, /on this platform first/);
  get("growth-plat").value = "07";
  get("growth-plat").fire("change");
  click("btn-growth-timeout");
  assert.match(panel.innerHTML, /No receipt/);
  assert.match(panel.last.href, /blog-weflow-05-evidence-and-completion/);
  click("btn-growth-reset");
  assert.match(panel.innerHTML, /two slots available/);
  tabs[4].fire("keydown", "ArrowRight");
  assert.match(get("scope-summary").innerHTML, /groceries/);
  assert.equal(references.size, 5);
  fakeWindow.location.href = "https://example.test/lab/index.html#notebook-ledger";
  fakeWindow.location.hash = "#notebook-ledger";
  get("notebook-ledger").scrollIntoView = () => { fakeWindow.scrolled = "ledger"; };
  await import("../app.mjs?bookmark");
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(panel.attrs["aria-labelledby"], "stage-tab-2");
  assert.equal(fakeWindow.scrolled, "ledger");
  fakeWindow.location.href = "https://example.test/lab/index.html?stage=missing";
  fakeWindow.location.hash = "";
  await import("../app.mjs?fallback");
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(panel.attrs["aria-labelledby"], "stage-tab-0");
  // Only the fixed stage key crosses the embed boundary.
  const messages = [];
  fakeWindow.top = fakeWindow.parent = { postMessage: (...args) => messages.push(args) };
  fakeWindow.location.origin = "https://example.test";
  tabs[1].click();
  get("rag-query").value = "memory only";
  get("rag-query").fire("input");
  click("rag-switch-role");
  tabs[2].click();
  assert.deepEqual(messages, ["search","memory"].map(key =>
    [{type:"weflow-lab-stage", key}, "https://example.test"]));
  assert.equal(fakeWindow.location.href, "https://example.test/lab/index.html?stage=missing");
});
