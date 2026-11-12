"use strict";
// Interactive UI motion, not a looping video: tiny gaze shifts and occasional blinks.
(() => {
  const scene = document.getElementById("mascot-scene");
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  let frame = 0, blinkTimer = 0, endBlinkTimer = 0;
  let targetX = 0, targetY = 0, x = 0, y = 0;
  function step() {
    x += (targetX - x) * .14; y += (targetY - y) * .14;
    scene.style.setProperty("--gaze-x", x.toFixed(2) + "px");
    scene.style.setProperty("--gaze-y", y.toFixed(2) + "px");
    frame = Math.abs(targetX - x) + Math.abs(targetY - y) > .08 ? requestAnimationFrame(step) : 0;
  }
  function look(clientX, clientY) {
    if (motion.matches || document.hidden || !scene.getClientRects().length) return;
    const rect = scene.getBoundingClientRect();
    targetX = Math.max(-9, Math.min(9, (clientX - rect.left - rect.width / 2) / 35));
    targetY = Math.max(-6, Math.min(6, (clientY - rect.top - rect.height * .36) / 40));
    if (!frame) frame = requestAnimationFrame(step);
  }
  function reset() { targetX = targetY = 0; if (!frame) frame = requestAnimationFrame(step); }
  function blink() {
    if (!motion.matches && !document.hidden && scene.getClientRects().length) {
      scene.classList.add("blinking");
      endBlinkTimer = setTimeout(() => scene.classList.remove("blinking"), 180);
    }
    blinkTimer = setTimeout(blink, 4200 + Math.random() * 4800);
  }
  function sync() {
    clearTimeout(blinkTimer); clearTimeout(endBlinkTimer); cancelAnimationFrame(frame); frame = 0;
    scene.classList.remove("blinking");
    if (motion.matches || document.hidden) {
      x = y = targetX = targetY = 0;
      scene.style.setProperty("--gaze-x", "0px"); scene.style.setProperty("--gaze-y", "0px");
    } else blinkTimer = setTimeout(blink, 4000);
  }
  document.addEventListener("pointermove", event => { if (event.pointerType !== "touch") look(event.clientX, event.clientY); }, {passive:true});
  document.documentElement.addEventListener("pointerleave", reset);
  document.addEventListener("visibilitychange", sync);
  motion.addEventListener("change", sync);
  sync();
})();
