"use strict";
// The island at the top of the screen: what Mingo is doing in the background; a click opens the chat bar.

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const EVERY = 1500;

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

let last = "";

async function refresh() {
  try {
    const s = await api("/api/island");
    const key = `${s.kind}|${s.text}|${s.busy}`;
    if (key !== last) {
      last = key;
      const island = $("island");
      island.dataset.kind = s.kind;
      island.classList.toggle("busy", !!s.busy);
      $("island-text").textContent = s.text;
      island.title = s.busy ? `${s.text} — clicca per aprire Mingo` : "Apri Mingo";
      island.classList.remove("changed");
      void island.offsetWidth;  // restart the little bounce on every new activity
      island.classList.add("changed");
    }
  } catch (e) {
    /* Mingo is restarting: try again at the next tick */
  }
  setTimeout(refresh, EVERY);
}

$("island").addEventListener("click", () => {
  $("island").classList.add("opening");
  api("/api/island", { op: "expand" }).catch(() => {});
  setTimeout(() => $("island").classList.remove("opening"), 400);
});

refresh();
