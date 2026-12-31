"use strict";
// The tray menu is Mingo's control centre: chat, news, quick actions and settings all start here.

const TOKEN = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
let page = "main";
let newsOpen = false;
let googleTimer = null;
let statusTimer = null;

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
  requestAnimationFrame(() => api("/api/menu", { op: "resize", height: Math.ceil($("menu").scrollHeight + 2) }).catch(() => {}));
}

function timeAgo(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 60) return "adesso";
  if (s < 3600) return Math.floor(s / 60) + " min fa";
  if (s < 86400) return Math.floor(s / 3600) + " ore fa";
  if (s < 172800) return "ieri";
  return new Date(ts * 1000).toLocaleDateString("it-IT");
}

function showStatus(s) {
  clearTimeout(statusTimer);
  if (!s.llm || !s.voice) return;
  const ready = s.llm.state === "ready" || s.llm.state === "running";
  const pct = (d) => (d.total ? Math.floor((d.done / d.total) * 100) : 0);
  $("menu-dot").className = "dot " + (ready ? "ok" : "warn");
  let text = "Tutto sul tuo PC";
  $("menu-hush").hidden = !s.listening;
  if (s.listening) {
    $("menu-dot").className = "dot " + (s.listening === "lost" ? "warn" : "rec");
    text = s.listening === "lost" ? "Nessun microfono da usare" : "Ti ascolto, e chi è con te";
  } else if (s.live) text = `Trascrivo «${s.live.title}» · ${s.live.elapsed}`;
  else if (s.live_fix) text = `Correggo «${s.live_fix.name}» mentre scrivi` + (s.live_fix.fixed ? ` · ${s.live_fix.fixed} corrette` : "");
  else if (s.llm.state === "download") text = `Scarico il cervello IA… ${pct(s.llm.download)}%`;
  else if (s.voice.state === "download" || s.voice.upgrading) {
    text = `Scarico la voce${s.voice.upgrading ? " nuova" : ""}… ${pct(s.voice.download)}%`;
  }
  $("menu-status").textContent = text;
  if (s.llm.state === "download" || s.voice.state === "download" || s.voice.upgrading) {
    statusTimer = setTimeout(async () => { try { showStatus(await api("/api/home")); } catch { /* ignore */ } }, 1000);
  }
}

// ---- main page -------------------------------------------------------------------

function newsItem(n) {
  const dismiss = el("button", { class: "x", type: "button", title: "Togli", "aria-label": "Togli",
    onclick: async () => { await api("/api/action", { action: "dismiss_news", args: { ts: n.ts } }).catch(() => {}); render(); } },
    mingoIcon("close"));
  return el("li", {},
    el("span", { class: "tile small" }, mingoIcon(MINGO_ICONS[n.icon] ? n.icon : "alert")),
    el("div", { class: "news-main" },
      // what was heard in the room is asked with its day and hour, at the end: never cut
      el("div", { class: "menu-news-text" + (n.private ? " open" : ""), text: n.text, title: "Clic per leggere tutto",
        onclick: (e) => { e.currentTarget.classList.toggle("open"); fit(); } }),
      el("div", { class: "news-meta" }, el("span", { text: timeAgo(n.ts) }),
        (n.buttons || []).map((b) => el("button", { class: "btn small", type: "button", text: b.label,
          // the answer appears in the chat, which also asks for confirmation when needed; a «No» has nothing to say
          onclick: b.quiet
            ? async () => { await api("/api/action", { action: b.action, args: b.args || {} }).catch(() => {}); render(); }
            : () => openBar({ run: { action: b.action, args: b.args || {}, confirm: b.confirm || null } }) })))),
    dismiss);
}

