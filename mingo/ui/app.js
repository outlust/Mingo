"use strict";

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const input = $("input");
const chat = $("view-chat");
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const state = { busy: 0, listening: false, modal: false, lastEvent: 0, view: "home", speak: false };

async function api(path, body) {
  const opts = { headers: { "X-Mingo-Token": TOKEN } };
  if (body !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  if (!res.ok && res.status !== 500) throw new Error("HTTP " + res.status);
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

const ICON_X = '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg>';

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

// ---- window size, views, mascot ------------------------------------------------

let fitTimer = null;
function fitWindow() {
  clearTimeout(fitTimer);
  fitTimer = setTimeout(() => {
    const scroll = $("scroll");
    const wanted = window.innerHeight - scroll.clientHeight + $("scroll-inner").offsetHeight;
    api("/api/bar", { op: "resize", height: Math.ceil(wanted) }).catch(() => {});
  }, 30);
}

function setView(view) {
  state.view = view;
  for (const v of ["home", "chat", "settings"]) $("view-" + v).hidden = v !== view;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.view === view));
  if (view === "home") refreshHome();
  if (view === "settings") refreshSettings();
  if (view === "chat" && !chat.children.length) showEmptyChat();
  fitWindow();
}

function setBusy(delta) {
  state.busy = Math.max(0, state.busy + delta);
  $("avatar").classList.toggle("busy", state.busy > 0 || state.listening);
}

function hideBar() {
  api("/api/bar", { op: "hide" }).catch(() => {});
}

function scrollToEnd() {
  $("scroll").scrollTop = $("scroll").scrollHeight;
}

// ---- rendering blocks ------------------------------------------------------------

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
          it.icon ? el("span", { class: "tile small" }, mingoIcon(it.icon)) : null,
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
    case "changes":
      wrap.append(el("div", { class: "compare changes" }, b.items.map((h) => {
        const d = el("div", { class: "diff" });
        d.innerHTML = h;
        return d;
      })));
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
  const area = el("textarea", { placeholder: "Incolla qui il tuo testo…", "aria-label": "Testo da sistemare", oninput: fitWindow });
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
    box.append(el("p", { class: "block-title", text: "Modifiche" }));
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

// ---- chat ------------------------------------------------------------------------

function showEmptyChat() {
  chat.replaceChildren(el("div", { class: "empty-chat", "data-empty": "1" },
    el("p", { class: "hello", text: "Ciao! Scrivimi o premi 🎤 e parla." }),
    el("div", { class: "chips" }, ["Il PC è lento", "Trovami la bolletta", "Libera spazio", "È sicuro questo sito?"].map((t) =>
      el("button", { class: "chip", type: "button", text: t, onclick: () => (t.endsWith("?") ? prefill("È sicuro ") : send(t)) })))));
}

function clearEmpty() {
  const empty = chat.querySelector("[data-empty]");
  if (empty) empty.remove();
}

function prefill(text) {
  input.value = text;
  input.focus();
}

function addUser(text) {
  clearEmpty();
  chat.append(el("div", { class: "msg user", text }));
}

function addTyping() {
  clearEmpty();
  const node = el("div", { class: "msg bot" }, el("span", { class: "typing", "aria-label": "Mingo sta pensando" }, el("i"), el("i"), el("i")));
  chat.append(node);
  scrollToEnd();
  fitWindow();
  return node;
}

function renderReply(data, target, speak = true) {
  if (state.view !== "chat") setView("chat");
  clearEmpty();
  const node = target || el("div");
  node.className = "msg bot " + (data.kind && data.kind !== "info" ? data.kind : "");
  node.replaceChildren(richText(data.text));
  for (const block of data.blocks || []) {
    const rendered = renderBlock(block);
    if (rendered) node.append(rendered);
  }
  if (!target) chat.append(node);
  fitWindow();
  setTimeout(() => showStartOf(node), 60);
  if (speak && state.speak && data.text) api("/api/speak", { text: data.text }).catch(() => {});
  return node;
}

