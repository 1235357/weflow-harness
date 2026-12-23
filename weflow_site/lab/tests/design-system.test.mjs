import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SITE_ROOT = path.resolve(HERE, "../..");

function createMockElement(tagName, ownerDoc) {
  const attrs = new Map();
  const children = [];
  const el = {
    nodeType: 1,
    tagName: tagName.toUpperCase(),
    attrs,
    children,
    parentNode: null,
    get firstChild() {
      return children[0] || null;
    },
    get nextSibling() {
      if (!el.parentNode) return null;
      const idx = el.parentNode.children.indexOf(el);
      return idx >= 0 ? el.parentNode.children[idx + 1] || null : null;
    },
    style: {
      setProperty(k, v) {
        this[k] = v;
      },
      getPropertyValue(k) {
        return this[k] ?? "";
      },
      removeProperty(k) {
        delete this[k];
      },
    },
    textContent: "",
    innerHTML: "",
    dataset: {},
    hidden: false,
    disabled: false,
    classList: {
      _set: new Set(),
      add(...xs) {
        xs.forEach((x) => this._set.add(x));
      },
      remove(...xs) {
        xs.forEach((x) => this._set.delete(x));
      },
      toggle(x, f) {
        const next = f !== undefined ? Boolean(f) : !this._set.has(x);
        if (next) this._set.add(x);
        else this._set.delete(x);
        return next;
      },
      contains(x) {
        return this._set.has(x);
      },
    },
    setAttribute(k, v) {
      attrs.set(String(k), String(v));
      if (k === "id") {
        ownerDoc._byId.set(String(v), el);
      }
    },
    getAttribute(k) {
      return attrs.has(String(k)) ? attrs.get(String(k)) : null;
    },
    hasAttribute(k) {
      return attrs.has(String(k));
    },
    toggleAttribute(k, force) {
      const key = String(k);
      const present = attrs.has(key);
      const next = force === undefined ? !present : Boolean(force);
      if (next) {
        if (!present) attrs.set(key, "");
      } else {
        attrs.delete(key);
      }
      return next;
    },
    removeAttribute(k) {
      attrs.delete(String(k));
    },
    appendChild(child) {
      child.parentNode = el;
      children.push(child);
      return child;
    },
    insertBefore(child, ref) {
      child.parentNode = el;
      const idx = children.indexOf(ref);
      if (idx === -1) children.push(child);
      else children.splice(idx, 0, child);
      return child;
    },
    removeChild(child) {
      const idx = children.indexOf(child);
      if (idx >= 0) children.splice(idx, 1);
      child.parentNode = null;
      return child;
    },
    remove() {
      if (el.parentNode) {
        el.parentNode.removeChild(el);
      }
    },
    addEventListener() {},
    removeEventListener() {},
    matches() {
      return false;
    },
    scrollTo() {},
    setPointerCapture() {},
    releasePointerCapture() {},
    createSVGPoint() {
      return {
        x: 0,
        y: 0,
        matrixTransform() {
          return { x: 0, y: 0 };
        },
      };
    },
    getScreenCTM() {
      return { inverse: () => ({}) };
    },
    querySelector(sel) {
      if (String(sel).includes("svg")) {
        return ownerDoc.getElementById("diagram");
      }
      if (String(sel).includes("btn") || String(sel).includes("chip") || String(sel).includes("nav")) {
        return createMockElement("button", ownerDoc);
      }
      return createMockElement("div", ownerDoc);
    },
    querySelectorAll() {
      return [];
    },
    closest() {
      return null;
    },
    focus() {},
    scrollIntoView() {},
    contains() {
      return false;
    },
    getBoundingClientRect() {
      return { left: 0, top: 0, width: 960, height: 640, right: 960, bottom: 640 };
    },
    getBBox() {
      return { x: 0, y: 0, width: 960, height: 640 };
    },
    cloneNode(deep) {
      const clone = createMockElement(tagName, ownerDoc);
      for (const [k, v] of attrs.entries()) {
        clone.attrs.set(k, v);
      }
      clone.textContent = el.textContent;
      if (deep) {
        for (const ch of children) {
          clone.appendChild(ch.cloneNode(true));
        }
      }
      return clone;
    },
  };
  return el;
}

function serializeMockXml(node) {
  const attrStr = Array.from(node.attrs.entries())
    .map(([k, v]) => ` ${k}="${String(v).replaceAll("&", "&amp;").replaceAll('"', "&quot;")}"`)
    .join("");
  const inner = node.children.map(serializeMockXml).join("") + (node.textContent || "");
  return `<${node.tagName.toLowerCase()}${attrStr}>${inner}</${node.tagName.toLowerCase()}>`;
}