async function render() {
  page = "main";
  clearTimeout(googleTimer);
  let home = { tasks: [], news: [] };
  try { home = await api("/api/home"); } catch { /* ignore */ }
  const quick = home.tasks.filter((t) => !t.text.endsWith(" ")).slice(0, 5);
  const news = home.news || [];
  showStatus(home);

  $("menu-items").replaceChildren(...[
    item("chat", "Apri la chat", () => openBar({}), { key: "Ctrl+Alt+M" }),
    item("mic", "Parla con Mingo", () => openBar({ listen: true })),
    item("calendar", "Agenda", renderAgenda),
    home.live
      ? item("dictate", "Ferma la trascrizione", () => { closeMenu(); api("/api/action", { action: "live_stop", args: {} }).catch(() => {}); }, { danger: true })
      : item("dictate", "Trascrivi dal vivo", () => openBar({ command: "trascrivi dal vivo" })),
    // the document you were working on: Mingo asks in the chat «Vuoi modificare …?» before touching it
    item("pen", "Correggi il file aperto", () => openBar({ run: { action: "doc_pick", args: { mode: "correct" } } })),
    item("outline", "Correggi e schematizza", () => openBar({ run: { action: "doc_pick", args: { mode: "outline" } } })),
    home.live_fix
      ? item("live", "Ferma la correzione live", () => { closeMenu(); api("/api/action", { action: "doc_live_stop", args: {} }).catch(() => {}); }, { danger: true })
      : item("live", "Correzione live", () => openBar({ run: { action: "doc_pick", args: { mode: "live" } } })),
    // news stay folded in one line (with how many there are), so the menu always fits on the screen
    news.length ? el("button", { class: "menu-item news-toggle", type: "button", "aria-expanded": String(newsOpen),
      onclick: () => { newsOpen = !newsOpen; render(); } },
      mingoIcon("bell"), el("span", { class: "menu-label", text: "Novità" }), el("span", { class: "badge", text: String(news.length) }),
      mingoIcon("chevron", newsOpen ? "open-down" : "")) : null,
    news.length && newsOpen ? el("ul", { class: "news menu-news" }, news.map(newsItem)) : null,
    el("div", { class: "menu-sep" }),
    el("p", { class: "menu-section", text: "Azioni rapide" }),
    ...quick.map((t) => item(t.icon, t.label, () => openBar({ command: t.text }))),
    el("div", { class: "menu-sep" }),
    item("undo", "Annulla l'ultima cosa fatta", () => openBar({ command: "annulla" })),
    item("settings", "Impostazioni", renderSettings),
    item("help", "Come funziona", () => openBar({ tutorial: true })),
    item("power", "Esci da Mingo", () => { closeMenu(); api("/api/quit", {}).catch(() => {}); }, { danger: true }),
  ].filter(Boolean));
  fit();
}

// ---- agenda page: every appointment and reminder to come ---------------------------------

async function renderAgenda() {
  page = "agenda";
  let a = { text: "Non riesco a leggere l'agenda.", blocks: [] };
  try { a = await api("/api/action", { action: "agenda_all", args: {} }); } catch { /* said above */ }
  const rows = (a.blocks || []).flatMap((b) => b.items || []);
  $("menu-items").replaceChildren(
    el("button", { class: "menu-item menu-back", type: "button", onclick: render }, mingoIcon("back"), el("span", { class: "menu-label", text: "Agenda" })),
    a.text ? el("p", { class: "menu-section", text: a.text }) : "",
    el("ul", { class: "settings" }, rows.map((r) => el("li", {},
      el("span", {}, el("strong", { text: r.title }), el("br"), el("small", { class: "muted", text: r.subtitle })),
      (r.buttons || []).map((b) => confirmButton(b.label, "Sicuro?", async () => {
        await api("/api/action", { action: b.action, args: b.args }).catch(() => {});
        renderAgenda();
      }))))),
    item("chat", "Aggiungi un impegno", () => openBar({ command: "segna " })));
  fit();
}

// ---- settings page -----------------------------------------------------------------

function engineLabel(s, name, size) {
  if (s.state === "download") {
    const d = s.download;
    return `${name}: scarico ${d.total ? Math.floor((d.done / d.total) * 100) : 0}%`;
  }
  if (s.state === "missing") return `${name}: da scaricare (${size})`;
  if (s.state === "no_engine") return `${name}: non disponibile`;
  return `${name}: pronta`;
}

