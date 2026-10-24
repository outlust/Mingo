"use strict";

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);

async function api(path, body) {
  const opts = { headers: { "X-Mingo-Token": TOKEN } };
  if (body !== undefined) {
    opts.method = "POST";
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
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

function closeMenu() {
  api("/api/menu", { op: "hide" }).catch(() => {});
}

function openBar(opts) {
  closeMenu();
  api("/api/bar", { op: "show", ...opts }).catch(() => {});
}

function item(icon, label, onclick, extra = {}) {
  return el("button", { class: "menu-item" + (extra.danger ? " danger" : ""), type: "button", onclick },
    mingoIcon(icon), el("span", { class: "menu-label", text: label }),
    extra.key ? el("kbd", { text: extra.key }) : null);
}

function fit() {
  requestAnimationFrame(() => api("/api/menu", { op: "resize", height: Math.ceil($("menu").offsetHeight + 2) }).catch(() => {}));
}

async function render() {
  let home = { tasks: [] };
  try { home = await api("/api/home"); } catch { /* ignore */ }
  const quick = home.tasks.filter((t) => !t.text.endsWith(" ")).slice(0, 5);
  const ready = home.llm && (home.llm.state === "ready" || home.llm.state === "running");
  $("menu-dot").className = "dot " + (ready ? "ok" : "warn");
  $("menu-status").textContent = home.llm && home.llm.state === "download" ? "Sto scaricando il cervello IA…" : "Tutto sul tuo PC";

  $("menu-items").replaceChildren(
    item("chat", "Apri Mingo", () => openBar({}), { key: "Ctrl+Alt+M" }),
    item("mic", "Parla con Mingo", () => openBar({ listen: true })),
    el("div", { class: "menu-sep" }),
    el("p", { class: "menu-section", text: "Azioni rapide" }),
    ...quick.map((t) => item(t.icon, t.label, () => openBar({ command: t.text }))),
    el("div", { class: "menu-sep" }),
    item("undo", "Annulla l'ultima cosa fatta", () => openBar({ command: "annulla" })),
    item("settings", "Impostazioni", () => openBar({ view: "settings" })),
    item("power", "Esci da Mingo", () => { closeMenu(); api("/api/quit", {}).catch(() => {}); }, { danger: true }),
  );
  fit();
}

window.mingo = { onShow: render };
window.addEventListener("blur", () => setTimeout(() => { if (!document.hasFocus()) closeMenu(); }, 120));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });
if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) $("menu-mascot").src = "/ui/mingo.png";
render();
