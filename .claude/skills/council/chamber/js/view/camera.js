/* camera.js: frames the courtroom like a visual novel. Pans and zooms the
   #floor layer onto whoever has the floor: a hard cut in close on the witness
   stand for opening statements, a slow push-in for other statements, the
   President and the gallery, and the wide shot for everything else. Panels,
   shouts and the letterbox sit outside #floor, so they never zoom. */
(function (C) {
  "use strict";

  const SCENE = { width: 1280, height: 624 };
  // Where the frame centres, in scene pixels: the room's open area left of
  // the board and above the dialogue box.
  const FRAME_CENTRE = { x: 470, y: 220 };
  const HEAD_ABOVE_FEET = 70; // aim at a speaker's face, not their feet
  const SPOTS = { president: { x: 476, y: 100 }, citizen: { x: 160, y: 90 } };
  const ZOOM = { stand: 1.75, statement: 1.2, wide: 1 };
  const STATEMENT_KINDS = ["rollcall", "rebuttal", "proposal", "vote", "remark", "decision", "question"];

  /** Where to aim and how close for a scene: { x, y, zoom, isCut }. */
  function shotFor(scene) {
    const kind = scene.beat.kind;
    const podium = { x: C.bots.PODIUM.x, y: C.bots.PODIUM.y - HEAD_ABOVE_FEET };
    const spot = SPOTS[scene.speaker] || podium;
    if (kind === "opening") return { x: podium.x, y: podium.y, zoom: ZOOM.stand, isCut: true };
    if (scene.speaker && STATEMENT_KINDS.includes(kind)) return { x: spot.x, y: spot.y, zoom: ZOOM.statement, isCut: false };
    return { x: FRAME_CENTRE.x, y: FRAME_CENTRE.y, zoom: ZOOM.wide, isCut: false };
  }

  /** Keep a translation inside the range that still fills the scene. */
  function clamp(value, min) {
    return Math.min(0, Math.max(min, value));
  }

  /** Point the camera for a scene. */
  function render(scene) {
    const shot = shotFor(scene);
    const dx = clamp(FRAME_CENTRE.x - shot.zoom * shot.x, SCENE.width * (1 - shot.zoom));
    const dy = clamp(FRAME_CENTRE.y - shot.zoom * shot.y, SCENE.height * (1 - shot.zoom));
    const floor = C.dom.byId("floor");
    floor.classList.toggle("is-cut", shot.isCut);
    floor.style.transform = "translate(" + dx.toFixed(1) + "px," + dy.toFixed(1) + "px) scale(" + shot.zoom + ")";
  }

  C.camera = { render };
})(window.Chamber = window.Chamber || {});
