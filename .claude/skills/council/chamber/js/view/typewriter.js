/* typewriter.js: the dialogue box's typewriter effect. Reveals the text of
   plain-text nodes a few characters at a time. The untyped rest stays in the
   layout (invisible), so the box never jumps and auto-scroll sees the full
   height. Text goes in only through textContent (dom.js rule). Skipped when
   motion is off (#still or prefers-reduced-motion). */
(function (C) {
  "use strict";

  const CHARS_PER_SECOND = 60; // at 1x
  const MAX_TYPE_MS = 1800; // long text types faster, so it is never still typing for long
  const TICK_MS = 30;
  const BLIP_EVERY_TICKS = 2; // a text blip (blip.js) every other tick while typing

  let timer = null;
  let busyNode = null; // the container marked aria-busy while typing

  /** True when motion is switched off, so text appears at once. */
  function isMotionOff() {
    return document.documentElement.classList.contains("is-still")
      || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  /** Current show speed, as controls.js sets it on the stage (1 if unset). */
  function showSpeed() {
    return Number(getComputedStyle(C.dom.byId("stage")).getPropertyValue("--speed")) || 1;
  }

  /** Show `shown` characters of `text` in `node`: a typed span and an invisible rest. */
  function paint(node, text, shown) {
    C.dom.fill(node, [C.dom.el("span", null, text.slice(0, shown)), C.dom.el("span", "untyped", text.slice(shown))]);
  }

  /** Stop any typing in progress (its nodes keep what they show). */
  function stop() {
    clearInterval(timer);
    timer = null;
    if (busyNode) busyNode.setAttribute("aria-busy", "false");
    busyNode = null;
  }

  /**
   * Type out `nodes` one after another. Only nodes holding plain text (no
   * child elements) are typed; others are left as they are.
   * container: gets aria-busy while typing, so screen readers wait for the whole line.
   * isInstant: show everything at once (e.g. the same beat redrawn).
   */
  function type(nodes, container, isInstant) {
    stop();
    const items = nodes.filter(function (node) { return node.children.length === 0 && node.textContent; })
      .map(function (node) { return { node: node, text: node.textContent }; });
    const total = items.reduce(function (sum, item) { return sum + item.text.length; }, 0);
    if (isInstant || isMotionOff() || !total) return;
    const perTick = Math.max((CHARS_PER_SECOND * TICK_MS) / 1000, (total * TICK_MS) / MAX_TYPE_MS) * showSpeed();
    let typed = 0;
    let ticks = 0;
    busyNode = container;
    container.setAttribute("aria-busy", "true");
    const step = function () {
      // Checked every tick: #still can switch motion off mid-line (main.js applies it after the first draw).
      typed = isMotionOff() ? total : Math.min(total, typed + perTick);
      let left = Math.floor(typed);
      items.forEach(function (item) {
        paint(item.node, item.text, Math.min(item.text.length, left));
        left = Math.max(0, left - item.text.length);
      });
      if (typed >= total) return stop();
      if (ticks++ % BLIP_EVERY_TICKS === 0) C.blip.play();
    };
    timer = setInterval(step, TICK_MS);
    step();
  }

  C.typewriter = { type };
})(window.Chamber = window.Chamber || {});
