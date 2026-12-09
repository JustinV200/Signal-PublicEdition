/* main.js: starts the chamber. Runs last: connects the transcript source to
   the player, and redraws every view from the scene whenever the beat changes. */
(function (C) {
  "use strict";

  // Everything the views need besides the scene: the transcript, its lookup
  // maps, and the two "open a card" actions views can trigger.
  const ctx = {
    transcript: null,
    members: new Map(),
    proposals: new Map(),
    openRoster: function (memberId) { C.overlays.showRoster(ctx, memberId); },
    openProposal: function (proposalId) { C.overlays.showProposal(ctx, proposalId); },
    // Whether openings and rebuttals show their full statement, not just the headline.
    isFullText: false,
    toggleFullText: function () {
      ctx.isFullText = !ctx.isFullText;
      player.setFullText(ctx.isFullText);
      if (scene) C.bubble.render(scene, ctx);
    },
  };
  let scene = null;
  let drawnKey = "";
  let hasStarted = false;

  /**
   * Apply the URL hash once, when the first transcript arrives. For deep links
   * and screenshots: chamber.html#step=34 opens on step 34, and #still (alone
   * or as #step=34&still) pauses and switches all motion off.
   */
  function applyHash() {
    const params = new URLSearchParams(window.location.hash.slice(1));
    const step = Number(params.get("step"));
    if (params.has("still")) {
      document.documentElement.classList.add("is-still");
      player.pause();
    }
    if (step >= 1) player.goTo(step - 1);
  }

  /** Redraw the views if the beat (or its waiting state) changed since last time. */
  function draw() {
    const state = player.state;
    C.controls.sync(state);
    scene = C.scene.sceneAt(state.beats, state.index, state.isDone);
    const key = scene ? scene.beat.key + "|" + scene.isWaiting : "";
    if (!scene || key === drawnKey) return;
    drawnKey = key;
    C.stage.render(scene, ctx);
    C.camera.render(scene);
    C.bubble.render(scene, ctx);
    C.board.render(scene, ctx);
    C.ruling.render(scene, ctx);
    C.burst.render(scene);
    if (scene.beat.kind === "final") C.floor.clearStatus(); // "sent" would be stale now
  }

  function onProgress(share) {
    C.controls.setProgress(share);
    C.bubble.autoScroll(share);
  }

  function onTranscript(transcript) {
    const notice = C.dom.byId("waiting");
    if (!transcript) {
      notice.textContent = "No transcript here. Run show.py on a council folder to fill the chamber.";
      C.dom.show(notice, true);
      return;
    }
    ctx.transcript = transcript;
    Object.assign(ctx, C.model.indexTranscript(transcript));
    // Each member's distinguishing feature is part of how it looks everywhere.
    C.bots.assignFeatures(Array.from(ctx.members.values())).forEach(function (feature, memberId) {
      ctx.members.get(memberId).feature = feature;
    });
    player.setBeats(C.model.buildBeats(transcript));
    if (!hasStarted) applyHash();
    hasStarted = true;
  }

  /** Close or reopen the final ruling card without leaving the final beat. */
  function setFinalClosed(isClosed) {
    if (!scene) return;
    C.ruling.setFinalClosed(scene, isClosed);
    C.ruling.render(scene, ctx);
  }

  const player = C.play.createPlayer(draw, onProgress);
  C.controls.init(player, {
    toggleRoster: function () { C.overlays.toggleRoster(ctx); },
    toggleFullText: ctx.toggleFullText,
    closeOverlays: function () {
      if (C.overlays.isOpen()) C.overlays.closeAll();
      else setFinalClosed(true);
    },
    closeFinal: function () { setFinalClosed(true); },
    openFinal: function () { setFinalClosed(false); },
  });
  if (C.data.isLive()) C.floor.init();
  C.data.watchTranscript(onTranscript, C.controls.setLink);
})(window.Chamber = window.Chamber || {});
