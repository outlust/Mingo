"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const frame = $("glow-frame"), monitor = $("monitor");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let open = true;
  function update() {
    const [width, height] = $("format").value.split(":").map(Number);
    const cornerRadius = $("rounded").checked ? 20 : 0;
    monitor.style.setProperty("--ratio", width / height);
    monitor.style.setProperty("--radius", `${cornerRadius}px`);
    monitor.dataset.light = String($("light").checked);
    monitor.dataset.wide = String(width / height > 3);
    $("chat").hidden = !open;
    $("island").hidden = open;
    $("open-chat").setAttribute("aria-pressed", String(open));
    $("island-only").setAttribute("aria-pressed", String(!open));
    const animations = $("motion").checked;
    $("status").textContent = !open ? "Solo isola · alone spento" :
      reduced.matches ? "Chat aperta · alone statico (movimento ridotto di sistema)" :
      animations ? "Chat aperta · alone in movimento" : "Chat aperta · alone statico";
    frame.contentWindow.postMessage({ type: "mingo-glow-preview-state",
      state: { widgetOpen: open, enabled: true, animations, cornerRadius }
    }, location.origin === "null" ? "*" : location.origin);
  }
  $("open-chat").addEventListener("click", () => { open = true; update(); });
  $("island-only").addEventListener("click", () => { open = false; update(); });
  for (const id of ["format", "motion", "light", "rounded"]) $(id).addEventListener("change", update);
  reduced.addEventListener("change", update);
  window.addEventListener("message", event => {
    if (event.source === frame.contentWindow && event.origin === location.origin &&
        event.data?.type === "mingo-glow-preview-ready") update();
  });
  frame.addEventListener("load", update);
  update();
})();
