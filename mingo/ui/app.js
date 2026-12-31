"use strict";

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const input = $("input");
const chat = $("view-chat");
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const state = { busy: 0, listening: false, modal: false, lastEvent: 0, speak: false };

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

// ---- window size, mascot -------------------------------------------------------

let fitTimer = null;
function fitWindow() {
  clearTimeout(fitTimer);
  fitTimer = setTimeout(() => {
    const scroll = $("scroll");
    let wanted = window.innerHeight - scroll.clientHeight + $("scroll-inner").offsetHeight;
    const card = document.querySelector(".card");
    const padding = getComputedStyle(card);
    const label = document.querySelector("[data-skin-label]");
    const faceHeight = $("avatar").offsetHeight + (label ? label.offsetHeight : 0) + 6;
    const chromeHeight = window.innerHeight - card.getBoundingClientRect().height;
    wanted = Math.max(wanted, chromeHeight + faceHeight + parseFloat(padding.paddingTop) + parseFloat(padding.paddingBottom) + 2);
    if ($("tutorial")) wanted = Math.max(wanted, 330);  // room for the tutorial's card
    api("/api/bar", { op: "resize", height: Math.ceil(wanted) }).catch(() => {});
  }, 30);
}

function setBusy(delta) {
  state.busy = Math.max(0, state.busy + delta);
  $("avatar").classList.toggle("busy", state.busy > 0 || state.listening);
  MingoUI.setActivity(state.listening ? "listening" : state.busy ? "working" : "idle");
  $("activity-label").textContent = state.listening ? "Ti ascolto" : state.busy ? "Un attimo…" : "";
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
    title: b.hint,
    "aria-label": b.hint,
    onclick: async (ev) => {
      const node = ev.currentTarget;
      if (b.confirm && !(await confirmBox(b.confirm))) return;
      node.disabled = true;
      if (b.drop) {  // «questo no»: the row goes away, Mingo forgets it without answering
        const row = node.closest("li");
        if (row) row.remove();
        fitWindow();
      }
      runAction(b.action, b.args || {}, !!b.drop);
    },
  });
}

function buttonsRow(list) {
  return el("div", { class: "buttons" }, (list || []).map(button));
}

function renderBlock(b) {
  const wrap = el("div", { class: "block" });
  if (b.title && b.type !== "verdict" && b.type !== "live") wrap.append(el("p", { class: "block-title", text: b.title }));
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
    case "progress":
      wrap.append(progressBlock(b.engine));
      break;
    case "live":
      wrap.append(liveBlock(b));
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
      try { await navigator.clipboard.writeText(b.result); copy.textContent = "Copiato"; }
      catch { copy.textContent = "Seleziona e copia a mano"; }
    },
  });
  box.append(el("div", { class: "buttons" }, copy));
  return box;
}

// ---- model downloads: a bar that moves every second, so it never looks stuck ----------

const ENGINES = {
  voice: { ready: "Fatto! La voce è pronta: premi il microfono e parla.", retry: "download_voice" },
  ears: { ready: "Fatto! La voce è pronta: premi il microfono e parla.", retry: "download_ears" },
  llm: { ready: "Fatto! Il cervello IA è pronto: ora capisco anche frasi più libere.", retry: "download_model" },
};
const progressBars = new Set();

function size(bytes) {
  const mb = bytes / 1048576;
  if (mb >= 1024) return (mb / 1024).toFixed(2).replace(".", ",") + " GB";
  return (mb < 10 ? mb.toFixed(1).replace(".", ",") : Math.round(mb)) + " MB";
}

