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
$("island-cancel").append(mingoIcon("stop"));
// while Mingo listens the microphone becomes send (the paper plane) and ■ appears next to it (throw it away); ■ also while
// it reads aloud (quiet)
function setTalkIcon(name, reading = false) {
  const btn = $("island-talk");
  $("island-cancel").hidden = name !== "send" && !reading;
  $("island-cancel").title = reading ? "Ferma" : "Annulla: non inviare";
  if (btn.dataset.icon === name) return;
  btn.dataset.icon = name;
  btn.replaceChildren(mingoIcon(name));
  btn.title = name === "send" ? "Invia" : name === "stop" ? "Ho finito: fai" : "Parla con Mingo";
}
$("island-chat").append(mingoIcon("chat"));
$("island-menu").append(mingoIcon("menu"));
$("island-ear").append(mingoIcon("ear"));

let last = "", wide = null;

function setWide(on) {
  if (on === wide) return;
  wide = on;
  $("island").classList.toggle("wide", on);
  api("/api/island", { op: "size", wide: on }).catch(() => {});
}

// what is being said, on one line: the newest words
function newest(text, room) {
  return text.length > room ? "…" + text.slice(-room).replace(/^\S*\s+/, "") : text;
}

// a question («Segno in agenda: Incontro, domani alle 17:00?») and its buttons, in place of the three
function setQuestion(s) {
  const since = Date.now();
  $("island-tail").textContent = newest(s.tail || "", s.kind === "mic" ? 30 : 60);  // while it listens: the answer being said
  $("island").classList.toggle("asks", !!(s.buttons && s.buttons.length));
  $("island-asks").replaceChildren(...(s.buttons || []).map((label, n) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "island-more";
    b.textContent = label;
    b.addEventListener("click", () => {
      if (Date.now() - since < 600) return;  // it came up under the mouse: that click was for something else
      setQuestion({});
      $("island-text").textContent = "Un attimo…";
      last = "";
      api("/api/island", { op: "press", id: s.id, n }).catch(() => {});
    });
    return b;
  }));
}

async function refresh() {
  try {
    const s = await api("/api/island");
    MingoUI.update(s);
    const key = [s.kind, s.text, s.tail, s.busy, s.level, s.voice, s.more, s.reading, s.listening, s.id].join("|");
    if (key !== last) {
      last = key;
      const island = $("island");
      island.dataset.kind = s.kind;
      island.dataset.level = s.level || "";
      island.classList.toggle("busy", !!s.busy);
      $("island-text").textContent = s.kind === "think" || (s.kind === "mic" && !s.tail) ? newest(s.text || "", 42) : s.text || "";
      $("island-text").title = [s.text, s.tail].filter(Boolean).join(" ");
      setQuestion(s);
      $("island-ear").hidden = !s.listening;
      $("island-ear").title = (s.listening === "lost" ? "Nessun microfono da usare (quello delle cuffie Bluetooth non lo apro)." : "Ti ascolto, e anche chi è con te.") + " Clic per smettere";
      island.dataset.listening = s.listening || "";
      $("island-more").hidden = !s.more;
      setTalkIcon(s.kind === "mic" ? (s.voice ? "send" : "stop") : "mic", !!s.reading || s.kind === "think");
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
    $("island-text").textContent = "Un attimo…";  // «Ti ascolto…» once the microphone is open
    setTalkIcon("send");
    setWide(true);
  }
  api("/api/island", { op: "talk" }).catch(() => {});
});
$("island-cancel").addEventListener("click", () => {
  if ($("island").dataset.kind === "mic") $("island-text").textContent = "Annullato.";
  $("island").dataset.kind = "say";
  setTalkIcon("mic");
  last = "";
  api("/api/island", { op: "cancel" }).catch(() => {});
});
$("island-more").addEventListener("click", () => api("/api/island", { op: "more" }).catch(() => {}));
$("island-ear").addEventListener("click", () => api("/api/island", { op: "hush" }).catch(() => {}));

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
