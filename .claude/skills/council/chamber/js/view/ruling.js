/* ruling.js: the drama drawn over the chamber floor: the session banner, the
   President's VETO or SIGNED stamp, the "deliberating" notice while a live
   council thinks, and the final ruling card. Outcomes are always spelled out in
   words with a tick or cross, never shown by colour alone. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;
  const TICK = "✓";
  const CROSS = "✗";
  // What a live council is most likely working on after each kind of beat.
  const UP_NEXT = {
    question: "the roll call", rollcall: "opening statements", session: "opening statements",
    opening: "rebuttals and proposals", rebuttal: "the vote", proposal: "the vote", vote: "the tally",
    runoff: "the President's decision", resolution: "the President's decision",
  };

  // Key of the final beat whose card the viewer closed, so it stays closed until they return.
  let closedFinalKey = null;

  function bannerText(scene) {
    const beat = scene.beat;
    if (beat.kind === "session") {
      return beat.session > 1 ? CROSS + " VETOED. Back to congress: session " + beat.session : "Session 1";
    }
    if (beat.kind === "resolution") return TICK + " Passed by the congress: " + beat.proposal;
    return "";
  }

  function drawBanner(scene) {
    const banner = byId("banner");
    const text = bannerText(scene);
    banner.textContent = text;
    C.dom.show(banner, Boolean(text));
    if (text) C.dom.replay(banner, "drop-in");
  }

  function drawStamp(scene) {
    const stamp = byId("stamp");
    const isDecision = scene.beat.kind === "decision";
    byId("scene").classList.remove("is-glad", "is-shaken");
    C.dom.show(stamp, isDecision);
    if (!isDecision) return;
    const isSign = scene.beat.decision === "sign";
    stamp.dataset.decision = isSign ? "sign" : "veto";
    byId("stamp-word").textContent = isSign ? "SIGNED " + TICK : "VETO " + CROSS;
    const vetoSub = scene.isFinalVeto ? "The President rules alone" : "Back to congress";
    byId("stamp-sub").textContent = isSign ? "So ordered" : vetoSub;
    C.dom.replay(stamp, "slam");
    C.dom.replay(byId("scene"), isSign ? "is-glad" : "is-shaken");
  }

  /** What a live council is working on after the beat now showing. */
  function upNext(scene) {
    if (scene.beat.kind !== "decision") return UP_NEXT[scene.beat.kind] || "the next step";
    // Only a veto with sessions left goes back to congress.
    return scene.decision === "veto" && !scene.isFinalVeto ? "the next session" : "the final ruling";
  }

  function drawWaiting(scene) {
    const waiting = byId("waiting");
    C.dom.show(waiting, scene.isWaiting);
    if (!scene.isWaiting) return;
    // Only a live council is still thinking; the class switches the moving dots on.
    waiting.classList.toggle("is-live", C.data.isLive());
    waiting.textContent = C.data.isLive()
      ? "Deliberating: the council is working on " + upNext(scene) // the moving dots end the line
      : "The transcript ends here: this council had not finished.";
  }

  /** Fill the final ruling card from the transcript's `final`. */
  function fillFinal(final, scene, ctx) {
    const isSigned = final.outcome === "signed";
    const proposal = ctx.proposals.get(final.proposal);
    byId("final-heading").textContent = isSigned ? "Final ruling" : "Executive ruling";
    byId("final-outcome").textContent = isSigned
      ? TICK + " SIGNED by the President in session " + scene.session
      : "⚖ Every session was vetoed, so the President rules alone. This is binding.";
    const title = byId("final-title");
    title.textContent = proposal ? proposal.id + ": " + proposal.title : "";
    if (proposal) {
      const by = C.dom.el("span", "final-by", " proposed by ");
      by.append(C.bots.chip(ctx.members.get(proposal.author), proposal.author));
      title.append(by);
    }
    byId("final-text").textContent = final.text || "";
    byId("final-reason").textContent = final.reason || "";
  }

  function drawFinal(scene, ctx) {
    const beat = scene.beat;
    const isFinal = beat.kind === "final";
    if (!isFinal) closedFinalKey = null;
    const isOpen = isFinal && closedFinalKey !== beat.key;
    const card = byId("final-card");
    if (isOpen && card.hidden) {
      fillFinal(beat.final, scene, ctx);
      C.dom.replay(card, "rise");
    }
    C.dom.show(card, isOpen);
    C.dom.show(byId("btn-ruling"), isFinal && !isOpen);
    byId("scene").classList.toggle("is-celebrating", isFinal);
  }

  /**
   * Draw the overlays for a scene.
   * ctx: { members, proposals } lookup maps.
   */
  function render(scene, ctx) {
    drawBanner(scene);
    drawStamp(scene);
    drawWaiting(scene);
    drawFinal(scene, ctx);
  }

  /** Close (or reopen) the final card while staying on the final beat. */
  function setFinalClosed(scene, isClosed) {
    closedFinalKey = isClosed && scene ? scene.beat.key : null;
  }

  C.ruling = { render, setFinalClosed };
})(window.Chamber = window.Chamber || {});