function progressBlock(engine) {
  const fill = el("i");
  const label = el("span", { class: "progress-label", text: "Mi collego…" });
  const box = el("div", { class: "progress waiting", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100" },
    el("div", { class: "progress-track" }, fill), label);
  progressBars.add({ engine, box, fill, label });
  setTimeout(refreshStatus, 0);  // poll every second while the bar is on screen
  return box;
}

function updateProgress(status) {
  for (const p of progressBars) {
    const s = status[p.engine];
    if (!s) continue;
    const d = s.download || {};
    if (s.state === "download" || (s.state === "missing" && !d.error)) {
      const pct = d.total ? Math.min(100, Math.floor((d.done / d.total) * 100)) : 0;
      p.box.classList.toggle("waiting", !d.total);
      p.fill.style.width = d.total ? pct + "%" : "";
      p.box.setAttribute("aria-valuenow", String(pct));
      p.label.textContent = d.total ? `${pct}% · ${size(d.done)} di ${size(d.total)}` : "Mi collego…";
      continue;
    }
    progressBars.delete(p);
    p.box.classList.remove("waiting");
    if (s.state === "ready" || s.state === "running") {
      p.box.classList.add("done");
      p.fill.style.width = "100%";
      p.label.textContent = ENGINES[p.engine].ready;
    } else {
      p.box.classList.add("failed");
      p.label.textContent = s.state === "no_engine"
        ? "Scaricato, ma manca il motore: reinstalla Mingo."
        : "Download interrotto: controlla la connessione a internet.";
      if (s.state !== "no_engine") p.box.append(buttonsRow([{ label: "Riprova", action: ENGINES[p.engine].retry, style: "primary" }]));
    }
    fitWindow();
  }
}

// ---- live transcription: the text of the lesson appears line by line ---------------

const live = { box: null, timer: null };

function liveBlock(b) {
  const started = Date.now();
  const clock = el("span", { class: "live-clock", text: "00:00" });
  const lines = el("div", { class: "live-lines", "aria-live": "polite" },
    el("p", { class: "live-wait", text: "Aspetto che qualcuno parli…" }));
  const behind = el("span", { class: "live-behind" });
  const note = el("span", { class: "live-note", role: "status" });
  const tool = (label, hint, action, args) => {
    const b = el("button", { class: "live-tool", type: "button", title: hint, text: label });
    b.onclick = () => runAction(action, args, true);
    return b;
  };
  const tools = el("div", { class: "live-tools" },
    tool("⭐ Importante", "Segna la frase che stai sentendo (Ctrl+Alt+I)", "live_mark", { kind: "important" }),
    tool("❓ Non ho capito", "Segna la frase: alla fine te la spiego (Ctrl+Alt+N)", "live_mark", { kind: "unclear" }),
    tool("📷 Foto della slide", "Mette nel testo la finestra con le slide, a questo minuto (Ctrl+Alt+F)", "live_picture", {}),
    note);
  const box = el("div", { class: "live on" },
    el("div", { class: "live-head" }, el("i", { class: "live-dot" }), el("strong", { text: b.title }), clock, behind),
    lines, tools);
  clearInterval(live.timer);
  live.timer = setInterval(() => {
    const s = Math.floor((Date.now() - started) / 1000);
    clock.textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }, 1000);
  live.box = { box, lines, behind, note };
  return box;
}

function liveLine(ev) {
  if (!live.box) return;
  const { lines, behind } = live.box;
  const wait = lines.querySelector(".live-wait");
  if (wait) wait.remove();
  const atBottom = lines.scrollHeight - lines.scrollTop - lines.clientHeight < 30;
  lines.append(el("p", {}, el("b", { text: ev.t + " " }), ev.text));
  if (atBottom) lines.scrollTop = lines.scrollHeight;  // follow the speaker, unless the user scrolled back to read
  behind.textContent = ev.behind > 1 ? `recupero ${ev.behind} frasi…` : "";
  fitWindow();
}

function liveNote(ev) {
  if (!live.box) return;
  const { note } = live.box;
  note.textContent = ev.text;
  clearTimeout(note.timer);
  note.timer = setTimeout(() => { note.textContent = ""; }, 4000);
}

function liveEnded() {
  clearInterval(live.timer);
  if (live.box) {
    live.box.box.classList.remove("on");
    live.box.behind.textContent = "finita";
  }
  live.box = null;
}

// ---- chat ------------------------------------------------------------------------

function showEmptyChat() {
  $("frame").dataset.conversation = "false";
  $("clear").disabled = true;
  const name = MingoUI.get().user_name;
  const suggestions = [["search", "Trova un file", "trova "], ["gauge", "PC lento?", "il pc è lento"], ["pen", "Correggi un testo", "correggi un testo"]];
  chat.replaceChildren(el("div", { class: "welcome", "data-empty": "1" },
    el("h1", { text: name ? `Ciao, ${name}.` : "Ciao!" }),
    el("p", { text: "Ti do una mano. Da dove partiamo?" }),
    el("div", { class: "welcome-actions" }, suggestions.map(([icon, label, command]) =>
      el("button", { class: "welcome-action", type: "button", onclick: () => command.endsWith(" ") ? prefill(command) : send(command) },
        mingoIcon(icon), el("span", { text: label }))))));
}

function clearEmpty() {
  $("frame").dataset.conversation = "true";
  const empty = chat.querySelector("[data-empty]");
  if (empty) empty.remove();
  $("clear").disabled = false;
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
  const node = el("div", { class: "msg bot" }, el("span", { class: "typing", "aria-label": "Mingo sta pensando" }, el("i"), el("i"), el("i")),
    el("button", { class: "btn small", type: "button", text: "Ferma", onclick: (e) => { e.currentTarget.disabled = true; api("/api/stop", {}).catch(() => {}); } }));
  chat.append(node);
  scrollToEnd();
  fitWindow();
  return node;
}

function renderReply(data, target, speak = true) {
  if (target && !target.isConnected) return target;  // the chat was cleared while Mingo was answering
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

function clearChat() {
  // the bin forgets the conversation too: after it, «correggilo» does not mean the file of before
  api("/api/action", { action: "clear_context", args: {} }).catch(() => {});
  progressBars.clear();
  showEmptyChat();
  MingoUI.showSkin("idle");
  input.value = "";
  input.focus();
  fitWindow();
}

// ---- reading replies aloud (the other settings live in the tray menu) ----------------

function applySpeak(data) {
  const speak = data.items.find((i) => i.key === "speak_replies");
  state.speak = !!(speak && speak.value);
  $("speak").setAttribute("aria-pressed", String(state.speak));
  $("speak").hidden = !speak || !!speak.disabled;
}

async function refreshSpeak() {
  try { applySpeak(await api("/api/settings")); } catch { /* ignore */ }
}

async function toggleSpeak() {
  try { applySpeak(await api("/api/settings", { key: "speak_replies", value: !state.speak })); } catch { /* ignore */ }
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
  setBusy(+1);
  try {
    const data = await api("/api/action", { action, args });
    if (data.silent) {
      if (holder) holder.remove();
      if (!chat.querySelector(".msg")) showEmptyChat();
    }
    else renderReply(data, holder || undefined);
  } catch (e) {
    if (holder) renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder, false);
  } finally {
    setBusy(-1);
    fitWindow();
  }
}

async function send(text, voice = false) {
  text = (text || "").trim();
  if (!text) return;
  input.value = "";
  addUser(text);
  const holder = addTyping();
  setBusy(+1);
  try {
    renderReply(await api("/api/chat", { text, voice }), holder);
  } catch (e) {
    renderReply({ text: "Non riesco a parlare con Mingo. Prova a chiuderlo e riaprirlo.", kind: "error" }, holder, false);
  } finally {
    setBusy(-1);
  }
}

// The microphone (the user, 2026-12-16): Mingo listens on the PC, nothing of Windows on the screen. The words
// appear in the box while you speak and, when you stop, go as if you had typed them.
async function startListening() {
  if (state.listening) return;
  state.listening = true;
  $("listening").hidden = false;
  $("listening-text").textContent = "Ti ascolto… parla pure";
  $("mic").classList.add("on");
  setBusy(0);
  fitWindow();
  const typed = input.value.trim();  // already written: what you say comes after it
  const join = (words) => [typed, words].filter(Boolean).join(" ");
  const live = setInterval(async () => {
    try {
      const s = await api("/api/voice", { op: "state" });
      if (state.listening && s.words) {
        input.value = join(s.words);
        input.scrollLeft = input.scrollWidth;  // one line: the newest words in sight
      }
    } catch { /* the next look */ }
  }, 300);
  try {
    const res = await api("/api/voice", { op: "listen" });
    clearInterval(live);
    input.value = typed;
    if (res.text) send(join(res.text), true);  // the AI knows a word may be misheard
    else if (res.error) renderReply({ text: res.error, kind: res.downloading ? "info" : "warn",
      blocks: res.blocks || (res.progress ? [{ type: "progress", engine: res.progress }] : []) });
  } catch (e) {
    input.value = typed;
    renderReply({ text: "La voce non funziona in questo momento.", kind: "error" }, undefined, false);
  } finally {
    clearInterval(live);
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
    const downloading = s.llm.state === "download" || s.voice.state === "download" || s.voice.upgrading;
    $("dot").className = "dot " + (llmReady ? "ok" : "warn");
    const pct = (d) => (d.total ? Math.floor((d.done / d.total) * 100) : 0);
    const QUIET = "";
    let text = QUIET;
    if (s.llm.state === "download") {
      text = `Scarico il cervello IA… ${pct(s.llm.download)}%`;
    } else if (s.live) {
      text = `Trascrivo «${s.live.title}» · ${s.live.elapsed}`;
    } else if (s.voice.state === "download" || s.voice.upgrading) {
      text = `Scarico la voce${s.voice.upgrading ? " nuova" : ""}… ${pct(s.voice.download)}%`;
    } else if (s.indexing) {
      text = "Sto imparando dove sono i tuoi file…";
    }
    $("status").textContent = text;
    $("status-row").hidden = text === QUIET;  // the line shows up only when there is something to know
    $("status").title = engineLabel(s.llm, "IA", "~" + (s.llm.size || "1 GB")) + " · " + engineLabel(s.voice, "Voce", "~" + (s.voice.size || "500 MB"));
    updateProgress(s);
    if (downloading || progressBars.size || s.live) delay = 1000;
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
      if (ev.type === "reminder") {
        renderReply({ text: ev.text, kind: "warn" });
      }
      if (ev.type === "live_line") liveLine(ev);
      if (ev.type === "live_note") liveNote(ev);
      if (ev.type === "live_state" && !ev.active) liveEnded();
      if (ev.type === "live_info") renderReply({ text: ev.text });
      if (ev.type === "live_done") renderReply(ev.reply);
      if (ev.type === "doc_info") renderReply({ text: ev.text });
      if (ev.type === "doc_done" || ev.type === "job_done") renderReply(ev.reply);
      if (ev.type === "download_alert") {
        renderReply({ text: "Ho controllato un file che hai appena scaricato:", kind: ev.message.level === "pericolo" ? "error" : "warn", blocks: [ev.message] });
      }
    }
  } catch (e) { /* ignore */ }
  setTimeout(pollEvents, 3000);
}

