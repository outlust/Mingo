"use strict";
// The island at the top of the screen: three buttons (talk, chat, menu). It widens while Mingo listens, thinks,
// answers or works in the background, then goes back small.

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const EVERY = 700;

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

$("island-talk").append(mingoIcon("mic"));
$("island-chat").append(mingoIcon("chat"));
$("island-menu").append(mingoIcon("menu"));

let last = "", wide = null;

function setWide(on) {
  if (on === wide) return;
  wide = on;
  $("island").classList.toggle("wide", on);
  api("/api/island", { op: "size", wide: on }).catch(() => {});
}

async function refresh() {
  try {
    const s = await api("/api/island");
    const key = `${s.kind}|${s.text}|${s.busy}|${s.level || ""}`;
    if (key !== last) {
      last = key;
      const island = $("island");
      island.dataset.kind = s.kind;
      island.dataset.level = s.level || "";
      island.classList.toggle("busy", !!s.busy);
      $("island-text").textContent = s.text || "";
      $("island-text").title = s.text || "";
      setWide(!!s.text);
    }
  } catch (e) {
    /* Mingo is restarting: try again at the next tick */
  }
  setTimeout(refresh, EVERY);
}

$("island-talk").addEventListener("click", () => {
  $("island").dataset.kind = "mic";
  $("island-text").textContent = "Ti ascolto…";
  setWide(true);
  api("/api/island", { op: "talk" }).catch(() => {});
});
$("island-chat").addEventListener("click", () => api("/api/island", { op: "chat" }).catch(() => {}));
$("island-menu").addEventListener("click", () => api("/api/island", { op: "menu" }).catch(() => {}));

refresh();