function showStartOf(node) {
  const prev = node.previousElementSibling;
  const anchor = prev && prev.classList.contains("user") ? prev : node;
  const scroll = $("scroll");
  scroll.scrollTop = Math.max(0, anchor.offsetTop - scroll.offsetTop - 4);
}

function newChat() {
  chat.replaceChildren();
  setView("chat");
  input.value = "";
  input.focus();
}

// ---- home ------------------------------------------------------------------------

function timeAgo(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 60) return "adesso";
  if (s < 3600) return Math.floor(s / 60) + " min fa";
  if (s < 86400) return Math.floor(s / 3600) + " ore fa";
  if (s < 172800) return "ieri";
  return new Date(ts * 1000).toLocaleDateString("it-IT");
}

function xButton(title, onclick) {
  const b = el("button", { class: "x", type: "button", title, "aria-label": title, onclick });
  b.innerHTML = ICON_X;
  return b;
}

// The home is a command list (like Windows search): typing filters it, arrows + Enter run an action.
const palette = { data: null, shown: [], index: -1 };

function fold(s) {
  return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
}

function runTask(t) {
  if (t.text.endsWith(" ")) prefill(t.text);
  else send(t.text);
}

async function refreshHome() {
  try { palette.data = await api("/api/home"); } catch { return; }
  renderHome();
}

function renderHome() {
  const data = palette.data;
  if (!data) return;
  const words = fold(input.value).split(/\s+/).filter(Boolean);
  palette.shown = data.tasks.filter((t) => words.every((w) => fold(t.label + " " + t.hint).includes(w)));
  if (palette.index >= palette.shown.length) palette.index = palette.shown.length - 1;

  const rows = palette.shown.map((t, i) =>
    el("button", {
      class: "cmd" + (i === palette.index ? " sel" : ""), type: "button",
      onclick: () => runTask(t), onmouseenter: () => { palette.index = i; markSelected(); },
    },
      el("span", { class: "tile" }, mingoIcon(t.icon)),
      el("span", { class: "cmd-main" }, el("span", { class: "cmd-label", text: t.label }), el("span", { class: "cmd-hint", text: t.hint })),
      mingoIcon("arrow", "cmd-go")));

  const typed = input.value.trim();
  const list = rows.length
    ? el("div", { class: "cmds" }, rows)
    : el("p", { class: "calm", text: `Premi Invio e chiedo a Mingo: «${typed}»` });

  const news = !typed && data.news.length
    ? el("ul", { class: "news" }, data.news.map((n) =>
        el("li", {},
          el("span", { class: "tile small" }, mingoIcon(MINGO_ICONS[n.icon] ? n.icon : "alert")),
          el("div", { class: "news-main" },
            el("div", { text: n.text }),
            el("div", { class: "news-meta" }, el("span", { text: timeAgo(n.ts) }), (n.buttons || []).map(button))),
          xButton("Togli", async () => { await runAction("dismiss_news", { ts: n.ts }, true); refreshHome(); }))))
    : null;

  const actions = !typed && data.actions.length
    ? el("ul", { class: "recent" }, data.actions.map((a) =>
        el("li", {}, mingoIcon("check", "recent-ic"), el("span", { class: "recent-text", text: a.summary }),
          el("span", { class: "recent-meta" }, el("span", { text: timeAgo(a.ts) }),
            a.undoable ? el("button", { class: "btn small", type: "button", text: "Annulla",
              onclick: async () => { if (await confirmBox("Rimetto tutto com'era prima?")) runAction("undo", { id: a.id }); } }) : null))))
    : null;

  $("view-home").replaceChildren(...[
    news ? el("p", { class: "section", text: "Novità" }) : null, news,
    el("p", { class: "section", text: typed ? "Azioni" : "Cosa posso fare" }), list,
    actions ? el("p", { class: "section", text: "Fatto di recente" }) : null, actions,
  ].filter(Boolean));
  fitWindow();
}

function markSelected() {
  document.querySelectorAll("#view-home .cmd").forEach((b, i) => b.classList.toggle("sel", i === palette.index));
}

// ---- settings ------------------------------------------------------------------

async function refreshSettings() {
  let data;
  try { data = await api("/api/settings"); } catch { return; }
  applySettings(data);
}