function extractScriptsAndJson(html) {
  const jsonBlocks = [];
  const styleBlocks = [];
  const execScripts = [];
  for (const m of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
    const attrs = m[1] || "";
    const body = m[2] || "";
    const typeMatch = attrs.match(/\btype=["']([^"']+)["']/i);
    const idMatch = attrs.match(/\bid=["']([^"']+)["']/i);
    if (typeMatch && typeMatch[1].toLowerCase() === "application/json") {
      if (idMatch) {
        jsonBlocks.push([idMatch[1], body]);
      }
      continue;
    }
    execScripts.push(body);
  }
  for (const m of html.matchAll(/<style\b([^>]*)>([\s\S]*?)<\/style>/gi)) {
    const attrs = m[1] || "";
    const idMatch = attrs.match(/\bid=["']([^"']+)["']/i);
    if (idMatch) {
      styleBlocks.push([idMatch[1], m[2] || ""]);
    }
  }
  return { jsonBlocks, styleBlocks, execScripts };
}

function runArchifyWithStubs(html) {
  const byId = new Map();
  const { jsonBlocks, styleBlocks, execScripts } = extractScriptsAndJson(html);
  const doc = {
    _byId: byId,
    documentElement: null,
    head: null,
    body: null,
    styleSheets: [
      {
        cssRules: [
          {
            type: 1,
            selectorText: '[data-theme="light"]',
            cssText: '[data-theme="light"] { --bg: #fafaf8; --text: #121417; }',
            style: { cssText: "--bg: #fafaf8; --text: #121417;" },
          },
        ],
      },
    ],
    activeElement: null,
    execCommand() {
      return true;
    },
    createElement(tag) {
      return createMockElement(tag, doc);
    },
    createElementNS(_ns, tag) {
      return createMockElement(tag, doc);
    },
    getElementById(id) {
      if (!byId.has(id)) {
        const el = createMockElement(id.includes("svg") || id === "diagram" ? "svg" : "div", doc);
        el.setAttribute("id", id);
        if (id === "diagram") {
          el.setAttribute("viewBox", "0 0 960 640");
          el.viewBox = { baseVal: { x: 0, y: 0, width: 960, height: 640 } };
        }
      }
      return byId.get(id);
    },
    querySelector(sel) {
      const s = String(sel);
      if (s === "svg" || s.endsWith("svg")) {
        return doc.getElementById("diagram");
      }
      if (s.includes("diagram-container")) {
        return doc.getElementById("diagram-container");
      }
      if (s.startsWith("#")) {
        return doc.getElementById(s.slice(1));
      }
      return createMockElement("div", doc);
    },
    querySelectorAll() {
      return [];
    },
    addEventListener() {},
  };
  for (const [id, jsonBody] of jsonBlocks) {
    const scriptEl = createMockElement("script", doc);
    scriptEl.setAttribute("id", id);
    scriptEl.textContent = jsonBody;
  }
  for (const [id, cssBody] of styleBlocks) {
    const styleEl = createMockElement("style", doc);
    styleEl.setAttribute("id", id);
    styleEl.textContent = cssBody;
  }
  doc.documentElement = createMockElement("html", doc);
  doc.documentElement.setAttribute("data-theme", "dark");
  doc.documentElement.setAttribute("data-preset", "signal-flow");
  doc.head = createMockElement("head", doc);
  doc.body = createMockElement("body", doc);
  doc.activeElement = doc.body;

  doc.getElementById("diagram");
  doc.getElementById("diagram-container");

  const timers = [];
  const win = {
    location: { search: "?theme=dark&embed=1&present=1", href: "https://example.invalid/figure.html?theme=dark&embed=1&present=1" },
    document: doc,
    URLSearchParams,
    matchMedia: () => ({ matches: true, addEventListener() {}, addListener() {} }),
    getComputedStyle: () => ({
      getPropertyValue(prop) {
        if (prop === "--bg") return "#fafaf8";
        if (prop === "--text") return "#121417";
        return "#fdfdfb";
      },
    }),
    requestAnimationFrame() {
      return 0;
    },
    cancelAnimationFrame() {},
    addEventListener() {},
    removeEventListener() {},
    history: { replaceState() {} },
    performance: { now: () => 0 },
    CSS: { escape: (s) => String(s) },
    navigator: { clipboard: { writeText: async () => {} } },
    ResizeObserver: class {
      observe() {}
      disconnect() {}
    },
    XMLSerializer: class {
      serializeToString(node) {
        return serializeMockXml(node);
      }
    },
  };
  win.window = win;
  win.self = win;
  win.top = win;
  win.globalThis = win;

  const context = vm.createContext({
    ...win,
    console,
    setTimeout(fn, ms) {
      const id = setTimeout(fn, ms);
      timers.push(id);
      return id;
    },
    clearTimeout,
    URL,
    Blob,
    Promise,
    HTMLElement: class {},
    SVGElement: class {},
  });
  context.window = context;
  context.self = context;
  context.top = context;
  context.globalThis = context;

  try {
    assert.ok(execScripts.length >= 2, "Archify HTML should have first-paint and viewer runtime scripts");
    for (const code of execScripts) {
      vm.runInContext(code, context);
    }
    return { doc, win: context };
  } finally {
    timers.forEach((id) => clearTimeout(id));
  }
}

