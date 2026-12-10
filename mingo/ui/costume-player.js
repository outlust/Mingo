"use strict";
// Reversible dressing tracks. The image retains layout/accessibility; the canvas
// fills exactly that image's box, including compact chat and live size changes.
window.MingoCostumePlayer = (() => {
  const config = window.MINGO_COSTUMES;
  const controllers = new WeakMap(), cache = new Map();
  const roleOf = role => config.roles.includes(role) ? role : "idle";
  const still = role => `/ui/costumes/${roleOf(role)}.webp`;
  function sheet(role) {
    if (!cache.has(role)) {
      const image = new Image();
      image.src = `/ui/costumes/${role}-sheet.webp`;
      const ready = image.decode().then(() => image).catch(error => { if (cache.get(role) === ready) cache.delete(role); throw error; });
      cache.set(role, ready);
      if (cache.size > 3) cache.delete(cache.keys().next().value);
    }
    return cache.get(role);
  }
  class Player {
    constructor(img) {
      this.img = img; this.role = "idle"; this.frame = 0; this.target = "idle"; this.revision = 0;
      this.wrapper = document.createElement("span"); this.wrapper.className = "mingo-stage";
      img.parentNode.insertBefore(this.wrapper, img); this.wrapper.appendChild(img);
      this.canvas = document.createElement("canvas"); this.canvas.className = "mingo-costume-canvas";
      this.canvas.width = this.canvas.height = config.size;
      this.canvas.setAttribute("aria-hidden", "true"); this.canvas.hidden = true;
      this.wrapper.appendChild(this.canvas); this.ctx = this.canvas.getContext("2d");
    }
    stop(keepPose = false) {
      this.revision++; cancelAnimationFrame(this.raf); this.finish?.(); this.finish = null;
      this.running = null;
      if (!keepPose) { this.canvas.hidden = true; this.img.style.visibility = ""; }
    }
    async select(next, { animate = true, src = still(next) } = {}) {
      next = roleOf(next);
      if (animate && this.target === next && this.running) { this.settleSrc = src; return this.running; }
      const old = this.role, from = this.frame;
      this.stop(animate); const revision = this.revision; this.target = next; this.settleSrc = src;
      const settle = () => {
        if (revision !== this.revision) return;
        this.role = next; this.frame = next === "idle" ? 0 : config.frames - 1;
        this.img.onerror = () => { this.img.onerror = null; this.img.src = "/ui/mingo.png"; };
        this.img.src = this.settleSrc; this.canvas.hidden = true; this.img.style.visibility = "";
        this.running = null;
      };
      if (!animate || !this.ctx || old === next && (next === "idle" || from >= config.frames - 1)) { settle(); return; }
      this.running = new Promise(resolve => { this.finish = resolve; });
      const result = this.running;
      try {
        const [oldSheet, newSheet] = await Promise.all([old === "idle" ? null : sheet(old), next === "idle" ? null : sheet(next)]);
        if (revision !== this.revision) return result;
        const phases = [];
        if (old !== next && oldSheet && from > 0) phases.push({ role: old, image: oldSheet, from, to: 0, duration: config.exitMs * from / (config.frames - 1) });
        const start = old === next ? from : 0;
        if (newSheet) phases.push({ role: next, image: newSheet, from: start, to: config.frames - 1, duration: config.enterMs * (1 - start / (config.frames - 1)) });
        if (!phases.length) { settle(); this.finish?.(); return result; }
        this.canvas.hidden = false; this.img.style.visibility = "hidden";
        let phaseIndex = 0, started;
        const draw = (phase, frame) => {
          this.role = phase.role; this.frame = frame;
          const index = Math.max(0, Math.min(config.frames - 1, Math.round(frame)));
          this.ctx.clearRect(0, 0, config.size, config.size);
          this.ctx.drawImage(phase.image, index % config.columns * config.size,
            Math.floor(index / config.columns) * config.size, config.size, config.size, 0, 0, config.size, config.size);
        };
        draw(phases[0], phases[0].from);
        const tick = now => {
          if (revision !== this.revision) return;
          if (started === undefined) started = now;
          let phase = phases[phaseIndex], elapsed = now - started;
          while (elapsed >= phase.duration) {
            draw(phase, phase.to); elapsed -= phase.duration; started += phase.duration;
            if (++phaseIndex === phases.length) { settle(); this.finish?.(); this.finish = null; return; }
            phase = phases[phaseIndex];
          }
          draw(phase, phase.from + (phase.to - phase.from) * elapsed / phase.duration);
          this.raf = requestAnimationFrame(tick);
        };
        this.raf = requestAnimationFrame(tick);
      } catch {
        // A missing sheet must never leave the mascot invisible or block the UI.
        if (revision === this.revision) { settle(); this.finish?.(); this.finish = null; }
      }
      return result;
    }
  }
  function player(img) {
    if (!controllers.has(img)) controllers.set(img, new Player(img));
    return controllers.get(img);
  }
  return { still, paint: (img, role, options) => player(img).select(role, options),
    stop: img => controllers.get(img)?.stop(), isChanging: img => !!controllers.get(img)?.running, Player };
})();
