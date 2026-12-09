/* controls.js: the control bar and keyboard shortcuts (play/pause, steps, phase
   jumps, speed, restart, fullscreen), plus scaling the fixed 1280x720 stage to
   whatever window or projector it is shown on. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;
  const STAGE = { width: 1280, height: 720 };
  const SPEEDS = [0.5, 1, 2, 4];
  const TYPING_TAGS = ["INPUT", "TEXTAREA", "SELECT"];

  /** Scale the stage to fill the window, keeping its shape. */
  function fitStage() {
    const scale = Math.min(window.innerWidth / STAGE.width, window.innerHeight / STAGE.height);
    byId("stage").style.transform = "translate(-50%, -50%) scale(" + scale + ")";
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen().catch(function () {
      // Refused (e.g. not allowed by the browser): the page still works windowed.
    });
  }

  /** Step the speed up or down one notch. */
  function nudgeSpeed(player, direction) {
    const at = SPEEDS.indexOf(player.state.speed);
    const next = SPEEDS[Math.max(0, Math.min(SPEEDS.length - 1, at + direction))];
    player.setSpeed(next);
  }

  /** Key -> action table. `actions` are the page-level actions from main.js. */
  function keyMap(player, actions) {
    return {
      " ": player.toggle, k: player.toggle,
      arrowright: player.next, arrowleft: player.prev,
      n: player.nextPhase, b: player.prevPhase,
      r: player.restart, l: player.toLatest, end: player.toLatest,
      m: actions.toggleRoster, t: actions.toggleFullText, f: toggleFullscreen, s: C.blip.toggle, escape: actions.closeOverlays,
      "]": function () { nudgeSpeed(player, 1); }, "[": function () { nudgeSpeed(player, -1); },
    };
  }

  function wireKeys(player, actions) {
    const keys = keyMap(player, actions);
    document.addEventListener("keydown", function (event) {
      const action = keys[event.key.toLowerCase()];
      const target = event.target;
      const isTyping = TYPING_TAGS.includes(target.tagName);
      // Space on a focused button already clicks it; don't act twice.
      const isButtonPress = event.key === " " && (target.tagName === "BUTTON" || target.getAttribute("role") === "button");
      if (!action || event.ctrlKey || event.metaKey || event.altKey || isButtonPress) return;
      if (isTyping && event.key !== "Escape") return;
      event.preventDefault();
      action();
    });
  }

  function wireButtons(player, actions) {
    const clicks = {
      "btn-restart": player.restart, "btn-prev": player.prev, "btn-play": player.toggle,
      "btn-next": player.next, "btn-phase": player.nextPhase, "btn-latest": player.toLatest,
      "btn-roster": actions.toggleRoster, "btn-full": toggleFullscreen, "btn-ruling": actions.openFinal,
      "roster-close": actions.closeOverlays, "detail-close": actions.closeOverlays,
      "final-close": actions.closeFinal, "final-replay": player.restart,
    };
    Object.keys(clicks).forEach(function (id) { byId(id).addEventListener("click", clicks[id]); });
    byId("speed").addEventListener("change", function (event) { player.setSpeed(Number(event.target.value)); });
  }

  /**
   * Wire the control bar, the keyboard and window scaling.
   * actions: { toggleRoster, toggleFullText, closeOverlays, closeFinal, openFinal } from main.js.
   */
  function init(player, actions) {
    wireButtons(player, actions);
    wireKeys(player, actions);
    window.addEventListener("resize", fitStage);
    fitStage();
    C.dom.show(byId("btn-latest"), C.data.isLive());
    // Live: the gallery box needs the room these two take.
    C.dom.show(byId("keys-hint"), !C.data.isLive());
    C.dom.show(byId("step-count"), !C.data.isLive());
  }

  /** Bring the bar in line with the player's state. */
  function sync(state) {
    const play = byId("btn-play");
    play.textContent = state.isPlaying ? "❚❚ Pause" : "▶ Play";
    play.setAttribute("aria-pressed", String(!state.isPlaying));
    byId("speed").value = String(state.speed);
    byId("step-count").textContent = state.beats.length
      ? "Step " + (state.index + 1) + " of " + state.beats.length
      : "";
    byId("stage").style.setProperty("--speed", String(state.speed));
  }

  /** Show how far through the current beat the show is (0..1). */
  function setProgress(share) {
    byId("beat-progress-fill").style.width = (share * 100).toFixed(1) + "%";
  }

  /** Live only: say whether the chamber server is still answering. */
  function setLink(isUp) {
    const pill = byId("live-pill");
    C.dom.show(pill, true);
    pill.textContent = isUp ? "● LIVE" : "✗ Server stopped";
    pill.classList.toggle("is-down", !isUp);
  }

  C.controls = { init, sync, setProgress, setLink };
})(window.Chamber = window.Chamber || {});