test("Static site and Lab CSS enforce Sunlit Paper 2.0 tokens, typography, >=16px text, >=44px targets, <=38px mobile inset, and Emil craft", () => {
  const siteCss = fs.readFileSync(path.join(SITE_ROOT, "style.css"), "utf8");
  const labCss = fs.readFileSync(path.join(SITE_ROOT, "lab/lab.css"), "utf8");
  const labHtml = fs.readFileSync(path.join(SITE_ROOT, "lab/index.html"), "utf8");
  const labPres = fs.readFileSync(path.join(SITE_ROOT, "lab/lab-presentation.js"), "utf8");

  for (const css of [siteCss, labCss]) {
    assert.match(css, /color-scheme:\s*light/);
    assert.match(css, /--paper:\s*#fafaf8/);
    assert.match(css, /--panel:\s*#fdfdfb/);
    assert.match(css, /--surface:\s*#f3f3ef/);
    assert.match(css, /--ink:\s*#121417/);
    assert.match(css, /--accent:\s*#002fa7/);
    assert.match(css, /--line:\s*#d5d5ce/);
    assert.match(css, /--ease-out:\s*cubic-bezier\(0\.23,\s*1,\s*0\.32,\s*1\)/);
    assert.match(css, /min-height:\s*44px/);
    assert.match(css, /scale\(0\.97\)/);
    assert.match(css, /@media\s*\(hover:\s*hover\)\s*and\s*\(pointer:\s*fine\)/);
    assert.match(css, /@media\s*\(prefers-reduced-motion:\s*reduce\)/);
    assert.match(css, /newsreader-normal\.woff2/);
    assert.match(css, /AtkinsonHyperlegibleNext-Variable\.woff2/);
    assert.match(css, /AtkinsonHyperlegibleMono-Variable\.woff2/);
    assert.match(css, /Manrope-Variable\.ttf/);
    assert.match(css, /font-display:\s*swap/);
    assert.equal(/transition\s*:\s*all\b/i.test(css), false, "Disallow transition: all");
  }

  assert.match(siteCss, /@media\s*\(max-width:\s*560px\)/);
  assert.match(siteCss, /padding-left:\s*8px/);
  assert.match(siteCss, /\.article-body\s*\{\s*padding:\s*14px 0;\s*border-left:\s*0;\s*border-right:\s*0;/);
  assert.match(siteCss, /\.architecture-figure\s*\{\s*padding:\s*10px;/);
  assert.match(siteCss, /\.visual-flow\s*\{\s*padding:\s*0;/);
  assert.match(siteCss, /\.flow-panel\s*\{\s*border:\s*0;/);

  assert.match(labHtml, /<meta name="color-scheme" content="light">/);
  assert.match(labHtml, /<meta name="theme-color" content="#fafaf8">/);
  assert.match(labHtml, /https:\/\/1235357\.github\.io\//);
  assert.match(labHtml, /https:\/\/1235357\.github\.io\/projects\/weflow-harness\.html/);
  assert.match(labHtml, /<head>[\s\S]*?<script src="lab-presentation\.js"><\/script>[\s\S]*?<\/head>/);
  assert.match(labPres, /embedded-lab/);
});

test("Archify HTML explorers stay Sunlit Paper 2.0 light with ecosystem bar under ?theme=dark&embed=1&present=1, toggle(), and _testSerializeSvg", () => {
  for (const fname of ["weflow-architecture.archify.html", "growth-dispatch.archify.html"]) {
    const html = fs.readFileSync(path.join(SITE_ROOT, "figures", fname), "utf8");
    assert.match(html, /<meta name="color-scheme" content="light">/);
    assert.match(html, /<meta name="theme-color" content="#fafaf8">/);
    assert.match(html, /id="site-light-policy"/);
    assert.match(html, /class="sp-ecosystem-bar"/);
    assert.match(html, /https:\/\/1235357\.github\.io\//);
    assert.equal(html.includes("@media (prefers-color-scheme: light)"), false);

    const { doc, win } = runArchifyWithStubs(html);
    assert.equal(doc.documentElement.getAttribute("data-theme"), "light");
    assert.equal(doc.documentElement.getAttribute("data-embed"), "true");
    assert.equal(doc.documentElement.getAttribute("data-present"), "true");

    const afterToggle = win.Archify.theme.toggle();
    assert.equal(afterToggle, "light");
    assert.equal(doc.documentElement.getAttribute("data-theme"), "light");

    const serialized = win.Archify._testSerializeSvg(1, { theme: "dark", autoTheme: true });
    const exportedSvg = serialized.svgString;
    assert.match(exportedSvg, /#fafaf8/);
    assert.match(exportedSvg, /data-theme="light"/);
    assert.equal(exportedSvg.includes("prefers-color-scheme: dark"), false);
  }
});
