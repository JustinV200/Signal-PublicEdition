/* scene.js: works out what the chamber looks like at one beat of the show.
   Pure: (beats, index) -> scene. The views (stage, bubble, board, ruling) only
   draw the scene they are handed, so jumping to any beat always draws right. */
(function (C) {
  "use strict";

  const MEMBER_KINDS = ["rollcall", "opening", "rebuttal", "proposal", "vote"];
  const PRESIDENT_KINDS = ["question", "session", "decision", "final"];

  /** Who has the floor on this beat: a member id, "president", "citizen" or null. */
  function speakerOf(beat) {
    if (MEMBER_KINDS.includes(beat.kind)) return beat.member;
    if (beat.kind === "remark") return "citizen";
    if (PRESIDENT_KINDS.includes(beat.kind)) return "president";
    if (beat.kind === "runoff" && beat.round.tiebreak) return "president";
    return null;
  }

  /** Which view the board shows, given what the current session has reached. */
  function boardMode(scene) {
    if (scene.decision || scene.resolution || scene.rounds.length) return "runoff";
    if (scene.votes.length) return "ballots";
    if (scene.proposals.length) return "proposals";
    return "agenda";
  }

  /**
   * The scene at `beats[index]`.
   * isWaiting: the show has run out of beats and the council isn't finished.
   * Returns null when there are no beats.
   */
  function sceneAt(beats, index, isWaiting) {
    const beat = beats[index];
    if (!beat) return null;
    const past = beats.slice(0, index + 1);
    const ofSession = function (kind) {
      return past.filter(function (b) { return b.session === beat.session && b.kind === kind; });
    };
    const last = function (items) { return items.length ? items[items.length - 1] : null; };
    const resolution = last(ofSession("resolution"));
    const decision = last(ofSession("decision"));
    const scene = {
      beat: beat,
      session: beat.session,
      isWaiting: Boolean(isWaiting),
      speaker: speakerOf(beat),
      targets: beat.kind === "rebuttal" ? beat.targets : [],
      isHuddle: beat.kind === "session" && beat.session > 1,
      proposals: ofSession("proposal").map(function (b) { return b.proposal; }),
      votes: ofSession("vote"),
      rounds: ofSession("runoff").map(function (b) { return b.round; }),
      resolution: resolution ? resolution.proposal : null,
      decision: decision ? decision.decision : null,
      // A veto in the last session ends the council: the President rules alone.
      isFinalVeto: Boolean(decision) && decision.decision === "veto" && beat.session >= C.model.MAX_SESSIONS,
      vetoes: past.filter(function (b) { return b.kind === "decision" && b.decision === "veto"; }).length,
    };
    scene.boardMode = boardMode(scene);
    return scene;
  }

  C.scene = { sceneAt };
})(window.Chamber = window.Chamber || {});
