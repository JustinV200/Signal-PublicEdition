/* bubble.js: the dialogue box along the bottom of the courtroom (ids keep
   the old "bubble" name). A name plate shows whoever has the floor, and the
   box types out their real words from the transcript: roll-call cards,
   openings, rebuttals, proposals, ballots, the tally clerk's notes and the
   President. Openings and rebuttals lead with the member's own headline; the exact full
   statement opens in place. Typing itself is typewriter.js. */
(function (C) {
  "use strict";

  const el = C.dom.el;
  const PRESIDENT = "President Fable";
  // Auto-scroll holds at the top for the first part of a beat and is at the
  // bottom before its end, so the first and last lines both get read.
  const SCROLL_START = 0.15;
  const SCROLL_END = 0.85;
  const MORE_CUE_SLACK = 4; // px of hidden text below which the "more below" cue stays off
  const MORE_CUE_PAGE = 0.8; // share of the bubble a click on the cue scrolls

  let typedKey = ""; // beat last typed out, so redrawing it (full-statement toggle) doesn't retype

  /** A paragraph of plain text. */
  function para(text, className) {
    return el("p", className, text === undefined || text === null ? "" : text);
  }

  /** "p3: Title" for a proposal id, falling back to the bare id. */
  function proposalName(ctx, proposalId) {
    const proposal = ctx.proposals.get(proposalId);
    return proposal ? proposalId + ": " + proposal.title : String(proposalId);
  }

  /** A member's ballot as a numbered list, best first. */
  function rankingList(beat, ctx) {
    const listNode = el("ol", "ranking");
    beat.ranking.forEach(function (proposalId) { listNode.append(el("li", null, proposalName(ctx, proposalId))); });
    return listNode;
  }

  /**
   * An opening or rebuttal: the caption under its text label ("Headline
   * (author)" or "Opening line"), then a toggle that opens the exact full
   * statement in place.
   */
  function statement(beat, ctx) {
    const toggle = el("button", "full-toggle", ctx.isFullText ? "Hide full statement ▴" : "Full statement ▾");
    toggle.type = "button";
    toggle.title = "Show or hide the full statement (T)";
    toggle.setAttribute("aria-expanded", String(ctx.isFullText));
    toggle.addEventListener("click", ctx.toggleFullText);
    const nodes = [el("h3", "caption-label", beat.caption.label), para(beat.caption.text, "big"), toggle];
    if (ctx.isFullText) nodes.push(para(beat.text, "full-text"));
    return nodes;
  }

  // Each builder returns { who, tag, title, body: [nodes] } for one kind of beat.
  // `who` is a member id, or a plain label for the President, the citizen or the clerk.
  const BUILDERS = {
    question: function (beat) {
      return { who: PRESIDENT, tag: "The question", title: "The council will come to order.", body: [para(beat.text, "big")] };
    },
    rollcall: function (beat, ctx) {
      const member = ctx.members.get(beat.member) || {};
      const body = [para(member.philosophy, "big"), el("h3", null, "Here to catch"), para(member.seat_role)];
      body.push(para("Seat " + (member.seat + 1) + ": look for the " + C.bots.lookOf(member) + ".", "small"));
      return { who: beat.member, tag: "Roll call", title: "Present!", body: body };
    },
    session: function (beat) {
      const isFirst = beat.session <= 1;
      const title = isFirst ? "Session 1 is called to order." : "Back to congress: session " + beat.session + ".";
      const text = isFirst
        ? "Opening statements first. Members speak without hearing each other."
        : "Same members, fresh positions. The veto and its reason are on the record.";
      return { who: PRESIDENT, tag: "Session " + beat.session, title: title, body: [para(text)] };
    },
    remark: function (beat) {
      return { who: C.data.citizenName(), tag: "From the gallery (no vote)", title: "", body: [para(beat.text, "big")] };
    },
    opening: function (beat, ctx) {
      const tag = beat.session > 1 ? "Revised position" : "Opening statement";
      return { who: beat.member, tag: tag, title: "", body: statement(beat, ctx) };
    },
    rebuttal: function (beat, ctx) {
      const answers = el("p", "answers", beat.targets.length ? "Answers: " : "");
      beat.targets.forEach(function (id) { answers.append(C.bots.chip(ctx.members.get(id), id)); });
      return { who: beat.member, tag: "Rebuttal", title: "", body: [answers].concat(statement(beat, ctx)) };
    },
    proposal: function (beat) {
      return { who: beat.member, tag: "Proposal " + beat.proposal.id, title: beat.proposal.title, body: [para(beat.text)] };
    },
    vote: function (beat, ctx) {
      const body = [rankingList(beat, ctx), el("h3", null, "Why"), para(beat.text)];
      return { who: beat.member, tag: "Ballot", title: "My ranking, best first", body: body };
    },
    runoff: function (beat, ctx) {
      const round = beat.round;
      if (round.tiebreak) {
        const title = "Tie. I drop " + proposalName(ctx, round.eliminated) + ".";
        return { who: PRESIDENT, tag: "Gavel: tiebreak", title: title, body: [para(round.tiebreak.reason)] };
      }
      const title = round.eliminated ? proposalName(ctx, round.eliminated) + " is eliminated." : "We have a winner.";
      const text = round.eliminated
        ? "It had the weakest support this round. Ballots that backed it move to their next choice."
        : "One proposal now holds more than half of the ballots.";
      return { who: "Tally clerk", tag: "Round " + round.round, title: title, body: [para(text)] };
    },
    resolution: function (beat, ctx) {
      const proposal = ctx.proposals.get(beat.proposal) || {};
      const body = [para(proposal.text), para("It now goes to the President's desk.", "small")];
      return { who: "Tally clerk", tag: "Passed by the congress", title: proposalName(ctx, beat.proposal), body: body };
    },
    decision: function (beat, ctx, scene) {
      if (beat.decision === "sign") return { who: PRESIDENT, tag: "✓ SIGNED", title: "I sign it.", body: [para(beat.text)] };
      const title = scene.isFinalVeto ? "I veto it, and now I rule alone." : "I veto it.";
      return { who: PRESIDENT, tag: "✗ VETO", title: title, body: [para(beat.text)] };
    },
    final: function (beat) {
      return { who: PRESIDENT, tag: "Final ruling", title: "So ordered.", body: [para(beat.final.reason)] };
    },
  };

  /** Show the "more below" cue only while text is hidden below the bubble's edge. */
  function updateMoreCue() {
    const body = C.dom.byId("bubble-body");
    const hiddenBelow = body.scrollHeight - body.clientHeight - body.scrollTop;
    C.dom.show(C.dom.byId("bubble-more"), hiddenBelow > MORE_CUE_SLACK);
  }

  /**
   * Fill the bubble for a scene.
   * ctx: { members, proposals, isFullText, toggleFullText() } from main.js.
   */
  function render(scene, ctx) {
    const beat = scene.beat;
    const content = BUILDERS[beat.kind](beat, ctx, scene);
    const member = ctx.members.get(content.who);
    const who = C.dom.byId("bubble-who");
    C.dom.fill(who, [member ? C.bots.chip(member) : el("span", "chip-name", content.who)]);
    C.dom.byId("bubble-kind").textContent = content.tag;
    C.dom.byId("bubble-title").textContent = content.title;
    const body = C.dom.fill(C.dom.byId("bubble-body"), content.body);
    body.scrollTop = 0;
    const bubble = C.dom.byId("bubble");
    bubble.dataset.kind = beat.kind;
    bubble.dataset.decision = beat.decision || "";
    C.dom.replay(bubble, "pop");
    const typeable = [C.dom.byId("bubble-title")].concat(Array.from(body.querySelectorAll("p")));
    C.typewriter.type(typeable, bubble, typedKey === beat.key);
    typedKey = beat.key;
    updateMoreCue();
  }

  /** Scroll long text along as the beat plays: `progress` runs 0..1 over the beat. */
  function autoScroll(progress) {
    const body = C.dom.byId("bubble-body");
    const overflow = body.scrollHeight - body.clientHeight;
    if (overflow <= 0 || body.matches(":hover, :focus")) return; // the reader has taken over
    const share = Math.min(1, Math.max(0, (progress - SCROLL_START) / (SCROLL_END - SCROLL_START)));
    body.scrollTop = overflow * share;
  }

  // The cue follows any scrolling (the viewer's or autoScroll's); a click pages down.
  C.dom.byId("bubble-body").addEventListener("scroll", updateMoreCue);
  C.dom.byId("bubble-more").addEventListener("click", function () {
    const body = C.dom.byId("bubble-body");
    body.scrollTop += body.clientHeight * MORE_CUE_PAGE;
  });

  C.bubble = { render, autoScroll };
})(window.Chamber = window.Chamber || {});