function applySettings(data) {
  const speak = data.items.find((i) => i.key === "speak_replies");
  state.speak = !!(speak && speak.value);
  $("speak").setAttribute("aria-pressed", String(state.speak));
  if (speak && speak.disabled) $("speak").hidden = true;
  const list = el("ul", { class: "settings" }, data.items.map((it) => {
    const sw = el("button", {
      class: "switch", type: "button", role: "switch", "aria-checked": String(it.value), "aria-label": it.label,
      disabled: it.disabled ? "" : null,
      onclick: async () => { sw.disabled = true; applySettings(await api("/api/settings", { key: it.key, value: !it.value })); },
    });
    return el("li", {}, el("span", { text: it.label }), sw);
  }));
  $("view-settings").replaceChildren(
    el("p", { class: "hello", text: "Impostazioni" }),
    list,
    googleRow(data.google),
    el("div", { class: "settings-actions" },
      el("button", { class: "btn", type: "button", text: "🧠 Apri la memoria", onclick: () => runAction("open_vault", {}, true) }),
      el("button", { class: "btn danger", type: "button", text: "Esci da Mingo",
        onclick: async () => { if (await confirmBox("Chiudo Mingo? Smetterò di lavorare per te finché non mi riapri.")) api("/api/quit", {}).catch(() => {}); } })),
    el("div", { class: "engines", id: "engines" }),
  );
  refreshStatus();
  fitWindow();
}

let googleTimer = null;
function googleRow(g) {
  clearTimeout(googleTimer);
  if (!g) return null;
  let status, action = null;
  if (!g.configured) {
    status = "Non ancora attivo in questa versione";
  } else if (g.connecting) {
    status = "Collegamento in corso… completa l'accesso nel browser";
    googleTimer = setTimeout(() => { if (state.view === "settings") refreshSettings(); }, 2000);
  } else if (g.connected) {
    status = "Collegato" + (g.email ? " come " + g.email : "") + " · cartella «Mingo» e ponte con l'altra IA";
    action = el("button", { class: "btn small", type: "button", text: "Scollega",
      onclick: async () => { if (await confirmBox("Scollego Google Drive? I file già caricati restano sul tuo Drive.")) { await runAction("google_disconnect", { quiet: true }, true); refreshSettings(); } } });
  } else {
    status = g.error ? "Collegamento non riuscito: riprova" : "Carica file e collega Mingo all'altra IA";
    action = el("button", { class: "btn small primary", type: "button", text: "Collega",
      onclick: async () => { await runAction("google_connect", { quiet: true }, true); refreshSettings(); } });
  }
  return el("ul", { class: "settings google" },
    el("li", {}, el("span", {}, el("strong", { text: "☁️ Google Drive" }), el("br"), el("small", { class: "muted", text: status })), action));
}

async function toggleSpeak() {
  try { applySettings(await api("/api/settings", { key: "speak_replies", value: !state.speak })); } catch { /* ignore */ }
  if (state.view !== "settings") $("view-settings").replaceChildren();
}

// ---- actions, chat, voice ----------------------------------------------------------