// ---- wiring --------------------------------------------------------------------------

// A button pressed in the tray menu (e.g. "Annulla" on a news item) runs here, where the answer can be shown.
async function runFromMenu(run) {
  if (run.confirm && !(await confirmBox(run.confirm))) return;
  runAction(run.action, run.args || {});
}

window.mingo = {
  onHide() {
    MingoUI.chatPresence(false).then(finished => { if (finished) MingoUI.setVisible(false); });
    return MingoUI.motionEnabled() ? 360 : 0;
  },
  onShow(opts = {}) {
    MingoUI.setVisible(true);
    document.body.classList.remove("grow");
    void document.body.offsetWidth;
    document.body.classList.add("grow");  // the bar grows out of the island
    input.focus();
    refreshStatus();
    refreshSpeak();
    MingoUI.refresh();
    MingoUI.chatPresence(true);
    if (!chat.children.length) showEmptyChat();
    if (opts.command) {
      if (opts.command.endsWith(" ")) prefill(opts.command);
      else send(opts.command);
    } else if (opts.run) {
      runFromMenu(opts.run);
    }
    fitWindow();
    if (opts.tutorial) showTutorial(0);
    else if (opts.listen) startListening();
  },
};

// ---- the mini tutorial: how Mingo works, in four quick steps (first start, then from the menu) ----------

