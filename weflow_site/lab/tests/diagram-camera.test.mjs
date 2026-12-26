import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

// Exercise the shipped camera with synthetic dimensions. This checks its
// coordinates and event handlers, not CSS layout or native touch gestures.
function mockElements() {
  const elements = new Map();
  function get(selector) {
    if (!elements.has(selector)) elements.set(selector, {
      attrs: {}, events: {}, style: { removeProperty() {}, setProperty() {} },
      childNodes: [],
      appendChild(child) { this.childNodes.push(child); },
      get textContent() { return this.text || ""; },
      set textContent(text) { this.text = text; this.childNodes = []; },
      classList: { toggle() {}, remove() {}, add() {} },
      addEventListener(name, fn) { this.events[name] = fn; },
      setAttribute(name, value) { this.attrs[name] = value; },
      getAttribute(name) { return this.attrs[name] ?? null; },
      hasAttribute(name) { return name in this.attrs; },
      removeAttribute(name) { delete this.attrs[name]; },
      toggleAttribute(name, on) { if (on) this.attrs[name] = ""; else delete this.attrs[name]; },
      querySelector: get,
    });
    return elements.get(selector);
  }
  return get;
}

function camera(html, width) {
  const get = mockElements();
  const [, w, h] = html.match(/<svg viewBox="0 0 (\d+) (\d+)"/);
  const svg = get("svg");
  svg.viewBox = { baseVal: { x: 0, y: 0, width: Number(w), height: Number(h) } };
  svg.clientWidth = width - 50;
  svg.clientHeight = svg.clientWidth * h / w;
  const window = get("window");
  window.innerWidth = width;
  const Archify = {};
  const script = html.match(/Archify\.view = \(function \(\) \{[^]*?\n    \}\)\(\);/)[0];
  runInNewContext(script, {
    Archify, window, document: get("document"), viewerText: key => key,
    requestAnimationFrame: fn => fn(), setTimeout: fn => fn(),
  });
  return { get, svg, window, view: Archify.view };
}

// Use the actual node IDs, labels, directed edges and English messages from
// the file. Only the DOM, drawing and timers are substituted.
function routePicker(html) {
  const get = mockElements();
  const create = () => get(Symbol());
  const svg = get(":scope > svg");
  const path = get("route-probe-path");
  const read = pattern => Array.from(html.matchAll(pattern), ([tag]) => {
    const element = create();
    for (const [, key, value] of tag.matchAll(/(data-[\w-]+)="([^"]*)"/g)) element.setAttribute(key, value);
    element.querySelectorAll = () => [];
    return element;
  });
  const nodes = read(/<g [^>]*data-node-id="[^"]+"[^>]*>/g);
  const edges = read(/<[^>]+data-edge-from="[^"]+"[^>]+data-edge-to="[^"]+"[^>]*>/g);
  svg.querySelectorAll = selector => ({
    "[data-node-id]": nodes, "[data-edge-from][data-edge-to]": edges,
  })[selector] || [];
  svg.insertBefore = () => {};
  path.querySelectorAll = () => path.childNodes.filter(el => el.hasAttribute("data-route-journey-index"));
  const document = { documentElement: get("html"), querySelector: get, getElementById: get,
    createElement: create, createElementNS: create };
  const window = get("window");
  window.setTimeout = () => {};
  const Archify = {};
  const archifyI18nData = JSON.parse(html.match(/id="archify-i18n-data"[^>]*>(.*?)<\/script>/)[1]);
  const translate = html.slice(html.indexOf("function viewerText("), html.indexOf("function viewerKindLabel("));
  const probe = html.match(/Archify\.routeProbe = \(function \(\) \{[^]*?\n    \}\)\(\);/)[0];
  runInNewContext(translate + probe, { Archify, window, document, archifyI18nData, requestAnimationFrame() {} });
  return { get, path, route: Archify.routeProbe };
}