// Two clicks instead of a pop-up: a dialog would take the focus away and close the menu.
function confirmButton(label, ask, onconfirm) {
  const b = el("button", { class: "btn small", type: "button", text: label });
  b.addEventListener("click", () => {
    if (b.dataset.armed) { b.disabled = true; onconfirm(); return; }
    b.dataset.armed = "1";
    b.textContent = ask;
    b.classList.add("danger");
    fit();
  });
  return b;
}

function googleRow(g) {
  if (!g) return null;
  let status, action = null;
  if (!g.configured) {
    status = "Non ancora attivo in questa versione";
  } else if (g.connecting) {
    status = "Completa l'accesso nel browser…";
    googleTimer = setTimeout(() => { if (page === "settings") renderSettings(); }, 2000);
  } else if (g.connected) {
    status = "Collegato" + (g.email ? " come " + g.email : "");
    action = confirmButton("Scollega", "Sicuro? Scollega", async () => {
      await api("/api/action", { action: "google_disconnect", args: { quiet: true } }).catch(() => {});
      renderSettings();
    });
  } else {
    status = g.error ? "Collegamento non riuscito: riprova" : "Carica file e collega l'altra IA";
    action = el("button", { class: "btn small primary", type: "button", text: "Collega",
      onclick: async () => { await api("/api/action", { action: "google_connect", args: { quiet: true } }).catch(() => {}); renderSettings(); } });
  }
  return el("ul", { class: "settings google" },
    el("li", {},
      el("span", { class: "google-main" }, mingoIcon("cloud"),
        el("span", {}, el("strong", { text: "Google Drive" }), el("br"), el("small", { class: "muted", text: status }))),
      action));
}

// The agenda's calendar: on this PC only, or Google's / Outlook's (then the phone shows the appointments too).
function calendarRow(c) {
  if (!c) return null;
  let status, actions = [];
  const connect = (which) => el("button", { class: "btn small primary", type: "button", text: which === "google" ? "Google" : "Outlook",
    onclick: async () => { await api("/api/action", { action: "calendar_connect", args: { which, quiet: true } }).catch(() => {}); renderSettings(); } });
  if (c.connecting) {
    status = "Completa l'accesso nel browser…";
    googleTimer = setTimeout(() => { if (page === "settings") renderSettings(); }, 2000);
  } else if (c.connected) {
    status = "Collegato a " + (c.connected === "google" ? "Google Calendar" : "Outlook") + ": gli appuntamenti sono anche sul telefono";
    actions = [confirmButton("Scollega", "Sicuro? Scollega", async () => {
      await api("/api/action", { action: "calendar_disconnect", args: { quiet: true } }).catch(() => {});
      renderSettings();
    })];
  } else if (!c.google && !c.outlook) {
    status = "Solo su questo PC (Google e Outlook non sono ancora attivi in questa versione)";
  } else {
    status = c.error ? "Collegamento non riuscito: riprova" : "Solo su questo PC: collegalo per vederlo sul telefono";
    actions = ["google", "outlook"].filter((w) => c[w]).map(connect);
  }
  return el("ul", { class: "settings google" },
    el("li", {},
      el("span", { class: "google-main" }, mingoIcon("cloud"),
        el("span", {}, el("strong", { text: "Calendario" }), el("br"), el("small", { class: "muted", text: status }))),
      el("span", { class: "calendar-actions" }, ...actions)));
}

