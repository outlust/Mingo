"use strict";

// The native host calls setState only on lifecycle/preference changes. No polling.
(() => {
  const surface = document.getElementById("mingo-screen-glow");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const state = { widgetOpen: false, enabled: true, animations: true, cornerRadius: 0 };
  let destroyed = false;

  function getState() {
    return { ...state,
      visible: !destroyed && state.widgetOpen && state.enabled && !document.hidden,
      motion: !destroyed && state.animations && !reduced.matches,
      destroyed };
  }

  function render() {
    const current = getState();
    surface.dataset.active = String(current.visible);
    surface.dataset.motion = current.motion ? "on" : "off";
    surface.style.setProperty("--glow-radius", `${state.cornerRadius}px`);
    return current;
  }

  function setState(next) {
    if (destroyed || !next || typeof next !== "object" || Array.isArray(next)) return getState();
    for (const key of ["widgetOpen", "enabled", "animations"]) {
      if (typeof next[key] === "boolean") state[key] = next[key];
    }
    if (typeof next.cornerRadius === "number" && Number.isFinite(next.cornerRadius)) {
      state.cornerRadius = Math.min(80, Math.max(0, next.cornerRadius));
    }
    return render();
  }

  // Offline preview only. Production accepts no cross-window commands.
  const preview = new URLSearchParams(location.search).get("preview") === "1" && window.parent !== window;
  function onPreviewMessage(event) {
    if (event.source !== window.parent || event.origin !== location.origin) return;
    if (event.data?.type === "mingo-glow-preview-state") setState(event.data.state);
  }

  function destroy() {
    destroyed = true;
    state.widgetOpen = false;
    document.removeEventListener("visibilitychange", render);
    reduced.removeEventListener("change", render);
    window.removeEventListener("message", onPreviewMessage);
    render();
  }

  window.MingoScreenGlow = Object.freeze({ setState, getState, destroy });
  document.addEventListener("visibilitychange", render);
  reduced.addEventListener("change", render);
  render();

  if (preview) {
    window.addEventListener("message", onPreviewMessage);
    window.parent.postMessage({ type: "mingo-glow-preview-ready" }, location.origin === "null" ? "*" : location.origin);
  }
})();
