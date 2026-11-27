"use strict";
// Exercise the real presentation script with controlled image decoding and animation completion.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { runInNewContext } = require("node:vm");
const script = readFileSync(join(__dirname, "../mingo/ui/appearance.js"), "utf8");
const flush = () => new Promise(resolve => setImmediate(resolve));

function browser(chat = false) {
  const animations = [], decodes = [], classes = new Set();
  const timers = new Map(), events = {};
  let timerId = 0;
  const reduced = { matches: false, addEventListener(_, callback) { this.change = callback; } };
  const logo = { setAttribute() {}, classList: {
    toggle(name, on) { on ? classes.add(name) : classes.delete(name); },
    remove(name) { classes.delete(name); }
  } };
  const img = { id: chat ? "mascot" : "menu-mascot", src: "/ui/mingo.webp", complete: true, naturalWidth: 384,
    animate(frames, options) {
      let finish, reject;
      const animation = { frames, options, cancelled: false,
        finished: new Promise((resolve, fail) => { finish = resolve; reject = fail; }),
        finish() { finish(); }, cancel() { this.cancelled = true; reject(new Error("cancelled")); } };
      animations.push(animation);
      return animation;
    }
  };
  const document = { hidden: false, documentElement: { dataset: {} },
    addEventListener(name, fn) { events[name] = fn; },
    body: { classList: { contains: () => true } },
    querySelectorAll: selector => selector === "[data-mingo-mascot]" ? [img] : [],
    getElementById: id => id === "island-logo" ? logo : null };
  const window = { dispatchEvent() {} };
  runInNewContext(script, { window, document, URLSearchParams, location: { search: "" },
    setTimeout(fn, ms) { const id = ++timerId; timers.set(id, { fn, ms }); return id; },
    clearTimeout(id) { timers.delete(id); },
    matchMedia: () => reduced, CustomEvent: class {},
    Image: class { decode() { return new Promise(resolve => decodes.push({ src: this.src, resolve })); } }
  });
  return { ui: window.MingoUI, img, animations, decodes, document, reduced, classes, timers, events };
}

test("costume loads before fading, lasts across polls, and fades back to the gaze sprite", async () => {
  const b = browser();
  b.ui.showSkin("search");
  assert.equal(b.img.src, "/ui/mingo.webp");
  assert.equal(b.animations.length, 0);
  b.decodes[0].resolve();
  await flush();
  assert.equal(b.animations[0].options.duration, 200);
  b.animations[0].finish();
  await flush();
  assert.equal(b.img.src, "/ui/skins/ricerca_file_mingo.webp");
  assert.equal(b.animations[1].options.duration, 600);
  b.animations[1].finish();
  await flush();
  b.ui.showSkin("search");
  assert.equal(b.animations.length, 2); // Polling must not keep restarting the reveal.
  b.ui.showSkin("idle");
  assert.ok(b.classes.has("has-skin"));
  b.decodes[1].resolve();
  await flush();
  b.animations[2].finish();
  await flush();
  b.animations[3].finish();
  await flush();
  assert.equal(b.img.src, "/ui/mingo.webp");
  assert.ok(!b.classes.has("has-skin"));
});

test("a slow old image cannot replace the costume of a newer action", async () => {
  const b = browser();
  b.ui.showSkin("search");
  b.ui.showSkin("security");
  b.decodes[1].resolve();
  await flush();
  b.animations[0].finish();
  await flush();
  b.animations[1].finish();
  await flush();
  b.decodes[0].resolve();
  await flush();
  assert.equal(b.img.src, "/ui/skins/sicurezza_pc_mingo.webp");
  assert.equal(b.animations.length, 2);
});

test("reduced motion cancels an in-flight fade and shows the current costume immediately", async () => {
  const b = browser();
  b.ui.showSkin("search");
  b.decodes[0].resolve();
  await flush();
  b.reduced.matches = true;
  b.reduced.change();
  await flush();
  assert.ok(b.animations[0].cancelled);
  assert.equal(b.img.src, "/ui/skins/ricerca_file_mingo.webp");
  assert.equal(b.animations.length, 1);
  b.ui.showSkin("idle");
  await flush();
  assert.equal(b.img.src, "/ui/mingo.png");
});