function showSettings(data, status) {
  page = "settings";
  clearTimeout(googleTimer);
  const switches = el("ul", { class: "settings" }, data.items.map((it) => {
    const sw = el("button", {
      class: "switch", type: "button", role: "switch", "aria-checked": String(it.value), "aria-label": it.label,
      disabled: it.disabled ? "" : null,
      onclick: async () => {
        sw.disabled = true;
        try {
          showSettings(await api("/api/settings", { key: it.key, value: !it.value }), status);
          showStatus(await api("/api/home"));  // «Ti ascolto» at once
        } catch { sw.disabled = false; }
      },
    });
    return el("li", {}, el("span", { text: it.label }), sw);
  }));
  $("menu-items").replaceChildren(...[
    el("button", { class: "menu-item menu-back", type: "button", onclick: render },
      mingoIcon("back"), el("span", { class: "menu-label", text: "Impostazioni" })),
    item("settings", "Personalizza Mingo", () => renderAppearance(data.voices)),
    switches,
    data.performance ? performanceBox(data.performance, status) : null,
    googleRow(data.google),
    calendarRow(data.calendar),
    item("memory", "Apri la memoria (Obsidian)", () => { closeMenu(); api("/api/action", { action: "open_vault", args: {} }).catch(() => {}); }),
    status ? el("div", { class: "engines" },
      el("span", { text: engineLabel(status.llm, "Cervello IA", "~" + (status.llm.size || "1 GB")) }),
      el("span", { text: engineLabel(status.voice, "Voce", "~" + (status.voice.size || "500 MB")) }),
      el("span", { text: `Mingo ${status.version}` })) : null,
  ].filter(Boolean));
  fit();
}

// How much of the PC Mingo may use: chosen by itself from cores and RAM, or by you.
function performanceBox(p, status) {
  const buttons = p.options.map((o) => el("button", {
    class: "seg" + (o.key === p.profile ? " on" : ""), type: "button", text: o.label, "aria-pressed": String(o.key === p.profile),
    onclick: async () => {
      if (o.key === p.profile) return;
      try { showSettings(await api("/api/settings", { key: "profile", value: o.key }), status); } catch { /* ignore */ }
    },
  }));
  return el("div", { class: "perf" },
    el("div", { class: "perf-head" }, el("span", { text: "Prestazioni" }), el("span", { class: "perf-pc", text: p.machine })),
    el("div", { class: "segmented", role: "group", "aria-label": "Prestazioni" }, buttons),
    el("p", { class: "perf-hint", text: p.hint }),
    el("p", { class: "perf-models", text: `IA: ${p.brain} · Voce: ${p.voice}` }),
    ...(p.notes || []).map((n) => el("p", { class: "perf-hint", text: n })));
}

async function renderSettings() {
  let data, status = null;
  try { data = await api("/api/settings"); } catch { return; }
  try { status = await api("/api/status"); } catch { /* ignore */ }
  showSettings(data, status);
}

$("menu-hush").addEventListener("click", async () => { await api("/api/island", { op: "hush" }).catch(() => {}); render(); });
window.mingo = { onShow: () => { newsOpen = false; render(); } };
window.addEventListener("blur", () => setTimeout(() => { if (!document.hasFocus()) closeMenu(); }, 120));
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (page === "appearance") renderSettings();
  else if (page === "settings") render();
  else closeMenu();
});

render();


