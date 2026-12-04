"use strict";
// Shared presentation only: commands and actions still belong to the existing UI.
window.MingoUI = (() => {
  const defaults = { user_name: "", assistant_name: "Mingo", color: "rose", theme: "dark", size: "medium", animations: true };
  const skins = { search: "ricerca_file", security: "sicurezza_pc", organize: "organizzazione_file", diagnostic: "diagnostica_pc", performance: "prestazioni_pc", modify: "modifica_pc", backup: "backup_dati", clean: "pulizia_pc", screenshot: "screenshot", transfer: "trasferimento_file" };
  const labels = { idle: "", search: "Ricerca", security: "Sicurezza", organize: "Organizzazione", diagnostic: "Diagnostica", performance: "Prestazioni", modify: "Al lavoro", backup: "Memoria e recupero", clean: "Pulizia", screenshot: "Screenshot", transfer: "Trasferimento" };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const costumes = new WeakMap();
  let pending = 0, faceRevision = 0;
  let activity = "idle", greeting = false, greetingTimer = null;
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
  async function paintMascot(img, src, animate) {
    costumes.get(img)?.animation?.cancel();
    const change = { animation: null, src };
    costumes.set(img, change);
    if (animate && img.complete && img.naturalWidth && typeof img.animate === "function") {
      // Decode first: the current costume stays visible while the next image loads.
      const ready = new Image();
      ready.src = src;
      try { await ready.decode(); } catch { src = "/ui/mingo.png"; }
      if (costumes.get(img) !== change) return;
      change.animation = img.animate([{ opacity: 1 }, { opacity: 0 }],
        { duration: animate === "gesture" ? 140 : 200, easing: "ease-in-out", fill: "forwards" });
      await change.animation.finished.catch(() => {});
      if (costumes.get(img) !== change) return;
    } else {
      animate = false;
    }
    img.onerror = () => { img.onerror = null; img.src = "/ui/mingo.png"; };
    img.src = src;
    change.animation?.cancel();
    if (animate) {
      change.animation = img.animate([{ opacity: 0 }, { opacity: 1 }],
        { duration: animate === "gesture" ? 240 : 600, easing: "ease-in-out", fill: "forwards" });
      await change.animation.finished.catch(() => {});
      if (costumes.get(img) === change) {
        change.animation.cancel();
        change.animation = null;
      }
    }
  }
  function showSkin(next = "idle") {
    next = Object.hasOwn(skins, next) ? next : "idle";
    const changed = !!lastFace && skin !== next;
    skin = next;
    const animated = prefs.animations && !reduced.matches && !document.hidden;
    const pose = activity !== "idle" ? activity : greeting ? "greeting" : "idle";
    document.documentElement.dataset.mascotActivity = animated ? pose : "idle";
    const key = skin + animated + prefs.assistant_name + pose;
    if (key === lastFace) return;
    lastFace = key;
    const revision = ++faceRevision;
    // at rest and when greeting Mingo stays still (the animated mascot was not liked): only the costumes move
    const src = skin === "idle" ? "/ui/mingo.png" : `/ui/skins/${skins[skin]}_mingo.webp`;
    const changes = Array.from(document.querySelectorAll("[data-mingo-mascot]"), img => {
      img.alt = prefs.assistant_name + (labels[skin] ? ": " + labels[skin] : "");
      const gesture = false;  // the «explaining» animation is off too
      const nextSrc = gesture ? "/ui/mingo-explain.webp" : src;
      const previous = costumes.get(img);
      // State polling must not restart a video or cancel a costume already fading in.
      if (previous?.src === nextSrc && animated) return previous.finished;
      const gestureChange = img.id === "mascot" && previous &&
        (previous.src === "/ui/mingo-explain.webp" || gesture);
      const painting = paintMascot(img, nextSrc, animated && (changed ? true : gestureChange ? "gesture" : false));
      costumes.get(img).finished = painting;
      return painting;
    });
    const islandLogo = document.getElementById("island-logo");
    if (islandLogo) {
      islandLogo.classList.toggle("has-skin", skin !== "idle" || (animated && changed && !document.hidden));
      islandLogo.setAttribute("aria-label", prefs.assistant_name + (labels[skin] ? ": " + labels[skin] : ""));
      // Restore the gaze sprite only after the return to the standard mascot finishes.
      Promise.all(changes).then(() => {
        if (faceRevision === revision && skin === "idle") islandLogo.classList.remove("has-skin");
      });
    }
    document.querySelectorAll("[data-skin-label]").forEach(n => { n.textContent = labels[skin]; });
    document.documentElement.dataset.skin = skin;
  }
  function setActivity(value = "idle") {
    activity = ["working", "listening"].includes(value) ? value : "idle";
    if (activity !== "idle") { greeting = false; clearTimeout(greetingTimer); }
    showSkin(skin);
  }
  function greet() {
    if (activity !== "idle" || document.hidden || !prefs.animations || reduced.matches) return;
    clearTimeout(greetingTimer);
    greeting = true;
    showSkin(skin);
    greetingTimer = setTimeout(() => { greeting = false; showSkin(skin); }, 5660);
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
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { greeting = false; clearTimeout(greetingTimer); }
    showSkin(skin);
  });
  apply(prefs);
  if (!document.body.classList.contains("island-body")) {
    (async function tick() { await refresh(); setTimeout(tick, document.hidden ? 4000 : 1000); })();
  }
  return { get: () => ({ ...prefs }), apply, update, showSkin, setActivity, greet, refresh, save, labels, skins };
})();
