"use strict";
// «Ascolta sempre» in the pages: the question in the web island and in the menu's news, and the sign with its off switch.
// And the voice Mingo speaks with, chosen in the menu.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { runInNewContext } = require("node:vm");
const flush = async () => { for (let i = 0; i < 20; i++) await new Promise(resolve => setImmediate(resolve)); };

class Node {
  constructor(tag = "div") {
    Object.assign(this, { tag, children: [], dataset: {}, style: {}, attributes: {}, events: {}, hidden: false, className: "", textContent: "", title: "" });
    const classes = new Set();
    this.classList = { toggle(name, on = !classes.has(name)) { on ? classes.add(name) : classes.delete(name); },
      add(name) { classes.add(name); }, remove(name) { classes.delete(name); }, contains: name => classes.has(name) };
  }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, fn) { this.events[name] = fn; }
  click() { return this.events.click({ currentTarget: this }); }
  get isConnected() { return true; }
  querySelector() { return new Node(); }
  querySelectorAll() { return []; }
  all(tag) { return this.children.filter(c => c instanceof Node).flatMap(c => [...(c.tag === tag ? [c] : []), ...c.all(tag)]); }
}

async function page(file, answers) {
  const nodes = {}, posted = [], clock = { now: 1000000 }, look = { voice: "Leo" };
  const document = { hidden: false, documentElement: { dataset: {} }, createElement: tag => new Node(tag), addEventListener() {},
    getElementById: id => (nodes[id] ??= new Node()) };
  class Clock extends Date { static now() { return clock.now; } }
  runInNewContext(readFileSync(join(__dirname, "../mingo/ui", file), "utf8"), {
    document, window: { addEventListener() {} }, location: { search: "" }, URLSearchParams, Date: Clock, MINGO_ICONS: { ear: "" },
    MingoUI: { update() {}, get: () => look, save: async patch => Object.assign(look, patch) }, mingoIcon: name => new Node("icon-" + name), setTimeout() {}, clearTimeout() {},
    requestAnimationFrame(fn) { fn(); },
    fetch: async (path, opts = {}) => {
      if (opts.method === "POST") posted.push([path, JSON.parse(opts.body)]);
      return { json: async () => answers[path] ?? {} };
    },
  });
  await flush();
  return { nodes, posted, clock };
}

test("the island asks, and only a click meant for it answers", async () => {
  const { nodes, posted, clock } = await page("island.js", { "/api/gaze": { x: 0, y: 0 }, "/api/island": {
    kind: "ask", text: "Segno in agenda: Incontro,", tail: "domani alle 17:00?", id: "a1", buttons: ["Sì", "No"], listening: "on" } });
  assert.equal(nodes["island-text"].textContent, "Segno in agenda: Incontro,");
  assert.equal(nodes["island-tail"].textContent, "domani alle 17:00?");
  assert.ok(nodes.island.classList.contains("asks") && !nodes["island-ear"].hidden);
  const [yes, no] = nodes["island-asks"].children;
  assert.deepEqual([yes.textContent, no.textContent], ["Sì", "No"]);
  posted.length = 0;
  no.click();
  assert.deepEqual(posted, []); // it came up under the mouse a moment ago
  clock.now += 1000;
  no.click();
  assert.deepEqual(posted, [["/api/island", { op: "press", id: "a1", n: 1 }]]);
  assert.equal(nodes["island-asks"].children.length, 0);
  nodes["island-ear"].click();
  assert.deepEqual(posted[1], ["/api/island", { op: "hush" }]);
});

test("the menu says that it listens, stops with a click, and «No» does not open the chat", async () => {
  const buttons = [{ label: "Sì", action: "overheard_yes", args: { id: "a1" } },
    { label: "No", action: "overheard_no", args: { id: "a1" }, quiet: true }];
  const engine = { state: "ready", download: {} };
  const { nodes, posted } = await page("menu.js", { "/api/home": { tasks: [], llm: engine, voice: engine, listening: "on",
    news: [{ ts: 1, icon: "ear", text: "Segno in agenda: Incontro, sabato 26 dicembre alle 17:00?", private: true, buttons }] } });
  assert.equal(nodes["menu-status"].textContent, "Ti ascolto, e chi è con te");
  assert.equal(nodes["menu-hush"].hidden, false);
  nodes["menu-hush"].click();
  assert.deepEqual(posted.at(-1), ["/api/island", { op: "hush" }]);
  await flush();
  const button = (label) => nodes["menu-items"].all("button").find(b => b.textContent === label || b.all("span").some(s => s.textContent === label));
  button("Novità").click();
  await flush();
  assert.ok(nodes["menu-items"].all("div").some(d => d.className === "menu-news-text open")); // the day and the hour are at the end
  posted.length = 0;
  await button("No").click();
  assert.deepEqual(posted[0], ["/api/action", { action: "overheard_no", args: { id: "a1" } }]);
  assert.ok(!posted.some(([path]) => path === "/api/bar"));
  button("Sì").click();
  assert.ok(posted.some(([path, body]) => path === "/api/bar" && body.run.action === "overheard_yes"));
});

async function personalize(voices) {
  const engine = { state: "ready", download: {} };
  const { nodes, posted } = await page("menu.js", { "/api/home": { tasks: [], news: [] }, "/api/settings": { items: [], voices },
    "/api/status": { llm: engine, voice: engine }, "/api/action": { text: "Questa è la voce di **Fabio**, brillante." } });
  const menu = nodes["menu-items"];
  const button = (label) => menu.all("button").find(b => b.textContent === label || b.all("span").some(s => s.textContent === label));
  await button("Impostazioni").click();
  button("Personalizza Mingo").click();
  return { button, posted, says: (tag, text) => menu.all(tag).some(e => e.textContent === text) };
}

test("the voice of Mingo is chosen from the menu, and heard only when asked", async () => {
  const { button, posted, says } = await personalize([{ name: "Leo", like: "allegra" }, { name: "Fabio", like: "brillante" }]);
  assert.ok(says("span", "Leo: voce allegra"));
  await button("Fabio").click();
  assert.ok(says("span", "Fabio: voce brillante"));
  const asked = () => posted.filter(([path]) => path === "/api/action").map(([, body]) => body);
  assert.deepEqual(asked(), []); // choosing is silent
  await button("Ascolta").click();
  assert.deepEqual(asked(), [{ action: "hear_voice", args: {} }]);
  assert.ok(says("p", "Questa è la voce di Fabio, brillante."));
});

test("no voices to choose where Mingo has only the one of the system", async () => {
  const { button } = await personalize([]);
  assert.ok(button("Scuro") && !button("Ascolta"));
});