const TUTORIAL = [
  { focus: "logo", title: "Mingo si nasconde in alto", text: "Porta il mouse al bordo alto dello schermo, al centro: Mingo si apre. Quando ti allontani si richiude." },
  { focus: "talk", title: "Premi il microfono e parla", text: "Scrivo lì quello che sento. Quando smetti di parlare lo faccio e ti rispondo a voce.",
    example: "«Crea un file sul desktop chiamato spesa e scrivi latte e uova»" },
  { focus: "chat", title: "Preferisci scrivere?", text: "Apri la chat dall'isola, oppure premi Ctrl+Alt+M ovunque." },
  { focus: "menu", title: "Tutto il resto è nel menu", text: "Impostazioni, azioni rapide e questo tutorial, quando vuoi." },
];
let tutorialStep = -1;

function miniIsland(focus) {
  const btn = (name, icon) => el("span", { class: "mini-btn" + (focus === name ? " on" : "") }, mingoIcon(icon));
  return el("div", { class: "mini-island", "aria-hidden": "true" },
    el("img", { class: "mini-logo" + (focus === "logo" ? " on" : ""), src: "/ui/mingo.png", alt: "" }),
    el("span", { class: "mini-space" }),
    btn("talk", "mic"), btn("chat", "chat"), btn("menu", "menu"));
}