for (const stem of ["growth-dispatch", "weflow-architecture"]) {
  const html = readFileSync(new URL("../../figures/" + stem + ".archify.html", import.meta.url), "utf8");
  test(stem + " route picker keeps both endpoint labels and exposes the active step", () => {
    const { get, path, route } = routePicker(html);
    const cases = stem === "growth-dispatch"
      ? [["documented", "daily_report"], ["owner_approval", "ambiguous"], ["owner_approval", "daily_report"],
         ["scheduled", "ambiguous"], ["scheduled", "published"]]
      : [["edge_heartbeat", "egm_gate"], ["mcp_server", "tool_pruner"]];
    for (const [start, end] of cases) {
      get("btn-route-probe").events.click();
      assert.equal(get("route-probe-title").textContent, "Where does the path start?");
      assert.ok(route.finderContext().allowedIds.includes(start));
      assert.equal(route.choose(start), true);
      if (start === "owner_approval") {
        assert.equal(route.finderContext().allowedIds.length, 5);
        assert.equal(get("route-probe-title").textContent, "Where can you go from Owner Approval Gate?");
      }
      assert.ok(!route.finderContext().allowedIds.includes(start));
      assert.ok(route.finderContext().allowedIds.includes(end));
      assert.equal(get("route-probe-find").textContent, "Find target");
      assert.equal(route.choose(end), true);
      const buttons = path.querySelectorAll();
      assert.equal(buttons[0].attrs["data-route-node-id"], start);
      assert.equal(buttons.at(-1).attrs["data-route-node-id"], end);
      assert.equal(get("route-probe-title").textContent, buttons[0].textContent + " to " + buttons.at(-1).textContent);
      assert.equal(get("route-probe-copy").hidden, false);
      assert.equal(get("route-probe-find").hidden, true);
      for (const index of [0, buttons.length - 1]) {
        assert.equal(route.selectJourneyIndex(index), true);
        assert.ok(get("route-probe-status").textContent.endsWith(buttons[index].textContent));
        assert.equal(buttons[index].attrs["aria-current"], "step");
      }
      route.clear();
      assert.equal(route.result(), null);
      assert.equal(get("route-probe").hidden, true);
    }
  });
  test(stem + " zoom, pan, fit and resize use one camera", () => {
    for (const width of [320, 375, 390, 720, 721, 1280]) {
      const { get, svg, window, view } = camera(html, width);
      const plus = get('[data-view="in"]');
      const minus = get('[data-view="out"]');
      const reset = get('[data-view="reset"]');
      reset.setAttribute("data-view", "reset");
      const box = svg.viewBox.baseVal;
      assert.equal(view.logicalViewport().width, box.width);
      assert.ok(minus.disabled);
      plus.events.click();
      assert.equal(view.state().scale, 1.25);
      assert.match(reset.attrs["aria-label"], /125%/);
      const drag = get(".diagram-container").events;
      const start = { button: 0, pointerId: 1, clientX: 0, clientY: 0, target: { closest: () => null } };
      drag.pointerdown(start);
      drag.pointermove({ ...start, clientX: -20, clientY: -10 });
      drag.pointerup(start);
      assert.ok(view.state().x < -svg.clientWidth / 8 && view.state().y < -svg.clientHeight / 8);
      minus.events.click();
      assert.equal(view.state().scale, 1);
      assert.equal(view.state().x, 0);
      assert.equal(view.state().y, 0);
      for (let i = 0; i < 16; i++) view.zoomIn();
      assert.equal(view.state().scale, width <= 720 ? 6 : 3);
      assert.ok(plus.disabled);
      const pan = key => get(".diagram-nav").events.keydown({ target: reset, key, preventDefault() {} });
      for (let i = 0; i < 30; i++) pan("ArrowRight");
      const right = view.logicalViewport();
      assert.ok(Math.abs(right.x + right.width - box.width) < 1e-6);
      view.centerAt(box.width / 2, box.height / 2);
      assert.equal(view.state().scale, width <= 720 ? 6 : 3);
      for (let i = 0; i < 30; i++) pan("ArrowLeft");
      assert.equal(view.logicalViewport().x, 0);
      window.innerWidth = 1280;
      window.events.resize();
      assert.equal(view.state().scale, 3);
      reset.events.click();
      assert.equal(view.logicalViewport().width, box.width);
      assert.equal(view.state().x, 0);
      assert.equal(view.state().y, 0);
      assert.equal(get("[data-view-percent]").textContent, "100%");
      assert.equal(plus.disabled, false);
    }
  });
}
