/* burst.js: the courtroom shouts. Plays the shout cutaway (shout.js), then
   the word sits on the wall for the rest of the beat:
   "OBJECTION!" for a rebuttal aimed at members, "HOLD IT!" for a rebuttal
   aimed at no one or a word from the gallery, "ORDER!" for a gavel tiebreak,
   and "VETO!" / "SIGNED!" (with a cross or tick) for the President's call.
   Also the white flash, the screen shake and the members' cheer. The words
   carry the meaning; colour never does. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;
  // Beats that shake the room as well as flash.
  const SHAKES = ["OBJECTION!", "VETO! ✗"];

  /** The word to shout on this beat, or "" for none. */
  function wordFor(scene) {
    const beat = scene.beat;
    if (beat.kind === "rebuttal") return beat.targets.length ? "OBJECTION!" : "HOLD IT!";
    if (beat.kind === "remark") return "HOLD IT!";
    if (beat.kind === "runoff" && beat.round.tiebreak) return "ORDER!";
    if (beat.kind === "decision") return beat.decision === "sign" ? "SIGNED! ✓" : "VETO! ✗";
    return "";
  }

  let shoutedKey = ""; // beat last shouted, so a redraw of it (e.g. the transcript running out) doesn't replay

  /** Draw the burst, flash and shake for a scene (or clear them). */
  function render(scene) {
    if (scene.beat.key === shoutedKey) return;
    shoutedKey = scene.beat.key;
    const word = wordFor(scene);
    const burst = byId("burst");
    const room = byId("scene");
    room.classList.remove("is-shaken", "is-glad");
    C.dom.show(burst, Boolean(word));
    if (!word) return;
    byId("burst-word").textContent = word;
    C.shout.cut(scene, word);
    C.dom.replay(burst, "slam");
    C.dom.replay(byId("flash"), "flash");
    if (SHAKES.includes(word)) C.dom.replay(room, "is-shaken");
    if (scene.beat.kind === "decision" && scene.beat.decision === "sign") C.dom.replay(room, "is-glad");
  }

  C.burst = { render };
})(window.Chamber = window.Chamber || {});