function showTutorial(step = 0) {
  tutorialStep = step;
  const s = TUTORIAL[step];
  const last = step === TUTORIAL.length - 1;
  const box = el("div", { class: "tutorial", id: "tutorial", role: "dialog", "aria-label": "Come funziona Mingo" },
    miniIsland(s.focus),
    el("h2", { class: "tut-title", text: s.title }),
    el("p", { class: "tut-text", text: s.text }),
    s.example ? el("p", { class: "tut-example", text: s.example }) : null,
    el("div", { class: "tut-foot" },
      el("span", { class: "tut-dots" }, TUTORIAL.map((_, i) => el("i", { class: i === step ? "on" : "" }))),
      last ? null : el("button", { class: "tut-skip", type: "button", text: "Salta", onclick: endTutorial }),
      el("button", { class: "btn primary tut-next", type: "button", text: last ? "Inizia" : "Avanti ›",
        onclick: () => (last ? endTutorial() : showTutorial(step + 1)) })));
  const old = $("tutorial");
  if (old) old.replaceWith(box); else $("frame").append(box);
  box.querySelector(".tut-next").focus();
  fitWindow();
}

function endTutorial() {
  tutorialStep = -1;
  const box = $("tutorial");
  if (box) box.remove();
  api("/api/tutorial", { done: true }).catch(() => {});
  input.focus();
  fitWindow();
}

document.addEventListener("keydown", (e) => {
  if (tutorialStep < 0) return;
  if (e.key === "ArrowRight") { e.preventDefault(); if (tutorialStep < TUTORIAL.length - 1) showTutorial(tutorialStep + 1); }
  else if (e.key === "ArrowLeft" && tutorialStep > 0) { e.preventDefault(); showTutorial(tutorialStep - 1); }
  else if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); endTutorial(); }
}, true);

$("clear").addEventListener("click", clearChat);
$("speak").addEventListener("click", toggleSpeak);
$("close").addEventListener("click", hideBar);
$("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  send(input.value);
});
// the person started writing: the AI gets ready meanwhile (the first request after a pause waited 7 s for it)
let warmed = 0;
input.addEventListener("input", () => {
  if (!input.value.trim() || Date.now() - warmed < 60000) return;
  warmed = Date.now();
  api("/api/warm", {}).catch(() => {});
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
window.addEventListener("mingo:costume", fitWindow);
window.addEventListener("mingo:appearance", () => {
  if (chat.querySelector("[data-empty]")) showEmptyChat();
  fitWindow();
});

(async function init() {
  if (REDUCED_MOTION) $("mascot").src = "/ui/mingo.png";
  showEmptyChat();
  refreshSpeak();
  refreshStatus();
  pollEvents();
  fitWindow();
  input.focus();
  MingoUI.chatPresence(true);
})();
