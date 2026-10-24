"use strict";

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const messages = $("messages");
const input = $("input");
let lastEvent = 0;

async function api(path, body) {
  const opts = { headers: { "X-Mingo-Token": TOKEN } };
  if (body !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) if (c) node.append(c);
  return node;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function richText(text) {
  const box = el("div", { class: "text" });
  const paras = String(text || "").split(/\n{2,}/);
  for (const para of paras) {
    const lines = para.split("\n");
    if (lines.every((l) => /^\s*[-•]\s+/.test(l))) {
      const ul = el("ul");
      for (const l of lines) {
        const li = el("li");
        li.innerHTML = inline(l.replace(/^\s*[-•]\s+/, ""));
        ul.append(li);
      }
      box.append(ul);
    } else {
      const p = el("p");
      p.innerHTML = lines.map(inline).join("<br>");
      box.append(p);
    }
  }
  return box;
}

function inline(s) {
  return escapeHtml(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function scrollDown() {
  messages.scrollTop = messages.scrollHeight;
}

function addUser(text) {
  messages.append(el("div", { class: "msg user", text }));
  scrollDown();
}

function addThinking() {
  const node = el("div", { class: "msg bot busy" }, el("div", { class: "thinking", text: "Ci penso" }));
  messages.append(node);
  scrollDown();
  return node;
}

function renderReply(data, target) {
  const node = target || el("div");
  node.className = "msg bot " + (data.kind && data.kind !== "info" ? data.kind : "");
  if (data.hero) {
    node.classList.add("has-hero");
    node.replaceChildren(el("div", { class: "hero" }, mascot(), el("h1", { text: data.text })));
  } else {
    node.replaceChildren(richText(data.text));
  }
  for (const block of data.blocks || []) {
    const rendered = renderBlock(block);
    if (rendered) node.append(rendered);
  }
  if (!target) messages.append(node);
  scrollDown();
  return node;
}

function mascot() {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return el("div", { class: "stage" }, el("img", { src: reduce ? "/ui/mingo.png" : "/ui/mingo.webp", alt: "Mingo, il fenicottero" }));
}

function button(b) {
  return el("button", {
    class: "btn " + (b.style || "ghost"),
    type: "button",
    text: b.label,
    onclick: async (ev) => {
      const node = ev.currentTarget;
      if (b.confirm && !(await confirmBox(b.confirm))) return;
      node.disabled = true;
      runAction(b.action, b.args || {}, b.label);
    },
  });
}

function buttonsRow(list) {
  return el("div", { class: "buttons" }, (list || []).map(button));
}

function renderBlock(b) {
  const wrap = el("div", { class: "block" });
  if (b.title && b.type !== "verdict") wrap.append(el("p", { class: "block-title", text: b.title }));
  switch (b.type) {
    case "chips":
      wrap.append(el("div", { class: "chips" }, b.items.map((t) => el("button", { class: "chip", type: "button", text: t, onclick: () => send(t) }))));
      break;
    case "buttons":
      if (!b.buttons || !b.buttons.length) return null;
      wrap.append(buttonsRow(b.buttons));
      break;
    case "list":
      wrap.append(el("ul", { class: "list" }, b.items.map((it) =>
        el("li", { class: it.chip ? "clickable" : "", onclick: it.chip ? () => send(it.chip) : null },
          el("div", { class: "item-main" },
            el("div", { class: "item-title", text: it.title }),
            it.subtitle ? el("div", { class: "item-sub", text: it.subtitle }) : null),
          it.buttons ? el("div", { class: "item-actions" }, it.buttons.map(button)) : null))));
      break;
    case "stats":
      wrap.append(el("div", { class: "stats" }, b.items.map((s) =>
        el("div", { class: "stat " + (s.level || "") }, el("div", { class: "label", text: s.label }), el("div", { class: "value", text: s.value })))));
      break;
    case "tips":
      wrap.append(el("ul", { class: "tips" }, b.items.map((t) => el("li", { class: t.level, text: t.text }))));
      break;
    case "verdict":
      wrap.append(el("div", { class: "verdict " + b.level },
        el("h3", { text: b.title }),
        el("ul", {}, b.reasons.map((r) => el("li", { text: r }))),
        b.buttons ? buttonsRow(b.buttons) : null));
      break;
    case "editor":
      wrap.append(editorBlock(b.mode));
      break;
    case "compare":
      wrap.append(compareBlock(b));
      break;
    default:
      return null;
  }
  return wrap;
}

const MODES = [
  ["correggi", "Correggi gli errori"],
  ["chiarisci", "Cosa può essere frainteso?"],
  ["formale", "Più formale"],
  ["semplifica", "Più semplice"],
  ["riassumi", "Riassumi"],
];

function editorBlock(preferred) {
  const area = el("textarea", { placeholder: "Incolla qui il tuo testo (una mail, un documento, un messaggio)…", "aria-label": "Testo da sistemare" });
  const row = el("div", { class: "buttons" }, MODES.map(([mode, label]) =>
    el("button", {
      class: "btn " + (mode === preferred ? "primary" : "ghost"), type: "button", text: label,
      onclick: () => {
        const text = area.value.trim();
        if (!text) { area.focus(); return; }
        runAction("write", { text, mode }, label);
      },
    })));
  return el("div", { class: "editor" }, area, row);
}

function compareBlock(b) {
  const box = el("div", { class: "compare" });
  if (b.diff_html) {
    box.append(el("p", { class: "block-title", text: "Modifiche (in rosso cosa ho tolto, in verde cosa ho aggiunto)" }));
    const diff = el("div", { class: "diff" });
    diff.innerHTML = b.diff_html;
    box.append(diff);
  }
  box.append(el("p", { class: "block-title", text: b.label }));
  box.append(el("div", { class: "result", text: b.result }));
  const copy = el("button", {
    class: "btn primary", type: "button", text: "Copia il testo",
    onclick: async () => {
      try { await navigator.clipboard.writeText(b.result); copy.textContent = "Copiato ✔"; }
      catch { copy.textContent = "Seleziona e copia a mano"; }
    },
  });
  box.append(el("div", { class: "buttons" }, copy));
  return box;
}

function confirmBox(text) {
  return new Promise((resolve) => {
    const modal = $("modal");
    $("modal-text").textContent = text;
    modal.hidden = false;
    $("modal-yes").focus();
    const done = (v) => { modal.hidden = true; $("modal-yes").onclick = $("modal-no").onclick = null; resolve(v); };
    $("modal-yes").onclick = () => done(true);
    $("modal-no").onclick = () => done(false);
  });
}

async function runAction(action, args, label) {
  if (action === "chat") return send(args.text);
  const holder = addThinking();
  try {
    const data = await api("/api/action", { action, args });
    if (data.silent) { holder.remove(); }
    else renderReply(data, holder);
  } catch (e) {
    renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder);
  }
  refreshTimeline();
  refreshStatus();
}

async function send(text) {
  text = (text || "").trim();
  if (!text) return;
  addUser(text);
  const holder = addThinking();
  try {
    renderReply(await api("/api/chat", { text }), holder);
  } catch (e) {
    renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder);
  }
  refreshTimeline();
}

function timeAgo(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 60) return "adesso";
  if (s < 3600) return Math.floor(s / 60) + " min fa";
  if (s < 86400) return Math.floor(s / 3600) + " ore fa";
  return new Date(ts * 1000).toLocaleDateString("it-IT");
}