test("disabled animations and hidden windows switch directly without queuing fades", async () => {
  const b = browser();
  b.ui.apply({ animations: false });
  b.ui.showSkin("search");
  assert.equal(b.img.src, "/ui/skins/ricerca_file_mingo.webp");
  b.ui.apply({ animations: true });
  b.document.hidden = true;
  b.ui.showSkin("security");
  await flush();
  assert.equal(b.img.src, "/ui/skins/sicurezza_pc_mingo.webp");
  assert.equal(b.animations.length, 0);
});

test("an interrupted return to idle cannot hide a newer return animation", async () => {
  const b = browser();
  b.ui.apply({ animations: false });
  b.ui.showSkin("search");
  b.ui.apply({ animations: true });
  await flush();
  b.ui.showSkin("idle");
  b.decodes[0].resolve();
  await flush();
  b.ui.showSkin("security");
  b.ui.showSkin("idle");
  await flush();
  assert.ok(b.classes.has("has-skin"));
  b.decodes[2].resolve();
  await flush();
  b.animations[1].finish();
  await flush();
  b.animations[2].finish();
  await flush();
  assert.ok(!b.classes.has("has-skin"));
});

async function finishTransition(b, decodeIndex = b.decodes.length - 1) {
  b.decodes[decodeIndex].resolve();
  await flush();
  b.animations.at(-1).finish();
  await flush();
  b.animations.at(-1).finish();
  await flush();
}

test("opening plays one greeting in the chat only, then returns to the quiet mascot", async () => {
  const chat = browser(true), menu = browser();
  chat.ui.greet(); menu.ui.greet();
  await finishTransition(chat);
  assert.equal(chat.img.src, "/ui/mingo-explain.webp");
  assert.equal(menu.img.src, "/ui/mingo.webp");
  assert.equal(menu.animations.length, 0);
  assert.equal(chat.animations[0].options.duration, 140);
  assert.equal(chat.animations[1].options.duration, 240);
  assert.equal(chat.document.documentElement.dataset.mascotActivity, "greeting");
  const timer = [...chat.timers.values()][0];
  assert.ok(timer.ms >= 5000 && timer.ms <= 6500);
  timer.fn();
  await finishTransition(chat);
  assert.equal(chat.img.src, "/ui/mingo.webp");
  assert.equal(chat.document.documentElement.dataset.mascotActivity, "idle");
});

test("a costume wins over a gesture and completion cannot replay an old greeting", async () => {
  const b = browser(true);
  b.ui.greet();
  b.ui.setActivity("working");
  assert.equal(b.timers.size, 0);
  b.ui.showSkin("search");
  await finishTransition(b);
  // The earlier greeting finishes decoding after the costume: it must stay cancelled.
  b.decodes[0].resolve(); await flush();
  assert.equal(b.img.src, "/ui/skins/ricerca_file_mingo.webp");
  b.ui.setActivity("idle");
  assert.equal(b.img.src, "/ui/skins/ricerca_file_mingo.webp");
  b.ui.apply({ animations: false });
  b.ui.showSkin("idle");
  assert.equal(b.img.src, "/ui/mingo.png");
});

test("hidden windows and reduced motion stop the video gesture without losing activity", async () => {
  const b = browser(true);
  b.ui.setActivity("listening");
  await finishTransition(b);
  assert.equal(b.img.src, "/ui/mingo-explain.webp");
  b.document.hidden = true; b.events.visibilitychange();
  assert.equal(b.img.src, "/ui/mingo.png");
  b.document.hidden = false; b.events.visibilitychange();
  await finishTransition(b);
  assert.equal(b.img.src, "/ui/mingo-explain.webp");
  b.reduced.matches = true; b.reduced.change();
  assert.equal(b.img.src, "/ui/mingo.png");
  b.ui.greet();
  assert.equal(b.timers.size, 0);
});

test("greeting, voice and request polling share the gesture without restarting it", async () => {
  const b = browser(true);
  b.ui.greet();
  b.ui.setActivity("listening");
  b.ui.update({ skin: "idle" });
  assert.equal(b.decodes.length, 1);
  await finishTransition(b);
  b.ui.setActivity("working");
  b.ui.update({ skin: "idle" });
  assert.equal(b.decodes.length, 1);
  assert.equal(b.animations.length, 2);
  assert.equal(b.img.src, "/ui/mingo-explain.webp");
  b.ui.setActivity("idle");
  await finishTransition(b);
  assert.equal(b.img.src, "/ui/mingo.webp");
});
