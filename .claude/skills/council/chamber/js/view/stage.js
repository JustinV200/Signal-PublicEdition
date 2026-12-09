/* stage.js: draws the chamber floor for a scene. Walks each bot to its place
   (desk, stand, huddle), marks who is idle, speaking and who is being
   answered, draws the rebuttal lines, and keeps the top bar current. The
   dialogue box's name plate says who speaks, so there is no bubble tail. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;
  const SVG_NS = "http://www.w3.org/2000/svg";
  const HEAD_HEIGHT = 62; // from a bot's feet up to the middle of its face
  const TARGET_BADGE_GAP = 34; // a rebuttal line stops this far above a head, at the "!" badge
  const LINE_ARCH = 60; // how far a rebuttal line arches above its two ends
  const GLANCE_PX = 2.6; // how far idle eyes shift when glancing at the rostrum

  // The bots and desks now on stage, by member id. View state only: rebuilt
  // from ctx whenever the roster changes.
  let cast = new Map();
  let castKey = "";

  /** Build bots and desks for the roster in ctx (no-op if it hasn't changed). */
  function setCast(ctx) {
    const key = Array.from(ctx.members.values()).map(function (m) { return m.id + m.name; }).join("|");
    if (key === castKey) return;
    if (!castKey) C.bots.mountHosts();
    castKey = key;
    cast = new Map();
    const count = ctx.members.size;
    ctx.members.forEach(function (member) {
      const seat = C.bots.seatPosition(member.seat, count);
      const bot = C.bots.createBot(member);
      const desk = C.bots.createDesk(member);
      const open = function () { ctx.openRoster(member.id); };
      bot.addEventListener("click", open);
      bot.addEventListener("keydown", function (event) { if (event.key === "Enter") open(); });
      // Everyone starts seated, so the chamber is full from the first frame.
      // Idle eyes glance toward the rostrum: sideways from the wings, up from the middle.
      const side = Math.sign(Math.round(C.bots.PODIUM.x - seat.x));
      bot.style.setProperty("--glance-x", side * GLANCE_PX + "px");
      bot.style.setProperty("--glance-y", (side === 0 ? -GLANCE_PX : 0) + "px");
      C.bots.place(bot, seat);
      C.bots.place(desk, seat, 1);
      cast.set(member.id, { bot: bot, desk: desk, seat: seat, at: "seat" });
    });
    const entries = Array.from(cast.values());
    C.dom.fill(byId("bots"), entries.map(function (e) { return e.bot; }));
    C.dom.fill(byId("desks"), entries.map(function (e) { return e.desk; }));
    byId("scene").dataset.count = String(count);
  }

  /** Where a member stands in this scene, as { name, position }. */
  function spotFor(memberId, entry, scene, count) {
    const seatIndex = Number(entry.bot.dataset.seat);
    if (scene.speaker === memberId) return { name: "podium", position: C.bots.PODIUM };
    if (scene.isHuddle) return { name: "huddle", position: C.bots.huddlePosition(seatIndex, count) };
    return { name: "seat", position: entry.seat };
  }

  /**
   * The speaker's pose (poses.css): finger pointed toward the first member
   * answered, a desk slam for an untargeted rebuttal or a proposal, hand on
   * hip for other statements. "" for everyone not speaking.
   */
  function poseFor(scene, memberId) {
    if (scene.speaker !== memberId) return "";
    const kind = scene.beat.kind;
    const target = cast.get(scene.targets[0]);
    if (target) return target.seat.x < C.bots.PODIUM.x ? "point-left" : "point-right";
    return kind === "rebuttal" || kind === "proposal" ? "slam" : "hip";
  }

  function moveBots(scene) {
    cast.forEach(function (entry, memberId) {
      const spot = spotFor(memberId, entry, scene, cast.size);
      if (spot.name !== entry.at) {
        entry.at = spot.name;
        C.bots.place(entry.bot, spot.position);
        C.dom.replay(entry.bot, "is-walking");
      }
      entry.bot.dataset.pose = poseFor(scene, memberId);
      const classes = entry.bot.classList;
      classes.toggle("is-speaking", scene.speaker === memberId);
      // Waiting their turn, bots fidget (effects.css) instead of sitting still.
      const isBusy = scene.speaker === memberId || scene.isWaiting || scene.beat.kind === "final";
      classes.toggle("is-idle", !isBusy);
      classes.toggle("is-targeted", scene.targets.includes(memberId));
      classes.toggle("is-thinking", scene.isWaiting);
      classes.toggle("is-cheering", scene.beat.kind === "final");
    });
  }

  /** An SVG path element with a class and a `d`. */
  function path(className, d) {
    const node = document.createElementNS(SVG_NS, "path");
    node.setAttribute("class", className);
    node.setAttribute("d", d);
    return node;
  }

  /** A dashed line from the podium speaker to one member being answered. */
  function rebuttalLine(targetSeat) {
    const from = { x: C.bots.PODIUM.x, y: C.bots.PODIUM.y - HEAD_HEIGHT };
    const to = { x: targetSeat.x, y: targetSeat.y - HEAD_HEIGHT - TARGET_BADGE_GAP };
    const bend = { x: (from.x + to.x) / 2, y: Math.min(from.y, to.y) - LINE_ARCH };
    const line = path("rebuttal-line", ["M", from.x, from.y, "Q", bend.x, bend.y, to.x, to.y].join(" "));
    line.setAttribute("marker-end", "url(#arrowhead)");
    return line;
  }

  function drawLinks(scene) {
    const links = byId("links");
    links.querySelectorAll(":scope > path").forEach(function (node) { node.remove(); });
    scene.targets.forEach(function (memberId) {
      const entry = cast.get(memberId);
      if (entry) links.append(rebuttalLine(entry.seat));
    });
  }

  function drawTopBar(scene, ctx) {
    byId("question").textContent = ctx.transcript.question || "";
    const veto = scene.vetoes === 1 ? "1 veto so far" : scene.vetoes + " vetoes so far";
    const session = scene.session > 0 ? "Session " + scene.session : "Convening";
    byId("session-pill").textContent = scene.vetoes ? session + " · " + veto : session;
    byId("phase-pill").textContent = C.model.phaseLabel(scene.beat.phase);
  }

  /**
   * Draw the floor for a scene.
   * ctx: { transcript, members, openRoster(memberId) } from main.js.
   */
  function render(scene, ctx) {
    setCast(ctx);
    moveBots(scene);
    drawLinks(scene);
    drawTopBar(scene, ctx);
    const kind = scene.beat.kind;
    const president = byId("president");
    president.classList.toggle("is-speaking", scene.speaker === "president");
    const isGavel = kind === "session" || kind === "decision" || (kind === "runoff" && Boolean(scene.beat.round.tiebreak));
    president.classList.remove("is-banging");
    if (isGavel) C.dom.replay(president, "is-banging");
    byId("gallery").classList.toggle("is-speaking", scene.speaker === "citizen");
    byId("scene").dataset.kind = kind;
  }

  C.stage = { render };
})(window.Chamber = window.Chamber || {});