async function refreshTimeline() {
  try {
    const items = await api("/api/timeline");
    const list = $("timeline");
    if (!items.length) {
      list.replaceChildren(el("li", { class: "empty", text: "Ancora niente. Quando sposto o sistemo file, lo vedi qui." }));
      return;
    }
    list.replaceChildren(...items.map((it) => el("li", { class: it.undone ? "undone" : "" },
      el("div", { text: it.summary }),
      el("div", { class: "when" },
        el("span", { text: timeAgo(it.ts) + (it.undone ? " · annullato" : "") }),
        it.undoable ? el("button", {
          class: "btn small ghost", type: "button", text: "Annulla",
          onclick: async () => { if (await confirmBox("Rimetto tutto com'era prima?")) runAction("undo", { id: it.id }); },
        }) : null))));
  } catch (e) { /* ignore */ }
}

let statusTimer = null;
async function refreshStatus() {
  clearTimeout(statusTimer);
  let delay = 8000;
  try {
    const s = await api("/api/status");
    const dot = $("status-dot"), text = $("status-text"), prog = $("status-progress"), act = $("status-action");
    const llm = s.llm;
    prog.hidden = true; act.hidden = true; dot.className = "dot";
    if (llm.state === "download") {
      const d = llm.download;
      const pct = d.total ? Math.floor((d.done / d.total) * 100) : 0;
      text.textContent = `Scarico il cervello IA… ${pct}%`;
      prog.hidden = false; $("status-bar").style.width = pct + "%";
      dot.className = "dot busy"; delay = 1500;
    } else if (llm.state === "missing") {
      text.textContent = llm.download.error ? "Download non riuscito" : "Cervello IA non scaricato";
      act.hidden = false; act.textContent = llm.download.error ? "Riprova" : "Scarica (~1 GB)";
      dot.className = "dot warn";
    } else if (llm.state === "no_engine") {
      text.textContent = "Motore IA mancante"; dot.className = "dot warn";
    } else {
      text.textContent = s.indexing ? "Sto imparando dove sono i tuoi file…" : "Pronto · tutto sul tuo PC";
      dot.className = s.indexing ? "dot busy" : "dot ok";
      if (s.indexing) delay = 3000;
    }
  } catch (e) { delay = 4000; }
  statusTimer = setTimeout(refreshStatus, delay);
}

async function pollEvents() {
  try {
    const events = await api("/api/events?after=" + lastEvent);
    for (const ev of events) {
      lastEvent = Math.max(lastEvent, ev.id);
      if (ev.type === "download_alert") {
        renderReply({ text: "🛡️ Ho controllato un file che hai appena scaricato:", kind: ev.message.level === "pericolo" ? "error" : "warn", blocks: [ev.message] });
      }
    }
  } catch (e) { /* ignore */ }
  setTimeout(pollEvents, 3000);
}

$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value;
  input.value = "";
  autosize();
  send(text);
});
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("composer").requestSubmit(); }
});
function autosize() { input.style.height = "auto"; input.style.height = Math.min(input.scrollHeight, 180) + "px"; }
input.addEventListener("input", autosize);
$("status-action").addEventListener("click", () => runAction("download_model", {}));
$("open-vault").addEventListener("click", () => runAction("open_vault", {}));

(async function init() {
  try { renderReply(await api("/api/welcome")); }
  catch (e) { renderReply({ text: "Non riesco ad avviarmi. Chiudi Mingo e riaprilo.", kind: "error" }); }
  refreshTimeline();
  refreshStatus();
  pollEvents();
  input.focus();
})();
