/* board.js: the big board on the chamber's right wall. Shows the order of
   business, then the proposals as they are filed, the ballots as they are
   cast, and each instant-runoff round. Every state is written out in words and
   numbers (ELIMINATED, WINNER, counts), never colour alone. */
(function (C) {
  "use strict";

  const el = C.dom.el;
  const AGENDA = ["rollcall", "openings", "debate", "votes", "tally", "president"];
  const HOT_ROW_MARGIN = 6; // px kept clear below the row the board scrolls to
  const AGENDA_MARK = { done: "✓ done", now: "▶ now", next: "" };

  /** One row for a proposal: id, title, author. Clicking opens its full text. */
  function proposalRow(proposal, ctx) {
    const row = el("button", "prop-row");
    row.type = "button";
    row.title = "Read " + proposal.id + " in full";
    row.addEventListener("click", function () { ctx.openProposal(proposal.id); });
    const head = el("div", "prop-head");
    head.append(el("span", "prop-id", proposal.id), el("span", "prop-title", proposal.title));
    const by = el("div", "prop-by");
    by.append(el("span", null, "by "), C.bots.chip(ctx.members.get(proposal.author), proposal.author));
    row.append(head, by);
    return row;
  }

  function agendaView(scene) {
    const now = AGENDA.indexOf(scene.beat.phase);
    const rows = AGENDA.map(function (phase, i) {
      const state = i < now ? "done" : i === now ? "now" : "next";
      const row = el("div", "agenda-row is-" + state);
      row.append(el("span", "agenda-step", i + 1), el("span", "agenda-name", C.model.phaseLabel(phase)));
      row.append(el("span", "agenda-mark", AGENDA_MARK[state]));
      return row;
    });
    return { title: "Order of business", rows: rows, note: "A veto sends it back to congress: 3 sessions at most, then the President rules alone." };
  }

  function proposalsView(scene, ctx) {
    const rows = scene.proposals.map(function (proposal) {
      const row = proposalRow(proposal, ctx);
      if (scene.beat.proposal === proposal) row.classList.add("is-new");
      return row;
    });
    return { title: "Proposals on the floor: " + rows.length, rows: rows, note: "Click a proposal to read it in full." };
  }

  function ballotsView(scene, ctx) {
    const rows = scene.proposals.map(function (proposal) {
      const row = proposalRow(proposal, ctx);
      const fans = scene.votes.filter(function (vote) { return vote.ranking[0] === proposal.id; });
      const line = el("div", "prop-firsts");
      line.append(el("span", "count", fans.length), el("span", null, fans.length === 1 ? " first choice" : " first choices"));
      fans.forEach(function (vote) { line.append(el("span", "chip-seat", seatNumber(ctx, vote.member))); });
      if (scene.beat.kind === "vote" && scene.beat.ranking[0] === proposal.id) row.classList.add("is-new");
      row.append(line);
      return row;
    });
    const title = "Ballots cast: " + scene.votes.length + " of " + ctx.members.size;
    return { title: title, rows: rows, note: "Each member ranks every proposal, best first. Seat numbers show whose first choice it is." };
  }

  /** Seat number (1-based) of a member id, or "?" when the roster lacks it. */
  function seatNumber(ctx, memberId) {
    const member = ctx.members.get(memberId);
    return member ? member.seat + 1 : "?";
  }

  /** The runoff facts the board needs at this beat. */
  function runoffState(scene) {
    const current = scene.rounds[scene.rounds.length - 1] || { round: 0, counts: {}, eliminated: undefined };
    const previous = scene.rounds[scene.rounds.length - 2];
    const outRound = {};
    scene.rounds.forEach(function (round) { if (round.eliminated) outRound[round.eliminated] = round; });
    const counts = current.counts || {};
    const total = Object.keys(counts).reduce(function (sum, id) { return sum + counts[id]; }, 0);
    const leader = Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; })[0];
    const winner = scene.resolution || (current.eliminated === null ? leader : null);
    return { current: current, previous: previous, outRound: outRound, counts: counts, total: total, winner: winner };
  }

  /** One runoff row: the proposal, its bar and count, and its status in words. */
  function runoffRow(proposal, state, ctx) {
    const row = proposalRow(proposal, ctx);
    const out = state.outRound[proposal.id];
    const status = el("div", "prop-status");
    if (out) {
      row.classList.add("is-out");
      if (out === state.current) row.classList.add("is-out-now");
      status.textContent = "✗ ELIMINATED in round " + out.round;
      if (out.tiebreak) status.append(el("span", "gavel-note", " (tie broken by the President's gavel)"));
    } else {
      if (state.winner === proposal.id) row.classList.add("is-winner");
      row.append(countBar(proposal.id, state));
      // Still-in rows need no label: the bar and its count already say so.
      if (state.winner === proposal.id) status.textContent = "✓ WINNER: more than half";
    }
    if (status.textContent) row.append(status);
    return row;
  }

  /** A bar that grows from last round's count to this round's, with the number beside it. */
  function countBar(proposalId, state) {
    const count = state.counts[proposalId] || 0;
    const before = state.previous && state.previous.counts ? state.previous.counts[proposalId] || 0 : 0;
    const share = function (n) { return (state.total ? (100 * n) / state.total : 0) + "%"; };
    const bar = el("div", "bar");
    const fill = el("div", "bar-fill");
    fill.style.width = share(before);
    requestAnimationFrame(function () { fill.style.width = share(count); });
    bar.append(fill);
    const line = el("div", "bar-line");
    const gained = count - before;
    line.append(bar, el("span", "count", count), el("span", "bar-of", "of " + state.total));
    if (state.previous && gained > 0) line.append(el("span", "bar-gain", "+" + gained));
    return line;
  }

  /** What just happened on the board, in one line. */
  function runoffNote(scene, state) {
    const current = state.current;
    if (scene.decision === "sign") return "✓ SIGNED by the President.";
    if (scene.isFinalVeto) return "✗ VETOED by the President, who now rules alone: an executive ruling follows.";
    if (scene.decision === "veto") return "✗ VETOED by the President. Back to congress.";
    if (scene.resolution) return scene.resolution + " passes the congress and goes to the President's desk.";
    if (current.tiebreak) return "Gavel note: tied on first choices and on Borda points, so the President chose. " + current.eliminated + " is out.";
    if (current.eliminated) return current.eliminated + " has the weakest support and is out. Its ballots move to their next choice.";
    if (state.winner) return state.winner + " has more than half of the " + state.total + " ballots.";
    return "";
  }

  function runoffView(scene, ctx) {
    const state = runoffState(scene);
    const rows = scene.proposals.map(function (proposal) { return runoffRow(proposal, state, ctx); });
    const need = Math.floor(state.total / 2) + 1;
    const title = "Runoff round " + state.current.round + ": " + need + " of " + state.total + " wins";
    return { title: title, rows: rows, note: runoffNote(scene, state) };
  }

  const VIEWS = { agenda: agendaView, proposals: proposalsView, ballots: ballotsView, runoff: runoffView };

  /**
   * Draw the board for a scene.
   * ctx: { members, proposals, openProposal(id) } from main.js.
   */
  function render(scene, ctx) {
    const view = VIEWS[scene.boardMode](scene, ctx);
    const board = C.dom.byId("board");
    board.dataset.mode = scene.boardMode;
    C.dom.byId("board-title").textContent = view.title;
    const body = C.dom.fill(C.dom.byId("board-body"), view.rows);
    C.dom.byId("board-note").textContent = view.note;
    // Keep the row the action is on in view when the list is longer than the board.
    const hot = body.querySelector(".is-new, .is-out-now, .is-winner");
    body.scrollTop = hot ? Math.max(0, hot.offsetTop + hot.offsetHeight - body.clientHeight + HOT_ROW_MARGIN) : 0;
  }

  C.board = { render };
})(window.Chamber = window.Chamber || {});
