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
// while Mingo listens the microphone becomes a stop button: it listens until you press it again
function setTalkIcon(name) {
  const btn = $("island-talk");
  if (btn.dataset.icon === name) return;
  btn.dataset.icon = name;
  btn.replaceChildren(mingoIcon(name));
  btn.title = name === "stop" ? "Ho finito: fai" : "Parla con Mingo";
}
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
    MingoUI.update(s);
    const key = `${s.kind}|${s.text}|${s.busy}|${s.level || ""}`;
    if (key !== last) {
      last = key;
      const island = $("island");
      island.dataset.kind = s.kind;
      island.dataset.level = s.level || "";
      island.classList.toggle("busy", !!s.busy);
      $("island-text").textContent = s.text || "";
      $("island-text").title = s.text || "";
      $("island-more").hidden = !s.more;
      setTalkIcon(s.kind === "mic" ? "stop" : "mic");
      setWide(!!s.text);
    }
  } catch (e) {
    /* Mingo is restarting: try again at the next tick */
  }
  setTimeout(refresh, EVERY);
}

$("island-talk").addEventListener("click", () => {
  if ($("island").dataset.kind !== "mic") {  // pressed again while listening: Mingo stops and answers
    $("island").dataset.kind = "mic";
    $("island-text").textContent = "Ti ascolto… premi ■ quando hai finito";
    setTalkIcon("stop");
    setWide(true);
  }
  api("/api/island", { op: "talk" }).catch(() => {});
});
$("island-more").addEventListener("click", () => api("/api/island", { op: "more" }).catch(() => {}));

// the logo: drag it to move the island (it stays there), double click to bring it back to the middle
$("island-logo").addEventListener("mousedown", (e) => {
  if (e.button === 0) api("/api/island", { op: "drag" }).catch(() => {});
});
$("island-logo").addEventListener("dblclick", () => api("/api/island", { op: "home" }).catch(() => {}));

// Mingo's eyes follow the mouse pointer: 5 x 5 poses in mingo-gaze.png, the one looking that way
const STEPS = 5;
let gazeKey = "";
async function gaze() {
  try {
    if (document.documentElement.dataset.motion === "off") {
      $("island-logo").style.backgroundPosition = "50% 50%";
      gazeKey = "";
      setTimeout(gaze, 1000);
      return;
    }
    const g = await api("/api/gaze");
    const col = Math.round((g.x + 1) / 2 * (STEPS - 1));
    const row = Math.round((g.y + 1) / 2 * (STEPS - 1));
    const key = `${col},${row}`;
    if (key !== gazeKey) {
      gazeKey = key;
      $("island-logo").style.backgroundPosition = `${col * 25}% ${row * 25}%`;
    }
  } catch (e) {
    /* not ready yet */
  }
  setTimeout(gaze, document.hidden ? 1000 : 120);
}
gaze();

$("island-chat").addEventListener("click", () => api("/api/island", { op: "chat" }).catch(() => {}));
$("island-menu").addEventListener("click", () => api("/api/island", { op: "menu" }).catch(() => {}));

refresh();