function confirmBox(text) {
  return new Promise((resolve) => {
    state.modal = true;
    $("modal-text").textContent = text;
    $("modal").hidden = false;
    api("/api/bar", { op: "resize", height: 260 }).catch(() => {});
    $("modal-yes").focus();
    const done = (v) => {
      $("modal").hidden = true;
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
  const holder = quiet ? null : addTyping();
  if (!quiet) setView("chat");
  setBusy(+1);
  try {
    const data = await api("/api/action", { action, args });
    if (data.silent) { if (holder) holder.remove(); }
    else renderReply(data, holder || undefined);
  } catch (e) {
    if (holder) renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder, false);
  } finally {
    setBusy(-1);
    fitWindow();
  }
}

async function send(text) {
  text = (text || "").trim();
  if (!text) return;
  input.value = "";
  setView("chat");
  addUser(text);
  const holder = addTyping();
  setBusy(+1);
  try {
    renderReply(await api("/api/chat", { text }), holder);
  } catch (e) {
    renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder, false);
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
    if (res.text) send(res.text);
    else if (res.error) renderReply({ text: res.error, kind: res.downloading ? "info" : "warn" });
  } catch (e) {
    renderReply({ text: "La voce non funziona in questo momento.", kind: "error" }, undefined, false);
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

// ---- status & background events -------------------------------------------------------

function engineLabel(s, name, size) {
  if (s.state === "download") {
    const d = s.download;
    return `${name}: scarico ${d.total ? Math.floor((d.done / d.total) * 100) : 0}%`;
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
    const llmReady = s.llm.state === "ready" || s.llm.state === "running";
    const downloading = s.llm.state === "download" || s.voice.state === "download";
    $("dot").className = "dot " + (llmReady ? "ok" : "warn");
    let text = "Tutto resta sul tuo PC";
    if (s.llm.state === "download") {
      const d = s.llm.download;
      text = `Scarico il cervello IA… ${d.total ? Math.floor((d.done / d.total) * 100) : 0}%`;
    } else if (s.indexing) {
      text = "Sto imparando dove sono i tuoi file…";
    }
    $("status").textContent = text;
    $("status").title = engineLabel(s.llm, "IA", "~1 GB") + " · " + engineLabel(s.voice, "Voce", "~190 MB");
    const engines = $("engines");
    if (engines) engines.replaceChildren(el("span", { text: engineLabel(s.llm, "Cervello IA", "~1 GB") }), el("span", { text: engineLabel(s.voice, "Voce", "~190 MB") }), el("span", { text: `Mingo ${s.version} · Ctrl+Alt+M per chiamarmi` }));
    if (downloading) delay = 2000;
  } catch (e) { delay = 4000; }
  statusTimer = setTimeout(refreshStatus, delay);
}

async function pollEvents() {
  try {
    for (const ev of await api("/api/events?after=" + state.lastEvent)) {
      state.lastEvent = Math.max(state.lastEvent, ev.id);
      if (ev.type === "security_alert") {
        renderReply({ text: ev.text, kind: "error" });
      }
      if (ev.type === "download_alert") {
        renderReply({ text: "Ho controllato un file che hai appena scaricato:", kind: ev.message.level === "pericolo" ? "error" : "warn", blocks: [ev.message] });
      }
    }
  } catch (e) { /* ignore */ }
  setTimeout(pollEvents, 3000);
}

// ---- wiring --------------------------------------------------------------------------

window.mingo = {
  onShow(opts = {}) {
    input.focus();
    refreshStatus();
    if (opts.command) {
      if (opts.command.endsWith(" ")) prefill(opts.command);
      else send(opts.command);
    } else if (opts.view) {
      setView(opts.view);
    } else {
      setView(chat.querySelector(".msg") ? "chat" : "home");
    }
    if (opts.listen) startListening();
  },
};

document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => setView(t.dataset.view)));
$("new-chat").addEventListener("click", newChat);
$("speak").addEventListener("click", toggleSpeak);
$("close").addEventListener("click", hideBar);
$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  if (state.view === "home" && palette.index >= 0 && palette.shown[palette.index]) {
    const t = palette.shown[palette.index];
    palette.index = -1;
    input.value = "";
    runTask(t);
    return;
  }
  send(input.value);
});
input.addEventListener("input", () => {
  if (state.view === "home") { palette.index = input.value.trim() ? 0 : -1; renderHome(); }
});
input.addEventListener("keydown", (e) => {
  if (state.view !== "home" || !palette.shown.length || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) return;
  e.preventDefault();
  const n = palette.shown.length;
  palette.index = e.key === "ArrowDown" ? (palette.index + 1) % n : (palette.index - 1 + n) % n;
  markSelected();
});
$("mic").addEventListener("click", () => (state.listening ? stopListening() : startListening()));
$("stop").addEventListener("click", stopListening);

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

(async function init() {
  if (REDUCED_MOTION) $("mascot").src = "/ui/mingo.png";
  try { applySettings(await api("/api/settings")); $("view-settings").replaceChildren(); } catch { /* ignore */ }
  setView("home");
  refreshStatus();
  pollEvents();
  input.focus();
})();
