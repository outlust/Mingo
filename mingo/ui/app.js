"use strict";

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const input = $("input");
const messages = $("messages");
const home = $("home");
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const state = { busy: 0, listening: false, modal: false, lastEvent: 0 };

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

function inline(s) {
  return escapeHtml(s).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function richText(text) {
  const box = el("div", { class: "text" });
  for (const para of String(text || "").split(/\n{2,}/)) {
    const lines = para.split("\n");
    if (lines.every((l) => /^\s*[-•]\s+/.test(l))) {
      box.append(el("ul", {}, lines.map((l) => { const li = el("li"); li.innerHTML = inline(l.replace(/^\s*[-•]\s+/, "")); return li; })));
    } else if (para.trim()) {
      const p = el("p");
      p.innerHTML = lines.map(inline).join("<br>");
      box.append(p);
    }
  }
  return box;
}

// ---- window sizing, visibility, mascot ---------------------------------------

let fitTimer = null;
function fitWindow() {
  clearTimeout(fitTimer);
  fitTimer = setTimeout(() => {
    const top = document.querySelector(".bar-top").offsetHeight;
    const listen = $("listening").hidden ? 0 : $("listening").offsetHeight;
    const foot = document.querySelector(".bar-foot").offsetHeight;
    const content = $("panel-inner").offsetHeight;
    api("/api/bar", { op: "resize", height: top + listen + content + foot + 2 }).catch(() => {});
  }, 30);
}

function setBusy(delta) {
  state.busy = Math.max(0, state.busy + delta);
  const animated = (state.busy > 0 || state.listening) && !REDUCED_MOTION;
  const src = animated ? "/ui/mingo.webp" : "/ui/mingo.png";
  if (!$("mascot").src.endsWith(src)) $("mascot").src = src;
}

function hideBar() {
  api("/api/bar", { op: "hide" }).catch(() => {});
}

function scrollToEnd() {
  const panel = $("panel");
  panel.scrollTop = panel.scrollHeight;
}

// ---- rendering --------------------------------------------------------------

function button(b) {
  return el("button", {
    class: "btn " + (b.style || "ghost"),
    type: "button",
    text: b.label,
    onclick: async (ev) => {
      const node = ev.currentTarget;
      if (b.confirm && !(await confirmBox(b.confirm))) return;
      node.disabled = true;
      runAction(b.action, b.args || {});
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
  const area = el("textarea", { placeholder: "Incolla qui il tuo testo (una mail, un documento, un messaggio)…", "aria-label": "Testo da sistemare", oninput: fitWindow });
  const row = el("div", { class: "buttons" }, MODES.map(([mode, label]) =>
    el("button", {
      class: "btn " + (mode === preferred ? "primary" : "ghost"), type: "button", text: label,
      onclick: () => {
        const text = area.value.trim();
        if (!text) { area.focus(); return; }
        runAction("write", { text, mode });
      },
    })));
  setTimeout(() => area.focus(), 50);
  return el("div", { class: "editor" }, area, row);
}

function compareBlock(b) {
  const box = el("div", { class: "compare" });
  if (b.diff_html) {
    box.append(el("p", { class: "block-title", text: "Modifiche: in rosso cosa ho tolto, in verde cosa ho aggiunto" }));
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

function renderReply(data, target) {
  const node = target || el("div");
  node.className = "msg bot " + (data.kind && data.kind !== "info" ? data.kind : "");
  node.replaceChildren(richText(data.text));
  for (const block of data.blocks || []) {
    const rendered = renderBlock(block);
    if (rendered) node.append(rendered);
  }
  if (!target) messages.append(node);
  showConversation();
  fitWindow();
  setTimeout(() => showStartOf(node), 60);
  return node;
}

function showStartOf(node) {
  const anchor = node.previousElementSibling && node.previousElementSibling.classList.contains("user") ? node.previousElementSibling : node;
  const panel = $("panel");
  panel.scrollTop = Math.max(0, anchor.offsetTop - panel.offsetTop - 4);
}

function addUser(text) {
  messages.append(el("div", { class: "msg user", text }));
  showConversation();
}

function addThinking(label = "Ci penso") {
  const node = el("div", { class: "msg bot" }, el("div", { class: "thinking", text: label }));
  messages.append(node);
  showConversation();
  scrollToEnd();
  fitWindow();
  return node;
}

function showConversation() {
  const talking = messages.children.length > 0;
  home.hidden = talking;
  $("restart").hidden = !talking;
}

function restart() {
  messages.replaceChildren();
  showConversation();
  refreshHome();
  input.value = "";
  input.focus();
}

// ---- home: quick tasks, news, recent actions --------------------------------

function timeAgo(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 60) return "adesso";
  if (s < 3600) return Math.floor(s / 60) + " min fa";
  if (s < 86400) return Math.floor(s / 3600) + " ore fa";
  if (s < 172800) return "ieri";
  return new Date(ts * 1000).toLocaleDateString("it-IT");
}

async function refreshHome() {
  let data;
  try { data = await api("/api/home"); } catch { return; }
  const tasks = el("div", { class: "tasks" }, data.tasks.map((t) =>
    el("button", {
      class: "task", type: "button",
      onclick: () => {
        if (t.text.endsWith(" ")) { input.value = t.text; input.focus(); }
        else send(t.text);
      },
    }, el("span", { class: "task-icon", text: t.icon }), el("span", { text: t.label }))));

  const news = data.news.length
    ? el("ul", { class: "news" }, data.news.map((n) =>
        el("li", {},
          el("span", { class: "news-icon", text: n.icon }),
          el("div", { class: "news-main" },
            el("div", { text: n.text }),
            el("div", { class: "news-meta" }, el("span", { text: timeAgo(n.ts) }), (n.buttons || []).map(button))),
          el("button", { class: "icon-btn small", type: "button", title: "Togli", "aria-label": "Togli", text: "✕",
            onclick: async () => { await runAction("dismiss_news", { ts: n.ts }, true); refreshHome(); } }))))
    : el("p", { class: "calm", text: "Tutto tranquillo: tengo d'occhio il PC per te. 🦩" });

  const actions = data.actions.length
    ? el("ul", { class: "recent" }, data.actions.map((a) =>
        el("li", {}, el("span", { text: a.summary }),
          el("span", { class: "recent-meta" }, el("span", { text: timeAgo(a.ts) }),
            a.undoable ? el("button", { class: "btn small ghost", type: "button", text: "Annulla",
              onclick: async () => { if (await confirmBox("Rimetto tutto com'era prima?")) runAction("undo", { id: a.id }); } }) : null))))
    : null;

  home.replaceChildren(...[
    tasks,
    el("h2", { text: "Novità" }), news,
    actions ? el("h2", { text: "Ultime cose che ho fatto" }) : null, actions,
  ].filter(Boolean));
  fitWindow();
}

// ---- actions, chat, voice -----------------------------------------------------

function confirmBox(text) {
  return new Promise((resolve) => {
    state.modal = true;
    const modal = $("modal");
    $("modal-text").textContent = text;
    modal.hidden = false;
    api("/api/bar", { op: "resize", height: 260 }).catch(() => {});
    $("modal-yes").focus();
    const done = (v) => {
      modal.hidden = true;
      state.modal = false;
      $("modal-yes").onclick = $("modal-no").onclick = null;
      fitWindow();
      resolve(v);
    };
    $("modal-yes").onclick = () => done(true);
    $("modal-no").onclick = () => done(false);
  });
}

async function runAction(action, args, quiet = false) {
  if (action === "chat") return send(args.text);
  const holder = quiet ? null : addThinking();
  setBusy(+1);
  try {
    const data = await api("/api/action", { action, args });
    if (data.silent) { if (holder) holder.remove(); }
    else renderReply(data, holder || undefined);
  } catch (e) {
    if (holder) renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder);
  } finally {
    setBusy(-1);
    showConversation();
    fitWindow();
  }
}

async function send(text) {
  text = (text || "").trim();
  if (!text) return;
  input.value = "";
  addUser(text);
  const holder = addThinking();
  setBusy(+1);
  try {
    renderReply(await api("/api/chat", { text }), holder);
  } catch (e) {
    renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder);
  } finally {
    setBusy(-1);
  }
}

async function startListening() {
  if (state.listening) return;
  state.listening = true;
  $("listening").hidden = false;
  $("listening-text").textContent = "Ti ascolto… parla pure";
  $("mic").classList.add("on");
  setBusy(0);
  fitWindow();
  try {
    const res = await api("/api/voice", { op: "listen" });
    if (res.text) {
      send(res.text);
    } else if (res.error) {
      renderReply({ text: res.error, kind: res.downloading ? "info" : "warn" });
    }
  } catch (e) {
    renderReply({ text: "La voce non funziona in questo momento.", kind: "error" });
  } finally {
    state.listening = false;
    $("listening").hidden = true;
    $("mic").classList.remove("on");
    setBusy(0);
    fitWindow();
    input.focus();
  }
}

function stopListening() {
  $("listening-text").textContent = "Un attimo, sto capendo…";
  api("/api/voice", { op: "stop" }).catch(() => {});
}

// ---- status & background events -------------------------------------------

function engineLabel(s, name, size) {
  if (s.state === "download") {
    const d = s.download;
    const pct = d.total ? Math.floor((d.done / d.total) * 100) : 0;
    return `${name}: scarico ${pct}%`;
  }
  if (s.state === "missing") return `${name}: da scaricare (${size})`;
  if (s.state === "no_engine") return `${name}: non disponibile`;
  return `${name}: pronta`;
}

let statusTimer = null;
async function refreshStatus() {
  clearTimeout(statusTimer);
  let delay = 10000;
  try {
    const s = await api("/api/status");
    const parts = [engineLabel(s.llm, "IA", "~1 GB"), engineLabel(s.voice, "Voce", "~190 MB")];
    if (s.indexing) parts.push("imparo dove sono i tuoi file…");
    $("status").textContent = "🔒 Tutto sul tuo PC · " + parts.join(" · ");
    $("status").title = $("status").textContent;
    if (s.llm.state === "download" || s.voice.state === "download") delay = 2000;
  } catch (e) { delay = 4000; }
  statusTimer = setTimeout(refreshStatus, delay);
}

async function pollEvents() {
  try {
    for (const ev of await api("/api/events?after=" + state.lastEvent)) {
      state.lastEvent = Math.max(state.lastEvent, ev.id);
      if (ev.type === "download_alert") {
        renderReply({ text: "🛡️ Ho controllato un file che hai appena scaricato:", kind: ev.message.level === "pericolo" ? "error" : "warn", blocks: [ev.message] });
      }
    }
  } catch (e) { /* ignore */ }
  setTimeout(pollEvents, 3000);
}

// ---- wiring -------------------------------------------------------------------

window.mingo = {
  onShow(opts = {}) {
    input.focus();
    refreshHome();
    refreshStatus();
    if (opts.command) {
      if (opts.command.endsWith(" ")) { input.value = opts.command; input.focus(); }
      else send(opts.command);
    }
    if (opts.listen) startListening();
  },
};

$("composer").addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });
$("mic").addEventListener("click", () => (state.listening ? stopListening() : startListening()));
$("stop").addEventListener("click", stopListening);
$("close").addEventListener("click", hideBar);
$("restart").addEventListener("click", restart);

document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (state.modal) { $("modal-no").click(); return; }
  if (state.listening) { stopListening(); return; }
  hideBar();
});

window.addEventListener("blur", () => {
  setTimeout(() => {
    if (!document.hasFocus() && !state.modal && !state.listening) api("/api/bar", { op: "blur" }).catch(() => {});
  }, 150);
});

window.addEventListener("resize", fitWindow);

(function init() {
  refreshHome();
  refreshStatus();
  pollEvents();
  input.focus();
})();
