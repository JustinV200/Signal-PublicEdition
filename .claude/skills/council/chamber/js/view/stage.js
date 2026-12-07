/* stage.js: draws the chamber floor for a scene. Walks each bot to its place
   (desk, podium, huddle), marks who is idle, speaking and who is being
   answered, draws the bubble's tail and the rebuttal lines, and keeps the top
   bar current. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;
  const SVG_NS = "http://www.w3.org/2000/svg";
  // Scene points the tail and lines aim at (scene is 1280x624).
  const BUBBLE_EDGE = { x: 327, y: 178 };
  const GALLERY_EDGE = { x: 96, y: 152 };
  const TAIL_LENGTH = 46; // a short tail pointing at the speaker, not a line across the room
  const HEADS = { president: { x: 600, y: 80 }, citizen: { x: 96, y: 112 } };
  const HEAD_HEIGHT = 62; // from a bot's feet up to the middle of its face
  const TAIL_HALF_WIDTH = 13;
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

  function moveBots(scene) {
    cast.forEach(function (entry, memberId) {
      const spot = spotFor(memberId, entry, scene, cast.size);
      if (spot.name !== entry.at) {
        entry.at = spot.name;
        C.bots.place(entry.bot, spot.position);
        C.dom.replay(entry.bot, "is-walking");
      }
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

  /** The bubble's tail: a short wedge on the bubble's edge, pointing at the speaker. */
  function tailTo(speaker) {
    const fromGallery = speaker === "citizen";
    const base = fromGallery ? GALLERY_EDGE : BUBBLE_EDGE;
    const head = HEADS[speaker] || { x: C.bots.PODIUM.x, y: C.bots.PODIUM.y - HEAD_HEIGHT };
    const distance = Math.hypot(head.x - base.x, head.y - base.y);
    const reach = Math.min(TAIL_LENGTH, distance) / distance;
    const tip = { x: base.x + (head.x - base.x) * reach, y: base.y + (head.y - base.y) * reach };
    const a = fromGallery ? { x: base.x - TAIL_HALF_WIDTH, y: base.y } : { x: base.x, y: base.y - TAIL_HALF_WIDTH };
    const b = fromGallery ? { x: base.x + TAIL_HALF_WIDTH, y: base.y } : { x: base.x, y: base.y + TAIL_HALF_WIDTH };
    return path("tail", ["M", a.x, a.y, "L", tip.x.toFixed(1), tip.y.toFixed(1), "L", b.x, b.y, "Z"].join(" "));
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
    const isClerk = scene.speaker === null;
    if (!isClerk) links.append(tailTo(scene.speaker));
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
