/* shout.js: the shout cutaway. burst.js calls cut() when a beat shouts: the
   scene cuts to grey speed lines, a big copy of the speaker (member, President
   or citizen) lunges in (a member's copy also points), and the word pops on a
   starburst; shout.css times it and cuts back. The copy is cloned from the
   speaker's art already on stage, so it wears the same seat number, hat and
   feature. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;

  /** The on-stage art to copy for a speaker id, or null. Ids are matched as data, never as selectors. */
  function speakerArt(speaker) {
    if (speaker === "president") return byId("president-bot");
    if (speaker === "citizen") return byId("citizen");
    const bot = Array.from(byId("bots").children).find(function (node) { return node.dataset.member === speaker; });
    return bot ? bot.querySelector(".bot-art") : null;
  }

  /** A big pointing copy of the speaker for the cutaway. */
  function speakerFigure(speaker) {
    const art = speakerArt(speaker);
    if (!art) return null;
    const figure = C.dom.el("div", "shout-figure");
    if (art.classList.contains("bot-art")) {
      // Member copies are bots too, so the seat colour and the pose rules apply.
      figure.classList.add("bot", "is-speaking");
      figure.dataset.seat = art.parentElement.dataset.seat;
      figure.dataset.pose = "point-right";
    }
    // Copy the drawing, not its holder, so no element id is duplicated.
    figure.append(...Array.from(art.children).map(function (node) { return node.cloneNode(true); }));
    return figure;
  }

  /**
   * Play the cutaway for a shout.
   * scene: the scene shouting (its speaker is drawn); word: the text to shout.
   */
  function cut(scene, word) {
    byId("shout-word").textContent = word;
    C.dom.fill(byId("shout-speaker"), [speakerFigure(scene.speaker)]);
    C.dom.replay(byId("shout"), "play");
  }

  C.shout = { cut };
})(window.Chamber = window.Chamber || {});
