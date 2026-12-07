/* overlays.js: the two pop-up cards a viewer opens by hand: the roster (every
   member's philosophy and what its seat is there to catch) and the full text of
   a proposal from the board. */
(function (C) {
  "use strict";

  const byId = C.dom.byId;
  const el = C.dom.el;

  /** One roster entry: chip, hat and feature in words, philosophy, seat role. */
  function rosterEntry(member, isPicked) {
    const entry = el("article", isPicked ? "roster-entry is-picked" : "roster-entry");
    entry.dataset.member = member.id;
    const head = el("h3");
    head.append(C.bots.chip(member));
    entry.append(head, el("p", "roster-look", "Seat " + (member.seat + 1) + ": " + C.bots.lookOf(member)));
    entry.append(el("p", "roster-philosophy", member.philosophy));
    const role = el("p", "roster-role");
    role.append(el("strong", null, "Here to catch: "), el("span", null, member.seat_role));
    entry.append(role);
    return entry;
  }

  /** Open the roster. `pickedId` (optional) is highlighted and scrolled to. */
  function showRoster(ctx, pickedId) {
    const entries = Array.from(ctx.members.values()).map(function (member) {
      return rosterEntry(member, member.id === pickedId);
    });
    const listNode = C.dom.fill(byId("roster-list"), entries);
    C.dom.show(byId("roster"), true);
    const picked = entries.find(function (entry) { return entry.dataset.member === pickedId; });
    // Scroll only the list (scrollIntoView could also shift the stage itself).
    listNode.scrollTop = picked ? picked.offsetTop - listNode.offsetTop : 0;
  }

  /** Open the full text of one proposal. */
  function showProposal(ctx, proposalId) {
    const proposal = ctx.proposals.get(proposalId);
    if (!proposal) return;
    byId("detail-title").textContent = proposal.id + ": " + proposal.title;
    const by = C.dom.fill(byId("detail-by"), [el("span", null, "Session " + proposal.session + ", proposed by ")]);
    by.append(C.bots.chip(ctx.members.get(proposal.author), proposal.author));
    byId("detail-text").textContent = proposal.text || "";
    C.dom.show(byId("detail"), true);
  }

  /** True if the roster or a proposal card is open. */
  function isOpen() {
    return !byId("roster").hidden || !byId("detail").hidden;
  }

  /** Close the roster and the proposal card. */
  function closeAll() {
    C.dom.show(byId("roster"), false);
    C.dom.show(byId("detail"), false);
  }

  /** Flip the roster open or closed. */
  function toggleRoster(ctx) {
    if (byId("roster").hidden) showRoster(ctx);
    else closeAll();
  }

  C.overlays = { showRoster, showProposal, toggleRoster, isOpen, closeAll };
})(window.Chamber = window.Chamber || {});
