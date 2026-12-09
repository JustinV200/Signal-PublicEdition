/* bots.js: the cast. Builds each member's robot, desk and name chip, and knows
   where everybody stands in the scene (seats on the semicircle, the podium, the
   huddle). Members are told apart by seat number, hat, a face or neck feature and
   name tag. Body colour is extra flair only (so colourblind viewers lose nothing). */
(function (C) {
  "use strict";

  const el = C.dom.el;
  const SVG_NS = "http://www.w3.org/2000/svg";

  // Scene coordinates (the scene is 1280x624). A bot's position is its feet.
  // Seats sit on the lower half of an ellipse, spread up to END_DEG either side
  // of its lowest point: a wide, shallow arc of lecterns that stays above the
  // dialogue box, below the gallery and left of the board.
  const ARC = { cx: 476, cy: 172, rx: 400, ry: 232 };
  const END_DEG = 70;
  // Seven desks spaced evenly by angle would stack the end pairs (a hat over
  // the neighbour's nameplate), so their angles are set by hand.
  const SEVEN_SEAT_DEG = [-70, -44, -22, 0, 22, 44, 70];
  const FIDGET_COUNT = 5; // idle habits in effects.css, handed out by seat
  // The stand, below the President's bench and high enough that the centre
  // seat's hat and "!" badge clear the speaker. #stand in cast.css and the
  // plate in art/backdrop.html sit at the same spot.
  const PODIUM = { x: 476, y: 288 };
  const HUDDLE = { cx: 476, cy: 352, rx: 160, ry: 40 };
  // One hat per seat, in seat order. Names are shown in the roster.
  const HATS = ["top hat", "mortarboard", "party hat", "hard hat", "antenna", "beret", "cowboy hat"];
  // One feature per member, picked to hint at its philosophy: a member gets the
  // unused feature whose hint words show up most in its name, philosophy and
  // seat role, else the next unused one. `id` matches #feature-<id> in art/cast.html.
  const FEATURES = [
    { id: "glasses", label: "glasses", hints: ["measur", "data", "number", "evidence", "empiric", "statistic", "research", "analy"] },
    { id: "monocle", label: "monocle", hints: ["money", "invest", "value", "capital", "market", "profit", "loan", "interest", "debt", "cost", "econom"] },
    { id: "eyebrows", label: "stern eyebrows", hints: ["risk", "danger", "caution", "safe", "worst", "doom", "fail", "prove", "strict", "compiler", "bug"] },
    { id: "beard", label: "long beard", hints: ["simpl", "minimal", "never", "wisdom", "patien", "long-term", "slow", "nothing", "tradition"] },
    { id: "scarf", label: "flying scarf", hints: ["ship", "fast", "bold", "bet ", "speed", "action", "hands", "launch", "founder", "adventur"] },
    { id: "bowtie", label: "bow tie", hints: ["law", "duty", "proper", "process", "formal", "ethic", "principle", "fair", "rule"] },
    { id: "mustache", label: "mustache", hints: ["classic", "history", "heritage", "proven", "craft", "experience"] },
  ];

  /** Feet position of seat `seat` (0-based) on the semicircle of `count` desks. */
  function seatPosition(seat, count) {
    const even = count > 1 ? END_DEG * ((2 * seat) / (count - 1) - 1) : 0;
    const fromBottom = count === SEVEN_SEAT_DEG.length ? SEVEN_SEAT_DEG[seat] : even;
    const rad = (fromBottom * Math.PI) / 180;
    return { x: ARC.cx + ARC.rx * Math.sin(rad), y: ARC.cy + ARC.ry * Math.cos(rad) };
  }

  /** Where seat `seat` stands when the members huddle after a veto. */
  function huddlePosition(seat, count) {
    const rad = (2 * Math.PI * seat) / count + Math.PI / 2;
    return { x: HUDDLE.cx + HUDDLE.rx * Math.cos(rad), y: HUDDLE.cy + HUDDLE.ry * Math.sin(rad) };
  }

  /** An inline SVG that draws one <symbol> from chamber.html, e.g. icon("hat-2"). */
  function icon(symbolId, className) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", className || "icon");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#" + symbolId);
    svg.append(use);
    return svg;
  }

  /** Name of the hat a seat wears, e.g. "top hat". */
  function hatName(seat) {
    return HATS[seat % HATS.length];
  }

  /** How many of a feature's hint words appear in a member's own words. */
  function hintScore(feature, member) {
    const words = [member.name, member.philosophy, member.seat_role].join(" ").toLowerCase();
    return feature.hints.filter(function (hint) { return words.includes(hint); }).length;
  }

  /**
   * Give every member its own feature: Map of member id -> FEATURES entry.
   * members: the roster in seat order. Past seven members features repeat.
   */
  function assignFeatures(members) {
    const assigned = new Map();
    let unused = FEATURES.slice();
    members.forEach(function (member) {
      if (!unused.length) unused = FEATURES.slice();
      // Sort is stable, so with no hints at all the next unused feature wins.
      const best = unused.slice().sort(function (a, b) { return hintScore(b, member) - hintScore(a, member); })[0];
      unused.splice(unused.indexOf(best), 1);
      assigned.set(member.id, best);
    });
    return assigned;
  }

  /** A member's look in words, for the roster: "top hat and monocle". */
  function lookOf(member) {
    return member.feature ? hatName(member.seat) + " and " + member.feature.label : hatName(member.seat);
  }

  /** Put President Fable's and the citizen's drawings into their places, and name the citizen. */
  function mountHosts() {
    C.dom.byId("citizen-name").textContent = C.data.citizenName(); // text only, never markup
    [["president-bot", "tpl-president"], ["citizen", "tpl-citizen"]].forEach(function (pair) {
      const template = document.getElementById(pair[1]);
      if (template) C.dom.fill(C.dom.byId(pair[0]), [template.content.cloneNode(true)]);
    });
  }

  /**
   * A small inline badge for a member: seat number, hat, name.
   * member: an entry of ctx.members, or undefined for an id the roster lacks.
   */
  function chip(member, fallbackId) {
    const node = el("span", "chip");
    if (!member) {
      node.append(el("span", "chip-name", "Unknown member (" + fallbackId + ")"));
      return node;
    }
    node.append(el("span", "chip-seat", member.seat + 1), icon("hat-" + (member.seat % HATS.length), "icon chip-hat"));
    node.append(el("span", "chip-name", member.name));
    return node;
  }

  /** The robot for one member: art, chest number, and a hover card with its philosophy. */
  function createBot(member) {
    const bot = el("div", "bot");
    bot.dataset.member = member.id;
    bot.dataset.seat = String(member.seat);
    bot.dataset.fidget = String(member.seat % FIDGET_COUNT);
    bot.style.setProperty("--seat", String(member.seat));
    bot.tabIndex = 0;
    bot.setAttribute("role", "button");
    bot.setAttribute("aria-label", member.name + ", seat " + (member.seat + 1));
    const art = el("div", "bot-art");
    const template = document.getElementById("tpl-bot");
    if (template) {
      art.append(template.content.cloneNode(true));
      art.querySelector(".bot-hat").setAttribute("href", "#hat-" + (member.seat % HATS.length));
      art.querySelector(".bot-number").textContent = String(member.seat + 1);
      if (member.feature) art.querySelector(".bot-feature").setAttribute("href", "#feature-" + member.feature.id);
    } else {
      art.append(el("span", "bot-plain", member.seat + 1));
    }
    const card = el("div", "bot-card");
    card.append(el("strong", null, member.name), el("span", null, member.philosophy));
    card.append(el("em", null, "Here to catch: " + member.seat_role));
    bot.append(art, card);
    return bot;
  }

  /** The desk for one member, with its nameplate. Stays put when the bot walks off. */
  function createDesk(member) {
    const desk = el("div", "desk");
    desk.dataset.member = member.id;
    desk.append(el("span", "desk-seat", member.seat + 1), el("span", "desk-name", member.name));
    return desk;
  }

  /** Move a bot or desk so its anchor sits at `position`; nearer the viewer draws on top. */
  function place(node, position, zBoost) {
    node.style.transform = "translate(" + position.x.toFixed(1) + "px," + position.y.toFixed(1) + "px)";
    node.style.zIndex = String(Math.round(position.y) + (zBoost || 0));
  }

  C.bots = { PODIUM, seatPosition, huddlePosition, assignFeatures, lookOf, mountHosts, chip, createBot, createDesk, place };
})(window.Chamber = window.Chamber || {});
