"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { runInNewContext } = require("node:vm");
const script = readFileSync(join(__dirname, "../mingo/ui/screen-glow.js"), "utf8");

function events() {
  const listeners = new Map();
  return {
    addEventListener(type, fn) { listeners.set(type, fn); },
    removeEventListener(type, fn) { if (listeners.get(type) === fn) listeners.delete(type); },
    fire(type, event) { listeners.get(type)?.(event); },
    listeners
  };
}

function browser({ preview = false, reduce = false, origin = "http://localhost:8123" } = {}) {
  const style = new Map(), messages = [];
  const surface = { dataset: {}, style: { setProperty: (key, value) => style.set(key, value) } };
  const document = { ...events(), hidden: false, getElementById: () => surface };
  const reduced = { ...events(), matches: reduce };
  const parent = { postMessage: (...args) => messages.push(args) };
  const window = { ...events(), parent };
  runInNewContext(script, { window, document, matchMedia: () => reduced, URLSearchParams,
    location: { search: preview ? "?preview=1" : "", origin } });
  return { ui: window.MingoScreenGlow, window, parent, document, reduced, surface, style, messages, origin };
}

test("startup is dark; chat opens the glow and returning to island hides it", () => {
  const b = browser();
  assert.equal(b.ui.getState().visible, false);
  assert.equal(b.surface.dataset.active, "false");
  b.ui.setState({ widgetOpen: true });
  assert.equal(b.surface.dataset.active, "true");
  b.ui.setState({ widgetOpen: false });
  assert.equal(b.surface.dataset.active, "false");
});

test("rapid close/open and repeated open notifications leave the latest state visible", () => {
  const b = browser();
  for (const widgetOpen of [true, false, true, true, false, true]) b.ui.setState({ widgetOpen });
  assert.equal(b.ui.getState().visible, true);
  assert.equal(b.surface.dataset.active, "true");
});

test("disabling the effect overrides the open chat, independently of animation preference", () => {
  const b = browser();
  b.ui.setState({ widgetOpen: true, enabled: false });
  assert.equal(b.ui.getState().visible, false);
  b.ui.setState({ enabled: true, animations: false });
  assert.equal(b.ui.getState().visible, true);
  assert.equal(b.surface.dataset.motion, "off");
  b.ui.setState({ animations: true });
  assert.equal(b.surface.dataset.motion, "on");
});

test("system reduced motion wins at startup and when changed during use", () => {
  const b = browser({ reduce: true });
  b.ui.setState({ widgetOpen: true, animations: true });
  assert.equal(b.ui.getState().visible, true);
  assert.equal(b.surface.dataset.motion, "off");
  b.reduced.matches = false;
  b.reduced.fire("change");
  assert.equal(b.surface.dataset.motion, "on");
  b.reduced.matches = true;
  b.reduced.fire("change");
  assert.equal(b.surface.dataset.motion, "off");
});

test("hidden documents suspend the surface; a close while hidden cannot resurrect the glow", () => {
  const b = browser();
  b.ui.setState({ widgetOpen: true });
  b.document.hidden = true;
  b.document.fire("visibilitychange");
  assert.equal(b.surface.dataset.active, "false");
  b.document.hidden = false;
  b.document.fire("visibilitychange");
  assert.equal(b.surface.dataset.active, "true");
  b.document.hidden = true;
  b.document.fire("visibilitychange");
  b.ui.setState({ widgetOpen: false });
  b.document.hidden = false;
  b.document.fire("visibilitychange");
  assert.equal(b.surface.dataset.active, "false");
});

test("malformed host data cannot accidentally open the surface or inject style", () => {
  const b = browser();
  for (const value of [null, "open", [], { widgetOpen: "false", enabled: 1, cornerRadius: "1px;color:red" }]) b.ui.setState(value);
  assert.equal(b.ui.getState().visible, false);
  assert.equal(b.style.get("--glow-radius"), "0px");
  b.ui.setState({ cornerRadius: 200 });
  assert.equal(b.style.get("--glow-radius"), "80px");
  b.ui.setState({ cornerRadius: NaN });
  assert.equal(b.ui.getState().cornerRadius, 80);
  b.ui.setState({ cornerRadius: -4 });
  assert.equal(b.style.get("--glow-radius"), "0px");
  const snapshot = b.ui.getState();
  snapshot.widgetOpen = true;
  assert.equal(b.ui.getState().visible, false);
});

test("production ignores window messages; preview accepts only its same-origin parent", () => {
  const prod = browser();
  assert.equal(prod.window.listeners.has("message"), false);
  const b = browser({ preview: true });
  const data = { type: "mingo-glow-preview-state", state: { widgetOpen: true } };
  b.window.fire("message", { source: {}, origin: b.origin, data });
  b.window.fire("message", { source: b.parent, origin: "https://unrelated.example", data });
  assert.equal(b.ui.getState().visible, false);
  b.window.fire("message", { source: b.parent, origin: b.origin, data });
  assert.equal(b.ui.getState().visible, true);
});

test("offline preview supports the file origin and announces readiness", () => {
  const b = browser({ preview: true, origin: "null" });
  assert.equal(b.messages[0][0].type, "mingo-glow-preview-ready");
  assert.equal(b.messages[0][1], "*");
  b.window.fire("message", { source: b.parent, origin: "null",
    data: { type: "mingo-glow-preview-state", state: { widgetOpen: true } } });
  assert.equal(b.ui.getState().visible, true);
});

test("destroy hides the glow and removes listeners; stale commands cannot bring it back", () => {
  const b = browser({ preview: true });
  b.ui.setState({ widgetOpen: true });
  b.ui.destroy();
  b.ui.setState({ widgetOpen: true });
  assert.equal(b.surface.dataset.active, "false");
  assert.equal(b.surface.dataset.motion, "off");
  assert.equal(b.document.listeners.size + b.reduced.listeners.size + b.window.listeners.size, 0);
});
