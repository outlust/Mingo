"use strict";
// Shared presentation only: commands and actions still belong to the existing UI.
window.MingoUI = (() => {
  const defaults = { user_name: "", assistant_name: "Mingo", color: "rose", theme: "dark", size: "medium", animations: true };
  const skins = { search: "ricerca_file", security: "sicurezza_pc", organize: "organizzazione_file", diagnostic: "diagnostica_pc", performance: "prestazioni_pc", modify: "modifica_pc", backup: "backup_dati", clean: "pulizia_pc", screenshot: "screenshot", transfer: "trasferimento_file" };
  const labels = { idle: "", search: "Ricerca", security: "Sicurezza", organize: "Organizzazione", diagnostic: "Diagnostica", performance: "Prestazioni", modify: "Al lavoro", backup: "Memoria e recupero", clean: "Pulizia", screenshot: "Screenshot", transfer: "Trasferimento" };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let pending = 0;
  let prefs = { ...defaults }, skin = "idle", last = "", lastFace = "", saving = Promise.resolve();
  const token = new URLSearchParams(location.search).get("t") || "";
  async function request(path, body) {
    const response = await fetch(path, { method: body ? "POST" : "GET", headers: { "X-Mingo-Token": token, "Content-Type": "application/json" }, ...(body ? { body: JSON.stringify(body) } : {}) });
    if (!response.ok) throw new Error("Preferenze non salvate. Riprova.");
    return response.json();
  }
  function apply(value) {
    prefs = { ...defaults, ...value };
    const key = JSON.stringify(prefs) + reduced.matches;
    if (key === last) return;
    last = key;
    const root = document.documentElement;
    root.dataset.theme = prefs.theme;
    root.dataset.color = prefs.color;
    root.dataset.mascotSize = prefs.size;
    root.dataset.motion = prefs.animations && !reduced.matches ? "on" : "off";
    document.querySelectorAll("[data-mingo-name]").forEach(n => { n.textContent = prefs.assistant_name; });
    const input = document.getElementById("input");
    if (input) input.setAttribute("aria-label", "Scrivi a " + prefs.assistant_name);
    lastFace = "";
    showSkin(skin);
    window.dispatchEvent(new CustomEvent("mingo:appearance", { detail: { ...prefs } }));
  }
  function showSkin(next = "idle") {
    skin = Object.hasOwn(skins, next) ? next : "idle";
    const animated = prefs.animations && !reduced.matches;
    const key = skin + animated + prefs.assistant_name;
    if (key === lastFace) return;
    lastFace = key;
    const src = skin === "idle" ? (animated ? "/ui/mingo.webp" : "/ui/mingo.png") : `/ui/skins/${skins[skin]}_mingo.webp`;
    document.querySelectorAll("[data-mingo-mascot]").forEach(img => {
      img.src = src;
      img.alt = prefs.assistant_name + (labels[skin] ? ": " + labels[skin] : "");
      img.onerror = () => { img.onerror = null; img.src = "/ui/mingo.png"; };
    });
    const islandLogo = document.getElementById("island-logo");
    if (islandLogo) {
      islandLogo.classList.toggle("has-skin", skin !== "idle");
      islandLogo.setAttribute("aria-label", prefs.assistant_name + (labels[skin] ? ": " + labels[skin] : ""));
    }
    document.querySelectorAll("[data-skin-label]").forEach(n => { n.textContent = labels[skin]; });
    document.documentElement.dataset.skin = skin;
  }
  function update(view) { if (view.appearance && !pending) apply(view.appearance); showSkin(view.skin); }
  async function refresh() {
    try { update(await request("/api/island")); } catch { /* Keep the current appearance during reconnection. */ }
  }
  function save(patch) {
    pending++;
    const task = saving.catch(() => {}).then(async () => {
      const saved = await request("/api/appearance", { ...prefs, ...patch });
      apply(saved);
      return saved;
    });
    saving = task;
    return task.finally(() => { pending--; });
  }
  reduced.addEventListener("change", () => apply(prefs));
  apply(prefs);
  if (!document.body.classList.contains("island-body")) {
    (async function tick() { await refresh(); setTimeout(tick, document.hidden ? 4000 : 1000); })();
  }
  return { get: () => ({ ...prefs }), apply, update, showSkin, refresh, save, labels, skins };
})();