// Visual preferences share the app's settings file and update every open surface.
function renderAppearance(voices = []) {
  page = "appearance";
  clearTimeout(googleTimer);
  clearTimeout(statusTimer);
  const current = MingoUI.get();
  const feedback = el("p", { class: "preference-feedback", role: "status", "aria-live": "polite", text: "Le modifiche si salvano automaticamente." });
  async function save(key, value) {
    feedback.classList.remove("error");
    feedback.textContent = "Salvataggio…";
    try {
      await MingoUI.save({ [key]: value });
      feedback.textContent = "Preferenze salvate.";
    } catch {
      feedback.classList.add("error");
      feedback.textContent = "Non ho salvato la modifica. Riprova.";
    }
    sync();
  }
  function nameField(key, label, placeholder) {
    const input = el("input", { id: "pref-" + key, type: "text", maxlength: "32", placeholder,
      autocomplete: key === "user_name" ? "given-name" : "off", value: current[key],
      onchange: e => save(key, e.target.value) });
    return el("div", { class: "preference" }, el("label", { for: "pref-" + key, text: label }), input);
  }
  function options(key, label, choices) {
    return el("fieldset", { class: "preference" }, el("legend", { text: label }),
      el("div", { class: "preference-options" }, choices.map(([value, title]) =>
        el("button", { type: "button", class: "preference-option", text: title, "data-pref": key, "data-value": value,
          "aria-pressed": String(current[key] === value), onclick: () => save(key, value) }))));
  }
  const like = el("span");
  const hear = el("button", { class: "btn small", type: "button", text: "Ascolta", onclick: async () => {
    const said = await api("/api/action", { action: "hear_voice", args: {} }).catch(() => null);
    if (said) feedback.textContent = said.text.replaceAll("**", "");
    fit();
  } });
  const colors = [["rose", "Rosa"], ["violet", "Viola"], ["blue", "Blu"], ["mint", "Verde"], ["amber", "Ambra"], ["coral", "Corallo"]];
  const form = el("div", { class: "personalize-form" },
    nameField("user_name", "Come ti chiami?", "Il tuo nome"),
    nameField("call_me", "Come vuoi che ti chiami quando parlo?", "In nessun modo"),
    nameField("assistant_name", "Il nome del tuo assistente", "Mingo"),
    el("fieldset", { class: "preference" }, el("legend", { text: "Il colore di Mingo" }),
      el("div", { class: "swatches" }, colors.map(([value, label]) => el("button", {
        class: "swatch", type: "button", "data-color": value, "data-pref": "color", "data-value": value,
        "aria-label": label, title: label, "aria-pressed": String(current.color === value), onclick: () => save("color", value)
      })))),
    voices.length ? options("voice", "La voce di Mingo", voices.map((v) => [v.name, v.name])) : null,
    voices.length ? el("div", { class: "motion-choice" }, like, hear) : null,
    options("theme", "Aspetto", [["dark", "Scuro"], ["light", "Chiaro"]]),
    options("size", "Dimensione di Mingo", [["small", "Piccolo"], ["medium", "Medio"], ["large", "Grande"]]),
    el("div", { class: "motion-choice" }, el("span", { text: "Animazioni leggere" }),
      el("button", { class: "switch", type: "button", role: "switch", "data-animation-switch": "1",
        "aria-label": "Animazioni leggere", "aria-checked": String(current.animations),
        onclick: () => save("animations", !MingoUI.get().animations) })),
    feedback);
  const previewName = el("strong", { text: current.assistant_name });
  const greeting = el("p", { text: current.user_name ? `Ciao, ${current.user_name}.` : "Di cosa hai bisogno?" });
  $("menu-items").replaceChildren(
    el("button", { class: "menu-item menu-back", type: "button", onclick: renderSettings }, mingoIcon("back"), el("span", { text: "Il tuo Mingo" })),
    el("div", { class: "personalize-preview" }, el("img", { src: "/ui/mingo.png", alt: "" }), el("div", {}, previewName, greeting)), form);
  function sync() {
    if (page !== "appearance" || !form.isConnected) return;
    const p = MingoUI.get();
    previewName.textContent = p.assistant_name;
    greeting.textContent = p.user_name ? `Ciao, ${p.user_name}.` : "Di cosa hai bisogno?";
    form.querySelectorAll("[data-pref]").forEach(b => b.setAttribute("aria-pressed", String(p[b.dataset.pref] === b.dataset.value)));
    form.querySelector("[data-animation-switch]").setAttribute("aria-checked", String(p.animations));
    like.textContent = `${p.voice}: voce ${voices.find((v) => v.name === p.voice)?.like}`;
    for (const key of ["user_name", "call_me", "assistant_name"]) {
      const field = $("pref-" + key);
      if (field !== document.activeElement) field.value = p[key];
    }
    fit();
  }
  sync();
  fit();
}
window.addEventListener("mingo:appearance", () => fit());
